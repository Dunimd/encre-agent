# `harness/encre/plugins/types.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 714 lines |
| Tag | — |
| `__all__` | — |
| Source | [types.py](../../../harness/encre/plugins/types.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PluginSource` | class | `class PluginSource` | Where a plugin is loaded from, also driving discovery priority. | PUBLIC |
| `PluginState` | class | `class PluginState` | Explicit lifecycle state of a plugin inside the registry. | PUBLIC |
| `PluginKind` | class | `class PluginKind` | The four package kinds: `skill`, `connector`, `tool`, `core`. | PUBLIC |
| `ConnectorKind` | class | `class ConnectorKind` | Connector subtype discriminator (`im` / `mcp`) inside the unified connector kind. | PUBLIC |
| `connector_entry` | function | `def connector_entry(kind: ConnectorKind \| str, name: str, **fields: Any) -> dict[str, Any]` | Build one canonical connector descriptor (`{"kind", "name", ...}`) for `provides_connectors`. | PUBLIC |
| `connector_is` | function | `def connector_is(entry: Any, kind: ConnectorKind \| str \| None = None) -> bool` | True when an entry is a valid connector descriptor, optionally matching one subtype. | PUBLIC |
| `PluginManifest` | class | `class PluginManifest` | Metadata describing a plugin. | PUBLIC |
| `EncrePlugin` | class | `class EncrePlugin` | Protocol for installable plugins. | PUBLIC |
| `PLUGIN_KIND_PREFIXES` | constant | `dict[PluginKind, str]` | Canonical prefix per kind: `ea-skill-`, `ea-connector-`, `ea-tool-`, `ea-plugin-`. | PUBLIC |
| `PLUGIN_PACKAGE_PREFIXES` | constant | `tuple[str, ...]` | Every accepted package prefix (values of `PLUGIN_KIND_PREFIXES`). | PUBLIC |
| `plugin_kind_for_name` | function | `def plugin_kind_for_name(name: str) -> PluginKind \| None` | Return the kind encoded by a package-name prefix, or `None`. | PUBLIC |
| `plugin_package_prefix` | function | `def plugin_package_prefix(kind: PluginKind \| str) -> str` | Return the canonical package prefix for a kind. | PUBLIC |

## Classes

### `PluginSource` (Enum)

Visibility: **PUBLIC** · Where a plugin is loaded from, also driving discovery priority.

### `PluginState` (Enum)

Visibility: **PUBLIC** · Explicit lifecycle state of a plugin inside the registry.

### `PluginManifest`

Visibility: **PUBLIC** · Metadata describing a plugin.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `version` | `str` | `` |
| `description` | `str` | `''` |
| `display_name` | `str` | `''` |
| `icon` | `str` | `''` |

A blank or malformed `icon` is not an error: the renderer shows the shared
`layout-grid` default (the Settings → Plugins glyph). A valid value is a
package-relative image path, a lucide name, or one emoji.
| `author` | `str` | `''` |
| `co_authors` | `list[str]` | `field(default_factory=list)` |
| `license` | `str` | `''` |
| `tags` | `list[str]` | `field(default_factory=list)` |
| `source` | `PluginSource` | `PluginSource.INSTALLED` |
| `tier` | `str` | `'user'` |
| `dependencies` | `list[str]` | `field(default_factory=list)` |
| `engines` | `dict[str, str]` | `field(default_factory=dict)` |
| `activation` | `str` | `'deferred'` |
| `activation_events` | `list[str]` | `field(default_factory=list)` |
| `permissions` | `list[str]` | `field(default_factory=list)` |
| `homepage` | `str` | `''` |
| `email` | `str` | `''` |
| `repository` | `str` | `''` |
| `docs` | `str` | `''` |
| `provides_tools` | `list[str]` | `field(default_factory=list)` |
| `provides_skills` | `list[str]` | `field(default_factory=list)` |
| `provides_hooks` | `list[Any]` | `field(default_factory=list)` |
| `provides_backends` | `list[str]` | `field(default_factory=list)` |
| `contributes` | `dict[str, Any]` | `field(default_factory=dict)` |
| `transport` | `str` | `'local'` |
| `allow_local` | `bool` | `False` |
| `endpoint` | `str` | `''` |
| `resource_limits` | `dict[str, Any]` | `field(default_factory=dict)` |
| `integrity` | `str` | `''` |
| `factory` | `str` | `''` |
| `pkg_dir` | `str` | `''` |
| `provides_context` | `list[str]` | `field(default_factory=list)` |
| `provides_ui` | `list[str]` | `field(default_factory=list)` |
| `provides_memory` | `list[str]` | `field(default_factory=list)` |
| `provides_connectors` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `provides_agent` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `provides_rules` | `list[str]` | `field(default_factory=list)` |
| `requires_bins` | `list[str]` | `field(default_factory=list)` |
| `binaries` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `bootstrap` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `bin_probes` | `dict[str, Any]` | `field(default_factory=dict)` |
| `env` | `dict[str, str]` | `field(default_factory=dict)` |
| `auth` | `dict[str, Any]` | `field(default_factory=dict)` |
| `tools_meta` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `danger_levels` | `dict[str, str]` | `field(default_factory=dict)` |
| `resources` | `dict[str, Any]` | `field(default_factory=dict)` |
| `ui_permissions` | `dict[str, Any]` | `field(default_factory=dict)` |
| `hidden` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `resources_payload` | `def resources_payload() -> str` | Compile the ``resources`` grants into the engine payload (JSON string). The plugin's own package directory and ``context.data_dir`` are implicitly granted for read and write; everything else is fail-closed. | PUBLIC |
| `ui_permissions_payload` | `def ui_permissions_payload() -> str` | Compile the ``ui_permissions`` declaration into the engine payload. | PUBLIC |
| `encre_engine` | `@property def encre_engine() -> str` | Authoritative harness compatibility range (``engines["encre"]``). | PUBLIC |
| `encre_engine` | `@encre_engine.setter def encre_engine(value: str) -> None` | Set ``engines["encre"]``. | PUBLIC |
| `is_lazy` | `@property def is_lazy() -> bool` | True when code activation must wait for an activation event. | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialise the manifest to a JSON-friendly dict (source as string). | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> PluginManifest` | Build a manifest from a JSON-friendly dict (unknown keys ignored). | PUBLIC |

### `EncrePlugin`

Visibility: **PUBLIC** · Protocol for installable plugins.

| Field | Type | Default |
|---|---|---|
| `manifest` | `PluginManifest` | `` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_tools` | `def get_tools() -> list[Any]` | Return tools provided by this plugin. | PUBLIC |
| `get_skills` | `def get_skills() -> list[Any]` | Return skills provided by this plugin. | PUBLIC |
| `get_hooks` | `def get_hooks() -> list[tuple[str, Any]]` | Return (event_type, handler) pairs provided by this plugin. | PUBLIC |
| `get_backends` | `def get_backends() -> dict[str, Any]` | Return {name: backend_class} provided by this plugin. | PUBLIC |
| `get_context_providers` | `def get_context_providers() -> list[Any]` | Return context providers that inject messages into the agent context. | PUBLIC |
| `get_ui_providers` | `def get_ui_providers() -> list[Any]` | Return UI providers that inject components into the desktop renderer. | PUBLIC |
| `get_gateway_adapters` | `def get_gateway_adapters() -> list[Any]` | Return IM platform gateway adapters (Telegram, WeChat, etc.). | PUBLIC |
| `get_memory_stores` | `def get_memory_stores() -> list[Any]` | Return alternative memory storage backends. | PUBLIC |
| `get_tool_meta` | `def get_tool_meta() -> list[dict[str, Any]]` | Return tool presentation overrides for this plugin's tools. | PUBLIC |
| `on_activate` | `def on_activate(context: Any=None) -> None` | Called when the plugin is activated. | PUBLIC |
| `on_deactivate` | `def on_deactivate() -> None` | Called when the plugin is deactivated. | PUBLIC |
| `get_config_schema` | `def get_config_schema() -> dict[str, Any] \| None` | Return JSON Schema for plugin configuration, or None. | PUBLIC |
| `validate_config` | `def validate_config(_config: dict[str, Any]) -> list[str]` | Validate plugin configuration. Returns list of errors (empty = valid). | PUBLIC |
| `get_rules` | `def get_rules() -> list[dict[str, Any]]` | Return rule documents provided by this plugin. | PUBLIC |

## Plugin-only contributions (sync)

- `PluginManifest.provides_rules: list[str]` (emitted by `to_dict`).
- `PluginManifest.provides_connectors: list[dict[str, Any]]` is the single
  declarative connector surface; each entry is built with `connector_entry`
  and carries `kind` (`im` / `mcp`) plus `name`. `connector_is(entry, kind)`
  is the shared subtype predicate used by discovery, registry, resources and
  packaging.
- `EncrePlugin.get_skills()` now defaults to `load_manifest_skills(self.manifest)`; `EncrePlugin.get_rules()` defaults to `load_manifest_rules(self.manifest)`.
