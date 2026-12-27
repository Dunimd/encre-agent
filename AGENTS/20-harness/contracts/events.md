# `harness/encre/contracts/events.py`

**Purpose** — Canonical, versioned event envelope.

| Field | Value |
|---|---|
| Package | `harness.encre.contracts` |
| Size | 279 lines |
| Tag | — |
| `__all__` | EventClass, EventEnvelope, classify_event, new_envelope |
| Source | [events.py](../../../harness/encre/contracts/events.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EventClass` | enum | `class EventClass(StrEnum)` | Coarse class of one event on the unified observation stream. | EXPOSED |
| `EventEnvelope` | class | `class EventEnvelope` | A versioned, JSON-native event record. | EXPOSED |
| `classify_event` | function | `def classify_event(kind: str) -> EventClass` | Return the :class:`EventClass` for ``kind``. | EXPOSED |
| `new_envelope` | function | `def new_envelope(kind: str, *, payload: dict[str, Any] \| None=None, session_id: str='', turn: int=0, trace_id: str='', refs: list[str] \| None=None, ts: float \| None=None) -> EventEnvelope` | Create an unpublished envelope with a fresh id and timestamp. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_LIFECYCLE_KINDS`, `_METRICS_KINDS`, `_LIFECYCLE_PREFIXES`, `_ENVELOPE_FIELDS`, `_json_safe`

## Module constants

| Name | Value |
|---|---|
| `_ENVELOPE_FIELDS` | `frozenset({'schema_version', 'seq', 'ts', 'kind', 'session_id', 'turn', 'trace_id', 'event_id', 'refs', 'payload'})` |
| `_LIFECYCLE_KINDS` | `frozenset({'session_started', 'session_ended', 'turn_started', 'turn_start', 'turn_ended', 'checkpoint_created', 'user_message_persisted', 'config_reloaded', 'handler_disabled', 'handler_conflict'})` |
| `_METRICS_KINDS` | `frozenset({'turn_completed', 'context_breakdown', 'context_usage', 'token_usage', 'cache_stats'})` |
| `_LIFECYCLE_PREFIXES` | `('phase:', 'lifecycle:')` |

## Classes

### `EventClass`

Visibility: **EXPOSED** · Coarse class of one event on the unified observation stream.

| Member | Value |
|---|---|
| `LIFECYCLE` | `'lifecycle'` |
| `DOMAIN` | `'domain'` |
| `METRICS` | `'metrics'` |

### `EventEnvelope`

Visibility: **EXPOSED** · A versioned, JSON-native event record.

| Field | Type | Default |
|---|---|---|
| `kind` | `str` | `` |
| `seq` | `int` | `0` |
| `ts` | `float` | `field(default_factory=time.time)` |
| `session_id` | `str` | `''` |
| `turn` | `int` | `0` |
| `trace_id` | `str` | `''` |
| `event_id` | `str` | `field(default_factory=lambda: secrets.token_hex(8))` |
| `refs` | `list[str]` | `field(default_factory=list)` |
| `payload` | `dict[str, Any]` | `field(default_factory=dict)` |
| `schema_version` | `int` | `EVENT_SCHEMA_VERSION` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return the envelope as a JSON-native dict. | PUBLIC |
| `event_class` | `@property def event_class() -> EventClass` | Coarse class derived from :attr:`kind` (see :func:`classify_event`). | PUBLIC |
| `to_json` | `def to_json() -> str` | Serialise the envelope to a single-line JSON string. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> EventEnvelope` | Build an envelope from a possibly older or newer record. | PUBLIC |
| `from_json` | `@classmethod def from_json(raw: str) -> EventEnvelope` | Parse a single JSON record produced by :meth:`to_json`. | PUBLIC |
| `from_ledger` | `@classmethod def from_ledger(event: Any) -> EventEnvelope` | Project a :class:`~encre.events.ledger.LedgerEvent` onto the contract. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `classify_event` | `def classify_event(kind: str) -> EventClass` | Return the :class:`EventClass` for ``kind``. | EXPOSED |
| `new_envelope` | `def new_envelope(kind: str, *, payload: dict[str, Any] \| None=None, session_id: str='', turn: int=0, trace_id: str='', refs: list[str] \| None=None, ts: float \| None=None) -> EventEnvelope` | Create an unpublished envelope with a fresh id and timestamp. | EXPOSED |
