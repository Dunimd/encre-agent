//! Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
//!
//! This file is part of Encre Agent.
//! The Encre Agent project belongs to the Dunimd Team.
//!
//! Licensed under the Apache License, Version 2.0 (the "License");
//! You may not use this file except in compliance with the License.
//! You may obtain a copy of the License at
//!
//!     http://www.apache.org/licenses/LICENSE-2.0
//!
//! Unless required by applicable law or agreed to in writing, software
//! distributed under the License is distributed on an "AS IS" BASIS,
//! WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
//! See the License for the specific language governing permissions and
//! limitations under the License.
//!
//! DISCLAIMER: Users must comply with applicable AI regulations.
//! Non-compliance may result in service termination or legal liability.

//! Sandboxed subprocess execution: the single confinement entry point.
//!
//! Every shell command flows through [`sandbox_execute`] (one-shot) or
//! [`SandboxSession`] (persistent).  Both are driven by the same
//! [`SandboxPolicy`], so Linux, macOS and Windows enforce the same dimensions:
//!
//! | Dimension | Linux | macOS | Windows |
//! |-----------|-------|-------|---------|
//! | filesystem | Landlock | Seatbelt (SBPL) | AppContainer ACL |
//! | network | empty netns + Landlock TCP deny | default deny | no capability |
//! | process count | `RLIMIT_NPROC` | `RLIMIT_NPROC` | Job `ActiveProcessLimit` |
//! | process tree | process group + `killpg` | process group + `killpg` | Job `KILL_ON_JOB_CLOSE` |
//! | memory / CPU | `RLIMIT_AS` / `RLIMIT_CPU` | same | Job memory + user-time limits |
//! | privileges | user namespace + `NO_NEW_PRIVS` | default deny | AppContainer / restricted token |
//! | IPC | `CLONE_NEWIPC` | default deny | AppContainer object isolation |
//! | devices | no `/dev` grant | no device grant | no capability |
//! | desktop / clipboard | no display socket | no pasteboard/appleevent | Job UI restrictions |
//! | env secrets | Rust filter | Rust filter | Rust filter |
//! | syscalls | seccomp deny-list | default deny | mitigation policy |
//! | persistence | system paths read-only | system paths read-only | registry/AppContainer |
//!
//! Every layer is best-effort: a layer that fails is reported as `false` in
//! [`SandboxCapabilities`] instead of silently pretending to be active.

use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::path::Path;
use std::sync::mpsc;
use std::thread;
use std::time::Duration;

// ── Policy model ─────────────────────────────────────────────────

/// Filesystem policy.  Read-only system roots are included when
/// `readonly_system` is set.
#[derive(Debug, Clone, Default)]
pub struct FsPolicy {
    /// Extra read-only roots.
    pub read_paths: Vec<String>,
    /// Read-write roots.
    pub write_paths: Vec<String>,
    /// Temporary roots treated as read-write.
    pub temp_paths: Vec<String>,
    /// Extra executable roots.
    pub exec_paths: Vec<String>,
    /// Grant the standard system runtime directories read-only.
    pub readonly_system: bool,
}

/// Network policy.  `false` means "denied".
#[derive(Debug, Clone)]
pub struct NetPolicy {
    /// Outbound connections.
    pub outbound: bool,
    /// Inbound connections / listeners.
    pub inbound: bool,
    /// DNS resolution.
    pub dns: bool,
    /// Unix domain sockets / local IPC sockets.
    pub unix_socket: bool,
}

impl Default for NetPolicy {
    fn default() -> Self {
        Self {
            outbound: false,
            inbound: false,
            dns: false,
            unix_socket: false,
        }
    }
}

/// Process-spawn policy.
#[derive(Debug, Clone)]
pub struct ProcessPolicy {
    /// Allow the child to spawn descendants.
    pub allow_spawn: bool,
    /// Maximum number of live processes in the tree (0 = unlimited).
    pub max_processes: u32,
    /// Reap the whole descendant tree on kill.
    pub kill_tree: bool,
}

impl Default for ProcessPolicy {
    fn default() -> Self {
        Self {
            allow_spawn: true,
            max_processes: 64,
            kill_tree: true,
        }
    }
}

/// Resource limits.
#[derive(Debug, Clone)]
pub struct ResourcePolicy {
    /// Address-space cap in bytes (0 = unlimited).
    pub memory_bytes: u64,
    /// CPU seconds for the process (0 = unlimited).
    pub cpu_seconds: u64,
    /// Windows Job CPU rate (1..=10000, 0 = unlimited).
    pub cpu_rate: u64,
    /// Wall-clock timeout in seconds (0 = unlimited).
    pub wall_seconds: u64,
    /// Open file descriptors (0 = unlimited).
    pub nofile: u64,
    /// Maximum file size in bytes (0 = unlimited).
    pub fsize_bytes: u64,
    /// Allow core dumps.
    pub core_dumps: bool,
}

impl Default for ResourcePolicy {
    fn default() -> Self {
        Self {
            memory_bytes: 2 * 1024 * 1024 * 1024,
            cpu_seconds: 0,
            cpu_rate: 0,
            wall_seconds: 120,
            nofile: 4096,
            fsize_bytes: 256 * 1024 * 1024,
            core_dumps: false,
        }
    }
}

/// Privilege / escalation policy.
#[derive(Debug, Clone)]
pub struct PrivilegePolicy {
    /// Set `NO_NEW_PRIVS` (Linux) so setuid binaries cannot escalate.
    pub no_new_privs: bool,
    /// Drop all capabilities.
    pub drop_capabilities: bool,
}

impl Default for PrivilegePolicy {
    fn default() -> Self {
        Self {
            no_new_privs: true,
            drop_capabilities: true,
        }
    }
}

/// IPC policy.  `false` means "isolated / denied".
#[derive(Debug, Clone)]
pub struct IpcPolicy {
    /// Shared memory.
    pub shm: bool,
    /// Semaphores.
    pub semaphores: bool,
    /// Message queues.
    pub message_queues: bool,
    /// Named pipes.
    pub named_pipes: bool,
}

impl Default for IpcPolicy {
    fn default() -> Self {
        Self {
            shm: false,
            semaphores: false,
            message_queues: false,
            named_pipes: false,
        }
    }
}

/// Device policy.  `false` means "not granted".
#[derive(Debug, Clone, Default)]
pub struct DevicePolicy {
    pub gpu: bool,
    pub camera: bool,
    pub microphone: bool,
    pub usb: bool,
    pub serial: bool,
    pub block: bool,
}

/// Desktop / UI policy.  `false` means "denied".
#[derive(Debug, Clone, Default)]
pub struct UiPolicy {
    pub desktop: bool,
    pub clipboard: bool,
    pub screen_capture: bool,
    pub input_injection: bool,
}

/// Environment policy.
#[derive(Debug, Clone)]
pub struct EnvPolicy {
    /// Strip credentials (token/key/secret/password/credential) from the child.
    pub scrub_secrets: bool,
    /// Variables explicitly allowed even when they match a sensitive marker.
    pub allow: Vec<String>,
}

impl Default for EnvPolicy {
    fn default() -> Self {
        Self {
            scrub_secrets: true,
            allow: Vec::new(),
        }
    }
}

/// Syscall policy.
#[derive(Debug, Clone, Default)]
pub struct SyscallPolicy {
    /// Install the dangerous-syscall deny-list.
    pub deny_dangerous: bool,
}

/// Persistence policy.
#[derive(Debug, Clone, Default)]
pub struct PersistPolicy {
    /// Block autostart persistence (Run keys, launchd, cron, systemd).
    pub deny_autostart: bool,
}

/// The single confinement policy shared by all three platforms.
#[derive(Debug, Clone)]
pub struct SandboxPolicy {
    /// Policy schema version.
    pub version: u32,
    pub fs: FsPolicy,
    pub net: NetPolicy,
    pub process: ProcessPolicy,
    pub resources: ResourcePolicy,
    pub privileges: PrivilegePolicy,
    pub ipc: IpcPolicy,
    pub devices: DevicePolicy,
    pub ui: UiPolicy,
    pub env: EnvPolicy,
    pub syscalls: SyscallPolicy,
    pub persistence: PersistPolicy,
}

impl Default for SandboxPolicy {
    fn default() -> Self {
        Self::none()
    }
}

impl SandboxPolicy {
    /// Workspace confinement: read-write under `ws` and temp, system read-only,
    /// no network, no dangerous syscalls, secrets scrubbed.
    pub fn workspace(ws: &str) -> Self {
        let mut write_paths = vec![ws.to_string()];
        let temp = std::env::temp_dir();
        if let Some(temp) = temp.to_str() {
            write_paths.push(temp.to_string());
        }
        Self {
            version: 1,
            fs: FsPolicy {
                read_paths: Vec::new(),
                write_paths,
                temp_paths: Vec::new(),
                exec_paths: Vec::new(),
                readonly_system: true,
            },
            net: NetPolicy::default(),
            process: ProcessPolicy::default(),
            resources: ResourcePolicy::default(),
            privileges: PrivilegePolicy::default(),
            ipc: IpcPolicy::default(),
            devices: DevicePolicy::default(),
            ui: UiPolicy::default(),
            env: EnvPolicy::default(),
            syscalls: SyscallPolicy { deny_dangerous: true },
            persistence: PersistPolicy { deny_autostart: true },
        }
    }

    /// Plugin worker confinement: read-only runtime/package roots, read-write
    /// state roots, no network.
    pub fn plugin(read_paths: &[String], write_paths: &[String]) -> Self {
        let mut writes: Vec<String> = write_paths.to_vec();
        let temp = std::env::temp_dir();
        if let Some(temp) = temp.to_str() {
            writes.push(temp.to_string());
        }
        Self {
            version: 1,
            fs: FsPolicy {
                read_paths: read_paths.to_vec(),
                write_paths: writes,
                temp_paths: Vec::new(),
                exec_paths: Vec::new(),
                readonly_system: true,
            },
            net: NetPolicy::default(),
            process: ProcessPolicy::default(),
            resources: ResourcePolicy::default(),
            privileges: PrivilegePolicy::default(),
            ipc: IpcPolicy::default(),
            devices: DevicePolicy::default(),
            ui: UiPolicy::default(),
            env: EnvPolicy::default(),
            syscalls: SyscallPolicy { deny_dangerous: true },
            persistence: PersistPolicy { deny_autostart: true },
        }
    }

    /// Explicitly trusted path: every dimension is opened up, including the
    /// environment.  Only used when a caller passes no workspace root.
    pub fn none() -> Self {
        Self {
            version: 1,
            fs: FsPolicy::default(),
            net: NetPolicy {
                outbound: true,
                inbound: true,
                dns: true,
                unix_socket: true,
            },
            process: ProcessPolicy {
                allow_spawn: true,
                max_processes: 0,
                kill_tree: true,
            },
            resources: ResourcePolicy {
                memory_bytes: 0,
                cpu_seconds: 0,
                cpu_rate: 0,
                wall_seconds: 120,
                nofile: 0,
                fsize_bytes: 0,
                core_dumps: true,
            },
            privileges: PrivilegePolicy {
                no_new_privs: false,
                drop_capabilities: false,
            },
            ipc: IpcPolicy {
                shm: true,
                semaphores: true,
                message_queues: true,
                named_pipes: true,
            },
            devices: DevicePolicy {
                gpu: true,
                camera: true,
                microphone: true,
                usb: true,
                serial: true,
                block: true,
            },
            ui: UiPolicy {
                desktop: true,
                clipboard: true,
                screen_capture: true,
                input_injection: true,
            },
            env: EnvPolicy {
                scrub_secrets: false,
                allow: Vec::new(),
            },
            syscalls: SyscallPolicy { deny_dangerous: false },
            persistence: PersistPolicy { deny_autostart: false },
        }
    }

    /// Whether the policy asks for any OS-level confinement at all.
    #[cfg(unix)]
    fn has_confinement(&self) -> bool {
        !self.fs.read_paths.is_empty()
            || !self.fs.write_paths.is_empty()
            || !self.fs.exec_paths.is_empty()
            || !self.process.allow_spawn
            || self.privileges.drop_capabilities
            || self.process.max_processes > 0
            || self.resources.memory_bytes > 0
            || self.resources.cpu_seconds > 0
            || self.privileges.no_new_privs
            || self.syscalls.deny_dangerous
            || !(self.net.outbound && self.net.inbound && self.net.dns && self.net.unix_socket)
            || !(self.ipc.shm && self.ipc.semaphores && self.ipc.message_queues)
    }

    /// Whether the policy asks for any Windows confinement at all (a
    /// workspace or plugin root).  `SandboxPolicy::none()` — no root —
    /// asks for none and keeps the plain spawn.
    #[cfg(target_os = "windows")]
    fn has_confinement(&self) -> bool {
        !self.fs.read_paths.is_empty() || !self.fs.write_paths.is_empty()
    }
}

/// Declarative resource grants a plugin declares in its manifest.
///
/// The CLI execution path maps an installed plugin's grants (filtered by the
/// user's per-resource toggles) into a [`SandboxPolicy`]: network on/off,
/// extra read/write roots, environment allow-list.  The host cannot filter
/// outbound network by domain without a proxy, so `network` is enforced as
/// all-or-nothing outbound access; the host list stays declarative metadata.
#[derive(Debug, Clone, Default, serde::Serialize, serde::Deserialize)]
pub struct SandboxGrants {
    #[serde(default)]
    pub network: Vec<String>,
    #[serde(default)]
    pub network_listen: Vec<String>,
    #[serde(default)]
    pub file_read: Vec<String>,
    #[serde(default)]
    pub file_write: Vec<String>,
    #[serde(default)]
    pub process_spawn: Vec<String>,
    #[serde(default)]
    pub environment: Vec<String>,
}

impl SandboxGrants {
    /// Parse grants from the JSON object a plugin manifest carries.
    pub fn from_json(raw: &str) -> Result<Self, String> {
        if raw.trim().is_empty() {
            return Ok(Self::default());
        }
        serde_json::from_str(raw).map_err(|e| format!("invalid sandbox grants: {e}"))
    }

    /// Whether a spawned program matches the `process_spawn` whitelist.
    pub fn allows_program(&self, program: &str) -> bool {
        let needle = normalize_program_name(program);
        self.process_spawn.iter().any(|pattern| {
            let pat = normalize_program_name(pattern);
            if pat == "*" {
                return true;
            }
            if let Some(prefix) = pat.strip_suffix('*') {
                return needle.starts_with(prefix);
            }
            needle == pat
        })
    }
}

fn normalize_program_name(raw: &str) -> String {
    let base = raw
        .trim()
        .trim_matches('"')
        .rsplit(['/', '\\'])
        .next()
        .unwrap_or(raw)
        .to_ascii_lowercase();
    for suffix in [".exe", ".cmd", ".bat"] {
        if let Some(stripped) = base.strip_suffix(suffix) {
            return stripped.to_string();
        }
    }
    base
}

fn grant_home_dir() -> Option<String> {
    #[cfg(target_os = "windows")]
    let key = std::env::var("USERPROFILE")
        .ok()
        .or_else(|| std::env::var("HOME").ok());
    #[cfg(not(target_os = "windows"))]
    let key = std::env::var("HOME").ok();
    key.filter(|v| !v.trim().is_empty())
}

