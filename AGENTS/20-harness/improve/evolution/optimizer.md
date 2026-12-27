# `harness/encre/improve/evolution/optimizer.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.improve.evolution` |
| Size | 185 lines |
| Tag | — |
| `__all__` | — |
| Source | [optimizer.py](../../../../harness/encre/improve/evolution/optimizer.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ToolStrategy` | class | `class ToolStrategy` | Statistics for one parameter-pattern of a tool. | PUBLIC |
| `EncreStrategyOptimizer` | class | `class EncreStrategyOptimizer` | Learns and ranks per-tool parameter patterns from outcomes. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_param_signature`

## Classes

### `ToolStrategy`

Visibility: **PUBLIC** · Statistics for one parameter-pattern of a tool.

| Field | Type | Default |
|---|---|---|
| `tool_name` | `str` | `` |
| `param_signature` | `str` | `` |
| `success_count` | `int` | `0` |
| `fail_count` | `int` | `0` |
| `total_latency_ms` | `float` | `0.0` |
| `last_used` | `float` | `0.0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `success_rate` | `@property def success_rate() -> float` | Fraction of recorded outcomes that succeeded. | PUBLIC |
| `avg_latency_ms` | `@property def avg_latency_ms() -> float` | Mean latency (ms) across all recorded outcomes. | PUBLIC |
| `score` | `@property def score() -> float` | Rank score: success rate boosted by sample count. | PUBLIC |

### `EncreStrategyOptimizer`

Visibility: **PUBLIC** · Learns and ranks per-tool parameter patterns from outcomes.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` | Initialise the empty per-tool strategy table. | PUBLIC |
| `record_outcome` | `def record_outcome(tool_name: str, params: dict[str, Any], success: bool, latency_ms: float=0.0) -> None` | Record a single tool outcome, creating/updating its strategy. | PUBLIC |
| `suggest_strategy` | `def suggest_strategy(tool_name: str, _context: str) -> dict[str, Any] \| None` | Suggest the highest-scoring pattern once enough samples exist. | PUBLIC |
| `get_fallback` | `def get_fallback(tool_name: str, current_params: dict[str, Any]) -> dict[str, Any] \| None` | Suggest a different high-success pattern than the one in use. | PUBLIC |
| `get_statistics` | `def get_statistics() -> dict[str, Any]` | Return per-tool strategy counts and best success rates. | PUBLIC |
| `_evict_one` | `def _evict_one(tool_name: str) -> None` | Evict the worst-scoring, least-recently-used strategy. | INTERNAL |
| `reset` | `def reset() -> None` | Clear all learned strategies. | PUBLIC |

