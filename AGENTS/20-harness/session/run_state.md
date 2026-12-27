# `harness/encre/session/run_state.py`

**Purpose** — Serializable HITL RunState with cross-process persistence (SPEC G.1/G.2).

| Field | Value |
|---|---|
| Package | `harness.encre.session` |
| Size | 252 lines |
| Tag | — |
| `__all__` | RUN_STATE_SCHEMA_VERSION, RunState, clear_run_state, list_pending_run_states, load_run_state, run_state_path, save_run_state |
| Source | [run_state.py](../../../harness/encre/session/run_state.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `RunState` | class | `class RunState` | Self-contained snapshot of a suspended agent run. | PUBLIC |
| `run_state_path` | function | `def run_state_path(session_id: str, *, base_dir: str \| os.PathLike[str] \| None=None) -> str` |  | PUBLIC |
| `save_run_state` | function | `def save_run_state(state: RunState, *, base_dir: str \| os.PathLike[str] \| None=None) -> str` | Atomically persist ``state`` through ``capabilities.fs.atomic_write``. | PUBLIC |
| `load_run_state` | function | `def load_run_state(session_id_or_path: str \| os.PathLike[str], *, base_dir: str \| os.PathLike[str] \| None=None) -> RunState \| None` | Load a persisted RunState by session id or explicit ``.json`` file path. | PUBLIC |
| `clear_run_state` | function | `def clear_run_state(session_id: str, *, base_dir: str \| os.PathLike[str] \| None=None) -> bool` |  | PUBLIC |
| `list_pending_run_states` | function | `def list_pending_run_states(*, base_dir: str \| os.PathLike[str] \| None=None) -> list[RunState]` | Return persisted RunStates that still have unsettled pending tool calls. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_json_safe`, `_safe_session_key`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger(__name__)` |
| `RUN_STATE_SCHEMA_VERSION` | `1` |

## Classes

### `RunState`

Visibility: **PUBLIC** · Self-contained snapshot of a suspended agent run.

| Field | Type | Default |
|---|---|---|
| `run_id` | `str` | ```` |
| `session_id` | `str` | ```` |
| `active_branch_id` | `str` | `''` |
| `schema_version` | `int` | `RUN_STATE_SCHEMA_VERSION` |
| `created_at` | `float` | `field(default_factory=time.time)` |
| `status` | `str` | `'waiting_permission'` |
| `pending_tool_calls` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `completed_tool_results` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `messages_snapshot` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `mode` | `str` | `''` |
| `budget_state` | `dict[str, Any]` | `field(default_factory=dict)` |
| `permission_mode` | `str` | `''` |
| `workspace` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `to_json` | `def to_json(*, indent: int \| None=None) -> str` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> RunState` |  | PUBLIC |
| `from_json` | `@classmethod def from_json(text: str) -> RunState` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `run_state_path` | `def run_state_path(session_id: str, *, base_dir: str \| os.PathLike[str] \| None=None) -> str` |  | PUBLIC |
| `save_run_state` | `def save_run_state(state: RunState, *, base_dir: str \| os.PathLike[str] \| None=None) -> str` | Atomically persist ``state`` through ``capabilities.fs.atomic_write``. | PUBLIC |
| `load_run_state` | `def load_run_state(session_id_or_path: str \| os.PathLike[str], *, base_dir: str \| os.PathLike[str] \| None=None) -> RunState \| None` | Load a persisted RunState by session id or explicit ``.json`` file path. | PUBLIC |
| `clear_run_state` | `def clear_run_state(session_id: str, *, base_dir: str \| os.PathLike[str] \| None=None) -> bool` |  | PUBLIC |
| `list_pending_run_states` | `def list_pending_run_states(*, base_dir: str \| os.PathLike[str] \| None=None) -> list[RunState]` | Return persisted RunStates that still have unsettled pending tool calls. | PUBLIC |
