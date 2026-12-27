# `native/crates/encre-py/src/lib.rs`

| Field | Value |
|---|---|
| Size | 1525 lines |
| Source | [lib.rs](../../../native/crates/encre-py/src/lib.rs) |

## EXPOSED — Python bindings (`#[pyfunction]`)

| Name | Signature |
|---|---|
| `ea_build_secret` | `fn ea_build_secret() -> Option<String>` |
| `search_codebase` | `fn search_codebase(py: Python, query: &str, path: Option<&str>) -> PyResult<Vec<PyObject>>` |
| `read_file` | `fn read_file(path: &str, offset: usize, limit: usize) -> PyResult<String>` |
| `write_file` | `fn write_file(path: &str, content: &str) -> PyResult<bool>` |
| `grep` | `fn grep(` |
| `glob` | `fn glob(pattern: &str, path: Option<&str>) -> PyResult<Vec<String>>` |
| `count_tokens` | `fn count_tokens(text: &str) -> usize` |
| `compute_diff` | `fn compute_diff(old: &str, new: &str) -> String` |
| `diff_ops` | `fn diff_ops(old: &str, new: &str) -> Vec<(String, usize, usize, usize, usize)>` |
| `unified_diff` | `fn unified_diff(old: &str, new: &str, name_old: &str, name_new: &str, context: usize) -> String` |
| `apply_diff` | `fn apply_diff(content: &str, diff_str: &str) -> PyResult<String>` |
| `sandbox_execute` | `fn sandbox_execute(` |
| `sandbox_read_file` | `fn sandbox_read_file(path: &str) -> PyResult<String>` |
| `sandbox_write_file` | `fn sandbox_write_file(path: &str, content: &str) -> PyResult<bool>` |
| `execute_shell` | `fn execute_shell(py: Python, command: &str, cwd: Option<&str>, timeout: Option<u64>) -> PyResult<PyObject>` |
| `cosine_similarity` | `fn cosine_similarity(a: Vec<f32>, b: Vec<f32>) -> f32` |
| `text_similarity` | `fn text_similarity(a: &str, b: &str) -> f32` |
| `simd_contains` | `fn simd_contains(haystack: &str, needle: &str) -> bool` |
| `simd_find_all` | `fn simd_find_all(haystack: &str, needle: &str) -> Vec<usize>` |
| `simd_memmem` | `fn simd_memmem(haystack: Vec<u8>, needle: Vec<u8>) -> Option<usize>` |
| `sandbox_capabilities` | `fn sandbox_capabilities(py: Python) -> PyResult<PyObject>` — per-dimension capability dict |
| `appcontainer_available` | `fn appcontainer_available() -> bool` |
| `ssrf_check_url` | `fn ssrf_check_url(url, allow_hostnames, allow_suffixes, allow_v4, allow_v6) -> (bool, String, String)` |
| `ssrf_check_host` | `fn ssrf_check_host(host, allow_hostnames, allow_suffixes, allow_v4, allow_v6) -> (bool, String)` |
| `ssrf_is_blocked_ip` | `fn ssrf_is_blocked_ip(ip, allow_v4, allow_v6) -> bool` |
| `ssrf_resolve_hostname` | `fn ssrf_resolve_hostname(host: &str) -> Vec<String>` |
| `ssrf_clear_dns_cache` | `fn ssrf_clear_dns_cache()` |
| `ssrf_blocked_ranges` | `fn ssrf_blocked_ranges(py: Python) -> PyResult<PyObject>` — `{v4, v6, suffixes}` |
| `rate_limit_check` | `fn rate_limit_check(scope, tool, per_minute: u32, per_hour: u32, per_day: u32) -> (bool, f64, i64)` |
| `rate_limit_reset` | `fn rate_limit_reset(scope: &str)` |
| `rate_limit_active_tools` | `fn rate_limit_active_tools(scope: &str) -> Vec<String>` |
| `rate_limit_try_slot` | `fn rate_limit_try_slot(scope: &str, max_concurrent: u32) -> bool` |
| `rate_limit_release_slot` | `fn rate_limit_release_slot(scope: &str)` |
| `rate_limit_backoff` | `fn rate_limit_backoff(attempts: u32) -> f64` |
| `parse_lsp_message` | `fn parse_lsp_message(raw: &str) -> PyResult<String>` |
| `parse_diagnostics` | `fn parse_diagnostics(py: Python, raw: &str) -> PyResult<Vec<PyObject>>` |
| `build_lsp_request` | `fn build_lsp_request(id: u64, method: &str, params: &str) -> PyResult<String>` |
| `build_content_length_header` | `fn build_content_length_header(content: &str) -> String` |
| `permission_check` | `fn permission_check(py: Python, tool_name: &str, args: &str) -> PyResult<PyObject>` |
| `permission_check_mode` | `fn permission_check_mode(py: Python, tool_name: &str, args: &str, mode: &str) -> PyResult<PyObject>` |
| `permission_set_policies` | `fn permission_set_policies(policies_json: &str) -> PyResult<()>` |
| `permission_get_policies` | `fn permission_get_policies() -> PyResult<String>` |
| `permission_set_learned_policies` | `fn permission_set_learned_policies(policies_json: &str) -> PyResult<()>` |
| `permission_get_learned_policies` | `fn permission_get_learned_policies() -> PyResult<String>` |
| `permission_record_decision` | `fn permission_record_decision(tool_name: &str, policy: &str) -> PyResult<()>` |
| `permission_set_mode` | `fn permission_set_mode(mode: &str) -> PyResult<()>` |
| `permission_set_dangerous_patterns` | `fn permission_set_dangerous_patterns(text: &str) -> PyResult<()>` |
| `permission_check_dangerous` | `fn permission_check_dangerous(tool_name: &str, args: &str) -> PyResult<Option<String>>` |
| `permission_dangerous_matches` | `fn permission_dangerous_matches(` |
| `permission_dangerous_verdict` | `fn permission_dangerous_verdict(` |
| `permission_set_tool_danger_levels` | `fn permission_set_tool_danger_levels(levels: std::collections::HashMap<String, String>) -> PyResult<()>` |
| `permission_check_immune` | `fn permission_check_immune(tool_name: &str, args: &str) -> PyResult<Option<String>>` |
| `permission_check_immune_path` | `fn permission_check_immune_path(path: &str) -> PyResult<Option<String>>` |
| `permission_static_verdict` | `fn permission_static_verdict(tool_name: &str, args: &str) -> (String, f64, String)` — model-free pre-filter |
| `permission_register_protected_path` | `fn permission_register_protected_path(path: &str) -> bool` |
| `permission_clear_protected_paths` | `fn permission_clear_protected_paths() -> usize` |
| `permission_clamp_mode` | `fn permission_clamp_mode(parent: &str, requested: &str) -> String` |
| `permission_capability_policy` | `fn permission_capability_policy(capability: &str) -> PyResult<String>` |
| `permission_add_plugin_policy` | `fn permission_add_plugin_policy(plugin: &str, rules: &str) -> PyResult<usize>` |
| `permission_remove_plugin_policies` | `fn permission_remove_plugin_policies(plugin: &str) -> PyResult<usize>` |
| `permission_plugin_vote` | `fn permission_plugin_vote(tool_name: &str) -> PyResult<Option<bool>>` |
| `permission_get_plugin_policies` | `fn permission_get_plugin_policies() -> PyResult<String>` |
| `permission_set_plugin_resources` | `fn permission_set_plugin_resources(plugin: &str, resources_json: &str) -> PyResult<usize>` |
| `permission_remove_plugin_resources` | `fn permission_remove_plugin_resources(plugin: &str) -> PyResult<bool>` |
| `permission_check_plugin_resource` | `fn permission_check_plugin_resource(plugin: &str, kind: &str, target: &str) -> PyResult<String>` |
| `permission_get_plugin_resources` | `fn permission_get_plugin_resources() -> PyResult<String>` |
| `permission_register_plugin_tool` | `fn permission_register_plugin_tool(tool: &str, plugin: &str) -> PyResult<bool>` |
| `permission_set_plugin_tools_active` | `fn permission_set_plugin_tools_active(plugin: &str, active: bool) -> PyResult<usize>` |
| `permission_plugin_tool_owner` | `fn permission_plugin_tool_owner(tool: &str) -> PyResult<String>` |
| `permission_set_plugin_ui` | `fn permission_set_plugin_ui(plugin: &str, payload: &str, trusted: bool) -> PyResult<bool>` |
| `permission_remove_plugin_ui` | `fn permission_remove_plugin_ui(plugin: &str) -> PyResult<bool>` |
| `permission_check_plugin_ui` | `fn permission_check_plugin_ui(plugin: &str, face: &str, kind: &str) -> PyResult<bool>` |
| `plugin_sandbox_prepare_env` | `fn plugin_sandbox_prepare_env(` |
| `plugin_sandbox_resolve_limits` | `fn plugin_sandbox_resolve_limits(` |
| `hkdf_sha256_extract` | `fn hkdf_sha256_extract(salt: &[u8], ikm: &[u8]) -> Vec<u8>` |
| `hkdf_sha256_expand` | `fn hkdf_sha256_expand(prk: &[u8], info: &[u8], length: usize) -> PyResult<Vec<u8>>` |
| `strip_binary_payloads` | `fn strip_binary_payloads(text: &str) -> (String, usize)` |
| `count_message_tokens` | `fn count_message_tokens(messages_json: &str) -> usize` |
| `resolve_workspace` | `fn resolve_workspace(file_path: &str, workspace: &str) -> String` |
| `resolve_session_files` | `fn resolve_session_files(file_path: &str, files_dir: &str) -> String` |
| `path_guard_validate` | `fn path_guard_validate(` |
| `bash_analyze_command` | `fn bash_analyze_command(py: Python, command: &str) -> PyResult<PyObject>` |
| `memmath_tokenize` | `fn memmath_tokenize(text: &str, lexicon: Vec<String>) -> Vec<String>` |
| `memmath_build_idf` | `fn memmath_build_idf(corpus: Vec<String>, lexicon: Vec<String>) -> std::collections::HashMap<String, f64>` |
| `memmath_tf_idf_vectorize` | `fn memmath_tf_idf_vectorize(` |
| `memmath_cosine_similarity` | `fn memmath_cosine_similarity(` |
| `memmath_jaccard_similarity` | `fn memmath_jaccard_similarity(a: &str, b: &str, lexicon: Vec<String>) -> f64` |
| `memmath_df_add` | `fn memmath_df_add(` |
| `memmath_df_remove` | `fn memmath_df_remove(` |
| `memmath_info_density` | `fn memmath_info_density(` |
| `memmath_token_coverage` | `fn memmath_token_coverage(candidate_text: &str, matched_text: &str, lexicon: Vec<String>) -> f64` |
| `ledger_scan_events` | `fn ledger_scan_events(` |
| `tool_ledger_record` | `fn tool_ledger_record(session: &str, tool: &str, chars: usize, truncated: usize) -> PyResult<u64>` |
| `tool_ledger_query` | `fn tool_ledger_query(session: &str, limit: usize) -> PyResult<String>` |
| `tool_ledger_snapshot` | `fn tool_ledger_snapshot() -> PyResult<String>` |
| `tool_budget_plan` | `fn tool_budget_plan(request_json: &str) -> PyResult<String>` |

