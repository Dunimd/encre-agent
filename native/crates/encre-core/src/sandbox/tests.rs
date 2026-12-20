//! Policy-level unit tests for `sandbox` (external to the source module).
//!
//! Pulled out of `src/sandbox.rs` so the source file stays test-free; this
//! module is declared there as `#[cfg(test)] mod tests;`.

use super::*;

#[test]
fn decode_output_empty_and_utf8() {
    assert_eq!(decode_output(b""), "");
    assert_eq!(decode_output("hello 世界".as_bytes()), "hello 世界");
}

#[test]
fn decode_output_utf16le() {
    let raw: Vec<u8> = "hi".encode_utf16().flat_map(|w| w.to_le_bytes()).collect();
    assert_eq!(decode_output(&raw), "hi");
}

#[test]
fn none_policy_asks_for_no_confinement() {
    assert!(!SandboxPolicy::none().has_confinement());
}

#[test]
fn workspace_and_plugin_policies_ask_for_confinement() {
    assert!(SandboxPolicy::workspace("D:\\ws").has_confinement());
    assert!(SandboxPolicy::plugin(&[], &[]).has_confinement());
}