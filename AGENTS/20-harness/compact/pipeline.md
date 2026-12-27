# `harness/encre/compact/pipeline.py`

**Purpose** — Unified context-compression pipeline.

| Field | Value |
|---|---|
| Package | `harness.encre.compact` |
| Size | 392 lines |
| Tag | — |
| `__all__` | — |
| Source | [pipeline.py](../../../harness/encre/compact/pipeline.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `StageResult` | class | `class StageResult` |  | PUBLIC |
| `PipelineReport` | class | `class PipelineReport` |  | PUBLIC |
| `CompactionPipeline` | class | `class CompactionPipeline` | Unified compression pipeline. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_DECISION_ONLY_STAGES`, `_count_tokens`

## Module constants

| Name | Value |
|---|---|
| `_DECISION_ONLY_STAGES` | `frozenset({'autocompact'})` |

## Classes

### `StageResult`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `msgs_before` | `int` | `0` |
| `msgs_after` | `int` | `0` |
| `tokens_before` | `int` | `0` |
| `tokens_after` | `int` | `0` |
| `did_work` | `bool` | `False` |
| `detail` | `str` | `''` |

### `PipelineReport`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `stages` | `list[StageResult]` | `field(default_factory=list)` |
| `messages` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `needs_compact` | `bool` | `False` |
| `compact_trigger_detail` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `add_stage` | `def add_stage(stage: StageResult) -> None` |  | PUBLIC |
| `total_tokens_saved` | `@property def total_tokens_saved() -> int` |  | PUBLIC |
| `changed` | `@property def changed() -> bool` | Whether any rewriting stage actually modified the message list. | PUBLIC |

### `CompactionPipeline`

Visibility: **PUBLIC** · Unified compression pipeline.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(compact_engine: Any=None) -> None` |  | PUBLIC |
| `cache_edits_stage` | `def cache_edits_stage(messages: list[dict[str, Any]], *, enabled: bool) -> Any` | Register tool results and queue cache evictions for this request. | PUBLIC |
| `reset_cache_edits` | `def reset_cache_edits() -> None` | Discard the cached-microcompact state (e.g. on session switch). | PUBLIC |
| `run` | `async def run(messages: list[dict[str, Any]], *, backend: Any, config: Any, extra_tokens: int=0, compact_engine: Any=None, protected_texts: list[str] \| None=None) -> PipelineReport` | Run the compression pipeline. | PUBLIC |
| `_stage_budget` | `async def _stage_budget(messages: list[dict[str, Any]], config: Any, est_tokens: int) -> tuple[StageResult, list[dict[str, Any]]]` |  | INTERNAL |
| `_stage_collapse` | `def _stage_collapse(messages: list[dict[str, Any]], est_tokens: int) -> tuple[StageResult, list[dict[str, Any]]]` | Deterministic collapse of old tool results; reports work only for results stubbed by this pass (earlier stubs keep their `_collapsed` flag). | INTERNAL |
| `_stage_microcompact` | `async def _stage_microcompact(messages: list[dict[str, Any]], window: int, est_tokens: int, protected_texts: list[str] \| None=None) -> tuple[StageResult, list[dict[str, Any]]]` |  | INTERNAL |
| `_stage_compact_check` | `def _stage_compact_check(messages: list[dict[str, Any]], window: int, est_tokens: int, max_output_tokens: int=32768, extra_tokens: int=0) -> StageResult` |  | INTERNAL |
| `_get_compact_engine` | `def _get_compact_engine()` |  | INTERNAL |

