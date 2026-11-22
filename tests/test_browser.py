"""The real upstream server opens a local page. Needs Node.js, a browser and the network.

Set BRXT_OFFLINE=1 to skip. Chrome is the upstream default browser; set
PLAYWRIGHT_MCP_BROWSER to use another one.
"""

import http.server
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp_stdio import McpStdio, clean_env, text_of  # noqa: E402

PAGE = b"<!doctype html><title>BRXT probe</title><h1>Hello from the loopback page</h1><button>Press me</button>"


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *args):
        pass


@unittest.skipIf(os.environ.get("BRXT_OFFLINE") == "1", "BRXT_OFFLINE=1")
@unittest.skipUnless(shutil.which("npx"), "Node.js is not installed")
class OpensALocalPage(unittest.TestCase):
    def test_navigate_and_snapshot(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_address[1]}/"
        extra = {"PLAYWRIGHT_MCP_HEADLESS": "true", "PLAYWRIGHT_MCP_ISOLATED": "true"}
        if os.environ.get("PLAYWRIGHT_MCP_BROWSER"):
            extra["PLAYWRIGHT_MCP_BROWSER"] = os.environ["PLAYWRIGHT_MCP_BROWSER"]
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with McpStdio(
                    [sys.executable, "-m", "playwrightagent"],
                    env=clean_env(extra),
                    cwd=tmp,
                    timeout=300,
                    stderr_path=Path(tmp) / "stderr.log",
                ) as client:
                    opened = client.call_tool("browser_navigate", {"url": url})
                    snapshot = client.call_tool("browser_snapshot", {})
                    refused = client.call_tool("browser_run_code_unsafe", {"code": "async (page) => 1"})
                    client.call_tool("browser_close", {})
        finally:
            server.shutdown()
        self.assertFalse(opened.get("isError"), text_of(opened))
        self.assertIn("Hello from the loopback page", text_of(snapshot))
        self.assertIn("Press me", text_of(snapshot))
        self.assertTrue(refused.get("isError"))


if __name__ == "__main__":
    unittest.main()
