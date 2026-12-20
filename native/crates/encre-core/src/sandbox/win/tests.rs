//! Windows spawn-helper unit tests (external to `mod win`).
//!
//! Declared inside `mod win` as `#[cfg(test)] mod tests;` so the helpers stay
//! private; the test code lives here, not in `src/sandbox.rs`.

use super::*;

#[test]
fn quote_arg_escapes_spaces_quotes_and_trailing_backslashes() {
    assert_eq!(quote_arg("plain"), "plain");
    assert_eq!(quote_arg(""), "\"\"");
    assert_eq!(quote_arg("a b"), "\"a b\"");
    assert_eq!(quote_arg("a\"b"), "\"a\\\"b\"");
    assert_eq!(quote_arg("a b\\"), "\"a b\\\\\"");
}

#[test]
fn command_line_is_nul_terminated_utf16() {
    let line = build_command_line(&[
        "cmd.exe".to_string(),
        "/C".to_string(),
        "echo 你好".to_string(),
    ]);
    assert_eq!(*line.last().unwrap(), 0);
    let text = String::from_utf16_lossy(&line[..line.len() - 1]);
    assert_eq!(text, "cmd.exe /C \"echo 你好\"");
}

#[test]
fn environment_block_is_sorted_and_double_nul_terminated() {
    let mut env = HashMap::new();
    env.insert("B".to_string(), "2".to_string());
    env.insert("A".to_string(), "1".to_string());
    let block = build_environment(&env);
    let text = String::from_utf16_lossy(&block);
    assert_eq!(text, "A=1\0B=2\0\0");
}

#[test]
fn empty_environment_block_still_has_two_nuls() {
    let block = build_environment(&HashMap::new());
    assert_eq!(block, vec![0u16, 0u16]);
}

#[test]
fn profile_name_is_stable_and_distinct_per_root() {
    let a = profile_name("D:\\ws-a");
    let b = profile_name("D:\\ws-a");
    let c = profile_name("D:\\ws-b");
    assert_eq!(a, b);
    assert_ne!(a, c);
    assert!(a.starts_with("Encre.Sandbox."));
    assert_eq!(a.len(), "Encre.Sandbox.".len() + 16);
}