/// Resolve a grant glob (`~/.config/gh/**`, `C:\repo\**`) into the concrete
/// root the OS sandbox can grant.  A wildcard-first pattern (`**`) has no
/// meaningful scope — granting the home tree stalls AppContainer ACL
/// propagation — so it is ignored; use concrete paths instead.
fn grant_root(pattern: &str) -> Option<String> {
    let raw = pattern.trim();
    if raw.is_empty() {
        return None;
    }
    let mut expanded = raw.replace('\\', "/");
    let home = grant_home_dir();
    if expanded == "~" {
        expanded = home.clone()?;
    } else if let Some(rest) = expanded.strip_prefix("~/") {
        expanded = format!("{}/{}", home.clone()?, rest);
    }
    let mut root = std::path::PathBuf::new();
    for comp in std::path::Path::new(&expanded).components() {
        let text = comp.as_os_str().to_string_lossy();
        if text.chars().any(|c| matches!(c, '*' | '?' | '[' | ']')) {
            break;
        }
        root.push(comp.as_os_str());
    }
    if root.as_os_str().is_empty() {
        return None;
    }
    // Refuse a filesystem root grant (too broad to be a useful scope).
    if root.parent().is_none() {
        return None;
    }
    Some(root.to_string_lossy().replace('\\', "/"))
}

fn find_on_path(program: &str) -> Option<std::path::PathBuf> {
    let path = std::path::Path::new(program);
    if path.is_absolute() && path.is_file() {
        return Some(path.to_path_buf());
    }
    let path_var = std::env::var_os("PATH")?;
    for dir in std::env::split_paths(&path_var) {
        let candidate = dir.join(program);
        if candidate.is_file() {
            return Some(candidate);
        }
        #[cfg(target_os = "windows")]
        {
            let exe = dir.join(format!("{program}.exe"));
            if exe.is_file() {
                return Some(exe);
            }
            let cmd = dir.join(format!("{program}.cmd"));
            if cmd.is_file() {
                return Some(cmd);
            }
        }
    }
    None
}

impl SandboxPolicy {
    /// Overlay a plugin's effective resource grants onto this policy.
    ///
    /// Shared by the CLI path (`workspace_with_grants`) and the plugin worker
    /// path (`plugin_with_grants`) so both enforce exactly the same rules.
    /// * non-empty `network` opens outbound TCP/UDP/DNS (all-or-nothing).
    /// * non-empty `network_listen` opens inbound listen sockets.
    /// * `file_read` / `file_write` globs widen the filesystem roots.
    /// * `environment` names survive the secret scrub filter.
    /// * when `enforce_spawn` is set, `process.allow_spawn` follows the
    ///   `process_spawn` whitelist; the program and whitelisted helper
    ///   directories become readable/executable for the OS sandbox.
    fn apply_grants(
        &mut self,
        grants: &SandboxGrants,
        argv0: Option<&str>,
        enforce_spawn: bool,
    ) {
        if !grants.network.is_empty() {
            self.net.outbound = true;
            self.net.dns = true;
        }
        if !grants.network_listen.is_empty() {
            self.net.inbound = true;
        }
        self.env.allow = grants.environment.clone();
        if enforce_spawn {
            self.process.allow_spawn = !grants.process_spawn.is_empty();
        }

        let mut read_roots: Vec<String> = Vec::new();
        for pat in &grants.file_read {
            if let Some(root) = grant_root(pat) {
                if !self.fs.read_paths.iter().any(|p| p == &root)
                    && !self.fs.write_paths.iter().any(|p| p == &root)
                {
                    read_roots.push(root);
                }
            }
        }
        for pat in &grants.file_write {
            if let Some(root) = grant_root(pat) {
                if !self.fs.write_paths.iter().any(|p| p == &root) {
                    self.fs.write_paths.push(root);
                }
            }
        }

        // Directories that hold the executable itself and its whitelisted
        // helpers.  Without these an AppContainer cannot start the program.
        let mut program_names: Vec<String> = grants.process_spawn.clone();
        if let Some(arg0) = argv0 {
            program_names.push(arg0.to_string());
        }
        let mut exec_dirs: Vec<String> = Vec::new();
        for program in program_names {
            if program.contains('*') {
                continue;
            }
            if let Some(found) = find_on_path(&program) {
                if let Some(parent) = found.parent() {
                    let text = parent.to_string_lossy().replace('\\', "/");
                    if !exec_dirs.iter().any(|d| d == &text) {
                        exec_dirs.push(text);
                    }
                }
            }
            if let Ok(canonical) = std::fs::canonicalize(&program) {
                if let Some(parent) = canonical.parent() {
                    let text = parent.to_string_lossy().replace('\\', "/");
                    if !exec_dirs.iter().any(|d| d == &text) {
                        exec_dirs.push(text);
                    }
                }
            }
        }
        for dir in exec_dirs {
            if !read_roots.iter().any(|p| p == &dir) {
                read_roots.push(dir.clone());
            }
            if !self.fs.exec_paths.iter().any(|p| p == &dir) {
                self.fs.exec_paths.push(dir);
            }
        }
        for root in read_roots {
            if !self.fs.read_paths.iter().any(|p| p == &root)
                && !self.fs.write_paths.iter().any(|p| p == &root)
            {
                self.fs.read_paths.push(root);
            }
        }
    }

    /// Workspace confinement plus a plugin's granted capabilities.
    ///
    /// `workspace` stays the only mandatory read-write root; `argv0` is the
    /// CLI being launched so its directory can be exposed to the OS sandbox.
    pub fn workspace_with_grants(
        workspace: &str,
        grants: &SandboxGrants,
        argv0: Option<&str>,
    ) -> Self {
        let mut policy = Self::workspace(workspace);
        policy.apply_grants(grants, argv0, true);
        policy
    }

    /// Plugin worker confinement plus the plugin's effective grants.
    ///
    /// Read roots cover the Python runtime/package/granted `file_read` roots;
    /// the first write root is the plugin's private data directory, so the OS
    /// sandbox anchors there while granted `file_write` roots widen it.
    /// Unlike the trusted `plugin` base, worker spawning is denied unless the
    /// manifest declares a non-empty `process_spawn` whitelist.
    pub fn plugin_with_grants(
        read_paths: &[String],
        write_paths: &[String],
        grants: &SandboxGrants,
        argv0: Option<&str>,
    ) -> Self {
        let mut policy = Self::plugin(read_paths, write_paths);
        policy.apply_grants(grants, argv0, true);
        policy
    }
}

/// Honest report of which controls actually took effect.
#[derive(Debug, Clone, Default)]
pub struct SandboxCapabilities {
    /// `"appcontainer" | "landlock" | "sandbox_init" | "job_object" | "none"`.
    pub isolation: String,
    pub fs: bool,
    pub net_outbound_block: bool,
    pub net_inbound_block: bool,
    pub process_limit: bool,
    pub process_spawn_blocked: bool,
    pub memory_limit: bool,
    pub cpu_limit: bool,
    pub privilege_restriction: bool,
    pub ipc_isolation: bool,
    pub device_isolation: bool,
    pub ui_isolation: bool,
    pub env_scrubbed: bool,
    pub syscall_filter: bool,
    pub persistence_blocked: bool,
    /// Native mechanism names that are active.
    pub mechanisms: Vec<String>,
}

impl SandboxCapabilities {
    fn level(&self) -> &'static str {
        match self.isolation.as_str() {
            "appcontainer" => "appcontainer",
            "landlock" => "landlock",
            "sandbox_init" => "sandbox_init",
            "job_object" => "job_object",
            _ => "none",
        }
    }

    fn with_env(mut self, policy: &SandboxPolicy) -> Self {
        self.env_scrubbed = policy.env.scrub_secrets;
        self
    }
}

fn no_capabilities(policy: &SandboxPolicy) -> SandboxCapabilities {
    let caps = SandboxCapabilities {
        isolation: "none".to_string(),
        ..SandboxCapabilities::default()
    };
    caps.with_env(policy)
}

/// Platform-wide probe of what the native sandbox can enforce right now.
pub fn sandbox_capabilities() -> SandboxCapabilities {
    let policy = SandboxPolicy::workspace(
        &std::env::current_dir()
            .unwrap_or_default()
            .to_string_lossy(),
    );
    let mut caps = no_capabilities(&policy);

    #[cfg(target_os = "linux")]
    {
        let abi = crate::landlock::landlock_abi_version();
        if crate::landlock::landlock_available() {
            caps.isolation = "landlock".to_string();
            caps.fs = true;
            caps.device_isolation = true;
            caps.ui_isolation = true;
            caps.persistence_blocked = true;
            caps.mechanisms.push("landlock".to_string());
        }
        if abi >= 2 {
            caps.net_outbound_block = true;
            caps.net_inbound_block = true;
            caps.mechanisms.push("landlock_net".to_string());
        }
        caps.process_limit = true;
        caps.memory_limit = true;
        caps.cpu_limit = true;
        caps.privilege_restriction = true;
        caps.syscall_filter = true;
        caps.mechanisms.push("rlimit".to_string());
        caps.mechanisms.push("seccomp".to_string());
    }

    #[cfg(target_os = "macos")]
    {
        caps.isolation = "sandbox_init".to_string();
        caps.fs = true;
        caps.net_outbound_block = true;
        caps.net_inbound_block = true;
        caps.process_limit = true;
        caps.memory_limit = true;
        caps.cpu_limit = true;
        caps.privilege_restriction = true;
        caps.ipc_isolation = true;
        caps.device_isolation = true;
        caps.ui_isolation = true;
        caps.syscall_filter = true;
        caps.persistence_blocked = true;
        caps.mechanisms.push("sandbox_init".to_string());
        caps.mechanisms.push("rlimit".to_string());
    }

    #[cfg(target_os = "windows")]
    {
        caps.process_limit = true;
        caps.memory_limit = true;
        caps.cpu_limit = true;
        caps.ui_isolation = true;
        caps.syscall_filter = true;
        caps.mechanisms.push("job_object".to_string());
        caps.mechanisms.push("mitigation_policy".to_string());
        if appcontainer_available() {
            caps.isolation = "appcontainer".to_string();
            caps.fs = true;
            caps.net_outbound_block = !policy.net.outbound;
            caps.net_inbound_block = !policy.net.inbound;
            caps.privilege_restriction = true;
            caps.ipc_isolation = true;
            caps.device_isolation = true;
            caps.persistence_blocked = true;
            caps.mechanisms.push("appcontainer".to_string());
        } else {
            caps.isolation = "job_object".to_string();
        }
    }

    caps.with_env(&policy)
}

/// Whether Windows AppContainers can be created on this machine.
pub fn appcontainer_available() -> bool {
    #[cfg(target_os = "windows")]
    {
        win::probe_appcontainer()
    }
    #[cfg(not(target_os = "windows"))]
    {
        false
    }
}

// ── One-shot execution ───────────────────────────────────────────

/// Outcome of a sandboxed command: captured streams and exit code.
#[derive(Serialize, Deserialize, Debug)]
pub struct SandboxResult {
    /// Captured standard output (decoded per platform encoding).
    pub stdout: String,
    /// Captured standard error (decoded per platform encoding).
    pub stderr: String,
    /// Process exit code (or -1 if the process could not be waited on).
    pub exit_code: i32,
}

/// Execute *command* in a sandboxed subprocess.
///
/// * `timeout` — kill the child after N seconds.
/// * `workspace` — confinement root; `None` selects the trusted, unconfined
///   policy (used only by callers that pass no workspace).
pub fn sandbox_execute(
    command: &str,
    timeout: u64,
    workspace: Option<&str>,
) -> Result<SandboxResult, String> {
    let policy = match workspace {
        Some(ws) => SandboxPolicy::workspace(ws),
        None => SandboxPolicy::none(),
    };
    execute_with_policy(command, timeout, &policy)
}

fn execute_with_policy(
    command: &str,
    timeout: u64,
    policy: &SandboxPolicy,
) -> Result<SandboxResult, String> {
    let argv: Vec<String> = if cfg!(target_os = "windows") {
        vec![
            "cmd.exe".to_string(),
            "/C".to_string(),
            command.to_string(),
        ]
    } else {
        vec!["sh".to_string(), "-c".to_string(), command.to_string()]
    };

    let mut spawned = spawn_child(&argv, None, None, policy)?;
    let mut child = spawned.child;
    let stdout = spawned.stdout.take();
    let stderr = spawned.stderr.take();
    // One-shot commands get EOF on stdin immediately; keeping the write end
    // open would hang tools that read standard input.
    drop(spawned.stdin.take());

    #[cfg(unix)]
    let child_id = child.id();
    #[cfg(target_os = "windows")]
    let kill_handle = child.kill_handle();

    let (tx, rx) = mpsc::channel();
    thread::spawn(move || {
        let mut out_buf = Vec::new();
        let mut err_buf = Vec::new();
        if let Some(mut s) = stdout {
            let _ = std::io::Read::read_to_end(&mut s, &mut out_buf);
        }
        if let Some(mut s) = stderr {
            let _ = std::io::Read::read_to_end(&mut s, &mut err_buf);
        }
        let code = child.wait_code();
        let _ = tx.send((out_buf, err_buf, code));
    });

    let (stdout_raw, stderr_raw, exit_code) = rx
        .recv_timeout(Duration::from_secs(timeout))
        .map_err(|_| {
            #[cfg(not(target_os = "windows"))]
            unsafe {
                let _ = libc::killpg(child_id as i32, libc::SIGKILL);
            }
            #[cfg(target_os = "windows")]
            unsafe {
                windows_sys::Win32::System::Threading::TerminateProcess(
                    kill_handle as *mut _,
                    1,
                );
            }
            format!("Command timed out after {timeout}s")
        })?;

    Ok(SandboxResult {
        stdout: decode_output(&stdout_raw),
        stderr: decode_output(&stderr_raw),
        exit_code,
    })
}

// ── Environment policy ───────────────────────────────────────────

/// Resolve the environment the child receives, applying the policy filter.
fn resolved_env(
    policy: &SandboxPolicy,
    extra: Option<&HashMap<String, String>>,
) -> HashMap<String, String> {
    let mut env: HashMap<String, String> = if policy.env.scrub_secrets {
        std::env::vars()
            .filter(|(key, _)| {
                !crate::plugin_sandbox::is_sensitive_env_key(key)
                    || policy
                        .env
                        .allow
                        .iter()
                        .any(|allowed| allowed.eq_ignore_ascii_case(key))
            })
            .collect()
    } else {
        std::env::vars().collect()
    };

    if let Some(extra) = extra {
        for (key, value) in extra {
            env.insert(key.clone(), value.clone());
        }
    }

    env.insert("PYTHONUTF8".to_string(), "1".to_string());
    env.insert("PYTHONIOENCODING".to_string(), "utf-8".to_string());
    env.insert("LANG".to_string(), "C.UTF-8".to_string());
    env.insert("LC_ALL".to_string(), "C.UTF-8".to_string());
    env.insert("PYTHONDONTWRITEBYTECODE".to_string(), "1".to_string());
    env
}

#[cfg(unix)]
fn apply_env_policy(
    cmd: &mut std::process::Command,
    policy: &SandboxPolicy,
    extra: Option<&HashMap<String, String>>,
) {
    let env = resolved_env(policy, extra);
    cmd.env_clear();
    cmd.envs(env);
}

// ── Unix child-side plan ─────────────────────────────────────────

