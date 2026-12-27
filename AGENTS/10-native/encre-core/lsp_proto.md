# `native/crates/encre-core/src/lsp_proto.rs`

| Field | Value |
|---|---|
| Size | 264 lines |
| Source | [lsp_proto.rs](../../../native/crates/encre-core/src/lsp_proto.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `LspPosition` | `pub struct LspPosition` |
| `LspRange` | `pub struct LspRange` |
| `LspDiagnostic` | `pub struct LspDiagnostic` |
| `LspMessage` | `pub struct LspMessage` |
| `parse_lsp_message` | `pub fn parse_lsp_message(raw: &str) -> Result<LspMessage, String>` |
| `parse_diagnostics` | `pub fn parse_diagnostics(raw: &str) -> Result<Vec<LspDiagnostic>, String>` |
| `build_lsp_request` | `pub fn build_lsp_request(id: u64, method: &str, params: serde_json::Value) -> String` |
| `build_lsp_notification` | `pub fn build_lsp_notification(method: &str, params: serde_json::Value) -> String` |
| `build_content_length_header` | `pub fn build_content_length_header(content: &str) -> String` |
| `build_lsp_message` | `pub fn build_lsp_message(body: &str) -> String` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `default_jsonrpc` | `fn default_jsonrpc() -> String` |
| `PublishDiagnosticsParams` | `struct PublishDiagnosticsParams` |
| `test_parse_lsp_message` | `fn test_parse_lsp_message()` |
| `test_parse_notification` | `fn test_parse_notification()` |
| `test_parse_diagnostics` | `fn test_parse_diagnostics()` |
| `test_build_lsp_request` | `fn test_build_lsp_request()` |
| `test_content_length_header` | `fn test_content_length_header()` |
| `test_build_lsp_message` | `fn test_build_lsp_message()` |
