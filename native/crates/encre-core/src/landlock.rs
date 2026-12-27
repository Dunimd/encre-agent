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

//! Linux Landlock LSM primitives behind the unified sandbox policy.
//!
//! There is exactly one entry point: [`landlock_apply_policy`].  The caller
//! (``sandbox.rs``) builds a [`LandlockPlan`] in the **parent** process — all
//! path strings become ``CString`` values there, so the child's ``pre_exec``
//! hook only issues syscalls and never allocates.
//!
//! The plan carries the whole filesystem and network policy:
//!
//! * read-only roots (system runtime directories and explicit read paths),
//! * read-write roots (workspace, temp, plugin state),
//! * executable roots,
//! * whether TCP bind/connect must be denied (Landlock ABI v2+).
//!
//! A single plan-driven profile serves both the workspace and plugin
//! sandboxes: the policy lives entirely in the plan, with no separate code
//! path per profile.

#[cfg(target_os = "linux")]
mod linux_impl {
    use std::ffi::CString;
    use std::os::raw::c_int;

    // Landlock syscall numbers (stable since Linux 5.13).
    #[cfg(any(target_arch = "x86_64", target_arch = "aarch64"))]
    const SYS_LANDLOCK_CREATE_RULESET: libc::c_long = 444;
    #[cfg(any(target_arch = "x86_64", target_arch = "aarch64"))]
    const SYS_LANDLOCK_ADD_RULE: libc::c_long = 445;
    #[cfg(any(target_arch = "x86_64", target_arch = "aarch64"))]
    const SYS_LANDLOCK_RESTRICT_SELF: libc::c_long = 446;

    // Landlock ABI versions (each level gates additional features).
    const LANDLOCK_ABI_V1: u64 = 1;
    const LANDLOCK_ABI_V2: u64 = 2;
    const LANDLOCK_ABI_V3: u64 = 3;

    /// Filesystem access rights bitmask (merged from ``linux/landlock.h``).
    #[allow(dead_code)]
    mod fs_access {
        pub const EXECUTE: u64 = 1 << 0;
        pub const WRITE_FILE: u64 = 1 << 1;
        pub const READ_FILE: u64 = 1 << 2;
        pub const READ_DIR: u64 = 1 << 3;
        pub const REMOVE_DIR: u64 = 1 << 4;
        pub const REMOVE_FILE: u64 = 1 << 5;
        pub const MAKE_CHAR: u64 = 1 << 6;
        pub const MAKE_DIR: u64 = 1 << 7;
        pub const MAKE_REG: u64 = 1 << 8;
        pub const MAKE_SOCK: u64 = 1 << 9;
        pub const MAKE_FIFO: u64 = 1 << 10;
        pub const MAKE_BLOCK: u64 = 1 << 11;
        pub const MAKE_SYM: u64 = 1 << 12;
        // ABI v2 / v3 additions.
        pub const REFER: u64 = 1 << 13;
        pub const TRUNCATE: u64 = 1 << 14;
    }

    /// Network access rights bitmask (ABI v2+).
    #[allow(dead_code)]
    mod net_access {
        pub const BIND_TCP: u64 = 1 << 0;
        pub const CONNECT_TCP: u64 = 1 << 1;
    }

    const LANDLOCK_RULE_PATH_BENEATH: u64 = 1;

    // --- Landlock C struct layouts (must match kernel UAPI) ---

    #[repr(C)]
    struct RulesetAttrV1 {
        handled_access_fs: u64,
    }

    #[repr(C)]
    struct RulesetAttrV2 {
        handled_access_fs: u64,
        handled_access_net: u64,
    }

    #[repr(C)]
    struct LandlockPathBeneathAttr {
        allowed_access: u64,
        parent_fd: i32,
    }

    /// System runtime paths granted read-only to every confined child.
    ///
    /// Missing paths are skipped so a minimal container image still gets the
    /// remaining rules.
    pub const SYSTEM_READ_DIRS: &[&str] = &[
        "/usr",
        "/lib",
        "/lib64",
        "/bin",
        "/sbin",
        "/etc",
        "/proc",
        "/sys",
        "/dev/null",
        "/dev/zero",
        "/dev/urandom",
    ];

    /// Fully resolved Landlock rules, built in the parent before ``fork``.
    #[derive(Debug, Clone, Default)]
    pub struct LandlockPlan {
        /// Read-only roots.
        pub read: Vec<CString>,
        /// Read-write roots.
        pub write: Vec<CString>,
        /// Additional executable roots (read-only + execute).
        pub exec: Vec<CString>,
        /// Deny TCP bind/connect when Landlock ABI v2+ is available.
        pub deny_tcp: bool,
        /// Cached kernel ABI version at plan build time.
        pub abi: u64,
    }

