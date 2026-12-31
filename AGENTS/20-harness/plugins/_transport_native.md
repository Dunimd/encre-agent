# `harness/encre/plugins/_transport_native.py`

**Purpose** — Native-sandbox child process helpers for `encre.plugins.transport`: environment preparation, the `SandboxSession` Popen adapter, and fail-closed confined spawn.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 213 lines |
| Tag | — |
| `__all__` | `_NativeSandboxProcess`, `_prepare_env`, `_spawn_native_worker` |
| Source | [_transport_native.py](../../../harness/encre/plugins/_transport_native.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `_prepare_env` | function | `def _prepare_env(extra: dict[str, str] \| None=None, allow: list[str] \| None=None) -> dict[str, str]` | Build the child environment through the native sandbox policy, raising when the native filter is unavailable (fail closed). | PUBLIC |
| `_NativeSandboxProcess` | class | `class _NativeSandboxProcess` | Popen-compatible handle over a Rust `SandboxSession` with `stdin`, line-buffered `stdout`/`stderr`, `poll`, `wait`, `terminate`/`kill`, and `close`. | PUBLIC |
| `_spawn_native_worker` | function | `def _spawn_native_worker(argv, cwd, env, pkg_dir, plugin_name, grants, timeout=120.0, limits_json=None) -> _NativeSandboxProcess \| None` | Spawn a plugin worker inside the native OS sandbox; returns `None` when confinement is unavailable, never falling back to an unisolated process. | PUBLIC |

## Internal-only symbols

Do not import these across components: `logger`.

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.plugins.transport.native')` |

## Concurrency

- `_spawn_native_worker` runs the blocking native spawn on a daemon thread and guards the result dict with a lock. If the join times out, it marks the request abandoned; a late-finishing spawn sees that flag and kills the resulting session instead of leaking a confined child process.
- `_NativeSandboxProcess.wait(None)` loops the native `wait(1000)` call until exit because the Rust API interprets `0` as a single poll; a finite timeout maps directly to milliseconds and raises `TimeoutExpired` when the poll returns `None`.
