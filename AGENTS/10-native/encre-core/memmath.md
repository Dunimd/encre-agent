# `native/crates/encre-core/src/memmath.rs`

| Field | Value |
|---|---|
| Size | 297 lines |
| Source | [memmath.rs](../../../native/crates/encre-core/src/memmath.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `tokenize` | `pub fn tokenize(text: &str, lexicon: &[String]) -> Vec<String>` |
| `build_idf` | `pub fn build_idf(corpus: &[String], lexicon: &[String]) -> HashMap<String, f64>` |
| `tf_idf_vectorize` | `pub fn tf_idf_vectorize(` |
| `sparse_cosine_similarity` | `pub fn sparse_cosine_similarity(a: &HashMap<String, f64>, b: &HashMap<String, f64>) -> f64` — divides by `sqrt(norm_a * norm_b)` and clamps to `[-1, 1]` |
| `jaccard_similarity` | `pub fn jaccard_similarity(a: &str, b: &str, lexicon: &[String]) -> f64` |
| `df_add` | `pub fn df_add(df: &HashMap<String, i64>, tokens: &[String]) -> HashMap<String, i64>` |
| `df_remove` | `pub fn df_remove(df: &HashMap<String, i64>, counts: &HashMap<String, i64>) -> HashMap<String, i64>` |
| `info_density` | `pub fn info_density(tokens: &[String], df: &HashMap<String, i64>, history_len: usize) -> f64` |
| `token_coverage` | `pub fn token_coverage(candidate_text: &str, matched_text: &str, lexicon: &[String]) -> f64` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `LEXICON_MAX_GRAM` | `const LEXICON_MAX_GRAM: usize = 3;` |
| `ascii_token_re` | `fn ascii_token_re() -> &'static Regex` |
| `RE` | `static RE: OnceLock<Regex> = OnceLock::new();` |
| `cjk_run_re` | `fn cjk_run_re() -> &'static Regex` |
| `lexicon_set` | `fn lexicon_set(lexicon: &[String]) -> HashSet<&str>` |
| `tokenize_cjk_run` | `fn tokenize_cjk_run(run: &str, lexicon: &HashSet<&str>, tokens: &mut Vec<String>)` |
| `tokenize_with` | `fn tokenize_with(text: &str, lexicon: &HashSet<&str>) -> Vec<String>` |