## PUBLIC — `pub` items

_None._

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `search_results_to_py` | `fn search_results_to_py(py: Python, results: &[search::SearchResult]) -> PyResult<Vec<PyObject>>` |
| `sandbox_result_to_py` | `fn sandbox_result_to_py(py: Python, r: &sandbox::SandboxResult) -> PyResult<PyObject>` |
| `capabilities_to_py` | `fn capabilities_to_py(py: Python, caps: &sandbox::SandboxCapabilities) -> PyResult<PyObject>` |
| `map_fs_error` | `fn map_fs_error(msg: String) -> PyErr` |
| `shell_result_to_py` | `fn shell_result_to_py(py: Python, r: &shell::ShellResult) -> PyResult<PyObject>` |
| `lsp_diagnostics_to_py` | `fn lsp_diagnostics_to_py(py: Python, diags: &[lsp_proto::LspDiagnostic]) -> PyResult<Vec<PyObject>>` |
| `decision_to_dict` | `fn decision_to_dict(py: Python, d: permission::PermissionDecision) -> PyResult<PyObject>` |
| `PySandboxSession` | `struct PySandboxSession` |
| `spawn` | `fn spawn(` — spawns under the Rust policy with the GIL released, so a stuck sandbox launch cannot freeze the Python loop |
| `spawn_confined` | `fn spawn_confined(` — spawns under the Rust policy with the GIL released, so a stuck sandbox launch cannot freeze the Python loop |
| `isolation_level` | `fn isolation_level(&self) -> String` |
| `capabilities` | `fn capabilities(&self, py: Python<'_>) -> PyResult<PyObject>` — dict of the controls that took effect |
| `pid` | `fn pid(&self) -> PyResult<u32>` |
| `write_stdin` | `fn write_stdin(&self, py: Python<'_>, data: Vec<u8>) -> PyResult<usize>` |
| `close_stdin` | `fn close_stdin(&self) -> PyResult<()>` |
| `drain_stdout` | `fn drain_stdout<'py>(` |
| `drain_stderr` | `fn drain_stderr<'py>(` |
| `wait` | `fn wait(&self, py: Python<'_>, timeout_ms: u64) -> PyResult<Option<i32>>` |
| `is_running` | `fn is_running(&self, py: Python<'_>) -> PyResult<bool>` |
| `kill` | `fn kill(&self, py: Python<'_>) -> PyResult<()>` |
| `json_value_to_py` | `fn json_value_to_py(py: Python, value: &serde_json::Value) -> PyResult<PyObject>` |
| `_native` | `fn _native(_py: Python, m: &Bound<'_, PyModule>) -> PyResult<()>` |

