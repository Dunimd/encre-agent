# `native/crates/encre-core/src/tool_ledger.rs`

**Purpose** — Tool execution ledger: the single account of tool-result volume,
and the only place the per-result / aggregate tool-result budget policy lives.

| Field | Value |
|---|---|
| Size | ~330 lines |
| Source | [tool_ledger.rs](../../../native/crates/encre-core/src/tool_ledger.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `TOOL_LEDGER_CAPACITY` | `pub const TOOL_LEDGER_CAPACITY: usize = 4096` — entries retained before the oldest is dropped |
| `ToolLedgerEntry` | `pub struct ToolLedgerEntry { seq: u64, session: String, tool: String, chars: usize, truncated: usize, at_ms: u64 }` |
| `tool_ledger_record` | `pub fn tool_ledger_record(session: &str, tool: &str, chars: usize, truncated: usize) -> u64` — returns the monotonic sequence number |
| `tool_ledger_query` | `pub fn tool_ledger_query(session: &str, limit: usize) -> String` — JSON array, newest first; empty session = all, limit `0` = everything retained |
| `tool_ledger_snapshot` | `pub fn tool_ledger_snapshot() -> String` — JSON `{entries, dropped, capacity, total_chars, total_truncated, sessions, tools}` |
| `tool_budget_plan` | `pub fn tool_budget_plan(request_json: &str) -> String` — JSON in / JSON out, returns the per-message keep lengths |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `MIN_TRIM_LEN` | `const MIN_TRIM_LEN: usize = 500` — shortest content the aggregate pass trims |
| `TRIM_MARGIN` | `const TRIM_MARGIN: usize = 200` — trimmed beyond the computed excess |
| `LedgerState` | `struct LedgerState { entries: VecDeque<ToolLedgerEntry>, next_seq: u64, dropped: u64 }` |
| `ledger` / `ledger_lock` | process-wide `OnceLock<Mutex<LedgerState>>` |
| `now_ms` | wall-clock milliseconds as `u64` |

## Budget plan contract

Request:

```json
{"lengths": [0, 0], "blocks": [[0, 2]], "max_per_result": 20000, "max_aggregate": 500000, "enabled": true}
```

Response: `{"lengths": [...], "truncated": [...], "total_truncated": n}`.
A malformed request answers `{}` and the caller must leave the messages
untouched — budgeting is best-effort and never drops content on error.

## Behaviour notes

* Stage 1 caps every length at `max_per_result`; stage 2 walks each contiguous
  block oldest-first while its aggregate exceeds `max_aggregate`, trimming down
  to `MIN_TRIM_LEN` at most and skipping anything already that short.
* Marker suffixes the harness appends are **not** part of the budget: they are
  annotations on the retained text, not content.
* The ledger is process-wide and lossy by design (`dropped` counts roll-off),
  so a query can tell "no calls" from "calls left the window".
* Rust decides the numbers; the harness slices the strings and records the
  outcome — no second copy of the policy exists in Python.
