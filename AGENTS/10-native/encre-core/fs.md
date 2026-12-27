# `native/crates/encre-core/src/fs.rs`

| Field | Value |
|---|---|
| Size | 103 lines |
| Source | [fs.rs](../../../native/crates/encre-core/src/fs.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `read_file` | `pub fn read_file(path: &str, offset: usize, limit: usize) -> Result<String, String>` |
| `write_file` | `pub fn write_file(path: &str, content: &str) -> Result<bool, String>` |