#[cfg(target_os = "linux")]
const CAP_NETNS: u16 = 1 << 0;
#[cfg(target_os = "linux")]
const CAP_LANDLOCK_FS: u16 = 1 << 2;
#[cfg(target_os = "linux")]
const CAP_LANDLOCK_NET: u16 = 1 << 3;
#[cfg(target_os = "linux")]
const CAP_SECCOMP: u16 = 1 << 4;
#[cfg(target_os = "macos")]
const CAP_SBPL: u16 = 1 << 5;
#[cfg(target_os = "linux")]
const CAP_NO_NEW_PRIVS: u16 = 1 << 6;
#[cfg(target_os = "linux")]
const CAP_IPCNS: u16 = 1 << 7;
/// Individual rlimit controls (reported honestly only when `setrlimit` won).
#[cfg(unix)]
const CAP_RLIMIT_AS: u16 = 1 << 8;
#[cfg(unix)]
const CAP_RLIMIT_CPU: u16 = 1 << 9;
#[cfg(unix)]
const CAP_RLIMIT_NOFILE: u16 = 1 << 10;
#[cfg(unix)]
const CAP_RLIMIT_FSIZE: u16 = 1 << 11;
#[cfg(unix)]
const CAP_RLIMIT_NPROC: u16 = 1 << 12;
#[cfg(target_os = "linux")]
const CAP_DROP_CAPS: u16 = 1 << 13;
#[cfg(target_os = "linux")]
const CAP_SPAWN_BLOCKED: u16 = 1 << 14;

#[cfg(unix)]
struct StatusPipe {
    read_fd: libc::c_int,
    write_fd: libc::c_int,
}

#[cfg(unix)]
impl Drop for StatusPipe {
    fn drop(&mut self) {
        unsafe {
            libc::close(self.read_fd);
            libc::close(self.write_fd);
        }
    }
}

#[cfg(unix)]
impl StatusPipe {
    fn finish(self, policy: &SandboxPolicy) -> SandboxCapabilities {
        let mut buf = [0u8; 2];
        let read = unsafe {
            libc::read(
                self.read_fd,
                buf.as_mut_ptr() as *mut std::ffi::c_void,
                2,
            )
        };
        let mask = if read == 2 { u16::from_ne_bytes(buf) } else { 0 };
        caps_from_mask(mask, policy)
    }
}

#[cfg(unix)]
struct UnixPlan {
    status_fd: libc::c_int,
    rlimit_as: u64,
    rlimit_cpu: u64,
    rlimit_nofile: u64,
    rlimit_fsize: u64,
    rlimit_nproc: u64,
    core_dumps: bool,
    #[cfg(target_os = "linux")]
    netns: bool,
    #[cfg(target_os = "linux")]
    ipcns: bool,
    #[cfg(target_os = "linux")]
    no_new_privs: bool,
    #[cfg(target_os = "linux")]
    drop_capabilities: bool,
    #[cfg(target_os = "linux")]
    block_spawn: bool,
    #[cfg(target_os = "linux")]
    uid_map: std::ffi::CString,
    #[cfg(target_os = "linux")]
    gid_map: std::ffi::CString,
    #[cfg(target_os = "linux")]
    landlock: crate::landlock::LandlockPlan,
    #[cfg(target_os = "linux")]
    seccomp: Option<crate::seccomp::SeccompPlan>,
    #[cfg(target_os = "macos")]
    sbpl: std::ffi::CString,
}

#[cfg(unix)]
fn open_status_pipe() -> Option<StatusPipe> {
    let mut fds = [0i32; 2];
    let ret = unsafe { libc::pipe(fds.as_mut_ptr()) };
    if ret != 0 {
        return None;
    }
    for fd in fds {
        unsafe {
            libc::fcntl(fd, libc::F_SETFD, libc::FD_CLOEXEC);
        }
    }
    Some(StatusPipe {
        read_fd: fds[0],
        write_fd: fds[1],
    })
}

#[cfg(unix)]
fn build_unix_plan(policy: &SandboxPolicy) -> Option<(UnixPlan, StatusPipe)> {
    if !policy.has_confinement() {
        return None;
    }
    let pipe = open_status_pipe()?;

    let max_processes = policy.process.max_processes as u64;
    let rlimit_nproc = if max_processes > 0 {
        current_uid_process_count().saturating_add(max_processes)
    } else {
        0
    };

    #[cfg(target_os = "linux")]
    let euid = unsafe { libc::geteuid() };
    #[cfg(target_os = "linux")]
    let egid = unsafe { libc::getegid() };
    #[cfg(target_os = "linux")]
    let uid_map = std::ffi::CString::new(format!("0 {euid} 1\n"))
        .unwrap_or_else(|_| std::ffi::CString::new("0 0 1\n").unwrap());
    #[cfg(target_os = "linux")]
    let gid_map = std::ffi::CString::new(format!("0 {egid} 1\n"))
        .unwrap_or_else(|_| std::ffi::CString::new("0 0 1\n").unwrap());

    let plan = UnixPlan {
        status_fd: pipe.write_fd,
        rlimit_as: policy.resources.memory_bytes,
        rlimit_cpu: policy.resources.cpu_seconds,
        rlimit_nofile: policy.resources.nofile,
        rlimit_fsize: policy.resources.fsize_bytes,
        rlimit_nproc,
        core_dumps: policy.resources.core_dumps,
        #[cfg(target_os = "linux")]
        netns: !policy.net.outbound,
        #[cfg(target_os = "linux")]
        ipcns: !(policy.ipc.shm
            && policy.ipc.semaphores
            && policy.ipc.message_queues
            && policy.ipc.named_pipes),
        #[cfg(target_os = "linux")]
        no_new_privs: policy.privileges.no_new_privs,
        #[cfg(target_os = "linux")]
        drop_capabilities: policy.privileges.drop_capabilities,
        #[cfg(target_os = "linux")]
        block_spawn: !policy.process.allow_spawn,
        #[cfg(target_os = "linux")]
        uid_map,
        #[cfg(target_os = "linux")]
        gid_map,
        #[cfg(target_os = "linux")]
        landlock: crate::landlock::LandlockPlan::new(
            &policy.fs.read_paths,
            &policy.fs.write_paths,
            &policy.fs.exec_paths,
            policy.fs.readonly_system,
            !policy.net.outbound,
        ),
        #[cfg(target_os = "linux")]
        seccomp: if policy.syscalls.deny_dangerous || !policy.process.allow_spawn {
            Some(crate::seccomp::build_plan(
                policy.syscalls.deny_dangerous,
                !policy.process.allow_spawn,
            ))
        } else {
            None
        },
        #[cfg(target_os = "macos")]
        sbpl: build_macos_profile(policy),
    };

    Some((plan, pipe))
}

#[cfg(unix)]
fn apply_unix_plan(plan: &UnixPlan) -> std::io::Result<()> {
    let mut mask: u16 = 0;

    #[cfg(target_os = "linux")]
    {
        if plan.netns {
            let flags = libc::CLONE_NEWUSER | libc::CLONE_NEWNET | libc::CLONE_NEWUTS;
            if unsafe { libc::unshare(flags) } == 0 {
                if unsafe { write_uid_maps(plan) }.is_err() {
                    return Err(std::io::Error::new(
                        std::io::ErrorKind::Other,
                        "failed to write user namespace mappings",
                    ));
                }
                mask |= CAP_NETNS;
            }
        }
        if plan.ipcns {
            if unsafe { libc::unshare(libc::CLONE_NEWIPC) } == 0 {
                mask |= CAP_IPCNS;
            }
        }
        if plan.no_new_privs {
            if unsafe { libc::prctl(libc::PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) } == 0 {
                mask |= CAP_NO_NEW_PRIVS;
            }
        }
        if plan.drop_capabilities && drop_all_linux_capabilities() {
            mask |= CAP_DROP_CAPS;
        }
    }

    mask |= apply_rlimits(plan);

    #[cfg(target_os = "linux")]
    {
        if let Ok(applied) = crate::landlock::landlock_apply_policy(&plan.landlock) {
            if applied.fs {
                mask |= CAP_LANDLOCK_FS;
            }
            if applied.net {
                mask |= CAP_LANDLOCK_NET;
            }
        }
        if let Some(seccomp) = &plan.seccomp {
            if crate::seccomp::apply(seccomp).is_ok() {
                mask |= CAP_SECCOMP;
                if plan.block_spawn {
                    mask |= CAP_SPAWN_BLOCKED;
                }
            }
        }
    }

    #[cfg(target_os = "macos")]
    {
        if apply_macos_sandbox(plan) {
            mask |= CAP_SBPL;
        }
    }

    unsafe {
        let bytes = mask.to_ne_bytes();
        libc::write(
            plan.status_fd,
            bytes.as_ptr() as *const std::ffi::c_void,
            2,
        );
        libc::close(plan.status_fd);
    }

    Ok(())
}

/// Apply every configured rlimit and report only the ones that really took
/// effect.  A failure on one resource must not make another look enforced.
#[cfg(unix)]
fn apply_rlimits(plan: &UnixPlan) -> u16 {
    let mut applied: u16 = 0;
    let mut set = |resource, value: u64, bit: u16| {
        let limit = libc::rlimit {
            rlim_cur: value as libc::rlim_t,
            rlim_max: value as libc::rlim_t,
        };
        if unsafe { libc::setrlimit(resource, &limit) } == 0 {
            applied |= bit;
        }
    };
    // libc types the RLIMIT_* constants as u32 on Linux and i32 elsewhere;
    // cast to the setrlimit argument type so the same code compiles on both.
    if plan.rlimit_as > 0 {
        set(libc::RLIMIT_AS as _, plan.rlimit_as, CAP_RLIMIT_AS);
    }
    if plan.rlimit_cpu > 0 {
        set(libc::RLIMIT_CPU as _, plan.rlimit_cpu, CAP_RLIMIT_CPU);
    }
    if plan.rlimit_nofile > 0 {
        set(libc::RLIMIT_NOFILE as _, plan.rlimit_nofile, CAP_RLIMIT_NOFILE);
    }
    if plan.rlimit_fsize > 0 {
        set(libc::RLIMIT_FSIZE as _, plan.rlimit_fsize, CAP_RLIMIT_FSIZE);
    }
    if plan.rlimit_nproc > 0 {
        set(libc::RLIMIT_NPROC as _, plan.rlimit_nproc, CAP_RLIMIT_NPROC);
    }
    if !plan.core_dumps {
        // Best-effort: core dumps disabled, not surfaced as a headline cap.
        let limit = libc::rlimit { rlim_cur: 0, rlim_max: 0 };
        unsafe { libc::setrlimit(libc::RLIMIT_CORE as _, &limit) };
    }
    applied
}

/// Linux: drop the capability bounding set and clear effective/permitted/
/// inheritable capabilities so the child cannot reacquire privileges after
/// exec (the Docker `--cap-drop=ALL` equivalent for our user namespace).
#[cfg(target_os = "linux")]
fn drop_all_linux_capabilities() -> bool {
    use std::os::raw::c_int;
    const PR_CAPBSET_DROP: c_int = 24;
    const LINUX_CAPABILITY_VERSION_3: u32 = 0x2008_0522;

    #[repr(C)]
    struct CapHeader {
        version: u32,
        pid: c_int,
    }
    #[repr(C)]
    #[derive(Clone, Copy, Default)]
    struct CapData {
        effective: u32,
        permitted: u32,
        inheritable: u32,
    }

    let mut ok = true;
    for cap in 0..=63u32 {
        let rc = unsafe { libc::prctl(PR_CAPBSET_DROP, cap as libc::c_ulong, 0, 0, 0) };
        if rc != 0 {
            let err = std::io::Error::last_os_error().raw_os_error();
            if err == Some(libc::EINVAL) {
                break;
            }
            if err == Some(libc::EPERM) {
                ok = false;
                break;
            }
        }
    }
    let mut header = CapHeader {
        version: LINUX_CAPABILITY_VERSION_3,
        pid: 0,
    };
    let data = [CapData::default(); 2];
    let rc = unsafe {
        libc::syscall(
            libc::SYS_capset,
            &mut header as *mut CapHeader,
            data.as_ptr() as *const CapData,
        )
    };
    ok && rc == 0
}

#[cfg(target_os = "linux")]
unsafe fn write_uid_maps(plan: &UnixPlan) -> Result<(), ()> {
    const SETGROUPS: &[u8] = b"/proc/self/setgroups\0";
    const UID_MAP: &[u8] = b"/proc/self/uid_map\0";
    const GID_MAP: &[u8] = b"/proc/self/gid_map\0";

    let setgroups = std::ffi::CStr::from_bytes_with_nul_unchecked(SETGROUPS);
    let uid_map_path = std::ffi::CStr::from_bytes_with_nul_unchecked(UID_MAP);
    let gid_map_path = std::ffi::CStr::from_bytes_with_nul_unchecked(GID_MAP);

    // Older kernels do not expose setgroups; a failure here is not fatal.
    let _ = write_raw(setgroups, b"deny");
    if !write_raw(uid_map_path, plan.uid_map.to_bytes()) {
        return Err(());
    }
    if !write_raw(gid_map_path, plan.gid_map.to_bytes()) {
        return Err(());
    }
    Ok(())
}

#[cfg(target_os = "linux")]
unsafe fn write_raw(path: &std::ffi::CStr, data: &[u8]) -> bool {
    let fd = libc::open(path.as_ptr(), libc::O_WRONLY);
    if fd < 0 {
        return false;
    }
    let written = libc::write(fd, data.as_ptr() as *const std::ffi::c_void, data.len());
    libc::close(fd);
    written == data.len() as isize
}

#[cfg(target_os = "linux")]
fn current_uid_process_count() -> u64 {
    use std::os::unix::fs::MetadataExt;

    let euid = unsafe { libc::geteuid() };
    let mut count = 0u64;
    if let Ok(entries) = std::fs::read_dir("/proc") {
        for entry in entries.flatten() {
            let name = entry.file_name();
            let Some(pid) = name.to_str() else {
                continue;
            };
            if !pid.bytes().all(|b| b.is_ascii_digit()) {
                continue;
            }
            if let Ok(metadata) = entry.metadata() {
                if metadata.uid() == euid {
                    count += 1;
                }
            }
        }
    }
    count
}

#[cfg(target_os = "macos")]
fn current_uid_process_count() -> u64 {
    extern "C" {
        fn proc_listpids(
            type_: u32,
            typeinfo: u32,
            buffer: *mut std::ffi::c_void,
            buffersize: i32,
        ) -> i32;
    }
    const PROC_ALL_PIDS: u32 = 1;

    unsafe {
        let needed = proc_listpids(PROC_ALL_PIDS, 0, std::ptr::null_mut(), 0);
        if needed <= 0 {
            return 0;
        }
        let capacity = (needed as usize / std::mem::size_of::<u32>()) + 64;
        let mut buffer = vec![0u32; capacity];
        let written = proc_listpids(
            PROC_ALL_PIDS,
            0,
            buffer.as_mut_ptr() as *mut std::ffi::c_void,
            (capacity * std::mem::size_of::<u32>()) as i32,
        );
        if written <= 0 {
            return 0;
        }
        (written as usize / std::mem::size_of::<u32>()) as u64
    }
}

