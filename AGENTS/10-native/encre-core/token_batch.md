# `native/crates/encre-core/src/token_batch.rs`

| Field | Value |
|---|---|
| Size | 152 lines |
| Source | [token_batch.rs](../../../native/crates/encre-core/src/token_batch.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `strip_binary_payloads` | `pub fn strip_binary_payloads(text: &str) -> (String, usize)` |
| `count_message_tokens` | `pub fn count_message_tokens(messages_json: &str) -> usize` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `PAYLOAD_MARKER` | `const PAYLOAD_MARKER: &str = "[binary payload]";` |
| `PAYLOAD_IMAGE_TOKENS` | `const PAYLOAD_IMAGE_TOKENS: usize = 170;` |
| `PER_MESSAGE_OVERHEAD` | `const PER_MESSAGE_OVERHEAD: usize = 8;` |
| `data_url_re` | `fn data_url_re() -> &'static Regex` |
| `RE` | `static RE: OnceLock<Regex> = OnceLock::new();` |
| `base64_run_re` | `fn base64_run_re() -> &'static Regex` |
| `json_truthy` | `fn json_truthy(v: &Value) -> bool` |
