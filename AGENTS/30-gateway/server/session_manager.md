# `core/encre_agent/server/session_manager.py`

**Purpose** — Session authority for live agents, encrypted per-turn transcripts, and the derived session index.

| Field | Value |
|---|---|
| Package | `core.encre_agent.server` |
| Size | 3462 lines |
| Tag | — |
| `__all__` | — |
| Source | [session_manager.py](../../../core/encre_agent/server/session_manager.py) |

## Exposed / public API

`SessionManager` obtains the process-wide `ExecutionKernel`, recovers orphaned
local execution claims at construction, and reports session state strictly as a
projection of the durable execution record. The local asyncio task in
`SessionInfo.agent_task` is only a transport handle, never an ownership or
state authority; `get_session_state`, `is_session_running`, zombie sweeps, and
busy gates all consult `is_execution_live`.

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SessionState` | class | `class SessionState` | Three-state lifecycle for a single agent session. | PUBLIC |
| `SessionInfo` | class | `class SessionInfo` | In-memory record pairing one session id with its live agent and the local transport task. | PUBLIC |
| `SessionManager` | class | `class SessionManager` | In-memory plus on-disk store for every agent session in the process. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_migrate_misplaced_files`, `_create_default_tool_registry`, `_get_shared_default_tool_registry`, `_clone_tool_registry`, `_wait_for_agent_exit`

Autonomy classification uses the shared `encre_agent.session_inventory.is_autonomy_session_meta`; the old local `_is_autonomy_session_meta` duplicate was removed.

`_create_default_tool_registry` installs the product-layer default tools directly (`encre_agent.code_mode.install_code_mode_tool` registers `run_code`); plugin tools are still added later by the agent's plugin host, so sessions under different plugin bundles keep independent plugin surfaces.

## Module constants

| Name | Value |
|---|---|
| `FIRMIANA_SESSION_ID` | `'firmiana-main'` |
| `SESSION_SUMMARY_VERSION` | `3` |
| `ZOMBIE_SILENCE_SECONDS` | `60.0` |

## Firmiana session namespace

Firmiana still uses this single `SessionManager` and the canonical on-disk
session format, but its session trees live in the dedicated product directory
(`~/.dunimd/encre/firmiana/`) instead of the global `sessions/` pool:

* `firmiana-main/` — the resident personal-agent conversation.
* `autonomy-*` — unattended self-run session records (written by the harness
  through the `session.storage_root` host hook; still not resumable as chat).

`_session_dir_path`, `create_session`, `load_or_create_session`, `_save_session`,
`_find_session_dir_anywhere` and `_all_sessions_dirs` route `firmiana-main` to
`<data>/firmiana/` and keep it out of directory index rows; `_reconcile_index_in_dir`
and `_project_index_rows` skip both `firmiana-main` and `autonomy-*`. Other
Firmiana state files (`profile.json`, `goals.json`, `activity.jsonl`,
`grants.json`, `audit.jsonl`) share the same folder; scans ignore non-session
entries. Legacy copies under `sessions/firmiana-main` and
`sub_agents/autonomy-*` are copied at startup by `migrate_firmiana_sessions()`.

## Session summary schema and index migration

Index rows carry `summary_version`. Rows without the current `SESSION_SUMMARY_VERSION`
are rebuilt by `_bootstrap_index_from_disk` using the base's canonical transcript
helpers (`EncreSession.summarize_transcript`), which exclude synthetic user turns and
recover view-only sessions whose turn files are missing but `view.json` still carries
the transcript. Legacy rows without any recoverable transcript keep zero counts and are
dropped rather than surfacing as phantom empty conversations.

`query_index` and unified session listings drop rows whose canonical
`message_count` is `<= 0`.

## Classes

### `SessionState` (str, Enum)

Visibility: **PUBLIC** · Three-state lifecycle for a single agent session.

### `SessionInfo`

Visibility: **PUBLIC** · In-memory record pairing one session id with its live agent and the local transport task.

| Field | Type | Default |
|---|---|---|
| `session_id` | `str` | `` |
| `agent` | `EncreAgent` | `` |
| `agent_task` | `asyncio.Task[None] \| None` | `None` |
| `created_at` | `float` | `field(default_factory=time.time)` |
| `last_active` | `float` | `field(default_factory=time.time)` |
| `last_event_ts` | `float` | `field(default_factory=time.time)` |
| `state` | `SessionState` | `SessionState.IDLE` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |
| `sessions_dir` | `str` | `''` |

