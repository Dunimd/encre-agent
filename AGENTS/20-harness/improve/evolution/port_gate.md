# `harness/encre/improve/evolution/port_gate.py`

**Purpose** — The safety half of the evolution port: write gate and probation ledger.

| Field | Value |
|---|---|
| Package | `harness.encre.improve.evolution` |
| Size | 472 lines |
| `__all__` | EvolutionWriteGate, ProbationLedger |
| Source | [port_gate.py](../../../../harness/encre/improve/evolution/port_gate.py) |

## Exposed / public API

Split out of the host module to keep files under the size budget; the host
module re-exports every name below, so import from there.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `EvolutionWriteGate` | class | `class EvolutionWriteGate` | Snapshot / review / protect: the safety half of self-evolution.  The gate makes a reflection pass reversible.  A snapshot is a byte copy |
| `ProbationLedger` | class | `class ProbationLedger` | Persistent promise-keeping window for candidate claims.  A candidate may act before its value is proven, but only for ``window`` |

## `EvolutionWriteGate` members

| Member | Signature | Purpose |
|---|---|---|
| `snapshot_root` | `@property def snapshot_root(self) -> Path` | Directory holding every snapshot (diagnostics only). |
| `restore` | `def restore(self, snapshot_id: str) -> bool` | Restore ``snapshot_id`` over the live memory root (undoable). |
| `prioritize` | `@staticmethod def prioritize(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]` | Order consolidation candidates by replay priority, not by recency. |
| `compare` | `@classmethod def compare(cls, before: dict[str, float], after: dict[str, float]) -> str` | Classify a window as ``degraded`` / ``neutral`` / ``improved``. |
| `snapshot` | `def snapshot(label: str='') -> str` | Copy the memory root into a new snapshot and return its id. |
| `protect` | `def protect(entry: Any) -> bool` | Whether ``entry`` is a protected (machine-immutable) node. |
| `review` | `def review(snapshot_id: str, before: dict[str, float], after: dict[str, float]) -> bool` | Roll the pass back when it regressed; return whether it did. |

## `ProbationLedger` members

| Member | Signature | Purpose |
|---|---|---|
| `open` | `def open(self, *, task_class: str, target: str, snapshot_id: str, window: int \| None=None, evidence: dict[str, Any] \| None=None) -> dict[str, Any]` | Register a new probationary claim and return its record. |
| `settle` | `def settle(self, task_class: str, outcome: str) -> list[dict[str, Any]]` | Advance the window for ``task_class`` and return settled claims. |
| `active` | `def active(self) -> list[dict[str, Any]]` | Every claim still inside its promise-keeping window. |
| `all` | `def all() -> list[dict[str, Any]]` | Every recorded claim (audit view). |
