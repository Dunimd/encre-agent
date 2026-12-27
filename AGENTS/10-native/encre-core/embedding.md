# `native/crates/encre-core/src/embedding.rs`

| Field | Value |
|---|---|
| Size | 130 lines |
| Source | [embedding.rs](../../../native/crates/encre-core/src/embedding.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `cosine_similarity` | `pub fn cosine_similarity(a: &[f32], b: &[f32]) -> f32` |
| `text_similarity` | `pub fn text_similarity(a: &str, b: &str) -> f32` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `test_cosine_identical` | `fn test_cosine_identical()` |
| `test_cosine_orthogonal` | `fn test_cosine_orthogonal()` |
| `test_text_similarity_identical` | `fn test_text_similarity_identical()` |
| `test_text_similarity_disjoint` | `fn test_text_similarity_disjoint()` |
| `test_text_similarity_partial` | `fn test_text_similarity_partial()` |
