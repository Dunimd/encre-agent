# `native/crates/encre-core/src/landlock.rs`

| Field | Value |
|---|---|
| Size | ~430 lines |
| Source | [landlock.rs](../../../native/crates/encre-core/src/landlock.rs) |

Linux Landlock primitives behind the unified sandbox policy.  There is exactly
one entry point, `landlock_apply_policy`, driven by a `LandlockPlan` that is
built in the **parent** process (all `CString` paths resolved there) so the
child's `pre_exec` hook performs syscalls only.

The five legacy profiles (`landlock_workspace_sandbox`,
`landlock_plugin_sandbox`, `landlock_restrict_read_only`,
`landlock_restrict_network`, `landlock_full_sandbox`) were deleted.

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `LandlockPlan` | `pub struct LandlockPlan { read, write, exec, deny_tcp, abi }` |
| `LandlockPlan::new` | `pub fn new(read: &[String], write: &[String], exec: &[String], readonly_system: bool, deny_tcp: bool) -> Self` |
| `LandlockPlan::is_empty` | `pub fn is_empty(&self) -> bool` |
| `LandlockApplied` | `pub struct LandlockApplied { fs: bool, net: bool }` |
| `landlock_apply_policy` | `pub fn landlock_apply_policy(plan: &LandlockPlan) -> Result<LandlockApplied, String>` (Linux only) |
| `landlock_available` | `pub fn landlock_available() -> bool` |
| `landlock_abi_version` | `pub fn landlock_abi_version() -> u64` |
| `SYSTEM_READ_DIRS` | `pub const SYSTEM_READ_DIRS: &[&str]` (Linux only) |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `SYS_LANDLOCK_CREATE_RULESET` | `const SYS_LANDLOCK_CREATE_RULESET: libc::c_long = 444;` |
| `SYS_LANDLOCK_ADD_RULE` | `const SYS_LANDLOCK_ADD_RULE: libc::c_long = 445;` |
| `SYS_LANDLOCK_RESTRICT_SELF` | `const SYS_LANDLOCK_RESTRICT_SELF: libc::c_long = 446;` |
| `LANDLOCK_ABI_V1/V2/V3` | `1` / `2` (TCP) / `3` (`TRUNCATE`) |
| `fs_access` | access-rights bitmask module (`EXECUTE` … `TRUNCATE`) |
| `net_access` | `BIND_TCP` / `CONNECT_TCP` |
| `RulesetAttrV1` / `RulesetAttrV2` | ABI-gated ruleset attribute layouts |
| `LandlockPathBeneathAttr` | `{ allowed_access: u64, parent_fd: i32 }` |
| `push_existing` | `fn push_existing(out: &mut Vec<CString>, path: &str)` |
| `prctl` | `extern "C" fn prctl(option: c_int, ...) -> c_int;` |
| `ensure_no_new_privs` | `fn ensure_no_new_privs() -> Result<(), String>` |
| `create_ruleset` | `fn create_ruleset(handled_fs: u64, handled_net: u64, abi: u64) -> Result<i32, String>` |
| `add_path_beneath_rule` | `fn add_path_beneath_rule(ruleset_fd: i32, path: &CStr, allowed_access: u64) -> Result<(), String>` |
| `enforce_ruleset` | `fn enforce_ruleset(ruleset_fd: i32) -> Result<(), String>` |

## Notes

* `handled_access_fs` is gated by ABI: `REFER` needs v2, `TRUNCATE` needs v3;
  unsupported bits would make `landlock_create_ruleset` fail with `EINVAL`.
* ABI v1 uses the 8-byte ruleset attribute; v2+ uses the 16-byte layout with
  `handled_access_net`.
* On non-Linux targets only `landlock_available` / `landlock_abi_version`
  exist (both report unavailable / `0`).
