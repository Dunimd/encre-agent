# `native/crates/encre-core/src/diff.rs`

| Field | Value |
|---|---|
| Size | 144 lines |
| Source | [diff.rs](../../../native/crates/encre-core/src/diff.rs) |

The single diff algorithm of the product. `diff_ops` exposes the line
operations; `unified_diff` renders standard patch text; every other
presentation (context / JSON / HTML / statistics) in the tool layer is a
formatting of `diff_ops`, so no Python code implements a line alignment.

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `compute_diff` | `pub fn compute_diff(old: &str, new: &str) -> String` |
| `diff_ops` | `pub fn diff_ops(old: &str, new: &str) -> Vec<(String, usize, usize, usize, usize)>` |
| `unified_diff` | `pub fn unified_diff(old: &str, new: &str, name_old: &str, name_new: &str, context: usize) -> String` |
| `apply_diff` | `pub fn apply_diff(content: &str, diff: &str) -> Result<String, String>` |

`diff_ops` returns `(tag, old_start, old_end, new_start, new_end)` per
operation: half-open line ranges with `tag` one of `equal` / `delete` /
`insert` / `replace`.
