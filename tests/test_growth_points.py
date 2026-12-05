"""Growth-point extractors on a fixture package: each finds its planted case and ignores
the planted decoys."""
from pathlib import Path

import pytest

from factory.knowledge import growth_points as gp

FIXTURE = Path(__file__).parent / "fixtures" / "growthpkg"


@pytest.fixture(scope="module")
def pkg():
    return gp.Package(FIXTURE, "growthpkg")


def by_symbol(points):
    return {p.primary_symbol: p for p in points}


def test_asymmetry_finds_missing_sibling_params(pkg):
    points = by_symbol(gp.asymmetry(pkg))
    str_type = points["growthpkg.types.StrType"]
    assert "clamp, max, min" in str_type.summary
    assert {e.text for e in str_type.evidence} >= {
        "def __init__(self, min=None, max=None, clamp=False, _secret=None):"}
    # Decoys: strip is in only one sibling; convert is on the base; _secret is private;
    # shell_hint is in only one sibling.
    assert "growthpkg.types.IntType" not in points
    assert "growthpkg.types.FloatType" not in points
    assert "_secret" not in str_type.summary and "convert" not in str_type.summary


def test_generalisation_finds_body_literals_only(pkg):
    points = by_symbol(gp.generalisation(pkg))
    fmt = points["growthpkg.core.format_line"]
    assert "' :: '" in fmt.summary and "72" in fmt.summary
    assert fmt.evidence[0].line == 10
    # Decoys: signature default, trivial 0, log message, private helper, docstring.
    assert "growthpkg.core.tidy" not in points
    assert "growthpkg.core._helper" not in points


def test_composition_gap_needs_two_names_and_a_pattern(pkg):
    points = by_symbol(gp.composition_gaps(pkg))
    init = points["growthpkg.core.Opt.__init__"]
    texts = [e.text for e in init.evidence]
    assert texts == ["if count and multiple:",
                     'raise TypeError("count cannot be used with multiple.")']
    # Decoys: one-name guard ("cannot be negative"), no pattern word ("bad value").
    assert len(points) == 1


def test_stated_limitations_from_comments_and_docs(pkg):
    points = by_symbol(gp.stated_limitations(pkg))
    assert points["growthpkg.core.Opt.__init__"].evidence[0].text == "# TODO: support nested groups"
    doc = points["growthpkg.core.Opt"]
    assert doc.evidence[0].source == "docs/guide.md" and doc.evidence[0].line == 3
    texts = [e.text for p in points.values() for e in p.evidence]
    # Decoys: "Concurrently" is not "currently"; a TODO inside a code fence is ignored.
    assert not any("Concurrently" in t or "TODO in an example" in t for t in texts)


def test_recipe_in_eval_rst_block(pkg):
    points = by_symbol(gp.recipes(pkg))
    p = points["growthpkg.types.IntType"]
    assert [e.text for e in p.evidence] == ["class Fancy(growthpkg.types.IntType):",
                                            "def shell_hint(self):"]


def test_recipe_needs_an_override_of_a_package_class(pkg):
    points = [p for p in gp.recipes(pkg) if p.primary_symbol == "growthpkg.core.Opt"]
    assert len(points) == 1
    p = points[0]
    assert p.primary_symbol == "growthpkg.core.Opt" and p.novelty_risk == "high"
    assert p.related_symbols == ["growthpkg.core.Opt.render"]
    assert [e.text for e in p.evidence] == ["class MyOpt(growthpkg.core.Opt):",
                                            "def render(self):"]
    assert all(e.source == "docs/guide.md" for e in p.evidence)


def test_evidence_is_verbatim(pkg):
    for fn in gp.EXTRACTORS.values():
        for p in fn(pkg):
            for e in p.evidence:
                line = (FIXTURE / e.source).read_text().splitlines()[e.line - 1]
                assert line.strip() == e.text


def test_trend_counts_named_symbols(pkg):
    features = [
        {"category": "a", "text": "Add `Opt.render` and `IntType`."},
        {"category": "a", "text": "Change `growthpkg.core.Opt`."},
        {"category": None, "text": "Unlabelled `StrType` is ignored."},
    ]
    modules, symbols = gp.trend_weights(pkg, features)
    assert modules == {"core": 1.0, "types": 0.3333}
    assert symbols == {"growthpkg.core.Opt": 1.0, "growthpkg.types.IntType": 0.3333}


def test_trend_falls_back_to_category_modules(pkg, monkeypatch):
    cfg = {"growth_points": {"module_categories": {"types": ["a"], "core": ["a", "b"]}}}
    monkeypatch.setattr(gp, "load", lambda: cfg)
    modules, symbols = gp.trend_weights(pkg, [{"category": "b", "text": "no code named"}])
    assert modules == {"core": 1.0} and symbols == {}


def test_interaction_degree(pkg):
    graph = gp.CallGraph(pkg)
    # Opt is called by use_opt and calls format_line.
    assert graph.degree("growthpkg.core.Opt") >= 2
    assert graph.degree("growthpkg.core._helper") == 0


def test_message_only_points_score_lower(pkg):
    features = [{"category": "a", "text": "`Opt`"}]
    base = gp.rank(gp.generalisation(pkg), pkg, features)
    fmt = next(p for p in base if p.primary_symbol == "growthpkg.core.format_line")
    assert not fmt.message_only
    msg = fmt.model_copy(update={"primary_symbol": "growthpkg.core.msg", "message_only": True,
                                 "evidence": list(fmt.evidence)})
    ranked = {p.primary_symbol: p for p in gp.rank([fmt.model_copy(), msg], pkg, features)}
    assert ranked["growthpkg.core.msg"].score < ranked["growthpkg.core.format_line"].score


def test_rank_dedupes_and_scores(pkg):
    points = gp.extract(FIXTURE, "growthpkg", [{"category": "a", "text": "`Opt`"}])
    keys = [(p.heuristic, p.primary_symbol) for p in points]
    assert len(keys) == len(set(keys))
    assert all(len(p.id) == 12 for p in points)
    assert [p.score for p in points] == sorted((p.score for p in points), reverse=True)
    assert "## Top" in gp.render(points)


def test_categories_longest_prefix_wins(monkeypatch):
    cfg = {"growth_points": {
        "module_categories": {"core": ["a", "b"], "types": ["p"]},
        "symbol_categories": {"pkg.core.Opt": ["a"], "pkg.core.Opt.format_": ["h"]}}}
    monkeypatch.setattr(gp, "load", lambda: cfg)
    assert gp.categories_of("pkg.core.Opt.__init__") == ["a"]
    assert gp.categories_of("pkg.core.Opt.format_help") == ["h"]
    assert gp.categories_of("pkg.core.Cmd") == ["a", "b"]
    assert gp.categories_of("pkg.types.Int") == ["p"]
    assert gp.categories_of("docs:docs/x.md") == []


def test_rst_code_blocks_keep_line_numbers():
    from factory.knowledge.growth_points import _rst_blocks

    lines = ["Intro::", "", "    class A(Base):", "        pass", "", "Text",
             ".. code-block:: python", "    :caption: x", "", "    def f():", "        return 1",
             ".. code-block:: bash", "", "    echo hi"]
    got = _rst_blocks(lines)
    assert [b[0] for b in got] == [2, 8]
    assert got[0][1].splitlines()[1].strip() == "class A(Base):"
    assert "def f():" in got[1][1] and ":caption:" not in got[1][1]