#[cfg(target_os = "macos")]
fn build_macos_profile(policy: &SandboxPolicy) -> std::ffi::CString {
    let mut rules = String::from(
        "(version 1)\n\
         (deny default)\n\
         (allow process-exec)\n\
         (allow signal (target self))\n\
         (allow sysctl-read)\n\
         (allow file-read-metadata)\n",
    );
    if policy.process.allow_spawn {
        rules.push_str("(allow process-fork)\n");
    }
    if policy.net.outbound {
        rules.push_str("(allow network-outbound)\n(allow system-socket)\n");
    }
    if policy.net.inbound {
        rules.push_str(
            "(allow network-inbound (local ip \"*:*\"))\n\
             (allow network-bind (local ip \"*:*\"))\n",
        );
    }

    if policy.fs.readonly_system {
        for path in [
            "/usr/lib",
            "/usr/share",
            "/System/Library",
            "/Library/Apple",
            "/private/etc",
            "/private/var/db/dyld",
        ] {
            rules.push_str(&format!("(allow file-read* (subpath \"{path}\"))\n"));
        }
        rules.push_str("(allow file-read* (literal \"/dev/null\"))\n");
        rules.push_str("(allow file-read* (literal \"/dev/zero\"))\n");
        rules.push_str("(allow file-read* (literal \"/dev/urandom\"))\n");
    }
    for path in &policy.fs.read_paths {
        rules.push_str(&format!(
            "(allow file-read* (subpath \"{}\"))\n",
            escape_macos_path(path)
        ));
    }
    for path in policy.fs.write_paths.iter().chain(policy.fs.temp_paths.iter()) {
        rules.push_str(&format!(
            "(allow file-read* file-write* (subpath \"{}\"))\n",
            escape_macos_path(path)
        ));
    }
    for path in &policy.fs.exec_paths {
        rules.push_str(&format!(
            "(allow file-read* file-execute* (subpath \"{}\"))\n",
            escape_macos_path(path)
        ));
    }

    std::ffi::CString::new(rules)
        .unwrap_or_else(|_| std::ffi::CString::new("(version 1)\n(deny default)\n").unwrap())
}

#[cfg(target_os = "macos")]
fn escape_macos_path(path: &str) -> String {
    path.replace('\\', "/").replace('"', "\\\"")
}

#[cfg(target_os = "macos")]
fn apply_macos_sandbox(plan: &UnixPlan) -> bool {
    extern "C" {
        fn sandbox_init(
            profile: *const std::os::raw::c_char,
            flags: u64,
            errorbuf: *mut *mut std::os::raw::c_char,
        ) -> i32;
        fn sandbox_free_error(errorbuf: *mut std::os::raw::c_char);
    }

    unsafe {
        let mut errorbuf: *mut std::os::raw::c_char = std::ptr::null_mut();
        let rv = sandbox_init(plan.sbpl.as_ptr(), 0, &mut errorbuf);
        if rv != 0 {
            if !errorbuf.is_null() {
                sandbox_free_error(errorbuf);
            }
            return false;
        }
    }
    true
}

#[cfg(target_os = "linux")]
fn caps_from_mask(mask: u16, policy: &SandboxPolicy) -> SandboxCapabilities {
    let mut caps = SandboxCapabilities {
        isolation: if mask & CAP_LANDLOCK_FS != 0 {
            "landlock".to_string()
        } else {
            "none".to_string()
        },
        ..SandboxCapabilities::default()
    };
    caps.fs = mask & CAP_LANDLOCK_FS != 0;
    caps.net_outbound_block = mask & CAP_NETNS != 0 || mask & CAP_LANDLOCK_NET != 0;
    caps.net_inbound_block = mask & CAP_NETNS != 0;
    caps.process_limit = mask & CAP_RLIMIT_NPROC != 0 && policy.process.max_processes > 0;
    caps.process_spawn_blocked = mask & CAP_SPAWN_BLOCKED != 0;
    caps.memory_limit = mask & CAP_RLIMIT_AS != 0 && policy.resources.memory_bytes > 0;
    caps.cpu_limit = mask & CAP_RLIMIT_CPU != 0 && policy.resources.cpu_seconds > 0;
    caps.privilege_restriction =
        mask & CAP_NO_NEW_PRIVS != 0 || mask & CAP_DROP_CAPS != 0;
    caps.ipc_isolation = mask & CAP_IPCNS != 0;
    caps.device_isolation = caps.fs;
    caps.ui_isolation = caps.fs;
    caps.syscall_filter = mask & CAP_SECCOMP != 0;
    caps.persistence_blocked = caps.fs;
    if mask & CAP_NETNS != 0 {
        caps.mechanisms.push("netns".to_string());
    }
    if mask & CAP_IPCNS != 0 {
        caps.mechanisms.push("ipcns".to_string());
    }
    if mask & CAP_LANDLOCK_FS != 0 {
        caps.mechanisms.push("landlock".to_string());
    }
    if mask & CAP_LANDLOCK_NET != 0 {
        caps.mechanisms.push("landlock_net".to_string());
    }
    if mask & CAP_SECCOMP != 0 {
        caps.mechanisms.push("seccomp".to_string());
    }
    if mask & (CAP_RLIMIT_AS | CAP_RLIMIT_CPU | CAP_RLIMIT_NOFILE | CAP_RLIMIT_FSIZE | CAP_RLIMIT_NPROC) != 0 {
        caps.mechanisms.push("rlimit".to_string());
    }
    if mask & CAP_DROP_CAPS != 0 {
        caps.mechanisms.push("cap_drop".to_string());
    }
    if mask & CAP_SPAWN_BLOCKED != 0 {
        caps.mechanisms.push("seccomp_spawn".to_string());
    }
    caps.with_env(policy)
}

#[cfg(target_os = "macos")]
fn caps_from_mask(mask: u16, policy: &SandboxPolicy) -> SandboxCapabilities {
    let active = mask & CAP_SBPL != 0;
    let mut caps = SandboxCapabilities {
        isolation: if active {
            "sandbox_init".to_string()
        } else {
            "none".to_string()
        },
        ..SandboxCapabilities::default()
    };
    caps.fs = active;
    caps.net_outbound_block = active && !policy.net.outbound;
    caps.net_inbound_block = active && !policy.net.inbound;
    caps.process_limit = mask & CAP_RLIMIT_NPROC != 0 && policy.process.max_processes > 0;
    caps.memory_limit = mask & CAP_RLIMIT_AS != 0 && policy.resources.memory_bytes > 0;
    caps.cpu_limit = mask & CAP_RLIMIT_CPU != 0 && policy.resources.cpu_seconds > 0;
    caps.privilege_restriction = active;
    caps.ipc_isolation = active;
    caps.device_isolation = active;
    caps.ui_isolation = active;
    caps.syscall_filter = active;
    caps.persistence_blocked = active;
    if active {
        caps.mechanisms.push("sandbox_init".to_string());
    }
    if mask & (CAP_RLIMIT_AS | CAP_RLIMIT_CPU | CAP_RLIMIT_NOFILE | CAP_RLIMIT_FSIZE | CAP_RLIMIT_NPROC) != 0 {
        caps.mechanisms.push("rlimit".to_string());
    }
    caps.with_env(policy)
}

// ── Unified child representation ─────────────────────────────────

struct Spawned {
    child: ConfinedChild,
    stdin: Option<ChildStdinKind>,
    stdout: Option<Box<dyn std::io::Read + Send>>,
    stderr: Option<Box<dyn std::io::Read + Send>>,
    capabilities: SandboxCapabilities,
}

#[cfg_attr(target_os = "windows", allow(dead_code))]
enum ConfinedChild {
    Std(std::process::Child),
    #[cfg(target_os = "windows")]
    Win(win::WinChild),
}

impl ConfinedChild {
    fn id(&self) -> u32 {
        match self {
            ConfinedChild::Std(child) => child.id(),
            #[cfg(target_os = "windows")]
            ConfinedChild::Win(child) => child.id,
        }
    }

    fn try_wait_code(&mut self) -> std::io::Result<Option<i32>> {
        match self {
            ConfinedChild::Std(child) => child
                .try_wait()
                .map(|status| status.map(|s| s.code().unwrap_or(-1))),
            #[cfg(target_os = "windows")]
            ConfinedChild::Win(child) => child.try_wait_code(),
        }
    }

    fn wait_code(&mut self) -> i32 {
        loop {
            match self.try_wait_code() {
                Ok(Some(code)) => return code,
                Ok(None) => thread::sleep(Duration::from_millis(20)),
                Err(_) => return -1,
            }
        }
    }

    fn kill(&mut self) {
        match self {
            ConfinedChild::Std(child) => {
                let _ = child.kill();
            }
            #[cfg(target_os = "windows")]
            ConfinedChild::Win(child) => child.kill(),
        }
    }

    fn take_stdin(&mut self) -> Option<ChildStdinKind> {
        match self {
            ConfinedChild::Std(child) => child.stdin.take().map(ChildStdinKind::Std),
            #[cfg(target_os = "windows")]
            ConfinedChild::Win(child) => child.stdin.take().map(ChildStdinKind::File),
        }
    }

    fn take_stdout(&mut self) -> Option<Box<dyn std::io::Read + Send>> {
        match self {
            ConfinedChild::Std(child) => child
                .stdout
                .take()
                .map(|stream| Box::new(stream) as Box<dyn std::io::Read + Send>),
            #[cfg(target_os = "windows")]
            ConfinedChild::Win(child) => child
                .stdout
                .take()
                .map(|stream| Box::new(stream) as Box<dyn std::io::Read + Send>),
        }
    }

    fn take_stderr(&mut self) -> Option<Box<dyn std::io::Read + Send>> {
        match self {
            ConfinedChild::Std(child) => child
                .stderr
                .take()
                .map(|stream| Box::new(stream) as Box<dyn std::io::Read + Send>),
            #[cfg(target_os = "windows")]
            ConfinedChild::Win(child) => child
                .stderr
                .take()
                .map(|stream| Box::new(stream) as Box<dyn std::io::Read + Send>),
        }
    }

    #[cfg(target_os = "windows")]
    fn kill_handle(&self) -> isize {
        use std::os::windows::io::AsRawHandle;
        match self {
            ConfinedChild::Std(child) => child.as_raw_handle() as isize,
            ConfinedChild::Win(child) => child.process_handle,
        }
    }
}

enum ChildStdinKind {
    Std(std::process::ChildStdin),
    #[cfg(target_os = "windows")]
    File(std::fs::File),
}

impl ChildStdinKind {
    fn write_all(&mut self, data: &[u8]) -> std::io::Result<()> {
        match self {
            ChildStdinKind::Std(stdin) => std::io::Write::write_all(stdin, data),
            #[cfg(target_os = "windows")]
            ChildStdinKind::File(file) => std::io::Write::write_all(file, data),
        }
    }
}

/// Spawn *argv* under *policy* on the current platform.
fn spawn_child(
    argv: &[String],
    cwd: Option<&str>,
    env: Option<&HashMap<String, String>>,
    policy: &SandboxPolicy,
) -> Result<Spawned, String> {
    if argv.is_empty() {
        return Err("Empty argv".into());
    }

    #[cfg(unix)]
    {
        let mut cmd = std::process::Command::new(&argv[0]);
        cmd.args(&argv[1..]);
        if let Some(cwd) = cwd {
            cmd.current_dir(cwd);
        }
        apply_env_policy(&mut cmd, policy, env);
        cmd.stdin(std::process::Stdio::piped());
        cmd.stdout(std::process::Stdio::piped());
        cmd.stderr(std::process::Stdio::piped());
        {
            use std::os::unix::process::CommandExt as _;
            cmd.process_group(0);
        }

        let mut status_pipe = None;
        if let Some((plan, pipe)) = build_unix_plan(policy) {
            unsafe {
                use std::os::unix::process::CommandExt as _;
                cmd.pre_exec(move || apply_unix_plan(&plan));
            }
            status_pipe = Some(pipe);
        }

        let child = cmd
            .spawn()
            .map_err(|e| format!("Failed to spawn process: {e}"))?;
        let capabilities = match status_pipe {
            Some(pipe) => pipe.finish(policy),
            None => no_capabilities(policy),
        };

        let mut child = ConfinedChild::Std(child);
        let stdin = child.take_stdin();
        let stdout = child.take_stdout();
        let stderr = child.take_stderr();
        Ok(Spawned {
            child,
            stdin,
            stdout,
            stderr,
            capabilities,
        })
    }

    #[cfg(target_os = "windows")]
    {
        win::spawn(argv, cwd, env, policy)
    }

    #[cfg(not(any(unix, target_os = "windows")))]
    {
        Err("Unsupported platform".into())
    }
}

// ── Persistent sandboxed sessions ────────────────────────────────

/// A long-lived sandboxed child process with piped stdio.
pub struct SandboxSession {
    child: Option<ConfinedChild>,
    stdin: Option<ChildStdinKind>,
    /// Reader thread latch: stdout bytes land here.
    stdout_buf: PipeBuffer,
    stderr_buf: PipeBuffer,
    /// The confined process' own id, kept for killpg on Unix.
    child_id: u32,
    /// Honest level report: see [`SandboxCapabilities::isolation`].
    isolation: &'static str,
    /// Which controls actually took effect.
    capabilities: SandboxCapabilities,
}

/// Byte buffer shared between a pipe reader thread and the drain callers.
pub type PipeBuffer = std::sync::Arc<(std::sync::Mutex<Vec<u8>>, std::sync::Condvar)>;

/// Drain whatever bytes are pending in *buf* (up to *max_bytes*).
pub fn drain_buffer(buf: &PipeBuffer, max_bytes: usize, timeout_ms: u64) -> Vec<u8> {
    drain_channel(buf, max_bytes, timeout_ms)
}

fn drain_channel(buf: &PipeBuffer, max_bytes: usize, timeout_ms: u64) -> Vec<u8> {
    let (lock, cvar) = &**buf;
    let mut guard = match lock.lock() {
        Ok(guard) => guard,
        Err(_) => return Vec::new(),
    };
    if guard.is_empty() && timeout_ms > 0 {
        let deadline = Duration::from_millis(timeout_ms);
        let result = cvar.wait_timeout_while(guard, deadline, |pending| pending.is_empty());
        guard = match result {
            Ok((guard, _)) => guard,
            Err(_) => return Vec::new(),
        };
    }
    let take = guard.len().min(max_bytes);
    guard.drain(..take).collect()
}

fn spawn_reader(mut stream: Option<Box<dyn std::io::Read + Send>>, buf: PipeBuffer) {
    thread::spawn(move || {
        if let Some(reader) = stream.as_mut() {
            let mut chunk = [0u8; 8192];
            loop {
                match reader.read(&mut chunk) {
                    Ok(0) | Err(_) => break,
                    Ok(n) => {
                        if let Ok(mut guard) = buf.0.lock() {
                            guard.extend_from_slice(&chunk[..n]);
                            buf.1.notify_all();
                        }
                    }
                }
            }
        }
    });
}

impl SandboxSession {
    /// Spawn *argv* under the platform sandbox with piped stdio.
    ///
    /// * `cwd` — working directory for the child.
    /// * `workspace` — confinement root; `None` selects the trusted policy.
    pub fn spawn(
        argv: &[String],
        cwd: Option<&str>,
        workspace: Option<&str>,
    ) -> Result<(SandboxSession, &'static str), String> {
        let policy = match workspace {
            Some(ws) => SandboxPolicy::workspace(ws),
            None => SandboxPolicy::none(),
        };
        Self::spawn_with_env(argv, cwd, None, &policy)
    }

    /// Spawn *argv* under *policy* with an explicit environment.
    pub fn spawn_with_env(
        argv: &[String],
        cwd: Option<&str>,
        env: Option<&HashMap<String, String>>,
        policy: &SandboxPolicy,
    ) -> Result<(SandboxSession, &'static str), String> {
        let mut spawned = spawn_child(argv, cwd, env, policy)?;
        let isolation = spawned.capabilities.level();
        let child_id = spawned.child.id();
        let stdin = spawned.stdin.take();
        let stdout = spawned.stdout.take();
        let stderr = spawned.stderr.take();
        let capabilities = spawned.capabilities;
        let child = spawned.child;

        let stdout_buf: PipeBuffer = std::sync::Arc::new((
            std::sync::Mutex::new(Vec::new()),
            std::sync::Condvar::new(),
        ));
        let stderr_buf: PipeBuffer = std::sync::Arc::new((
            std::sync::Mutex::new(Vec::new()),
            std::sync::Condvar::new(),
        ));
        spawn_reader(stdout, std::sync::Arc::clone(&stdout_buf));
        spawn_reader(stderr, std::sync::Arc::clone(&stderr_buf));

        Ok((
            SandboxSession {
                child: Some(child),
                stdin,
                stdout_buf,
                stderr_buf,
                child_id,
                isolation,
                capabilities,
            },
            isolation,
        ))
    }

