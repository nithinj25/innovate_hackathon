"""Occupied territory: patch line mapping and the overlap gate (fixture package)."""
from pathlib import Path

import pytest

from factory.knowledge import territory as tr
from factory.knowledge.growth_points import Package

FIXTURE = Path(__file__).parent / "fixtures" / "growthpkg"
CORE = "src/growthpkg/core.py"

PATCH = "\n".join([
    "diff --git a/src/growthpkg/core.py b/src/growthpkg/core.py",
    "--- a/src/growthpkg/core.py",
    "+++ b/src/growthpkg/core.py",
    "@@ -9,3 +9,5 @@ def format_line(text):",
    '     """Docstring."""',
    "-    return text",
    '+    return text + " :: "',
    "+    # more",
    "+",                      # a blank added line: not counted
    " ",
    "@@ -40,2 +42,3 @@ def use_opt():",
    " def use_opt():",
    "+    x = 1",
    "     return Opt(count=True)",
    "diff --git a/src/growthpkg/new.py b/src/growthpkg/new.py",
    "new file mode 100644",
    "--- /dev/null",
    "+++ b/src/growthpkg/new.py",
    "@@ -0,0 +1,2 @@",
    "+A = 1",
    "+B = 2",
]) + "\n"


@pytest.fixture(scope="module")
def pkg():
    return Package(FIXTURE, "growthpkg")


def test_changed_lines_tracks_both_sides():
    added, removed = tr.changed_lines(PATCH)
    # The blank added line 12 is not counted.
    assert added == {CORE: {10, 11, 43}, "src/growthpkg/new.py": {1, 2}}
    assert removed == {CORE: {10}}


def test_enclosing_innermost_symbol_class_body_and_module(pkg):
    assert tr.enclosing(pkg, CORE, 29) == ("growthpkg.core.Opt.__init__", False)
    assert tr.enclosing(pkg, CORE, 35) == ("growthpkg.core.Opt", True)   # between methods
    assert tr.enclosing(pkg, CORE, 5) == ("growthpkg.core", False)       # module level


def test_territory_primary_is_most_added_lines(pkg):
    added = {CORE: {28, 29, 30, 37, 35}}
    removed = {CORE: {10}}
    t = tr.territory_of(added, removed, pkg, pkg)
    assert t["primary_symbol"] == "growthpkg.core.Opt.__init__"
    assert t["touched_symbols"] == ["growthpkg.core.Opt", "growthpkg.core.Opt.__init__",
                                    "growthpkg.core.Opt.render", "growthpkg.core.format_line"]
    assert t["class_bodies"] == ["growthpkg.core.Opt"]


TERRITORY = {
    "task_03": {"title": "a", "primary_symbol": "click.core.Group.add_command",
                "touched_symbols": ["click.core.Command", "click.core.Group.add_command"],
                "class_bodies": ["click.core.Command"]},
    "task_04": {"title": "b", "primary_symbol": "click.core.Command.format_options",
                "touched_symbols": ["click.core.Command", "click.core.Command.format_options"],
                "class_bodies": ["click.core.Command"]},
}


def test_gate_rejects_occupied_primary_and_class_body():
    assert "primary symbol of task_03" in tr.overlap("click.core.Group.add_command", TERRITORY)
    assert "class body of click.core.Command" in tr.overlap("click.core.Command", TERRITORY)
    assert tr.overlap("click.core.Group.resolve_command", TERRITORY) == ""
    assert tr.overlap("click.types.Path", TERRITORY) == ""


def test_gate_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(tr, "load", lambda: {"territory": {"enabled": False, "class_body": True}})
    assert tr.overlap("click.core.Group.add_command", TERRITORY) == ""


def test_gate_class_body_rule_is_configurable(monkeypatch):
    monkeypatch.setattr(tr, "load", lambda: {"territory": {"enabled": True, "class_body": False}})
    assert tr.overlap("click.core.Command", TERRITORY) == ""


def test_pairwise_overlaps_and_summary():
    assert tr.pairwise_overlaps(TERRITORY) == [
        "task_03 and task_04 both edit the class body of click.core.Command"]
    summary = tr.territory_summary(TERRITORY)
    assert summary.splitlines()[0].startswith("- task_03: a | primary click.core.Group.add_command")
