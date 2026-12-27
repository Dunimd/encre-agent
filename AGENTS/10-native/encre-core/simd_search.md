# `native/crates/encre-core/src/simd_search.rs`

| Field | Value |
|---|---|
| Size | 399 lines |
| Source | [simd_search.rs](../../../native/crates/encre-core/src/simd_search.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `contains` | `pub fn contains(haystack: &[u8], needle: &[u8]) -> bool` |
| `find_all` | `pub fn find_all(haystack: &[u8], needle: &[u8]) -> Vec<usize>` |
| `memmem` | `pub fn memmem(haystack: &[u8], needle: &[u8]) -> Option<usize>` |
| `simd_contains` | `pub fn simd_contains(haystack: &str, needle: &str) -> bool` |
| `simd_find_all` | `pub fn simd_find_all(haystack: &str, needle: &str) -> Vec<usize>` |
| `simd_memmem` | `pub fn simd_memmem(haystack: &[u8], needle: &[u8]) -> Option<usize>` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `SIMD_LANE` | `const SIMD_LANE: usize = 32;` |
| `matches_at` | `fn matches_at(haystack: &[u8], needle: &[u8], pos: usize) -> bool` |
| `find_first` | `fn find_first(haystack: &[u8], needle: &[u8]) -> Option<usize>` |
| `test_contains_basic` | `fn test_contains_basic()` |
| `test_contains_short_needle` | `fn test_contains_short_needle()` |
| `test_find_all_multiple` | `fn test_find_all_multiple()` |
| `test_find_all_none` | `fn test_find_all_none()` |
| `test_memmem` | `fn test_memmem()` |
