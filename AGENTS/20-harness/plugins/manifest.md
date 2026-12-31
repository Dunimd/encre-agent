# `harness/encre/plugins/manifest.py`

**Purpose** — ``encre-plugin.json`` declarative manifest support.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 420 lines |
| Tag | — |
| `__all__` | — |
| Source | [manifest.py](../../../harness/encre/plugins/manifest.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `is_valid_plugin_name` | function | `def is_valid_plugin_name(name: Any) -> bool` | True when *name* is safe to use as a plugin identity. | PUBLIC |
| `load_manifest` | function | `def load_manifest(path: Path) -> PluginManifest \| None` | Parse an ``encre-plugin.json`` file into a :class:`PluginManifest`. | PUBLIC |
| `DeclarativePlugin` | class | `class DeclarativePlugin` | A plugin defined purely by ``encre-plugin.json`` (no Python code). | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `MANIFEST_FILENAME` | `'encre-plugin.json'` |
| `_SUPPORTED_ENGINES` | `{'python', 'typescript', 'rust'}` |
| `_ENGINE_KEYS` | `_SUPPORTED_ENGINES \| {'encre'}` |
| `_NAME_MAX_LEN` | `128` |

## Classes

### `DeclarativePlugin` (EncrePlugin)

Visibility: **PUBLIC** · A plugin defined purely by ``encre-plugin.json`` (no Python code).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_declarative_static` | `True` (class attribute; marks a pure declarative plugin whose static manifest surfaces are exempt from runtime permission tokens) | PUBLIC |
| `__init__` | `def __init__(manifest: PluginManifest, plugin_dir: Path) -> None` |  | PUBLIC |
| `get_skills` | `def get_skills() -> list[Any]` | Load skill files declared in ``contributes.skills``. | PUBLIC |
| `get_commands` | `def get_commands() -> list[dict[str, Any]]` | Return slash-command definitions from ``contributes.commands``. | PUBLIC |
| `get_templates` | `def get_templates() -> list[dict[str, Any]]` | Return template definitions from ``contributes.templates``. | PUBLIC |
| `get_tool_meta` | `def get_tool_meta() -> list[dict[str, Any]]` | Return tool presentation overrides from ``contributes.tools_meta``. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `is_valid_plugin_name` | `def is_valid_plugin_name(name: Any) -> bool` | True when *name* is safe to use as a plugin identity. | PUBLIC |
| `load_manifest` | `def load_manifest(path: Path) -> PluginManifest \| None` | Parse an ``encre-plugin.json`` file into a :class:`PluginManifest`. | PUBLIC |

`load_manifest` also reads the optional `hidden` boolean (default `false`): an
internal plugin stays registered and active but is kept out of user-facing
plugin surfaces (market, installed list, search).

## Plugin-only contributions (sync)

- `load_manifest_skills(manifest)` / `load_manifest_rules(manifest)` load `contributes.skills` / `contributes.rules` entries (`{name?, path}` relative to `pkg_dir`, or inline `{name, content}` for rules) into skill definitions / rule dicts. `_resolve_package_file(pkg_dir, rel)` rejects paths escaping the package.
- `load_manifest` parses `contributes.rules` into `PluginManifest.provides_rules`.
- `load_manifest` parses `contributes.connectors` into `PluginManifest.provides_connectors`: each entry is normalized through `connector_entry(kind, name, ...)` for `im`/`mcp`; invalid entries are logged and skipped. The old `contributes.mcp_servers` and `provides_mcp`/`provides_gateways` fields are gone.
- `DeclarativePlugin.get_skills()` delegates to `load_manifest_skills`.
- JSON manifest loading also normalises `auth` (`dict(raw["auth"])` when it is an object; otherwise `{}`) alongside `requires_bins`, `binaries`, `bootstrap`, `bin_probes` and `env`.

## Module-level functions

| Function | Signature | Purpose |
|---|---|---|
| `load_manifest_rules` | `def load_manifest_rules(manifest: PluginManifest) -> list[dict[str, Any]]` | Load rules declared in ``contributes.rules`` of *manifest*. |
