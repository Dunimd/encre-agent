# `harness/encre/session/checkpoints.py`

**Purpose** — Checkpoint / rollback collaborator for :class:`EncreSession`.

`rollback_to` and `rollback` restore message history and arm the session's explicit-shrink flag so the next save may persist the rewrite (ordinary saves refuse shrink).

| Field | Value |
|---|---|
| Package | `harness.encre.session` |
| Size | 462 lines |
| Tag | — |
| `__all__` | — |
| Source | [checkpoints.py](../../../harness/encre/session/checkpoints.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SessionCheckpoints` | class | `class SessionCheckpoints` | Mixin: checkpoint snapshots and time-travel for a session. | PUBLIC |

## Classes

### `SessionCheckpoints`

Visibility: **PUBLIC** · Mixin: checkpoint snapshots and time-travel for a session.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `rollback_to` | `def rollback_to(branch_id: str, message_id: str, include_target: bool=False) -> tuple[list[str], str, bool]` | Cross-branch hard rollback; truncates by branch order (cut position after the target) so legacy branch-less rows and duplicate `seq_in_branch` values cannot survive; records a `rollback_to` marker on the state ledger. | PUBLIC |
| `checkpoint` | `def checkpoint(label: str='') -> str` |  | PUBLIC |
| `_record_answer_rejection` | `def _record_answer_rejection(removed_msgs: list[dict[str, Any]]) -> None` | Feed the removed assistant output to the answer-lesson store. | INTERNAL |
| `_record_state` | `def _record_state(kind: str, payload: dict[str, Any]) -> None` | Append a checkpoint/rollback marker to the session state ledger via StateManager. | INTERNAL |
| `rollback` | `def rollback(checkpoint_id: str) -> bool` |  | PUBLIC |
| `list_checkpoints` | `def list_checkpoints() -> list[dict[str, Any]]` |  | PUBLIC |
| `clear_checkpoints` | `def clear_checkpoints() -> None` |  | PUBLIC |

## Notes

- Rollback operations are recorded on the same `EventSourcedBus` ledger as loop transitions (`rollback_to`, `checkpoint_rolled_back`), so replay and audit see them.
- The turn-level `CheckpointCreated` lifecycle event published by the loop remains the creation signal on that ledger.

## Core hardening (2026-12-27)

- Checkpoint payloads round-trip `excluded_message_ids` alongside message ids, keeping excluded messages excluded on restore and rewind.
