"""LLM calls: plain text, schema-validated JSON, and a tool-using agent loop.

Two backends, chosen by `llm.backend` in config.yaml:
- `claude_code`: the local `claude` CLI in print mode (a Claude subscription, no API key).
  Agent tools are served to it over MCP from this process.
- `api`: the Anthropic API through the SDK (an API key or `ant auth login`).

Every response is cached on disk by a hash of the full request. `replay` mode reads only
that cache and never calls a model. Agent runs record each tool call; a replay runs the
same calls again against the real tools, so file edits are reproduced, and fails if any
output differs. API conversations are append-only: thinking blocks are valid only in the
conversation that produced them.
"""
import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from .config import ROOT, load

FALLBACK_BETA = "server-side-fallback-2026-07-01"
M = TypeVar("M", bound=BaseModel)


class LLMError(Exception):
    pass


class CacheMiss(LLMError):
    """A replay needed a response that is not cached."""


class Refused(LLMError):
    pass


class Truncated(LLMError):
    pass


def stable(text: str) -> str:
    """Remove run-to-run noise from tool output, so replays hash identically."""
    text = re.sub(r"\bin \d+(\.\d+)?s( \(\d+:\d\d:\d\d\))?", "in X.XXs", text)
    text = re.sub(r"\b0x[0-9a-f]{6,}\b", "0xADDR", text)
    return re.sub(r"/tmp/pytest-of-\w+/pytest-\d+", "/tmp/pytest", text)


def scrub(value: Any) -> Any:
    """Replace host paths in a response before it is cached: the cache is shipped."""
    home, root = str(Path.home()), str(ROOT)
    text = json.dumps(value, ensure_ascii=False)
    text = text.replace(root, "<project>").replace(home, "<home>")
    return json.loads(text)


@dataclass
class Usage:
    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0
    cost: float = 0.0
    calls: int = 0
    cached_calls: int = 0

    def add(self, other: "Usage") -> None:
        for name in self.__dataclass_fields__:
            setattr(self, name, getattr(self, name) + getattr(other, name))

    @property
    def billed_tokens(self) -> int:
        return self.input + self.cache_write + self.output


def price(model: str, usage: dict) -> Usage:
    """Usage of one response. An unknown model is an error, never a silent zero."""
    u = Usage(
        input=usage.get("input_tokens") or 0,
        output=usage.get("output_tokens") or 0,
        cache_read=usage.get("cache_read_input_tokens") or 0,
        cache_write=usage.get("cache_creation_input_tokens") or 0,
        calls=1,
    )
    p = load()["prices"].get(model)
    if p is None:
        raise LLMError(f"no price for model {model} in config.yaml")
    prompt = u.input + u.cache_read + u.cache_write
    factor = p.get("long_factor", 1) if prompt > p.get("long_above", prompt) else 1
    u.cost = factor * (
        u.input * p["input"] + u.output * p["output"]
        + u.cache_read * p["cache_read"] + u.cache_write * p["input"] * 1.25
    ) / 1e6
    return u


@dataclass
class Tool:
    name: str
    description: str
    params: type[BaseModel]
    fn: Callable[..., str]

    def definition(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.params.model_json_schema(),
            "eager_input_streaming": True,
        }


@dataclass
class AgentResult:
    text: str
    messages: list[dict]
    steps: int
    stop: str  # "done", "step limit" or "token budget"
    usage: Usage = field(default_factory=Usage)


def text_of(message: dict) -> str:
    return "".join(b["text"] for b in message["content"] if b["type"] == "text")


