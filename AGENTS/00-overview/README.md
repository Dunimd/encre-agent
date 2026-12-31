# Overview — Repository Map

**Encre Agent** is a cross-platform agentic AI client: a Rust engine, a Python harness
library, a Python IM gateway/server, an Electron desktop client, bundled plugins, a plugin
market CLI, and an offline plugin registry.

## Component boundaries

| Component | Path | Language | Owns |
|---|---|---|---|
| Encre Agent Core | `native/crates/encre-core/` | Rust | Native engine: search, diff, sandbox, permissions, tokenizer, BM25, LSP, Landlock |
| PyO3 bindings | `native/crates/encre-py/` | Rust | Extension module `_native`; package `encre-py`, lib name `_native` |
| Encre Agent Harness | `harness/encre/` | Python | Turn loop, agents, backends, tools, skills, plugins runtime, memory, modes, safety, sessions |
| Encre Agent | `core/encre_agent/` | Python | WebSocket protocol, HTTP server, IM gateway, settings, scheduler glue, market catalog |
| Bundled plugins | `core/ea_tools/` | Python | 205 standalone `ea-skill-*` / `ea-connector-*` / `ea-tool-*` / `ea-plugin-*` (core) packages |
| Encre Agent Desktop | `desktop/` | TypeScript/Electron | Main process, preload, renderer UI, tray, browser tabs, ESD child windows |
| Plugin UI SDK | `sdk/` | TypeScript | Plugin-facing UI contract (`EA_UI_*`, slots, RPC names) |
| Plugin market CLI | `cli/ea_plugin_cli/` | Python | `encre-plugin` init/sdk/build/verify/publish/catalog |
| Plugin registry | `ea-cwh/` | Python | Offline `catalog.json` + `catalog.d/` entries |
| Test suites | `backend/tests/`, `harness/tests/` | Python | The only allowed test locations |

## Data flow

```text
IM platform (ea-connector-* plugin)
    -> core/encre_agent/gateway (GatewayRunner, platform registry)
    -> core/encre_agent/protocol handlers (WebSocket)
    -> harness/encre (EncreLoop + tools/skills/plugins)
    -> encre-core (Rust, via encre.native_api)
    -> events back over WS -> desktop renderer or IM reply
```

Desktop path: `desktop/main.ts` spawns the Python backend, connects to
`ws://127.0.0.1:7110/ws`, and renders streamed events.

## Entry points

| Purpose | Entry |
|---|---|
| Turn loop | `harness/encre/loop/runner.py` -> `EncreLoop.run()` |
| Harness facade | `harness/encre/agent.py` -> `EncreAgent` |
| Embedding SDK | `harness/encre/sdk.py` -> `EncreSDK` |
| Backend factory | `harness/encre/backend.py` -> `create_backend()` |
| Native bridge | `harness/encre/native_api.py` (sole native seam) |
| Server | `core/encre_agent/server/app.py` -> `EncreServer`, `run_server()` |
| Service wrapper | `core/encre_agent/server/service.py` -> `run_service()`, `main()` |
| Desktop main | `desktop/main.ts` (`desktop/package.json` -> `dist/main.js`) |
| Renderer app | `desktop/renderer/src/app.ts` |

There is **no** `python -m encre` module; run the server with
`python -m encre_agent.server.app --port 7110` (or the packaged `encre-server` binary).

## Commands

```powershell
# Install Python deps (Python 3.11+)
pip install -e core -e "harness[dev]" -e cli   # "core[all]" pulls every IM extra
# Runtime imports (PDF, AWS Bedrock, OpenTelemetry tracing, A2A server,
# local models) ship in the main dependency set; only system-bound extras
# (OCR, desktop automation, per-OS native bindings) are opt-in
# (`[ocr,desktop,windows,macos,linux,anthropic,ollama,whisper,skills]`, or `[all]`).

# Native extension (run inside native/)
cargo build --release -p encre-py
cargo check -p encre -p encre-py
cargo test -p encre --lib          # never plain `cargo test` (doc-tests repo-wide broken)

# Backend
python -m encre_agent.server.app --port 7110
python build.py                    # full pipeline: deps -> plugins -> native -> wheels -> server -> cli -> vendor -> desktop
python build.py sign               # sign bundled plugin packages + refresh the trust root
python build.py version-check      # verify internal versions match version.json
python build.py cli                # build/cli/encre-plugin
python build.py vendor             # dist/vendor/
python build.py clean

# Desktop
cd desktop
npm run build                      # esbuild bundle (node build.js)
npm start                          # build + electron .
npm run typecheck                  # tsc main + renderer, noEmit

# Python quality
ruff format core/ harness/ cli/
ruff check core/ harness/ cli/
pytest backend/tests/
pytest harness/tests/
```

