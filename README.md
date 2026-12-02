# Playwright for Biorouter

A Biorouter extension for Playwright.

Browser automation for Biorouter through Microsoft's official
[@playwright/mcp](https://github.com/microsoft/playwright-mcp): navigate sites,
read pages as accessibility snapshots (no vision model needed), click, type,
fill forms and take screenshots.

Current version: **0.2.2**

This is a Biorouter extension (a `.brxt` bundle). Install it from BAAM in
Biorouter, or from a file:

```bash
biorouter extension install dist/playwrightagent.brxt
```

## What it runs

A small Python launcher starts `npx -y @playwright/mcp@0.0.86 --no-webmcp`
and sits between Biorouter and that server on stdio:

- **The upstream version is pinned.** Version 0.1.0 started `@playwright/mcp@latest`,
  so every start took whatever Microsoft published last. This release pins 0.0.86.
  A new upstream version reaches you only through a reviewed Playwright for Biorouter release.
- **Only the reviewed tools pass.** The launcher lists and calls only the 24 tools in
  `src/playwrightagent/tools.json`. It withholds `browser_run_code_unsafe`, which
  upstream describes as RCE-equivalent: it runs arbitrary JavaScript in the server
  process with unrestricted file access, and upstream has no flag to turn it off.
  A tool a later upstream adds is not shown until a release reviews it.
- **Pages cannot add tools.** `--no-webmcp` stops web pages from registering their
  own tools through the WebMCP API, and the allowlist would refuse them anyway.

## Requirements

- Node.js 18 or later on `PATH` (`npx` must resolve).
- Google Chrome, which is upstream's default browser. To use another, set
  `PLAYWRIGHT_MCP_BROWSER` to `firefox`, `webkit` or `msedge`; those may need
  `npx playwright install <browser>` once.

## Tools

`browser_navigate`, `browser_navigate_back`, `browser_snapshot`, `browser_find`,
`browser_click`, `browser_hover`, `browser_drag`, `browser_drop`, `browser_type`,
`browser_press_key`, `browser_fill_form`, `browser_select_option`,
`browser_file_upload`, `browser_handle_dialog`, `browser_evaluate` (runs JavaScript
in the page, not in the server), `browser_take_screenshot`, `browser_console_messages`,
`browser_network_requests`, `browser_network_request`, `browser_tabs`,
`browser_wait_for`, `browser_resize`, `browser_emulate_media` and `browser_close`.
Upstream marks the read-only ones (`browser_snapshot`, `browser_find`,
`browser_take_screenshot`, `browser_console_messages`, the two network tools and
`browser_wait_for`) as read only, so Biorouter's Smart approval runs them without
asking and asks before the others.

## Settings

| Variable | Required | Secret | Purpose |
| --- | --- | --- | --- |
| `PLAYWRIGHT_MCP_HEADLESS` | no | no | `true` runs the browser without a window |
| `PLAYWRIGHT_MCP_BROWSER` | no | no | `chrome` (default), `firefox`, `webkit` or `msedge` |
| `PLAYWRIGHT_MCP_ISOLATED` | no | no | `true` keeps the browser profile in memory |

Upstream reads its other `PLAYWRIGHT_MCP_*` settings from the environment as well;
see its README. File access stays limited to the working folder unless you set
`PLAYWRIGHT_MCP_ALLOW_UNRESTRICTED_FILE_ACCESS`.

## Development

```bash
uv sync --locked
uv run python -m unittest discover -s tests -v   # BRXT_OFFLINE=1 skips the browser test
uv run python scripts/build_brxt.py --previous previous/playwrightagent.brxt
```

To move to a newer upstream: change `PLAYWRIGHT_MCP_VERSION` in
`src/playwrightagent/launcher.py`, review its tool list, update
`src/playwrightagent/tools.json`, `tests/expected_tools.json` and `tools_count`,
then bump the version with `scripts/version.py`. The release workflow publishes a
pushed `vX.Y.Z` tag that equals the manifest version.

## Provenance and credits

Runs Playwright MCP 0.0.86 by Microsoft Corporation (Apache-2.0); extension by the Baranzini Lab.

The program below does the work; the Baranzini Lab wrote the extension around it.

### Sources

| Source | Version or commit | Licence | Credit and people | Use and what |
| --- | --- | --- | --- | --- |
| [Playwright MCP](https://github.com/microsoft/playwright-mcp) | version 0.0.86 | Apache-2.0 | Microsoft Corporation | launched at run time: @playwright/mcp 0.0.86 from npm; not bundled; its own sources: Playwright |
| [Playwright](https://github.com/microsoft/playwright) | version 1.66.0-alpha-2026-11-18 | Apache-2.0 | Microsoft Corporation | installed as a dependency: the npm packages playwright and playwright-core 1.66.0-alpha-2026-11-18, which @playwright/mcp 0.0.86 depends on (its package.json); installed with it at run time; not bundled |

Changes for Biorouter: Packaging only: the lab wrote Playwright for Biorouter (launcher, policy and packaging) around the program.

### Contributors

- Wanjun Gu, Baranzini Lab, UCSF: author

The copyright lines and licences of the components above are in `NOTICE`.

Curated and organized by Wanjun Gu, Baranzini Lab, UCSF.

## License

Apache-2.0. See `NOTICE` for the upstream server's attribution.
