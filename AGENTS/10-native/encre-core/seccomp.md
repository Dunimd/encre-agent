# `native/crates/encre-core/src/seccomp.rs`

| Field | Value |
|---|---|
| Size | ~150 lines |
| Source | [seccomp.rs](../../../native/crates/encre-core/src/seccomp.rs) |

Linux seccomp deny-list for the unified sandbox policy.  The BPF program is
built in the parent (`build_plan`) and installed in the child's `pre_exec`
hook (`apply`), so no allocation happens after `fork`.

Denied with `EPERM`: `mount`, `umount2`, `ptrace`, `bpf`, `perf_event_open`,
`kexec_load`, `init_module`, `finit_module`, `delete_module`, `keyctl`,
`add_key`, `request_key`, `reboot`, `swapon`, `swapoff`, `sethostname`,
`setdomainname`, `open_by_handle_at`, `userfaultfd`, `unshare`, `setns`,
`process_vm_readv`, `process_vm_writev`.  A mismatched architecture is killed
with `SECCOMP_RET_KILL_PROCESS`.

## PUBLIC — `pub` items (Linux only)

| Name | Declaration |
|---|---|
| `SeccompPlan` | `pub struct SeccompPlan { filter: Vec<libc::sock_filter> }` |
| `build_plan` | `pub fn build_plan() -> SeccompPlan` |
| `apply` | `pub fn apply(plan: &SeccompPlan) -> Result<(), String>` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `PR_SET_SECCOMP` / `SECCOMP_MODE_FILTER` | `22` / `2` |
| `SECCOMP_RET_*` | `KILL_PROCESS` / `ALLOW` / `ERRNO` / `DATA` |
| `BPF_*` | `LD` / `W` / `ABS` / `JMP` / `JEQ` / `K` / `RET` |
| `OFFSET_NR` / `OFFSET_ARCH` | `0` / `4` |
| `AUDIT_ARCH_CURRENT` | `0xC000_003E` (x86_64) / `0xC000_00B7` (aarch64) |
| `stmt` / `jump` | BPF instruction builders |
| `denied_syscalls` | `fn denied_syscalls() -> Vec<libc::c_long>` |

## Notes

* All syscall numbers come from `libc::SYS_*`, so x86_64 and aarch64 stay
  correct without a hand-maintained table.
* On non-Linux targets the module is empty (no public items).
