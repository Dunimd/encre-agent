# `harness/encre/sandbox/guard.py`

**Purpose** — Runtime audit guard: the Python-facing capability kernel. Policy authority, frame ownership checks, audit verdicts, and the trusted-module registry live in the Rust extension (`encre._native`); Python keeps only policy construction, diagnostics, trusted-module snapshots, and the private audit hook.

| Field | Value |
|---|---|
| Package | `harness.encre.sandbox` |
| Size | 2006 lines |
| Tag | — |
| `__all__` | CAPABILITY_GRANTS, GuardPolicy, SandboxGuard, SandboxViolation, Violation, activate, deactivate, guard, host_scope, is_active, use_policy, wrap_scoped_callback |
| Source | [guard.py](../../../harness/encre/sandbox/guard.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SandboxViolation` | class | `class SandboxViolation(PermissionError)` | Raised in the caller when the guard denies a raw operation. | PUBLIC |
| `Violation` | class | `class Violation` | One denied operation, kept for diagnostics and tests. | PUBLIC |
| `GuardPolicy` | class | `class GuardPolicy` | The mounted world: writable roots, egress rules, allowed binds. | PUBLIC |
| `SandboxGuard` | class | `class SandboxGuard` | Read-only view of the sandbox scope in the current context. | PUBLIC |
| `activate` | function | `def activate(*, writable_roots=(), network_patterns=None, network_default='deny', listen_hosts=None, allowed_commands=(), plugin_root='') -> GuardPolicy` | Push a manual, frame-owned native guard scope in the current task/thread and return the narrowed policy. | PUBLIC |
| `use_policy` | function | `def use_policy(*, writable_roots=(), network_patterns=None, network_default='deny', listen_hosts=None, allowed_commands=(), plugin_root='') -> GuardScope` | Return the native `GuardScope` context manager for a narrowed policy. | PUBLIC |
| `host_scope` | function | `@contextlib.contextmanager def host_scope() -> Iterator[None]` | Suspend the active native guard policy (and context-local fs/net scopes) for trusted host-owned delegation/artifact work; child tasks inherit the host context, and callbacks must re-enter via `wrap_scoped_callback`. Only trusted host modules are accepted by the native caller check. | PUBLIC |
| `wrap_scoped_callback` | function | `def wrap_scoped_callback(handler: Any, scope_factory: Any) -> Any` | Wrap a plugin callback so every invocation re-enters `scope_factory`'s guard scope; shared by plugin hooks and host-owned delegation callbacks. | PUBLIC |
| `deactivate` | function | `deactivate = _native_guard_deactivate` | Native C callable popping the innermost manual scope; only the frame that called `activate()` may close it. | PUBLIC |
| `is_active` | function | `def is_active() -> bool` | True when a native guard policy is active in the current task/thread. | PUBLIC |

`GuardPolicy` fields: `writable_roots: tuple[str, ...]`, `network_patterns: tuple[tuple[str, str], ...]`, `network_default: str = 'deny'`, `listen_hosts: tuple[str, ...] = ('127.0.0.1', '::1', 'localhost')`, `allowed_commands: tuple[str, ...] = ()`, `plugin_root: str = ''`; `as_network_map()` returns the domain map. `SandboxGuard` exposes `policy`, `active`, `violations(limit=50)`, `dropped()`, `summary()`.

## Control-plane and audit internals

| Symbol | Role |
|---|---|
| `_current_policy()` | Query the authoritative native policy fields (`sandbox_guard_current_fields`) and build a `GuardPolicy`; no Python policy stack exists. |
| `_policy_request(...)` / `_policy_from_fields(fields)` | Validate keyword inputs and convert native field tuples back to a dataclass. |
| `_enter_local_scope(policy)` / `_reset_context_state_if_vacant()` | Suspend Python audit enforcement while native control calls run and restore it afterwards. |
| `_check_disk` / `_check_exec` / `_check_net` / `_check_bind` / `_check_device` | Apply native field and verdict queries (`sandbox_guard_current_fields`, `sandbox_guard_check_net`, `sandbox_guard_check_listen`) before denying; `_check_exec` treats `*` in `allowed_commands` as the wildcard allow-all grant. |
| `_requires_verified_identity` / `_module_for_frame` | Bind sensitive module names (`CAPABILITY_GRANTS`, transport/bridge boundaries, import machinery, `encre.plugins._ea_loader`, ...) to canonical module objects and verified code identities. |
| `_record_trusted_module` / `_register_verified_module` / `_trusted_module_codes` | Record and query code-object identity sets; verified loader and frozen modules use the Rust trust registry. |
| `_arm_native_trust` | One-time snapshot of trusted module objects/code pointers into the Rust trust registry (`sandbox_guard_trust_arm`). |
| `_TrustedLoaderProxy` / `_TrustedImportFinder` | Meta-path provenance finder that registers modules loaded by verified loaders before executing their code. |
| `_SECRET_STATE` / `_SECRET_INODES` / `_SECRET_REALPATHS` / `_SECRET_INODES_SCANNED` / `_SECRET_LAST_SCAN` | Shared credential-index holder; the latter four names are properties on `_GuardModule` backed by `_SECRET_STATE`. |
| `_audit` / `_build_private_guard_env` / `_build_private_audit_hook` | Audit callback and its sealed copy: `_build_private_guard_env()` clones guard functions into private globals with independent caches/maps and remapped defaults; `_build_private_audit_hook()` returns that sealed callable for `sys.addaudithook`. Module-level monkeypatching cannot disable enforcement. |
| `_handle_thread_audit` | Receives CPython `_thread.start_new_thread` / `_thread.start_joinable_thread` audit events: managed `threading.Thread._bootstrap` targets are bound through `sandbox_guard_bind_thread`; raw low-level thread starts fail closed with `SandboxViolation`. |
| `_run_fields_in_scope` / `_await_fields_in_scope` | Sealed sync/async runners armed into the Rust propagation runtime; each child thread/task enters a fresh native `GuardScope` built from captured policy fields. |
| `_guarded_thread_start` / `_guarded_pool_submit` / `_guarded_loop_create_task` | Thin delegates to native dispatchers `sandbox_guard_thread_start` / `sandbox_guard_pool_submit` / `sandbox_guard_create_task`. The original entry points live only in Rust `GUARD_RUNTIME`; no `_ORIGINAL_*` Python globals exist. |
| `_GuardTaskMeta` / `_make_guarded_task` | Build the policy-propagating `Task` replacement installed as `_asyncio.Task`, `asyncio.Task`, and `asyncio.tasks.Task`; direct `asyncio.Task(coro)` construction wraps the coroutine in a fresh native scope, `__slots__ = ()` avoids per-instance dict overhead, and the raw base is hidden from casual `__bases__`/`__mro__` introspection. |
| `_install_hook()` | Idempotently captures originals, builds the guarded Task class, arms the Rust `GUARD_RUNTIME` (`sandbox_guard_arm_runtime`) with that class, `SandboxViolation`, and weak refs to all live pre-existing Task instances (running loop plus `gc.get_objects()` snapshot), snapshots trusted modules, arms native trust, installs the import finder, patches Thread/Executor/loop/Task wrappers, and installs the sealed audit hook. |

Other internal names: `_State`, `_STATE`, `_STATE_LOCK`, `_HOOK_INSTALLED`, `_BOUNDARY_MARKER`, `_CALLBACK_ENTRY_NAMES`, `_LOCAL_CALLBACK_NAMES`, `_WORKER_CALLBACK_NAMES`, `_RPC_DISPATCH_NAMES`, `_BRIDGE_MODULE_PREFIX`, `_BRIDGE_ENTRY_NAMES`, `_LOOPBACK_HOSTNAMES`, `_AUDIT_LOCAL`, `_THREAD_HOOK_INSTALLED`, `_THREAD_WRAP_FLAG`, `_LOOP_TASK_HOOKED`, `_POOL_HOOK_INSTALLED`, `_POOL_WRAP_FLAG`, `_SECRET_DIR_NAMES`, `_SECRET_BASENAMES`, `_ENV_BENIGN_SUFFIXES`, `_KEY_FILE_SUFFIXES`, `_ID_KEY_PREFIXES`, `_MAX_VIOLATIONS`, `_grant_for`, `_is_transparent`, `_module_matches`, `_mro_class_names`, `_cached_realpath`, `_collect_code_tree`, `_collect_module_code_objects`, `_module_origin`, `_snapshot_frozen_modules`, `_snapshot_trusted_modules`, `_boundary_kind`, `_attributed_module`, `_stack_has`, `_stack_matches`, `_is_import_cache`, `_deny`, `_mode_writes`, `_is_loopback_host`, `_is_local_ipc_address`, `_path_text`, `_secret_folded_variants`, `_matches_secret_folded`, `_index_secret_inodes`, `_is_trust_store_path`, `_is_sensitive_secret_path`, `_is_sensitive_secret_dir`, `_within_plugin_root`, `_check_read`, `_check_read_dir`, `_GuardModule`. `_winapi_createfile_writes` in the sealed audit defaults delegates to the shared `encre.capabilities.fs_guard.winapi_createfile_writes` helper.

## Module constants (excerpt)

`CAPABILITY_GRANTS`, `_PATH_EVENTS`, `_EXEC_EVENTS`, `_DEVICE_EVENTS`, `_TRANSPARENT_PREFIXES`, `_WRITE_MODE_CHARS`, `_STATE`, `_STATE_LOCK`, `_HOOK_INSTALLED`, `_GRANT_CACHE`, `_MRO_NAMES_CACHE`, `_REALPATH_CACHE`, `_FRAME_MOD_CACHE`, `_TRUSTED_MODULE_OBJECTS`, `_TRUSTED_MODULE_CODES`, `_GENUINE_FROZEN_MODULES`, `_SECRET_STATE`, `_MAX_VIOLATIONS`, `guard`.

## Host boundary for plugin-owned orchestration (2026-12-27)

- `host_scope()` calls native `sandbox_guard_suspend_host()` / `sandbox_guard_resume_host()` to snapshot and clear the current task's guard entries and propagation hint, and temporarily switches fs/net context vars to the process roots/policy via private fs/net helpers. Child tasks created inside the block inherit no plugin policy; exiting restores the plugin's exact entries and scopes.
- Native `guard_host_scope_caller_allowed` walks past `contextlib`/guard frames and accepts only `encre.*` host modules outside `encre.plugins`/`encre.pluginapi`, so direct plugin calls to `guard.host_scope()` are refused with `PermissionError`.
- `wrap_scoped_callback` centralizes callback re-entry for transport hooks and for `tools.runtime.submit_delegation` callbacks supplied by plugins while the delegated run itself executes host-side.
- `DelegationEngine.spawn`, `BackgroundSubAgentManager.spawn` (delegation + watcher task creation), and `modes.architecture_contract.save_architecture_contract` all run under `host_scope()`.

## Core hardening (2026-12-27)

- **Native policy authority (N-1):** `GUARD_STATES` in `native/crates/encre-py/src/lib.rs` owns the policy stack keyed by task pointer/thread key. The Python module no longer has `_POLICY_VAR`, `_SCOPE_STACK`, `_MANUAL_STACKS`, or `_ScopeEntry`; `use_policy` returns the native `GuardScope`, and `deactivate` is the native C callable. Every push/pop/bind/deactivate validates the caller frame. The hidden propagation contextvar uses a process-random opaque name and stores a non-forgeable Rust `_GuardHint` pyclass token, so the old name-based clearing vector no longer applies.
- **Native propagation runtime (N-1a/b/c):** originals for `Thread.start`, `ThreadPoolExecutor.submit`, `BaseEventLoop.create_task`, plus sealed runners and the guarded Task class live only in Rust `GUARD_RUNTIME` (`sandbox_guard_arm_runtime`). `_guarded_*` wrappers call native dispatchers (`sandbox_guard_thread_start`, `sandbox_guard_pool_submit`, `sandbox_guard_create_task`); no `_ORIGINAL_*` globals remain, so restoring patched Python entry points is not possible from the guard module. `GuardedPolicyCallable` re-enters the captured native policy around worker/thread targets. CPython thread audit events reject raw `_thread.start_new_thread` / `_thread.start_joinable_thread` calls outside managed `Thread._bootstrap`; managed threads are bound via `sandbox_guard_bind_thread`. Direct `asyncio.Task(...)` construction is wrapped by the `_make_guarded_task` replacement installed for `_asyncio.Task`, `asyncio.Task`, and `asyncio.tasks.Task`. In addition, `guard_state_read` checks the current asyncio task's exact type against the armed guarded Task class: an unmanaged task (for example a raw `_asyncio.Task` recovered through type-descriptor reflection after clearing the hint contextvar, including one deferred until after the parent scope exits) is rejected with `SandboxViolation` instead of silently running with no policy; only weak-referenced Task instances that already existed when the runtime was armed (snapshotted across all threads via the running loop and `gc.get_objects()`, covering host tasks such as a worker's long-running asyncio main task or an outer `asyncio.run` task when a worker thread imports the guard lazily) are exempted.
- **Public state queries:** `is_active()` and `SandboxGuard.policy/active/summary` call native fields through default-bound inspectables, so monkeypatching `guard._current_policy` can no longer falsify public queries while enforcement remains native.
- **Owner-frame trust boundary (N-1d):** `GuardScope` is single-use and owned by the host frame that entered it (`LocalTransport._guard_scope` never yields or passes the scope handle to plugin callbacks). Plugin callbacks run in nested frames, and both `__exit__` and native pop/deactivate reject foreign frames. Explicit same-frame `scope.__exit__()` by the owning host frame remains the trusted owner's own cleanup operation, not a plugin-reachable surface.
- **Rust trust registry:** `sandbox_guard_trust_arm/record/lookup` snapshot trusted module/code identities in Rust; `encre.plugins._ea_loader` is in `_VERIFIED_LOADER_PREFIXES` and verified modules must pass the native registry. Forged modules, cleared Python trust maps, and lookalike loader frames are rejected.
- **Sealed private audit hook:** `_build_private_guard_env()` clones guard functions into private globals with independent caches and remapped defaults; `sys.addaudithook` installs `env["_audit"]`. Module-level monkeypatching of `_deny`, `_stack_has`, or `CAPABILITY_GRANTS` cannot disable the active hook.
- **Credential protection (P2-2):** `plugin_root` never exempts credential-named files, trust-store paths, or credential directories; `_check_read` forces indexing of unindexed multi-link files and denies indexed inodes.
- **Verified frame attribution (P0-1):** frame attribution requires genuine module object identity, canonical `__spec__` and `__loader__`, matching realpath/code identity, and CPython's `_initializing is False` import-completion marker; copied code, forged specs, and hand-built modules get no attribution.
- **Single-direction capability grants (2026-12-30):** `CAPABILITY_GRANTS` contains base namespaces only; `encre.capabilities.process` owns both `exec` and `device` for psutil process inspection. Product modules no longer receive guard entries, so the harness never names product packages; `arch_check.py` rejects `encre_agent` literals in harness code.
- **Regression tests:** `test_guard_policy_control_core.py`, `test_guard_trust_core.py`, `test_guard_core.py`, plus sandbox/plugin isolation suites.
