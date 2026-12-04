"""Serves our Tool objects to the `claude` CLI over MCP (streamable HTTP, localhost).

The server runs in a thread of the factory process, so tools keep their live state (the
repository, the probe container). Calls run one at a time and are recorded in order, which
is what makes an agent run replayable.
"""
import json
import socket
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

SERVER_NAME = "factory"


@dataclass
class ToolCall:
    name: str
    input: Any
    output: str
    is_error: bool
    refused: bool = False  # Not executed: a limit was already reached.


def execute(tools: dict, name: str, raw: Any, stable: Callable[[str], str]) -> tuple[str, bool]:
    """Validate and run one tool call. Returns (output, is_error); never raises."""
    tool = tools.get(name)
    if tool is None:
        return f"Unknown tool {name}.", True
    try:
        args = tool.params.model_validate(raw)
    except ValidationError as e:
        return json.dumps({"INVALID_JSON": raw, "problem": str(e)}), True
    try:
        output = tool.fn(**dict(args))
    except Exception as e:  # The model sees the failure and can react.
        return stable(f"{type(e).__name__}: {e}"), True
    return stable(output) or "(no output)", False


@dataclass
class Limits:
    max_calls: int
    max_chars: int  # Tool output the model may read, a stand-in for the token budget.


@dataclass
class ToolServer:
    """Context manager: `with ToolServer(tools, limits, stable) as s: s.config`."""

    tools: list
    limits: Limits
    stable: Callable[[str], str]
    calls: list[ToolCall] = field(default_factory=list)
    stop: str = "done"

    def __post_init__(self) -> None:
        self._by_name = {t.name: t for t in self.tools}
        self._lock = threading.Lock()
        self._chars = 0

    def _call(self, name: str, raw: Any) -> tuple[str, bool]:
        with self._lock:
            if len(self.calls) >= self.limits.max_calls or self._chars >= self.limits.max_chars:
                self.stop = "step limit" if len(self.calls) >= self.limits.max_calls else "token budget"
                text = f"Not run: the {self.stop} is reached. Give your final answer now."
                self.calls.append(ToolCall(name, raw, text, True, refused=True))
                return text, True
            output, is_error = execute(self._by_name, name, raw, self.stable)
            self._chars += len(output)
            self.calls.append(ToolCall(name, raw, output, is_error))
            return output, is_error

    def _server(self):
        import anyio
        from mcp import types
        from mcp.server.lowlevel import Server

        async def list_tools(ctx, params):
            return types.ListToolsResult(tools=[
                types.Tool(name=t.name, description=t.description,
                           input_schema=t.params.model_json_schema())
                for t in self.tools
            ])

        async def call_tool(ctx, params):
            output, is_error = await anyio.to_thread.run_sync(
                self._call, params.name, params.arguments or {})
            return types.CallToolResult(
                content=[types.TextContent(type="text", text=output)], is_error=is_error)

        return Server(SERVER_NAME, on_list_tools=list_tools, on_call_tool=call_tool)

    def __enter__(self) -> "ToolServer":
        import uvicorn

        app = self._server().streamable_http_app(stateless_http=True, json_response=True)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        self.port = sock.getsockname()[1]
        config = uvicorn.Config(app, log_level="warning", lifespan="on")
        self._uvicorn = uvicorn.Server(config)
        self._thread = threading.Thread(
            target=self._uvicorn.run, kwargs={"sockets": [sock]}, daemon=True)
        self._thread.start()
        deadline = time.monotonic() + 20
        while not self._uvicorn.started:
            if time.monotonic() > deadline or not self._thread.is_alive():
                raise RuntimeError("MCP tool server did not start")
            time.sleep(0.05)
        return self

    def __exit__(self, *exc) -> None:
        self._uvicorn.should_exit = True
        self._thread.join(timeout=10)

    @property
    def config(self) -> str:
        url = f"http://127.0.0.1:{self.port}/mcp"
        return json.dumps({"mcpServers": {SERVER_NAME: {"type": "http", "url": url}}})

    @property
    def allowed(self) -> str:
        return f"mcp__{SERVER_NAME}"
