# `native/crates/encre-core/src/sandbox.rs`

| Field | Value |
|---|---|
| Size | 3486 lines |
| Source | [sandbox.rs](../../../native/crates/encre-core/src/sandbox.rs) |
| Tests | [sandbox/tests.rs](../../../native/crates/encre-core/src/sandbox/tests.rs), [sandbox/win/tests.rs](../../../native/crates/encre-core/src/sandbox/win/tests.rs) (declared as `#[cfg(test)] mod tests;`) |

Single confinement entry point for every shell command.  One
`SandboxPolicy` drives Linux (Landlock + user/net/ipc namespaces + seccomp +
rlimits), macOS (Seatbelt/SBPL + rlimits) and Windows (AppContainer + per-root
ACL grant + Job Object + mitigation policy).  A layer that fails is reported
as `false` in `SandboxCapabilities`; nothing is faked.

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `FsPolicy` | `pub struct FsPolicy` — read/write/temp/exec roots, `readonly_system` |
| `NetPolicy` | `pub struct NetPolicy` — outbound/inbound/dns/unix_socket (false = deny) |
| `ProcessPolicy` | `pub struct ProcessPolicy` — allow_spawn/max_processes/kill_tree |
| `ResourcePolicy` | `pub struct ResourcePolicy` — memory/cpu/wall/nofile/fsize/core |
| `PrivilegePolicy` | `pub struct PrivilegePolicy` — `no_new_privs` / `drop_capabilities` (POSIX) |
| `IpcPolicy` | `pub struct IpcPolicy` — shm/semaphores/message_queues/named_pipes |
| `DevicePolicy` | `pub struct DevicePolicy` — gpu/camera/microphone/usb/serial/block |
| `UiPolicy` | `pub struct UiPolicy` — desktop/clipboard/screen_capture/input_injection |
| `EnvPolicy` | `pub struct EnvPolicy` — scrub_secrets/allow |
| `SyscallPolicy` | `pub struct SyscallPolicy` — deny_dangerous |
| `PersistPolicy` | `pub struct PersistPolicy` — deny_autostart |
| `SandboxPolicy` | `pub struct SandboxPolicy` — the 12 sub-policies + `version` |
| `SandboxPolicy::workspace` | `pub fn workspace(ws: &str) -> Self` |
| `SandboxPolicy::plugin` | `pub fn plugin(read_paths: &[String], write_paths: &[String]) -> Self` |
| `SandboxPolicy::none` | `pub fn none() -> Self` (trusted, unconfined) |
| `SandboxCapabilities` | `pub struct SandboxCapabilities` — per-dimension bools + `isolation` + `mechanisms` |
| `sandbox_capabilities` | `pub fn sandbox_capabilities() -> SandboxCapabilities` |
| `appcontainer_available` | `pub fn appcontainer_available() -> bool` |
| `SandboxResult` | `pub struct SandboxResult` — stdout/stderr/exit_code |
| `sandbox_execute` | `pub fn sandbox_execute(command: &str, timeout: u64, workspace: Option<&str>) -> Result<SandboxResult, String>` |
| `sandbox_read_file` | `pub fn sandbox_read_file(path: &str) -> Result<String, String>` |
| `sandbox_write_file` | `pub fn sandbox_write_file(path: &str, content: &str) -> Result<bool, String>` |
| `SandboxSession` | `pub struct SandboxSession` |
| `SandboxSession::spawn` | `pub fn spawn(argv: &[String], cwd: Option<&str>, workspace: Option<&str>) -> Result<(SandboxSession, &'static str), String>` |
| `SandboxSession::spawn_with_env` | `pub fn spawn_with_env(argv: &[String], cwd: Option<&str>, env: Option<&HashMap<String, String>>, policy: &SandboxPolicy) -> Result<(SandboxSession, &'static str), String>` |
| `isolation_level` | `pub fn isolation_level(&self) -> &'static str` |
| `capabilities` | `pub fn capabilities(&self) -> &SandboxCapabilities` |
| `pid` | `pub fn pid(&self) -> u32` |
| `write_stdin` | `pub fn write_stdin(&mut self, data: &[u8]) -> Result<usize, String>` |
| `close_stdin` | `pub fn close_stdin(&mut self)` |
| `stdout_buffer` | `pub fn stdout_buffer(&self) -> PipeBuffer` |
| `stderr_buffer` | `pub fn stderr_buffer(&self) -> PipeBuffer` |
| `drain_stdout` | `pub fn drain_stdout(&self, max_bytes: usize, timeout_ms: u64) -> Vec<u8>` |
| `drain_stderr` | `pub fn drain_stderr(&self, max_bytes: usize, timeout_ms: u64) -> Vec<u8>` |
| `wait` | `pub fn wait(&mut self, timeout_ms: u64) -> Option<i32>` |
| `is_running` | `pub fn is_running(&mut self) -> bool` |
| `kill` | `pub fn kill(&mut self)` |
| `PipeBuffer` | `pub type PipeBuffer = std::sync::Arc<(std::sync::Mutex<Vec<u8>>, std::sync::Condvar)>;` |
| `drain_buffer` | `pub fn drain_buffer(buf: &PipeBuffer, max_bytes: usize, timeout_ms: u64) -> Vec<u8>` |

