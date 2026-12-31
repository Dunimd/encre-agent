# Conventions — Coding Rules, Doc Sync, Governance

> Replacement rule: [`migration.md`](migration.md) — never stack features; migrate fully and
> delete the old implementation. Visibility labels: [`visibility.md`](visibility.md).
> Concept single-owner map: [`ownership.md`](ownership.md).
> Cross-platform capability matrix: [`platform-parity.md`](platform-parity.md) — a release
> needs every cell filled.
> Public API contract and snapshot gate: [`public-api.md`](public-api.md).

## Code conventions

| Area | Rule |
|---|---|
| Python imports | Absolute within packages (`from encre_agent.gateway... import ...`). `encre` is a namespace package spanning `core/` and `harness/` — no global `__init__.py` in `core/encre_agent/`. |
| Plugin isolation | Each `core/ea_tools/ea-*` package is standalone; only `encre.pluginapi` is shared API. |
| Rust | Edition 2021; PyO3 0.24 `abi3-py39`; core crate package name is `encre`, binding lib is `_native`. |
| TypeScript | Strict mode in `desktop/tsconfig.json` and `desktop/renderer/tsconfig.json`; renderer is `noEmit`, bundled by esbuild. |
| UI code | Imperative TS DOM modules; no JSX/React imports in the current renderer. |
| Errors | Python: per-module exception hierarchies. Rust: `anyhow` / `thiserror`. |
| Git | Branches `feat/<name>` / `fix/<name>`; conventional commits; PRs link `Closes #xxx`. |
| Copyright | Never modify or strip existing copyright headers. |
| Python future import | Every Python module places `from __future__ import annotations` directly below the copyright header (before the module docstring/comments/imports); only shebang and coding lines may precede it when no copyright header exists. |
| Public API snapshot | When postponed annotations change an exported callable's stored signature text (e.g. adding the future import to a module that lacked it), refresh `harness/tools/api_snapshot.json` with `python harness/tools/api_snapshot.py --update` in the same change and note the migration. |

## Documentation sync (mandatory)

These files are part of the codebase. **Any change to a documented component must update
the matching file in the same change** — do not defer, do not open a follow-up issue.

| If you change… | Update |
|---|---|
| Component boundaries, entry points, commands, versions, top-level layout | `AGENTS/00-overview/README.md` and (if the rule changed) `AGENTS/README.md` |
| Rust module, `#[pyfunction]`, native bridge, permission/sandbox API | `AGENTS/10-native/<crate>/<module>.md` (+ that crate's `_modules.md`) |
| Harness package/module, loop phase, backend, tool, skill, plugin runtime, memory, mode, contract | `AGENTS/20-harness/<package>/<module>.md` |
| WebSocket client/server message, protocol handler, transport, HTTP/admin route, gateway adapter contract, connector, settings key | `AGENTS/30-gateway/<package>/<module>.md` |
| Electron window, IPC channel, preload API, renderer folder/module, stream event, ESD behavior | `AGENTS/40-desktop/main/<file>.md` or `AGENTS/40-desktop/renderer/<path>.md` |
| Plugin UI SDK export, `encre-plugin` command, catalog schema/fields, plugin package contract | `AGENTS/50-plugins/{sdk,cli,registry}/<file>.md`, `AGENTS/50-plugins/packages/<pkg>.md` |
| `build.py` stage/flag, CI workflow, artifact path, version source | `AGENTS/60-build-ci/README.md` |
| A convention, governance rule, visibility label, or this sync matrix | `AGENTS/70-conventions/{README,visibility}.md` |
| Adding or deleting a source file | The generated page itself **and** the parent `_modules.md` index |
| Replacing/removing an existing feature or implementation | [`migration.md`](migration.md), every affected module page, and all migrated consumers |
| Anything that changes the "read this first" summary | `AGENTS.md` |

Triggers include (non-exhaustive): renaming a class/module/file, changing a class's
responsibility, adding/removing parameters or return shapes, new or removed IPC channel,
new WS message type, new config key, new dependency that changes the stack, moved folders.

### Definition of done for a code change

1. Code compiles with **0 errors and 0 warnings** (Rust `cargo check`, TS `npm run typecheck`
   + `npm run build`, Python imports/lint as applicable).
2. Every path and symbol mentioned in the docs was verified against the source.
3. The affected `AGENTS/*.md` file is updated, and `AGENTS.md` if its summary changed.
4. No new stray files outside governed locations.

### Writing rules for these docs

- English only, terse tables, exact repo-relative paths and exact symbol names.
- One fact in one place: link to the sibling category file instead of duplicating.
- Describe what exists in the tree; never document planned work as if it shipped.
- If code and docs disagree, fix the docs immediately in the same change.

## Directory governance

| Content | Location |
|---|---|
| Working plans and progress ledgers | `tmp/plans/`; never `docs/` |
| Official docs (contributing, security, changelog, ADR, architecture, audit, help site, legal) | `docs/` |
| Agent component reference (this folder) | `AGENTS/` |
| Temporary scripts, logs, demos, scratch data, backups | `tmp/<category>/` (`python/`, `js/`, `demos/`, `logs/`, `data/`, `backups*/`) |
| Tests | `backend/tests/` or `harness/tests/` only |
| Desktop helper scripts | `desktop/scripts/` |
| Build/CI outputs | `build/`, `dist/`, `desktop/dist/`, `node_modules/` — generated, never hand-edited |
| Unrelated side projects | `pelican-bike/`, `pdres_work/` — isolated, never touched |

Never create: root-level scratch files, stray `__init__.py`, environment-mimicking dump
folders, or source-tree backup copies.

## Core hardening (2026-12-27)

- `sdk_guard.enforce`/`scan_tree` never exempt third-party `skills/` paths; only bundled `ea-skill-*` CLI helpers are scanned via `scan_bundled_skill_scripts` (which still forbids internal imports, non-exported facade names, dangerous introspection and dynamic import evasion).
- `encre.pluginapi` facades are sealed with explicit exports and opaque-native function wrappers; product-backed optional exports resolve only through `@registered` sources registered by the product layer (harness carries no `encre_agent` import).
- The generated source-reference index should list new internal modules (`plugins/_sdk_guard_analyzer.py`, `capabilities/os_probe.py`) and the moved `RetryObservation` canonical home (`utils/types.py`).
