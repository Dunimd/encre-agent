# AGENTS.md

## Mandatory: clean implementation, no duplication, no residue (read first)

Any change that implements a new feature or capability **must** satisfy all of the following.
This is a hard requirement; if it cannot be met, the change is rejected and must be redone.

1. **Extend before you create.** Prefer extending an existing interface, module, route, IPC
   channel, WS message, config key, or CLI command. New files are allowed only when the
   functionality genuinely does not belong in the existing one — and must be justified by
   that boundary, never by convenience.
2. **No duplicate implementations.** Never add a second parallel path beside an existing
   one. If a capability already exists, extend or replace it in place.
3. **Clean up completely.** Delete every superseded implementation, dead branch, alias,
   compat shim, stale config key, stale doc, and stale test in the same change.
4. **Unify and merge.** Consolidate overlapping or duplicated logic into one canonical
   implementation instead of wrapping both.
5. **Zero residue.** `rg` for the old symbol/path/channel/config key after the change, then
   build and typecheck. Any leftover reference means the change is not done.
6. **Redo if violated.** Failing any point above invalidates the change and requires a full
   redo before it can be considered complete.

Full protocol: [`AGENTS/70-conventions/migration.md`](AGENTS/70-conventions/migration.md) and
the "No feature stacking (mandatory)" section below.

## Entry guide

Entry guide for AI agents working on **Encre Agent**. This file is deliberately short.
Detailed, per-component reference lives in [`AGENTS/`](AGENTS/README.md) — read the one file
you need instead of re-scanning the repository.

> **Source of truth is the code.** If this file or `AGENTS/` disagrees with the tree, fix
> the docs in the same change (see "Documentation contract" below).

## Product & branding

Encre Agent is a cross-platform agentic AI client by the Dunimd team: a Rust engine
(Encre Agent Core), a Python agent library (Encre Agent Harness), the Encre Agent product
layer (`core/encre_agent/`), an Electron desktop client (Encre Agent Desktop), a plugin market
CLI, an offline plugin registry, and 184 bundled plugins.

Use these exact names in user-facing text, docs, comments, and UI: **Encre Agent**,
**Encre Agent Core**, **Encre Agent Harness**, **Encre Agent Desktop**,
**Encre Agent Desktop Subwindow (ESD)**. Refer to `core/encre_agent/` as the **Encre Agent
product layer**. Never use bare "Encre" as the product name; package paths and code
identifiers stay unchanged. The global slogan is **For You.**; use **为了你。** in
Chinese. **Firmiana** is the internal codename of Encre Agent Harness and the
user-facing name of the persistent evolution assistant.

## Component boundaries

| Component | Path | Language | Owns |
|---|---|---|---|
| Encre Agent Core | `native/crates/encre-core/` | Rust | Search, diff, sandbox, permissions, tokenizer, BM25, LSP, Landlock |
| PyO3 bindings | `native/crates/encre-py/` | Rust | Extension `_native` (package `encre-py`, lib `_native`) |
| Encre Agent Harness | `harness/encre/` | Python | Turn loop, backends, tools, skills, plugins, memory, modes, safety |
| Encre Agent product layer | `core/encre_agent/` | Python | WebSocket/HTTP server, IM gateway, settings, market catalog |
| Bundled plugins | `core/ea_tools/` | Python | 184 `ea-skill-*` / `ea-tool-*` / `ea-connector-*` packages |
| Encre Agent Desktop | `desktop/` | TypeScript/Electron | Windows, tray, IPC, renderer UI, ESD |
| Plugin UI SDK | `sdk/` | TypeScript | Plugin-facing UI contract |
| Plugin CLI | `cli/ea_plugin_cli/` | Python | `encre-plugin` init/sdk/build/verify/publish/catalog |
| Plugin registry | `ea-cwh/` | Python | Offline `catalog.json` + `catalog.d/` |
| Tests | `backend/tests/`, `harness/tests/` | Python | Only allowed test locations |

`desktop/` contains no agent logic; `harness/` contains no UI or IM code.
`backend/` holds tests/benchmarks only.

**Data flow:** IM connector / desktop → `core/encre_agent` (WS protocol or gateway) →
`harness/encre` (`EncreLoop`) → `encre-core` via `encre.native_api` (kernel seam; `encre._native` is internal) → events back.

## Navigation — open one file

