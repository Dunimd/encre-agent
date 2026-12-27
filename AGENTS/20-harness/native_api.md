# `harness/encre/native_api.py`

**Purpose** — Stable harness-level seam over the Rust kernel. Product code and plugins must use this module instead of importing `encre.native` or `encre._native` directly; the kernel ABI is internal, these wrappers are public. Imports `encre._native` once at import time and re-exports each compiled symbol through `_reexport(name)`.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | ~395 lines |
| Tag | KERNEL SEAM |
| `__all__` | 126 names — the full list of kernel functions and classes listed below |
| Exposed | PUBLIC |

## Exported groups (`__all__`)

- **Availability / status** — `native_available`, `sandbox_capabilities`, `appcontainer_available`, `build_secret`, `ea_build_secret`
- **Sandbox** — `SandboxSession`, `sandbox_execute`, `sandbox_read_file`, `sandbox_write_file`, `plugin_sandbox_prepare_env`, `plugin_sandbox_resolve_limits`
- **Filesystem & search** — `read_file`, `write_file`, `glob`, `glob_pattern`, `grep`, `search_codebase`, `resolve_workspace`, `resolve_session_files`
- **Diff** — `apply_diff`, `compute_diff`, `diff_ops`, `unified_diff`
- **Permissions** — `permission_*` (static verdict, dangerous patterns, modes, policies, rules, learned policies, protected paths, plugin policies/resources/UI/tool owner, tool danger levels, etc.)
- **Path guard** — `path_guard_validate`
- **Shell** — `bash_analyze_command`, `execute_shell`
- **Network safety** — `ssrf_check_url`, `ssrf_check_host`, `ssrf_resolve_hostname`, `ssrf_is_blocked_ip`, `ssrf_blocked_ranges`, `ssrf_clear_dns_cache`
- **Rate limiting** — `rate_limit_check`, `rate_limit_reset`, `rate_limit_active_tools`, `rate_limit_try_slot`, `rate_limit_release_slot`, `rate_limit_backoff`
- **Memory math / similarity** — `memmath_*`, `cosine_similarity`, `text_similarity`
- **Tokens** — `count_tokens`, `count_message_tokens`
- **SIMD** — `simd_contains`, `simd_find_all`, `simd_memmem`
- **LSP** — `parse_lsp_message`, `parse_diagnostics`, `build_lsp_request`, `build_content_length_header`
- **Ledger / budget** — `ledger_scan_events`, `tool_ledger_record`, `tool_ledger_query`, `tool_ledger_snapshot`, `tool_budget_plan`
- **Plugin UI / crypto** — `plugin_ui_allowed`, `hkdf_sha256_extract`, `hkdf_sha256_expand`

## Functions

### `plugin_ui_allowed(plugin_id: str, surface: str, detail: str = "") -> bool`

Fail-closed UI gate: returns `True` only when the kernel grants `surface` to `plugin_id`. An unknown plugin, unknown surface, unavailable kernel, or raised exception yields `False`.

- `plugin_id` — installed plugin identifier (package/source name).
- `surface` — UI surface such as `providers` or `tool_meta`.
- `detail` — optional extra discriminator forwarded to the kernel.

### `hkdf_sha256_extract(salt: bytes, ikm: bytes) -> bytes`

RFC 5869 Extract step (`PRK = HMAC-SHA256(salt, IKM)`); returns the 32-byte PRK.

### `hkdf_sha256_expand(prk: bytes, info: bytes, length: int = 32) -> bytes`

RFC 5869 Expand step; returns exactly `length` bytes. Raises `ValueError` when `length <= 0`.

### `build_secret() -> str | None`

Returns the build-time injected vendor secret when the release build embeds one, otherwise `None`. Never raises: kernel absence and call failures both degrade to `None`.

Every other name in `__all__` is a thin `_reexport(name)` wrapper around the same-named function or class in `encre._native`; when the compiled extension is missing, calls raise `RuntimeError` with `_NATIVE_MISSING_MSG` (or `_NATIVE_STALE_MSG` when the binary lacks the symbol).

