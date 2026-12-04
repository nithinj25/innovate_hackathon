import json

import pytest

from factory.stages.harbor_gate import HarborResult, read_trial
from factory.stages.precheck import PrecheckResult, split


def test_split_rule():
    before = {"a": "failed", "b": "passed", "c": "passed", "d": "failed", "e": "skipped",
              "g": "error"}
    after = {"a": "passed", "b": "passed", "c": "failed", "d": "failed", "e": "passed",
             "f": "passed", "g": "passed"}
    s = split(before, after)
    assert s.fail_to_pass == ["a", "f", "g"]
    assert s.pass_to_pass == ["b"]
    assert [x.split(":")[0] for x in s.rejected] == ["c", "d", "e"]


def test_result_feedback():
    r = PrecheckResult()
    assert not r.ok
    assert r.add("one", "")
    assert r.ok
    assert not r.add("two", [f"t{i}" for i in range(30)])
    assert not r.ok
    assert "two failed" in r.feedback() and "10 more" in r.feedback()
    assert "one" not in r.feedback()


def trial(tmp_path, result):
    d = tmp_path / "job/trial"
    (d / "verifier").mkdir(parents=True)
    (d / "result.json").write_text(json.dumps(result))
    (d / "verifier/test-stdout.txt").write_text("log")
    return tmp_path / "job"


def test_read_reward(tmp_path):
    job = trial(tmp_path, {"verifier_result": {"rewards": {"reward": 1.0}}})
    assert read_trial(job) == (1.0, "", "log")


@pytest.mark.parametrize("vr", [None, {}, {"rewards": None}, {"rewards": {}}])
def test_null_reward_is_template_bug(tmp_path, vr):
    reward, error, _ = read_trial(trial(tmp_path, {"verifier_result": vr}))
    assert reward is None and "template bug" in error


def test_no_trial(tmp_path):
    assert read_trial(tmp_path)[0] is None


@pytest.mark.parametrize(
    ("agent", "reward", "error", "ok"),
    [("nop", 0.0, "", True), ("nop", None, "", False), ("nop", 0.1, "", False),
     ("oracle", 1.0, "", True), ("oracle", 0.99, "", False), ("oracle", 1.0, "x", False)],
)
def test_expected_rewards(agent, reward, error, ok):
    assert HarborResult(agent, reward, error).ok is ok
