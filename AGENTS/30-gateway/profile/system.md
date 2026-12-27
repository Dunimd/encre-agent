# `core/encre_agent/profile/system.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.profile` |
| Size | 567 lines |
| Tag | — |
| `__all__` | — |
| Source | [system.py](../../../core/encre_agent/profile/system.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `UserProfile` | class | `class UserProfile` | All persisted, per-user traits with their confidence scores. | PUBLIC |
| `EncreProfileSystem` | class | `class EncreProfileSystem` | Manages a per-user profile stored as encrypted markdown on disk. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_compute_decay`

## Module constants

| Name | Value |
|---|---|
| `PROFILE_FILENAME` | `'_profile.md'` |
| `DECAY_FACTOR_BASE` | `0.9` |
| `DECAY_PER_UPDATE` | `0.01` |
| `MIN_CONFIDENCE` | `0.1` |
| `MAX_CONFIDENCE` | `0.98` |
| `LEARNING_RATE_NEW` | `0.3` |
| `LEARNING_RATE_EXISTING` | `0.15` |

## Classes

### `UserProfile`

Visibility: **PUBLIC** · All persisted, per-user traits with their confidence scores.

| Field | Type | Default |
|---|---|---|
| `schema_version` | `int` | `1` |
| `last_updated` | `float` | `0.0` |
| `update_count` | `int` | `0` |
| `name` | `str` | `''` |
| `language_preference` | `str` | `''` |
| `timezone` | `str` | `''` |
| `expertise_level` | `str` | `''` |
| `domain` | `str` | `''` |
| `formality` | `str` | `''` |
| `detail_preference` | `str` | `''` |
| `tone` | `str` | `''` |
| `response_style` | `str` | `''` |
| `preferred_languages` | `list[str]` | `field(default_factory=list)` |
| `preferred_frameworks` | `list[str]` | `field(default_factory=list)` |
| `skill_levels` | `dict[str, str]` | `field(default_factory=dict)` |
| `os` | `str` | `''` |
| `editor` | `str` | `''` |
| `testing_preference` | `str` | `''` |
| `learning_style` | `str` | `''` |
| `typical_session_length` | `str` | `''` |
| `common_goals` | `list[str]` | `field(default_factory=list)` |
| `error_tolerance` | `str` | `''` |
| `confidence` | `dict[str, float]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialise the profile to a plain dictionary. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> UserProfile` | Reconstruct a profile, ignoring unknown fields. | PUBLIC |
| `to_prompt_text` | `def to_prompt_text() -> str` | Render the full profile as a markdown prompt snippet. | PUBLIC |
| `_keywords` | `@staticmethod def _keywords(text: str) -> set[str]` | Tokenise text into Latin words + individual CJK characters. | INTERNAL |
| `_field_relevant` | `def _field_relevant(field_name: str, field_value: Any, query_words: set[str]) -> bool` | True if the query shares keywords with this field's label/value. | INTERNAL |
| `build_relevant_prompt` | `def build_relevant_prompt(query: str, threshold: float=0.0) -> str` | Build profile prompt with fields relevant to the user query. | PUBLIC |
| `get_frontend_data` | `def get_frontend_data() -> dict[str, Any]` | Return a dict for the UI (mirrors the profile fields). | PUBLIC |

### `EncreProfileSystem`

Visibility: **PUBLIC** · Manages a per-user profile stored as encrypted markdown on disk.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(memory_dir: str) -> None` | Create a profile manager backed by *memory_dir*. | PUBLIC |
| `load` | `def load() -> None` | Load (and decrypt) the profile, or start fresh on failure. | PUBLIC |
| `save` | `def save() -> None` | Persist the profile as encrypted markdown+YAML frontmatter. | PUBLIC |
| `build_profile_prompt` | `def build_profile_prompt() -> str` | Return the full-profile prompt text. | PUBLIC |
| `build_relevant_prompt` | `def build_relevant_prompt(query: str, threshold: float=0.0) -> str` | Return only the profile fields relevant to ``query``. | PUBLIC |
| `get_data` | `def get_data() -> dict[str, Any]` | Alias for the profile's frontend data dict. | PUBLIC |
| `update_field` | `def update_field(field: str, value: Any, confidence: float=0.6) -> None` | Update one field, blending confidence with decay, then save. | PUBLIC |
| `merge_inferred` | `def merge_inferred(inferred: dict[str, Any], confidences: dict[str, float]) -> None` | Merge an LLM-inferred trait dict into the profile. | PUBLIC |
| `update_raw` | `def update_raw(data: dict[str, Any]) -> None` | Bulk-apply a raw dict of profile fields and persist. | PUBLIC |
| `infer_from_session` | `async def infer_from_session(messages: list[dict[str, Any]], backend: Any) -> None` | Infer traits from a session and merge them into the profile. | PUBLIC |

## Flagship hardening (2026-12-27)

- Added canonical `build_profile_system(memory_dir: str) -> EncreProfileSystem` and registered `encre_agent.profile.system` in the `profile` SDK source group. `protocol/handlers/profile.py` imports it at module top so server import activates registration.