## Dependencies

Imports `encre._native` (base internal). Product code must not do the same; `encre.native` is a compatibility facade that re-exports this module.

## Flagship hardening (2026-12-27)

- `pluginapi_bind(target)` and `pluginapi_dispatcher` (a `FacadeDispatcher` pyclass singleton) were added to the native seam; `pluginapi_dispatch` was removed. `encre.pluginapi._resolver.wrap_function` registers callables in Rust through `pluginapi_bind` and dispatches through `pluginapi_dispatcher(token, args, kwargs)`. The token table lives in Rust (`OnceLock<Mutex<HashMap<u64, Py<PyAny>>>>`); unknown tokens raise `RuntimeError`. `_native.pyi` and `native_api.__all__` expose the new names.

## 2026-12-27 stub surface sync

`strip_binary_payloads` is re-exported from `native_api` alongside the other Rust symbols. `harness/tools/gen_native_stub.py` now reads `encre/native_api.py` (the canonical facade, not the compatibility forwarder `encre/native.py`), emits raw native names (`PySandboxSession` with a `# Python alias: SandboxSession` comment), deduplicates private aliases, and regenerated `encre/_native.pyi` including `strip_binary_payloads`.

## 2026-12-27 native guard and trust surface

- `GuardScope` is the PyO3 context manager returned by `guard.use_policy()`; it pushes a native policy stack entry on enter and pops it from its own `__exit__` frame.
- `sandbox_guard_arm_runtime(thread_start, pool_submit, create_task, sync_runner, async_runner, task_class, violation_class, preexisting_tasks)` stores original thread/executor/task entry points, sealed scope runners, the managed asyncio Task class, the `SandboxViolation` class, and weak references to tasks that predate arming (exempted for worker main tasks); `sandbox_guard_thread_start(thread, args, kwargs)`, `sandbox_guard_pool_submit(executor, func, args, kwargs)`, `sandbox_guard_create_task(loop, coro, kwargs)`, and `sandbox_guard_bind_thread(thread)` are the safe dispatchers used by guard and its audit hook. `GuardState` lookups reject unmanaged asyncio tasks with `SandboxViolation`. `GuardedPolicyCallable` is the Rust callable wrapper that re-enters captured policy fields; `_GuardHint` is the opaque context-hint pyclass.
- `native_api.__all__` re-exports 126 names; the regenerated `_native.pyi` declares 122 native `def`/`class` entries.
- `sandbox_guard_push(writable_roots, network_patterns, network_default, listen_hosts, allowed_commands, plugin_root, manual=False)` returns `{token, fields}`; policy state lives in Rust `GUARD_STATES` keyed by asyncio task pointer or thread key, not Python contextvars.
- `sandbox_guard_suspend_host()` / `sandbox_guard_resume_host(token)` snapshot and clear/restore the current task's native guard entries and propagation hint for trusted host work (`guard.host_scope`); suspension tokens are stored in Rust `GUARD_HOST_SUSPENSIONS` and the caller must be a trusted host module.
- `sandbox_guard_bind_view(token, view, stack=None)` binds the Python `GuardPolicy` view to a stack entry; `sandbox_guard_current_view/current_fields` read the authoritative state; `sandbox_guard_check_net/check_listen` evaluate native SSRF/domain glob/deny-wins policy.
- `sandbox_guard_pop(token)` and `sandbox_guard_deactivate()` enforce caller-frame ownership; `sandbox_guard_reset_vacant()` and `sandbox_guard_depth()` support tests/telemetry.
- `sandbox_guard_trust_arm(guard_module, entries)`, `sandbox_guard_trust_record(name, module, origin, codes)`, and `sandbox_guard_trust_lookup(name, module, origin)` own the trusted-module/code-pointer registry used by frame attribution; `_native.pyi` is regenerated from this module (`harness/tools/gen_native_stub.py`).
