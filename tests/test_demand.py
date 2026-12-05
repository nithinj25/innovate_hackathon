"""Part E demand rules: verified quotes, in-flight PRs, requests as evidence (no model)."""
from factory.knowledge import demand as dm


class Judge:
    def __init__(self, verdicts):
        self.verdicts = verdicts

    def json(self, role, system, prompt, schema, check=None):
        v = schema.model_validate({"verdicts": self.verdicts})
        assert not (check and check(v))
        return v


def item(n, kind="issue", state="open", merged=None, title="t", body="b"):
    return {"number": n, "kind": kind, "state": state, "merged": merged, "title": title, "body": body}


ITEMS = [item(1, body="Please add command aliases like git ci"),
         item(2, "pr", "closed", True, "Add aliases to Group", "This adds aliases= to groups."),
         item(3, "pr", "closed", False, "Aliases attempt", "Adds aliases= support."),
         item(4, body="Colors are broken")]


def test_requests_are_evidence_and_merged_pr_rejects():
    d = dm.judge("aliases", ITEMS, Judge([
        {"item": 0, "label": "requests_this_feature", "quote": "add command aliases"},
        {"item": 1, "label": "implements_this_feature", "quote": "adds aliases= to groups"},
        {"item": 2, "label": "implements_this_feature", "quote": "Adds aliases= support"},
        {"item": 3, "label": "unrelated", "quote": ""}]))
    assert d.rejection.startswith("in_flight_upstream: PR #2 (merged)")
    assert [e["number"] for e in d.evidence] == [1]


def test_closed_unmerged_pr_does_not_reject_and_unverified_quotes_ignored():
    d = dm.judge("aliases", ITEMS, Judge([
        {"item": 0, "label": "requests_this_feature", "quote": "click should have aliases"},
        {"item": 1, "label": "unrelated", "quote": ""},
        {"item": 2, "label": "implements_this_feature", "quote": "Adds aliases= support"},
        {"item": 3, "label": "unrelated", "quote": ""}]))
    assert d.rejection == "" and d.evidence == [] and d.summary == "demand: none"
    assert d.verdicts[0]["verified"] is False


def test_snapshot_is_shipped_and_counted():
    s = dm.snapshot()
    assert s["repo"] == "pallets/click" and s["taken"]
    assert s["counts"]["issues"] + s["counts"]["prs"] == len(s["items"]) > 1000
