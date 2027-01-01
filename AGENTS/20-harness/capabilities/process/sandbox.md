# `harness/encre/capabilities/process/sandbox.py`

**Purpose** — Path isolation for file operations.

| Field | Value |
|---|---|
| Package | `encre.capabilities.process` |
| Size | 789 lines |
| Tag | — |
| `__all__` | — |
| Source | [sandbox.py](../../../../harness/encre/capabilities/process/sandbox.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SandboxDegradedEvent` | class | `class SandboxDegradedEvent` | Warning event: confinement was unavailable and the spawn failed closed. | PUBLIC |
| `get_sandbox_event_stream` | function | `def get_sandbox_event_stream() -> Any \| None` | Return the process-wide sandbox warning stream (or ``None`` standalone). | PUBLIC |
| `get_session_files_dir` | function | `def get_session_files_dir(session_id: str='') -> Path` | Return the per-session files directory for *session_id* through `session_storage_key` (host-routed root, default `sessions`). | PUBLIC |
| `get_sandbox_root` | function | `def get_sandbox_root(session_id: str='') -> Path` | Return the sandbox root directory for *session_id*. | PUBLIC |
| `loop_files_session_id` | function | `def loop_files_session_id(loop: Any) -> str` | Session id owning *loop*'s general-mode files directory; honors `loop.files_session_id` so delegated sub-agents share the parent session files folder. | PUBLIC |
| `loop_session_files_dir` | function | `def loop_session_files_dir(loop: Any) -> Path` | Return the session files directory for *loop* (shared by sub-agents). | PUBLIC |
| `confinement_workspace` | function | `def confinement_workspace(loop: Any) -> str` | Effective shell confinement root: general mode uses the session files directory (ignoring any attached workspace) and degrades to `""` when the host store has no local filesystem (ephemeral MemoryStore, so plain model turns still run and shell tools fail closed); workspace mode uses the existing configured workspace; otherwise `""`. | PUBLIC |
| `remap_tool_path` | function | `def remap_tool_path(file_path: str) -> str` | Remap a file path from tool context (resolves loop + session; general mode uses `loop_files_session_id`). | PUBLIC |
| `remap_path` | function | `def remap_path(file_path: str, session_id: str='', workspace_root: str='') -> str` | Remap *file_path* into the workspace or the session files directory. | PUBLIC |
| `ConfinedProcess` | class | `class ConfinedProcess` | Uniform async handle over a confined subprocess. | PUBLIC |
| `spawn_confined` | async function | `async def spawn_confined(argv: list[str], cwd: str \| None=None, env: dict[str, str] \| None=None, workspace: str \| None=None, grants: dict[str, Any] \| None=None) -> ConfinedProcess` | Spawn *argv* under the Rust-owned OS confinement. | PUBLIC |
| `spawn_confined_shell` | async function | `async def spawn_confined_shell(argv: list[str], cwd: str \| None=None, workspace: str \| None=None, grants: dict[str, Any] \| None=None, env: dict[str, str] \| None=None) -> ConfinedProcess` | Spawn a tool shell (terminal session / background shell): the only entry those callers use; fails closed on Windows when the host refuses AppContainer. | PUBLIC |
| `spawn_plain` | async function | `async def spawn_plain(argv: list[str], cwd: str \| None=None, env: dict[str, str] \| None=None) -> ConfinedProcess` | Spawn without OS confinement and report `isolation="none"`. | PUBLIC |
| `scrubbed_child_env` | function | `def scrubbed_child_env() -> dict[str, str]` | Return the canonical child-process environment with credential variables filtered out. | PUBLIC |

`spawn_confined_shell` is the sanctioned entry for tool shells:

* POSIX, or Windows without a workspace: calls `spawn_confined` directly
  (a POSIX failure still propagates — fail closed).
* Windows with a workspace: tries `spawn_confined` (AppContainer rooted at
  the workspace).  The workspace may sit under the user profile (general-mode
  session `files/`): `C:\Users` itself cannot be re-DACL-ed, but its default
  system ACL already grants `Everyone:(RX)`, which the Rust core verifies for
  the container SID / `Everyone` / built-in `Users` before accepting that
  ancestor.  When an ancestor cannot be edited and grants no existing
  traverse access, or the AppContainer profile is unavailable, it logs an
  error, publishes a `SandboxDegradedEvent` on `get_sandbox_event_stream()`,
  and re-raises the original exception.  The command is **never** run
  unconfined.

`spawn_plain` is the explicit unconfined entry: it builds the same UTF-8
environment and hidden-subprocess flags as the native-missing fallback of
`spawn_confined`, and returns a `_PlainConfined`.  Callers choose it instead of
silently degrading, so the reported isolation level is always honest.

## Internal-only symbols

Do not import these across components: `_loop_is_general`, `_resolve_session_files_path`, `_NativeConfined`, `_PlainConfined`, `_SECRET_ENV_RE`

## Classes

### `SandboxDegradedEvent`

Visibility: **PUBLIC** · Warning event: confinement was unavailable and the spawn failed closed.

| Field | Type | Default |
|---|---|---|
| `event_type` | `str` | `'sandbox_degraded'` |
| `command` | `str` | `''` |
| `reason` | `str` | `''` |

### `ConfinedProcess`

Visibility: **PUBLIC** · Uniform async handle over a confined subprocess.

| Field | Type | Default |
|---|---|---|
| `isolation` | `str` | `'none'` — `appcontainer` / `landlock` / `sandbox_init` / `job_object` / `none` |
| `capabilities` | `dict[str, Any]` | `{}` — per-dimension Rust spawn report |
| `pid` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `write_stdin` | `async def write_stdin(data: bytes) -> int` | Write bytes to the child's stdin; returns the count written. | PUBLIC |
| `close_stdin` | `async def close_stdin() -> None` | Close the child's stdin (end-of-input for one-shot shells). | PUBLIC |
| `drain_stdout` | `async def drain_stdout(max_bytes: int, timeout_ms: int) -> bytes` | Drain pending stdout bytes (waits up to *timeout_ms* for data). | PUBLIC |
| `drain_stderr` | `async def drain_stderr(max_bytes: int, timeout_ms: int) -> bytes` | Drain pending stderr bytes (waits up to *timeout_ms* for data). | PUBLIC |
| `wait` | `async def wait(timeout_ms: int) -> int \| None` | Wait for exit up to *timeout_ms*: exit code, or ``None``. | PUBLIC |
| `running` | `def running() -> bool` | Whether the child has not exited yet. | PUBLIC |
| `kill_tree` | `async def kill_tree(force: bool=True) -> None` | Kill the whole descendant tree and reap. | PUBLIC |
| `close` | `def close() -> None` | Release pipe handles (best-effort; native sessions self-reap). | PUBLIC |

### `_NativeConfined` (ConfinedProcess)

Visibility: **INTERNAL** · Handle over a Rust ``SandboxSession``; blocking calls run off-thread.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session: Any, isolation: str) -> None` |  | PUBLIC |
| `write_stdin` | `async def write_stdin(data: bytes) -> int` |  | PUBLIC |
| `close_stdin` | `async def close_stdin() -> None` |  | PUBLIC |
| `_drain` | `async def _drain(method: str, max_bytes: int, timeout_ms: int) -> bytes` | Drain one native session stream on a worker thread. | INTERNAL |
| `drain_stdout` | `async def drain_stdout(max_bytes: int, timeout_ms: int) -> bytes` |  | PUBLIC |
| `drain_stderr` | `async def drain_stderr(max_bytes: int, timeout_ms: int) -> bytes` |  | PUBLIC |
| `wait` | `async def wait(timeout_ms: int) -> int \| None` |  | PUBLIC |
| `running` | `def running() -> bool` |  | PUBLIC |
| `kill_tree` | `async def kill_tree(force: bool=True) -> None` |  | PUBLIC |

### `_PlainConfined` (ConfinedProcess)

Visibility: **INTERNAL** · Degraded fallback: unconfined asyncio subprocess (native missing).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(proc: asyncio.subprocess.Process) -> None` |  | PUBLIC |
| `write_stdin` | `async def write_stdin(data: bytes) -> int` |  | PUBLIC |
| `close_stdin` | `async def close_stdin() -> None` |  | PUBLIC |
| `_drain` | `async def _drain(stream: Any, max_bytes: int, timeout_ms: int) -> bytes` | Read up to *max_bytes* from one optional stdin/stdout stream with timeout. | INTERNAL |
| `drain_stdout` | `async def drain_stdout(max_bytes: int, timeout_ms: int) -> bytes` |  | PUBLIC |
| `drain_stderr` | `async def drain_stderr(max_bytes: int, timeout_ms: int) -> bytes` |  | PUBLIC |
| `wait` | `async def wait(timeout_ms: int) -> int \| None` |  | PUBLIC |
| `running` | `def running() -> bool` |  | PUBLIC |
| `kill_tree` | `async def kill_tree(force: bool=True) -> None` |  | PUBLIC |
| `close` | `def close() -> None` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_sandbox_event_stream` | `def get_sandbox_event_stream() -> Any \| None` | Return the process-wide sandbox warning stream (or ``None`` standalone). | PUBLIC |
| `get_session_files_dir` | `def get_session_files_dir(session_id: str='') -> Path` | Return the per-session files directory for *session_id*. | PUBLIC |
| `get_sandbox_root` | `def get_sandbox_root(session_id: str='') -> Path` | Return the sandbox root directory for *session_id*. | PUBLIC |
| `remap_tool_path` | `def remap_tool_path(file_path: str) -> str` | Remap a file path from tool context (resolves loop + session). | PUBLIC |
| `remap_path` | `def remap_path(file_path: str, session_id: str='', workspace_root: str='') -> str` | Remap *file_path* into the workspace or the session files directory. | PUBLIC |
| `spawn_confined` | `async def spawn_confined(argv: list[str], cwd: str \| None=None, env: dict[str, str] \| None=None, workspace: str \| None=None, grants: dict[str, Any] \| None=None) -> ConfinedProcess` | Spawn *argv* under the Rust-owned OS confinement. | PUBLIC |
| `spawn_confined_shell` | `async def spawn_confined_shell(argv: list[str], cwd: str \| None=None, workspace: str \| None=None, grants: dict[str, Any] \| None=None, env: dict[str, str] \| None=None) -> ConfinedProcess` | Tool-shell spawn entry: confined when the host allows it, otherwise unconfined with a `SandboxDegradedEvent`. | PUBLIC |

## Core hardening (2026-12-27)

- Sandbox event stream construction is lazy: `encre.events` is imported only inside `get_sandbox_event_stream()` so `encre.capabilities` has no module-level dependency on `encre.events` (breaks non-target package SCC). Degradation warning publication goes through `_publish_sandbox_degraded(SandboxDegradedEvent)` and remains a no-op standalone.

<!-- sandbox-cli-grants -->
## Grant-aware confinement

- `spawn_confined(argv, cwd=None, env=None, workspace=None, grants=None)` — always calls `_native.SandboxSession.spawn_confined`; `grants_json` is the JSON-encoded grants when provided, otherwise `None` (the native builder then selects the workspace-only policy, identical to `SandboxSession.spawn`).  `env` carries manifest-declared CLI defaults (e.g. `GH_PROMPT_DISABLED=1`) merged over the scrubbed parent environment.
- `spawn_confined_shell(argv, cwd=None, workspace=None, grants=None, env=None)` — forwards `grants` and `env` to `spawn_confined`.

## Secret environment filter

`_SECRET_ENV_RE` is `(?i)(token|key|secret|password|passwd|credential|authorization)`,
matching the Rust `ENV_SENSITIVE` predicate used by confined spawns.

## Sandbox posture (`P0`, 2026-12-31)

- `parse_sandbox_posture(value)` strictly parses a posture (`ValueError` on unknown values, used by session overrides); `resolve_sandbox_posture(value)` normalises it, falls back to `EncreConfig.sandbox_posture` when `value is None`, and fails closed to `workspace-write` on unknown strings.
- Session-level override: `loop.set_sandbox_posture(posture)` (`LoopControlMixin`) applies the normalized value to `config.sandbox_posture` and appends a `sandbox.posture` event to the session's append-only `events.jsonl` (`EVENT_SANDBOX_POSTURE`). On restart, `_LoopWiringMixin._replay_sandbox_posture()` reads the session log via `read_store_events` + `derive_sandbox_posture` and re-applies the latest recorded posture during `EncreLoop.__init__`; there is no separate sidecar store for the override.
- Each posture maps onto an existing Rust `SandboxPolicy` (no second policy builder): `read-only` → plugin policy with `read_paths=[workspace]`, no write roots; `workspace-write` → `SandboxPolicy::workspace`; `danger-full-access` → `SandboxPolicy::none` (rejects `grants`).
- `spawn_confined` / `spawn_confined_shell` accept `posture=None`; `ConfinedProcess.enforcement` reports `full` when `isolation` is not `none`, else `partial`.
- `BackgroundShellManager.spawn(..., posture=None)` and `TerminalSessionManager.execute(..., posture=None)` forward it; the terminal session key includes the posture, so a posture change spawns a new shell.
