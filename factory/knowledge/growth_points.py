"""Growth points: places where the code is likely to grow, found mechanically (no model).

DISCOVERY_UPGRADE.md Part A. Each extractor returns GrowthPoints with verbatim evidence
(file, line, text). Heuristics:

- asymmetry: a class lacks an __init__ parameter or public method that >= N of its siblings
  (same direct base class) have, and that the common base does not provide.
- generalisation: a public function hard-codes a literal that shapes behaviour (separator,
  number, prefix, short output text) in its body; signature defaults are already
  configurable, so they are excluded.
- composition_gap: a `raise` whose message says two things cannot be combined, guarded by a
  condition on >= 2 names.
- stated_limitation: docs, comments or docstrings that say something is not supported,
  currently impossible, a TODO, a workaround...
- recipe: a docs code block that subclasses a package class and overrides its methods. A
  risk list for novelty ("build the documented recipe in"), not an idea source by default.

Ranking: trend weight (share of changelog features naming the module and the top-level
class), interaction degree (approximate name-based call graph, log scale), evidence count;
weights in config. Generalisation points made only of messages are scored down.
"""
import ast
import builtins
import hashlib
import io
import json
import math
import re
import textwrap
import tokenize
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from ..config import load
from ..schemas import EvidenceLine, GrowthPoint

BUILTINS = set(dir(builtins)) | {"self", "cls", "None", "True", "False"}
IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
LOG_CALLS = {"debug", "info", "warning", "warn", "log", "error", "exception"}
KEY_CALLS = {"getattr", "hasattr", "setattr", "delattr", "isinstance", "get", "pop",
             "setdefault", "encode", "decode", "cast"}
# Comparisons with these describe the platform, not behaviour a user could configure.
PLATFORM = {"name", "platform"}
FENCE = re.compile(r"^\s*(```+|~~~+)\s*(\S*)\s*(\S*)")
# reStructuredText directive and option lines inside {eval-rst} blocks.
RST_DIRECTIVE = re.compile(r"^\s*(\.\. [\w:-]+::.*|:[\w-]+:.*)$")
DOC_REF = re.compile(r"(?:`~?|\b)((?:[A-Za-z_]\w*\.)*[A-Z_a-z]\w*)(?:\(\))?`?")
SKIP_DOCS = {"changes.md", "license.md", "contributing.md", "contrib.md"}


def _public(qualname: str) -> bool:
    parts = qualname.split(".")[1:]
    return not any(p.startswith("_") and not (p.startswith("__") and p.endswith("__"))
                   for p in parts)


@dataclass
class ClassInfo:
    qualname: str
    module: "Module"
    node: ast.ClassDef
    bases: list[str] = field(default_factory=list)
    names: dict[str, int] = field(default_factory=dict)  # public param/method -> line


@dataclass
class Module:
    file: str
    name: str
    tree: ast.Module
    lines: list[str]


