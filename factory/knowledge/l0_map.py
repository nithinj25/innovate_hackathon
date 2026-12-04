"""ast-based map of click: files, classes, signatures, no bodies."""
import ast
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path


@dataclass(frozen=True)
class Symbol:
    qualname: str
    kind: str  # "class", "function" or "data"
    signature: str
    file: str
    line: int
    end: int


def _signature(node: ast.AST) -> str:
    if isinstance(node, ast.ClassDef):
        bases = ", ".join(ast.unparse(b) for b in node.bases)
        return f"class {node.name}({bases})" if bases else f"class {node.name}"
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    return f"{prefix} {node.name}({ast.unparse(node.args)}){returns}"


class CodeMap:
    def __init__(self, repo: Path | str):
        self.repo = Path(repo)
        self.symbols: dict[str, Symbol] = {}
        self.aliases: dict[str, str] = {}
        self.files: list[str] = []
        for path in sorted((self.repo / "src/click").rglob("*.py")):
            self._add_file(path)

    def _add_file(self, path: Path) -> None:
        file = str(path.relative_to(self.repo))
        self.files.append(file)
        module = file.removeprefix("src/").removesuffix(".py").replace("/", ".")
        module = module.removesuffix(".__init__")
        tree = ast.parse(path.read_text())
        self._walk(tree, module, file)
        if path.name == "__init__.py":
            for node in tree.body:
                if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module:
                    for a in node.names:
                        self.aliases[f"{module}.{a.asname or a.name}"] = f"{module}.{node.module}.{a.name}"

    def _walk(self, parent: ast.AST, prefix: str, file: str) -> None:
        for node in getattr(parent, "body", []):
            if isinstance(node, ast.If):  # TYPE_CHECKING and platform branches
                self._walk(node, prefix, file)
                self._walk(ast.Module(node.orelse, []), prefix, file)
            elif isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = f"{prefix}.{node.name}"
                kind = "class" if isinstance(node, ast.ClassDef) else "function"
                start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
                # Overloads come first; the last definition is the real one.
                self.symbols[name] = Symbol(name, kind, _signature(node), file, start, node.end_lineno)
                if kind == "class":
                    self._walk(node, name, file)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    if isinstance(t, ast.Name):
                        name = f"{prefix}.{t.id}"
                        text = t.id
                        if isinstance(node, ast.AnnAssign):
                            text += f": {ast.unparse(node.annotation)}"
                        self.symbols[name] = Symbol(name, "data", text, file, node.lineno, node.end_lineno)

    def find_symbol(self, qualname: str) -> Symbol | None:
        """Resolve a qualified name, through click's re-exports (click.Option.prompt)."""
        if qualname in self.symbols:
            return self.symbols[qualname]
        parts = qualname.split(".")
        for i in range(len(parts), 0, -1):
            target = self.aliases.get(".".join(parts[:i]))
            if target:
                return self.symbols.get(".".join([target, *parts[i:]]))
        return None

    def symbol_exists(self, qualname: str) -> bool:
        return self.find_symbol(qualname) is not None

    def source(self, qualname: str) -> str:
        s = self.find_symbol(qualname)
        if s is None:
            return ""
        return "\n".join((self.repo / s.file).read_text().splitlines()[s.line - 1 : s.end])

    def outline(self, file: str, private: bool = False) -> str:
        if file not in self.files:
            return f"no such file: {file}"
        rows = [f"# {file}"]
        for s in sorted((s for s in self.symbols.values() if s.file == file), key=lambda s: s.line):
            module = file.removeprefix("src/").removesuffix(".py").replace("/", ".").removesuffix(".__init__")
            inner = s.qualname.removeprefix(module + ".").split(".")
            hidden = any(p.startswith("_") and not p.startswith("__") for p in inner)
            if hidden and not private:
                continue
            rows.append("  " * (len(inner) - 1) + f"{s.signature}  [{s.line}]")
        return "\n".join(rows)

    @cached_property
    def text(self) -> str:
        """The whole map; private modules appear by name only."""
        out = []
        for f in self.files:
            private = Path(f).name.startswith("_") and Path(f).name != "__init__.py"
            out.append(f"# {f} (private)" if private else self.outline(f))
        return "\n\n".join(out)
