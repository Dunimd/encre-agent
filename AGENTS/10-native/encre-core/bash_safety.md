# `native/crates/encre-core/src/bash_safety.rs`

| Field | Value |
|---|---|
| Size | 595 lines |
| Source | [bash_safety.rs](../../../native/crates/encre-core/src/bash_safety.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `LEVEL_SAFE` | `pub const LEVEL_SAFE: u8 = 0;` |
| `LEVEL_LOW` | `pub const LEVEL_LOW: u8 = 1;` |
| `LEVEL_MEDIUM` | `pub const LEVEL_MEDIUM: u8 = 2;` |
| `LEVEL_HIGH` | `pub const LEVEL_HIGH: u8 = 3;` |
| `LEVEL_CRITICAL` | `pub const LEVEL_CRITICAL: u8 = 4;` |
| `F_SUBSTITUTION` | `pub const F_SUBSTITUTION: u16 = 1 << 0;` |
| `F_REDIRECT` | `pub const F_REDIRECT: u16 = 1 << 1;` |
| `F_PIPE` | `pub const F_PIPE: u16 = 1 << 2;` |
| `F_CHAINED` | `pub const F_CHAINED: u16 = 1 << 3;` |
| `F_NETWORK` | `pub const F_NETWORK: u16 = 1 << 4;` |
| `F_FILE_WRITE` | `pub const F_FILE_WRITE: u16 = 1 << 5;` |
| `F_SYS_MOD` | `pub const F_SYS_MOD: u16 = 1 << 6;` |
| `F_PRIV_ESC` | `pub const F_PRIV_ESC: u16 = 1 << 7;` |
| `F_ENCODED` | `pub const F_ENCODED: u16 = 1 << 8;` |
| `F_HOMOGLYPH` | `pub const F_HOMOGLYPH: u16 = 1 << 9;` |
| `S_PATH_VAR_MANIP` | `pub const S_PATH_VAR_MANIP: u16 = 1 << 0;` |
| `S_IFS_MANIP` | `pub const S_IFS_MANIP: u16 = 1 << 1;` |
| `S_IFS_REFERENCE` | `pub const S_IFS_REFERENCE: u16 = 1 << 2;` |
| `S_BACKSLASH_FRAGMENT` | `pub const S_BACKSLASH_FRAGMENT: u16 = 1 << 3;` |
| `S_BRACE_EXPANSION` | `pub const S_BRACE_EXPANSION: u16 = 1 << 4;` |
| `SHLEX_OK` | `pub const SHLEX_OK: u8 = 0;` |
| `SHLEX_UNBALANCED_QUOTE` | `pub const SHLEX_UNBALANCED_QUOTE: u8 = 1;` |
| `SHLEX_INJECTION` | `pub const SHLEX_INJECTION: u8 = 2;` |
| `HomoglyphHit` | `pub type HomoglyphHit = (u32, u32, bool);` |
| `BashVerdict` | `pub struct BashVerdict` |
| `analyze_bash_command` | `pub fn analyze_bash_command(command: &str) -> BashVerdict` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `Patterns` | `struct Patterns` |
| `patterns` | `fn patterns() -> &'static Patterns` |
| `PATS` | `static PATS: OnceLock<Patterns> = OnceLock::new();` |
| `TokState` | `enum TokState` |
| `shlex_split` | `fn shlex_split(command: &str) -> Result<Vec<String>, String>` |
| `shlex_error_kind` | `fn shlex_error_kind(msg: &str) -> u8` |
| `extract_subcommands` | `fn extract_subcommands(tokens: &[String]) -> Vec<String>` |
| `CF_RANGES` | `const CF_RANGES: &[(u32, u32)] = &[` |
| `is_format_char` | `fn is_format_char(cp: u32) -> bool` |
| `homoglyph_hits` | `fn homoglyph_hits(command: &str) -> Vec<HomoglyphHit>` |
| `lone_cr_positions` | `fn lone_cr_positions(command: &str) -> Vec<u32>` |
| `strip_quoted_spans` | `fn strip_quoted_spans(command: &str) -> String` |
| `ifs_reference_hit` | `fn ifs_reference_hit(unquoted: &str) -> bool` |
| `category_flags` | `fn category_flags(category: &str) -> u16` |
| `severity_order` | `fn severity_order(severity: &str) -> i32` |
| `severity_level` | `fn severity_level(severity: &str) -> u8` |
| `blacklist_hits` | `fn blacklist_hits(command: &str) -> Vec<(String, String, String)>` |
| `classify` | `fn classify(danger_hits: &[(String, String, String)], flags: u16, has_details: bool) -> u8` |

## Tests

External integration suite (no test code inside the source module):
`native/crates/encre-core/tests/bash_safety_guard.rs` — 13 tests loading the
production `harness/encre/safety/dangerous_commands.txt` table and running a
blacklist + structural-evasion adversarial corpus. Run with
`cargo test -p encre --test bash_safety_guard` (also a blocking CI gate).
