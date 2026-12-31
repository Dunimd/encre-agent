# `harness/encre/pluginapi/_describe.py`

**Purpose** — Machine-readable self-description of the plugin API. Every entry
is derived from the live objects (`PluginContext`, `PluginManifest`,
`ServiceRegistry`) rather than a hand-written list. This is the single source
consumed by the `plugin_api` tool, the system prompt and
`encre-plugin describe`.

| Field | Value |
|---|---|
| Package | `encre.pluginapi` |
| Size | 1230 lines |
| Tag | — |
| `__all__` | describe, manifest, seams, surfaces, symbol, template, ui_contract |
| Source | [_describe.py](../../../harness/encre/pluginapi/_describe.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `describe` | function | `def describe(registry: Any = None) -> dict[str, Any]` | Full description: exports, surfaces, seams, manifest, submodules, `ui` contract and `template_kinds`. | EXPOSED |
| `manifest` | function | `def manifest() -> dict[str, Any]` | `PluginManifest` fields and permission tokens. | EXPOSED |
| `seams` | function | `def seams(registry: Any = None) -> list[dict[str, Any]]` | Capability seams with the live provider when available. | EXPOSED |
| `surfaces` | function | `def surfaces() -> list[dict[str, Any]]` | Surface name, permission, API class and real method signatures. | EXPOSED |
| `symbol` | function | `def symbol(name: str) -> dict[str, Any] \| None` | Signature and first doc line of one exported symbol. | EXPOSED |
| `template` | function | `def template(name: str='pomodoro', kind: str='full') -> dict[str, Any]` | Complete writable package (`dist`, `module`, `files`, `needs_sdk`, `next_steps`, `notes`). `kind` is `full` (working Pomodoro + sidebar panel), `backend`, `ui`, `tool` or `skill`. `next_steps` includes local installation via `manage(action="plugin_install", path=...)`, deferred activation, PENDING approval and verification. The same generator backs `encre-plugin init`. | EXPOSED |
| `ui_contract` | function | `def ui_contract() -> dict[str, Any]` | Frontend contract: sdk/contract version, `ea-ui-*` classes, RPC names, iframe allowlist, slots, contribution kinds, widget markup, mount points, runtimes, data flow, plugins dir and build steps. Reads `sdk_dist/contract.json` when available. | EXPOSED |

## Internal-only symbols

`_surface_api_info` — reflects `PluginContext.__init__` to map each surface to
its API class; returns `{}` when source is unavailable in a frozen build.
