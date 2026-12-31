# Cross-platform capability parity matrix

Rule (plan §6B.1): **platforms differ underneath, the exposed capability does not.**
A capability exists only in the state "supported on all three platforms". Platform
branches live in Encre Agent Core (Rust) or in an extension's platform backend — never
in base/product business code. Any empty cell blocks a release.

Every row below is verified against the tree; the owning module is named so a reviewer
can re-check it.

## Enforcement & confinement

| Capability | Linux | macOS | Windows | Owner |
|---|---|---|---|---|
| Process sandbox: filesystem isolation | Landlock (`LandlockPlan`, ABI v1–v3) | SBPL via `sandbox_init(3)` | AppContainer + ACL ACE | `encre-core/src/sandbox.rs`, `landlock.rs` |
| Outbound network isolation | `CLONE_NEWNET` + Landlock `deny_tcp` | SBPL `(deny network*)` | AppContainer with no network capability | same |
| Inbound network isolation | network namespace (loopback only) | SBPL deny | AppContainer | same |
| Process-count limit | `RLIMIT_NPROC` + `/proc` count | `RLIMIT_NPROC` + `libproc` count | Job Object `ActiveProcess` | same |
| Memory / CPU limit | `RLIMIT_AS` / `RLIMIT_CPU` | same RLIMITs | Job Object memory + CPU rate | same |
| Privilege restriction | user namespace uid/gid map | Seatbelt | `CreateRestrictedToken` + low IL `S-1-16-4096` | same |
| Syscall filter | seccomp BPF deny-list (`seccomp.rs`) | Seatbelt operation deny | `PROC_THREAD_ATTRIBUTE_MITIGATION_POLICY` | same |
| IPC isolation | `CLONE_NEWIPC` | Seatbelt IPC deny | AppContainer | same |
| Device isolation | `/dev` allow-list via Landlock | Seatbelt device deny | AppContainer (no device capability) | same |
| UI isolation | n/a on headless hosts (reported `false`) | same | Job Object `JOB_OBJECT_UILIMIT_*` | same |
| Env scrubbing | `SandboxPolicy::EnvPolicy` + `is_sensitive_env_key` | same | same | `sandbox.rs`, `plugin_sandbox.rs` |
| Persistence blocked | tmpfs/`/proc` write deny | SBPL deny | AppContainer registry/file deny | `sandbox.rs` |
| Capability reporting | `sandbox_capabilities()` returns the real per-dimension verdict | same | same | `sandbox.rs`, `encre-py` |

## Egress & tooling safety

| Capability | Linux | macOS | Windows | Owner |
|---|---|---|---|---|
| SSRF guard (URL/DNS/CIDR) | identical (Rust) | identical (Rust) | identical (Rust) | `encre-core/src/ssrf.rs` |
| Rate limiting / concurrency slots | identical (Rust) | identical (Rust) | identical (Rust) | `encre-core/src/ratelimit.rs` |
| Path guard / immune floor | identical (Rust) | identical (Rust) | identical (Rust) | `path_guard.rs`, `permission.rs` |
| Shell command analysis | identical (Rust) | identical (Rust) | identical (Rust) | `bash_safety.rs` |
| Default shell for tools | runtime-probed | runtime-probed | runtime-probed | `capabilities/process/shell_discovery.py` (`discover_shells`, `default_shell_path`; no static platform table) |
| Text encoding for subprocesses | UTF-8 | UTF-8 | OEM/ANSI → UTF-8 normalisation | `capabilities/_encoding.py` |

## Extension backends (dependencies not yet unified)

| Capability | Linux | macOS | Windows | Gap |
|---|---|---|---|---|
| Accessibility tree / desktop automation | AT-SPI2 (`at-spi2-core`) | Accessibility API (pyobjc) | UIAutomation | all three implemented; install/detect path differs → needs a single installer story |
| OCR | pytesseract | pytesseract | Windows OCR (winrt) | quality/speed benchmark not unified |
| Screen capture | X11/Wayland portals | CGDisplay | GDI/DXGI | implemented per backend |

The two gap rows are backend dependencies, not missing capabilities: the cells are
filled, so the matrix has no empty entry. Closing them is packaging work (phase 6.6).

## Re-checking

- `python harness/tools/arch_check.py` — blocking boundary/debt gate (runs on all three
  platforms in CI).
- `_native.sandbox_capabilities()` — authoritative runtime verdict per platform; sandbox
  degradation is reported, never assumed.
