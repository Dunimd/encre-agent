# `core/encre_agent/server/session_manager.py`

**Purpose** — Session authority for live agents, encrypted per-turn transcripts, and the derived session index.

| Field | Value |
|---|---|
| Package | `core.encre_agent.server` |
| Size | 3065 lines |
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

Do not import these across components: `_migrate_misplaced_files`, `_is_autonomy_session_meta`, `_create_default_tool_registry`, `_get_shared_default_tool_registry`, `_clone_tool_registry`, `_wait_for_agent_exit`

## Module constants

| Name | Value |
|---|---|
| `FIRMIANA_SESSION_ID` | `'firmiana-main'` |
| `ZOMBIE_SILENCE_SECONDS` | `60.0` |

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
| `notify_session_completed` | `def notify_session_completed() -> None` | Notify subscribers that an agent run has finished and its session was saved. | PUBLIC |
| `_fire_sessions_changed` | `def _fire_sessions_changed() -> None` | Dispatch to every registered change callback, isolating failures. | INTERNAL |
| `_get_sessions_dir` | `def _get_sessions_dir() -> str` | Return the active sessions directory, creating and loading it lazily. | INTERNAL |
| `_switch_sessions_dir` | `async def _switch_sessions_dir(_dir: pathlib.Path) -> None` | Rebind session storage to *dir* without stopping any running agent. | INTERNAL |
| `set_workspace` | `async def set_workspace(ws_id: str \| None) -> None` | Switch session storage to a workspace directory, or back to the global directory. | PUBLIC |
| `_index_path` | `def _index_path() -> pathlib.Path` | Return the on-disk path of the active directory's ``index.json``. | INTERNAL |
| `_session_dir_path` | `def _session_dir_path(session_id: str) -> pathlib.Path` | Resolve the on-disk directory of one session, searching past the active pool. | INTERNAL |
| `_find_session_dir_anywhere` | `def _find_session_dir_anywhere(session_id: str, current_sessions_dir: str) -> str \| None` | Locate a session directory across every workspace and the global directory. | INTERNAL |
| `_load_index_for_dir` | `def _load_index_for_dir(sessions_dir: str) -> dict[str, Any]` | Read one directory's encrypted index without touching the active mirror. | INTERNAL |
| `_save_index_for_dir` | `def _save_index_for_dir(sessions_dir: str, index: dict[str, Any], *, preserve_disk_rows: bool=False) -> None` | Write one directory's index as an encrypted, compacted JSON blob. Skips textually identical rewrites (sha256 digest + stat guard) and replays the cached disk row map instead of re-reading the index. | INTERNAL |
| `_index_file_stat` | `@staticmethod def _index_file_stat(ip: pathlib.Path) -> tuple[int, int] \| None` | Return the index file's `(mtime_ns, size)` signature, or None when it is missing. | INTERNAL |
| `_read_index_disk_rows` | `def _read_index_disk_rows(ip: pathlib.Path, key: str) -> dict[str, Any]` | Return the index rows currently on disk, reusing the cached copy while its stat signature is unchanged. | INTERNAL |
| `_load_index` | `def _load_index() -> None` | Load the active directory's index into the in-memory mirror. | INTERNAL |
| `_purge_temp_chat_leftovers` | `def _purge_temp_chat_leftovers() -> None` | Remove ephemeral session directories and index rows left by a previous run. | INTERNAL |
| `_save_index` | `def _save_index() -> None` | Flush the active directory's index if anything changed. | INTERNAL |
| `_make_index_entry` | `def _make_index_entry(info: SessionInfo, preview: str='') -> dict[str, Any]` | Build one index row from a live session, carrying forward user-managed fields. | INTERNAL |
| `_index_add` | `def _index_add(info: SessionInfo, preview: str='') -> None` | Insert or replace a session's index row in the active directory; `firmiana-main` is never indexed. | INTERNAL |
| `_index_remove` | `def _index_remove(session_id: str) -> None` | Drop a session from the active directory's index mirror. | INTERNAL |
| `_extract_preview_from_messages` | `@staticmethod def _extract_preview_from_messages(messages: list[dict[str, Any]]) -> str` | Derive a sidebar preview from a raw transcript. | INTERNAL |
| `_bootstrap_index_from_disk` | `def _bootstrap_index_from_disk() -> None` | Reconcile the active directory's index against the real directory listing; remove `firmiana-main` rows without deleting its transcript directory. | INTERNAL |
| `_gc_orphan_shell` | `@staticmethod def _gc_orphan_shell(dir_path: str) -> None` | Delete an orphan session shell that holds no recoverable data. | INTERNAL |
| `_save_session` | `def _save_session(info: SessionInfo) -> None` | Persist one session and refresh the index row it owns. | INTERNAL |
| `create_session` | `def create_session(config: EncreConfig \| None=None, session_id: str \| None=None, mode: Any=None) -> SessionInfo` | Create a brand-new in-memory session with a cloned tool registry. | PUBLIC |
| `_register_user_message_persist_hook` | `def _register_user_message_persist_hook(info: SessionInfo) -> None` | Attach an ``on_user_message_persisted`` handler that flushes the session. | INTERNAL |
| `get_session` | `def get_session(session_id: str) -> SessionInfo \| None` | Return the live in-memory record for a session, or ``None``. | PUBLIC |
| `index_entry` | `def index_entry(session_id: str) -> dict[str, Any] \| None` | Persisted index row for *session_id* from the current directory. | PUBLIC |
| `iter_sessions` | `def iter_sessions() -> list[SessionInfo]` | Return every resident session *record* from the active and parked directory pools, de-duplicated by session id. | PUBLIC |
| `get_execution_record` | `def get_execution_record(session_id: str) -> ExecutionRecord \| None` | Return the durable execution record guarding one session, or None when it is absent or unreadable. | PUBLIC |
| `is_execution_live` | `def is_execution_live(session_id: str) -> bool` | Report whether the session's durable execution is currently owned (live lease, live owner, or approval wait). | PUBLIC |
| `get_execution_run_id` | `def get_execution_run_id(session_id: str) -> str` | Return the run id of the session's durable execution record, or `""`. | PUBLIC |
| `get_session_state` | `def get_session_state(session_id: str) -> str` | Project the durable execution record onto the reported ``SessionState`` value; the stored state is only an advisory hint. | PUBLIC |
| `set_session_state` | `def set_session_state(session_id: str, new_state: SessionState) -> None` | Transition a resident session to a new state. | PUBLIC |
| `mark_session_event` | `def mark_session_event(session_id: str \| None) -> None` | Refresh the per-session event clock used by zombie detection. | PUBLIC |
| `sweep_zombie_sessions` | `def sweep_zombie_sessions(max_silence: float=ZOMBIE_SILENCE_SECONDS) -> list[str]` | Flag projected RUNNING sessions with a live durable record whose event stream has gone quiet as stale. | PUBLIC |
| `force_kill_session` | `def force_kill_session(session_id: str, timeout: float=5.0) -> bool` | Kill a resident session's run through the unified cancel chain. | PUBLIC |
| `schedule_cancel_finalization` | `def schedule_cancel_finalization(info: SessionInfo) -> None` | Delegate a one-shot task that closes the interrupted turn's history. | PUBLIC |
| `is_session_running` | `def is_session_running(session_id: str) -> bool` | Report whether a session has live work in flight, derived solely from `get_session_state` (durable projection). | PUBLIC |
| `has_session` | `def has_session(session_id: str) -> bool` | Report whether *session_id* is a live or persisted conversation session without creating one. | PUBLIC |
| `load_or_create_session` | `def load_or_create_session(session_id: str, config: EncreConfig \| None=None, mode: Any=None) -> SessionInfo` | Return the live session for *session_id*, loading it from disk if needed. Every resolution path funnels through `_apply_firmiana_identity`, so the dedicated `firmiana-main` session always carries `origin/channel="firmiana"` and, when its file is missing, is created fresh instead of aliasing another session. | PUBLIC |
| `remove_session` | `async def remove_session(session_id: str) -> None` | Evict a session from memory after cancelling its run and flushing it. | PUBLIC |
| `delete_session_from_disk` | `def delete_session_from_disk(session_id: str) -> bool` | Physically delete a session from memory, disk, and every index, and durably record the id in each sessions directory's `.deleted-ids.json` marker so a failed directory purge can never resurrect it via the disk bootstrap. | PUBLIC |
| `archive_session` | `def archive_session(session_id: str) -> bool` | Hide a session from the normal sidebar by flagging it as archived. | PUBLIC |
| `unarchive_session` | `def unarchive_session(session_id: str) -> bool` | Restore a previously archived session to the normal listing paths. | PUBLIC |
| `_set_archived` | `def _set_archived(session_id: str, archived: bool) -> bool` | Core flag flip shared by :meth:`archive_session` and :meth:`unarchive_session`. | INTERNAL |
| `list_archived_sessions` | `def list_archived_sessions() -> list[dict[str, Any]]` | Return archived sessions across every sessions directory, excluding `firmiana-main`. | PUBLIC |
| `_all_sessions_dirs` | `def _all_sessions_dirs() -> list[str]` | Return every sessions directory that can hold desktop sessions. | INTERNAL |
| `rename_session` | `def rename_session(session_id: str, new_name: str, *, manual: bool=True) -> bool` | Rename a session by updating its display name in the index. | PUBLIC |
| `try_resume_most_recent` | `def try_resume_most_recent(config: EncreConfig \| None=None) -> SessionInfo \| None` | Resume the most recently active non-Firmiana session, or report that none exists. | PUBLIC |
| `touch` | `def touch(session_id: str) -> None` | Refresh the in-memory activity clock for a session. | PUBLIC |
| `active_count` | `@property def active_count() -> int` | Number of sessions resident in the active pool. | PUBLIC |
| `list_sessions` | `def list_sessions() -> list[dict[str, Any]]` | Return resident sessions as renderer-ready rows, excluding `firmiana-main`. | PUBLIC |
| `query_index` | `def query_index(include_archived: bool=False) -> list[dict[str, Any]]` | Return all sessions known from the on-disk index, excluding `firmiana-main`. | PUBLIC |
| `cleanup_idle` | `async def cleanup_idle() -> int` | Evict in-memory sessions that have been idle past the timeout. | PUBLIC |
| `acquire_slot` | `async def acquire_slot() -> bool` | Acquire a run slot, waiting at most 30 seconds. | PUBLIC |
| `release_slot` | `def release_slot() -> None` | Release a previously acquired run slot. | PUBLIC |
| `_save_session_async` | `async def _save_session_async(info: SessionInfo) -> None` | Persist a session off the event loop. | INTERNAL |
| `_schedule_save` | `def _schedule_save(info: SessionInfo) -> None` | Schedule a debounced save, coalescing rapid mutations of one session. | INTERNAL |
| `_cancel_pending_save` | `async def _cancel_pending_save(session_id: str) -> None` | Cancel a debounced save for ``session_id``, if one is queued. | INTERNAL |
| `_debounced_save` | `async def _debounced_save(sid: str, info: SessionInfo) -> None` | Wait out the debounce window, then persist the session once. | INTERNAL |
| `shutdown` | `async def shutdown() -> None` | Flush pending saves and persist every session before the process exits. | PUBLIC |

