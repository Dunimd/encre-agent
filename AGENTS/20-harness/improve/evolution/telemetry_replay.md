# `harness/encre/improve/evolution/telemetry_replay.py`

**Purpose** — Cross-session telemetry replay into the strategy optimizer.

| Field | Value |
|---|---|
| Package | `encre.improve.evolution` |
| Size | 129 lines |
| Tag | — |
| `__all__` | replay_telemetry_into |
| Source | [telemetry_replay.py](../../../../harness/encre/improve/evolution/telemetry_replay.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `replay_telemetry_into` | function | `def replay_telemetry_into(optimizer: Any, *, max_sessions: int=DEFAULT_MAX_SESSIONS, max_events: int=DEFAULT_MAX_EVENTS, telemetry_dir: str \| Path \| None=None) -> dict[str, int]` | Replay persisted tool-call telemetry into *optimizer*. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_default_dir`, `_decode`

## Module constants

| Name | Value |
|---|---|
| `DEFAULT_MAX_SESSIONS` | `5` |
| `DEFAULT_MAX_EVENTS` | `2000` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `replay_telemetry_into` | `def replay_telemetry_into(optimizer: Any, *, max_sessions: int=DEFAULT_MAX_SESSIONS, max_events: int=DEFAULT_MAX_EVENTS, telemetry_dir: str \| Path \| None=None) -> dict[str, int]` | Replay persisted tool-call telemetry into *optimizer*. | EXPOSED |
| `_default_dir` | `def _default_dir() -> Path` | The recorder's own telemetry directory (single location). | INTERNAL |
| `_decode` | `def _decode(line: str) -> dict[str, Any] \| None` | Decode one JSONL line: decrypt first, plaintext fallback. | INTERNAL |
