"""LLM layer against a fake client: no network, no credentials."""
import copy
import json

import pytest
from pydantic import BaseModel

from factory.llm import LLM, CacheMiss, LLMError, Refused, Tool, Truncated, price, stable

MODEL = "claude-opus-5-5"


def msg(*content, stop="end_turn"):
    return {"model": MODEL, "content": list(content), "stop_reason": stop, "stop_details": None,
            "usage": {"input_tokens": 100, "output_tokens": 10,
                      "cache_read_input_tokens": None, "cache_creation_input_tokens": 0}}


def txt(t):
    return {"type": "text", "text": t}


def use(id, name, **input):
    return {"type": "tool_use", "id": id, "name": name, "input": input}


class Fake:
    """Stands in for anthropic.Anthropic."""

    def __init__(self, *responses):
        self.responses, self.requests = list(responses), []
        self.beta = self.messages = self

    def stream(self, **params):
        self.requests.append(copy.deepcopy(params))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r

        class S:
            def __enter__(s):
                return s

            def __exit__(s, *a):
                return False

            def get_final_message(s):
                return s

            def to_dict(s, mode):
                return r

        return S()


def make(tmp_path, *responses, mode="live"):
    fake = Fake(*responses)
    return LLM(mode, tmp_path / "cache", tmp_path / "log.jsonl", fake, backend="api"), fake


class P(BaseModel):
    n: int


def test_cache_hit_makes_no_second_call(tmp_path):
    llm, fake = make(tmp_path, msg(txt("hi")))
    assert llm.text("spec", "s", "p") == llm.text("spec", "s", "p") == "hi"
    assert len(fake.requests) == 1
    assert llm.total.calls == 2 and llm.total.cached_calls == 1
    rows = [json.loads(x) for x in (tmp_path / "log.jsonl").read_text().splitlines()]
    assert [r["cached"] for r in rows] == [False, True]
    assert rows[0]["cost"] > 0 and rows[1]["cost"] == 0


def test_key_covers_prompt_system_and_role(tmp_path):
    llm, fake = make(tmp_path, *[msg(txt(str(i))) for i in range(4)])
    got = [llm.text("spec", "s", "p"), llm.text("spec", "s", "q"), llm.text("spec", "t", "p"),
           llm.text("solvability", "s", "p")]
    assert got == ["0", "1", "2", "3"]


def test_replay_miss_and_hit(tmp_path):
    with pytest.raises(CacheMiss):
        make(tmp_path, mode="replay")[0].text("spec", "s", "p")
    make(tmp_path, msg(txt("hi")))[0].text("spec", "s", "p")
    llm, fake = make(tmp_path, mode="replay")
    assert llm.text("spec", "s", "p") == "hi" and fake.requests == []


def test_request_shape(tmp_path):
    llm, fake = make(tmp_path, msg(txt("a")), msg(txt("b")))
    llm.text("spec", "s", "p")
    llm.text("summarise", "s", "p")
    opus, haiku = fake.requests
    assert opus["model"] == MODEL and opus["fallbacks"] == "default" and opus["betas"]
    assert opus["output_config"] == {"effort": "high"}
    assert haiku["output_config"] == {"effort": "low"} and "fallbacks" not in haiku
    for banned in ("temperature", "top_p", "thinking", "tool_choice"):
        assert banned not in opus


@pytest.mark.parametrize(("stop", "error"), [("refusal", Refused), ("max_tokens", Truncated)])
def test_bad_stops(tmp_path, stop, error):
    with pytest.raises(error):
        make(tmp_path, msg(txt("x"), stop=stop))[0].text("spec", "s", "p")


def test_unparseable_stream_is_reissued(tmp_path):
    assert make(tmp_path, ValueError("bad"), msg(txt("ok")))[0].text("spec", "s", "p") == "ok"
    with pytest.raises(LLMError):
        make(tmp_path / "b", *[ValueError("bad")] * 3)[0].text("spec", "s", "p")


def test_json_retries_with_the_error(tmp_path):
    llm, fake = make(tmp_path, msg(txt('{"n": "x"}')), msg(txt('{"n": 1}')), msg(txt('{"n": 2}')))
    assert llm.json("spec", "s", "p", P, lambda v: [] if v.n == 2 else ["n must be 2"]).n == 2
    assert fake.requests[0]["output_config"]["format"]["type"] == "json_schema"
    assert "valid integer" in fake.requests[1]["messages"][-1]["content"]
    assert "n must be 2" in fake.requests[2]["messages"][-1]["content"]
    # Append-only history.
    assert fake.requests[2]["messages"][:3] == fake.requests[1]["messages"]