| Need | File |
|---|---|
| Repo map, entry points, commands, versions | [`AGENTS/00-overview/README.md`](AGENTS/00-overview/README.md) |
| Rust modules, `_native` functions, native bridge | [`AGENTS/10-native/README.md`](AGENTS/10-native/README.md) |
| Loop phases, backends, tools, skills, plugins, memory | [`AGENTS/20-harness/README.md`](AGENTS/20-harness/README.md) |
| WS/HTTP protocol, handlers, IM gateway, `ea_tools` | [`AGENTS/30-gateway/README.md`](AGENTS/30-gateway/README.md) |
| Electron main/preload, IPC, renderer, ESD, stream events | [`AGENTS/40-desktop/README.md`](AGENTS/40-desktop/README.md) |
| SDK exports, `encre-plugin`, catalog, plugin package contract | [`AGENTS/50-plugins/README.md`](AGENTS/50-plugins/README.md) |
| `build.py` pipeline, CI, artifacts, versioning | [`AGENTS/60-build-ci/README.md`](AGENTS/60-build-ci/README.md) |
| Conventions, doc-sync matrix, visibility, governance | [`AGENTS/70-conventions/README.md`](AGENTS/70-conventions/README.md) |

Every category folder contains `_modules.md` (file index) and **one Markdown page per source
file** (classes, fields, members, signatures, constants, EXPOSED/PUBLIC/INTERNAL labels).
Open those pages instead of reading source files blindly.

Quick lookups: `grep -n "class X" <file>`; loop entry `harness/encre/loop/runner.py`
(`EncreLoop.run`); server entry `core/encre_agent/server/app.py` (`EncreServer`, `run_server`);
desktop entry `desktop/main.ts`; renderer entry `desktop/renderer/src/app.ts`.

## Getting started

```powershell
# Python 3.11+; Rust 1.65+; Node 20 (build) / 22 (CI SDK job)
pip install -e core -e "harness[dev]" -e cli   # add "core[all]" for every IM extra
cd native; cargo build --release -p encre-py
cd ..; python -m encre_agent.server.app --port 7110
cd desktop; npm install; npm run build; npm start
```

There is no `python -m encre`; the gateway is `encre_agent.server.app` (or packaged
`encre-server`). Desktop connects to `ws://127.0.0.1:7110/ws`.

## Commands

| Task | Command |
|---|---|
| Full build / installers | `python build.py` |
| Build CLI / vendor plugins | `python build.py cli` / `python build.py vendor` |
| Clean | `python build.py clean` |
| Desktop | `npm run build`, `npm start`, `npm run typecheck` (in `desktop/`) |
| Rust | `cargo check -p encre -p encre-py`; `cargo test -p encre --lib` (never plain `cargo test`) |
| Python lint/format | `ruff check --config pyproject.toml ...` (rule selection lives in root `pyproject.toml`), `ruff format` |
| Tests | `pytest backend/tests/`; `pytest harness/tests/` |

## Documentation contract (mandatory)

1. Any change that adds, removes, renames, or changes the purpose/parameters of a class,
   module, function, IPC channel, WS message, route, event, config key, CLI command, or
   plugin field **must** update the matching `AGENTS/*.md` file in the same change.
2. Anything that changes the summary in this file must update this file too.
3. Verify every path/symbol you write against the source; no speculative docs.
4. Mapping table: [`AGENTS/70-conventions/README.md`](AGENTS/70-conventions/README.md);
   visibility rules: [`AGENTS/70-conventions/visibility.md`](AGENTS/70-conventions/visibility.md).
5. Code must compile with **0 errors and 0 warnings** before the change is considered done.

## No feature stacking (mandatory)

See the mandatory section at the top of this file. Encre Agent ships **one flagship
implementation per capability**. Never accumulate parallel
implementations.

- **Replace, do not stack.** A new implementation must replace the old one in the same change.
  Do not add a second path beside an existing one.
- **Full migration first.** Before deleting, migrate every call site: harness, gateway
  protocol/handlers, plugins (`ea-*`), desktop IPC/preload/renderer, SDK, CLI, config keys,
  persisted data, docs, and tests.
- **Delete the old completely.** Remove the old module/function/route/flag/alias/compat shim,
  dead branches, stale config keys, stale docs, and duplicated helpers. No "deprecated but
  kept" leftovers unless the user explicitly asks for a transition window.
- **Converge duplication.** If two components already do the same thing, consolidate into the
  canonical one instead of wrapping both.
