# `harness/encre/tool_output_store.py`

**Purpose** — Tool result budget: the thin Python caller over the native tool
ledger. The policy (per-result cap, oldest-first aggregate trim) lives in
Encre Agent Core (`encre-core` `tool_ledger`); this module gathers the message
geometry, asks `_native.tool_budget_plan` for the per-message keep lengths,
applies them to the contents, and records every applied trim through
`_native.tool_ledger_record`.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | ~170 lines |
| Tag | — |
| Source | [tool_output_store.py](../../harness/encre/tool_output_store.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `apply_tool_result_budget` | function | `def apply_tool_result_budget(messages: list[dict[str, Any]], *, max_per_result: int=DEFAULT_MAX_TOOL_RESULT_CHARS, max_aggregate: int=DEFAULT_AGGREGATE_TOOL_BUDGET_PER_TURN, enabled: bool=True, session_id: str='') -> list[dict[str, Any]]` | Apply per-result and aggregate tool output budgets. | PUBLIC |

`session_id` only labels the ledger entries; an empty id shares the anonymous
bucket. The function returns a **new** list and never mutates the input.

## Internal-only symbols

Do not import these across components: `_native_module`

## Module constants

| Name | Value |
|---|---|
| `DEFAULT_MAX_TOOL_RESULT_CHARS` | `20000` |
| `DEFAULT_AGGREGATE_TOOL_BUDGET_PER_TURN` | `500000` |

## Native surface used

| Symbol | Purpose |
|---|---|
| `_native.tool_budget_plan` | Decide each tool message's keep length from one JSON request. |
| `_native.tool_ledger_record` | Record `(session, tool, chars, truncated)` for every applied trim. |

## Failure contract

A native failure, or a plan whose slot count does not match the message
geometry, leaves the messages **untouched** and logs a warning: budgeting is
best-effort and must never drop content silently.