## Top-level tree (abridged)

```text
d:/encre
├── AGENTS/                 # this component reference (agent-facing)
├── AGENTS.md               # concise root guide -> points here
├── native/                 # Cargo workspace: crates/encre-core, crates/encre-py
├── harness/encre/          # Harness library (+ compiled _native.pyd)
├── harness/tests/          # Harness test suite
├── core/encre_agent/       # Gateway + server (regular package `encre_agent`)
├── core/ea_tools/          # 205 bundled plugin packages
├── backend/tests/          # Backend test suite
├── desktop/                # Electron client (main.ts, preload.ts, renderer/, scripts/)
├── sdk/                    # Plugin UI SDK (own package.json + build.mjs)
├── cli/ea_plugin_cli/      # encre-plugin CLI
├── ea-cwh/                 # Offline plugin catalog package
├── docs/                   # Official docs, help site, legal, audit
├── tmp/                    # All temporary content (categorized subfolders)
├── data/                   # Runtime data root (overridable via ENCRE_DATA_DIR)
├── version.json            # Single source for every internal version
├── build.py                # Only root build script
├── build/                  # Build artifacts (venv, wheels, server, cli)
└── dist/                   # Wheel/vendor outputs
```

`pelican-bike/` and `pdres_work/` are unrelated side projects: never modify, import, or document them.

## Versions (current)

The root `version.json` file (`{"version": "0.5.1"}`) is the single source: `build.py write_versions()` stamps it
into every internal version location and `version-check` verifies there is no drift.

| Artifact | Version | Declared in |
|---|---|---|
| Encre Agent Desktop | `0.5.1` | `desktop/package.json` |
| `encre-agent` (Encre Agent / product) | `0.5.1` | `core/pyproject.toml` |
| `encre-harness` | `0.5.1` | `harness/pyproject.toml` |
| `encre` / `encre-py` (Rust) | `0.5.1` | `native/crates/*/Cargo.toml` |
| `ea-plugin-cli` | `0.5.1` | `cli/pyproject.toml` |
| `ea-cwh` | `0.20261001.5` | `ea-cwh/pyproject.toml` (calendar versioning; not stamped) |

Python floor is **3.11** for every Python distribution (core, harness, CLI, registry); CI runs 3.11–3.14.

## Runtime data & config

- The product layer owns the physical data root (`core/encre_agent/paths.py`):
  `~/.dunimd/encre` by default, overridable with `ENCRE_DATA_DIR` or
  `set_data_root()`. Sessions live under `sessions/`; the memory graph lives
  under `memory/` (layers + details) and mirrors past sessions as `episode`
  nodes; no database — state is JSON/JSONL files. The harness addresses data
  only by logical `storage_key` through `StorePort` / `encre.storage.io`.
- `config.yaml` in the working directory holds gateway credentials and runtime
  settings (`core/encre_agent/gateway/config.py` -> `GatewayConfig`;
  `harness/encre/contracts/gateway.py` -> `PlatformConfig`;
  `harness/encre/config.py` -> `EncreConfig`). Never commit it.
- Platform tokens can also come from env (e.g. `TELEGRAM_BOT_TOKEN`).
- Desktop sets `ENCRE_DATA_DIR` and `PYTHONPATH` when spawning the backend.

## Core hardening (2026-12-27)

- `core/cron/` was a stale duplicate scheduler provider and has been removed; scheduling lives in `core/encre_agent`/`harness` canonical paths.
- Native bridge: `encre.native_api` additionally exports `pluginapi_bind` and the `pluginapi_dispatcher` singleton class from Rust (`encre-py`); the opaque-token facade dispatch has no Python fallback.
- Harness extras include `tracing`, `otlp` and `a2a`; CI builds `_native.so` before installing and runs `cargo test -p encre --lib`, `ssrf_guard`, `bash_safety_guard`, and `cargo check -p encre-py`.
- `encre.capabilities.os_probe` is the single owner for Windows `ctypes` desktop probes; `encre.capabilities.process.spawn.read_process_cmdline` is the shared process-cmdline reader.