- **Verify zero residue.** `rg` for the old symbol/path/channel/config key, then build and
  typecheck. If any reference remains, the migration is not done.
- Full protocol: [`AGENTS/70-conventions/migration.md`](AGENTS/70-conventions/migration.md).

## Directory governance

- Working plans and progress ledgers -> `tmp/plans/`. Executable plans never live in `docs/`.
- Temporary content → `tmp/<category>/` (`python/`, `js/`, `demos/`, `logs/`, `data/`,
  `backups*/`). Never at repo root or inside component dirs.
- Official docs → `docs/` (`adr/`, `architecture/`, `audit/`, `help/`, `legal/`, plus
  CONTRIBUTING/SECURITY/CHANGELOG). Working reports are not docs.
- Agent component reference → `AGENTS/` folder (this root file stays the short entry summary).
- Tests → `backend/tests/` or `harness/tests/`. Helper scripts → `desktop/scripts/` or a
  package `tools/` dir. Root `build.py` is the only root script.
- Never create root scratch files, stray `__init__.py`, or source-tree backups.
- `pelican-bike/` and `pdres_work/` are unrelated: do not modify, import, or document.

## Key conventions

- Python: absolute imports. The harness owns the importable `encre` package (`harness/encre/`);
  the product layer is the separate regular package `encre_agent` (`core/encre_agent/`,
  `__init__.py` exposes `__version__` only). Only `encre.pluginapi` is shared with plugins.
- Plugins: standalone packages, own `pyproject.toml`, entry point
  `ea.plugins = "<module>:create_plugin"`; only `encre.pluginapi` is shared API.
- TypeScript: strict, `noEmit`; renderer is imperative TS DOM bundled by esbuild
  (`desktop/build.js`) — do not assume React/JSX.
- Rust: edition 2021; PyO3 `abi3-py39`; core package is `encre`, binding lib is `_native`.
- Git: `feat/<name>` / `fix/<name>`, conventional commits, PRs link `Closes #xxx`.
- Never modify or strip copyright headers.

## Workflows

- **Add an IM platform** → new `core/ea_tools/ea-connector-<name>/` plugin implementing
  `BasePlatformAdapter`, registered through `PlatformRegistry`. Do not add folders under
  `core/encre_agent/gateway/platforms/`.
- **Add a skill/tool** → `encre-plugin init ea-skill-<name>` (or `ea-tool-<name>`), implement
  `create_plugin()`, then `build` → `verify` → `publish`.
- **Modify agent behavior** → `harness/encre/` (`loop/phases/` for turn phases; no UI code).
- **Modify the protocol** → `core/encre_agent/server/protocol.py` + `core/encre_agent/protocol/handlers/`,
  then update the desktop client plus `AGENTS/30-gateway/README.md` and
  `AGENTS/40-desktop/README.md`.
- **Modify the UI** → `desktop/renderer/src/`; run `npm run typecheck` and `npm run build`.
- **Add an IPC channel** → `desktop/main.ts` + `desktop/preload.ts` +
  `AGENTS/40-desktop/README.md`.
- **Replace a feature** → follow [`AGENTS/70-conventions/migration.md`](AGENTS/70-conventions/migration.md):
  migrate every consumer, delete the old implementation and its residue, then update docs.
- **Fix a Python bug** → `core/encre_agent/` or `harness/encre/`, then `ruff format` + `pytest`.

## Gotchas

- **Build order matters:** Rust → wheels → server/CLI → vendor → frontend → installer.
- **`_native` ownership:** belongs to the harness (`harness/encre/_native.pyd`); `build.py`
  and `desktop/build.js` scrub stray copies from `core/encre_agent/`. No hot reload: rebuild Rust.
- **Desktop build is esbuild-based** (`node build.js`), not Vite; `npm run build` also syncs
  the native binary. `renderer/bundle.js`, `dist/` are generated.
- **Plugin market is offline:** the desktop reads the installed `ea-cwh` catalog; no network
  at render time.
- **Config & data:** credentials/settings live in `config.yaml` (never commit); runtime state
  lives under the data root (`data/`, override with `ENCRE_DATA_DIR`) as JSON/JSONL files.
- **`_native` is a compiled artifact** — never hand-edit; regenerate with cargo.
- **Multiple `pyproject.toml`s** (`core/`, `harness/`, `cli/`, `ea-cwh/`); install with extras.
- **Help site** under `docs/help/` has its own `node_modules/` and build output — edit the
  VitePress source only.