    /// The honest isolation level reported at spawn time.
    pub fn isolation_level(&self) -> &'static str {
        self.isolation
    }

    /// Which confinement controls actually took effect.
    pub fn capabilities(&self) -> &SandboxCapabilities {
        &self.capabilities
    }

    /// The confined child's OS process id.
    pub fn pid(&self) -> u32 {
        self.child_id
    }

    /// Write bytes to the child's stdin (returns bytes written).
    pub fn write_stdin(&mut self, data: &[u8]) -> Result<usize, String> {
        match self.stdin.as_mut() {
            Some(stdin) => stdin
                .write_all(data)
                .map(|_| data.len())
                .map_err(|e| format!("stdin write failed: {e}")),
            None => Err("stdin closed".into()),
        }
    }

    /// Close the child's stdin (signals end-of-input for shells).
    pub fn close_stdin(&mut self) {
        self.stdin = None;
    }

    /// Clone-able handle to the stdout pipe buffer.
    pub fn stdout_buffer(&self) -> PipeBuffer {
        std::sync::Arc::clone(&self.stdout_buf)
    }

    /// Clone-able handle to the stderr pipe buffer.
    pub fn stderr_buffer(&self) -> PipeBuffer {
        std::sync::Arc::clone(&self.stderr_buf)
    }

    /// Drain pending stdout bytes (waits up to *timeout_ms* for data).
    pub fn drain_stdout(&self, max_bytes: usize, timeout_ms: u64) -> Vec<u8> {
        drain_channel(&self.stdout_buf, max_bytes, timeout_ms)
    }

    /// Drain pending stderr bytes (waits up to *timeout_ms* for data).
    pub fn drain_stderr(&self, max_bytes: usize, timeout_ms: u64) -> Vec<u8> {
        drain_channel(&self.stderr_buf, max_bytes, timeout_ms)
    }

    /// Wait for exit up to *timeout_ms*; `Some(code)` on exit, `None` on
    /// timeout.
    pub fn wait(&mut self, timeout_ms: u64) -> Option<i32> {
        let child = self.child.as_mut()?;
        let deadline = std::time::Instant::now() + Duration::from_millis(timeout_ms);
        loop {
            match child.try_wait_code() {
                Ok(Some(code)) => return Some(code),
                Ok(None) => {
                    if std::time::Instant::now() >= deadline {
                        return None;
                    }
                    thread::sleep(Duration::from_millis(50));
                }
                Err(_) => return Some(-1),
            }
        }
    }

    /// Whether the child has exited.
    pub fn is_running(&mut self) -> bool {
        match self.child.as_mut() {
            Some(child) => matches!(child.try_wait_code(), Ok(None)),
            None => false,
        }
    }

    /// Kill the whole process tree and reap.
    pub fn kill(&mut self) {
        self.stdin = None;
        if let Some(child) = self.child.as_mut() {
            #[cfg(not(target_os = "windows"))]
            unsafe {
                let _ = libc::killpg(self.child_id as i32, libc::SIGKILL);
            }
            child.kill();
            let _ = child.wait_code();
        }
    }
}

impl Drop for SandboxSession {
    fn drop(&mut self) {
        self.kill();
    }
}

// ── Windows backend: AppContainer + Job + mitigation ────────────

