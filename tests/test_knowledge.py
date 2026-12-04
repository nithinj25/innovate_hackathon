import pytest

from factory.knowledge.l0_map import CodeMap
from factory.knowledge.l3_history import features, parse_changes
from factory.knowledge.tools import Toolbox
from factory.quality.diversity import compare
from factory.quality.mutate import added_line_numbers, mutants, sample
from factory.repo import Repo


@pytest.fixture
def tree(tmp_path):
    src = tmp_path / "src/click"
    src.mkdir(parents=True)
    (src / "__init__.py").write_text("from .core import Option as Option\n")
    (src / "core.py").write_text(
        "import typing as t\nX: int = 1\n\nclass Option(Base):\n    name = 'o'\n\n"
        "    @property\n    def prompt(self, a: int = 1, *, b) -> str:\n        return 'secret'\n\n"
        "    def _hidden(self): ...\n\nif t.TYPE_CHECKING:\n    class Info: ...\n"
    )
    return tmp_path


def test_map(tree):
    code = CodeMap(tree)
    for name in ("click.core.Option", "click.Option", "click.Option.prompt", "click.core.X",
                 "click.core.Info"):
        assert code.symbol_exists(name), name
    for name in ("click.Nope", "click.Option.nope", "Option", "click.core.Option.prompt.x"):
        assert not code.symbol_exists(name), name
    text = code.outline("src/click/core.py")
    assert "def prompt(self, a: int=1, *, b) -> str" in text
    assert "secret" not in code.text and "_hidden" not in text
    assert "_hidden" in code.outline("src/click/core.py", private=True)
    assert code.source("click.Option.prompt").startswith("    @property")


def test_toolbox_reads(tree):
    (tree / "big.txt").write_text("\n".join(f"l{i}" for i in range(1, 401)))
    (tree.parent / "outside.txt").write_text("x")
    box = Toolbox(Repo(tree, "HEAD"), CodeMap(tree), None, "HEAD")
    assert "[truncated: lines 151-400 of 400 not shown]" in box.read_file("big.txt")
    assert box.read_file("big.txt", 399).splitlines() == ["399: l399", "400: l400"]
    assert "truncated" not in box.read_file("big.txt", 1, 10)
    assert "no lines" in box.read_file("big.txt", 900)
    assert box.read_file("../outside.txt").startswith("no such file")
    assert "does not exist" in box.find_symbol("click.Nope")
    assert [t.name for t in box.tools()] == [
        "outline", "find_symbol", "read_file", "grep", "check_upstream", "run_probe"]


def test_parse_changes():
    entries = parse_changes(
        "## Version 2.0\n\nUnreleased\n\n- Add {func}`foo`, a\n  helper. {issue}`1` {pr}`2`\n"
        "- Fix a crash.\n\n## Version 1.0\n\n- {class}`Path` accepts a new `x` argument.\n"
    )
    assert [(e.version, e.text) for e in entries] == [
        ("2.0", "Add `foo`, a helper."), ("2.0", "Fix a crash."),
        ("1.0", "`Path` accepts a new `x` argument.")]
    assert [e.text[:3] for e in features(entries)] == ["Add", "`Pa"]


PATCH = """diff --git a/src/click/a.py b/src/click/a.py
--- a/src/click/a.py
+++ b/src/click/a.py
@@ -1,3 +1,4 @@
 one
-two
+TWO
+--- three
 four
@@ -10 +11,2 @@ ctx
 ten
+eleven
"""


def test_added_line_numbers():
    assert added_line_numbers(PATCH) == {"src/click/a.py": {2, 3, 12}}


SOURCE = '''def f(a: int = 1, b=2):
    """Doc 5."""
    if a < b and not a:
        x = "é"; y = 3
        return y
    raise ValueError(a)
'''


def test_mutants():
    found = mutants("f.py", SOURCE, set(range(1, 7)))
    kinds = {m.kind for m in found}
    assert {"flip comparison", "swap and/or", "drop not", "constant +1", "constant -1",
            "return None", "delete statement", "condition True", "condition False",
            "early return"} <= kinds
    assert len({m.source for m in found}) == len(found)
    for m in found:
        compile(m.source, "f.py", "exec")
        assert '"""Doc 5."""' in m.source
    assert {m.line for m in mutants("f.py", SOURCE, {5})} == {5}
    assert mutants("f.py", SOURCE, {2}) == []


def test_sample_is_even_and_deterministic():
    assert sample(list(range(100)), 4) == [0, 25, 50, 75]
    assert sample([1, 2], 4) == [1, 2]


def test_compare():
    t = {"category": "a", "files": {"src/click/__init__.py", "x"}, "symbols": {"f"}, "text": "alpha beta"}
    u = {**t, "category": "b", "symbols": {"g"}, "text": "alpha gamma"}
    (p,) = compare({"t": t, "u": u})
    assert not p.same_category and p.shared_files == ["x"] and p.shared_symbols == []
    assert p.text_similarity == 0.33