class LLM:
    def __init__(
        self, mode: str = "live", cache_dir: Path | None = None,
        log_file: Path | None = None, client: Any = None, backend: str | None = None,
    ):
        if mode not in ("live", "replay"):
            raise ValueError(mode)
        self.backend = backend or load()["llm"].get("backend", "api")
        if self.backend not in ("api", "claude_code"):
            raise ValueError(f"unknown backend {self.backend}")
        self.mode = mode
        self.cache_dir = cache_dir or ROOT / "cache" / "llm"
        self.log_file = log_file
        self.total = Usage()
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            import anthropic

            # Credentials: environment variable or an `ant auth login` profile.
            self._client = anthropic.Anthropic(max_retries=load()["llm"]["max_retries"])
        return self._client

    def model(self, role: str) -> str:
        cfg = load()
        table = cfg["models_claude_code"] if self.backend == "claude_code" else cfg["models"]
        return table[role]

    def effort(self, role: str) -> str:
        effort = load()["llm"]["effort"]
        return effort.get(role, effort["default"])

    def _params(self, role: str, system: str, messages: list[dict], **extra: Any) -> dict:
        cfg = load()
        model = self.model(role)
        params = {
            "model": model,
            "max_tokens": cfg["llm"]["max_tokens"],
            "system": system,
            "messages": messages,
            "cache_control": {"type": "ephemeral"},
            "output_config": {"effort": self.effort(role)},
        }
        if "haiku" not in model:  # Haiku has no server-side fallback.
            params |= {"betas": [FALLBACK_BETA], "fallbacks": "default"}
        params["output_config"] |= extra.pop("output_config", {})
        return params | extra

    def _cached(self, role: str, request: dict, produce: Callable[[], dict]) -> tuple[dict, str, bool]:
        """(record, key, hit). *produce* runs only on a live miss; its record is stored."""
        blob = json.dumps(request, sort_keys=True, ensure_ascii=False)
        key = hashlib.sha256(blob.encode()).hexdigest()
        path = self.cache_dir / key[:2] / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text())["response"], key, True
        if self.mode == "replay":
            raise CacheMiss(f"{role}: no cached response for {key}")
        response = scrub(produce())
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        record = {"role": role, "request": request, "response": response}
        tmp.write_text(json.dumps(record, ensure_ascii=False))
        tmp.replace(path)
        return response, key, False

    def call(self, role: str, params: dict) -> tuple[dict, Usage]:
        """One API request, through the cache. Raises on refusal."""
        message, key, hit = self._cached(role, params, lambda: self._request(params))
        usage = Usage(calls=1, cached_calls=1) if hit else price(params["model"], message["usage"])
        self.total.add(usage)
        self._log(role, key, hit, message.get("model"), message["stop_reason"], usage)
        if message["stop_reason"] == "refusal":
            raise Refused(f"{role}: {message.get('stop_details')}")
        return message, usage

    def _request(self, params: dict) -> dict:
        for attempt in range(3):
            try:
                with self.client.beta.messages.stream(**params) as stream:
                    message = stream.get_final_message()
                return message.to_dict(mode="json")
            except ValueError as e:
                # Unparseable streamed tool input: no block to answer, so re-issue.
                error = e
        raise LLMError(f"unparseable streamed input after 3 attempts: {error}")

    def _log(self, role: str, key: str, hit: bool, served_by: str | None, stop: str,
             usage: Usage) -> None:
        if self.log_file is None:
            return
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        row = {
            "role": role, "key": key, "cached": hit, "backend": self.backend,
            "served_by": served_by, "stop": stop, "input": usage.input, "output": usage.output,
            "cache_read": usage.cache_read, "cache_write": usage.cache_write,
            "cost": round(usage.cost, 6),
        }
        with self.log_file.open("a") as f:
            f.write(json.dumps(row) + "\n")

    def text(self, role: str, system: str, prompt: str) -> str:
        if self.backend == "claude_code":
            return self._cli_once(role, system, prompt)[0]
        params = self._params(role, system, [{"role": "user", "content": prompt}])
        message, _ = self.call(role, params)
        if message["stop_reason"] == "max_tokens":
            raise Truncated(f"{role}: output hit max_tokens")
        return text_of(message)

    def json(
        self, role: str, system: str, prompt: str, schema: type[M],
        check: Callable[[M], list[str]] | None = None,
    ) -> M:
        """JSON matching *schema*. Validation and *check* errors are fed back."""
        from anthropic import transform_schema

        if self.backend == "claude_code":
            return self._cli_json(role, system, prompt, schema, check)
        fmt = {"type": "json_schema", "schema": transform_schema(schema)}
        messages: list[dict] = [{"role": "user", "content": prompt}]
        for _ in range(load()["llm"]["json_retries"] + 1):
            params = self._params(role, system, list(messages), output_config={"format": fmt})
            message, _usage = self.call(role, params)
            if message["stop_reason"] == "max_tokens":
                raise Truncated(f"{role}: output hit max_tokens")
            try:
                value = schema.model_validate_json(text_of(message))
                errors = check(value) if check else []
                if not errors:
                    return value
                problem = "\n".join(errors)
            except ValidationError as e:
                problem = str(e)
            messages += [
                {"role": "assistant", "content": message["content"]},
                {"role": "user", "content": f"That is not valid:\n{problem}\nSend the corrected JSON."},
            ]
        raise LLMError(f"{role}: still invalid after retries:\n{problem}")

    def agent(
        self, role: str, system: str, prompt: str, tools: list[Tool],
        max_steps: int | None = None, token_budget: int | None = None,
    ) -> AgentResult:
        limits = load()["limits"]
        max_steps = max_steps or limits["max_agent_steps"]
        token_budget = token_budget or limits["token_budget"]
        if self.backend == "claude_code":
            return self._cli_agent(role, system, prompt, tools, max_steps, token_budget)
        by_name = {t.name: t for t in tools}
        definitions = [t.definition() for t in tools]
        messages: list[dict] = [{"role": "user", "content": prompt}]
        used = Usage()
        text = ""
        for step in range(1, max_steps + 1):
            params = self._params(role, system, list(messages), tools=definitions)
            message, usage = self.call(role, params)
            used.add(usage)
            messages.append({"role": "assistant", "content": message["content"]})
            text = text_of(message) or text
            calls = [b for b in message["content"] if b["type"] == "tool_use"]
            if not calls:
                if message["stop_reason"] == "max_tokens":
                    raise Truncated(f"{role}: output hit max_tokens")
                return AgentResult(text, messages, step, "done", used)
            truncated = message["stop_reason"] == "max_tokens"
            # All results go in one user message.
            messages.append({
                "role": "user",
                "content": [self._run_tool(by_name, b, truncated) for b in calls],
            })
            # Counted from the responses, so a replay stops at the same step.
            if self._spent(messages, params) >= token_budget:
                return AgentResult(text, messages, step, "token budget", used)
        return AgentResult(text, messages, max_steps, "step limit", used)

    @staticmethod
    def _spent(messages: list[dict], params: dict) -> int:
        """Rough conversation size in tokens (4 characters each); same live and replayed."""
        return len(json.dumps(messages)) // 4

    @staticmethod
    def _run_tool(by_name: dict[str, Tool], block: dict, truncated: bool) -> dict:
        from .mcp_tools import execute

        result = {"type": "tool_result", "tool_use_id": block["id"]}
        if truncated:
            text = "The call was cut off by the output limit and was not run. Send it again, shorter."
            return result | {"is_error": True, "content": text}
        output, is_error = execute(by_name, block["name"], block["input"], stable)
        return result | ({"is_error": True} if is_error else {}) | {"content": output}

    # ---- claude_code backend -------------------------------------------------------

    def _cli_request(self, role: str, kind: str, system: str, prompt: str, **extra: Any) -> dict:
        return {"backend": "claude_code", "kind": kind, "model": self.model(role),
                "effort": self.effort(role), "system": system, "prompt": prompt, **extra}

    def _cli_account(self, role: str, key: str, hit: bool, data: dict) -> Usage:
        from .claude_cli import usage_of

        if hit:
            usage = Usage(calls=1, cached_calls=1)
        else:
            u = usage_of(data)
            usage = Usage(u["input_tokens"], u["output_tokens"], u["cache_read_input_tokens"],
                          u["cache_creation_input_tokens"], u["cost_usd"], calls=1)
        self.total.add(usage)
        self._log(role, key, hit, self.model(role), data.get("stop_reason") or data.get("subtype"), usage)
        stop = data.get("stop_reason")
        if stop == "refusal":
            raise Refused(f"{role}: refused")
        return usage

    def _cli_once(self, role: str, system: str, prompt: str,
                  schema: dict | None = None) -> tuple[str, Any]:
        """(text, structured output) of one CLI call, through the cache."""
        from . import claude_cli

        request = self._cli_request(role, "json" if schema else "text", system, prompt,
                                    schema=schema)

        def produce() -> dict:
            with claude_cli.system_file(system) as f:
                cmd = claude_cli.command(self.model(role), self.effort(role), Path(f.name), schema)
                return claude_cli.run(cmd, prompt).data

        data, key, hit = self._cached(role, request, produce)
        self._cli_account(role, key, hit, data)
        if data.get("stop_reason") == "max_tokens":
            raise Truncated(f"{role}: output hit max_tokens")
        return data.get("result") or "", data.get("structured_output")

    def _cli_json(self, role: str, system: str, prompt: str, schema: type[M],
                  check: Callable[[M], list[str]] | None) -> M:
        from anthropic import transform_schema

        json_schema = transform_schema(schema)
        current = prompt
        for _ in range(load()["llm"]["json_retries"] + 1):
            text, structured = self._cli_once(role, system, current, json_schema)
            try:
                value = (schema.model_validate(structured) if structured is not None
                         else schema.model_validate_json(text))
                errors = check(value) if check else []
                if not errors:
                    return value
                problem = "\n".join(errors)
            except ValidationError as e:
                problem = str(e)
            answer = json.dumps(structured) if structured is not None else text
            current = (f"{prompt}\n\nYour previous answer was:\n{answer}\n\n"
                       f"It is not valid:\n{problem}\nSend the corrected JSON.")
        raise LLMError(f"{role}: still invalid after retries:\n{problem}")

    def _cli_agent(self, role: str, system: str, prompt: str, tools: list[Tool],
                   max_steps: int, token_budget: int) -> AgentResult:
        from . import claude_cli
        from .mcp_tools import Limits, ToolServer, execute

        limits = Limits(max_calls=max_steps, max_chars=token_budget * 4)
        definitions = [t.definition() for t in tools]
        request = self._cli_request(role, "agent", system, prompt, tools=definitions,
                                    limits=[max_steps, token_budget])

        def produce() -> dict:
            budget = load()["llm"].get("max_budget_usd")
            with ToolServer(tools, limits, stable) as server, \
                    claude_cli.system_file(system) as f:
                cmd = claude_cli.command(
                    self.model(role), self.effort(role), Path(f.name),
                    mcp_config=server.config, allowed=server.allowed, budget_usd=budget)
                result = claude_cli.run(cmd, prompt)
            stop = server.stop
            if result.data.get("subtype") == "error_max_budget_usd":
                stop = "token budget"
            return {"result": result.data, "events": result.events, "stop": stop,
                    "calls": [vars(c) for c in server.calls]}

        record, key, hit = self._cached(role, request, produce)
        if hit:  # Reproduce the run's side effects and check they still match.
            by_name = {t.name: t for t in tools}
            for i, call in enumerate(record["calls"]):
                if call["refused"]:
                    continue
                output, is_error = execute(by_name, call["name"], call["input"], stable)
                if (output, is_error) != (call["output"], call["is_error"]):
                    raise LLMError(
                        f"{role}: replay diverged at tool call {i} ({call['name']}):\n"
                        f"recorded: {call['output'][:500]}\nnow: {output[:500]}")
        usage = self._cli_account(role, key, hit, record["result"])
        data = record["result"]
        return AgentResult(data.get("result") or "", record["events"],
                           data.get("num_turns") or 0, record["stop"], usage)

