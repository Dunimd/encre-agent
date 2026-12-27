# Visibility — what is exposed, public, or internal

Every generated page labels its symbols. This file defines the labels and the per-area
exceptions; use it before importing anything across a component boundary.

| Label | Meaning | Consumers |
|---|---|---|
| **EXPOSED** | A contract that crosses a process, package, or trust boundary | Third parties, plugins, desktop, external tools |
| **PUBLIC** | In-repo API intended for other Encre components | Harness, gateway, desktop, SDK, CLI |
| **INTERNAL** | Leading `_`, package-private helper, or implementation detail | Same module/package only |

## Per-area rules

### Native (`10-native/`)

- `#[pyfunction]` / `#[pyclass]` in `encre-py` -> **EXPOSED**, reached from Python through
  `harness/encre/native_api.py` (`from encre import native_api`). `encre.native` is a
  compatibility facade that re-exports `native_api`; internal harness code imports
  `encre.native_api` directly.
- `pub` items in `encre-core` -> **PUBLIC** to the bindings crate, not callable from Python
  directly.
- Non-`pub` items -> **INTERNAL**.
- `_native` is a compiled artifact: only `native_api.py` touches it; product code
  (`core/encre_agent`, `cli/`, `ea-cwh/`) must never import `encre.native` or `encre._native`
  (enforced by `product_kernel_imports()` in `harness/tools/arch_check.py`).

### Harness (`20-harness/`)

- `harness/encre/pluginapi/*` -> **EXPOSED (frozen)**; the only import surface for bundled and
  third-party plugins. Adding/removing anything here is a breaking change.
- `harness/encre/native_api.py` -> **EXPOSED** bridge to Rust (the sole native seam).
- Everything else -> **PUBLIC** if the name is non-underscore, otherwise **INTERNAL**.
- Registry/dispatch objects (`ToolRegistry`, `PluginRegistry`, `EncreSkillRegistry`,
  `AdapterRegistry`, `PlatformRegistry`) are **PUBLIC** extension points; their internal
  collaborators (`PluginDiscovery`, `PluginActivation`, `PluginResources`) are **PUBLIC only
  inside the harness**.

### Gateway (`30-gateway/`)

- `core/encre_agent/server/protocol.py` `Client*` dataclasses and `encode_*` helpers -> **EXPOSED**
  wire contract (desktop and SDK depend on them).
- `core/encre_agent/protocol/handlers/*` -> **PUBLIC** domain handlers; edit them only together with
  the wire contract and `40-desktop/`.
- HTTP `/ws`, `/plugin-assets/*`, admin routes (`/health`, `/sessions`, `/git/*`, ...) ->
  **EXPOSED**.
- `core/encre_agent/gateway/platforms/base.py` -> **EXPOSED** adapter contract for
  `ea-connector-*` plugins; `gateway/run.py`, `platform_registry.py` -> **PUBLIC**.
- Root helpers (`secure_io.py`, `file_store.py`, `session_db.py`, ...) -> **INTERNAL** to the gateway.

### Desktop (`40-desktop/`)

- `ipcMain.handle/on` channels in `main.ts` -> **EXPOSED**.
- `contextBridge.exposeInMainWorld("electronAPI", ...)` keys in `preload.ts` -> **EXPOSED** to
  the renderer.
- Renderer `export`ed modules -> **PUBLIC** inside the renderer only; non-exported functions
  -> **INTERNAL**.
- `window.electronAPI` is the only supported renderer->main path; never use `ipcRenderer`
  directly from renderer code.

### Plugins (`50-plugins/`)

- `plugin.py:create_plugin` -> **EXPOSED** (entry point `ea.plugins`).
- Manifest fields (`name`, `version`, `tier`, `provides_*`, ...) -> **EXPOSED** data contract.
- `skills/<name>/SKILL.md` -> **EXPOSED** skill content.
- `adapter.py` / `tool.py` classes -> **INTERNAL** to that package; the harness sees them only
  through the manifest and `encre.pluginapi`.
- `encre-plugin` subcommands -> **EXPOSED**; `rules.py` helpers -> **INTERNAL**.
- `ea-cwh` public functions (`catalog`, `plugins`, `get`, ...) -> **EXPOSED** to the desktop
  market UI.
- `sdk/src/index.ts` exports -> **EXPOSED** to plugin frontends.

## Changing a visibility

Moving a symbol between labels is an API change:

1. Update the page(s) for the module.
2. Update `AGENTS/50-plugins/README.md` (plugin contracts) or `AGENTS/30-gateway/README.md`
   (wire contract) when a boundary moves.
3. Bump the affected version (`desktop/package.json`, `*/pyproject.toml`).
4. Note the change in `docs/CHANGELOG.md`.
