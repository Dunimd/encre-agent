# `native/crates/encre-core/src/tokenizer.rs`

| Field | Value |
|---|---|
| Size | 189 lines |
| Source | [tokenizer.rs](../../../native/crates/encre-core/src/tokenizer.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `count_tokens` | `pub fn count_tokens(text: &str) -> usize` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `ENGLISH_CHARS_PER_TOKEN` | `const ENGLISH_CHARS_PER_TOKEN: f64 = 4.0;` |
| `CODE_CHARS_PER_TOKEN` | `const CODE_CHARS_PER_TOKEN: f64 = 3.5;` |
| `CJK_TOKENS_PER_CHAR` | `const CJK_TOKENS_PER_CHAR: f64 = 2.0;` |
| `DIGITS_PER_TOKEN` | `const DIGITS_PER_TOKEN: f64 = 2.0;` |
| `PUNCTUATION_TOKEN_COST` | `const PUNCTUATION_TOKEN_COST: usize = 1;` |
| `word_re` | `fn word_re() -> &'static Regex` |
| `RE` | `static RE: OnceLock<Regex> = OnceLock::new();` |
| `number_re` | `fn number_re() -> &'static Regex` |
| `hex_re` | `fn hex_re() -> &'static Regex` |
| `all_ascii_alpha_re` | `fn all_ascii_alpha_re() -> &'static Regex` |
| `mixed_ascii_re` | `fn mixed_ascii_re() -> &'static Regex` |
| `cjk_re` | `fn cjk_re() -> &'static Regex` |
| `single_punctuation_re` | `fn single_punctuation_re() -> &'static Regex` |
| `test_empty` | `fn test_empty()` |
| `test_single_word` | `fn test_single_word()` |
| `test_short_phrase` | `fn test_short_phrase()` |
| `test_cjk` | `fn test_cjk()` |
| `test_code_snippet` | `fn test_code_snippet()` |
| `test_numbers` | `fn test_numbers()` |
| `test_mixed_content` | `fn test_mixed_content()` |
| `test_token_ratio` | `fn test_token_ratio()` |