    /// What actually took effect, reported back to the policy engine.
    #[derive(Debug, Clone, Copy, Default)]
    pub struct LandlockApplied {
        /// Filesystem rules were installed.
        pub fs: bool,
        /// TCP denials were installed (ABI v2+).
        pub net: bool,
    }

    impl LandlockPlan {
        /// Build a plan from resolved path strings.
        ///
        /// Paths are canonicalised to ``CString`` here (in the parent), and
        /// every entry that does not exist is dropped so ``add_rule`` never
        /// fails on a platform without one of the standard directories.
        pub fn new(
            read: &[String],
            write: &[String],
            exec: &[String],
            readonly_system: bool,
            deny_tcp: bool,
        ) -> Self {
            let mut plan = Self {
                read: Vec::new(),
                write: Vec::new(),
                exec: Vec::new(),
                deny_tcp,
                abi: landlock_abi_version(),
            };

            if readonly_system {
                for path in SYSTEM_READ_DIRS {
                    push_existing(&mut plan.read, path);
                }
            }
            for path in read {
                push_existing(&mut plan.read, path);
            }
            for path in write {
                push_existing(&mut plan.write, path);
            }
            for path in exec {
                push_existing(&mut plan.exec, path);
            }
            plan
        }

        /// Whether the plan asks Landlock for nothing at all.
        pub fn is_empty(&self) -> bool {
            self.read.is_empty()
                && self.write.is_empty()
                && self.exec.is_empty()
                && !self.deny_tcp
        }
    }

    fn push_existing(out: &mut Vec<CString>, path: &str) {
        if path.is_empty() || !std::path::Path::new(path).exists() {
            return;
        }
        if let Ok(c) = CString::new(path) {
            if !out.iter().any(|existing| existing == &c) {
                out.push(c);
            }
        }
    }

    // --- FFI: raw landlock syscalls and prctl ---

    // Raw libc `prctl` wrapper (used to set `NO_NEW_PRIVS`).
    extern "C" {
        fn prctl(option: c_int, ...) -> c_int;
    }

    const PR_SET_NO_NEW_PRIVS: c_int = 38;

    /// Return the highest Landlock ABI version supported by this kernel.
    ///
    /// # Returns
    ///
    /// The ABI version (1, 2, 3, ...) on success, or `0` when Landlock is not
    /// available.
    pub fn landlock_abi_version() -> u64 {
        let flags = 1usize << 2; // LANDLOCK_CREATE_RULESET_VERSION
        let ret = unsafe {
            libc::syscall(
                SYS_LANDLOCK_CREATE_RULESET,
                std::ptr::null::<RulesetAttrV1>() as usize,
                0usize,
                flags,
            )
        };
        if ret < 0 {
            0
        } else {
            ret as u64
        }
    }

    /// Whether Landlock is available on the running kernel (ABI >= 1).
    pub fn landlock_available() -> bool {
        landlock_abi_version() >= LANDLOCK_ABI_V1
    }

