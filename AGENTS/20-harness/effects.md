# `harness/encre/effects.py`

**Purpose** — Effect intent, observation and reconciliation contracts for side-effecting capabilities.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 419 lines |
| `__all__` | EffectIntent, EffectObservation, EffectReconciler, EffectStatus, ReconciliationOutcome |
| Source | [effects.py](../../harness/encre/effects.py) |

## Responsibilities

1. **Intent** — `EffectIntent.create(capability_id, args, ...)` builds a
   deterministic, args-free declaration (`intent_id`, `args_hash`, side effect,
   idempotency mode, turn key). It never persists raw arguments.
2. **Observation** — `EffectObservation` describes the observed outcome
   (`succeeded`, `failed`, `unknown`, `reconciled`) plus verification flag,
   summary and error code.
3. **Reconciliation** — `EffectReconciler` resolves `unknown` records from the
   canonical `IdempotencyLedger`. A verifier is the only authority allowed to
   claim what happened; a missing verifier or a raising verifier leaves the
   record `unknown` for external verification instead of guessing. Resolved
   outcomes update the ledger through `mark_result`.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EffectIntent` | class | `@dataclass class EffectIntent` | Declared intent for one side-effecting execution. | PUBLIC |
| `EffectObservation` | class | `@dataclass class EffectObservation` | Observed outcome for an intent. | PUBLIC |
| `EffectReconciler` | class | `class EffectReconciler` | Resolve journal `unknown` records via an optional verifier. | PUBLIC |
| `EffectStatus` | enum | `class EffectStatus(str, Enum)` | intended/succeeded/failed/unknown/reconciled. | PUBLIC |
| `ReconciliationOutcome` | class | `@dataclass class ReconciliationOutcome` | Per-key reconciliation result. | PUBLIC |

## `EffectIntent`

| Member | Signature | Purpose |
|---|---|---|
| `create` | `@classmethod def create(capability_id: str, args: dict[str, Any], *, side_effect: str='write', idempotency: str='keyed', intent_id: str='', turn_key: str='') -> EffectIntent` | Build deterministic intent. |
| `to_dict` | `def to_dict() -> dict[str, Any]` | JSON-native representation. |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> EffectIntent` | Rebuild intent. |

## `EffectObservation`

Fields: `intent_id`, `status`, `result_summary`, `error_code`, `verified`,
`observed_at`; member `resolved` (terminal/verified), `to_dict()`,
`from_dict()`.

## `EffectReconciler`

| Member | Signature | Purpose |
|---|---|---|
| `__init__` | `def __init__(ledger: IdempotencyLedger, verifier: Verifier \| None = None) -> None` | Bind the canonical ledger and optional verifier. |
| `reconcile_record` | `def reconcile_record(record: IdempotencyRecord) -> ReconciliationOutcome` | Reconcile one record; update ledger when resolved. |
| `reconcile_all` | `def reconcile_all() -> list[ReconciliationOutcome]` | Reconcile every `unknown` record. |
| `reconcile_key` | `def reconcile_key(key: str) -> ReconciliationOutcome \| None` | Reconcile one key, `None` when absent. |

Accepted verifier returns: `EffectObservation`, `EffectStatus`, a
`(status, summary)` tuple, a string status, or a bool (`True` = succeeded,
`False` = unknown). Anything else remains `unknown`.
