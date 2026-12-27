# `harness/encre/backends/model_profiles.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 351 lines |
| Tag | — |
| `__all__` | LIGHT_PROFILE, STANDARD_PROFILE, STRONG_PROFILE, ModelProfile, ModelTier, resolve_model_profile |
| Source | [model_profiles.py](../../../harness/encre/backends/model_profiles.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ModelTier` | class | `class ModelTier` | Behavioural tier of one model within the aggregated fleet. | EXPOSED |
| `ModelProfile` | class | `class ModelProfile` | Resolved per-model behavioural load settings. | EXPOSED |
| `resolve_model_profile` | function | `def resolve_model_profile(model_info: ModelInfo \| None, *, model_id: str='', backend_type: str='', capabilities: dict[str, Any] \| None=None) -> ModelProfile` | Resolve the behavioural :class:`ModelProfile` for one model. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_LIGHT_PROMPT_GAIN`, `_SMALL_CONTEXT_WINDOW`, `_LIGHT_HEURISTIC_PROFILE`, `_merge_reasons`, `_tier_from_capabilities`

## Module constants

| Name | Value |
|---|---|
| `_LIGHT_PROMPT_GAIN` | `'WORK STYLE: resolve one step at a time. Call a single tool when the next step depends on its result; batch only lookups…` |
| `_SMALL_CONTEXT_WINDOW` | `32768` |
| `STANDARD_PROFILE` | `ModelProfile(tier=ModelTier.STANDARD)` |
| `LIGHT_PROFILE` | `ModelProfile(tier=ModelTier.LIGHT, drop_prompt_blocks=_LIGHT_DROP_BLOCKS, slim_prompt_blocks=_LIGHT_SLIM_BLOCKS, prompt_…` |
| `STRONG_PROFILE` | `ModelProfile(tier=ModelTier.STRONG)` |
| `_LIGHT_HEURISTIC_PROFILE` | `replace(LIGHT_PROFILE, core_tool_patterns=())` |

## Classes

### `ModelTier` (str, Enum)

Visibility: **EXPOSED** · Behavioural tier of one model within the aggregated fleet.

### `ModelProfile`

Visibility: **EXPOSED** · Resolved per-model behavioural load settings.

| Field | Type | Default |
|---|---|---|
| `tier` | `ModelTier` | `ModelTier.STANDARD` |
| `drop_prompt_blocks` | `tuple[str, ...]` | `()` |
| `slim_prompt_blocks` | `tuple[str, ...]` | `()` |
| `prompt_gain` | `str` | `''` |
| `core_tool_patterns` | `tuple[str, ...]` | `()` |
| `max_visible_tools` | `int \| None` | `None` |
| `parallel_fan_out` | `int \| None` | `None` |
| `reasons` | `dict[str, str]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `is_light` | `@property def is_light() -> bool` |  | PUBLIC |
| `filter_tool_names` | `def filter_tool_names(names: list[str]) -> list[str]` | Restrict the visible tool names according to this profile. | PUBLIC |
| `fan_out_for` | `def fan_out_for(mode_fan_out: int) -> int` | Combine with the mode profile's fan-out (stricter wins). | PUBLIC |
| `cache_key` | `@property def cache_key() -> tuple[Any, ...]` | Stable identity for payload/prompt caches. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `resolve_model_profile` | `def resolve_model_profile(model_info: ModelInfo \| None, *, model_id: str='', backend_type: str='', capabilities: dict[str, Any] \| None=None) -> ModelProfile` | Resolve the behavioural :class:`ModelProfile` for one model. | EXPOSED |
