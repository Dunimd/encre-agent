# `harness/encre/loop/trajectory.py`

**Purpose** — Append-only trajectory event stream (`events.jsonl`) with format-versioned lossless message payloads (v2) for transcript replay and recovery.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 300 lines |
| Tag | — |
| `__all__` | — |
| Source | [trajectory.py](../../../harness/encre/loop/trajectory.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TrajectoryRecorder` | class | `class TrajectoryRecorder` | Append-only JSONL recorder bound to one session directory. | PUBLIC |
| `load_events` | function | `def load_events(path: str \| Path) -> list[dict[str, Any]]` | Load all trajectory events from an ``events.jsonl`` file. | PUBLIC |
| `read_store_events` | function | `def read_store_events(session_key: str) -> list[dict[str, Any]]` | Load trajectory events for *session_key* through the StorePort seam. | PUBLIC |
| `derive_sandbox_posture` | function | `def derive_sandbox_posture(events: Iterable[dict[str, Any]]) -> str \| None` | Fold the event stream to the latest logged sandbox posture, if any. | PUBLIC |
| `derive_messages` | function | `def derive_messages(events: Iterable[dict[str, Any]], upto_seq: int \| None=None, branch_id: str \| None=None) -> list[dict[str, Any]]` | Project model-visible messages from trajectory events; v2 events replay the full `message` payload, legacy v1 events fall back to preview fields. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_CONTENT_PREVIEW_LIMIT`, `_preview`, `_preview_payload`, `_message_payload`

## Module constants

| Name | Value |
|---|---|
| `_CONTENT_PREVIEW_LIMIT` | `8000` |
| `EVENT_SANDBOX_POSTURE` | `sandbox.posture` |
| `TRAJECTORY_FORMAT_VERSION` | `2` |

## Classes

### `TrajectoryRecorder`

Visibility: **PUBLIC** · Append-only JSONL recorder bound to one session directory.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session_key: str) -> None` | Bind the recorder to a session's `StorePort` key (`<key>/events.jsonl`). | PUBLIC |
| `key` | `@property def key() -> str` | Store key of the underlying event log. | PUBLIC |
| `record` | `def record(event_type: str, **fields: Any) -> dict[str, Any] \| None` | Append one event stamped with `format_version`; never raises (recording must not break the loop). | PUBLIC |
| `record_message` | `def record_message(message: dict[str, Any]) -> None` | Record a `message.appended` event with legacy preview fields plus the complete dehydrated message under `message` (format v2). | PUBLIC |
| `on_session_event` | `def on_session_event(event_type: str, payload: Any) -> None` | Sink bound to ``session.trajectory_sink``. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `load_events` | `def load_events(path: str \| Path) -> list[dict[str, Any]]` | Load all trajectory events from an ``events.jsonl`` file. | PUBLIC |
| `derive_messages` | `def derive_messages(events: Iterable[dict[str, Any]], upto_seq: int \| None=None, branch_id: str \| None=None) -> list[dict[str, Any]]` | Project model-visible messages from trajectory events. | PUBLIC |