Isolation levels reported by `isolation_level()` (capability `isolation`):
`"appcontainer"` | `"landlock"` | `"sandbox_init"` | `"job_object"` | `"none"`.
There is no restricted-token level: a restricted token without an AppContainer
SID was measured to keep Medium integrity (writes outside the workspace
succeeded), so it was removed instead of being reported as confinement.

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `execute_with_policy` | `fn execute_with_policy(command: &str, timeout: u64, policy: &SandboxPolicy) -> Result<SandboxResult, String>` |
| `resolved_env` | `fn resolved_env(policy, extra) -> HashMap<String, String>` (also used by the Windows env block) |
| `apply_env_policy` | `fn apply_env_policy(cmd, policy, extra)` — Unix `Command` only |
| `no_capabilities` | `fn no_capabilities(policy) -> SandboxCapabilities` |
| `StatusPipe` | `struct StatusPipe { read_fd, write_fd }` + child→parent capability bitmask |
| `UnixPlan` | `struct UnixPlan` — prebuilt rlimits / namespaces / `LandlockPlan` / `SeccompPlan` / SBPL |
| `open_status_pipe` | `fn open_status_pipe() -> Option<StatusPipe>`` \|
| `build_unix_plan` | `fn build_unix_plan(policy) -> Option<(UnixPlan, StatusPipe)>` |
| `apply_unix_plan` | `fn apply_unix_plan(plan: &UnixPlan) -> std::io::Result<()>` (runs in `pre_exec`, allocation-free) |
| `apply_rlimits` | `fn apply_rlimits(plan: &UnixPlan) -> bool` |
| `write_uid_maps` | `unsafe fn write_uid_maps(plan) -> Result<(), ()>` (Linux) |
| `write_raw` | `unsafe fn write_raw(path: &CStr, data: &[u8]) -> bool` (Linux) |
| `current_uid_process_count` | `fn current_uid_process_count() -> u64` (`/proc` on Linux, `libproc` on macOS) |
| `build_macos_profile` | `fn build_macos_profile(policy) -> CString` |
| `escape_macos_path` | `fn escape_macos_path(path: &str) -> String` |
| `apply_macos_sandbox` | `fn apply_macos_sandbox(plan: &UnixPlan) -> bool` |
| `caps_from_mask` | `fn caps_from_mask(mask: u16, policy) -> SandboxCapabilities` |
| `Spawned` | `struct Spawned` — child + stdio + capabilities |
| `ConfinedChild` | `enum ConfinedChild { Std(Child), Win(WinChild) }` |
| `ChildStdinKind` | `enum ChildStdinKind { Std(ChildStdin), File(File) }` |
| `has_confinement` | `fn has_confinement(&self) -> bool` — Windows: any read/write root; POSIX: any demand |
| `spawn_child` | `fn spawn_child(argv, cwd, env, policy) -> Result<Spawned, String>` — the single spawn entry |
| `drain_channel` | `fn drain_channel(buf, max_bytes, timeout_ms) -> Vec<u8>` |
| `spawn_reader` | `fn spawn_reader(stream: Option<Box<dyn Read + Send>>, buf: PipeBuffer)` |
| `decode_output` | `fn decode_output(raw: &[u8]) -> String` |
| `get_acp` | `fn get_acp() -> u32` (Windows) |
| `decode_ansi_cp` | `fn decode_ansi_cp(raw: &[u8], codepage: u32) -> Option<String>` (Windows) |

## Windows backend (`mod win`)

| Name | Declaration |
|---|---|
| `WinChild` | process/job handles + `File` pipes; `Drop` closes both handles |
| `spawn` | `fn spawn(argv, cwd, env, policy) -> Result<Spawned, String>` — single `CreateProcessW` call |
| `probe_appcontainer` | `fn probe_appcontainer() -> bool` |
| `SANDBOX_PROFILE_NAME` / `LEGACY_PROFILE_PREFIX` | `const` — canonical `Encre.Sandbox` profile name and the retired `encre.sandbox.` per-root prefix |
| `is_legacy_profile_name` | `fn is_legacy_profile_name(name: &str) -> bool` — case-insensitive match for retired per-root profile storage names |
| `sandbox_sid` | `fn sandbox_sid() -> Option<isize>` — process-wide `OnceLock` over the single canonical `Encre.Sandbox` profile; its initializer runs `cleanup_legacy_sandbox()` once, then `create_appcontainer_sid` |
| `create_appcontainer_sid` | `fn create_appcontainer_sid(name: &str) -> Option<isize>` — `CreateAppContainerProfile`, falling back to `DeriveAppContainerSidFromAppContainerName` |
| `read_capability_sid` | `fn read_capability_sid() -> Option<isize>` — cached custom capability SID (`EncreAgent.PluginRuntimeRead` via the shared `derive_capability_sid`) |
| `revoke_object_grants` | `fn revoke_object_grants(handle, sids)` — batch `REVOKE_ACCESS` via `SetEntriesInAclW` on one window-station/desktop handle |
| `cleanup_legacy_sandbox` | `fn cleanup_legacy_sandbox()` — one-time migration: enumerates retired `%LOCALAPPDATA%\Packages\encre.sandbox.*` profiles, derives their SIDs, revokes them plus the canonical `Encre.Sandbox` SID from `WinSta0` and `Default`, then `DeleteAppContainerProfile` removes each legacy registry mapping + storage |
| `grant_acl` | `fn grant_acl(policy, sid, read_sid) -> Result<(), String>` — read roots granted to shared `read_sid` (nested roots skipped, serialized under a process-wide lock); the first write path (confinement root) is granted to the single sandbox `sid` and is mandatory |
| `grant_ancestors` | `fn grant_ancestors(path, sid) -> Result<(), String>` — non-inheriting RX on every strict ancestor below the volume root; an ancestor that cannot be re-DACL-ed is accepted only when `ancestor_already_traversable` proves its existing DACL already grants read/execute, otherwise `Err(first failing ancestor)` |
| `ancestor_already_traversable` | `fn ancestor_already_traversable(path, sid) -> bool` — reads the existing DACL and checks `GetEffectiveRightsFromAclW` for the container SID or `Everyone` / built-in `Users` (groups carried by AppContainer tokens) |
| `sid_effective_rights` | `fn sid_effective_rights(dacl, sid) -> u32` — effective access mask for one trustee SID via `GetEffectiveRightsFromAclW` |
| `well_known_sid` | `fn well_known_sid(kind) -> Option<Vec<u8>>` — byte buffer for a `CreateWellKnownSid` SID |
| `grant_path` | `fn grant_path(path, sid, access, inherit) -> bool` — memoized; `inherit=true` uses `SetNamedSecurityInfoW` (propagates to existing children) |
| `grant_this_folder` | `fn grant_this_folder(path, sid, access) -> bool` — single non-inheriting ACE via SDDL round-trip + `NtSetSecurityObject` (microseconds on large trees) |
| `create_job` | `fn create_job(policy, process) -> isize` — active-process, memory, CPU-time, kill-on-close, UI limits |
| `create_pipes` | `fn create_pipes() -> Option<Pipes>` — inheritable child ends only |
| `build_environment` | `fn build_environment(env) -> Vec<u16>` — sorted UTF-16 double-NUL block |
| `build_command_line` / `quote_arg` | Windows argv quoting |
| `wide` | `fn wide(value: &str) -> Vec<u16>` |

## Notes

* The AppContainer branch is the only confined Windows path.  A policy that
  names a confinement root but cannot obtain an AppContainer SID fails closed
  (`AppContainer profile unavailable for confinement root …`); only
  `SandboxPolicy::none()` (no root at all) keeps a plain `CreateProcessW`.
* The AppContainer root comes only from `policy.fs.write_paths[0]`; `cwd` is
  never promoted to a writable root.  The root must be fully grantable: the
  kernel's restricted-SID check only honours ACEs for the container SID (or
  `ALL APPLICATION PACKAGES`), so every strict ancestor directory needs a
  traverse ACE or the child would start with its cwd silently reset to `C:\`.
  When an ancestor cannot be re-DACL-ed (notably `C:\Users` for an unelevated
  user), `grant_ancestors` accepts it only if its existing DACL already
  grants read/execute to the container SID or to a group the AppContainer
  token carries (`Everyone` / built-in `Users`).  The default Windows ACL on
  `C:\Users` grants `Everyone:(RX)`, so general-mode session `files/`
  directories under `%USERPROFILE%` work under AppContainer.  If no existing
  access suffices, `grant_acl` returns `Err` and `SandboxSession.spawn_confined`
  raises; the Python `spawn_confined_shell` publishes a `sandbox_degraded`
  event and re-raises (`isolation` is never faked).
* `grant_ancestors` skips the volume root (a non-elevated owner cannot rewrite
  its DACL; system drive roots already allow traversal for the container).
  For other uneditable ancestors it reuses existing DACL rights instead of
  adding an ACE; a genuinely unreadable ancestor still fails closed.
* `grant_this_folder` deliberately bypasses `SetNamedSecurityInfoW` /
  `SetSecurityInfo`: both re-propagate every inheritable ACE across the whole
  subtree (measured 30 s on a repo root).  The NT call writes exactly one ACE.
* Plugin runtime read roots (Python prefix, stdlib, harness/core trees, `sys.path`) are granted once per process to a single custom capability SID passed in each worker's `SECURITY_CAPABILITIES`; the private write roots and ancestor traverse ACEs are granted to the one shared sandbox SID.  Nested read roots are collapsed before granting and first-time propagation is serialized, so later plugin spawns avoid re-propagating inherited ACLs over large trees (measured ~4 s first spawn, ~0.04 s subsequent spawns).
* Every sandboxed child shares the single canonical AppContainer profile `Encre.Sandbox` (no per-workspace hashing / per-root profiles): the profile store holds one entry, workspace/ancestor grants converge on the same SID, and no Encre ACE is ever written to `WinSta0` or `Default`.  The AppContainer token already carries `ALL APPLICATION PACKAGES`, whose default window-station/desktop grants are sufficient; Chromium's GPU sandbox rejects a `WinSta0`/`Default` DACL naming any other AppContainer SID (even one canonical Encre SID), so writing such ACEs crashed every Edge/Chromium GPU process until the ACE was removed.  Previously per-root `Encre.Sandbox.<fnv64>` profiles minted a new permanent SID each run and appended ACEs to the session-scoped `WinSta0`/`Default` DACLs; once those DACLs grew large, Chromium/Electron GPU-sandbox processes failed to start machine-wide until reboot.  `cleanup_legacy_sandbox` removes any retired `encre.sandbox.*` profile storage and revokes legacy SIDs plus the canonical `Encre.Sandbox` SID (left by an older build) from `WinSta0`/`Default` on first use (`DeleteAppContainerProfile` is available in windows-sys 0.59 and deletes registry mapping + package storage).
* The sandbox SID is cached for the process lifetime (`OnceLock`); no AppContainer profile is created per spawn.
* System directories are **not** ACL-edited: `ALL APPLICATION PACKAGES` already
  grants read/execute.  Only policy read/write roots get an AC SID ACE, plus
  traverse-only ACEs on their ancestors.
* The mitigation policy keeps DEP, force-relocate, heap-terminate, bottom-up
  and high-entropy ASLR, strict handles, CFG, and `EXTENSION_POINT_DISABLE`
  (AppContainer children only: the mask bit is trimmed for a plain child
  because `CreateProcessW` rejects it with `ERROR_INVALID_PARAMETER` (87)).
  Dynamic-code prohibition and non-Microsoft DLL blocking are omitted so
  Python extensions and Node native modules keep working.
* The `PROC_THREAD_ATTRIBUTE_*` list is allocated in `usize` units (pointer
  aligned) and every `UpdateProcThreadAttribute` result is checked, so a
  rejected attribute reports its own name instead of a bare `CreateProcess
  failed: 87`.
* `build_environment` emits the double-NUL terminator even for an empty block,
  which `CreateProcessW` also requires.
* Known AppContainer limits: `cmd.exe /c dir` fails inside the container (cmd's
  directory probe hits device isolation; PowerShell `Get-ChildItem` works);
  toolchains under `%USERPROFILE%` (cargo/node/npm/venv) are not readable from
  the container and `git.exe` from `Program Files\Git` lacks the
  `ALL APPLICATION PACKAGES` ACE.
* macOS uses inline SBPL (`sandbox_init(..., flags = 0, ...)`).
* Linux never claims a PID namespace (`unshare(CLONE_NEWPID)` does not move the
  caller); process count is enforced with `RLIMIT_NPROC = existing + max`.
* Unit tests live in separate files (`src/sandbox/tests.rs` and
  `src/sandbox/win/tests.rs`), declared from `sandbox.rs` with
  `#[cfg(test)] mod tests;`; no test code sits inside the source module.