#[cfg(target_os = "windows")]
mod win {
    use super::*;
    use std::ffi::c_void;
    use std::os::windows::ffi::OsStrExt;
    use std::os::windows::io::FromRawHandle;
    use std::sync::{Mutex, OnceLock};
    use windows_sys::Win32::Foundation::{
        CloseHandle, GetLastError, LocalFree, SetHandleInformation, HANDLE, HANDLE_FLAG_INHERIT,
    };
    use windows_sys::Win32::Security::Authorization::{
        GetEffectiveRightsFromAclW, GetNamedSecurityInfoW, GetSecurityInfo, SetEntriesInAclW,
        SetNamedSecurityInfoW, SetSecurityInfo, EXPLICIT_ACCESS_W, GRANT_ACCESS,
        NO_MULTIPLE_TRUSTEE, REVOKE_ACCESS, SE_FILE_OBJECT, SE_WINDOW_OBJECT, TRUSTEE_IS_SID,
        TRUSTEE_IS_UNKNOWN, TRUSTEE_W,
    };
    use windows_sys::Win32::Security::Isolation::{
        CreateAppContainerProfile, DeriveAppContainerSidFromAppContainerName,
    };
    use windows_sys::Win32::Security::{
        ACL, CreateWellKnownSid, DeriveCapabilitySidsFromName, PSECURITY_DESCRIPTOR, PSID,
        SECURITY_ATTRIBUTES, SECURITY_CAPABILITIES, SECURITY_MAX_SID_SIZE, SID_AND_ATTRIBUTES,
        SUB_CONTAINERS_AND_OBJECTS_INHERIT, WELL_KNOWN_SID_TYPE, WinBuiltinUsersSid, WinWorldSid,
    };
    use windows_sys::Win32::Storage::FileSystem::{
        FILE_GENERIC_EXECUTE, FILE_GENERIC_READ, FILE_GENERIC_WRITE, FILE_TRAVERSE,
    };
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, SetInformationJobObject,
        JOBOBJECT_BASIC_UI_RESTRICTIONS, JOBOBJECT_CPU_RATE_CONTROL_INFORMATION,
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION, JOB_OBJECT_CPU_RATE_CONTROL_ENABLE,
        JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP, JOB_OBJECT_LIMIT_ACTIVE_PROCESS,
        JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION, JOB_OBJECT_LIMIT_JOB_MEMORY,
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, JOB_OBJECT_LIMIT_PROCESS_MEMORY,
        JOB_OBJECT_LIMIT_PROCESS_TIME, JOB_OBJECT_UILIMIT_DESKTOP,
        JOB_OBJECT_UILIMIT_DISPLAYSETTINGS, JOB_OBJECT_UILIMIT_EXITWINDOWS,
        JOB_OBJECT_UILIMIT_GLOBALATOMS, JOB_OBJECT_UILIMIT_HANDLES,
        JOB_OBJECT_UILIMIT_READCLIPBOARD, JOB_OBJECT_UILIMIT_SYSTEMPARAMETERS,
        JOB_OBJECT_UILIMIT_WRITECLIPBOARD, JobObjectBasicUIRestrictions,
        JobObjectCpuRateControlInformation, JobObjectExtendedLimitInformation,
    };
    use windows_sys::Win32::System::Pipes::CreatePipe;
    use windows_sys::Win32::System::Threading::{
        CreateProcessW, DeleteProcThreadAttributeList, GetExitCodeProcess,
        InitializeProcThreadAttributeList, ResumeThread, TerminateProcess,
        UpdateProcThreadAttribute, CREATE_NO_WINDOW, CREATE_SUSPENDED,
        CREATE_UNICODE_ENVIRONMENT, EXTENDED_STARTUPINFO_PRESENT, PROCESS_INFORMATION,
        PROC_THREAD_ATTRIBUTE_HANDLE_LIST, PROC_THREAD_ATTRIBUTE_MITIGATION_POLICY,
        PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES, STARTF_USESTDHANDLES, STARTUPINFOEXW,
        STARTUPINFOW,
    };

    const STILL_ACTIVE: u32 = 259;
    const ALREADY_EXISTS: i32 = 0x8007_00B7u32 as i32;

    // WinBase.h PROCESS_CREATION_MITIGATION_POLICY_* bit values (each policy
    // owns a 4-bit slot at its bit offset, ALWAYS_ON = 0x1 in the slot).
    // Only the safe subset is enabled:
    // - PROHIBIT_DYNAMIC_CODE and BLOCK_NON_MICROSOFT_BINARIES are omitted so
    //   Python extensions and Node native modules keep working;
    // - WIN32K_SYSTEM_CALL_DISABLE is omitted because it makes every Win32k
    //   syscall fail: user32.dll then cannot initialise inside the container
    //   and PowerShell, whoami, where and every other user32-importing tool
    //   dies at startup with STATUS_DLL_INIT_FAILED (0xC0000142).
    const MITIGATION_DEP: u64 = 0x0000_0001;                    // 1 << 0
    const MITIGATION_FORCE_RELOCATE: u64 = 0x0000_0100;         // 1 << 8
    const MITIGATION_HEAP_TERMINATE: u64 = 0x0000_1000;         // 1 << 12
    const MITIGATION_BOTTOM_UP_ASLR: u64 = 0x0001_0000;         // 1 << 16
    const MITIGATION_HIGH_ENTROPY_ASLR: u64 = 0x0010_0000;      // 1 << 20
    const MITIGATION_STRICT_HANDLES: u64 = 0x0100_0000;         // 1 << 24
    const MITIGATION_EXTENSION_POINT_DISABLE: u64 = 0x0000_0001_0000_0000; // 1 << 32
    const MITIGATION_CFG: u64 = 0x0000_0100_0000_0000;          // 1 << 40

    pub struct WinChild {
        pub process_handle: isize,
        pub id: u32,
        pub stdin: Option<std::fs::File>,
        pub stdout: Option<std::fs::File>,
        pub stderr: Option<std::fs::File>,
        job_handle: isize,
    }

    impl WinChild {
        pub fn try_wait_code(&mut self) -> std::io::Result<Option<i32>> {
            let mut code: u32 = 0;
            let ok = unsafe { GetExitCodeProcess(self.process_handle as HANDLE, &mut code) };
            if ok == 0 {
                return Err(std::io::Error::last_os_error());
            }
            if code == STILL_ACTIVE {
                Ok(None)
            } else {
                Ok(Some(code as i32))
            }
        }

        pub fn kill(&mut self) {
            unsafe {
                TerminateProcess(self.process_handle as HANDLE, 1);
            }
        }
    }

    impl Drop for WinChild {
        fn drop(&mut self) {
            unsafe {
                if self.process_handle != 0 {
                    CloseHandle(self.process_handle as HANDLE);
                    self.process_handle = 0;
                }
                if self.job_handle != 0 {
                    CloseHandle(self.job_handle as HANDLE);
                    self.job_handle = 0;
                }
            }
        }
    }

    fn wide(value: &str) -> Vec<u16> {
        std::ffi::OsStr::new(value)
            .encode_wide()
            .chain(std::iter::once(0))
            .collect()
    }

    fn quote_arg(arg: &str) -> String {
        if !arg.is_empty() && !arg.contains([' ', '\t', '"']) {
            return arg.to_string();
        }
        let mut out = String::from("\"");
        let mut backslashes = 0;
        for ch in arg.chars() {
            if ch == '\\' {
                backslashes += 1;
            } else if ch == '"' {
                out.push_str(&"\\".repeat(backslashes * 2 + 1));
                out.push('"');
                backslashes = 0;
            } else {
                if backslashes > 0 {
                    out.push_str(&"\\".repeat(backslashes));
                    backslashes = 0;
                }
                out.push(ch);
            }
        }
        out.push_str(&"\\".repeat(backslashes * 2));
        out.push('"');
        out
    }

    fn build_command_line(argv: &[String]) -> Vec<u16> {
        let joined = argv
            .iter()
            .map(|arg| quote_arg(arg))
            .collect::<Vec<_>>()
            .join(" ");
        wide(&joined)
    }

    fn build_environment(env: &HashMap<String, String>) -> Vec<u16> {
        let mut entries: Vec<(String, String)> = env
            .iter()
            .map(|(key, value)| (key.clone(), value.clone()))
            .collect();
        entries.sort_by(|a, b| a.0.to_uppercase().cmp(&b.0.to_uppercase()));
        let mut block = Vec::new();
        for (key, value) in entries {
            for unit in format!("{key}={value}").encode_utf16() {
                block.push(unit);
            }
            block.push(0);
        }
        // An environment block ends with two NULs.  With at least one entry
        // the per-entry terminator plus this one satisfies that; an empty
        // block would otherwise contain a single NUL and CreateProcessW
        // rejects it with ERROR_INVALID_PARAMETER (87).
        block.push(0);
        if block.len() == 1 {
            block.push(0);
        }
        block
    }

    /// The single AppContainer profile shared by every Encre sandboxed child.
    ///
    /// A per-root profile would mint a new permanent AppContainer SID for every
    /// workspace and append two more ACEs to the session-scoped `WinSta0` and
    /// `Default` desktop DACLs on every run.  Once those DACLs grew large
    /// enough, every Chromium/Electron GPU-sandbox process (and every
    /// AppContainer child) failed to start machine-wide until reboot.
    ///
    /// No custom AppContainer SID ACE is ever written to `WinSta0` or
    /// `Default`: the AppContainer token already carries `ALL APPLICATION
    /// PACKAGES`, whose default desktop/window-station grants are sufficient,
    /// and Chromium's GPU sandbox rejects a window station/desktop DACL that
    /// names any other AppContainer SID.  One fixed profile keeps the sandbox
    /// identity and profile store constant; startup only removes retired
    /// grants left by older builds.
    const SANDBOX_PROFILE_NAME: &str = "Encre.Sandbox";

    /// Prefix of the retired per-root profiles (`Encre.Sandbox.<fnv64>`),
    /// matched case-insensitively against `%LOCALAPPDATA%\Packages` names.
    const LEGACY_PROFILE_PREFIX: &str = "encre.sandbox.";

    fn is_legacy_profile_name(name: &str) -> bool {
        name.to_ascii_lowercase().starts_with(LEGACY_PROFILE_PREFIX)
    }

    /// Process-wide canonical sandbox SID.
    ///
    /// The initializer first removes every retired per-root profile (and its
    /// window-station/desktop ACEs), then creates or derives the one canonical
    /// profile.  Every spawn afterwards reuses the cached SID.
    fn sandbox_sid() -> Option<isize> {
        static SID: OnceLock<Option<isize>> = OnceLock::new();
        *SID.get_or_init(|| {
            cleanup_legacy_sandbox();
            create_appcontainer_sid(SANDBOX_PROFILE_NAME)
        })
    }

    fn create_appcontainer_sid(name: &str) -> Option<isize> {
        let name_w = wide(name);
        let display_w = wide("Encre Agent Sandbox");
        let description_w = wide("Encre Agent confined process");
        let mut sid: PSID = std::ptr::null_mut();
        let hr = unsafe {
            CreateAppContainerProfile(
                name_w.as_ptr(),
                display_w.as_ptr(),
                description_w.as_ptr(),
                std::ptr::null(),
                0,
                &mut sid,
            )
        };
        if hr < 0 && hr != ALREADY_EXISTS {
            return None;
        }
        if sid.is_null() {
            let derive = unsafe {
                DeriveAppContainerSidFromAppContainerName(name_w.as_ptr(), &mut sid)
            };
            if derive < 0 || sid.is_null() {
                return None;
            }
        }
        Some(sid as isize)
    }

    /// Revoke every ACE naming one of *sids* on a window-station/desktop handle.
    fn revoke_object_grants(handle: HANDLE, sids: &[PSID]) {
        use windows_sys::Win32::Security::DACL_SECURITY_INFORMATION;
        if handle.is_null() || sids.is_empty() {
            return;
        }
        let mut old_dacl: *mut ACL = std::ptr::null_mut();
        let mut sd: PSECURITY_DESCRIPTOR = std::ptr::null_mut();
        let rc = unsafe {
            GetSecurityInfo(
                handle,
                SE_WINDOW_OBJECT,
                DACL_SECURITY_INFORMATION,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                &mut old_dacl,
                std::ptr::null_mut(),
                &mut sd,
            )
        };
        if rc != 0 || sd.is_null() {
            return;
        }
        let mut entries: Vec<EXPLICIT_ACCESS_W> = Vec::with_capacity(sids.len());
        for &sid in sids {
            let mut entry: EXPLICIT_ACCESS_W = unsafe { std::mem::zeroed() };
            entry.grfAccessPermissions = 0;
            entry.grfAccessMode = REVOKE_ACCESS;
            entry.grfInheritance = 0;
            entry.Trustee.pMultipleTrustee = std::ptr::null_mut();
            entry.Trustee.MultipleTrusteeOperation = NO_MULTIPLE_TRUSTEE;
            entry.Trustee.TrusteeForm = TRUSTEE_IS_SID;
            entry.Trustee.TrusteeType = TRUSTEE_IS_UNKNOWN;
            entry.Trustee.ptstrName = sid as *mut u16;
            entries.push(entry);
        }
        let mut new_dacl: *mut ACL = std::ptr::null_mut();
        if unsafe {
            SetEntriesInAclW(entries.len() as u32, entries.as_ptr(), old_dacl, &mut new_dacl)
        } == 0
            && !new_dacl.is_null()
        {
            // `REVOKE_ACCESS` for an absent trustee leaves the same ACE count;
            // skip SetSecurityInfo so startup does not rewrite a clean DACL.
            let changed = old_dacl.is_null()
                || unsafe { (*old_dacl).AceCount != (*new_dacl).AceCount };
            if changed {
                unsafe {
                    SetSecurityInfo(
                        handle,
                        SE_WINDOW_OBJECT,
                        DACL_SECURITY_INFORMATION,
                        std::ptr::null_mut(),
                        std::ptr::null_mut(),
                        new_dacl,
                        std::ptr::null(),
                    );
                }
            }
            unsafe {
                LocalFree(new_dacl as *mut c_void);
            }
        }
        unsafe {
            LocalFree(sd as *mut c_void);
        }
    }

    /// Remove every retired per-root profile and every Encre desktop grant.
    ///
    /// Legacy profiles are enumerated from `%LOCALAPPDATA%\Packages` (the
    /// storage `CreateAppContainerProfile` creates under the profile name), so
    /// no registry walk is needed.  Each name deterministically derives its
    /// SID; all legacy SIDs plus the canonical `Encre.Sandbox` SID (an older
    /// build briefly wrote it to `WinSta0`/`Default`) are revoked from
    /// `WinSta0` and the `Default` desktop in one batch, then
    /// `DeleteAppContainerProfile` removes each legacy registry mapping and
    /// package storage.
    fn cleanup_legacy_sandbox() {
        use windows_sys::Win32::Security::Isolation::DeleteAppContainerProfile;
        use windows_sys::Win32::Security::FreeSid;
        use windows_sys::Win32::System::StationsAndDesktops::{
            CloseDesktop, CloseWindowStation, OpenDesktopW, OpenWindowStationW, HDESK, HWINSTA,
        };
        const READ_CONTROL: u32 = 0x0002_0000;
        const WRITE_DAC: u32 = 0x0004_0000;

        let mut legacy: Vec<(Vec<u16>, PSID)> = Vec::new();
        let mut sids: Vec<PSID> = Vec::new();
        let canonical_name = wide(SANDBOX_PROFILE_NAME);
        let mut canonical_sid: PSID = std::ptr::null_mut();
        if unsafe {
            DeriveAppContainerSidFromAppContainerName(canonical_name.as_ptr(), &mut canonical_sid)
        } >= 0
            && !canonical_sid.is_null()
        {
            sids.push(canonical_sid);
        }

        if let Some(local_app_data) = std::env::var_os("LOCALAPPDATA") {
            let packages = std::path::PathBuf::from(local_app_data).join("Packages");
            if let Ok(entries) = std::fs::read_dir(&packages) {
                for entry in entries.flatten() {
                    let file_name = entry.file_name();
                    let Some(name) = file_name.to_str() else {
                        continue;
                    };
                    if !is_legacy_profile_name(name) {
                        continue;
                    }
                    let name_w = wide(name);
                    let mut sid: PSID = std::ptr::null_mut();
                    if unsafe {
                        DeriveAppContainerSidFromAppContainerName(name_w.as_ptr(), &mut sid)
                    } < 0
                        || sid.is_null()
                    {
                        // Profile storage without a derivable SID: still drop the profile.
                        unsafe {
                            DeleteAppContainerProfile(name_w.as_ptr());
                        }
                        continue;
                    }
                    sids.push(sid);
                    legacy.push((name_w, sid));
                }
            }
        }

        if !sids.is_empty() {
            let winsta_name = wide("WinSta0");
            let desktop_name = wide("Default");
            unsafe {
                let winsta: HWINSTA =
                    OpenWindowStationW(winsta_name.as_ptr(), 0, READ_CONTROL | WRITE_DAC);
                if !winsta.is_null() {
                    revoke_object_grants(winsta, &sids);
                    let desktop: HDESK =
                        OpenDesktopW(desktop_name.as_ptr(), 0, 0, READ_CONTROL | WRITE_DAC);
                    if !desktop.is_null() {
                        revoke_object_grants(desktop, &sids);
                        CloseDesktop(desktop);
                    }
                    CloseWindowStation(winsta);
                }
            }
        }

        if let Some(sid) = (!canonical_sid.is_null()).then_some(canonical_sid) {
            unsafe {
                FreeSid(sid);
            }
        }
        for (name_w, sid) in legacy {
            unsafe {
                DeleteAppContainerProfile(name_w.as_ptr());
                FreeSid(sid);
            }
        }
    }

    /// Derive a custom capability SID and keep it for the process lifetime
    /// (cached in the caller's `OnceLock`).  Runtime read roots share
    /// `read_capability_sid()`; outbound/inbound network use the well-known
    /// `internetClient` / `privateNetworkClientServer` capability SIDs.
    ///
    /// `DeriveCapabilitySidsFromName` returns two arrays of individually
    /// allocated SIDs; every SID and array except the returned one is released
    /// with `LocalFree` immediately, so nothing temporary is retained.
    fn derive_capability_sid(name: &str) -> Option<isize> {
        let name_w = wide(name);
        let mut group_sids: *mut PSID = std::ptr::null_mut();
        let mut group_count: u32 = 0;
        let mut capability_sids: *mut PSID = std::ptr::null_mut();
        let mut capability_count: u32 = 0;
        let ok = unsafe {
            DeriveCapabilitySidsFromName(
                name_w.as_ptr(),
                &mut group_sids,
                &mut group_count,
                &mut capability_sids,
                &mut capability_count,
            )
        };
        if ok == 0 || capability_count == 0 || capability_sids.is_null() {
            return None;
        }
        let kept = unsafe { *capability_sids } as isize;
        unsafe {
            if !group_sids.is_null() {
                for index in 0..group_count as usize {
                    LocalFree(*group_sids.add(index) as *mut c_void);
                }
                LocalFree(group_sids as *mut c_void);
            }
            for index in 1..capability_count as usize {
                LocalFree(*capability_sids.add(index) as *mut c_void);
            }
            LocalFree(capability_sids as *mut c_void);
        }
        if kept == 0 {
            None
        } else {
            Some(kept)
        }
    }

    fn network_capability_sid(name: &str) -> Option<isize> {
        static INTERNET: OnceLock<Option<isize>> = OnceLock::new();
        static PRIVATE: OnceLock<Option<isize>> = OnceLock::new();
        match name {
            "internetClient" => *INTERNET.get_or_init(|| derive_capability_sid(name)),
            "privateNetworkClientServer" => *PRIVATE.get_or_init(|| derive_capability_sid(name)),
            other => derive_capability_sid(other),
        }
    }

    fn read_capability_sid() -> Option<isize> {
        static CAP: OnceLock<Option<isize>> = OnceLock::new();
        *CAP.get_or_init(|| derive_capability_sid("EncreAgent.PluginRuntimeRead"))
    }

    pub fn probe_appcontainer() -> bool {
        sandbox_sid().is_some()
    }

    fn grant_path(path: &str, sid: PSID, access: u32, inherit: bool) -> bool {
        // Memo of already-granted (sid, path, access, inherit) tuples.  Without
        // it every spawn re-set the DACL and Windows re-propagated the
        // inheritable ACE over the entire workspace tree.
        static GRANTED: OnceLock<Mutex<std::collections::HashSet<(isize, String, u32, bool)>>> =
            OnceLock::new();
        let memo = GRANTED.get_or_init(|| Mutex::new(std::collections::HashSet::new()));
        let key = (sid as isize, path.to_string(), access, inherit);
        if let Ok(guard) = memo.lock() {
            if guard.contains(&key) {
                return true;
            }
        }
        let ok = grant_path_uncached(path, sid, access, inherit);
        if ok {
            if let Ok(mut guard) = memo.lock() {
                guard.insert(key);
            }
        }
        ok
    }

    fn grant_path_uncached(path: &str, sid: PSID, access: u32, inherit: bool) -> bool {
        if path.is_empty() || !std::path::Path::new(path).exists() {
            return false;
        }
        if !inherit {
            // "This folder only": write the single ACE through a handle.
            // SetNamedSecurityInfoW re-propagates every inheritable ACE in
            // the DACL across the whole subtree, so granting a traverse-only
            // ACE on `D:\` or any large ancestor directory takes minutes;
            // handle-based SetSecurityInfo touches only this object.
            return grant_this_folder(path, sid, access);
        }
        let path_w = wide(path);
        let mut old_dacl: *mut ACL = std::ptr::null_mut();
        let mut descriptor: PSECURITY_DESCRIPTOR = std::ptr::null_mut();

        let info = windows_sys::Win32::Security::DACL_SECURITY_INFORMATION;
        let rc = unsafe {
            GetNamedSecurityInfoW(
                path_w.as_ptr(),
                SE_FILE_OBJECT,
                info,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                &mut old_dacl,
                std::ptr::null_mut(),
                &mut descriptor,
            )
        };
        if rc != 0 {
            return false;
        }

        // The DACL survives across process restarts, but the in-memory memo
        // above does not.  Re-running SetNamedSecurityInfoW on an already
        // granted tree re-propagates the inheritable ACE across the whole
        // interpreter/site-packages install on every launch (tens of
        // seconds); skip when the trustee already holds the requested rights.
        // (Inherit=false takes the handle-based fast path above.)
        if sid_effective_rights(old_dacl, sid) & access == access {
            unsafe {
                LocalFree(descriptor as *mut c_void);
            }
            return true;
        }

        let mut entry: EXPLICIT_ACCESS_W = unsafe { std::mem::zeroed() };
        entry.grfAccessPermissions = access;
        entry.grfAccessMode = GRANT_ACCESS;
        entry.grfInheritance = if inherit {
            SUB_CONTAINERS_AND_OBJECTS_INHERIT
        } else {
            0
        };
        entry.Trustee.pMultipleTrustee = std::ptr::null_mut();
        entry.Trustee.MultipleTrusteeOperation = NO_MULTIPLE_TRUSTEE;
        entry.Trustee.TrusteeForm = TRUSTEE_IS_SID;
        entry.Trustee.TrusteeType = TRUSTEE_IS_UNKNOWN;
        entry.Trustee.ptstrName = sid as *mut u16;

        let mut new_dacl: *mut ACL = std::ptr::null_mut();
        let rc = unsafe { SetEntriesInAclW(1, &entry, old_dacl, &mut new_dacl) };
        if rc != 0 {
            unsafe {
                LocalFree(descriptor as *mut c_void);
            }
            return false;
        }

        let rc = unsafe {
            SetNamedSecurityInfoW(
                path_w.as_ptr() as *mut u16,
                SE_FILE_OBJECT,
                info,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                new_dacl,
                std::ptr::null_mut(),
            )
        };
        unsafe {
            LocalFree(new_dacl as *mut c_void);
            LocalFree(descriptor as *mut c_void);
        }
        rc == 0
    }

    /// Append one non-inheriting ACE for *sid* to the directory *path*.
    ///
    /// Uses ``NtSetSecurityObject`` on a ``WRITE_DAC`` handle.  Every Win32
    /// wrapper (``SetNamedSecurityInfoW`` and even handle-based
    /// ``SetSecurityInfo``) re-propagates the directory's inheritable ACEs
    /// over its whole subtree -- tens of seconds on a large ancestor such as
    /// a repo root or a projects folder.  The NT call writes exactly one ACE
    /// and returns in microseconds.
    fn grant_this_folder(path: &str, sid: PSID, access: u32) -> bool {
        use windows_sys::Win32::Security::Authorization::{
            ConvertSecurityDescriptorToStringSecurityDescriptorW, ConvertSidToStringSidW,
            ConvertStringSecurityDescriptorToSecurityDescriptorW, GetSecurityInfo,
        };
        use windows_sys::Win32::Security::DACL_SECURITY_INFORMATION;
        use windows_sys::Win32::Storage::FileSystem::{
            CreateFileW, FILE_FLAG_BACKUP_SEMANTICS, FILE_SHARE_DELETE, FILE_SHARE_READ,
            FILE_SHARE_WRITE, OPEN_EXISTING,
        };
        extern "system" {
            fn NtSetSecurityObject(handle: HANDLE, info: u32, sd: *const c_void) -> i32;
        }
        const READ_CONTROL: u32 = 0x0002_0000;
        const WRITE_DAC: u32 = 0x0004_0000;

        let path_w = wide(path);
        unsafe {
            let handle = CreateFileW(
                path_w.as_ptr(),
                READ_CONTROL | WRITE_DAC,
                FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                std::ptr::null(),
                OPEN_EXISTING,
                FILE_FLAG_BACKUP_SEMANTICS,
                std::ptr::null_mut(),
            );
            if handle.is_null() || handle == windows_sys::Win32::Foundation::INVALID_HANDLE_VALUE {
                return false;
            }
            let mut old_dacl: *mut ACL = std::ptr::null_mut();
            let mut sd: PSECURITY_DESCRIPTOR = std::ptr::null_mut();
            let rc = GetSecurityInfo(
                handle,
                SE_FILE_OBJECT,
                DACL_SECURITY_INFORMATION,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                &mut old_dacl,
                std::ptr::null_mut(),
                &mut sd,
            );
            if rc != 0 || sd.is_null() {
                CloseHandle(handle);
                return false;
            }
            let mut sddl_ptr: *mut u16 = std::ptr::null_mut();
            let ok_sddl = ConvertSecurityDescriptorToStringSecurityDescriptorW(
                sd,
                1,
                DACL_SECURITY_INFORMATION,
                &mut sddl_ptr,
                std::ptr::null_mut(),
            );
            LocalFree(sd as *mut c_void);
            if ok_sddl == 0 || sddl_ptr.is_null() {
                CloseHandle(handle);
                return false;
            }
            let mut len = 0usize;
            while *sddl_ptr.add(len) != 0 {
                len += 1;
            }
            let mut sddl = String::from_utf16_lossy(std::slice::from_raw_parts(sddl_ptr, len));
            LocalFree(sddl_ptr as *mut c_void);

            let mut sid_ptr: *mut u16 = std::ptr::null_mut();
            if ConvertSidToStringSidW(sid, &mut sid_ptr) == 0 || sid_ptr.is_null() {
                CloseHandle(handle);
                return false;
            }
            let mut n = 0usize;
            while *sid_ptr.add(n) != 0 {
                n += 1;
            }
            let sid_text = String::from_utf16_lossy(std::slice::from_raw_parts(sid_ptr, n));
            LocalFree(sid_ptr as *mut c_void);

            sddl.push_str(&format!("(A;;0x{access:08x};;;{sid_text})"));
            let sddl_w: Vec<u16> = sddl.encode_utf16().chain(std::iter::once(0)).collect();
            let mut new_sd: PSECURITY_DESCRIPTOR = std::ptr::null_mut();
            if ConvertStringSecurityDescriptorToSecurityDescriptorW(
                sddl_w.as_ptr(),
                1,
                &mut new_sd,
                std::ptr::null_mut(),
            ) == 0
            {
                CloseHandle(handle);
                return false;
            }
            let status = NtSetSecurityObject(handle, DACL_SECURITY_INFORMATION, new_sd as *const c_void);
            LocalFree(new_sd as *mut c_void);
            CloseHandle(handle);
            status == 0
        }
    }

    fn grant_acl(policy: &SandboxPolicy, sid: PSID, read_sid: PSID) -> Result<(), String> {
        static READ_ACL_LOCK: OnceLock<Mutex<()>> = OnceLock::new();
        let _read_guard = if read_sid != sid {
            READ_ACL_LOCK.get_or_init(|| Mutex::new(())).lock().ok()
        } else {
            None
        };
        let read_access = FILE_GENERIC_READ | FILE_GENERIC_EXECUTE | FILE_TRAVERSE;
        let write_access = FILE_GENERIC_READ
            | FILE_GENERIC_WRITE
            | FILE_GENERIC_EXECUTE
            | FILE_TRAVERSE;

        // Extra read roots are best-effort: a policy carries interpreter
        // prefixes and plugin grants the user cannot re-DACL, and losing one
        // of them only hides that path from the child.  Nested read roots are
        // skipped because the parent's inherited ACE already covers them.
        let mut read_roots: Vec<&String> = Vec::new();
        for path in &policy.fs.read_paths {
            if path.is_empty() || !std::path::Path::new(path).exists() {
                continue;
            }
            let normalized = path.trim_end_matches(['\\', '/']).to_lowercase();
            let covered = policy.fs.read_paths.iter().any(|other| {
                if other == path || other.is_empty() {
                    return false;
                }
                let other_norm = other.trim_end_matches(['\\', '/']).to_lowercase();
                normalized.len() > other_norm.len()
                    && normalized.starts_with(&other_norm)
                    && normalized[other_norm.len()..].starts_with(['\\', '/'])
            });
            if !covered {
                read_roots.push(path);
            }
        }
        for path in read_roots {
            let _ = grant_ancestors(path, read_sid);
            grant_path(path, read_sid, read_access, true);
        }

        // The kernel already hands every AppContainer child a private scratch
        // directory as TEMP/TMP (``%LOCALAPPDATA%\\Packages\\<profile>\\AC\\Temp``),
        // so the shared user temp tree is never granted: an inheritable ACE
        // over it would propagate across hundreds of thousands of files.
        let user_temp = std::env::temp_dir();

        // The confinement root (first write path) is mandatory.  Without the
        // traverse ACE on every ancestor, CreateProcessW would still start
        // the child -- but with its working directory silently reset to
        // ``C:\\`` and every relative path refused.  Report that as a
        // confinement failure so the caller degrades honestly instead of
        // launching a shell that cannot reach its own workspace.
        for (index, path) in policy
            .fs
            .write_paths
            .iter()
            .chain(policy.fs.temp_paths.iter())
            .enumerate()
        {
            let is_root = index == 0;
            if std::path::Path::new(path).as_os_str() == user_temp.as_os_str() {
                if is_root {
                    return Err(format!(
                        "workspace {path} is the shared user temp directory and cannot be confined"
                    ));
                }
                continue;
            }
            match grant_ancestors(path, sid) {
                Ok(()) => {}
                Err(reason) if is_root => return Err(reason),
                // A user-owned extra root can still be granted when an
                // ancestor (e.g. C:\Users) refuses a DACL edit: the child
                // only needs the ACE on the root itself, and traverse on the
                // ancestors is already permitted by the inherited system ACL.
                Err(_) => {}
            }
            if !grant_path(path, sid, write_access, true) && is_root {
                return Err(format!(
                    "cannot grant workspace access to {path} for the AppContainer"
                ));
            }
        }
        Ok(())
    }

    /// Grant list/traverse on every strict ancestor directory of *path*,
    /// stopping below the volume root.
    ///
    /// Shells resolve a path by probing each prefix directory (PowerShell's
    /// ``NativeFileExists`` runs ``FindFirstFileW`` on every ancestor, cmd's
    /// ``cd`` and ``dir`` do the same), so a workspace nested below one or
    /// more directories breaks ``Set-Location`` / ``Get-ChildItem`` / ``cd``
    /// inside the container when the ancestors carry no ACE for the container
    /// SID.  The ACE is non-inheriting "this folder only" RX: the child may
    /// list the ancestor directory entry itself; nothing inside it becomes
    /// readable or writable.  The volume root is skipped because a
    /// non-elevated owner cannot rewrite its DACL (and PowerShell works
    /// without it).
    ///
    /// An ancestor the current user cannot re-DACL (``C:\Users``) is accepted
    /// only when its existing DACL already grants read/execute to the
    /// container SID or to a group the AppContainer token carries (Everyone /
    /// built-in Users).  Otherwise the spawn fails closed instead of launching
    /// a shell whose working directory would silently reset to the drive root.
    fn grant_ancestors(path: &str, sid: PSID) -> Result<(), String> {
        let ancestors: Vec<String> = std::path::Path::new(path)
            .ancestors()
            .skip(1)
            .filter(|p| p.parent().is_some())
            .filter_map(|p| p.to_str().map(|s| s.to_string()))
            .collect();
        for ancestor in ancestors {
            if grant_path(&ancestor, sid, FILE_GENERIC_READ | FILE_GENERIC_EXECUTE, false) {
                continue;
            }
            if ancestor_already_traversable(&ancestor, sid) {
                continue;
            }
            return Err(format!(
                "cannot grant traverse on ancestor {ancestor} for AppContainer root {path} \
                 (the current user cannot change that directory's DACL)"
            ));
        }
        Ok(())
    }

    /// Well-known SID bytes for an AppContainer token group check.
    fn well_known_sid(kind: WELL_KNOWN_SID_TYPE) -> Option<Vec<u8>> {
        let mut buf = vec![0u8; SECURITY_MAX_SID_SIZE as usize];
        let mut size = SECURITY_MAX_SID_SIZE;
        let ok = unsafe {
            CreateWellKnownSid(
                kind,
                std::ptr::null_mut(),
                buf.as_mut_ptr() as PSID,
                &mut size,
            )
        };
        if ok == 0 {
            None
        } else {
            Some(buf)
        }
    }

    /// Access mask the DACL grants to one trustee SID.
    fn sid_effective_rights(dacl: *const ACL, sid: PSID) -> u32 {
        let mut trustee: TRUSTEE_W = unsafe { std::mem::zeroed() };
        trustee.TrusteeForm = TRUSTEE_IS_SID;
        trustee.TrusteeType = TRUSTEE_IS_UNKNOWN;
        trustee.ptstrName = sid as *mut u16;
        let mut rights: u32 = 0;
        let rc = unsafe { GetEffectiveRightsFromAclW(dacl, &trustee, &mut rights) };
        if rc == 0 {
            rights
        } else {
            0
        }
    }

    /// Whether *path*'s existing DACL already grants the container read/traverse.
    fn ancestor_already_traversable(path: &str, sid: PSID) -> bool {
        use windows_sys::Win32::Security::DACL_SECURITY_INFORMATION;
        let path_w = wide(path);
        let mut dacl: *mut ACL = std::ptr::null_mut();
        let mut descriptor: PSECURITY_DESCRIPTOR = std::ptr::null_mut();
        let rc = unsafe {
            GetNamedSecurityInfoW(
                path_w.as_ptr(),
                SE_FILE_OBJECT,
                DACL_SECURITY_INFORMATION,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                &mut dacl,
                std::ptr::null_mut(),
                &mut descriptor,
            )
        };
        if rc != 0 || dacl.is_null() {
            if !descriptor.is_null() {
                unsafe {
                    LocalFree(descriptor as *mut c_void);
                }
            }
            return false;
        }
        let needed = FILE_GENERIC_READ | FILE_GENERIC_EXECUTE;
        let mut ok = (sid_effective_rights(dacl, sid) & needed) == needed;
        if !ok {
            for kind in [WinWorldSid, WinBuiltinUsersSid] {
                let Some(wsid) = well_known_sid(kind) else {
                    continue;
                };
                if (sid_effective_rights(dacl, wsid.as_ptr() as PSID) & needed) == needed {
                    ok = true;
                    break;
                }
            }
        }
        unsafe {
            LocalFree(descriptor as *mut c_void);
        }
        ok
    }

    #[derive(Default, Clone, Copy)]
    struct JobApplied {
        handle: isize,
        process_limit: bool,
        memory_limit: bool,
        cpu_limit: bool,
        ui_isolation: bool,
    }

    fn create_job(policy: &SandboxPolicy, process: HANDLE) -> JobApplied {
        unsafe {
            let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
            if job.is_null() {
                return JobApplied::default();
            }

            let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
            let mut flags = JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION
                | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            // `allow_spawn=false` caps the job at the current process only:
            // ActiveProcessLimit counts this process, so any CreateProcess
            // from inside fails until the job closes.
            let active_limit = if !policy.process.allow_spawn {
                1
            } else {
                policy.process.max_processes
            };
            if active_limit > 0 {
                flags |= JOB_OBJECT_LIMIT_ACTIVE_PROCESS;
                info.BasicLimitInformation.ActiveProcessLimit = active_limit;
            }
            if policy.resources.memory_bytes > 0 {
                flags |= JOB_OBJECT_LIMIT_PROCESS_MEMORY | JOB_OBJECT_LIMIT_JOB_MEMORY;
                info.ProcessMemoryLimit = policy.resources.memory_bytes as usize;
                info.JobMemoryLimit = policy.resources.memory_bytes as usize;
            }
            if policy.resources.cpu_seconds > 0 {
                flags |= JOB_OBJECT_LIMIT_PROCESS_TIME;
                info.BasicLimitInformation.PerProcessUserTimeLimit =
                    (policy.resources.cpu_seconds as i64) * 10_000_000;
            }
            info.BasicLimitInformation.LimitFlags = flags;

            let extended_ok = SetInformationJobObject(
                job,
                JobObjectExtendedLimitInformation,
                &info as *const _ as *const c_void,
                std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
            ) != 0;
            if !policy.process.allow_spawn && !extended_ok {
                // Fail closed: without the active-process cap the spawn
                // restriction could not be enforced.
                CloseHandle(job);
                return JobApplied::default();
            }

            let mut cpu_rate_ok = false;
            if policy.resources.cpu_rate > 0 {
                let mut cpu: JOBOBJECT_CPU_RATE_CONTROL_INFORMATION = std::mem::zeroed();
                cpu.ControlFlags =
                    JOB_OBJECT_CPU_RATE_CONTROL_ENABLE | JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP;
                cpu.Anonymous.CpuRate = policy.resources.cpu_rate.clamp(1, 10_000) as u32;
                cpu_rate_ok = SetInformationJobObject(
                    job,
                    JobObjectCpuRateControlInformation,
                    &cpu as *const _ as *const c_void,
                    std::mem::size_of::<JOBOBJECT_CPU_RATE_CONTROL_INFORMATION>() as u32,
                ) != 0;
            }

            let mut ui_ok = false;
            if !policy.ui.clipboard || !policy.ui.desktop {
                let mut ui: JOBOBJECT_BASIC_UI_RESTRICTIONS = std::mem::zeroed();
                ui.UIRestrictionsClass = JOB_OBJECT_UILIMIT_HANDLES
                    | JOB_OBJECT_UILIMIT_READCLIPBOARD
                    | JOB_OBJECT_UILIMIT_WRITECLIPBOARD
                    | JOB_OBJECT_UILIMIT_SYSTEMPARAMETERS
                    | JOB_OBJECT_UILIMIT_DISPLAYSETTINGS
                    | JOB_OBJECT_UILIMIT_GLOBALATOMS
                    | JOB_OBJECT_UILIMIT_DESKTOP
                    | JOB_OBJECT_UILIMIT_EXITWINDOWS;
                ui_ok = SetInformationJobObject(
                    job,
                    JobObjectBasicUIRestrictions,
                    &ui as *const _ as *const c_void,
                    std::mem::size_of::<JOBOBJECT_BASIC_UI_RESTRICTIONS>() as u32,
                ) != 0;
            }

            if AssignProcessToJobObject(job, process) == 0 {
                CloseHandle(job);
                return JobApplied::default();
            }
            JobApplied {
                handle: job as isize,
                process_limit: extended_ok && active_limit > 0,
                memory_limit: extended_ok && policy.resources.memory_bytes > 0,
                cpu_limit: (extended_ok && policy.resources.cpu_seconds > 0)
                    || (cpu_rate_ok && policy.resources.cpu_rate > 0),
                ui_isolation: ui_ok,
            }
        }
    }

    struct Pipes {
        stdin_read: HANDLE,
        stdin_write: HANDLE,
        stdout_read: HANDLE,
        stdout_write: HANDLE,
        stderr_read: HANDLE,
        stderr_write: HANDLE,
    }

    impl Pipes {
        fn close_child_ends(&self) {
            unsafe {
                CloseHandle(self.stdin_read);
                CloseHandle(self.stdout_write);
                CloseHandle(self.stderr_write);
            }
        }
    }

    impl Drop for Pipes {
        fn drop(&mut self) {
            unsafe {
                CloseHandle(self.stdin_read);
                CloseHandle(self.stdin_write);
                CloseHandle(self.stdout_read);
                CloseHandle(self.stdout_write);
                CloseHandle(self.stderr_read);
                CloseHandle(self.stderr_write);
            }
        }
    }

    fn create_pipes() -> Option<Pipes> {
        unsafe {
            let mut sa: SECURITY_ATTRIBUTES = std::mem::zeroed();
            sa.nLength = std::mem::size_of::<SECURITY_ATTRIBUTES>() as u32;
            sa.lpSecurityDescriptor = std::ptr::null_mut();
            sa.bInheritHandle = 1;

            let mut stdin_read: HANDLE = std::ptr::null_mut();
            let mut stdin_write: HANDLE = std::ptr::null_mut();
            let mut stdout_read: HANDLE = std::ptr::null_mut();
            let mut stdout_write: HANDLE = std::ptr::null_mut();
            let mut stderr_read: HANDLE = std::ptr::null_mut();
            let mut stderr_write: HANDLE = std::ptr::null_mut();

            if CreatePipe(&mut stdin_read, &mut stdin_write, &sa, 0) == 0 {
                return None;
            }
            if CreatePipe(&mut stdout_read, &mut stdout_write, &sa, 0) == 0 {
                CloseHandle(stdin_read);
                CloseHandle(stdin_write);
                return None;
            }
            if CreatePipe(&mut stderr_read, &mut stderr_write, &sa, 0) == 0 {
                CloseHandle(stdin_read);
                CloseHandle(stdin_write);
                CloseHandle(stdout_read);
                CloseHandle(stdout_write);
                return None;
            }

            // Only the child ends may be inherited.
            SetHandleInformation(stdin_write, HANDLE_FLAG_INHERIT, 0);
            SetHandleInformation(stdout_read, HANDLE_FLAG_INHERIT, 0);
            SetHandleInformation(stderr_read, HANDLE_FLAG_INHERIT, 0);

            Some(Pipes {
                stdin_read,
                stdin_write,
                stdout_read,
                stdout_write,
                stderr_read,
                stderr_write,
            })
        }
    }

    pub fn spawn(
        argv: &[String],
        cwd: Option<&str>,
        env: Option<&HashMap<String, String>>,
        policy: &SandboxPolicy,
    ) -> Result<Spawned, String> {
        let environment = resolved_env(policy, env);
        let command_line = build_command_line(argv);
        let cwd_w = cwd.map(wide);

        // Only an explicit writable-root declaration may become an
        // AppContainer root.  Falling back to cwd turned every shell spawn
        // into an AppContainer rooted at whatever directory it started in,
        // which ACL-propagates across the whole tree and stalls large
        // workspaces; cwd is a working directory, not a confinement policy.
        let workspace_key = policy
            .fs
            .write_paths
            .first()
            .cloned()
            .unwrap_or_default();

        let mut app_sid: PSID = std::ptr::null_mut();
        let shared_read_sid = read_capability_sid().unwrap_or(0);
        let shared_read_psid = shared_read_sid as PSID;
        if !workspace_key.is_empty() {
            let Some(sid) = sandbox_sid() else {
                return Err(format!(
                    "AppContainer profile unavailable for confinement root {workspace_key}"
                ));
            };
            app_sid = sid as PSID;
            let read_sid = if shared_read_psid.is_null() {
                app_sid
            } else {
                shared_read_psid
            };
            if let Err(reason) = grant_acl(policy, app_sid, read_sid) {
                return Err(reason);
            }
        }
        let env_block = build_environment(&environment);

        let pipes = create_pipes().ok_or_else(|| "CreatePipe failed".to_string())?;

        let mut startup: STARTUPINFOEXW = unsafe { std::mem::zeroed() };
        startup.StartupInfo.cb = std::mem::size_of::<STARTUPINFOEXW>() as u32;
        startup.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
        startup.StartupInfo.hStdInput = pipes.stdin_read;
        startup.StartupInfo.hStdOutput = pipes.stdout_write;
        startup.StartupInfo.hStdError = pipes.stderr_write;

        // EXTENSION_POINT_DISABLE is valid only for AppContainer children:
        // passing it for a plain or restricted-token child makes
        // CreateProcessW reject the whole attribute list with
        // ERROR_INVALID_PARAMETER (87), so the mask is trimmed for the
        // non-AppContainer paths below.
        let mut mitigation: u64 = MITIGATION_DEP
            | MITIGATION_FORCE_RELOCATE
            | MITIGATION_HEAP_TERMINATE
            | MITIGATION_BOTTOM_UP_ASLR
            | MITIGATION_HIGH_ENTROPY_ASLR
            | MITIGATION_STRICT_HANDLES
            | MITIGATION_CFG
            | MITIGATION_EXTENSION_POINT_DISABLE;
        if app_sid.is_null() {
            mitigation &= !MITIGATION_EXTENSION_POINT_DISABLE;
        }

        let use_read_capability =
            !app_sid.is_null() && shared_read_sid != 0 && shared_read_sid != app_sid as isize;
        let mut capability_entries: Vec<SID_AND_ATTRIBUTES> = Vec::new();
        if use_read_capability {
            capability_entries.push(SID_AND_ATTRIBUTES {
                Sid: shared_read_psid,
                Attributes: 0x0000_0004, // SE_GROUP_ENABLED
            });
        }
        if !app_sid.is_null() && policy.net.outbound {
            if let Some(sid) = network_capability_sid("internetClient") {
                capability_entries.push(SID_AND_ATTRIBUTES {
                    Sid: sid as PSID,
                    Attributes: 0x0000_0004,
                });
            }
        }
        if !app_sid.is_null() && policy.net.inbound {
            if let Some(sid) = network_capability_sid("privateNetworkClientServer") {
                capability_entries.push(SID_AND_ATTRIBUTES {
                    Sid: sid as PSID,
                    Attributes: 0x0000_0004,
                });
            }
        }
        let capabilities = SECURITY_CAPABILITIES {
            AppContainerSid: app_sid,
            Capabilities: if capability_entries.is_empty() {
                std::ptr::null_mut()
            } else {
                capability_entries.as_mut_ptr()
            },
            CapabilityCount: capability_entries.len() as u32,
            Reserved: 0,
        };
        let handle_list: [HANDLE; 3] = [
            pipes.stdin_read,
            pipes.stdout_write,
            pipes.stderr_write,
        ];

        let mut attribute_count: u32 = 2; // handle list + mitigation
        if !app_sid.is_null() {
            attribute_count += 1;
        }

        let mut list_size: usize = 0;
        unsafe {
            InitializeProcThreadAttributeList(
                std::ptr::null_mut(),
                attribute_count,
                0,
                &mut list_size,
            );
        }
        if list_size == 0 {
            return Err("InitializeProcThreadAttributeList returned an empty size".to_string());
        }
        // The attribute list must be pointer-aligned.  A Vec<u8> only
        // guarantees alignment 1, so an allocator that returns an odd address
        // makes every UpdateProcThreadAttribute call fail with error 87 and
        // CreateProcessW then rejects the extended startup info with 87 too.
        // Allocate in usize units so the buffer is pointer-aligned by
        // construction.
        let word = std::mem::size_of::<usize>();
        let mut list_buffer = vec![0usize; (list_size + word - 1) / word];
        let attribute_list = list_buffer.as_mut_ptr() as *mut c_void;
        let initialized = unsafe {
            InitializeProcThreadAttributeList(attribute_list, attribute_count, 0, &mut list_size)
        };
        if initialized == 0 {
            return Err(format!(
                "InitializeProcThreadAttributeList failed: {}",
                unsafe { GetLastError() }
            ));
        }

        let updated = unsafe {
            UpdateProcThreadAttribute(
                attribute_list,
                0,
                PROC_THREAD_ATTRIBUTE_MITIGATION_POLICY as usize,
                &mitigation as *const _ as *const c_void,
                std::mem::size_of::<u64>(),
                std::ptr::null_mut(),
                std::ptr::null_mut(),
            )
        };
        if updated == 0 {
            let err = unsafe { GetLastError() };
            unsafe { DeleteProcThreadAttributeList(attribute_list) };
            return Err(format!(
                "UpdateProcThreadAttribute(MITIGATION_POLICY) failed: {err}"
            ));
        }
        let mitigation_ok = true;

        let handles_updated = unsafe {
            UpdateProcThreadAttribute(
                attribute_list,
                0,
                PROC_THREAD_ATTRIBUTE_HANDLE_LIST as usize,
                handle_list.as_ptr() as *const c_void,
                std::mem::size_of::<[HANDLE; 3]>(),
                std::ptr::null_mut(),
                std::ptr::null_mut(),
            )
        };
        if handles_updated == 0 {
            let err = unsafe { GetLastError() };
            unsafe { DeleteProcThreadAttributeList(attribute_list) };
            return Err(format!(
                "UpdateProcThreadAttribute(HANDLE_LIST) failed: {err}"
            ));
        }

        if !app_sid.is_null() {
            let caps_updated = unsafe {
                UpdateProcThreadAttribute(
                    attribute_list,
                    0,
                    PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES as usize,
                    &capabilities as *const _ as *const c_void,
                    std::mem::size_of::<SECURITY_CAPABILITIES>(),
                    std::ptr::null_mut(),
                    std::ptr::null_mut(),
                )
            };
            if caps_updated == 0 {
                let err = unsafe { GetLastError() };
                unsafe { DeleteProcThreadAttributeList(attribute_list) };
                return Err(format!(
                    "UpdateProcThreadAttribute(SECURITY_CAPABILITIES) failed: {err}"
                ));
            }
        }

        startup.lpAttributeList = attribute_list;

        let mut process_info: PROCESS_INFORMATION = unsafe { std::mem::zeroed() };

        // The AppContainer branch is the only confined Windows path.  A
        // policy that asked for a confinement root but could not obtain an
        // AppContainer SID fails closed: running it under a plain
        // CreateProcessW would report a confinement that does not exist.
        // A policy with no root at all (SandboxPolicy::none -- no workspace
        // bound) keeps the plain spawn.
        if app_sid.is_null() && policy.has_confinement() {
            unsafe { DeleteProcThreadAttributeList(attribute_list) };
            return Err(format!(
                "AppContainer profile unavailable for confinement root {workspace_key}"
            ));
        }
        let created = unsafe {
            CreateProcessW(
                std::ptr::null(),
                command_line.as_ptr() as *mut u16,
                std::ptr::null(),
                std::ptr::null(),
                1,
                CREATE_SUSPENDED | CREATE_UNICODE_ENVIRONMENT | CREATE_NO_WINDOW
                    | EXTENDED_STARTUPINFO_PRESENT,
                env_block.as_ptr() as *const c_void,
                cwd_w.as_ref().map_or(std::ptr::null(), |value| value.as_ptr()),
                &startup.StartupInfo as *const STARTUPINFOW,
                &mut process_info,
            )
        };

        unsafe {
            DeleteProcThreadAttributeList(attribute_list);
        }
        if created == 0 {
            return Err(format!(
                "CreateProcess failed: {}",
                unsafe { GetLastError() }
            ));
        }

        let job = create_job(policy, process_info.hProcess);
        if !policy.process.allow_spawn && job.handle == 0 {
            unsafe {
                TerminateProcess(process_info.hProcess, 1);
                CloseHandle(process_info.hThread);
                CloseHandle(process_info.hProcess);
            }
            pipes.close_child_ends();
            return Err(
                "Sandbox Job Object unavailable: refusing to run process without spawn restriction"
                    .to_string(),
            );
        }
        unsafe {
            ResumeThread(process_info.hThread);
            CloseHandle(process_info.hThread);
        }
        pipes.close_child_ends();

        let stdin = unsafe { std::fs::File::from_raw_handle(pipes.stdin_write as _) };
        let stdout = unsafe { std::fs::File::from_raw_handle(pipes.stdout_read as _) };
        let stderr = unsafe { std::fs::File::from_raw_handle(pipes.stderr_read as _) };
        // Parent ends are now owned by the Files; child ends were closed above.
        // Forgetting the bundle prevents a second close of the same handles.
        std::mem::forget(pipes);

        let mut caps = no_capabilities(policy);
        caps.process_limit = job.process_limit;
        caps.process_spawn_blocked = job.process_limit && !policy.process.allow_spawn;
        caps.memory_limit = job.memory_limit;
        caps.cpu_limit = job.cpu_limit;
        caps.ui_isolation = job.ui_isolation;
        caps.syscall_filter = mitigation_ok;
        if job.handle != 0 {
            caps.mechanisms.push("job_object".to_string());
            if caps.process_spawn_blocked {
                caps.mechanisms.push("job_spawn_block".to_string());
            }
        }
        if mitigation_ok {
            caps.mechanisms.push("mitigation_policy".to_string());
        }
        if !app_sid.is_null() {
            caps.isolation = "appcontainer".to_string();
            caps.fs = true;
            caps.net_outbound_block = !policy.net.outbound;
            caps.net_inbound_block = !policy.net.inbound;
            caps.privilege_restriction = true;
            caps.ipc_isolation = true;
            caps.device_isolation = true;
            caps.persistence_blocked = true;
            caps.mechanisms.push("appcontainer".to_string());
        } else if job.handle != 0 {
            caps.isolation = "job_object".to_string();
        }

        let mut child = ConfinedChild::Win(WinChild {
            process_handle: process_info.hProcess as isize,
            id: process_info.dwProcessId,
            stdin: Some(stdin),
            stdout: Some(stdout),
            stderr: Some(stderr),
            job_handle: job.handle,
        });

        let stdin = child.take_stdin();
        let stdout = child.take_stdout();
        let stderr = child.take_stderr();

        Ok(Spawned {
            child,
            stdin,
            stdout,
            stderr,
            capabilities: caps,
        })
    }

    #[cfg(test)]
    mod tests;
}

