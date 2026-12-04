"""The claude_code backend against a fake `claude` executable: no real model calls."""
import json
import os
import sys

import pytest
from pydantic import BaseModel

from factory import config
from factory.claude_cli import CLIError, child_env, parse
from factory.llm import LLM, CacheMiss, LLMError, Refused, Tool, Truncated

FAKE = os.path.join(os.path.dirname(__file__), "fake_claude.py")


@pytest.fixture
def cli(tmp_path, monkeypatch):
    """Returns (script setter, invocation log reader, make LLM)."""
    exe = tmp_path / "claude"
    exe.write_text(f"#!/bin/sh\nexec {sys.executable} {FAKE} \"$@\"\n")
    exe.chmod(0o755)
    cfg = config.load()
    monkeypatch.setitem(cfg, "llm", {**cfg["llm"], "claude_path": str(exe),
                                     "cli_retry_delays": [0, 0], "backend": "claude_code"})
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(tmp_path / "calls.jsonl"))
    monkeypatch.setenv("FAKE_CLAUDE_SCRIPT", str(tmp_path / "script.json"))
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "parent")
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "0")

    def script(*entries):
        (tmp_path / "script.json").write_text(json.dumps(list(entries)))
        (tmp_path / "calls.jsonl").unlink(missing_ok=True)

    def calls():
        path = tmp_path / "calls.jsonl"
        return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []

    def make(mode="live"):
        return LLM(mode, tmp_path / "cache", tmp_path / "log.jsonl")

    return script, calls, make


class Out(BaseModel):
    n: int


class Num(BaseModel):
    n: int


def test_text_call_shape(cli):
    script, calls, make = cli
    script({"result": "Blue"})
    llm = make()
    assert llm.backend == "claude_code"
    assert llm.text("summarise", "Be terse.", "x" * 300_000) == "Blue"
    (call,) = calls()
    argv = call["argv"]
    assert call["stdin"] == "x" * 300_000 and call["system"] == "Be terse."
    assert argv[argv.index("--model") + 1] == "claude-haiku-5-5"
    assert argv[argv.index("--effort") + 1] == "low"
    assert argv[argv.index("--tools") + 1] == "" and argv[argv.index("--setting-sources") + 1] == ""
    for flag in ("-p", "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"):
        assert flag in argv
    assert "--bare" not in argv  # --bare refuses subscription (OAuth) credentials.
    assert "CLAUDECODE" not in call["env"] and "CLAUDE_CODE_SESSION_ID" not in call["env"]
    assert call["env"]["CLAUDE_CODE_USE_BEDROCK"] == "0"
    assert call["cwd"].endswith("cache/cli-cwd")


def test_cache_and_replay(cli):
    script, calls, make = cli
    script({"result": "Blue"})
    llm = make()
    assert llm.text("spec", "s", "p") == llm.text("spec", "s", "p") == "Blue"
    assert len(calls()) == 1 and llm.total.cached_calls == 1 and llm.total.cost == 0.001
    replay = make("replay")
    assert replay.text("spec", "s", "p") == "Blue"
    with pytest.raises(CacheMiss):
        replay.text("spec", "s", "other")
    assert len(calls()) == 1
    rows = [json.loads(x) for x in open(llm.log_file)]
    assert rows[0]["backend"] == "claude_code" and rows[0]["served_by"] == "claude-sonnet-5-5"


def test_backends_have_separate_cache_keys(cli, tmp_path):
    script, calls, make = cli
    script({"result": "cli"})
    make().text("spec", "s", "p")
    with pytest.raises(CacheMiss):
        LLM("replay", tmp_path / "cache", backend="api").text("spec", "s", "p")


def test_json_with_schema_and_retry(cli):
    script, calls, make = cli
    script({"structured": {"n": "x"}}, {"structured": {"n": 1}}, {"structured": {"n": 2}})
    value = make().json("spec", "s", "p", Out, lambda v: [] if v.n == 2 else ["n must be 2"])
    assert value.n == 2
    first, second, third = calls()
    schema = json.loads(first["argv"][first["argv"].index("--json-schema") + 1])
    assert schema["properties"]["n"]["type"] == "integer"
    assert "valid integer" in second["stdin"] and "n must be 2" in third["stdin"]
    assert second["stdin"].startswith("p\n")


def test_json_falls_back_to_text(cli):
    script, calls, make = cli
    script({"result": '{"n": 3}'})
    assert make().json("spec", "s", "p", Out).n == 3


def test_json_gives_up(cli):
    script, calls, make = cli
    script(*[{"structured": {"n": "x"}}] * 3)
    with pytest.raises(LLMError, match="still invalid"):
        make().json("spec", "s", "p", Out)


