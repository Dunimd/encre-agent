# `harness/encre/delegation/dialogue_consts.py`

**Purpose** — Shared constants for the peer dialogue channel.

| Field | Value |
|---|---|
| Package | `harness.encre.delegation` |
| Size | 64 lines |
| `__all__` | — |
| Source | [dialogue_consts.py](../../../harness/encre/delegation/dialogue_consts.py) |

## Exposed / public API

Split out of the host module to keep files under the size budget; the host
module re-exports every name below, so import from there.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `ORCHESTRATOR_ID` | constant | `str = "orchestrator"` | Roster id reserved for the main agent: sends only to team leaders, reads everything, exempt from domain pruning. |
| `LEDGER_CAP` | constant | `int = 400` | Physical cap on the per-domain audit ledger (oldest-evicted); feeds the orchestrator's read-only traffic tool, never a delivery path. |
| `SESSION_MESSAGE_KINDS` | constant | `tuple = ("message", "question", "request", "finding", "handoff")` | Allowed kinds for the persisted cross-session inbox. |
| `SESSION_MESSAGE_CAP` | constant | `int = 500` | Physical cap on the target session inbox history. |
| `SESSION_MESSAGE_MAX_CHARS` | constant | `int = 8000` | Cap on one cross-session message body before truncation. |

Plus the pre-existing `PENDING_QUEUE_CAP`, `MAX_MESSAGE_CHARS`, `MESSAGE_KINDS`.