### `SessionManager`

Visibility: **PUBLIC** · In-memory plus on-disk store for every agent session in the process.

| Field | Type | Default |
|---|---|---|
| `_save_tasks` | `ClassVar[dict[str, asyncio.Task[None]]]` | `{}` |
| `_save_io_locks` | `ClassVar[dict[str, threading.Lock]]` | `{}` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(max_concurrent: int=20, idle_timeout: float=3600.0, sessions_dir: str \| None=None) -> None` | Create an empty session store. | PUBLIC |
| `on_sessions_changed` | `def on_sessions_changed(callback: Callable[[], None]) -> None` | Register a callback fired whenever a session is created, updated, or deleted. | PUBLIC |
| `on_session_activity` | `def on_session_activity(callback: Callable[[str, str], None]) -> None` | Register a callback fired on session lifecycle activity (`created`, `state:<value>` on actual state change, `completed`); used by the server to feed Firmiana oversight. | PUBLIC |
| `notify_session_activity` | `def notify_session_activity(session_id: str, reason: str) -> None` | Invoke every registered activity callback with `(session_id, reason)`, isolating failures. | PUBLIC |
| `notify_session_completed` | `def notify_session_completed(session_id: str='') -> None` | Notify subscribers that an agent run has finished and its session was saved; fires change callbacks and, when `session_id` is given, emits the `completed` activity signal. | PUBLIC |
| `_fire_sessions_changed` | `def _fire_sessions_changed() -> None` | Dispatch to every registered change callback, isolating failures. | INTERNAL |
| `_get_sessions_dir` | `def _get_sessions_dir() -> str` | Return the active sessions directory, creating and loading it lazily. | INTERNAL |
| `_switch_sessions_dir` | `async def _switch_sessions_dir(_dir: pathlib.Path) -> None` | Rebind session storage to *dir* without stopping any running agent. | INTERNAL |
| `set_workspace` | `async def set_workspace(ws_id: str \| None) -> None` | Switch session storage to a workspace directory, or back to the global directory. | PUBLIC |
| `_session_dir_path` | `def _session_dir_path(session_id: str) -> pathlib.Path` | Resolve the on-disk directory of one session, searching past the active pool. | INTERNAL |
| `_find_session_dir_anywhere` | `def _find_session_dir_anywhere(session_id: str, current_sessions_dir: str) -> str \| None` | Locate a session directory across every workspace and the global directory. | INTERNAL |
| `_load_index_for_dir` | `def _load_index_for_dir(sessions_dir: str) -> dict[str, Any]` | Read one directory's encrypted index without touching the active mirror. | INTERNAL |
| `_save_index_for_dir` | `def _save_index_for_dir(sessions_dir: str, index: dict[str, Any], *, preserve_disk_rows: bool=False) -> None` | Write one directory's index as an encrypted, compacted JSON blob. Skips textually identical rewrites (sha256 digest + stat guard) and replays the cached disk row map instead of re-reading the index. | INTERNAL |
| `_index_file_stat` | `@staticmethod def _index_file_stat(ip: pathlib.Path) -> tuple[int, int] \| None` | Return the index file's `(mtime_ns, size)` signature, or None when it is missing. | INTERNAL |
| `_read_index_disk_rows` | `def _read_index_disk_rows(ip: pathlib.Path, key: str) -> dict[str, Any]` | Return the index rows currently on disk, reusing the cached copy while its stat signature is unchanged. | INTERNAL |
| `_load_index` | `def _load_index() -> None` | Load the active directory's index into the in-memory mirror. | INTERNAL |
| `_save_index` | `def _save_index() -> None` | Flush the active directory's index if anything changed. | INTERNAL |
| `_make_index_entry` | `def _make_index_entry(info: SessionInfo, preview: str='') -> dict[str, Any]` | Build one index row from a live session, carrying forward user-managed fields. | INTERNAL |
| `_index_add` | `def _index_add(info: SessionInfo, preview: str='') -> None` | Insert or replace a session's index row in the active directory; `firmiana-main` is never indexed. Zero-message sessions are removed from the index instead of being added. | INTERNAL |
| `_index_remove` | `def _index_remove(session_id: str) -> None` | Drop a session from the active directory's index mirror. | INTERNAL |
| `_bootstrap_index_from_disk` | `def _bootstrap_index_from_disk() -> None` | Thin wrapper delegating to `_reconcile_index_in_dir(self._get_sessions_dir())` (guarded by `_bootstrapped`); shared by every directory-based index query. Tombstoned ids never rebuild a row; any stale index row is dropped and leftover tombstoned folders are collected on bootstrap (retried on later startups if still locked). Sessions with turn files, `view.json`, or recoverable events are summarized through the canonical merged transcript loader. | INTERNAL |
| `_gc_orphan_shell` | `@staticmethod def _gc_orphan_shell(dir_path: str) -> None` | Delete an orphan session shell that holds no recoverable data. | INTERNAL |
| `_is_message_empty_shell` | `@staticmethod def _is_message_empty_shell(dir_path: str) -> bool` | Return True when a directory holds only zero-message shell artifacts (`meta.json`/`session.db`/runtime logs and an empty `files/`). | INTERNAL |
| `_prune_empty_session_entry` | `def _prune_empty_session_entry(session_id: str, sessions_dir: str) -> None` | Drop a zero-message session row and collect its legacy shell directory. | INTERNAL |
| `_save_session` | `def _save_session(info: SessionInfo) -> None` | Persist one session and refresh the index row it owns. Zero-message sessions are never written; any legacy shell for the id is pruned instead. | INTERNAL |
| `create_session` | `def create_session(config: EncreConfig \| None=None, session_id: str \| None=None, mode: Any=None) -> SessionInfo` | Create a brand-new in-memory session with a cloned tool registry; emits `created` activity after the sessions-changed callback. | PUBLIC |
| `_register_user_message_persist_hook` | `def _register_user_message_persist_hook(info: SessionInfo) -> None` | Attach an ``on_user_message_persisted`` handler that flushes the session. | INTERNAL |
| `get_live_session` | `def get_live_session(session_id: str) -> SessionInfo \| None` | Return the resident record from the active pool or any parked per-directory pool; required by cross-workspace cancel/stop/steer control paths. | PUBLIC |
| `index_entry` | `def index_entry(session_id: str) -> dict[str, Any] \| None` | Persisted index row for *session_id* from the current directory. | PUBLIC |
| `iter_sessions` | `def iter_sessions() -> list[SessionInfo]` | Return every resident session *record* from the active and parked directory pools, de-duplicated by session id. | PUBLIC |
| `get_execution_record` | `def get_execution_record(session_id: str) -> ExecutionRecord \| None` | Return the durable execution record guarding one session, or None when it is absent or unreadable. | PUBLIC |
| `is_execution_live` | `def is_execution_live(session_id: str) -> bool` | Report whether the session's durable execution is currently owned (live lease, live owner, or approval wait). | PUBLIC |
| `get_execution_run_id` | `def get_execution_run_id(session_id: str) -> str` | Return the run id of the session's durable execution record, or `""`. | PUBLIC |
| `get_session_state` | `def get_session_state(session_id: str) -> str` | Project the durable execution record onto the reported ``SessionState`` value; the stored state is only an advisory hint. | PUBLIC |
| `set_session_state` | `def set_session_state(session_id: str, new_state: SessionState) -> None` | Transition a resident session to a new state; when the value actually changes, emits `state:<value>` activity. | PUBLIC |
| `mark_session_event` | `def mark_session_event(session_id: str \| None) -> None` | Refresh the per-session event clock used by zombie detection. | PUBLIC |
| `sweep_zombie_sessions` | `def sweep_zombie_sessions(max_silence: float=ZOMBIE_SILENCE_SECONDS) -> list[str]` | Flag projected RUNNING sessions with a live durable record whose event stream has gone quiet as stale. | PUBLIC |
| `force_kill_session` | `def force_kill_session(session_id: str, timeout: float=5.0, *, finalize: bool=True) -> bool` | Kill a resident session run through the shared sync cancel helper `_cancel_session_runtime_sync(timeout=timeout, finalize=finalize, abort_inflight=True, settle_execution=True)`: thread-safe loop cancel (signals terminal abort events), scheduled `loop.abort_inflight()` to drop in-flight model HTTP request, bounded unwind, cancelled-turn finalize and durable execution settle to IDLE; `finalize` can be disabled when deleting. | PUBLIC |
| `cancel_execution` | `def cancel_execution(session_id: str, *, reason: str='cancelled') -> bool` | Force the durable execution record to terminal cancelled so orphaned/stuck runs cannot keep a session RUNNING. | PUBLIC |
| `schedule_cancel_finalization` | `def schedule_cancel_finalization(info: SessionInfo) -> None` | Thread-safe one-shot finalizer: uses the running loop or the cancelled task's loop, marshals task creation onto that loop with `call_soon_threadsafe`, waits the cancelled task, re-runs idempotent `_finalize_cancelled_turn`, and saves; skips cleanly when no running loop exists. | PUBLIC |
| `is_session_running` | `def is_session_running(session_id: str) -> bool` | Report whether a session has live work in flight, derived solely from `get_session_state` (durable projection). | PUBLIC |
| `has_session` | `def has_session(session_id: str) -> bool` | Report whether *session_id* is a live or persisted conversation session without creating one. | PUBLIC |
| `load_or_create_session` | `def load_or_create_session(session_id: str, config: EncreConfig \| None=None, mode: Any=None) -> SessionInfo` | Return the live session for *session_id*, loading it from disk if needed. Every resolution path funnels through `_apply_firmiana_identity`, so the dedicated `firmiana-main` session always carries `origin/channel="firmiana"` and, when its file is missing, is created fresh instead of aliasing another session. Cold loads reuse the bootstrapped in-memory index for the active sessions directory and skip the encrypted index rewrite when the session row is unchanged. | PUBLIC |
| `remove_session` | `async def remove_session(session_id: str) -> None` | Evict a resident session from its owning pool (active or parked workspace pool): cancel loop tree + run task (bounded wait), finalize/flush, save, then close the loop runtime. | PUBLIC |
| `_cancel_session_runtime` | `async def _cancel_session_runtime(info: SessionInfo, *, timeout: float=3.0, finalize: bool=True) -> None` | Single async session-stop teardown shared by eviction, user Stop, shutdown, pre-run/pre-retry cleanup and rollback/checkout rewinds: `loop.abort_inflight` (abort in-flight model request), signal loop/task cancel through `_cancel_session_runtime_sync` (no duplicated cancel code), bounded unwind wait, settle a timed-out durable execution to IDLE, optional cancelled-turn finalize (rewinds pass `finalize=False`), telemetry flush. | INTERNAL |
| `_cancel_session_runtime_sync` | `def _cancel_session_runtime_sync(info: Any, *, timeout: float=0.0, finalize: bool=False, abort_inflight: bool=False, settle_execution: bool=False) -> bool` | Single synchronous cancellation primitive shared by force-kill, disk deletion, desktop Stop, disconnect, rewind and router cancel paths: cancels immediately when already on the task's loop thread, otherwise marshals via `call_soon_threadsafe`; optional in-flight backend abort, bounded unwind wait, cancelled-turn finalization and durable execution settlement. | INTERNAL |
| `_close_session_runtime` | `async def _close_session_runtime(info: SessionInfo) -> None` | Release a session loop after its final save via idempotent `loop.aclose()`. | INTERNAL |
| `delete_session` | `async def delete_session(session_id: str) -> bool` | Canonical async delete used by every product delete path: `force_kill_session(finalize=False)` off-loop, close the live loop runtime (`_close_session_runtime`), then run `_delete_session_from_disk` in a worker thread. | PUBLIC |
| `_delete_session_from_disk` | `def _delete_session_from_disk(session_id: str) -> bool` | Low-level synchronous purge called by `delete_session` after runtime stop/close: cancel pending save, pop from active/parked pools, purge disk and derived stores, scrub every index and record the durable deleted-id marker. Never resurrects and never touches runtime cancellation itself. | INTERNAL |
| `archive_session` | `def archive_session(session_id: str) -> bool` | Hide a session from the normal sidebar by flagging it as archived. | PUBLIC |
| `unarchive_session` | `def unarchive_session(session_id: str) -> bool` | Restore a previously archived session to the normal listing paths. | PUBLIC |
| `_set_archived` | `def _set_archived(session_id: str, archived: bool) -> bool` | Core flag flip shared by :meth:`archive_session` and :meth:`unarchive_session`. | INTERNAL |
| `list_archived_sessions` | `def list_archived_sessions() -> list[dict[str, Any]]` | Return archived sessions across every sessions directory, excluding `firmiana-main`. | PUBLIC |
| `_all_sessions_dirs` | `def _all_sessions_dirs() -> list[str]` | Return every sessions directory that can hold desktop sessions. | INTERNAL |
| `rename_session` | `def rename_session(session_id: str, new_name: str, *, manual: bool=True) -> bool` | Rename a session by updating its display name in the index. | PUBLIC |
| `try_resume_most_recent` | `def try_resume_most_recent(config: EncreConfig \| None=None) -> SessionInfo \| None` | Resume the most recently active non-Firmiana session, or report that none exists. | PUBLIC |
| `touch` | `def touch(session_id: str) -> None` | Refresh the in-memory activity clock for a session. | PUBLIC |
| `active_count` | `@property def active_count() -> int` | Number of sessions resident in the active pool. | PUBLIC |
| `list_sessions` | `def list_sessions() -> list[dict[str, Any]]` | Return active-pool resident sessions as renderer-ready rows via the shared `_session_summary_row` builder. | PUBLIC |
| `list_all_resident_sessions` | `def list_all_resident_sessions() -> list[dict[str, Any]]` | Return summary rows for every resident session across active and parked pools using the same row builder. | PUBLIC |
| `oversight_activity_snapshot` | `def oversight_activity_snapshot(*, limit: int = 30) -> list[dict[str, Any]]` | Read-only snapshot of every other (non-Firmiana, non-archived) resident session for Firmiana oversight: `session_id`, `name`, `state`, `mode`, `channel`, `last_active`, `message_count`, `preview`, parsed `goal` from `session.metadata.active_goal` (`kind`, `title`, `total`, `done`, `complete`, `approved`, `pending[:6]`, `pending_count`, `updated_at`, `files[:6]`) and `recent` (last 2 non-synthetic user/assistant snippets ≤240 chars). Sorted running/awaiting-approval first, then with active goal, newest first; limit clamped 1–50. Registered as the Firmiana snapshot provider in `server/app.py`. | PUBLIC |
| `_oversight_text` | `@staticmethod def _oversight_text(content: Any) -> str` | Flatten one message content value (str/list/dict) to plain text. | INTERNAL |
| `_oversight_recent_messages` | `@classmethod def _oversight_recent_messages(session: Any) -> list[dict[str, str]]` | Last two non-synthetic user/assistant text snippets from the session transcript (best effort). | INTERNAL |
| `_session_summary_row` | `def _session_summary_row(info: SessionInfo) -> dict[str, Any] \| None` | Canonical resident-session row conversion and listing eligibility filters. | INTERNAL |
| `query_index` | `def query_index(include_archived: bool=False) -> list[dict[str, Any]]` | Return clean index rows for the active sessions directory via `query_index_for_dir`. | PUBLIC |
| `query_index_for_dir` | `def query_index_for_dir(sessions_dir: str, *, include_archived: bool=False, default_channel: str="normal") -> list[dict[str, Any]]` | Canonical directory-parameterized index query: runs `_reconcile_index_in_dir(sessions_dir)` (heals legacy `summary_version` rows, drops zero-message shells, collects tombstoned leftover folders, persists healed index) then `_project_index_rows`. Used identically for global, workspace and adapter directories. | PUBLIC |
| `cleanup_idle` | `async def cleanup_idle() -> int` | Evict IDLE sessions idle past the timeout across both the active pool and parked workspace pools. | PUBLIC |
| `acquire_slot` | `async def acquire_slot() -> bool` | Acquire a run slot, waiting at most 30 seconds. | PUBLIC |
| `release_slot` | `def release_slot() -> None` | Release a previously acquired run slot. | PUBLIC |
| `_save_session_async` | `async def _save_session_async(info: SessionInfo) -> None` | Persist a session off the event loop. | INTERNAL |
| `_schedule_save` | `def _schedule_save(info: SessionInfo) -> None` | Schedule a debounced save, coalescing rapid mutations of one session. | INTERNAL |
| `_cancel_pending_save` | `async def _cancel_pending_save(session_id: str) -> None` | Cancel a debounced save for ``session_id``, if one is queued. | INTERNAL |
| `_debounced_save` | `async def _debounced_save(sid: str, info: SessionInfo) -> None` | Wait out the debounce window, then persist the session once. | INTERNAL |
| `shutdown` | `async def shutdown() -> None` | Flush pending saves, cancel/finalize/save every session (active + parked) via the shared teardown, then close every loop runtime before exit. | PUBLIC |

