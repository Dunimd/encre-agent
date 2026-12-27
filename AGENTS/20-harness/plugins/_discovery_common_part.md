# `harness/encre/plugins/_discovery_common_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 214 lines |
| Tag | — |
| `__all__` | — |
| Source | [_discovery_common_part.py](../../../harness/encre/plugins/_discovery_common_part.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_ENTRY_POINT_GROUP`, `_EA_ENTRY_POINT_GROUP`, `_IMPORT_LOCK`, `_EA_PACKAGE_DIR_PREFIXES`, `_attach_packaged_contributions`, `_StaticToolDescriptor`, `_ProcessLazyPlugin`, `_STATIC_LITERAL_FIELDS`, `_static_plugin_meta`, `_is_product_generated`

- `_STATIC_LITERAL_FIELDS` projects `provides_connectors` (unified `im`/`mcp` descriptors).
- `_is_product_generated` returns true for any generated connector package (`generated` tag plus at least one canonical connector descriptor of either subtype).

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.plugins')` |
| `_ENTRY_POINT_GROUP` | `'encre.plugins'` |
| `_EA_ENTRY_POINT_GROUP` | `'ea.plugins'` |
| `_IMPORT_LOCK` | `threading.RLock()` |
| `_EA_PACKAGE_DIR_PREFIXES` | `PLUGIN_PACKAGE_PREFIXES` (`('ea-skill-', 'ea-connector-', 'ea-tool-', 'ea-plugin-')`) |
| `_STATIC_LITERAL_FIELDS` | `frozenset({'name', 'version', 'description', 'display_name', 'icon', 'author', …` |

## Classes

### `_StaticToolDescriptor`

Visibility: **INTERNAL** · Inert tool metadata for an out-of-process shell (never executes in host).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(name: str, description: str='', input_schema: dict[str, Any] \| None=None) -> None` |  | INTERNAL |
| `execute` | `def execute(**kwargs: Any) -> Any` |  | PUBLIC |

### `_ProcessLazyPlugin` (EncrePlugin)

Visibility: **INTERNAL** · Out-of-process shell for untrusted plugin code.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(manifest: PluginManifest) -> None` |  | INTERNAL |
| `get_tools` | `def get_tools() -> list[Any]` |  | PUBLIC |
| `get_skills` | `def get_skills() -> list[Any]` |  | PUBLIC |
| `get_hooks` | `def get_hooks() -> list[Any]` |  | PUBLIC |
| `on_activate` | `def on_activate(context: Any=None) -> None` |  | PUBLIC |
| `on_deactivate` | `def on_deactivate() -> None` |  | PUBLIC |

