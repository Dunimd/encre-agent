# `core/encre_agent/soul/system.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.soul` |
| Size | 396 lines |
| Tag | — |
| `__all__` | — |
| Source | [system.py](../../../core/encre_agent/soul/system.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SoulFiles` | class | `class SoulFiles` | Container for the three soul file contents. | PUBLIC |
| `EncreSoulSystem` | class | `class EncreSoulSystem` | Manages the agent's identity files (SOUL.md, IDENTITY.md, USER.md). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_SOUL_FILENAME`, `_IDENTITY_FILENAME`, `_USER_FILENAME`, `_USER_PROMPT_MAX_CHARS`, `_USER_PROMPT_HEAD_CHARS`, `_clip_user_doc`, `_read_file`

## Module constants

| Name | Value |
|---|---|
| `_SOUL_FILENAME` | `'SOUL.md'` |
| `_IDENTITY_FILENAME` | `'IDENTITY.md'` |
| `_USER_FILENAME` | `'USER.md'` |
| `_USER_PROMPT_MAX_CHARS` | `1600` |
| `_USER_PROMPT_HEAD_CHARS` | `700` |

## Classes

### `SoulFiles`

Visibility: **PUBLIC** · Container for the three soul file contents.

| Field | Type | Default |
|---|---|---|
| `soul` | `str` | `''` |
| `identity` | `str` | `''` |
| `user` | `str` | `''` |

### `EncreSoulSystem`

Visibility: **PUBLIC** · Manages the agent's identity files (SOUL.md, IDENTITY.md, USER.md).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(soul_dir: str \| None=None) -> None` | Initialise the soul system, optionally at a custom directory. | PUBLIC |
| `ensure_defaults` | `def ensure_defaults() -> None` | Create default soul files if they don't exist. | PUBLIC |
| `load` | `def load() -> SoulFiles` | Load all three soul files from disk. | PUBLIC |
| `get_soul_dir` | `def get_soul_dir() -> str` | Return the directory where the soul files are stored. | PUBLIC |
| `build_prompt` | `def build_prompt() -> str` | Build the soul section to inject into the agent system prompt; `USER.md` is clipped to the prompt budget (head + latest entries, full copy via tools). | PUBLIC |
| `update_soul` | `def update_soul(content: str) -> None` | Replace SOUL.md content and persist to disk. | PUBLIC |
| `update_identity` | `def update_identity(content: str) -> None` | Replace IDENTITY.md content and persist to disk. | PUBLIC |
| `update_user` | `def update_user(content: str) -> None` | Replace USER.md content. This is updated automatically over time. | PUBLIC |
| `append_user_note` | `def append_user_note(note: str) -> None` | Append a timestamped note to USER.md (for learned preferences over time). | PUBLIC |
| `get_frontend_data` | `def get_frontend_data() -> dict[str, Any]` | Return data for frontend display. | PUBLIC |
| `_replace_document` | `def _replace_document(attr: str, filename: str, content: str) -> None` | Update one cached soul document and persist it through the store. | INTERNAL |
| `_default_soul` | `@staticmethod def _default_soul() -> str` | Default contents for SOUL.md when no file exists yet. | INTERNAL |
| `_default_identity` | `@staticmethod def _default_identity() -> str` | Default contents for IDENTITY.md when no file exists yet. | INTERNAL |
| `_default_user` | `@staticmethod def _default_user() -> str` | Default contents for USER.md when no file exists yet. | INTERNAL |