class Package:
    """AST view of `<root>/src/<package>` plus `<root>/docs`."""

    def __init__(self, root: Path, package: str, doc_suffixes: tuple[str, ...] = (".md",)):
        """*doc_suffixes*: docs formats to read; old releases (backtest) use ".rst"."""
        self.root, self.package = Path(root), package
        self.doc_suffixes = doc_suffixes
        self.modules: list[Module] = []
        self.symbols: dict[str, tuple[ast.AST, Module]] = {}
        for path in sorted((self.root / "src" / package).rglob("*.py")):
            file = str(path.relative_to(self.root))
            name = file.removeprefix("src/").removesuffix(".py").replace("/", ".")
            name = name.removesuffix(".__init__")
            text = path.read_text()
            m = Module(file, name, ast.parse(text), text.splitlines())
            self.modules.append(m)
            self._walk(m.tree, name, m)
        self.by_short: dict[str, list[str]] = defaultdict(list)
        for q in self.symbols:
            self.by_short[q.rsplit(".", 1)[-1]].append(q)
        self.classes = {q: self._class_info(q) for q, (n, _) in self.symbols.items()
                        if isinstance(n, ast.ClassDef)}

    def _walk(self, parent: ast.AST, prefix: str, m: Module) -> None:
        for node in getattr(parent, "body", []):
            if isinstance(node, ast.If):
                self._walk(node, prefix, m)
                self._walk(ast.Module(node.orelse, []), prefix, m)
            elif isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                q = f"{prefix}.{node.name}"
                self.symbols[q] = (node, m)
                if isinstance(node, ast.ClassDef):
                    self._walk(node, q, m)

    def module_of(self, qualname: str) -> Module | None:
        hit = self.symbols.get(qualname)
        return hit[1] if hit else None

    def resolve_class(self, expr: ast.expr, near: Module) -> str | None:
        """A base-class expression (Name, a.b.Name) -> a class qualname in the package."""
        name = expr.attr if isinstance(expr, ast.Attribute) else getattr(expr, "id", None)
        if name is None:
            return None
        found = [q for q in self.by_short.get(name, [])
                 if isinstance(self.symbols[q][0], ast.ClassDef)]
        same = [q for q in found if self.symbols[q][1] is near]
        return (same or found or [None])[0]

    def resolve_name(self, dotted: str) -> str | None:
        """`pkg.Option`, `Context.invoke` or `Option` -> qualname, when unambiguous."""
        parts = [p for p in dotted.split(".") if p != self.package]
        if not parts:
            return None
        tail = ".".join(parts)
        found = [q for q in self.symbols if q == dotted or q.endswith("." + tail)]
        public = [q for q in found if _public(q)]
        found = public or found
        return found[0] if len(found) == 1 else None

    def _class_info(self, q: str) -> ClassInfo:
        node, m = self.symbols[q]
        info = ClassInfo(q, m, node, [b for b in (self.resolve_class(e, m) for e in node.bases) if b])
        for item in node.body:
            if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if item.name == "__init__":
                a = item.args
                for arg in [*a.posonlyargs, *a.args, *a.kwonlyargs]:
                    if arg.arg not in ("self", "cls") and not arg.arg.startswith("_"):
                        info.names.setdefault(arg.arg, arg.lineno)
            elif not item.name.startswith("_"):
                info.names.setdefault(item.name, item.lineno)
        return info

    def effective(self, q: str, seen: frozenset = frozenset()) -> set[str]:
        """Public names of a class and its ancestors inside the package."""
        info = self.classes.get(q)
        if info is None or q in seen:
            return set()
        names = set(info.names)
        for b in info.bases:
            names |= self.effective(b, seen | {q})
        return names

    def docs(self) -> list[tuple[str, list[str]]]:
        root = self.root / "docs"
        out = []
        paths = sorted(p for suffix in self.doc_suffixes for p in root.rglob(f"*{suffix}")) \
            if root.is_dir() else []
        for path in paths:
            if path.name.rsplit(".", 1)[0] + ".md" not in SKIP_DOCS:
                out.append((str(path.relative_to(self.root)), path.read_text().splitlines()))
        return out


def _ev(m: Module | str, line: int, lines: list[str] | None = None) -> EvidenceLine:
    if isinstance(m, Module):
        return EvidenceLine(source=m.file, line=line, text=m.lines[line - 1].strip())
    return EvidenceLine(source=m, line=line, text=lines[line - 1].strip())


def _point(heuristic: str, primary: str, related: list[str], evidence: list[EvidenceLine],
           summary: str, risk: str = "low") -> GrowthPoint:
    return GrowthPoint(id="", heuristic=heuristic, primary_symbol=primary,
                       related_symbols=sorted(set(related) - {primary}), evidence=evidence,
                       summary=summary, trend_weight=0.0, interaction_degree=0,
                       novelty_risk=risk)


# ---- A1 asymmetry ---------------------------------------------------------------------

