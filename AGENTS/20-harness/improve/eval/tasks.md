# `harness/encre/improve/eval/tasks.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.improve.eval` |
| Size | 131 lines |
| Tag | — |
| `__all__` | — |
| Source | [tasks.py](../../../../harness/encre/improve/eval/tasks.py) |

## Exposed / public API

_No public top-level classes or functions._

## Module constants

| Name | Value |
|---|---|
| `EVIDENCE_TASKS` | `[t for t in BUILTIN_TASKS if t.verify_commands or t.file_assertions]` |
| `LIGHT_TASKS` | `[t for t in BUILTIN_TASKS if t.timeout <= 60]` |
