"""Part C: growth-point discovery (offer, gates, selection) without a model."""
import json
from pathlib import Path

import pytest

from factory.knowledge.l0_map import CodeMap
from factory.repo import base_repo
from factory.schemas import EvidenceLine, GrowthIdea, GrowthPoint
from factory.stages import discover, filters

ROOT = Path(__file__).resolve().parent.parent


def point(pid, primary, heuristic="asymmetry", score=0.5, related=()):
    return GrowthPoint(
        id=pid, heuristic=heuristic, primary_symbol=primary, related_symbols=list(related),
        evidence=[EvidenceLine(source="src/click/core.py", line=1, text="x")], summary="s",
        trend_weight=0.5, interaction_degree=1, novelty_risk="low", score=score)


def idea(pid, primary, grounding=(), heuristic="asymmetry", title="t"):
    return GrowthIdea(
        title=title, category="options_arguments", summary="s", motivation="m", public_api=[],
        primary_symbol=primary, grounding_symbols=list(grounding), observed_facts=[],
        search_terms=["a", "b"], probe="", estimated_lines=40, growth_point_id=pid,
        heuristic=heuristic, rationale="r")


@pytest.fixture(scope="module")
def code():
    return CodeMap(base_repo().path)


TERRITORY = {"task_02": {"title": "u", "primary_symbol": "click.core._unique_values",
                         "touched_symbols": [], "class_bodies": ["click.core.Parameter"]}}


def test_offered_points_filter_and_limit(monkeypatch):
    points = [
        point("r1", "click.core.Group", "recipe", 0.9),
        point("p1", "click.core.Parameter", score=0.8),         # occupied class body
        point("o1", "click.core.Option.__init__", score=0.7),
        point("t1", "click.types.Path", score=0.6),             # other category
        point("a1", "click.core.Argument", score=0.5),
        point("o2", "click.core.Option.is_bool_flag", score=0.4),
    ]
    cfg = discover.load()
    monkeypatch.setattr(discover, "load", lambda: {**cfg, "discovery": {
        **cfg["discovery"], "top_k": 2, "allow_recipe_points": False}})
    got = discover.offered_points("options_arguments", points, TERRITORY)
    assert [p.id for p in got] == ["o1", "a1"]


def test_growth_checks(code):
    offered = {"o1": point("o1", "click.core.Option", related=["click.core.Parameter"])}
    good = idea("o1", "click.core.Option.get_help_record", ["click.Option"], heuristic="wrong")
    checks = filters.growth_checks(good, offered, code, TERRITORY)
    assert not any(checks.values()), checks
    assert good.heuristic == "asymmetry"  # set from the growth point by code
    ungrounded = idea("o1", "click.types.Path", ["click.types.Path"])
    assert filters.growth_checks(ungrounded, offered, code, TERRITORY)["grounded at the growth point"]
    unknown = idea("zz", "click.core.Option", ["click.core.Option"])
    assert filters.growth_checks(unknown, offered, code, TERRITORY)["growth point offered"]
    occupied = idea("o1", "click.core._unique_values", ["click.core.Option"])
    assert "territory_overlap" in filters.growth_checks(occupied, offered, code, TERRITORY)["territory"]


def test_selection_prefers_heuristic_diversity_then_score():
    scores = {"a": 0.9, "b": 0.8, "c": 0.7, "d": 0.2, "e": 0.1}
    passing = {
        "c1": [idea("a", "x.A", heuristic="asymmetry"), idea("d", "x.D", heuristic="composition_gap")],
        "c2": [idea("b", "x.B", heuristic="asymmetry")],
        "c3": [idea("c", "x.C", heuristic="asymmetry"), idea("e", "x.E", heuristic="generalisation")],
    }
    chosen, note = filters.select_growth(passing, scores, min_heuristics=3)
    # The top-score pick (a, b, c) has one heuristic; the rule forces d and e.
    assert {c: i.growth_point_id for c, i in chosen.items()} == {"c1": "d", "c2": "b", "c3": "e"}
    assert note.startswith("3 distinct heuristics")
    chosen, note = filters.select_growth(passing, scores, min_heuristics=1)
    assert {c: i.growth_point_id for c, i in chosen.items()} == {"c1": "a", "c2": "b", "c3": "c"}


def test_selection_needs_distinct_primary_symbols_and_reports_unmet_rule():
    scores = {"a": 0.9, "b": 0.8}
    passing = {"c1": [idea("a", "x.A")], "c2": [idea("b", "x.A"), idea("b", "x.B")], "c3": []}
    chosen, note = filters.select_growth(passing, scores, min_heuristics=3)
    assert chosen["c2"].primary_symbol == "x.B" and "c3" not in chosen
    assert "RULE NOT MET" in note


def test_free_mode_prompt_unchanged_so_cache_keys_hold():
    """The shipped cache holds free-mode discovery requests; their system prompt must still
    be what free mode builds today, or replay of the submitted run would break."""
    wanted = {discover.system_prompt(c) for c in discover.load()["categories"]}
    found = set()
    for f in (ROOT / "cache" / "llm").glob("*/*.json"):
        req = json.loads(f.read_text())["request"]
        if json.loads(f.read_text()).get("role") == "discover":
            found.add(req.get("system"))
    assert wanted & found, "no cached free-mode discovery request matches today's prompt"


def test_selection_demand_breaks_score_ties():
    scores = {"a": 0.5, "b": 0.5}
    passing = {"c1": [idea("a", "x.A", title="first"), idea("b", "x.B", title="second")]}
    chosen, _ = filters.select_growth(passing, scores, 1)
    assert chosen["c1"].title == "first"
    chosen, _ = filters.select_growth(passing, scores, 1, {"second": 2})
    assert chosen["c1"].title == "second"
