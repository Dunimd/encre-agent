# `harness/encre/tools/discovery.py`

**Purpose** — Tool discovery and search over the live registry: every registered tool is visible and callable; plugin enable/disable and activation own availability.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 396 lines |
| Tag | — |
| `__all__` | BASE_TOOLS, ToolDiscovery |
| Source | [discovery.py](../../../harness/encre/tools/discovery.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BASE_TOOLS` | constant | `frozenset[str]` | The 21 built-in/control tool names, kept for diagnostics; visibility now covers every registered tool. | EXPOSED |
| `ToolDiscovery` | class | `class ToolDiscovery` | BM25 index and payload builder over every registered tool. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_TOKEN_RE`, `_bm25_tokenize`, `_IndexEntry`, `_bm25_scores`

## Module constants

| Name | Value |
|---|---|
| `_TOKEN_RE` | `re.compile('[A-Za-z][A-Za-z0-9_]*')` |
| `BASE_TOOLS` | `frozenset({'file_read', 'file_write', 'file_edit', 'bash', 'bash_output', 'bash_kill', 'bash_list', 'process_list', 'process_kill', 'web_search', 'manage', 'plugin_api', 'memory_create', 'memory_read', 'memory_update', 'memory_search', 'memory_link', 'memory_status', 'memory_profile'})` |

## Visibility model

Registration is activation. Every tool in the live `ToolRegistry` (built-ins,
activated/enabled plugin tools, configured MCP connector tools, host tools) is
immediately visible in the model payload built by `get_active_tools_payload`
and callable; disabling or deactivating the owning plugin unregisters its
tools. There is no per-session hidden-tool state, no `activate_tools` /
`inherit_activation` step, and no SDK pinning: child sessions share the same
live registry. `manage(action="discover")` is read-only search over that
inventory, and `is_tool_visible(name)` enforces registry membership in the
normal and streaming-pre-execution paths. Weak-model profiles may still filter
the offered payload without affecting execution.

## Classes

### `_IndexEntry`

Visibility: **INTERNAL** · Internal index entry for one tool in the BM25 search index.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `category` | `str` | `` |
| `description` | `str` | `` |
| `triggers` | `list[str]` | `` |
| `tokens` | `Counter[str]` | `` |
| `length` | `int` | `` |

### `ToolDiscovery`

Visibility: **EXPOSED** · BM25 index and payload builder over the live tool registry.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(registry: ToolRegistry) -> None` | Initialize the discovery index backed by a ToolRegistry. | PUBLIC |
| `_registry_signature` | `def _registry_signature() -> int` | Compute a hash of the current registry contents for cache invalidation. | INTERNAL |
| `_ensure_built` | `def _ensure_built() -> None` | Rebuild the search index if the registry has changed. | INTERNAL |
| `_build` | `def _build() -> None` | Build the BM25 index from all tools in the registry. | INTERNAL |
| `_score` | `def _score(query_tokens: list[str], entry: _IndexEntry, k1: float=1.5, b: float=0.75) -> float` | Compute BM25 relevance score for an entry against query tokens. | INTERNAL |
| `search` | `def search(query: str, *, top_k: int=5, category: str \| None=None, exclude: set[str] \| None=None) -> list[dict[str, Any]]` | Search every registered tool by BM25 relevance for informational lookup. | PUBLIC |
| `list_by_category` | `def list_by_category() -> dict[str, list[str]]` | List all indexed tools grouped by category. | PUBLIC |
| `get_active_tool_names` | `def get_active_tool_names() -> list[str]` | Every registered tool name the model may call right now. | PUBLIC |
| `is_tool_visible` | `def is_tool_visible(name: str) -> bool` | True when *name* currently exists in the live registry. | PUBLIC |
| `search_plugins` | `def search_plugins(query: str, *, top_k: int=5) -> list[dict[str, Any]]` | Search *installed* plugins (activated or dormant) by manifest text; cards carry `installed: True`. | PUBLIC |
| `get_active_tools_payload` | `def get_active_tools_payload(fmt: str='openai', profile: Any=None) -> list[dict[str, Any]]` | Materialize every registered tool as backend-format dicts (cache-aware; weak-model profile filtering applied here only). | PUBLIC |

