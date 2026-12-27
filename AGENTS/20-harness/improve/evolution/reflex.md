# `harness/encre/improve/evolution/reflex.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.improve.evolution` |
| Size | 172 lines |
| Tag | — |
| `__all__` | — |
| Source | [reflex.py](../../../../harness/encre/improve/evolution/reflex.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ReflexResult` | class | `class ReflexResult` | Outcome of a single reflexion pass for one turn. | PUBLIC |
| `EncreReflexLoop` | class | `class EncreReflexLoop` | Lightweight self-reflection that runs after each turn. | PUBLIC |

## Classes

### `ReflexResult`

Visibility: **PUBLIC** · Outcome of a single reflexion pass for one turn.

| Field | Type | Default |
|---|---|---|
| `turn_number` | `int` | `` |
| `score` | `float` | `` |
| `issues` | `list[str]` | `field(default_factory=list)` |
| `suggestions` | `list[str]` | `field(default_factory=list)` |
| `should_retry` | `bool` | `False` |
| `timestamp` | `float` | `field(default_factory=time.time)` |

### `EncreReflexLoop`

Visibility: **PUBLIC** · Lightweight self-reflection that runs after each turn.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(enabled: bool=True) -> None` | Initialise history, failure and score trackers. | PUBLIC |
| `reflect` | `def reflect(turn_number: int, tool_results: list[dict[str, Any]], turn_latency_ms: float) -> ReflexResult` | Run one reflexion pass and return its scored result. | PUBLIC |
| `get_improvement_context` | `def get_improvement_context() -> str` | Return recent suggestions formatted as a prompt hint block. | PUBLIC |
| `get_trend` | `def get_trend() -> str` | Return 'improving' / 'declining' / 'stable' for recent scores. | PUBLIC |
| `get_average_score` | `def get_average_score() -> float` | Mean reflexion score across recorded turns (1.0 if none). | PUBLIC |
| `reset` | `def reset() -> None` | Clear history, failure counts and score history. | PUBLIC |
