# `native/crates/encre-core/src/path_guard.rs`

| Field | Value |
|---|---|
| Size | 411 lines |
| Source | [path_guard.rs](../../../native/crates/encre-core/src/path_guard.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `PathVerdict` | `pub type PathVerdict = (u8, String, String);` |
| `resolve_lenient` | `pub fn resolve_lenient(p: &Path) -> PathBuf` |
| `is_under` | `pub fn is_under(child: &Path, root: &Path) -> bool` |
| `resolve_workspace` | `pub fn resolve_workspace(file_path: &str, workspace: &str) -> String` |
| `resolve_session_files` | `pub fn resolve_session_files(file_path: &str, files_dir: &str) -> String` |
| `validate_path` | `pub fn validate_path(` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `strip_verbatim` | `fn strip_verbatim(p: PathBuf) -> PathBuf` |
| `lexical_normalize` | `fn lexical_normalize(p: &Path) -> PathBuf` |
| `os_isabs` | `fn os_isabs(p: &Path) -> bool` |
| `path_is_absolute` | `fn path_is_absolute(p: &Path) -> bool` |
| `join_python` | `fn join_python(base: &Path, rel: &Path) -> PathBuf` |
| `os_str_eq_ci` | `fn os_str_eq_ci(a: &str, b: &str) -> bool` |
| `expanduser` | `fn expanduser(path: &str) -> String` |
| `strip_virtual` | `fn strip_virtual(file_path: &str) -> String` |
| `WINDOWS_PROTECTED_DIRS` | `const WINDOWS_PROTECTED_DIRS: &[&str] = &[` |
| `POSIX_PROTECTED_DIRS` | `const POSIX_PROTECTED_DIRS: &[&str] = &[` |
| `first_component_lower` | `fn first_component_lower(resolved: &Path) -> String` |
| `has_drive` | `fn has_drive(resolved: &Path) -> bool` |
