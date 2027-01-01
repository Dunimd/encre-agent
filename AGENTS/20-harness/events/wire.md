# `harness/encre/events/wire.py`

**Purpose** — No module docstring.

`WIRE_PROTOCOL_VERSION` is 3; `_project` maps `PromptCacheReported` onto the `prompt_cache` frame using `PromptCacheReported.to_payload()`.

| Field | Value |
|---|---|
| Package | `harness.encre.events` |
| Size | 539 lines |
| Tag | — |
| `__all__` | WIRE_PROTOCOL_VERSION, REVIEW_PREFIX, SPEC_DATA_PREFIX, TOOL_RESULT_TRUNCATION_SUFFIX, TOOL_RESULT_WIRE_LIMIT, SessionSnapshot, SnapshotNeed, WireFrame, project_event, session_snapshot_need |
| Source | [wire.py](../../../harness/encre/events/wire.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `WireFrame` | class | `class WireFrame` | A projected wire message: ``{"type": name, **payload}``. | EXPOSED |
| `SessionSnapshot` | class | `class SessionSnapshot` | Session-derived extras required by the snapshot-bearing frames. | EXPOSED |
| `SnapshotNeed` | class | `class SnapshotNeed` | What a frame requires from the session snapshot. | EXPOSED |
| `session_snapshot_need` | function | `def session_snapshot_need(event: Any) -> SnapshotNeed` | Return what ``event`` needs from the session snapshot. | EXPOSED |
| `project_event` | function | `def project_event(event: Any, *, session_id: str \| None=None, snapshot: SessionSnapshot \| None=None) -> WireFrame \| None` | Project one agent event onto its wire frame. | EXPOSED |

The `retry` branch tests `isinstance(event, RetryObservation)` from
`encre.events.retry`, the canonical record exposed directly through the
`AgentEvent` union; the frame fields are unchanged.

## Internal-only symbols

Do not import these across components: `_project`, `_project_system_message`

## Module constants

| Name | Value |
|---|---|
| `TOOL_RESULT_WIRE_LIMIT` | `100000` |
| `TOOL_RESULT_TRUNCATION_SUFFIX` | `'\n... (truncated)'` |
| `SPEC_DATA_PREFIX` | `'__spec_data__:'` |
| `REVIEW_PREFIX` | `'__review__:'` |

## Classes

### `WireFrame`

Visibility: **EXPOSED** · A projected wire message: ``{"type": name, **payload}``.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `payload` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_message` | `def to_message() -> dict[str, Any]` | Return the frame as the flat ``{"type": ..., **payload}`` mapping. | PUBLIC |

### `SessionSnapshot`

Visibility: **EXPOSED** · Session-derived extras required by the snapshot-bearing frames.

| Field | Type | Default |
|---|---|---|
| `renderer_messages` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `tail_message` | `dict[str, Any] \| None` | `None` |
| `plan_items` | `Any` | `None` |
| `artifacts` | `Any` | `None` |
| `references` | `Any` | `None` |

### `SnapshotNeed`

Visibility: **EXPOSED** · What a frame requires from the session snapshot.

| Field | Type | Default |
|---|---|---|
| `required` | `bool` | `False` |
| `renderer_history` | `bool` | `False` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `session_snapshot_need` | `def session_snapshot_need(event: Any) -> SnapshotNeed` | Return what ``event`` needs from the session snapshot. | EXPOSED |
| `project_event` | `def project_event(event: Any, *, session_id: str \| None=None, snapshot: SessionSnapshot \| None=None) -> WireFrame \| None` | Project one agent event onto its wire frame. | EXPOSED |

## Core hardening (2026-12-27)

- Wire projection continues to import the canonical `RetryObservation` re-exported by `encre.events.retry` from `encre.utils.types`; the class shape and wire frame payload are unchanged.
- `permission_request` frames always include `escalation` (bool) and `justification` (str) derived from the `PermissionRequest` event; non-escalation requests carry `false` / `""`.
