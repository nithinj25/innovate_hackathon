"""Stands in for the `claude` CLI in tests. Scripted by the file in $FAKE_CLAUDE_SCRIPT.

The script is a JSON list, one entry per invocation:
  {"result": "...", "structured": {...}, "stop": "end_turn", "error_status": 429,
   "subtype": "...", "calls": [["tool", {"arg": 1}], ...], "exit": 0}
Every invocation's argv and stdin are appended to $FAKE_CLAUDE_LOG.
"""
import asyncio
import json
import os
import sys


def main() -> int:
    log, script = os.environ["FAKE_CLAUDE_LOG"], os.environ["FAKE_CLAUDE_SCRIPT"]
    entries = json.load(open(script))
    n = sum(1 for _ in open(log)) if os.path.exists(log) else 0
    argv = sys.argv[1:]
    stdin = sys.stdin.read()
    system = open(argv[argv.index("--system-prompt-file") + 1]).read()
    env = {k: os.environ[k] for k in os.environ if k.startswith("CLAUDE")}
    with open(log, "a") as f:
        f.write(json.dumps({"argv": argv, "stdin": stdin, "system": system, "env": env,
                            "cwd": os.getcwd()}) + "\n")
    entry = entries[n]
    outputs = []
    if entry.get("calls"):
        config = json.loads(argv[argv.index("--mcp-config") + 1])
        url = next(iter(config["mcpServers"].values()))["url"]
        outputs = asyncio.run(call_tools(url, entry["calls"]))
    result = {
        "type": "result", "subtype": entry.get("subtype", "success"),
        "is_error": "error_status" in entry or entry.get("subtype", "success") != "success",
        "api_error_status": entry.get("error_status"),
        "result": entry.get("result", "").replace("{outputs}", json.dumps(outputs)),
        "stop_reason": entry.get("stop", "end_turn"), "num_turns": len(outputs) + 1,
        "total_cost_usd": 0.001,
        "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 1,
                  "cache_creation_input_tokens": 2},
    }
    if "structured" in entry:
        result["structured_output"] = entry["structured"]
    print(json.dumps({"type": "system", "subtype": "init", "tools": []}))
    print(json.dumps(result))
    return entry.get("exit", 0)


async def call_tools(url: str, calls: list) -> list:
    from mcp import Client

    out = []
    async with Client(url) as client:
        for name, args in calls:
            r = await client.call_tool(name, args)
            out.append([r.content[0].text, bool(r.is_error)])
    return out


if __name__ == "__main__":
    sys.exit(main())
