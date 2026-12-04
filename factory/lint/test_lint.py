"""AST rules for generated tests (CLAUDE.md section 8)."""
import ast
import re

BANNED_MODULES = {
    "aiohttp", "ftplib", "http", "httpx", "inspect", "multiprocessing", "random",
    "requests", "secrets", "socket", "subprocess", "time", "urllib", "uuid",
}
WALL_CLOCK = {"now", "utcnow", "today"}
BANNED_MARKS = {"skip", "skipif", "xfail"}
FILE_READS = {"open", "read_text", "read_bytes"}


def _dotted(node: ast.AST) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def new_names(spec: dict) -> set[str]:
    """Top-level click names the spec introduces, e.g. {"Duration"}."""
    return {
        m for api in spec["public_api"] for m in re.findall(r"\bclick\.([A-Za-z]\w*)", api)
    } - set(spec.get("existing_names", []))


def _template_regex(message: str) -> str:
    return "".join(
        ".*" if part.startswith("{") else re.escape(part)
        for part in re.split(r"(\{[^{}]*\})", message)
    )


def _literal(node: ast.AST) -> str | None:
    """A string or f-string; interpolated parts become a placeholder."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            v.value if isinstance(v, ast.Constant) else "\x00" for v in node.values
        )
    return None


def _asserts_something(func: ast.AST) -> bool:
    for node in ast.walk(func):
        if isinstance(node, ast.Assert):
            return True
        if isinstance(node, ast.Call):
            name = _dotted(node.func)
            if name in ("pytest.raises", "pytest.warns") or name.startswith("assert_"):
                return True
    return False


def _is_constant(node: ast.AST) -> bool:
    if isinstance(node, (ast.Tuple, ast.List)):
        return all(_is_constant(e) for e in node.elts)
    if isinstance(node, ast.UnaryOp):
        return _is_constant(node.operand)
    return isinstance(node, ast.Constant)


def _parametrize_problem(call: ast.Call) -> str | None:
    ids = next((k.value for k in call.keywords if k.arg == "ids"), None)
    if ids is not None:
        static = isinstance(ids, (ast.List, ast.Tuple)) and all(
            isinstance(e, ast.Constant) and isinstance(e.value, str) for e in ids.elts
        )
        return None if static else "parametrize ids must be a list of string literals"
    if len(call.args) < 2 or not _is_constant(call.args[1]):
        return "parametrize with non-literal values needs explicit ids"
    return None


def lint_tests(source: str, spec: dict) -> list[str]:
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return [f"line {e.lineno}: syntax error: {e.msg}"]
    errors: list[str] = []
    known = set(spec["behaviours"])
    fresh = new_names(spec)
    allowed = [_template_regex(m) for m in spec["exact_messages"]]
    allowed += [re.escape(m) for m in spec.get("existing_messages", [])]

    def err(node: ast.AST, text: str) -> None:
        errors.append(f"line {getattr(node, 'lineno', 1)}: {text}")

    # Code that runs at import: everything outside function bodies.
    stack: list[ast.AST] = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            stack += [*node.decorator_list, *node.args.defaults]
            stack += [d for d in node.args.kw_defaults if d]
            continue
        if isinstance(node, ast.Lambda):
            continue
        if isinstance(node, ast.Attribute) and _dotted(node) in {f"click.{n}" for n in fresh}:
            err(node, f"click.{node.attr} is new; use it inside test bodies only")
        stack += ast.iter_child_nodes(node)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
            if modules[0].split(".")[0] == "click":
                for a in node.names:
                    if a.name in fresh:
                        err(node, f"do not import the new name {a.name}; use click.{a.name}")
                    if a.name.startswith("_"):
                        err(node, f"private click name {a.name}")
        else:
            modules = []
        for m in modules:
            if m.split(".")[0] in BANNED_MODULES:
                err(node, f"module {m} is not allowed")
            if m.split(".")[0] == "click" and any(p.startswith("_") for p in m.split(".")):
                err(node, f"private click module {m}")

        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_") and not node.attr.startswith("__"):
                err(node, f"private attribute {node.attr}")
            if node.attr in ("__code__", "__file__", "__globals__", "__dict__"):
                err(node, f"{node.attr} inspects the implementation")
        if isinstance(node, ast.Call):
            name = _dotted(node.func)
            last = name.split(".")[-1]
            if last in WALL_CLOCK and "date" in name:
                err(node, "wall clock is not allowed")
            if name in ("pytest.skip", "pytest.xfail", "pytest.importorskip"):
                err(node, f"{name} is not allowed")
            if name == "pytest.mark.parametrize":
                if problem := _parametrize_problem(node):
                    err(node, problem)
        if isinstance(node, ast.Attribute) and node.attr in BANNED_MARKS:
            if _dotted(node).startswith("pytest.mark."):
                err(node, f"{node.attr} marker is not allowed")
        if isinstance(node, ast.Assert):
            if isinstance(node.test, ast.Constant):
                err(node, "assertion on a constant")
            if isinstance(node.test, ast.BoolOp) and isinstance(node.test.op, ast.Or):
                err(node, "assert x or y is ambiguous")
            for sub in ast.walk(node.test):
                if not isinstance(sub, ast.Compare):
                    continue
                sides = [sub.left, *sub.comparators]
                # Only text compared with program output or an error message.
                if not any(
                    isinstance(s, ast.Attribute)
                    and s.attr in ("output", "stdout", "stderr", "message")
                    for s in sides
                ):
                    continue
                for side in sides:
                    text = _literal(side)
                    if text is None or len(text.split()) < 3:
                        continue
                    if not any(re.search(p, text) for p in allowed):
                        shown = text.replace("\x00", "{}")
                        err(node, f"asserted text is not in exact_messages: {shown!r}")

    used: set[str] = set()
    names: set[str] = set()
    for func in ast.walk(tree):
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not func.name.startswith("test"):
            continue
        if func.name in names:
            err(func, f"duplicate test name {func.name}")
        names.add(func.name)
        tags: list[str] = []
        for deco in func.decorator_list:
            if isinstance(deco, ast.Call) and _dotted(deco.func) == "pytest.mark.spec":
                tags += [a.value for a in deco.args if isinstance(a, ast.Constant)]
        if not tags:
            err(func, f"{func.name} has no @pytest.mark.spec tag")
        for tag in tags:
            if tag not in known:
                err(func, f"{func.name} has unknown spec id {tag}")
        used |= set(tags)
        if not _asserts_something(func):
            err(func, f"{func.name} asserts nothing")
        args = {a.arg for a in func.args.args}
        reads = [
            n for n in ast.walk(func)
            if isinstance(n, ast.Call)
            and (isinstance(n.func, ast.Name) and n.func.id == "open"
                 or isinstance(n.func, ast.Attribute) and n.func.attr in FILE_READS)
            and not _dotted(n.func).startswith("click.")
        ]
        isolated = any(
            isinstance(n, ast.Attribute) and n.attr == "isolated_filesystem"
            for n in ast.walk(func)
        )
        if reads and not isolated and "tmp_path" not in args:
            err(reads[0], f"{func.name} reads files without tmp_path")
    for missing in sorted(known - used, key=lambda b: (len(b), b)):
        errors.append(f"behaviour {missing} has no test")
    if not names:
        errors.append("no tests found")
    return sorted(set(errors))
