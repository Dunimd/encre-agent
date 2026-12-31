# Native — Encre Agent Core (Rust + PyO3)

Cargo workspace at `native/` with two members:

| Crate | Directory | Package name | Output |
|---|---|---|---|
| Encre Agent Core | `native/crates/encre-core/` | `encre` | Rust library (`rlib`) |
| PyO3 bindings | `native/crates/encre-py/` | `encre-py` | `cdylib` with lib name **`_native`** |

Gotcha: the core crate's *package* name is `encre`, not `encre-core`. Use
`-p encre` / `-p encre-py`. The binding crate is `encre-py` but its shared library is
`_native`, which is what Python imports.

## `encre-core` modules

Source root: `native/crates/encre-core/src/`; all modules are re-exported from
`lib.rs`.

| File | Responsibility | Main exported symbols |
|---|---|---|
| `lib.rs` | Module declarations + re-exports | `pub use` of every function below |
| `logging.rs` | Unified native logging facade | `Level`, `LogRecord`, `set_log_sink`, `set_log_level`, `log_*!` macros |
| `bash_safety.rs` | Shell command risk analysis | `analyze_bash_command`, `LEVEL_SAFE/LOW/MEDIUM/HIGH` |
| `crypto_kernel.rs` | HKDF helpers for secrets | `hkdf_sha256_extract`, `hkdf_sha256_expand` |
| `diff.rs` | Unified diff apply/compute | `compute_diff`, `apply_diff` |
| `embedding.rs` | Text similarity | `cosine_similarity`, `text_similarity` |
| `fs.rs` | Fast file I/O | `read_file`, `write_file` |
| `landlock.rs` | Linux Landlock primitives behind the unified policy | `LandlockPlan`, `landlock_apply_policy`, `landlock_available`, `landlock_abi_version` |
| `ledger.rs` | Event ledger scanning | `scan_lines` |
| `lsp_proto.rs` | LSP framing/types | `parse_lsp_message`, `parse_diagnostics`, `build_lsp_request`, `build_lsp_message`, `LspPosition`, `LspRange`, `LspDiagnostic`, `LspMessage` |
| `memmath.rs` | BM25 / TF-IDF math for memory retrieval | `tokenize`, `build_idf`, `tf_idf_vectorize`, `sparse_cosine_similarity`, `jaccard_similarity`, `df_add`, `df_remove`, `info_density`, `token_coverage` |
| `path_guard.rs` | Workspace/session path validation | `resolve_workspace`, `resolve_session_files`, `resolve_lenient`, `is_under`, `PathVerdict` |
| `permission.rs` | Permission engine (largest module) | `PermissionDecision`, `PolicyValue`, `PolicySource`, `LearnedPolicy`, `check_mode`, `set_policies`, `record_decision`, plugin policy/resource APIs |
| `plugin_sandbox.rs` | Plugin process limits + shared credential predicate | `is_sensitive_env_key`, `plugin_sandbox_prepare_env`, `plugin_sandbox_resolve_limits`, `ResolvedLimits` |
| `sandbox.rs` | Unified three-platform confinement | `SandboxPolicy`, `SandboxCapabilities`, `sandbox_capabilities`, `appcontainer_available`, `sandbox_execute`, `SandboxSession` |
| `search.rs` | Code search primitives | `search_codebase`, `grep`, `glob`, `SearchResult` |
| `seccomp.rs` | Linux dangerous-syscall deny-list | `SeccompPlan`, `build_plan`, `apply` |
| `shell.rs` | Shell execution | `execute_shell`, `ShellResult` |
| `simd_search.rs` | SIMD byte search (feature `simd`) | `contains`, `find_all`, `memmem`, `simd_contains`, `simd_find_all` |
| `token_batch.rs` | Batch token accounting | `strip_binary_payloads`, `count_message_tokens` |
| `tokenizer.rs` | Token counting | `count_tokens` |
| `ratelimit.rs` | Sliding-window tool-call rate limiter | `check`, `reset`, `active_tools`, `try_acquire_slot`, `release_slot`, `backoff` |
| `ssrf.rs` | SSRF egress guard for outbound URLs | `check_url`, `resolve_host`, `is_blocked_ip`, `SsrfVerdict`, `clear_dns_cache` |
| `tool_ledger.rs` | Tool execution ledger + result budget planner | `tool_ledger_record`, `tool_ledger_query`, `tool_ledger_snapshot`, `tool_budget_plan` |

Cargo profile: edition 2021; features `default = []`, `simd` (opt-in `wide`).
The unused `landlock` feature was removed.

## `encre-py` Python surface

`native/crates/encre-py/src/lib.rs` exposes **100** `#[pyfunction]`s. Grouped:

| Group | Examples |
|---|---|
| Files / search | `read_file`, `write_file`, `search_codebase`, `grep`, `glob` |
| Diff | `compute_diff`, `apply_diff` |
| Tokens | `count_tokens`, `count_message_tokens`, `strip_binary_payloads` |
| Sandbox | `sandbox_execute`, `sandbox_read_file`, `sandbox_write_file`, `sandbox_capabilities`, `appcontainer_available`, `execute_shell` |
| Sandbox session | `SandboxSession.spawn`, `SandboxSession.spawn_confined`, `SandboxSession.capabilities`, `SandboxSession.isolation_level` |
| Permission | `permission_check`, `permission_check_mode`, `permission_set_policies`, `permission_record_decision`, `permission_check_dangerous`, `permission_check_immune`, `permission_capability_policy`, `permission_add_plugin_policy`, `permission_plugin_vote`, `permission_set_plugin_resources`, `permission_register_plugin_tool`, `permission_set_plugin_ui`, `permission_remove_plugin_ui` |
| Plugin sandbox | `plugin_sandbox_prepare_env`, `plugin_sandbox_resolve_limits` |
| Paths | `resolve_workspace`, `resolve_session_files`, `path_guard_validate` |
| Bash safety | `bash_analyze_command` |
| Similarity | `cosine_similarity`, `text_similarity`, `memmath_*` |
| SIMD | `simd_contains`, `simd_find_all`, `simd_memmem` |
| LSP | `parse_lsp_message`, `parse_diagnostics`, `build_lsp_request`, `build_content_length_header` |
| Ledger | `ledger_scan_events` |
| Secrets | `ea_build_secret` |
| Logging bridge | `set_log_sink`, `set_log_level` |

Build config: `pyo3 0.24` with `extension-module` + `abi3-py39`; `build.py` sets
`PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1` for Python 3.14.

## Python bridge

- `harness/encre/native_api.py` — the sole native seam: imports `encre._native`; on failure
  returns stubs. `_reexport` maps Rust functions into the `encre.native_api` namespace, and
  its `__all__` lists the exported names. The top-level `native_*` aliases in `encre`
  resolve to this module as well.
- `harness/encre/_native.pyi` — type stubs for the compiled module.
- Compiled artifact lives at `harness/encre/_native.pyd` (Windows) or `_native.so`.
  It is owned by the **harness** distribution; never copy it into `core/encre_agent/`.

## Native gotchas

- No hot reload: rebuild Rust before Python can see changes.
- `build.py` and `desktop/build.js` both copy the compiled artifact into
  `harness/encre/` and delete stray copies under `core/encre_agent/`.
- `cargo test -p encre --lib` only; plain `cargo test` runs broken doc-tests.
