"""Start Microsoft's @playwright/mcp at a pinned version and pass only the reviewed tools.

Biorouter speaks MCP to this process over stdio, one JSON-RPC message per line.
The launcher starts ``npx -y @playwright/mcp@<pinned>`` as a child and copies
every line between the two unchanged, except:

* a ``tools/list`` answer keeps only the tools named in tools.json, the list
  reviewed for this release. A tool a later upstream version adds, or one a web
  page registers through WebMCP, is not shown;
* a ``tools/call`` for any other tool is answered here with an error and never
  reaches the server. That is how ``browser_run_code_unsafe`` is withheld:
  upstream marks it "RCE-equivalent" (it runs arbitrary JavaScript in the
  server process, with unrestricted file access) and offers no flag to turn it
  off.

WebMCP is also switched off with ``--no-webmcp``, so pages cannot add tools.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import threading
from importlib import resources
from typing import Any, BinaryIO, Callable, Iterable, Optional

PLAYWRIGHT_MCP_VERSION = "0.0.86"
PLAYWRIGHT_MCP_PACKAGE = f"@playwright/mcp@{PLAYWRIGHT_MCP_VERSION}"
FIXED_ARGS = ("--no-webmcp",)


def allowed_tools() -> frozenset[str]:
    data = json.loads(resources.files("playwrightagent").joinpath("tools.json").read_text(encoding="utf-8"))
    return frozenset(data["tools"])


def _key(message_id: Any) -> str:
    return json.dumps(message_id, sort_keys=True)


def _refusal(message_id: Any, name: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": message_id,
        "result": {
            "isError": True,
            "content": [
                {
                    "type": "text",
                    "text": (
                        f"PlaywrightAgent does not offer the tool {name!r}. It passes only the tools "
                        f"reviewed for @playwright/mcp {PLAYWRIGHT_MCP_VERSION}; "
                        "browser_run_code_unsafe and tools that web pages register are withheld."
                    ),
                }
            ],
        },
    }


class Filter:
    """The two rules, kept apart from the pipes so they can be tested directly."""

    def __init__(self, allowed: Iterable[str]) -> None:
        self.allowed = frozenset(allowed)
        self._pending_lists: set[str] = set()
        self._lock = threading.Lock()

    def from_client(self, message: Any) -> tuple[Optional[Any], list[dict[str, Any]]]:
        """Return (what to send the server, answers to send the client at once)."""

        if isinstance(message, list):
            forward: list[Any] = []
            answers: list[dict[str, Any]] = []
            for item in message:
                sent, replies = self.from_client(item)
                if sent is not None:
                    forward.append(sent)
                answers.extend(replies)
            return (forward or None), answers
        if not isinstance(message, dict):
            return message, []
        method = message.get("method")
        if "id" in message and method == "tools/list":
            with self._lock:
                self._pending_lists.add(_key(message["id"]))
        if "id" in message and method == "tools/call":
            name = (message.get("params") or {}).get("name")
            if name not in self.allowed:
                return None, [_refusal(message["id"], str(name))]
        return message, []

    def from_server(self, message: Any) -> Any:
        if isinstance(message, list):
            return [self.from_server(item) for item in message]
        if not isinstance(message, dict) or "method" in message or "id" not in message:
            return message
        with self._lock:
            listing = _key(message["id"]) in self._pending_lists
            self._pending_lists.discard(_key(message["id"]))
        result = message.get("result")
        if listing and isinstance(result, dict) and isinstance(result.get("tools"), list):
            result = dict(result)
            result["tools"] = [t for t in result["tools"] if isinstance(t, dict) and t.get("name") in self.allowed]
            message = dict(message, result=result)
        return message


def _parse(line: bytes) -> Any:
    try:
        return json.loads(line)
    except (ValueError, UnicodeDecodeError):
        return None


def pump(
    source: BinaryIO,
    transform: Callable[[Any], Any],
    write: Callable[[bytes], None],
) -> None:
    """Copy lines from source to write, passing each JSON message through transform."""

    for line in iter(source.readline, b""):
        if not line.strip():
            continue
        message = _parse(line)
        if message is None:
            write(line if line.endswith(b"\n") else line + b"\n")
            continue
        out = transform(message)
        if out is not None:
            write((json.dumps(out, separators=(",", ":")) + "\n").encode("utf-8"))


def command(argv: list[str]) -> list[str]:
    npx = shutil.which("npx")
    if not npx:
        raise FileNotFoundError(
            "PlaywrightAgent needs Node.js (npx was not found on PATH). Install Node.js 18 or later "
            "from https://nodejs.org and start the extension again."
        )
    return [npx, "-y", PLAYWRIGHT_MCP_PACKAGE, *FIXED_ARGS, *argv]


def main(argv: Optional[list[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        cmd = command(argv)
    except FileNotFoundError as error:
        sys.stderr.write(f"playwrightagent: {error}\n")
        return 1
    rules = Filter(allowed_tools())
    child = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    assert child.stdin is not None and child.stdout is not None
    out = sys.stdout.buffer
    out_lock = threading.Lock()

    def to_client(data: bytes) -> None:
        with out_lock:
            out.write(data)
            out.flush()

    def to_server(data: bytes) -> None:
        try:
            child.stdin.write(data)
            child.stdin.flush()
        except (BrokenPipeError, OSError):
            pass

    def client_side(message: Any) -> Any:
        sent, answers = rules.from_client(message)
        for answer in answers:
            to_client((json.dumps(answer, separators=(",", ":")) + "\n").encode("utf-8"))
        return sent

    def read_client() -> None:
        try:
            pump(sys.stdin.buffer, client_side, to_server)
        finally:
            try:
                child.stdin.close()
            except OSError:
                pass

    def forward_signal(signum: int, _frame: Any) -> None:
        if child.poll() is None:
            child.send_signal(signum)

    for name in ("SIGTERM", "SIGINT", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), forward_signal)

    threading.Thread(target=read_client, daemon=True).start()
    pump(child.stdout, rules.from_server, to_client)
    return child.wait()
