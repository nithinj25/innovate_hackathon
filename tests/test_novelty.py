"""Part D novelty gates: patch terms, the generic-word rule, BM25, verified docs quotes."""
import shutil
from pathlib import Path

import pytest

from factory.knowledge.growth_points import Package
from factory.stages import novelty as nv

FIXTURE = Path(__file__).parent / "fixtures" / "growthpkg"


@pytest.fixture
def before_after(tmp_path):
    after_root = tmp_path / "after"
    shutil.copytree(FIXTURE, after_root)
    core = after_root / "src" / "growthpkg" / "core.py"
    text = core.read_text()
    text = text.replace("def __init__(self, count=False, multiple=False, flag=False):",
                        "def __init__(self, count=False, multiple=False, flag=False, strict=False, _hidden=0):")
    text = text.replace("def use_opt():", "def use_opt(count=None):")
    text += ('\n\ndef render_all(items):\n    """A docstring that is long enough."""\n'
             '    return "a brand new message here"\n\n\ndef _private_new():\n    return 1\n')
    core.write_text(text)
    return Package(FIXTURE, "growthpkg"), Package(after_root, "growthpkg")


def test_patch_terms(before_after):
    terms = nv.patch_terms(*before_after)
    assert terms.names == {"strict": "parameter", "render_all": "function", "count": "mirrored"}
    assert terms.literals == ["a brand new message here"]


def test_name_patterns_generic_vs_specific():
    assert nv.name_patterns("render_all", "parameter") == ([r"\brender_all\b"], [])
    assert nv.name_patterns("helpGroup", "parameter") == ([r"\bhelpGroup\b"], [])
    assert nv.name_patterns("Duration", "class") == ([r"\bDuration\b"], [])
    hard, soft = nv.name_patterns("unique", "parameter")
    assert hard == [r"\bunique\s*=", r"\.unique\b", r"[\"']unique[\"']"]
    assert soft == [r"\bunique\b"]


def test_check_terms_rejects_code_hits_warns_on_prose():
    corpus = {r"\bunique\b": ["base: docs/x.md:3: values are unique"],
              r"\brender_all\b": ["upstream main: src/click/core.py:9: def render_all("],
              "a\\ brand\\ new\\ message\\ here": ["base: src/a.py:1: 'a brand new message here'"]}
    terms = nv.Terms({"unique": "parameter", "render_all": "function"},
                     ["a brand new message here"])
    r = nv.check_terms(terms, lambda p: corpus.get(p, []))
    assert len(r.rejections) == 1 and "render_all" in r.rejections[0]
    assert any("'unique' appears in prose" in w for w in r.warnings)
    assert any("a brand new message" in w for w in r.warnings)


def test_bm25_ranks_matching_section_first():
    index = nv.BM25(["shell completion for bash", "command aliases for groups git ci",
                     "progress bars"])
    assert index.top("alias for a command", 2)[0] == 1


def test_sections_split_by_heading_outside_fences(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text(
        "# One\n\ntext one\n\n```python\n# not a heading\n```\n\n## Two\n\ntext two\n")
    got = nv.sections(tmp_path)
    assert [(s.id, s.line) for s in got] == [("docs/a.md#One", 1), ("docs/a.md#Two", 9)]
    assert "# not a heading" in got[0].text


class Judge:
    def __init__(self, verdicts):
        self.verdicts = verdicts

    def json(self, role, system, prompt, schema, check=None):
        v = schema.model_validate({"verdicts": self.verdicts})
        assert not (check and check(v))
        return v


def docs():
    return [nv.Section("d#Aliases", "d", 10, "Many tools support aliases for commands, like git ci."),
            nv.Section("d#Other", "d", 20, "Something unrelated about colors.")]


def test_d2_rejects_only_with_a_verified_quote(monkeypatch):
    cfg = nv.load()
    monkeypatch.setattr(nv, "load", lambda: {**cfg, "novelty": {**cfg["novelty"], "docs_top_k": 2}})
    ok = Judge([{"section": 0, "provides_or_recipe": True, "quote": "support aliases for commands"},
                {"section": 1, "provides_or_recipe": False, "quote": ""}])
    r = nv.d2("command aliases", docs(), ok)
    assert r.rejection.startswith("documented_or_recipe: d#Aliases")
    invented = Judge([{"section": 0, "provides_or_recipe": True, "quote": "click has aliases built in"},
                      {"section": 1, "provides_or_recipe": False, "quote": ""}])
    r = nv.d2("command aliases", docs(), invented)
    assert r.rejection == "" and r.verdicts[0]["verified"] is False


def test_recipe_overlap_warns_on_overridden_methods():
    recipes = [{"related_symbols": ["click.core.Group.get_command", "click.core.Group.resolve_command"],
                "evidence": [{"source": "docs/extending-click.md"}]}]
    got = nv.recipe_overlap(["click.core.Group.resolve_command", "click.core.Command"], recipes)
    assert got == ["changes click.core.Group.resolve_command, which docs recipes override "
                   "(docs/extending-click.md)"]
    assert nv.recipe_overlap(["click.types.Path"], recipes) == []


def test_override_of_existing_method_is_not_a_new_name(tmp_path):
    after_root = tmp_path / "after"
    shutil.copytree(FIXTURE, after_root)
    before = Package(FIXTURE, "growthpkg")
    name = next(q.rsplit(".", 1)[-1] for q, (n, _) in before.symbols.items()
                if q.count(".") == 3 and not q.rsplit(".", 1)[-1].startswith("_"))
    core = after_root / "src" / "growthpkg" / "core.py"
    core.write_text(core.read_text() + f"\n\nclass Extra:\n    def {name}(self):\n        return 2\n")
    terms = nv.patch_terms(before, Package(after_root, "growthpkg"))
    assert terms.names == {"Extra": "class", name: "mirrored"}


def test_mirrored_names_only_warn():
    r = nv.check_terms(nv.Terms({"allow_from_autoenv": "mirrored"}, []),
                       lambda p: ["base: src/click/core.py:1: allow_from_autoenv=True"])
    assert r.rejections == [] and "mirrored name" in r.warnings[0]