<!-- sandbox-cli-grants -->
## Sandboxed CLI grants

- `SandboxGrants` — serde struct: `network`, `network_listen`, `file_read`, `file_write`, `process_spawn`, `environment` (all string lists, default empty); `allows_program` matches `*`, `prefix*`, exact stems and strips `.exe`.
- `SandboxPolicy::workspace_with_grants(workspace: &str, grants: &SandboxGrants, argv0: Option<&str>) -> Self` — workspace policy widened by the effective plugin grants. Outbound network enables `net.outbound`/`dns`; `network_listen` enables `net.inbound`; `process_spawn` enables `process.allow_spawn`; env whitelist maps to `env.allow`; `grant_root()` widens file globs (`~` expanded, wildcard-first patterns ignored); `argv0` and resolved `process_spawn` programs add their PATH parent to `read_paths` + `exec_paths`.
- `SandboxPolicy::plugin_with_grants(read_paths: &[String], write_paths: &[String], grants: &SandboxGrants, argv0: Option<&str>) -> Self` — plugin worker confinement widened by the same effective grants; worker spawning stays denied unless `process_spawn` is non-empty (`process_spawn_blocked` capability reports it).
- Both constructors share private `SandboxPolicy::apply_grants(grants, argv0, enforce_spawn)`; no parallel grant path exists.
- `SandboxSession::spawn_confined(argv, cwd, env, workspace, read_paths, write_paths, grants_json, limits_json)` is the single native spawn entry (Python `SandboxSession.spawn_confined`); the former `spawn_granted` entry was removed.
- `SandboxCapabilities.process_spawn_blocked` reports whether process creation is actually denied by the OS control. Resource restrictions (`memory_limit`, `cpu_limit`, `nofile`, `fsize`, `nproc`, `cpu_rate`) are reported bit-by-bit only after the corresponding OS limit succeeds (`apply_rlimits` returns the succeeded mask).
- Windows Job Object: `ActiveProcessLimit=1` when `!allow_spawn`; `JOBOBJECT_CPU_RATE_CONTROL_INFORMATION` hard cap when `cpu_rate > 0`; a failed Job setup with `!allow_spawn` fails closed (child terminated, spawn error) rather than running unconfined. Linux drops all capability sets/bounding caps when `drop_capabilities`; seccomp `block_spawn` rejects `fork`/`vfork`/process `clone` while allowing `CLONE_THREAD`; macOS profile omits `process-fork`.
- Internal helpers: `normalize_program_name`, `grant_root`, `find_on_path` (`.exe`/`.cmd` on Windows), `derive_capability_sid`, `network_capability_sid`.
- Windows AppContainer: `internetClient` capability when `net.outbound`, `privateNetworkClientServer` when `net.inbound`; `net_outbound_block` / `net_inbound_block` reported from policy; `grant_acl` still grants the target path when ancestor DACL propagation fails.
- Linux: netns created whenever outbound network is policy-controlled (single-condition check). macOS SBPL adds process-exec and outbound/inbound network rules per policy.
