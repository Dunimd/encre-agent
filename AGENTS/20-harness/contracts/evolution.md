# `harness/encre/contracts/evolution.py`

**Purpose** — Self-evolution contracts: the signals a working turn emits, the lifecycle every learned claim shares, the idle-pass budget and the pass report.

| Field | Value |
|---|---|
| Package | `harness.encre.contracts` |
| Tag | — |
| `__all__` | EvolutionClaimState, EvolutionReport, EvolutionScope, EvolutionSignal, EvolutionSignalKind, SleepBudget |
| Source | [evolution.py](../../../harness/encre/contracts/evolution.py) |

Dependency-free by design: the kernel imports these types without pulling in
`encre.memdir` or any evolution implementation.

## Lifecycle

```
observed → candidate → probation → committed → superseded / archived
```

`probation` is the promise-keeping window: a candidate may act for a bounded number of
comparable runs, and is rolled back if the user-facing effort metrics regress (see
`improve/evolution/port.md`).

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EvolutionScope` | class | `class EvolutionScope(str, Enum)` | USER / PROJECT / AGENT / GLOBAL | EXPOSED |
| `EvolutionSignalKind` | class | `class EvolutionSignalKind(str, Enum)` | TOOL_SUCCESS / TOOL_ERROR / CORRECTION / TURN_END | EXPOSED |
| `EvolutionClaimState` | class | `class EvolutionClaimState(str, Enum)` | The one claim lifecycle | EXPOSED |
| `EvolutionSignal` | class | `@dataclass(slots=True) class EvolutionSignal` | One piece of working-turn evidence | EXPOSED |
| `SleepBudget` | class | `@dataclass(slots=True) class SleepBudget` | Resource envelope for one reflection pass | EXPOSED |
| `EvolutionReport` | class | `@dataclass(slots=True) class EvolutionReport` | Audit record of one pass | EXPOSED |

## `EvolutionSignal` fields

| Field | Type | Default |
|---|---|---|
| `kind` | `EvolutionSignalKind` | required |
| `tool_name` | `str` | `''` |
| `intent` | `str` | `''` |
| `params` | `dict[str, Any]` | `field(default_factory=dict)` |
| `outcome` | `str` | `''` |
| `error_type` | `str` | `''` |
| `context` | `str` | `''` |
| `correction` | `str` | `''` |
| `latency_ms` | `float` | `0.0` |
| `task_class` | `str` | `''` |
| `scope` | `EvolutionScope` | `EvolutionScope.AGENT` |
| `session_id` | `str` | `''` |
| `turn` | `int` | `0` |
| `tools` | `list[str]` | `field(default_factory=list)` |

`correction` means two different things by kind: for `TOOL_SUCCESS` it is an in-turn
recovery fix; for `CORRECTION` it is the user's own instruction. `TOOL_ERROR` never
carries a user correction — raw tool errors are not user feedback.

## `SleepBudget` fields

| Field | Type | Default |
|---|---|---|
| `max_seconds` | `float` | `90.0` |
| `max_tokens` | `int` | `0` |
| `max_candidates` | `int` | `20` |
| `enabled` | `bool` | `True` |

## `EvolutionReport` fields

| Field | Type | Default |
|---|---|---|
| `strategies` | `list[str]` | `field(default_factory=list)` |
| `observed` | `int` | `0` |
| `candidates` | `int` | `0` |
| `snapshot_id` | `str` | `''` |
| `rolled_back` | `bool` | `False` |
| `metrics` | `dict[str, float]` | `field(default_factory=dict)` |
| `probation` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `notes` | `list[str]` | `field(default_factory=list)` |
