# `harness/encre/plugins/_packaging_spec_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 289 lines |
| Tag | — |
| `__all__` | — |
| Source | [_packaging_spec_part.py](../../../harness/encre/plugins/_packaging_spec_part.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PackageSpec` | class | `class PackageSpec` | A contribution converted into a standard EA Python plugin package. | PUBLIC |
| `package_name` | function | `def package_name(kind: str, name: str, *, connector_kind: str='') -> str` | Return the canonical plugin identity for a converted contribution. | PUBLIC |
| `skill_spec` | function | `def skill_spec(name: str, description: str, body: str, *, source: str='user') -> PackageSpec` | Convert a skill (SKILL.md text) into a standard package spec. | PUBLIC |
| `connector_spec` | function | `def connector_spec(kind: ConnectorKind \| str, name: str, payload: dict[str, Any] \| None=None, *, source: str='user') -> PackageSpec` | Convert an IM/MCP connector payload into a unified connector package spec (`kind='connector'`, `connector_kind` selects the subtype); MCP validates `command`/`url` and rejects internal built-in names (`exa`). | PUBLIC |
| `agent_spec` | function | `def agent_spec(definition: dict[str, Any], *, source: str='user') -> PackageSpec` | Convert a sub-agent definition into a standard package spec. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_SAFE_RE`, `_SIG_FILENAME`, `_MAX_ZIP_BYTES`, `_MAX_UNPACKED_BYTES`, `_EA_PKG_PREFIXES`, `_safe_pkg_name`, `_skill_md`

## Module constants

| Name | Value |
|---|---|
| `KIND_CONTRIBUTES_KEY` | `{'skill': 'skills', 'rule': 'rules', 'connector': 'connectors', 'agent': 'agents'}` |
| `KIND_PROVIDES_FIELD` | `{'skill': 'provides_skills', 'rule': 'provides_rules', 'connector': 'provides_connectors', 'agent': 'provides_agent'}` |
| `_KIND_ICONS` | `{'skill': 'sparkles', 'rule': 'list-checks', 'connector': 'plug', 'agent': 'bot'}` |
| `_SAFE_RE` | `re.compile('[^\\w.-]+', re.UNICODE)` |
| `_SIG_FILENAME` | `'encre-plugin.sig'` |
| `_MAX_ZIP_BYTES` | `32 * 1024 * 1024` |
| `_MAX_UNPACKED_BYTES` | `128 * 1024 * 1024` |
| `_EA_PKG_PREFIXES` | `PLUGIN_PACKAGE_PREFIXES` (`('ea-skill-', 'ea-connector-', 'ea-tool-', 'ea-plugin-')`) |
| `_KIND_TO_PLUGIN_KIND` | `{'skill': PluginKind.SKILL, 'rule': PluginKind.CORE, 'connector': PluginKind.CONNECTOR, 'agent': PluginKind.CONNECTOR}` |

## Classes

### `PackageSpec`

Visibility: **PUBLIC** · A contribution converted into a standard EA Python plugin package.

| Field | Type | Default |
|---|---|---|
| `kind` | `str` | ```` |
| `name` | `str` | ```` |
| `description` | `str` | `''` |
| `connector_kind` | `str` | `''` |
| `entries` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `files` | `dict[str, str]` | `field(default_factory=dict)` |
| `source_dir` | `Path \| None` | `None` |
| `ident` | `str` | `''` |
| `display_name` | `str` | `''` |
| `author` | `str` | `'user'` |
| `source` | `str` | `'user'` |
| `provides` | `dict[str, Any]` | `field(default_factory=dict)` |
| `root_payload` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | INTERNAL |
| `plugin_name` | `@property def plugin_name() -> str` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `package_name` | `def package_name(kind: str, name: str, *, connector_kind: str='') -> str` | Return the canonical plugin identity for a converted contribution. | PUBLIC |
| `skill_spec` | `def skill_spec(name: str, description: str, body: str, *, source: str='user') -> PackageSpec` | Convert a skill (SKILL.md text) into a standard package spec. | PUBLIC |
| `connector_spec` | `def connector_spec(kind: ConnectorKind \| str, name: str, payload: dict[str, Any] \| None=None, *, source: str='user') -> PackageSpec` | Convert an IM/MCP connector payload into a unified connector package spec; MCP validates config and rejects internal built-in names (`exa`). | PUBLIC |
| `agent_spec` | `def agent_spec(definition: dict[str, Any], *, source: str='user') -> PackageSpec` | Convert a sub-agent definition into a standard package spec. | PUBLIC |