    fn ensure_no_new_privs() -> Result<(), String> {
        let ret = unsafe { prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) };
        if ret != 0 {
            return Err(format!(
                "Failed to set NO_NEW_PRIVS: errno {}",
                std::io::Error::last_os_error().raw_os_error().unwrap_or(-1)
            ));
        }
        Ok(())
    }

    fn create_ruleset(handled_fs: u64, handled_net: u64, abi: u64) -> Result<i32, String> {
        let ret = if abi >= LANDLOCK_ABI_V2 {
            let attr = RulesetAttrV2 {
                handled_access_fs: handled_fs,
                handled_access_net: handled_net,
            };
            unsafe {
                libc::syscall(
                    SYS_LANDLOCK_CREATE_RULESET,
                    &attr as *const RulesetAttrV2 as usize,
                    std::mem::size_of::<RulesetAttrV2>(),
                    0usize,
                )
            }
        } else {
            let attr = RulesetAttrV1 {
                handled_access_fs: handled_fs,
            };
            unsafe {
                libc::syscall(
                    SYS_LANDLOCK_CREATE_RULESET,
                    &attr as *const RulesetAttrV1 as usize,
                    std::mem::size_of::<RulesetAttrV1>(),
                    0usize,
                )
            }
        };

        if ret < 0 {
            return Err(format!(
                "landlock_create_ruleset failed: errno {}",
                -ret as i32
            ));
        }
        Ok(ret as i32)
    }

    fn add_path_beneath_rule(
        ruleset_fd: i32,
        path: &std::ffi::CStr,
        allowed_access: u64,
    ) -> Result<(), String> {
        // O_PATH gives a handle without read permission, exactly what Landlock
        // needs to identify the subtree root.
        let fd = unsafe {
            libc::open(
                path.as_ptr(),
                libc::O_PATH | libc::O_CLOEXEC,
            )
        };
        if fd < 0 {
            return Err(format!(
                "Failed to open '{}': errno {}",
                path.to_string_lossy(),
                std::io::Error::last_os_error().raw_os_error().unwrap_or(-1)
            ));
        }

        let attr = LandlockPathBeneathAttr {
            allowed_access,
            parent_fd: fd,
        };
        let ret = unsafe {
            libc::syscall(
                SYS_LANDLOCK_ADD_RULE,
                ruleset_fd as usize,
                LANDLOCK_RULE_PATH_BENEATH as usize,
                &attr as *const LandlockPathBeneathAttr as usize,
                0usize,
            )
        };
        unsafe {
            libc::close(fd);
        }

        if ret != 0 {
            return Err(format!(
                "landlock_add_rule failed for '{}': errno {}",
                path.to_string_lossy(),
                std::io::Error::last_os_error().raw_os_error().unwrap_or(-1)
            ));
        }
        Ok(())
    }

    fn enforce_ruleset(ruleset_fd: i32) -> Result<(), String> {
        let ret = unsafe {
            libc::syscall(
                SYS_LANDLOCK_RESTRICT_SELF,
                ruleset_fd as usize,
                0usize,
            )
        };
        unsafe {
            libc::close(ruleset_fd);
        }
        if ret != 0 {
            return Err(format!(
                "landlock_restrict_self failed: errno {}",
                std::io::Error::last_os_error().raw_os_error().unwrap_or(-1)
            ));
        }
        Ok(())
    }

    /// Apply *plan* to the calling thread and make the ruleset immutable.
    ///
    /// This is called from the child's ``pre_exec`` hook: it performs no heap
    /// allocation, only syscalls over the pre-built ``CString`` roots.
    pub fn landlock_apply_policy(plan: &LandlockPlan) -> Result<LandlockApplied, String> {
        if !landlock_available() {
            return Err("Landlock is not available on this kernel (requires 5.13+)".into());
        }
        if plan.is_empty() {
            return Ok(LandlockApplied::default());
        }
        ensure_no_new_privs()?;

        let read_access = fs_access::READ_FILE | fs_access::READ_DIR | fs_access::EXECUTE;
        let mut write_access = read_access
            | fs_access::WRITE_FILE
            | fs_access::MAKE_REG
            | fs_access::MAKE_DIR
            | fs_access::REMOVE_FILE
            | fs_access::REMOVE_DIR;
        if plan.abi >= LANDLOCK_ABI_V2 {
            write_access |= fs_access::REFER;
        }
        if plan.abi >= LANDLOCK_ABI_V3 {
            write_access |= fs_access::TRUNCATE;
        }
        let exec_access = read_access;

        let net_handled = if plan.deny_tcp && plan.abi >= LANDLOCK_ABI_V2 {
            net_access::BIND_TCP | net_access::CONNECT_TCP
        } else {
            0
        };

        let ruleset_fd = create_ruleset(write_access, net_handled, plan.abi)?;
        for path in &plan.read {
            add_path_beneath_rule(ruleset_fd, path, read_access)?;
        }
        for path in &plan.write {
            add_path_beneath_rule(ruleset_fd, path, write_access)?;
        }
        for path in &plan.exec {
            add_path_beneath_rule(ruleset_fd, path, exec_access)?;
        }
        enforce_ruleset(ruleset_fd)?;

        Ok(LandlockApplied {
            fs: true,
            net: net_handled != 0,
        })
    }
}

#[cfg(not(target_os = "linux"))]
mod linux_impl {
    /// Landlock is Linux-only; other targets always report `0`.
    pub fn landlock_abi_version() -> u64 {
        0
    }

    /// Landlock is Linux-only; other targets always report unavailable.
    pub fn landlock_available() -> bool {
        false
    }
}

#[cfg(target_os = "linux")]
pub use linux_impl::{
    landlock_abi_version, landlock_apply_policy, landlock_available, LandlockApplied,
    LandlockPlan,
};

#[cfg(not(target_os = "linux"))]
pub use linux_impl::{landlock_abi_version, landlock_available};
