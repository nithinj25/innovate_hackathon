"""Runs one request through the local `claude` CLI in print mode (Claude subscription).

No built-in tools, no settings files, no other MCP servers, no saved session. Prompts go
through stdin and system prompts through a file, so size is not limited by argv.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from .config import ROOT, load

# Variables a parent Claude Code session sets; a child must not inherit them. Other
# CLAUDE_CODE_* settings belong to the user and are kept.
PARENT_VARS = (
    "CLAUDECODE", "CLAUDE_PID", "CLAUDE_EFFORT", "CLAUDE_CODE_CHILD_SESSION",
    "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_MESSAGING_SOCKET", "CLAUDE_CODE_MESSAGING_TOKEN",
    "CLAUDE_CODE_CHILD_NOTES_DIR", "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_CODE_EXECPATH",
)
RETRYABLE_STATUS = {429, 500, 502, 503, 504, 529}
RETRYABLE_TEXT = ("rate limit", "rate_limit", "overloaded", "usage limit", "try again")


class CLIError(Exception):
    pass


@dataclass
class CLIResult:
    data: dict  # The final "result" event.
    events: list[dict]  # Every stream-json event, in order.

    @property
    def text(self) -> str:
        return self.data.get("result") or ""


def executable() -> str:
    path = load()["llm"].get("claude_path") or shutil.which("claude")
    if not path:
        raise CLIError("the `claude` CLI is not on PATH; install Claude Code or use backend: api")
    return path


def child_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in PARENT_VARS}


def workdir() -> Path:
    """A fixed, empty working directory: no CLAUDE.md, nothing to discover."""
    path = ROOT / "cache" / "cli-cwd"
    path.mkdir(parents=True, exist_ok=True)
    return path


def command(model: str, effort: str, system_file: Path, schema: dict | None = None,
            mcp_config: str | None = None, allowed: str | None = None,
            budget_usd: float | None = None) -> list[str]:
    cmd = [
        executable(), "-p", "--model", model, "--effort", effort,
        "--system-prompt-file", str(system_file),
        "--tools", "", "--setting-sources", "", "--strict-mcp-config",
        "--disable-slash-commands", "--no-session-persistence",
        "--output-format", "stream-json", "--verbose",
    ]
    if schema is not None:
        cmd += ["--json-schema", json.dumps(schema)]
    if mcp_config:
        cmd += ["--mcp-config", mcp_config, "--allowedTools", allowed or "",
                "--permission-mode", "dontAsk"]
    if budget_usd:
        cmd += ["--max-budget-usd", str(budget_usd)]
    return cmd


def parse(stdout: str) -> CLIResult:
    events = []
    for line in stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    results = [e for e in events if e.get("type") == "result"]
    if not results:
        raise CLIError("no result event in CLI output")
    return CLIResult(results[-1], events)


def _retryable(result: CLIResult | None, text: str) -> bool:
    if result is not None and result.data.get("api_error_status") in RETRYABLE_STATUS:
        return True
    lowered = text.lower()
    return any(t in lowered for t in RETRYABLE_TEXT)


def run(cmd: list[str], prompt: str, timeout: float | None = None) -> CLIResult:
    """Run the CLI; retry rate limits and overload with backoff, a bounded number of times."""
    cfg = load()["llm"]
    timeout = timeout or cfg.get("cli_timeout", 1800)
    delays = list(cfg.get("cli_retry_delays", [30, 60, 120, 240]))
    while True:
        result, problem = None, ""
        try:
            p = subprocess.run(
                cmd, input=prompt, capture_output=True, text=True, errors="replace",
                timeout=timeout, env=child_env(), cwd=workdir(),
            )
        except subprocess.TimeoutExpired:
            raise CLIError(f"claude CLI timed out after {timeout}s") from None
        try:
            result = parse(p.stdout)
        except CLIError as e:
            problem = f"{e}; exit {p.returncode}: {p.stderr.strip()[-1500:]}"
        if result is not None and not result.data.get("is_error"):
            return result
        if result is not None:
            problem = (f"{result.data.get('subtype')}: {result.text or ''} "
                       f"(status {result.data.get('api_error_status')})")
            if result.data.get("subtype") in ("error_max_budget_usd", "error_max_turns"):
                return result  # A limit, not a failure: the caller decides.
        if not delays or not _retryable(result, problem + p.stderr):
            raise CLIError(f"claude CLI failed: {problem.strip()}")
        time.sleep(delays.pop(0))


def usage_of(data: dict) -> dict:
    """Token counts and cost of a result event. On a subscription the cost is notional."""
    u = data.get("usage") or {}
    return {
        "input_tokens": u.get("input_tokens") or 0,
        "output_tokens": u.get("output_tokens") or 0,
        "cache_read_input_tokens": u.get("cache_read_input_tokens") or 0,
        "cache_creation_input_tokens": u.get("cache_creation_input_tokens") or 0,
        "cost_usd": data.get("total_cost_usd") or 0.0,
    }


def system_file(text: str) -> tempfile.NamedTemporaryFile:
    f = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=True)
    f.write(text)
    f.flush()
    return f