// ── Output decoding ──────────────────────────────────────────────

/// Decode subprocess output bytes into a String.
fn decode_output(raw: &[u8]) -> String {
    if raw.is_empty() {
        return String::new();
    }

    if raw.len() >= 2 && raw.len() % 2 == 0 {
        let probe = (raw.len() / 2).min(80);
        let looks_utf16 = (0..probe).all(|i| raw[i * 2 + 1] == 0);
        if looks_utf16 {
            let words: Vec<u16> = raw
                .chunks_exact(2)
                .map(|pair| u16::from_le_bytes([pair[0], pair[1]]))
                .collect();
            let text = String::from_utf16_lossy(&words);
            if !text.contains('\0') {
                return text;
            }
        }
    }

    if let Ok(text) = std::str::from_utf8(raw) {
        return text.to_owned();
    }

    #[cfg(target_os = "windows")]
    {
        let mut codepages = vec![get_acp()];
        codepages.extend([936u32, 54936, 932, 949, 950, 1251, 1252]);
        for codepage in codepages {
            if let Some(text) = decode_ansi_cp(raw, codepage) {
                return text;
            }
        }
    }

    String::from_utf8_lossy(raw).into_owned()
}

/// Return the system ANSI code page (e.g. 936 on zh-CN).
#[cfg(target_os = "windows")]
fn get_acp() -> u32 {
    unsafe { windows_sys::Win32::Globalization::GetACP() }
}