def asymmetry(pkg: Package) -> list[GrowthPoint]:
    need = load()["growth_points"]["asymmetry_min_siblings"]
    groups: dict[str, list[str]] = defaultdict(list)
    for q, info in pkg.classes.items():
        if _public(q):
            for b in info.bases:
                groups[b].append(q)
    points = []
    for base, sibs in sorted(groups.items()):
        if len(sibs) < 2:
            continue
        threshold = min(need, len(sibs) - 1)
        provided = pkg.effective(base)
        have = {s: pkg.effective(s) for s in sibs}
        for target in sibs:
            missing: dict[str, list[str]] = {}
            for name in sorted(set().union(*have.values()) - have[target] - provided):
                owners = sorted(s for s in sibs if name in pkg.classes[s].names)
                if len(owners) >= threshold:
                    missing[name] = owners
            if not missing:
                continue
            evidence = []
            for name, owners in missing.items():
                info = pkg.classes[owners[0]]
                evidence.append(_ev(info.module, info.names[name]))
            short = target.rsplit(".", 1)[-1]
            owners_all = sorted({o for v in missing.values() for o in v})
            points.append(_point(
                "asymmetry", target, [base, *owners_all], evidence,
                f"{short} lacks {', '.join(list(missing)[:6])} that its siblings "
                f"{', '.join(o.rsplit('.', 1)[-1] for o in owners_all[:4])} have"))
    return points


# ---- A2 generalisation ----------------------------------------------------------------

def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _literal_ok(node: ast.Constant, parents: dict, trivial: set) -> bool:
    v = node.value
    if isinstance(v, bool) or v is None:
        return False
    if isinstance(v, (int, float)):
        if v in trivial:
            return False
    elif isinstance(v, str):
        if not v or (IDENTIFIER.match(v) and len(v) > 2):
            return False
    else:
        return False
    child, parent = node, parents.get(node)
    while parent is not None:
        if isinstance(parent, (ast.Raise, ast.Assert, ast.JoinedStr, ast.Slice)):
            return False
        if isinstance(parent, ast.Compare) and any(
                isinstance(s, ast.Attribute) and s.attr in PLATFORM
                for s in [parent.left, *parent.comparators]):
            return False
        if isinstance(parent, ast.Subscript) and child is parent.slice:
            return False
        if isinstance(parent, ast.Dict) and child in parent.keys:
            return False
        if isinstance(parent, ast.Call):
            fn = parent.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
            if name in LOG_CALLS or name in KEY_CALLS:
                return False
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
            break
        child, parent = parent, parents.get(parent)
    return True


