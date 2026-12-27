# `ea-tool-computer-use`

| Field | Value |
|---|---|
| Version | `0.6.0` |
| Entry point | `ea_tool_computer_use.plugin:create_plugin` |
| Module dir | `ea_tool_computer_use` |
| Source | [ea-tool-computer-use/](../../../core/ea_tools/ea-tool-computer-use) |
| Tools | `computer` (desktop only) |
| Skills | `tool-computer` |
| Engine | vendored `agent-desktop` CLI, Apache-2.0 (see `THIRD_PARTY.md`) |

Desktop UI control through the OS accessibility tree (UIA / AX / AT-SPI).
Browser pages are the separate `browser` tool; this plugin does not touch
them.

`computer_execute` enforces the app-wide Device Permissions before dispatch:
`screenshot` requires `display`, pointer/keyboard/clipboard/window mutations
require `input`, and read-only observation (`observe`, `find`, `get`, `is`,
`status`, window/app listings, notifications) requires `system`. A denial
returns `{"error", "code": "POLICY_DENIED", "category"}` without starting the
engine. The safety engine applies the same mapping as a hard floor.

The engine binary is **not** imported in process. GitHub Actions checks out a
pinned upstream tag, compiles the CLI per platform, and injects the result
into the wheel under `_vendor/<platform>/` with a SHA-256 index; on first use
the installer verifies, copies and marks it executable under the runtime data
root.

## Files and symbols

### `__init__.py`

- PUBLIC classes: —
- PUBLIC functions: —
- Re-exports: `create_plugin`, `computer_tool`

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_ComputerPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: `computer_execute`
- PUBLIC constants: `MAX_REFS`, `MAX_NAME_CHARS`, `FULL_OBSERVE_TIMEOUT_MS`, `SKELETON_OBSERVE_TIMEOUT_MS`
- INTERNAL symbols: `_READONLY_ACTIONS`, `_DESTRUCTIVE_ACTIONS`, `_REF_ONLY`, `_SUBCOMMAND`, `_SESSION_RE`, `_runner`, `_session_token`, `_get_runner`, `_global_flags`, `_opt`, `_ref_arg`, `_xy`, `_build_argv`, `_trim_name`, `_collect_refs`, `_observation`, `_attach_image`, `_error_payload`, `_ACTIONS`
- Tool object: `computer_tool` — 46 actions, 50 parameters
- Visibility: `computer_execute` and `computer_tool` are **EXPOSED**; helpers are **INTERNAL**.

### `_mcp.py`

- PUBLIC classes: `McpError`, `McpSession`
- PUBLIC functions: —
- PUBLIC constants: `PROTOCOL_VERSION`, `HANDSHAKE_TIMEOUT`, `DEFAULT_TIMEOUT`
- INTERNAL symbols: `_Reader`
- Notes: keeps one warm `agent-desktop mcp` child per (harness session, headed) pair, JSON-RPC 2.0 over stdio with id-matched responses, restart-on-death, `headed` is session-scoped. Removes the 45-95 ms process spawn from every action and makes multi-step pointer motion affordable. The tool falls back to the one-shot CLI (`_runner.py`) when MCP is unavailable.

### `_human.py`

- PUBLIC classes: —
- PUBLIC functions: `smoothstep`, `plan_path`, `move`, `click`
- PUBLIC constants: `MIN_STEPS`, `MAX_STEPS`, `PIXELS_PER_STEP`, `FRAME_SECONDS`, `JITTER`, `OVERSHOOT_CHANCE`
- INTERNAL symbols: `Caller`, `_fmt`
- Notes: quadratic bezier with a random perpendicular bow, smoothstep easing, per-frame hand jitter, ~20% overshoot-then-correct, randomised frame pacing — the same model as `encre.computer._browser_input`. A ~340 px move takes 9 frames / ~0.85 s. Requires a headed session.

### `_runner.py`

- PUBLIC classes: `AgentDesktopError`, `AgentDesktopRunner`, `Envelope`
- PUBLIC functions: —
- PUBLIC constants: `DEFAULT_TIMEOUT`, `EXIT_OK`
- INTERNAL symbols: `_decode`
- Notes: argv-list execution (never a shell), one JSON envelope per call, `error.disposition.retry` forwarded as `AgentDesktopError.retryable`, `--stdin` payloads piped rather than passed as arguments, bounded runtime with child kill on expiry.

### `_binary/` (`manifest.py`, `installer.py`, `__init__.py`)

- PUBLIC classes: `UnsupportedPlatformError`, `BinaryUnavailableError`
- PUBLIC functions: `platform_key`, `vendor_root`, `load_index`, `environment_binary`, `data_root`, `install_root`, `ensure_binary`, `describe`
- PUBLIC constants: `UPSTREAM_REPO`, `UPSTREAM_TAG`, `UPSTREAM_VERSION`, `UPSTREAM_LICENSE`, `ENV_BINARY`, `ENV_DATA_DIR`, `VENDOR_DIR`, `INDEX_NAME`, `ARTIFACT_FILES`
- Visibility: `ensure_binary` and `describe` are **EXPOSED** to the tool layer; the rest is **INTERNAL** to the package.
- Notes: versioned install root under the data root, SHA-256 verification against the CI index, `chmod +x` on POSIX (wheels cannot carry the executable bit), atomic directory swap, directory lock for concurrent first use.

## Packaging

| File | Purpose |
|---|---|
| `.github/workflows/computer-use-binaries.yml` | Six-platform matrix: checkout pinned tag → build CLI (+ macOS/Linux helper) → upload artifact → assemble `_vendor/` → write hash index → build wheel → assert every platform is inside. |
| `.gitignore` | Keeps `_vendor/` out of version control; only CI produces it. |
| `THIRD_PARTY.md` | Attribution and Apache-2.0 obligations. |
| `LICENSE.agent-desktop` | Upstream licence text, shipped inside the wheel. |

`ENCRE_COMPUTER_BINARY` overrides the whole resolution path for local
development; `ENCRE_DATA_DIR` relocates the install root.