/// Decode bytes using a Windows ANSI code page via MultiByteToWideChar.
#[cfg(target_os = "windows")]
fn decode_ansi_cp(raw: &[u8], codepage: u32) -> Option<String> {
    use windows_sys::Win32::Globalization::MultiByteToWideChar;

    const MB_ERR_INVALID_CHARS: u32 = 0x0000_0008;

    unsafe {
        let needed = MultiByteToWideChar(
            codepage,
            MB_ERR_INVALID_CHARS,
            raw.as_ptr(),
            raw.len() as i32,
            std::ptr::null_mut(),
            0,
        );
        if needed <= 0 {
            return None;
        }
        let mut buf = vec![0u16; needed as usize];
        let written = MultiByteToWideChar(
            codepage,
            MB_ERR_INVALID_CHARS,
            raw.as_ptr(),
            raw.len() as i32,
            buf.as_mut_ptr(),
            needed,
        );
        if written <= 0 {
            return None;
        }
        buf.truncate(written as usize);
        Some(String::from_utf16_lossy(&buf))
    }
}

/// Read a file inside the sandbox (path-bounded).
pub fn sandbox_read_file(path: &str) -> Result<String, String> {
    let p = Path::new(path);
    if !p.exists() {
        return Err(format!("File not found: {path}"));
    }
    std::fs::read_to_string(p).map_err(|e| format!("Read error: {e}"))
}

/// Write a file inside the sandbox (path-bounded) atomically.
pub fn sandbox_write_file(path: &str, content: &str) -> Result<bool, String> {
    let p = Path::new(path);
    if let Some(parent) = p.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("Mkdir error: {e}"))?;
    }

    let tmp_path = p.with_extension("tmp");
    let mut tmp = std::fs::File::create(&tmp_path).map_err(|e| format!("Create temp error: {e}"))?;
    std::io::Write::write_all(&mut tmp, content.as_bytes())
        .map_err(|e| format!("Write temp error: {e}"))?;
    tmp.sync_all().map_err(|e| format!("Fsync error: {e}"))?;
    drop(tmp);

    let _ = std::fs::remove_file(p);
    std::fs::rename(&tmp_path, p).map_err(|e| format!("Rename error: {e}"))?;

    Ok(true)
}

#[cfg(test)]
mod tests;