@pytest.mark.parametrize(("stop", "error"), [("refusal", Refused), ("max_tokens", Truncated)])
def test_bad_stops(cli, stop, error):
    script, calls, make = cli
    script({"result": "x", "stop": stop})
    with pytest.raises(error):
        make().text("spec", "s", "p")


def test_rate_limit_is_retried(cli):
    script, calls, make = cli
    script({"error_status": 429, "result": "rate limited"}, {"result": "ok"})
    assert make().text("spec", "s", "p") == "ok"
    assert len(calls()) == 2


def test_retries_are_bounded(cli):
    script, calls, make = cli
    script(*[{"error_status": 529}] * 3)
    with pytest.raises(CLIError, match="529"):
        make().text("spec", "s", "p")
    assert len(calls()) == 3


def test_other_errors_are_not_retried(cli):
    script, calls, make = cli
    script({"error_status": 400, "result": "bad request"}, {"result": "never"})
    with pytest.raises(CLIError, match="bad request"):
        make().text("spec", "s", "p")
    assert len(calls()) == 1


def test_crash_without_result(cli):
    script, calls, make = cli
    script({"exit": 3, "subtype": "x"})
    with pytest.raises(CLIError):
        make().text("spec", "s", "p")


def agent_tools(log):
    def double(n):
        log.append(n)
        return f"{2 * n} at 0x7f00aa11bb22"

    def boom(n):
        raise RuntimeError("no")

    return [Tool("double", "Twice n.", Num, double), Tool("boom", "Fails.", Num, boom)]


def test_agent_over_mcp_and_replay(cli):
    script, calls, make = cli
    script({"calls": [["double", {"n": 2}], ["boom", {"n": 1}], ["double", {"n": "x"}],
                      ["nope", {}]], "result": "outputs={outputs}"})
    ran = []
    r = make().agent("implement", "sys", "go", agent_tools(ran))
    assert ran == [2] and r.stop == "done"
    outputs = json.loads(r.text.removeprefix("outputs="))
    assert outputs[0] == ["4 at 0xADDR", False]
    assert outputs[1][1] and "RuntimeError: no" in outputs[1][0]
    assert outputs[2][1] and "INVALID_JSON" in outputs[2][0]
    assert outputs[3] == ["Unknown tool nope.", True]
    (call,) = calls()
    argv = call["argv"]
    assert argv[argv.index("--allowedTools") + 1] == "mcp__factory"
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    # Replay: no CLI call, but the tool side effects happen again, in order.
    again = make("replay").agent("implement", "sys", "go", agent_tools(ran))
    assert again.text == r.text and ran == [2, 2] and len(calls()) == 1


def test_replay_divergence_is_an_error(cli):
    script, calls, make = cli
    script({"calls": [["double", {"n": 2}]], "result": "ok"})
    make().agent("implement", "s", "p", agent_tools([]))
    changed = agent_tools([])
    changed[0].fn = lambda n: "something else"  # Same definitions, different behaviour.
    with pytest.raises(LLMError, match="diverged at tool call 0"):
        make("replay").agent("implement", "s", "p", changed)


def test_agent_step_limit(cli):
    script, calls, make = cli
    script({"calls": [["double", {"n": i}] for i in range(4)], "result": "outputs={outputs}"})
    ran = []
    r = make().agent("implement", "s", "p", agent_tools(ran), max_steps=2)
    assert ran == [0, 1] and r.stop == "step limit"
    assert "step limit is reached" in json.loads(r.text.removeprefix("outputs="))[2][0]
    make("replay").agent("implement", "s", "p", agent_tools(ran), max_steps=2)
    assert ran == [0, 1, 0, 1]  # Refused calls are not run on replay either.


def test_agent_token_budget(cli):
    script, calls, make = cli
    script({"calls": [["double", {"n": 1}], ["double", {"n": 2}]], "result": "ok"})
    ran = []
    assert make().agent("implement", "s", "p", agent_tools(ran), token_budget=1).stop == "token budget"
    assert ran == [1]


def test_parse_and_env():
    r = parse('noise\n{"type": "system"}\n{"type": "result", "result": "a"}\n')
    assert r.text == "a" and len(r.events) == 2
    with pytest.raises(CLIError):
        parse("nothing")
    os.environ["CLAUDE_CODE_ENTRYPOINT"] = "cli"
    try:
        assert "CLAUDE_CODE_ENTRYPOINT" not in child_env()
    finally:
        del os.environ["CLAUDE_CODE_ENTRYPOINT"]
