"""The launcher's filter: only the reviewed tools are listed or called.

These tests need no network and no Node.js: a fake ``npx`` on PATH plays the
upstream server and offers the reviewed tools plus browser_run_code_unsafe and
a tool a web page could register.
"""

import json
import os
import stat
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp_stdio import McpStdio, clean_env, text_of  # noqa: E402
from playwrightagent import launcher  # noqa: E402

ALLOWED = sorted(launcher.allowed_tools())

FAKE_SERVER = textwrap.dedent(
    """\
    #!{python}
    import json, sys
    log = open({log!r}, "a")
    log.write(json.dumps(sys.argv[1:]) + "\\n"); log.flush()
    names = {names!r} + ["browser_run_code_unsafe", "page_registered_tool"]
    for line in sys.stdin:
        msg = json.loads(line)
        log.write(line); log.flush()
        if "id" not in msg:
            continue
        if msg["method"] == "initialize":
            result = {{"protocolVersion": msg["params"]["protocolVersion"], "capabilities": {{"tools": {{}}}},
                       "serverInfo": {{"name": "Playwright", "version": "fake"}}}}
        elif msg["method"] == "tools/list":
            result = {{"tools": [{{"name": n, "inputSchema": {{"type": "object"}}}} for n in names]}}
        elif msg["method"] == "tools/call":
            result = {{"content": [{{"type": "text", "text": "ran " + msg["params"]["name"]}}]}}
        else:
            result = {{}}
        sys.stdout.write(json.dumps({{"jsonrpc": "2.0", "id": msg["id"], "result": result}}) + "\\n")
        sys.stdout.flush()
    """
)


class FilterRules(unittest.TestCase):
    def test_listing_keeps_only_allowed_tools(self):
        rules = launcher.Filter(["a"])
        sent, answers = rules.from_client({"jsonrpc": "2.0", "id": 7, "method": "tools/list"})
        self.assertEqual(answers, [])
        out = rules.from_server({"jsonrpc": "2.0", "id": 7, "result": {"tools": [{"name": "a"}, {"name": "b"}]}})
        self.assertEqual([t["name"] for t in out["result"]["tools"]], ["a"])

    def test_other_answers_pass_unchanged(self):
        rules = launcher.Filter(["a"])
        message = {"jsonrpc": "2.0", "id": "x", "result": {"tools": [{"name": "b"}]}}
        self.assertEqual(rules.from_server(message), message)

    def test_call_to_other_tool_is_answered_here(self):
        rules = launcher.Filter(["a"])
        sent, answers = rules.from_client(
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "browser_run_code_unsafe"}}
        )
        self.assertIsNone(sent)
        self.assertEqual(answers[0]["id"], 3)
        self.assertTrue(answers[0]["result"]["isError"])

    def test_batch_is_filtered_item_by_item(self):
        rules = launcher.Filter(["a"])
        sent, answers = rules.from_client(
            [
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "a"}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "b"}},
            ]
        )
        self.assertEqual([m["id"] for m in sent], [1])
        self.assertEqual([m["id"] for m in answers], [2])

    def test_unsafe_tool_is_not_in_the_reviewed_set(self):
        self.assertNotIn("browser_run_code_unsafe", ALLOWED)
        pinned = json.loads((ROOT / "tests" / "expected_tools.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(pinned["tools"]), ALLOWED)

    def test_version_is_pinned(self):
        self.assertNotIn("latest", launcher.PLAYWRIGHT_MCP_PACKAGE)
        self.assertRegex(launcher.PLAYWRIGHT_MCP_PACKAGE, r"^@playwright/mcp@\d+\.\d+\.\d+$")


@unittest.skipIf(os.name == "nt", "the fake npx is a POSIX script")
class ThroughTheLauncher(unittest.TestCase):
    def test_fake_upstream_is_filtered_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "upstream.log"
            fake = Path(tmp) / "npx"
            fake.write_text(FAKE_SERVER.format(python=sys.executable, log=str(log), names=ALLOWED))
            fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
            env = clean_env({"PATH": f"{tmp}{os.pathsep}{os.environ.get('PATH', '')}"})
            with McpStdio([sys.executable, "-m", "playwrightagent"], env=env, cwd=str(ROOT / "src"), timeout=30) as client:
                names = sorted(t["name"] for t in client.list_tools())
                refused = client.call_tool("browser_run_code_unsafe", {"code": "async () => 1"})
                page_tool = client.call_tool("page_registered_tool", {})
                allowed = client.call_tool("browser_snapshot", {})
            upstream = log.read_text().splitlines()
        self.assertEqual(names, ALLOWED)
        self.assertTrue(refused.get("isError"))
        self.assertIn("does not offer", text_of(refused))
        self.assertTrue(page_tool.get("isError"))
        self.assertEqual(text_of(allowed), "ran browser_snapshot")
        argv = json.loads(upstream[0])
        self.assertEqual(argv[:3], ["-y", launcher.PLAYWRIGHT_MCP_PACKAGE, "--no-webmcp"])
        calls = [json.loads(line) for line in upstream[1:] if '"tools/call"' in line]
        self.assertEqual([c["params"]["name"] for c in calls], ["browser_snapshot"])


if __name__ == "__main__":
    unittest.main()
