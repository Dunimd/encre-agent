# `harness/encre/prompts/loader.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.prompts` |
| Size | 201 lines |
| Tag | — |
| `__all__` | — |
| Source | [loader.py](../../../harness/encre/prompts/loader.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PromptLoader` | class | `class PromptLoader` | Loads and caches prompt files. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_PROMPTS_ROOT`, `_CACHE`, `_parse_frontmatter`

## Module constants

| Name | Value |
|---|---|
| `PROMPT_VERSION` | `'0.5.1'` — single project-wide prompt version; every `.prompt` frontmatter `version` field uses it. |

## Classes

### `PromptLoader`

Visibility: **PUBLIC** · Loads and caches prompt files.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(root: str \| None=None) -> None` |  | PUBLIC |
| `load` | `def load(name: str, category: str='blocks') -> str` | Load a prompt file, strip frontmatter, return body. | PUBLIC |
| `load_with_context` | `def load_with_context(name: str, category: str='blocks', **ctx: Any) -> str` | Load a prompt (stripping frontmatter) and substitute ``{{key}}`` placeholders. | PUBLIC |
| `load_full` | `def load_full(name: str, category: str='blocks') -> tuple[dict[str, Any], str]` | Load a prompt file with frontmatter, return ``(metadata, body)``. | PUBLIC |
| `_read_raw` | `def _read_raw(name: str, category: str) -> str` | Read the raw file content from cache or disk. | INTERNAL |
| `get_block_path` | `def get_block_path(name: str, category: str='blocks') -> str` | Return the absolute path to a prompt file (for diagnostics). | PUBLIC |
| `clear_cache` | `def clear_cache() -> None` | Drop all cached prompt files (useful for tests or hot-reload). | PUBLIC |
| `root` | `@property def root() -> str` | Absolute path to the prompts root directory. | PUBLIC |

