# `AGENTS/20-harness/plugins/options.md`

<!-- sandbox-cli-grants -->
# `harness/encre/plugins/options.py`

**Purpose** — Persisted per-plugin capability switches backing the plugin detail page (`plugin_configure`).

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Source | [options.py](../../../harness/encre/plugins/options.py) |

| Symbol | Signature | Purpose |
|---|---|---|
| `OPTION_KINDS` | `frozenset` | Allowed kinds: `surface`, `resource`, `ui`, `tool`, `connector`, `mcp`, `agent`, `rule`, `hook`, `backend`, `context`, `memory`. |
| `options_path` | `def options_path() -> Path` | `<data_dir>/plugins/state/options.json`. |
| `option_enabled` | `def option_enabled(plugin: str, kind: str, key: str) -> bool` | Missing row means enabled (`True`). |
| `set_option_enabled` | `def set_option_enabled(plugin: str, kind: str, key: str, enabled: bool) -> bool` | Persist a switch; only `False` is stored, enabling deletes the row. Returns whether the effective state changed. |
| `plugin_options` | `def plugin_options(plugin: str) -> dict[str, dict[str, bool]]` | Snapshot for `plugin_state` (`options` field). |
| `filter_resource_grants` | `def filter_resource_grants(plugin: str, resources: dict[str, Any] | None) -> dict[str, Any]` | Drop resource grants whose `resource/<key>` switch is off. |
| `manifest_with_resource_options` | `def manifest_with_resource_options(manifest: Any) -> Any` | Return a manifest with disabled resource grants removed (or the original when unchanged); the single effective-resource view shared by activation, transport and CLI resolution. |
