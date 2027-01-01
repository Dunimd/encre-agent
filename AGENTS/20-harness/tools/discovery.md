# `harness/encre/tools/discovery.py`

**Purpose** — Default model-facing tool payload (host built-ins, bare definitions) plus cached, field-weighted BM25 search over the live registry: every registered tool stays callable; the default payload only lists the host built-in tools, and plugin/MCP/bundled tools are explored via `manage(action="discover")`.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 657 lines |
| Tag | — |
| `__all__` | BASE_TOOLS, CONTROL_TOOLS, ToolDiscovery |
| Source | [discovery.py](../../../harness/encre/tools/discovery.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BASE_TOOLS` | constant | `frozenset[str]` | The 21 built-in plugin tool names always listed in the default payload. | EXPOSED |
| `CONTROL_TOOLS` | constant | `frozenset[str]` | Loop-control workflow tool names (`goal_complete`, `submit_review`) that join the default payload when registered (submission itself is the `ea-tool-submit-review` plugin; review handling stays in the harness). | EXPOSED |
| `ToolDiscovery` | class | `class ToolDiscovery` | BM25 index over every registered tool and builder of the bare default payload. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_TOKEN_RE`, `_CAMEL_WORD_RE`, `_PHRASE_SPLIT_RE`, `_SENTENCE_SPLIT_RE`, `_NEGATIVE_CLAUSE_RE`, `_FILLER_CLAUSES`, `_STOP_WORDS`, `_positive_text`, `_phrase_key`, `_normalise_ascii_token`, `_bm25_tokenize`, `_IndexEntry`, `_bm25_stats`, `_bm25_scores`, `_bare_spec`

## Module constants

| Name | Value |
|---|---|
| `_TOKEN_RE` | `re.compile(r"[A-Za-z0-9]+|[\\u4e00-\\u9fff]+")` |
| `_NAME_TOKEN_BOOST` | `5.0` |
| `_TRIGGER_TOKEN_BOOST` | `1.5` |
| `_EXACT_NAME_BOOST` | `20.0` |
| `_SEARCH_CACHE_LIMIT` | `64` |
| `BASE_TOOLS` | `frozenset({'file_read', 'file_write', 'file_edit', 'bash', 'bash_output', 'bash_kill', 'bash_list', 'process_list', 'process_kill', 'web_search', 'manage', 'plugin_api', 'memory_create', 'memory_read', 'memory_update', 'memory_search', 'memory_link', 'memory_status', 'memory_profile', 'memory_fade', 'memory_merge'})` |
| `CONTROL_TOOLS` | `frozenset({'goal_complete', 'submit_review'})` |

## Surface model

Two separate layers:

* **Callable surface.** Every tool in the live `ToolRegistry` (built-ins,
  activated/enabled plugin tools, configured MCP connector tools, host
  loop-control tools) is active and callable; disabling or deactivating the
  owning plugin unregisters its tools. There is no per-session hidden-tool
  state, no `activate_tools` / `inherit_activation` step, and no SDK pinning:
  child sessions share the same live registry. `is_tool_callable(name)`
  enforces registry membership in the normal and streaming-pre-execution
  paths.
* **Default payload.** `get_default_tools_payload` / `get_default_tool_names`
  list only the host built-ins (`BASE_TOOLS` + registered `CONTROL_TOOLS`) as
  bare definitions built by `_bare_spec`: the tool description is replaced by
  the tool name and every schema text key (`description`, `title`,
  `examples`) is stripped via `strip_schema_text`; structural keywords
  (`type`, `properties`, `required`, `enum`, `items`, ...) stay so calls
  remain valid. Everything else registered (plugin, MCP, bundled `agent` /
  `skill` / `task`, ...) is not listed in the payload and is explored through
  `manage(action="discover", query=...)`, which searches `search()` over the
  whole inventory. Discovery is lookup only and never installs, enables or
  activates anything. Tools returned by discover are recorded via
  `expose_tool(name)` and appended to subsequent `get_default_tools_payload`
  calls with their real description and full schema, so the model can invoke
  them directly on the next step; the default built-in entries stay bare.
  Weak-model profiles may still filter the default payload names without
  affecting callability or exposed tools.

## Classes

### `_IndexEntry`

Visibility: **INTERNAL** · Internal index entry for one tool in the BM25 search index.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `name_key` | `str` | `` |
| `category` | `str` | `` |
| `description` | `str` | `` |
| `triggers` | `list[str]` | `` |
| `tokens` | `Counter[str]` | `` |
| `length` | `int` | `` |
| `name_tokens` | `frozenset[str]` | `` |
| `trigger_tokens` | `frozenset[str]` | `` |

### `ToolDiscovery`

Visibility: **EXPOSED** · BM25 index over the live tool registry and builder of the bare default payload.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(registry: ToolRegistry) -> None` | Initialize the discovery index backed by a ToolRegistry. | PUBLIC |
| `_registry_signature` | `def _registry_signature() -> int` | Return a cheap change token from `registry.revision` (fallback hash of tool names) for cache invalidation. | INTERNAL |
| `_ensure_built` | `def _ensure_built() -> None` | Rebuild the search index only when the registry revision changes; clears search and payload caches together. | INTERNAL |
| `_build` | `def _build() -> None` | Build the BM25 index from positive description text, name/trigger token sets and exact-name keys. | INTERNAL |
| `_score` | `def _score(query_tokens: list[str], entry: _IndexEntry, k1: float=1.5, b: float=0.75, *, query_key: str='') -> float` | Field-weighted BM25 plus name/trigger/exact-name boosts; negated description clauses are stripped before indexing. | INTERNAL |
| `search` | `def search(query: str, *, top_k: int=5, category: str \| None=None, exclude: set[str] \| None=None) -> list[dict[str, Any]]` | Search every registered tool by ranked relevance; repeated normalized queries reuse the bounded result cache. | PUBLIC |
| `list_by_category` | `def list_by_category() -> dict[str, list[str]]` | List all indexed tools grouped by category. | PUBLIC |
| `get_default_tool_names` | `def get_default_tool_names() -> list[str]` | Registered host built-in tool names (BASE_TOOLS + CONTROL_TOOLS) carried by the default payload. | PUBLIC |
| `is_default_tool` | `def is_default_tool(name: str) -> bool` | True when *name* is a registered host built-in listed in the default payload. | PUBLIC |
| `is_tool_callable` | `def is_tool_callable(name: str) -> bool` | True when *name* currently exists in the live registry. | PUBLIC |
| `search_plugins` | `def search_plugins(query: str, *, top_k: int=5) -> list[dict[str, Any]]` | Search *installed* plugins (activated or dormant) by cached, negated-clause-free manifest text; cards carry `installed: True`. | PUBLIC |
| `expose_tool` | `def expose_tool(name: str) -> bool` | Record a discovered registered tool so subsequent payloads include its full description and schema (lookup only; invalidates payload cache). | PUBLIC |
| `get_default_tools_payload` | `def get_default_tools_payload(fmt: str='openai', profile: Any=None) -> list[dict[str, Any]]` | Materialize bare host built-in tools plus any discovered exposed tools with full schemas (cache keyed by registry, format, profile and exposed names). | PUBLIC |