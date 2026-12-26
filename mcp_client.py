"""One shared connection to our MCP server, usable from ordinary (non-async) code.

The MCP library is async and the agent is not, so the connection lives on a background
thread. The server process starts on first use and stops when the program ends.
"""

import asyncio
import atexit
import sys
import threading
from concurrent.futures import Future
from functools import cache
from pathlib import Path

from mcp import Client, StdioServerParameters

SERVER = StdioServerParameters(
    command=sys.executable, args=[str(Path(__file__).resolve().parent / "mcp_server.py")])


class ToolFailed(RuntimeError):
    """The server answered that the tool did not work, or did not answer at all."""


class ToolServer:
    def __init__(self):
        self._loop = asyncio.new_event_loop()
        self._stop = asyncio.Event()
        self._ready = Future()
        self._thread = threading.Thread(
            target=self._loop.run_until_complete, args=(self._serve(),), daemon=True)
        self._thread.start()
        try:
            self._client = self._ready.result(timeout=30)
        except Exception as e:
            raise ToolFailed(f"the MCP server did not start: {type(e).__name__}") from e

    async def _serve(self):
        """Hold the connection open until close() is called."""
        try:
            async with Client(SERVER) as client:
                self._ready.set_result(client)
                await self._stop.wait()
        except Exception as e:
            if self._ready.done():
                raise
            self._ready.set_exception(e)

    def _wait_for(self, coroutine):
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop).result(timeout=90)

    def describe(self, name, hide=()):
        """A tool's description, in the shape the model API expects.

        `hide` removes parameters that our code sets and the model should not choose.
        """
        tool = next(t for t in self._wait_for(self._client.list_tools()).tools
                    if t.name == name)
        schema = tool.input_schema
        return {"type": "function", "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": {
                "type": "object",
                "properties": {k: v for k, v in schema["properties"].items()
                               if k not in hide},
                "required": [k for k in schema.get("required", []) if k not in hide]}}}

    def call(self, name, **arguments):
        try:
            result = self._wait_for(self._client.call_tool(name, arguments))
        except Exception as e:
            raise ToolFailed(f"no answer from the MCP server: {type(e).__name__}") from e
        if result.is_error:
            raise ToolFailed(result.content[0].text)
        return result.structured_content

    def close(self):
        self._loop.call_soon_threadsafe(self._stop.set)
        self._thread.join(timeout=5)


@cache
def connect():
    server = ToolServer()
    atexit.register(server.close)
    return server