# `harness/encre/session_modes.py`

**Purpose** — Single source of truth for persistent session modes (Goal, Spec) and their optional slash triggers. Session modes are NOT slash commands: they live outside `slash_commands.py`, its registry, and the unified command catalogue. Their slash names remain reserved against user/project/plugin commands.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Source | [session_modes.py](../../harness/encre/session_modes.py) |

## Exposed / public API

| Symbol | Kind | Signature / Value | Purpose | Visibility |
|---|---|---|---|---|
| `SessionModeDef` | dataclass | `SessionModeDef(name, title, description, icon, slash)` | Immutable session-mode definition; `to_dict()` emits `name/slash/title/description/icon`. | PUBLIC |
| `SESSION_MODES` | constant | tuple | Built-ins: `goal` (`mode-goal`, slash `goal`) and `spec` (`mode-plan`, slash `spec`). | PUBLIC |
| `SESSION_MODE_BY_SLASH` | constant | dict | Slash token → mode definition. | PUBLIC |
| `SESSION_MODE_NAMES` | constant | frozenset | Reserved mode slash names (`goal`, `spec`). | PUBLIC |
| `get_session_mode_defs` | function | `get_session_mode_defs() -> list[dict]` | Serialised mode catalogue pushed in the config snapshot as `session_modes`. | PUBLIC |
| `find_session_mode_slash` | function | `find_session_mode_slash(name: str) -> SessionModeDef \| None` | Resolve a slash token (with or without leading `/`) to a mode. | PUBLIC |
| `parse_session_mode_slash` | function | `parse_session_mode_slash(prompt: str) -> tuple[SessionModeDef, str] \| None` | Split a leading `/goal` or `/spec` input into `(mode, remainder)`. | PUBLIC |

`slash_commands.py` imports `SESSION_MODE_NAMES` only to keep those names in `_RESERVED_COMMAND_NAMES`; it does not expose Goal/Spec as commands. Gateway dispatch registers `/goal` and `/spec` handlers from `SESSION_MODES`, and the desktop consumes the separate `session_modes` snapshot.