## Flagship hardening (2026-12-27)

- Added `#[pyfunction] pluginapi_bind(target) -> u64` (opaque token registry, `AtomicU64` IDs) and `#[pyclass(module="encre._native", frozen)] struct FacadeDispatcher` with a module-level singleton `pluginapi_dispatcher`; `dispatch_facade(token, args, kwargs)` raises `PyRuntimeError` for unknown tokens. No Python fallback copy of the dispatcher exists.

## 2026-12-27 sandbox guard state machine and trust registry

`native/crates/encre-py/src/lib.rs` owns the authoritative in-process sandbox guard:

- `GuardPolicyData`, `GuardEntry`, `GuardState`, `GuardKey`, and `GUARD_STATES: Mutex<HashMap<...>>` hold the effective policy stack per asyncio task pointer or thread-local key. `narrow_guard_policy` computes monotonic narrowing, including `allowed_commands` wildcard `*` intersection (outer wildcard keeps requested commands, requested wildcard keeps outer commands, both wildcard stays `*`). `GuardHostSuspension` / `GUARD_HOST_SUSPENSIONS` hold temporary suspended states for `sandbox_guard_suspend_host` / `sandbox_guard_resume_host`, which clear/restore entries and the propagation hint only for trusted host callers (`encre.*` outside `encre.plugins` / `encre.pluginapi`).
- `GUARD_HINT_VAR` / `GUARD_HINT_SECRET` hold an opaque `GuardHintToken` (`#[pyclass(name="_GuardHint")]`) in a process-random contextvar name (`_encre_ctx_<hex>`); clearing contextvars cannot alter the authoritative stack and name-based clearing does not find it. `GUARD_TOKEN_COUNTER`/`GUARD_SEED` issue non-sequential obfuscated ownership tokens.
- `PyGuardScope` (`#[pyclass(name="GuardScope")]`) is a single-use context manager; enter/exit validate the caller frame via `PyEval_GetFrame()` and only the matching frame may pop.
- Propagation runtime: `GUARD_RUNTIME: OnceLock<GuardRuntime>` stores the original `Thread.start`, `ThreadPoolExecutor.submit`, optional `BaseEventLoop.create_task`, sealed sync/async runners, the managed asyncio Task class (`task_class`), the cached `SandboxViolation` class (`violation_cls`), and weak references to tasks that predated arming (`preexisting_tasks`); `GuardedPolicyCallable` re-enters captured policy fields around thread/executor targets. `guard_state_read` fails closed with `SandboxViolation` when the current asyncio task's exact type is not the armed guarded Task class, except for whitelisted pre-existing task instances. Exported functions: `sandbox_guard_arm_runtime`, `sandbox_guard_bind_thread`, `sandbox_guard_thread_start`, `sandbox_guard_pool_submit`, `sandbox_guard_create_task`, plus `GuardedPolicyCallable` and `_GuardHint` classes.
- Exported PyO3 functions: `sandbox_guard_push`, `sandbox_guard_bind_view`, `sandbox_guard_current_view`, `sandbox_guard_current_fields`, `sandbox_guard_check_net`, `sandbox_guard_check_listen`, `sandbox_guard_pop`, `sandbox_guard_deactivate`, `sandbox_guard_reset_vacant`, `sandbox_guard_depth`, `sandbox_guard_suspend_host`, `sandbox_guard_resume_host` (plus `GuardScope`).
- Trust registry (`GuardTrustArm`, `TrustedGuardModule`, `GUARD_TRUSTED_MODULES`, `GUARD_TRUST_ARM`) exposes `sandbox_guard_trust_arm/record/lookup`; records keep Python code objects alive and reject registration whose calling frame is not a verified guard/loader frame. `encre.plugins._ea_loader` is a verified loader prefix on the Python side.

<!-- sandbox-cli-grants -->
## Sandbox grants binding

- `PySandboxSession.spawn_confined(argv, cwd=None, env=None, workspace=None, read_paths=None, write_paths=None, grants_json=None, limits_json=None) -> (PySandboxSession, str)` — single native spawn entry exposed as `encre.native_api.SandboxSession.spawn_confined`; with `grants_json` it builds `SandboxPolicy::plugin_with_grants` (when `read_paths`/`write_paths` are given) or `workspace_with_grants`, and `limits_json` overrides `memory_bytes` / `cpu_rate`.
- `plugin_sandbox_prepare_env(extra, allow=None)` retains sensitive-looking variables named in `allow` (case-insensitive) while scrubbing all others.
- `capabilities_to_py` includes `process_spawn_blocked` alongside the isolation and resource-control flags; `spawn_granted` no longer exists on `SandboxSession`.
