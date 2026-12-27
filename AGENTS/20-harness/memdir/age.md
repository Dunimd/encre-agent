# `harness/encre/memdir/age.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 109 lines |
| Tag | — |
| `__all__` | — |
| Source | [age.py](../../../harness/encre/memdir/age.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `memory_age_days` | function | `def memory_age_days(mtime_ms: float) -> int` | Convert a modification timestamp into a whole-day age. | PUBLIC |
| `memory_age_text` | function | `def memory_age_text(mtime_ms: float) -> str` | Return a natural-language description of how old a memory is. | PUBLIC |
| `memory_freshness_text` | function | `def memory_freshness_text(mtime_ms: float) -> str` | Return a staleness reminder snippet for older memories. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `memory_age_days` | `def memory_age_days(mtime_ms: float) -> int` | Convert a modification timestamp into a whole-day age. | PUBLIC |
| `memory_age_text` | `def memory_age_text(mtime_ms: float) -> str` | Return a natural-language description of how old a memory is. | PUBLIC |
| `memory_freshness_text` | `def memory_freshness_text(mtime_ms: float) -> str` | Return a staleness reminder snippet for older memories. | PUBLIC |
