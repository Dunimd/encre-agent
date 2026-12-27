# `harness/encre/memdir/_arbitration_common.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 114 lines |
| Tag | — |
| `__all__` | — |
| Source | [_arbitration_common.py](../../../harness/encre/memdir/_arbitration_common.py) |

## Exposed / public API

_None._

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.memdir.arbitration')` |
| `KIND_GRAY_REVIEW` | `'gray_review'` |
| `KIND_REPLAY` | `'low_density_replay'` |
| `KIND_CONTRADICTION` | `'contradiction_arbiter'` |
| `KIND_DISTILL` | `'distill_hypothesis'` |
| `KIND_CURATE` | `'memory_curate'` |
| `KIND_FEEDBACK` | `'user_feedback'` |
| `VERDICT_ACTIONS` | `('promote', 'keep', 'demote', 'replace', 'discard')` |
| `ARBITRATION_MAX_PENDING` | `200` |
| `_ACTION_TARGET_DEFAULTS` | `{'promote': 0.85, 'keep': -1.0, 'demote': 0.25, 'discard': 0.05}` |
| `_MAX_REPLACE_CHARS` | `2000` |
| `_CURATE_ENTRY_CHARS` | `6000` |
| `_MAX_CURATE_STATEMENT_CHARS` | `6000` |
| `_DISTILL_CONFIDENCE_CAP` | `0.6` |
| `_DISTILL_CONFIDENCE_FLOOR` | `0.3` |
| `_DISTILL_CROSSCHECK_HI` | `0.55` |
| `_DISTILL_CROSSCHECK_TOLERANCE` | `0.25` |
| `_DISTILL_TYPE_WHITELIST` | `('fact', 'preference', 'decision', 'lesson')` |
