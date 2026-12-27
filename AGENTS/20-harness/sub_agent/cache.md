# `harness/encre/sub_agent/cache.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.sub_agent` |
| Size | 89 lines |
| Tag | — |
| `__all__` | — |
| Source | [cache.py](../../../harness/encre/sub_agent/cache.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CacheContext` | class | `class CacheContext` | Context for sharing prompt cache between parent and sub-agent. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_extract_cacheable_prefix`

## Classes

### `CacheContext`

Visibility: **PUBLIC** · Context for sharing prompt cache between parent and sub-agent.

| Field | Type | Default |
|---|---|---|
| `prefix_text` | `str` | `''` |
| `parent_session_id` | `str` | `''` |
| `prefix_hash` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | PUBLIC |
| `is_empty` | `def is_empty() -> bool` |  | PUBLIC |
| `from_parent_context` | `@classmethod def from_parent_context(parent_system_prompt: str, parent_session_id: str='') -> CacheContext` |  | PUBLIC |
| `wrap_prompt` | `def wrap_prompt(sub_agent_prompt: str) -> str` |  | PUBLIC |

