# `core/encre_agent/server/datacenter.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.server` |
| Size | 1521 lines |
| Tag | — |
| `__all__` | — |
| Source | [datacenter.py](../../../core/encre_agent/server/datacenter.py) |

## Firmiana history exclusion

`_rows_for_sessions()` skips `firmiana-main` by id even when an older index row still
labels it `normal`, and also excludes the `firmiana` channel.

## Module roots

The `logs` category publishes the evolution state as **two** roots: `data/evolution`
(learner state, answer lessons, snapshots) and `data/memory/evolution` (probation,
snapshot, dream report, competence, arbitration ledger). Both are needed —
the second is where most of the learning state actually lives.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `survey` | function | `def survey() -> dict[str, Any]` | Scan the data root and return per-category / per-module statistics. | PUBLIC |
| `module_rows` | function | `def module_rows(module_id: str) -> dict[str, Any]` | Serve one module's records for the data-center module page. | PUBLIC |
| `session_trace` | function | `def session_trace(sid: str, turn: int \| None=None) -> dict[str, Any]` | Serve one session's conversation trace, read-only and verbatim. | PUBLIC |

## Workspace message figures

`_rows_for_workspaces()` never scans the `workspaces/<id>` directory. It groups the rows
`_sessions_cached()` already accepted by the normalized workspace path (`\`→`/`, trailing
slash dropped) and reports the **sum of real message counts**, so a workspace whose tree
only holds never-used session shells reports `0`. `updated` is the newest activity among
those conversations. Both the sessions and the workspaces page therefore read one
projection (`_sessions_cached`, TTL `_CACHE_TTL`) and can never disagree.

## Session authority

Which directories count as conversations is not decided here: `_rows_for_sessions()`
projects `encre_agent.session_inventory.iter_session_records()`, the same authority behind the
workspace list's `session_count` in Settings and the sidebar. Empty shells, temp chats,
machine-initiated channels and autonomy self-runs are dropped there once, for every
surface.

## Record stores and owners

`subagents` and `autohistory` are two-level pages: the module page opens on the **owners**
and drills into one owner's records, so every row carries an owner.

- `_rows_for_subagents()` reads `sub_agents/<sid>/` directly — `turn_NNNN.json` files
  (decrypted by `_read_turn_messages`), `name` = the first user message of turn 0, and
  `meta.json` (encrypted, via `encre_agent.secure_io.read_json`) for
  `metadata.parent_session_id`. That parent id becomes `owner`; `owner_name` comes from
  `_session_names()`, the id→name map built from the already-cached session rows. Runs
  saved before the loop stamped that key keep `owner == ""` and are grouped as unknown —
  never attributed to a guessed agent.
- Machine-initiated runs are excluded: the run's `metadata` goes through
  `encre_agent.session_inventory.is_autonomy_session_meta()`, the same rule the sessions list uses, so
  autonomy heartbeats and Firmiana's own maintenance (which write into `sub_agents/` too) never
  appear as delegated runs.
- `_rows_for_autohistory()` reads the durable run ledger
  (`<data>/execution/<sha256>.json`) through `ExecutionKernel.list_records()` and keeps only
  `kind == "scheduler_run"` records, projected with
  `encre.scheduler_models.JobExecution.from_record` — the same projection the automation
  panel uses. `owner` is the job id (falling back to the stored name, then the execution id)
  so a deleted task still groups its own history; other ledger kinds (DAG runs) are not
  this module's records.
- `survey()` counts `autohistory` over the `execution/` tree: the legacy
  `runtime/automation_history.json` is migrated and deleted by the scheduler, so counting
  that file would report a permanent zero. The tree also holds other execution kinds, so the
  figure is an upper bound on the row count.

## Internal-only symbols

Do not import these across components: `_CACHE_TTL`, `_MAX_ENTRIES`, `_walk_stats`, `_dir_tree_stats`, `_file_stats`, `_module`, `_survey_uncached`, `_BROWSER_DIR_NAME`, `_MAX_ROWS`, `_PASSWORD_MASK`, `_load_browser_key`, `_load_browser_json`, `_rows_for_cookies`, `_rows_for_history`, `_flatten_bookmark_node`, `_rows_for_bookmarks`, `_rows_for_logins`, `_rows_for_storage`, `_BROWSER_ROW_READERS`, `_iter_sessions_stores`, `_session_source_fields`, `_rows_for_sessions`, `_sessions_cached`, `_rows_for_workspaces`, `_SUBAGENT_TURN_RE`, `_TASK_CLIP`, `_RESULT_CLIP`, `_session_names`, `_first_user_text`, `_rows_for_subagents`, `_rows_for_autohistory`, `_ROW_READERS`, `_SESSION_ID_RE`, `_TRACE_PREVIEW_CLIP`, `_TRACE_CONTENT_CLIP`, `_TRACE_MAX_TURNS`, `_TRACE_EVENT_PREVIEW_CLIP`, `_TRACE_MAX_EVENTS`, `_CRASH_TOMBSTONE_PREFIX`, `_TOOL_ERROR_PREFIXES`, `_find_session_dir`, `_read_turn_messages`, `_message_text`, `_tool_call_items`, `_tool_errored`, `_clip_blocks`, `_trace_turn_events`, `_trace_signature`

## Module constants

| Name | Value |
|---|---|
| `_CACHE_TTL` | `5.0` |
| `_MAX_ENTRIES` | `50000` |
| `_BROWSER_DIR_NAME` | `'browser'` |
| `_MAX_ROWS` | `5000` |
| `_SUBAGENT_TURN_RE` | `re.compile('^turn_\\d{4}\\.json$')` |
| `_TASK_CLIP` | `160` |
| `_RESULT_CLIP` | `240` |
| `_PASSWORD_MASK` | `'••••••••'` |
| `_BROWSER_ROW_READERS` | `{'logins': _rows_for_logins, 'cookies': _rows_for_cookies, 'storage': _rows_for_storage, 'bookmarks': _rows_for_bookmark…` |
| `_ROW_READERS` | `{**_BROWSER_ROW_READERS, 'sessions': _sessions_cached, 'workspaces': _rows_for_workspaces, 'subagents': _rows_for_subagents, 'autohistory': _rows_for_autohistory}` |
| `_SESSION_ID_RE` | `re.compile('^[0-9a-fA-F][0-9a-zA-Z-]{7,63}$')` |
| `_TRACE_PREVIEW_CLIP` | `160` |
| `_TRACE_CONTENT_CLIP` | `100000` |
| `_TRACE_MAX_TURNS` | `500` |
| `_TRACE_EVENT_PREVIEW_CLIP` | `100` |
| `_TRACE_MAX_EVENTS` | `3000` |
| `_CRASH_TOMBSTONE_PREFIX` | `'[Tool execution was interrupted by a crash'` |
| `_TOOL_ERROR_PREFIXES` | `('Error', 'Traceback (most recent call last)', _CRASH_TOMBSTONE_PREFIX)` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_walk_stats` | `def _walk_stats(path: Path) -> tuple[int, int]` | Return ``(files, bytes)`` for *path*, recursing into subdirectories. | INTERNAL |
| `_dir_tree_stats` | `def _dir_tree_stats(path: Path) -> tuple[int, int]` | Return ``(child_dirs, bytes)`` for a directory-shaped store in one pass. | INTERNAL |
| `_file_stats` | `def _file_stats(path: Path) -> tuple[int, int]` | Return ``(1, size)`` for an existing file, else ``(0, 0)``. | INTERNAL |
| `_module` | `def _module(mid: str, paths: list[tuple[Path, str]]) -> dict[str, Any]` | Aggregate one module over its on-disk locations. | INTERNAL |
| `survey` | `def survey() -> dict[str, Any]` | Scan the data root and return per-category / per-module statistics. | PUBLIC |
| `_survey_uncached` | `def _survey_uncached() -> dict[str, Any]` | The uncached body of :func:`survey` (same scan, same contract). | INTERNAL |
| `_load_browser_key` | `def _load_browser_key(key_path: Path) -> bytes` | Load the browser AES sub-key, healing the file to the shared contract. | INTERNAL |
| `_load_browser_json` | `def _load_browser_json(root: Path, filename: str) -> Any` | Decrypt one browser ``*.enc`` store and parse its JSON payload. | INTERNAL |
| `_rows_for_cookies` | `def _rows_for_cookies(root: Path) -> list[dict[str, Any]]` | Project the cookie store into presentation rows. | INTERNAL |
| `_rows_for_history` | `def _rows_for_history(root: Path) -> list[dict[str, Any]]` | Project the visit history store into presentation rows. | INTERNAL |
| `_flatten_bookmark_node` | `def _flatten_bookmark_node(node: Any, folder: str, out: list[dict[str, Any]]) -> None` | Depth-first flatten of a Chrome bookmark tree into URL rows. | INTERNAL |
| `_rows_for_bookmarks` | `def _rows_for_bookmarks(root: Path) -> list[dict[str, Any]]` | Flatten every top-level bookmark root into presentation rows. | INTERNAL |
| `_rows_for_logins` | `def _rows_for_logins(root: Path) -> list[dict[str, Any]]` | Login credentials. Password values are masked *in core*: the real | INTERNAL |
| `_rows_for_storage` | `def _rows_for_storage(root: Path) -> list[dict[str, Any]]` | Project the local-storage store into key/value rows. | INTERNAL |
| `_iter_sessions_stores` | `def _iter_sessions_stores(root: Path) -> Any` | Yield every sessions directory that can hold desktop sessions. | INTERNAL |
| `_session_source_fields` | `def _session_source_fields(source: Any) -> tuple[str, str]` | Project a gateway ``SessionSource`` bag into display fields. | INTERNAL |
| `_rows_for_sessions` | `def _rows_for_sessions(root: Path) -> list[dict[str, Any]]` | Project every session store into presentation rows (via `encre_agent.session_inventory`). | INTERNAL |
| `_sessions_cached` | `def _sessions_cached(root: Path) -> list[dict[str, Any]]` | Every session row, replayed from the TTL cache while it is warm. | INTERNAL |
| `_rows_for_workspaces` | `def _rows_for_workspaces(root: Path) -> list[dict[str, Any]]` | Project every registered workspace into one session-list row, carrying the messages its sessions really hold. | INTERNAL |
| `module_rows` | `def module_rows(module_id: str) -> dict[str, Any]` | Serve one module's records for the data-center module page. | PUBLIC |
| `_session_names` | `def _session_names(root: Path) -> dict[str, str]` | Map every known session id to its display name. | INTERNAL |
| `_first_user_text` | `def _first_user_text(messages: list[dict[str, Any]]) -> str` | Return the first user message's text, flattened and clipped. | INTERNAL |
| `_rows_for_subagents` | `def _rows_for_subagents(root: Path) -> list[dict[str, Any]]` | Project every persisted sub-agent run into one table row. | INTERNAL |
| `_rows_for_autohistory` | `def _rows_for_autohistory(root: Path) -> list[dict[str, Any]]` | Project every settled scheduler firing into one automation-history row. | INTERNAL |
| `_find_session_dir` | `def _find_session_dir(root: Path, sid: str) -> Path \| None` | Locate one session's directory across every sessions store, including `<data>/sub_agents/<sid>`. | INTERNAL |
| `_read_turn_messages` | `def _read_turn_messages(fpath: Path) -> list[dict[str, Any]]` | Read and decode one ``turn_NNNN.json`` file. | INTERNAL |
| `_message_text` | `def _message_text(content: Any) -> str` | The plain text of a message body (mirrors the search reader). | INTERNAL |
| `_tool_call_items` | `def _tool_call_items(msg: dict[str, Any]) -> list[dict[str, Any]]` | Project a message's ``tool_calls`` into the trace's wire shape. | INTERNAL |
| `_tool_errored` | `def _tool_errored(text: str) -> bool` | Display-only failure flag for a tool result's text. | INTERNAL |
| `_clip_blocks` | `def _clip_blocks(content: list[Any]) -> list[dict[str, Any]]` | Pass a block-form content list through, minus the heavy payloads. | INTERNAL |
| `_trace_turn_events` | `def _trace_turn_events(turn_index: int, msgs: list[dict[str, Any]]) -> list[dict[str, Any]]` | Project one turn's messages into the trace's flat event stream. | INTERNAL |
| `_trace_signature` | `def _trace_signature(sid: str, d: Path, turn_files: list[Path]) -> tuple[str, float, tuple[tuple[str, int], ...]]` | Build the invalidation signature for one session's cached overview. | INTERNAL |
| `session_trace` | `def session_trace(sid: str, turn: int \| None=None) -> dict[str, Any]` | Serve one session's conversation trace, read-only and verbatim. | PUBLIC |
