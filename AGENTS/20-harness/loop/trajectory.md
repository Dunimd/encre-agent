# `harness/encre/loop/trajectory.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 223 lines |
| Tag | — |
| `__all__` | — |
| Source | [trajectory.py](../../../harness/encre/loop/trajectory.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TrajectoryRecorder` | class | `class TrajectoryRecorder` | Append-only JSONL recorder bound to one session directory. | PUBLIC |
| `load_events` | function | `def load_events(path: str \| Path) -> list[dict[str, Any]]` | Load all trajectory events from an ``events.jsonl`` file. | PUBLIC |
| `derive_messages` | function | `def derive_messages(events: Iterable[dict[str, Any]], upto_seq: int \| None=None, branch_id: str \| None=None) -> list[dict[str, Any]]` | Project model-visible messages from trajectory events. | PUBLIC |
| `iter_events` | function | `def iter_events(path: str \| Path) -> Iterator[dict[str, Any]]` | Stream trajectory events without materialising the whole file. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_CONTENT_PREVIEW_LIMIT`, `_preview`, `_preview_payload`

## Module constants

| Name | Value |
|---|---|
| `_CONTENT_PREVIEW_LIMIT` | `8000` |

## Classes

### `TrajectoryRecorder`

Visibility: **PUBLIC** · Append-only JSONL recorder bound to one session directory.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session_key: str) -> None` | Bind the recorder to a session's `StorePort` key (`<key>/events.jsonl`). | PUBLIC |
| `key` | `@property def key() -> str` | Store key of the underlying event log. | PUBLIC |
| `record` | `def record(event_type: str, **fields: Any) -> dict[str, Any] \| None` | Append one event; never raises (recording must not break the loop). | PUBLIC |
| `record_message` | `def record_message(message: dict[str, Any]) -> None` | Record a ``message.appended`` event from a session message dict. | PUBLIC |
| `on_session_event` | `def on_session_event(event_type: str, payload: Any) -> None` | Sink bound to ``session.trajectory_sink``. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `load_events` | `def load_events(path: str \| Path) -> list[dict[str, Any]]` | Load all trajectory events from an ``events.jsonl`` file. | PUBLIC |
| `derive_messages` | `def derive_messages(events: Iterable[dict[str, Any]], upto_seq: int \| None=None, branch_id: str \| None=None) -> list[dict[str, Any]]` | Project model-visible messages from trajectory events. | PUBLIC |
| `iter_events` | `def iter_events(path: str \| Path) -> Iterator[dict[str, Any]]` | Stream trajectory events without materialising the whole file. | PUBLIC |
