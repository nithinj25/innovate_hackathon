"""Part F: official variation verdict on behaviour, rules, interactions (no model)."""
from factory.quality import diversity as dv

CFG = {"same_behaviour": 0.5, "same_rules": 0.5, "same_interactions": 0.5,
       "max_instruction_overlap": 0.5}


def task(behaviour, rules, inter):
    return {"behaviour": behaviour, "rules": rules, "interactions": inter}


def test_same_on_all_axes_fails_and_different_axis_passes():
    tasks = {
        "t1": task("Rejects duplicate values given to an option", ["duplicates raise an error"], ["click.core.Option"]),
        "t2": task("Rejects duplicate values given to an option", ["duplicates raise an error"], ["click.core.Option"]),
        "t3": task("Adds hyperlinks to styled terminal text", ["escape codes wrap the text"], ["click.termui.style"]),
    }
    text = {"t1": "alpha beta gamma", "t2": "delta epsilon zeta", "t3": "theta iota kappa"}
    rows = {(r["a"], r["b"]): r for r in dv.variation(tasks, text, CFG)}
    assert rows[("t1", "t2")]["problems"] == ["same on all three axes"]
    assert rows[("t1", "t3")]["ok"] and rows[("t2", "t3")]["ok"]


def test_instruction_overlap_fails_alone():
    tasks = {"a": task("one thing here", ["rule alpha"], ["x.A"]), "b": task("other stuff there", ["rule beta"], ["x.B"])}
    rows = dv.variation(tasks, {"a": "same words exactly", "b": "same words exactly"}, CFG)
    assert rows[0]["problems"] == ["instruction overlap 1.00"]


class Judge:
    def __init__(self, axes):
        self.axes = axes

    def json(self, role, system, prompt, schema, check=None):
        return schema.model_validate(self.axes)


def test_axes_keep_only_verified_items():
    spec = {"title": "Unique values", "summary": "Reject repeated values for multiple options.",
            "behaviours": ["B1: a repeated value raises a usage error"]}
    judge = Judge({
        "behaviour": {"text": "rejects repeats", "quote": "Reject repeated values"},
        "rules": [{"text": "repeat is an error", "quote": "a repeated value raises a usage error"},
                  {"text": "invented", "quote": "values are sorted"}],
        "interactions": [{"feature": "multiple", "symbol": "click.core.Option.process_value",
                          "quote": "multiple options"},
                         {"feature": "prompt", "symbol": "click.termui.prompt", "quote": "multiple options"}]})
    got = dv.axes(spec, {"click.core.Option.process_value"}, judge)
    assert got["behaviour"] == "rejects repeats"
    assert got["rules"] == ["repeat is an error"]
    assert got["interactions"] == ["click.core.Option.process_value"]
    assert len(got["dropped"]["interactions"]) == 1
