# `native/crates/encre-core/src/ledger.rs`

| Field | Value |
|---|---|
| Size | 112 lines |
| Source | [ledger.rs](../../../native/crates/encre-core/src/ledger.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `scan_lines` | `pub fn scan_lines(` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `session_matches` | `fn session_matches(obj: &serde_json::Map<String, Value>, session_id: Option<&str>) -> bool` |
| `kind_matches` | `fn kind_matches(obj: &serde_json::Map<String, Value>, types: Option<&HashSet<&str>>) -> bool` |