def generalisation(pkg: Package) -> list[GrowthPoint]:
    cfg = load()["growth_points"]
    allowed, trivial = set(cfg["output_modules"]), set(cfg["trivial_numbers"])
    points = []
    for q, (node, m) in pkg.symbols.items():
        if isinstance(node, ast.ClassDef) or not _public(q):
            continue
        if m.name.rsplit(".", 1)[-1] not in allowed:
            continue
        body = node.body
        if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant):
            body = body[1:]  # docstring
        inner = {id(n) for stmt in body for n in ast.walk(stmt)
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
        parents = _parents(node)
        found: dict[int, list] = {}
        for stmt in body:
            for n in ast.walk(stmt):
                if isinstance(n, ast.Constant) and _literal_ok(n, parents, trivial):
                    # Literals of nested defs belong to those defs, not this one.
                    p = parents.get(n)
                    while p is not None and p is not node and id(p) not in inner:
                        p = parents.get(p)
                    if p is node:
                        found.setdefault(n.lineno, []).append(n.value)
        if not found:
            continue
        values = [v for line in sorted(found) for v in found[line]]
        cls = q.rsplit(".", 1)[0]
        point = _point(
            "generalisation", q, [cls] if cls in pkg.classes else [],
            [_ev(m, line) for line in sorted(found)][:8],
            f"{q.split('.', 1)[1]} hard-codes {', '.join(repr(v) for v in values[:5])}")
        point.message_only = all(isinstance(v, str) and len(v.split()) >= cfg["message_words"]
                                 for v in values)
        points.append(point)
    return points


# ---- A3 composition gaps ---------------------------------------------------------------

def _message(exc: ast.expr | None) -> str:
    if not isinstance(exc, ast.Call) or not exc.args:
        return ""
    arg = exc.args[0]
    while True:
        if isinstance(arg, ast.Call):  # _("...") or "...".format(...)
            fn = arg.func
            if isinstance(fn, ast.Attribute) and fn.attr == "format":
                arg = fn.value
            elif arg.args:
                arg = arg.args[0]
            else:
                return ""
        elif isinstance(arg, ast.BinOp):
            arg = arg.left
        else:
            break
    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
        return arg.value
    if isinstance(arg, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in arg.values)
    return ""


def _names(test: ast.expr) -> set[str]:
    out = set()
    for n in ast.walk(test):
        if isinstance(n, ast.Name) and n.id not in BUILTINS:
            out.add(n.id)
        elif isinstance(n, ast.Attribute):
            out.add(n.attr)
    return out


def composition_gaps(pkg: Package) -> list[GrowthPoint]:
    cfg = load()["growth_points"]
    words = re.compile("|".join(rf"\b{re.escape(w)}\b" for w in cfg["composition_words"]), re.I)
    points = []
    for q, (node, m) in pkg.symbols.items():
        if isinstance(node, ast.ClassDef):
            continue
        parents = _parents(node)
        evidence, names_all, messages = [], set(), []
        for n in ast.walk(node):
            if not isinstance(n, ast.Raise):
                continue
            text = _message(n.exc)
            if not text or not words.search(text):
                continue
            guard = parents.get(n)
            while guard is not None and not isinstance(guard, ast.If) and guard is not node:
                guard = parents.get(guard)
            if not isinstance(guard, ast.If):
                continue
            names = _names(guard.test)
            if len(names) < cfg["min_condition_names"]:
                continue
            evidence += [_ev(m, guard.lineno), _ev(m, n.lineno)]
            names_all |= names
            messages.append(text)
        if evidence:
            cls = q.rsplit(".", 1)[0]
            points.append(_point(
                "composition_gap", q, [cls] if cls in pkg.classes else [], evidence[:8],
                f"{q.split('.', 1)[1]}: {', '.join(sorted(names_all)[:4])} cannot be "
                f"combined: {messages[0][:100]!r}"))
    return points


# ---- A4 stated limitations -------------------------------------------------------------

def _limitation_pattern() -> re.Pattern:
    words = load()["growth_points"]["limitation_words"]
    upper = [w for w in words if w.isupper()]
    lower = [w for w in words if not w.isupper()]
    return re.compile("|".join([*(rf"\b{w}\b" for w in upper),
                                *(rf"(?i:\b{re.escape(w)}\b)" for w in lower)]))


def _enclosing(pkg: Package, m: Module, line: int) -> str | None:
    best = None
    for q, (node, mod) in pkg.symbols.items():
        if mod is m and node.lineno <= line <= node.end_lineno:
            if best is None or node.lineno >= pkg.symbols[best][0].lineno:
                best = q
    return best


def stated_limitations(pkg: Package) -> list[GrowthPoint]:
    pattern = _limitation_pattern()
    hits: dict[str, list[EvidenceLine]] = defaultdict(list)
    for m in pkg.modules:
        doc_lines = set()
        for n in ast.walk(m.tree):
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                first = n.body[0] if n.body else None
                if isinstance(first, ast.Expr) and isinstance(getattr(first, "value", None), ast.Constant):
                    doc_lines |= set(range(first.lineno, first.end_lineno + 1))
        comment_lines = {t.start[0] for t in tokenize.generate_tokens(
            io.StringIO("\n".join(m.lines) + "\n").readline) if t.type == tokenize.COMMENT}
        for line in sorted(doc_lines | comment_lines):
            text = m.lines[line - 1]
            if line in comment_lines:
                text = text[text.index("#"):]
            if pattern.search(text):
                hits[_enclosing(pkg, m, line) or m.name].append(_ev(m, line))
    for file, lines in pkg.docs():
        in_fence = False
        for i, text in enumerate(lines, 1):
            if FENCE.match(text):
                in_fence = not in_fence
                continue
            if in_fence or not pattern.search(text):
                continue
            start = i
            while start > 1 and lines[start - 2].strip():
                start -= 1
            end = i
            while end < len(lines) and lines[end].strip():
                end += 1
            paragraph = " ".join(lines[start - 1:end])
            target = None
            for ref in DOC_REF.findall(paragraph):
                if "." in ref or ref[:1].isupper():
                    target = pkg.resolve_name(ref)
                    if target:
                        break
            hits[target or f"docs:{file}"].append(_ev(file, i, lines))
    points = []
    for primary, evidence in hits.items():
        cls = primary.rsplit(".", 1)[0]
        points.append(_point(
            "stated_limitation", primary, [cls] if cls in pkg.classes else [], evidence[:8],
            f"{primary}: {evidence[0].text[:120]}"))
    return points


# ---- A5 recipes ------------------------------------------------------------------------

def _code_blocks(lines: list[str]) -> list[tuple[int, str]]:
    """(first line number, code) of each python fenced block, including {eval-rst} blocks
    (e.g. `.. click:example::`), whose directive lines are blanked so line numbers hold."""
    blocks, start, info, buf = [], 0, "", []
    for i, text in enumerate(lines, 1):
        m = FENCE.match(text)
        if m and not start:
            start, info, buf = i + 1, f"{m.group(2)} {m.group(3)}".lower(), []
        elif m and start:
            words = set(re.findall(r"[\w-]+", info))
            if not words or words & {"python", "py", "eval-rst"}:
                code = [("" if RST_DIRECTIVE.match(x) else x) for x in buf]
                blocks.append((start, "\n".join(code)))
            start = 0
        elif start:
            buf.append(text)
    return blocks


RST_CODE = re.compile(r"^(\s*)(\.\. (code-block|code|sourcecode|click:example)::\s*(\w*)|.*::\s*$)")


def _rst_blocks(lines: list[str]) -> list[tuple[int, str]]:
    """(first line number, code) of reStructuredText code blocks: `.. code-block:: python`,
    `.. click:example::` and literal `::` paragraphs. Option lines (`:caption: x`) and other
    lines are blanked so that line numbers hold."""
    blocks, i = [], 0
    while i < len(lines):
        m = RST_CODE.match(lines[i])
        lang = (m.group(4) or "") if m and m.group(3) else ""
        if not m or (m.group(3) in ("code-block", "code", "sourcecode") and lang
                     and lang not in ("python", "py", "python3")):
            i += 1
            continue
        indent, start, buf, j = len(m.group(1)), i + 2, [], i + 1
        while j < len(lines) and (not lines[j].strip()
                                  or len(lines[j]) - len(lines[j].lstrip()) > indent):
            buf.append("" if re.match(r"^\s*:[\w-]+:", lines[j]) and not buf else lines[j])
            j += 1
        if any(x.strip() for x in buf):
            blocks.append((start, "\n".join(buf)))
        i = j
    return blocks


def recipes(pkg: Package) -> list[GrowthPoint]:
    points: dict[str, GrowthPoint] = {}
    for file, lines in pkg.docs():
        found = _rst_blocks(lines) if file.endswith(".rst") else _code_blocks(lines)
        for start, code in found:
            try:
                tree = ast.parse(textwrap.dedent(code))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.ClassDef):
                    continue
                for base_expr in node.bases:
                    base = pkg.resolve_class(base_expr, near=None)
                    if base is None:
                        continue
                    methods = {n.name for n in pkg.classes[base].node.body
                               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
                    for anc in pkg.classes[base].bases:
                        methods |= {n.name for n in pkg.classes[anc].node.body
                                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
                    overrides = [n for n in node.body
                                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                                 and n.name in methods]
                    if not overrides:
                        continue
                    evidence = [_ev(file, start + node.lineno - 1, lines)]
                    evidence += [_ev(file, start + n.lineno - 1, lines) for n in overrides]
                    p = points.get(base)
                    if p is None:
                        points[base] = _point(
                            "recipe", base, [f"{base}.{n.name}" for n in overrides], evidence,
                            f"docs ({file}) subclass {base.rsplit('.', 1)[-1]} and override "
                            f"{', '.join(n.name for n in overrides)}", risk="high")
                    else:
                        p.evidence += evidence
                        p.related_symbols = sorted(set(p.related_symbols)
                                                   | {f"{base}.{n.name}" for n in overrides})
    return list(points.values())


# ---- A6 / A7 / A8: trend, degree, rank --------------------------------------------------

CODE_REF = re.compile(r"`([A-Za-z_][\w.]*)(?:\(\))?`")


def _top(q: str) -> str:
    """click.core.Option.get_help_spec -> click.core.Option (module-level symbol)."""
    return ".".join(q.split(".")[:3])


def trend_weights(pkg: Package, features: list[dict]) -> tuple[dict[str, float], dict[str, float]]:
    """(module short name -> 0..1, top-level symbol -> 0..1) from labelled changelog features.

    A feature counts for the symbols it names in backticks (resolved in the package); one
    that names none counts for its category's modules (`module_categories`). Each feature
    adds 1 in total, shared between its targets.
    """
    mapping = load()["growth_points"]["module_categories"]
    modules: dict[str, float] = defaultdict(float)
    symbols: dict[str, float] = defaultdict(float)
    for f in features:
        if not f.get("category"):
            continue
        targets = {q for ref in CODE_REF.findall(f["text"]) if (q := pkg.resolve_name(ref))}
        if targets:
            for q in targets:
                modules[_module_short(q)] += 1 / len(targets)
                symbols[_top(q)] += 1 / len(targets)
        else:
            mods = [m for m, cats in mapping.items() if f["category"] in cats]
            for m in mods:
                modules[m] += 1 / len(mods)

    def norm(d: dict[str, float]) -> dict[str, float]:
        top = max(d.values(), default=0) or 1
        return {k: round(v / top, 4) for k, v in d.items()}

    return norm(modules), norm(symbols)


def categories_of(qualname: str) -> list[str]:
    """Task categories a symbol belongs to: longest `symbol_categories` prefix, else its
    module's `module_categories`; [] for docs-only points and unmapped modules."""
    cfg = load()["growth_points"]
    hits = [k for k in cfg.get("symbol_categories", {}) if qualname.startswith(k)]
    if hits:
        return cfg["symbol_categories"][max(hits, key=len)]
    return cfg["module_categories"].get(_module_short(qualname), [])


def load_features(l3_file: Path) -> list[dict]:
    return json.loads(l3_file.read_text())


class CallGraph:
    """Approximate, name-based: S references T if T's short name occurs in S's body."""

    def __init__(self, pkg: Package):
        self.pkg = pkg
        self.refs = {q: _names(node) for q, (node, _) in pkg.symbols.items()}

    def _short_ok(self, q: str) -> bool:
        return len(self.pkg.by_short[q.rsplit(".", 1)[-1]]) == 1

    def degree(self, q: str) -> int:
        if q not in self.pkg.symbols:
            return 0
        short = q.rsplit(".", 1)[-1]
        owner = q.rsplit(".", 1)[0]
        owner_short = owner.rsplit(".", 1)[-1]
        linked = set()
        for other, names in self.refs.items():
            if other == q or other.startswith(q + ".") or q.startswith(other + "."):
                continue
            # callers
            if short in names and (self._short_ok(q) or owner_short in names):
                linked.add(other)
            # callees
            o_short = other.rsplit(".", 1)[-1]
            if o_short in self.refs[q] and self._short_ok(other):
                linked.add(other)
        return len(linked)


def _module_short(q: str) -> str:
    parts = q.split(".")
    return parts[1] if len(parts) > 1 else ""


def rank(points: list[GrowthPoint], pkg: Package, features: list[dict]) -> list[GrowthPoint]:
    cfg = load()["growth_points"]
    merged: dict[tuple[str, str], GrowthPoint] = {}
    for p in points:
        key = (p.heuristic, p.primary_symbol)
        if key in merged:
            old = merged[key]
            seen = {(e.source, e.line) for e in old.evidence}
            old.evidence += [e for e in p.evidence if (e.source, e.line) not in seen]
            old.related_symbols = sorted(set(old.related_symbols) | set(p.related_symbols))
        else:
            merged[key] = p
    by_module, by_symbol = trend_weights(pkg, features)
    split = cfg["trend_split"]
    graph = CallGraph(pkg)
    out = list(merged.values())
    for p in out:
        p.trend_weight = round(split["module"] * by_module.get(_module_short(p.primary_symbol), 0.0)
                               + split["symbol"] * by_symbol.get(_top(p.primary_symbol), 0.0), 4)
        p.interaction_degree = graph.degree(p.primary_symbol)
        first = p.evidence[0].text if p.evidence else ""
        p.id = hashlib.sha256(f"{p.heuristic}|{p.primary_symbol}|{first}".encode()).hexdigest()[:12]
    # Log scale: a few central classes (Context) would otherwise swamp everything.
    max_deg = math.log1p(max((p.interaction_degree for p in out), default=0)) or 1
    max_ev = max((len(p.evidence) for p in out), default=0) or 1
    w = cfg["weights"]
    for p in out:
        score = (w["trend"] * p.trend_weight
                 + w["degree"] * math.log1p(p.interaction_degree) / max_deg
                 + w["evidence"] * len(p.evidence) / max_ev)
        if p.message_only:
            score *= cfg["message_only_factor"]
        p.score = round(score, 4)
    return sorted(out, key=lambda p: (-p.score, p.id))


EXTRACTORS = {"asymmetry": asymmetry, "generalisation": generalisation,
              "composition_gap": composition_gaps, "stated_limitation": stated_limitations,
              "recipe": recipes}


def extract(root: Path, package: str, features: list[dict]) -> list[GrowthPoint]:
    pkg = Package(root, package)
    points = [p for fn in EXTRACTORS.values() for p in fn(pkg)]
    return rank(points, pkg, features)


def render(points: list[GrowthPoint]) -> str:
    top_n = load()["growth_points"]["top_n"]

    def row(p: GrowthPoint) -> str:
        ev = "<br>".join(f"`{e.source}:{e.line}` {e.text[:90].replace('|', '\\|')}"
                         for e in p.evidence[:2])
        return (f"| {p.score:.3f} | {p.heuristic} | `{p.primary_symbol}` | "
                f"{p.summary[:110].replace('|', '\\|')} | {p.trend_weight:.2f} | "
                f"{p.interaction_degree} | {len(p.evidence)} | {ev} |")

    head = ("| score | heuristic | primary symbol | summary | trend | degree | evidence | "
            "first evidence |\n|---|---|---|---|---|---|---|---|")
    counts = defaultdict(int)
    for p in points:
        counts[p.heuristic] += 1
    parts = ["# Growth points\n",
             "Mechanical extraction (no model). Score = weighted trend + interaction degree + "
             "evidence count; weights in config.yaml.\n",
             "| heuristic | points |\n|---|---|"
             + "".join(f"\n| {h} | {counts[h]} |" for h in EXTRACTORS),
             f"\n## Top {top_n} overall (recipes excluded: they are a novelty risk list)\n",
             head, *[row(p) for p in [p for p in points if p.heuristic != "recipe"][:top_n]]]
    for h in EXTRACTORS:
        mine = [p for p in points if p.heuristic == h]
        parts += [f"\n## {h} ({len(mine)}; top 10)\n", head, *[row(p) for p in mine[:10]]]
    return "\n".join(parts) + "\n"
