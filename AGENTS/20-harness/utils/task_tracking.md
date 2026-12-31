# `harness/encre/utils/task_tracking.py`

**Purpose** — Reference fire-and-forget asyncio tasks while logging unhandled failures.

| Field | Value |
|---|---|
| Package | `harness.encre.utils` |
| Size | 39 lines |
| Tag | — |
| `__all__` | — |
| Source | [task_tracking.py](../../../harness/encre/utils/task_tracking.py) |

## Functions

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `track_task` | function | `track_task(task, bucket, *, logger=None, label="background task")` | Add a task to a strong-reference set, discard on completion, and log non-cancelled exceptions instead of silently dropping them. | PUBLIC |
