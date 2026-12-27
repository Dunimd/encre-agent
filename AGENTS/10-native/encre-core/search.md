# `native/crates/encre-core/src/search.rs`

| Field | Value |
|---|---|
| Size | 342 lines |
| Source | [search.rs](../../../native/crates/encre-core/src/search.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `SearchResult` | `pub struct SearchResult` |
| `search_codebase` | `pub fn search_codebase(query: &str, path: &str) -> Vec<SearchResult>` |
| `grep` | `pub fn grep(` |
| `glob` | `pub fn glob(pattern: &str, path: &str) -> Vec<String>` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `SKIP_DIRS` | `const SKIP_DIRS: &[&str] = &[` |
| `should_skip_dir` | `fn should_skip_dir(name: &str) -> bool` |
| `is_binary` | `fn is_binary(content: &[u8]) -> bool` |
