# `harness/encre/plugins/_worker.py`

**Purpose** — Subprocess worker for :class:`~encre.plugins.transport.ProcessTransport`.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 760 lines |
| Tag | — |
| `__all__` | — |
| Source | [_worker.py](../../../harness/encre/plugins/_worker.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `main` | async function | `async def main() -> None` |  | PUBLIC |

## Internal-only symbols

Do not import these across components: `_log_stderr`, `_redirect_stdout`, `_apply_posix_rlimits`, `_encre_paths`, `_static_read_roots`, `_ACTIVE_PLUGIN`, `_AUDIT_INSTALLED`, `_install_resource_audit`, `_effective_engine_grants`, `_deploy_startup_grants`, `_guard_policy_kwargs`, `_plugin_guard_scope`, `_resolve_plugin_module`, `_instantiate_from_module`, `_load_plugin`, `_serialise_tool`, `_serialise_skill`, `_serialise_hook`, `_WorkerContext`, `_build_worker_context`, `_send_response`, `_handle_method`

Module state: `_ACTIVE_PLUGIN` (plugin name whose grants the audit hook arbitrates, set before any plugin code is imported) and `_AUDIT_INSTALLED` (guard so the hook is installed once).

## Classes

### `_WorkerContext`

Visibility: **INTERNAL** · Minimal ``on_activate`` context for subprocess plugins.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `_collector` | `def _collector(bucket: list[Any] \| None=None, unsupported: str='')` |  | INTERNAL |
| `_init_surfaces` | `def _init_surfaces() -> None` |  | INTERNAL |
| `collected_tools` | `@property def collected_tools() -> list[Any]` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `main` | `async def main() -> None` |  | PUBLIC |

## Resource enforcement (audit hook)

`main` runs `_deploy_startup_grants()` **before** `_load_plugin()`, so even import-time I/O is
arbitrated. It reads `ENCRE_PLUGIN_NAME` / `ENCRE_PLUGIN_RESOURCES` from the environment,
calls `_native.permission_set_plugin_resources(name, json)`, then `sys.addaudithook` with a
hook that maps CPython audit events onto the engine's resource kinds:

| Audit event | Resource kind |
|---|---|
| `open` (mode contains `w`/`a`/`x`/`+`) | `file_write` |
| `open` (read-only) | `file_read` |
| `os.open` (`O_WRONLY`/`O_RDWR`/`O_CREAT`/`O_APPEND`) | `file_write` |
| `os.open` (read-only) | `file_read` |
| `socket.connect` (AF_INET/AF_INET6) | `network` (`host:port`) |
| `socket.bind` | `network_listen` |
| `subprocess.Popen`, `os.exec*`, `os.posix_spawn`, `os.spawn*` | `process_spawn` |
| `os.system` | `process_spawn` (first token) |

Reads under `_static_read_roots()` (interpreter, `encre`, the plugin package) are always
allowed: a plugin cannot run without them. Everything else is fail-closed — a `deny` from
`_native.permission_check_plugin_resource` raises `PermissionError`, which the JSON-RPC loop
turns into an error response while the worker stays alive. File paths are handed to the
engine with their real casing, because the engine compares globs literally.

Not auditable in CPython: `os.environ` / `os.getenv` (no audit event) — `environment` grants
are therefore only enforced for `context.resources.env()`.

`_handle_method`'s `activate` branch re-deploys the grants and re-points `_ACTIVE_PLUGIN` when
the host supplies a plugin name mid-flight.

## Flagship hardening (2026-12-27)

- `_resolve_plugin_module` sets `spec._initializing = False` after `exec_module` succeeds, matching CPython importlib's post-load marker required by sandbox frame attribution for manually loaded worker modules.
