"""Mutation testing on the lines added by a solution patch."""
import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

from .. import docker_utils
from ..config import load
from ..docker_utils import Container, DockerError
from ..stages.precheck import _apply, _install_test

FLIP = {
    ast.Lt: ["<="], ast.LtE: ["<"], ast.Gt: [">="], ast.GtE: [">"], ast.Eq: ["!="],
    ast.NotEq: ["=="], ast.Is: ["is not"], ast.IsNot: ["is"], ast.In: ["not in"], ast.NotIn: ["in"],
}


@dataclass(frozen=True)
class Mutant:
    file: str
    line: int
    kind: str
    before: str
    after: str
    source: str = field(repr=False)


@dataclass
class MutationReport:
    killed: list[Mutant] = field(default_factory=list)
    survived: list[Mutant] = field(default_factory=list)

    @property
    def rate(self) -> float:
        total = len(self.killed) + len(self.survived)
        return len(self.killed) / total if total else 0.0


def added_line_numbers(patch: str) -> dict[str, set[int]]:
    """{file: line numbers in the patched file} for every added line."""
    result: dict[str, set[int]] = {}
    file, n, old_left, new_left = "", 0, 0, 0
    for line in patch.splitlines():
        if old_left <= 0 and new_left <= 0:
            if line.startswith("+++ b/"):
                file = line[6:]
            elif m := re.match(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line):
                old_left, n, new_left = int(m[1] or 1), int(m[2]), int(m[3] or 1)
            continue
        if line.startswith("+"):
            result.setdefault(file, set()).add(n)
            n, new_left = n + 1, new_left - 1
        elif line.startswith("-"):
            old_left -= 1
        elif not line.startswith("\\"):
            n, old_left, new_left = n + 1, old_left - 1, new_left - 1
    return result


def _docstrings_and_types(tree: ast.AST) -> set[ast.AST]:
    """Nodes whose mutation cannot change behaviour."""
    skip: set[ast.AST] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            skip |= {node, node.value}
        for name in ("annotation", "returns"):
            hint = getattr(node, name, None)
            if hint is not None:
                skip |= set(ast.walk(hint))
    return skip


def mutants(file: str, source: str, lines: set[int]) -> list[Mutant]:
    tree = ast.parse(source)
    skip = _docstrings_and_types(tree)
    raw = source.encode()
    starts = [0]
    for text in raw.splitlines(keepends=True):
        starts.append(starts[-1] + len(text))
    out: dict[str, Mutant] = {}

    def span(node: ast.AST) -> tuple[int, int]:
        return (starts[node.lineno - 1] + node.col_offset,
                starts[node.end_lineno - 1] + node.end_col_offset)

    def add(node: ast.AST, kind: str, new: str) -> None:
        a, b = span(node)
        mutated = (raw[:a] + new.encode() + raw[b:]).decode()
        try:
            changed = ast.dump(ast.parse(mutated)) != ast.dump(tree)
        except SyntaxError:
            return
        if changed:
            before = raw[a:b].decode()
            out.setdefault(mutated, Mutant(file, node.lineno, kind, before, new, mutated))

    for node in ast.walk(tree):
        if node in skip or getattr(node, "lineno", None) not in lines:
            continue
        code = ast.unparse
        if isinstance(node, ast.Compare):
            for i, op in enumerate(node.ops):
                for new in FLIP.get(type(op), []):
                    sides = [node.left, *node.comparators]
                    ops = [FLIP_TEXT[type(o)] for o in node.ops]
                    ops[i] = new
                    text = f"({code(sides[0])})" + "".join(
                        f" {o} ({code(s)})" for o, s in zip(ops, sides[1:], strict=True)
                    )
                    add(node, "flip comparison", f"({text})")
        elif isinstance(node, ast.BoolOp):
            word = " or " if isinstance(node.op, ast.And) else " and "
            add(node, "swap and/or", "(" + word.join(f"({code(v)})" for v in node.values) + ")")
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            add(node, "drop not", f"({code(node.operand)})")
        elif isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                add(node, "flip bool", str(not node.value))
            elif isinstance(node.value, (int, float)):
                add(node, "constant +1", repr(node.value + 1))
                add(node, "constant -1", repr(node.value - 1))
        elif isinstance(node, ast.Return) and node.value is not None:
            add(node, "return None", "return None")
        elif isinstance(node, (ast.Raise, ast.AugAssign)) or (
            isinstance(node, (ast.Assign, ast.Expr))
        ):
            add(node, "delete statement", "pass")
        elif isinstance(node, ast.If):
            add(node.test, "condition True", "True")
            add(node.test, "condition False", "False")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            body = [s for s in node.body if s not in skip]
            if len(body) > 1:
                indent = " " * body[0].col_offset
                a, _ = span(body[0])
                mutated = (raw[:a] + f"return None\n{indent}".encode() + raw[a:]).decode()
                out.setdefault(mutated, Mutant(
                    file, node.lineno, "early return", f"def {node.name}", "return None", mutated))
    return sorted(out.values(), key=lambda m: (m.line, m.kind, m.after))


FLIP_TEXT = {
    ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!=",
    ast.Is: "is", ast.IsNot: "is not", ast.In: "in", ast.NotIn: "not in",
}


def sample(all_mutants: list[Mutant], limit: int) -> list[Mutant]:
    """Evenly spaced and deterministic."""
    if len(all_mutants) <= limit:
        return all_mutants
    step = len(all_mutants) / limit
    return [all_mutants[int(i * step)] for i in range(limit)]


def mutate_task(task_dir: Path) -> MutationReport:
    """Run the task's feature tests against each mutant in the task image."""
    tests = task_dir / "tests"
    patch = task_dir / "solution" / "feature.patch"
    image = docker_utils.build(task_dir / "environment", f"tf-{task_dir.name}".lower())
    report = MutationReport()
    with Container(image) as c:
        target = _install_test(c, next(tests.glob("test_task*.py")))
        if error := _apply(c, patch):
            raise DockerError(error)
        outcomes, out = c.pytest(target)
        if not outcomes or set(outcomes.values()) != {"passed"}:
            raise DockerError(f"tests must pass before mutation:\n{out[-2000:]}")
        sources = {}
        found: list[Mutant] = []
        for file, lines in sorted(added_line_numbers(patch.read_text()).items()):
            sources[file] = c.exec("cat", f"/app/{file}", check=True).out
            found += mutants(file, sources[file], lines)
        for m in sample(found, load()["mutation"]["mutants_per_task"]["max"]):
            _write(c, m.file, m.source)
            try:
                outcomes, _ = c.pytest(target, "-x", timeout=120)
                killed = set(outcomes.values()) != {"passed"}
            except DockerError:  # Hung or broke pytest.
                killed = True
            (report.killed if killed else report.survived).append(m)
            _write(c, m.file, sources[m.file])
    return report


def _write(c: Container, file: str, source: str) -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "f.py"
        path.write_text(source)
        path.chmod(0o644)
        c.copy_in(path, f"/app/{file}")
    # A same-second, same-size rewrite could otherwise be served from a stale .pyc.
    c.exec("find", "/app/src", "-name", "*.pyc", "-delete", check=True)
