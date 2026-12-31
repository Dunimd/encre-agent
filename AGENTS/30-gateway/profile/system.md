# `core/encre_agent/profile/system.py`

**Purpose** — Durable, privacy-aware user profile storage and inference merging.

| Field | Value |
|---|---|
| Package | `core.encre_agent.profile` |
| Size | 724 lines |
| Tag | — |
| `__all__` | — |
| Source | [system.py](../../../core/encre_agent/profile/system.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `UserProfile` | class | `class UserProfile` | Every persisted per-user trait together with its confidence scores. | PUBLIC |
| `EncreProfileSystem` | class | `class EncreProfileSystem` | Manage a per-user profile persisted as encrypted markdown on disk. | PUBLIC |
| `build_profile_system` | function | `def build_profile_system(memory_dir: str='memory') -> EncreProfileSystem` | Return a profile manager rooted at *memory_dir* (logical namespace by default). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_coerce_profile_value`, `_compute_decay`

## Module constants

| Name | Value |
|---|---|
| `__doc__` | `'Durable, privacy-aware user profile storage and inference merging.\n\n:class:`…` |
| `logger` | `get_logger('encre.profile.system')` |
| `PROFILE_FILENAME` | `'_profile.md'` |
| `DECAY_FACTOR_BASE` | `0.9` |
| `DECAY_PER_UPDATE` | `0.01` |
| `MIN_CONFIDENCE` | `0.1` |
| `MAX_CONFIDENCE` | `0.98` |
| `LEARNING_RATE_NEW` | `0.3` |
| `LEARNING_RATE_EXISTING` | `0.15` |
| `_PROFILE_BOOKKEEPING_FIELDS` | `frozenset({'schema_version', 'last_updated', 'update_count', 'confidence'})` |
| `_EDITABLE_PROFILE_FIELDS` | `tuple((field_def.name for field_def in dataclasses.fields(UserProfile) if field…` |

## Classes

### `UserProfile`

Visibility: **PUBLIC** · Every persisted per-user trait together with its confidence scores.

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
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialise the profile into a plain dictionary for persistence. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> UserProfile` | Reconstruct a profile from a dictionary, dropping unknown fields. | PUBLIC |
| `to_prompt_text` | `def to_prompt_text() -> str` | Render the whole profile as a markdown prompt snippet. | PUBLIC |
| `_keywords` | `@staticmethod def _keywords(text: str) -> set[str]` | Tokenise *text* into Latin words plus individual CJK characters. | INTERNAL |
| `_field_relevant` | `def _field_relevant(field_name: str, field_value: Any, query_words: set[str]) -> bool` | Report whether the query shares keywords with this field. | INTERNAL |
| `build_relevant_prompt` | `def build_relevant_prompt(query: str, threshold: float=0.0) -> str` | Render only the profile fields relevant to *query*. | PUBLIC |
| `get_frontend_data` | `def get_frontend_data() -> dict[str, Any]` | Return the profile fields in the shape the settings UI expects. | PUBLIC |

### `EncreProfileSystem`

Visibility: **PUBLIC** · Manage a per-user profile persisted as encrypted markdown on disk.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(memory_dir: str='memory') -> None` | Create a profile manager whose document lives under *memory_dir*. | INTERNAL |
| `load` | `def load() -> None` | Load the profile, or start from an empty one when it cannot be read. | PUBLIC |
| `save` | `def save() -> None` | Persist the profile as encrypted markdown with YAML frontmatter. | PUBLIC |
| `build_profile_prompt` | `def build_profile_prompt() -> str` | Return the prompt text describing the entire profile. | PUBLIC |
| `build_relevant_prompt` | `def build_relevant_prompt(query: str, threshold: float=0.0) -> str` | Return only the profile fields that are relevant to *query*. | PUBLIC |
| `get_data` | `def get_data() -> dict[str, Any]` | Return the profile fields as the dictionary the settings UI consumes. | PUBLIC |
| `available_fields` | `def available_fields() -> tuple[str, ...]` | Return the editable profile field names in canonical order. | PUBLIC |
| `update_field` | `def update_field(field: str, value: Any, confidence: float=0.6) -> None` | Record one field observation, blending confidence with decay, and save. | PUBLIC |
| `merge_inferred` | `def merge_inferred(inferred: dict[str, Any], confidences: dict[str, float]) -> None` | Fold a batch of LLM-inferred traits into the profile. | PUBLIC |
| `update_raw` | `def update_raw(data: dict[str, Any]) -> None` | Bulk-apply a raw field dictionary and persist the result. | PUBLIC |
| `infer_from_session` | `async def infer_from_session(messages: list[dict[str, Any]], backend: Any) -> None` | Infer traits from a session's messages and merge them into the profile. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_coerce_profile_value` | `def _coerce_profile_value(field_name: str, value: Any) -> Any` | Coerce an incoming profile value to the field's declared shape. | INTERNAL |
| `_compute_decay` | `def _compute_decay(update_count: int) -> float` | Compute the confidence decay factor for the current update count. | INTERNAL |
| `build_profile_system` | `def build_profile_system(memory_dir: str='memory') -> EncreProfileSystem` | Return a profile manager rooted at *memory_dir* (logical namespace by default). | PUBLIC |
