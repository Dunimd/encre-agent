# `harness/encre/plugins/tool_meta.py`

**Purpose** — Authoritative tool UI metadata: built-in catalog + plugins, one list out.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 256 lines |
| Tag | — |
| `__all__` | — |
| Source | [tool_meta.py](../../../harness/encre/plugins/tool_meta.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `collect_tool_meta` | function | `def collect_tool_meta(tools: Iterable[Any]=(), plugin_entries: Iterable[Any]=(), include_builtin: bool=True) -> list[dict[str, Any]]` | Merge every tool UI declaration into one ``[{name, meta, source}]`` list. | PUBLIC |
| `tool_meta_by_name` | function | `def tool_meta_by_name(tools: Iterable[Any]=(), plugin_entries: Iterable[Any]=(), include_builtin: bool=True) -> dict[str, dict[str, Any]]` | Same merge as :func:`collect_tool_meta`, keyed by tool name. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_ALLOWED_KEYS`, `_HIDE_ACTIONS`, `_PROPS_SCALARS`, `_builtin_tools`, `_deep_merge`, `_sanitize`

## Module constants

| Name | Value |
|---|---|
| `_ALLOWED_KEYS` | `frozenset({'icon', 'label', 'card', 'body', 'hidden', 'prefix', 'result', 'keys', 'terminal_labels', 'hint', 'extends', …` |
| `_HIDE_ACTIONS` | `frozenset({'stop'})` |
| `_PROPS_SCALARS` | `(str, int, float, bool)` |
| `SOURCE_CATALOG` | `'builtin-catalog'` |
| `SOURCE_TOOL` | `'builtin-tool'` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_builtin_tools` | `def _builtin_tools() -> list[Any]` | Every registered builtin tool instance, cached per process. | INTERNAL |
| `_deep_merge` | `def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]` | Shallow-merge ``override`` onto ``base``, recursing one level for dicts. | INTERNAL |
| `_sanitize` | `def _sanitize(meta: Any) -> dict[str, Any]` | Keep only known, JSON-serialisable keys. | INTERNAL |
| `collect_tool_meta` | `def collect_tool_meta(tools: Iterable[Any]=(), plugin_entries: Iterable[Any]=(), include_builtin: bool=True) -> list[dict[str, Any]]` | Merge every tool UI declaration into one ``[{name, meta, source}]`` list. | PUBLIC |
| `tool_meta_by_name` | `def tool_meta_by_name(tools: Iterable[Any]=(), plugin_entries: Iterable[Any]=(), include_builtin: bool=True) -> dict[str, dict[str, Any]]` | Same merge as :func:`collect_tool_meta`, keyed by tool name. | PUBLIC |

## Phase 6.1 additions

- `_builtin_tools()` now builds the control tools plus every `get_tools()` from `encre.builtin_plugins`; a failing built-in logs a warning and is skipped.
- Plugin entries may carry `defaults` (manifest-derived icon/label from `PluginResources._plugin_tool_defaults`); `collect_tool_meta` merges them **below** catalog / tool `ui` / explicit plugin `meta`, so defaults only fill fields no other declaration provided.
