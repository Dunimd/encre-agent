# `harness/encre/loop/context.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 734 lines |
| Tag | — |
| `__all__` | — |
| Source | [context.py](../../../harness/encre/loop/context.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PromptCache` | class | `class PromptCache` | The single prompt cache behind every :class:`ContextBuilder` builder. | PUBLIC |
| `ContextBuilder` | class | `class ContextBuilder` | Builds all context / prompt blocks injected into the system message. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_USER_PROFILE_SECTION_RE`, `_RECALL_CONTEXT_TURNS`, `_RECALL_QUERY_MAX_CHARS`, `_RECALL_MESSAGE_MAX_CHARS`

## Module constants

| Name | Value |
|---|---|
| `_USER_PROFILE_SECTION_RE` | `re.compile('\\n+## User Profile.*?(?=\\n+## \|\\Z)', re.DOTALL)` |
| `_RECALL_PREAMBLE` | `'## Memory Context (automatic, partial)\nRecalled for this message; not exhaustive…` |

## Classes

### `PromptCache`

Visibility: **PUBLIC** · The single prompt cache behind every :class:`ContextBuilder` builder.

| Field | Type | Default |
|---|---|---|
| `MISS` | `Any` | `_CacheMiss()` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(cache_fresh: Any) -> None` |  | PUBLIC |
| `get` | `def get(key: Any) -> Any` | Return the cached value for ``key``, or :attr:`MISS`. | PUBLIC |
| `set` | `def set(key: Any, value: Any) -> None` | Store ``value`` under ``key``, stamped with the current time. | PUBLIC |
| `invalidate` | `def invalidate(key: Any) -> None` | Drop the entry stored under ``key`` (no-op when absent). | PUBLIC |
| `invalidate_namespace` | `def invalidate_namespace(namespace: str) -> None` | Drop every entry whose key is a tuple starting with ``namespace``. | PUBLIC |
| `invalidate_all` | `def invalidate_all() -> None` | Drop every entry. | PUBLIC |

### `ContextBuilder`

Visibility: **PUBLIC** · Builds all context / prompt blocks injected into the system message.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(config: EncreConfig, session: Any, *, cache_fresh: Any, memory_system: Any=None, recall_engine: Any=None, soul_system: Any=None, profile_system: Any=None, git: Any=None, rules_loader: Any=None, device_context_manager: Any=None) -> None` |  | PUBLIC |
| `build_directory_tree` | `def build_directory_tree(ws_path: str, max_depth: int=4, max_entries: int=200) -> str` |  | PUBLIC |
| `workspace_info` | `def workspace_info() -> tuple[str, str, str]` | Return (workspace_root, workspace_name, project_summary) for the prompt builder. | PUBLIC |
| `_detect_project_profile` | `def _detect_project_profile(ws_path: str) -> list[str]` | Detect the project's tech stack and key entry points. | INTERNAL |
| `build_architecture_contract` | `def build_architecture_contract() -> str` | Return the persisted architecture contract blocks for the workspace. | PUBLIC |
| `build_document_context` | `def build_document_context() -> str` |  | PUBLIC |
| `build_recall_prompt` | `def build_recall_prompt(query: str) -> str` | Recall memories associated with ``query`` and render them as a block. The query is first expanded with recent real user turns (`_expanded_recall_query`) so anaphoric queries still seed retrieval. With a recall engine attached and no hit, returns a `Memory Check` block requiring `memory_search` before the model may claim not to remember a person, project, event or date. | PUBLIC |
| `_expanded_recall_query` | `def _expanded_recall_query(query: str) -> str` | Merge the turn query with the most recent non-synthetic user messages (bounded) before seeding retrieval. | INTERNAL |
| `_load_memory_entrypoint` | `def _load_memory_entrypoint() -> str` | Return the curated ``MEMORY.md`` content, or ``""`` when unavailable. | INTERNAL |
| `build_stable_profile_prompt` | `def build_stable_profile_prompt() -> str` | Render the stable self-evolution profile as a prompt block. | PUBLIC |
| `build_soul_prompt` | `def build_soul_prompt() -> str` |  | PUBLIC |
| `build_device_context_prompt` | `def build_device_context_prompt() -> str` | Return the L1 device catalog block, or '' if disabled/unavailable. | PUBLIC |
| `refresh_profile_in_system` | `def refresh_profile_in_system() -> None` |  | PUBLIC |
| `build_profile_prompt` | `def build_profile_prompt(query: str) -> str` | Relevant profile block; empty when no profile data matches (placeholder suppressed). | PUBLIC |
| `build_rules_prompt` | `def build_rules_prompt() -> str` |  | PUBLIC |
| `build_context_files_hint` | `def build_context_files_hint() -> str` | Point the agent at context files instead of injecting their contents. | PUBLIC |