def test_json_gives_up(tmp_path):
    with pytest.raises(LLMError, match="still invalid"):
        make(tmp_path, *[msg(txt("{}"))] * 3)[0].json("spec", "s", "p", P)


def boom(n):
    raise RuntimeError("no")


TOOLS = [Tool("double", "d", P, lambda n: str(2 * n)), Tool("boom", "b", P, boom)]


def test_agent_loop(tmp_path):
    thinking = {"type": "thinking", "thinking": "", "signature": "sig"}
    llm, fake = make(
        tmp_path,
        msg(thinking, use("1", "double", n=2), use("2", "boom", n=1), stop="tool_use"),
        msg(use("3", "double", n="x"), use("4", "nope"), stop="tool_use"),
        msg(txt("done")),
    )
    r = llm.agent("implement", "s", "p", TOOLS)
    assert (r.text, r.stop, r.steps) == ("done", "done", 3)
    assert fake.requests[1]["messages"][1]["content"][0] == thinking
    one, two = fake.requests[1]["messages"][2]["content"]
    assert one["content"] == "4" and "is_error" not in one
    assert two["is_error"] and "RuntimeError: no" in two["content"]
    bad, unknown = fake.requests[2]["messages"][4]["content"]
    assert bad["is_error"] and "INVALID_JSON" in bad["content"]
    assert unknown["is_error"] and "Unknown tool" in unknown["content"]
    for a, b in zip(fake.requests, fake.requests[1:]):
        assert b["messages"][: len(a["messages"])] == a["messages"]


def test_agent_replays_identically(tmp_path):
    script = [msg(use("1", "double", n=2), stop="tool_use"), msg(txt("done"))]
    live = make(tmp_path, *script)[0].agent("implement", "s", "p", TOOLS)
    again = make(tmp_path, mode="replay")[0].agent("implement", "s", "p", TOOLS)
    assert again.messages == live.messages


def test_agent_limits(tmp_path):
    calls = [msg(use(str(i), "double", n=i), stop="tool_use") for i in range(5)]
    assert make(tmp_path, *calls)[0].agent("implement", "s", "p", TOOLS, max_steps=2).stop == "step limit"
    r = make(tmp_path / "b", *calls)[0].agent("implement", "s", "p", TOOLS, token_budget=10)
    assert (r.stop, r.steps) == ("token budget", 1)


def test_truncated_tool_call_is_not_run(tmp_path):
    ran = []
    tool = Tool("t", "t", P, lambda n: ran.append(n) or "")
    llm, fake = make(tmp_path, msg(use("1", "t", n=1), stop="max_tokens"), msg(txt("ok")))
    llm.agent("implement", "s", "p", [tool])
    assert not ran and fake.requests[1]["messages"][2]["content"][0]["is_error"]


def test_price():
    u = price(MODEL, {"input_tokens": 1_000_000, "output_tokens": 1_000_000,
                      "cache_read_input_tokens": 1_000_000, "cache_creation_input_tokens": 1_000_000})
    assert u.cost == pytest.approx(4 + 20 + 0.2 + 5)
    haiku = "claude-haiku-5-5"
    assert price(haiku, {"input_tokens": 100_000, "output_tokens": 0}).cost == pytest.approx(0.01)
    assert price(haiku, {"input_tokens": 200_000, "output_tokens": 0}).cost == pytest.approx(0.1)
    with pytest.raises(LLMError):
        price("unknown", {})


def test_stable():
    assert stable("44 failed in 4.09s") == stable("44 failed in 12.5s (0:00:12)")
    assert stable("<f at 0x7f00aa11bb22>") == stable("<f at 0x7f99aa11bb22>")
    assert stable("/tmp/pytest-of-root/pytest-3/x") == stable("/tmp/pytest-of-root/pytest-14/x")
    assert stable("in 3 steps, 0x1f") == "in 3 steps, 0x1f"


def test_scrub_removes_host_paths():
    from factory.config import ROOT
    from factory.llm import scrub

    data = {"cwd": f"{ROOT}/cache/cli-cwd", "n": 1}
    assert scrub(data) == {"cwd": "<project>/cache/cli-cwd", "n": 1}
