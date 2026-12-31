# `harness/encre/memdir/_memdir_models.py`

**Purpose** — Data models for the Encre Agent Harness memory layer store.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 525 lines |
| Tag | — |
| `__all__` | — |
| Source | [_memdir_models.py](../../../harness/encre/memdir/_memdir_models.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MemoryType` | class | `class MemoryType` | The graph node kinds, on one shared schema. | PUBLIC |
| `LinkRelation` | class | `class LinkRelation` | Typed edges between graph nodes (used by associative recall). | PUBLIC |
| `DecayState` | class | `class DecayState` | Freshness/usage bookkeeping that drives forgetting (Task 5). | PUBLIC |
| `MemoryLink` | class | `class MemoryLink` | An explicit, typed edge from one memory to another. | PUBLIC |
| `MemoryEntry` | class | `class MemoryEntry` | One memory, whatever its layer -- the unified entry schema. | PUBLIC |
| `iter_due_commitments` | function | `def iter_due_commitments(entries: list[MemoryEntry] \| tuple[MemoryEntry, ...], now: float) -> tuple[list[tuple[MemoryEntry, int]], list[str]]` | Split commitment entries into due-for-notification and expired. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_as_float`, `_as_int`, `_TERMINAL_COMMITMENT_STATUSES`, `_commitment_fire_time`

## Module constants

| Name | Value |
|---|---|
| `COMMITMENT_DEADLINE_KEY` | `'deadline_ts'` |
| `COMMITMENT_STATUS_KEY` | `'commitment_status'` |
| `COMMITMENT_STATUS_ACTIVE` | `'active'` |
| `COMMITMENT_STATUS_DONE` | `'done'` |
| `COMMITMENT_STATUS_EXPIRED` | `'expired'` |
| `COMMITMENT_STAGE_KEY` | `'notify_stage'` |
| `COMMITMENT_REMIND_BEFORE_KEY` | `'remind_before'` |
| `COMMITMENT_REMIND_REPEAT_KEY` | `'remind_repeat'` |
| `COMMITMENT_MAX_REMINDS_KEY` | `'max_reminds'` |
| `COMMITMENT_REMIND_BEFORE_DEFAULT` | `86400.0` |
| `COMMITMENT_REMIND_REPEAT_DEFAULT` | `86400.0` |
| `COMMITMENT_MAX_REMINDS_DEFAULT` | `2` |
| `_TERMINAL_COMMITMENT_STATUSES` | `frozenset({COMMITMENT_STATUS_DONE, COMMITMENT_STATUS_EXPIRED})` |

## Classes

### `MemoryType` (str, Enum)

Visibility: **PUBLIC** · The graph node kinds, on one shared schema.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `canonical` | `@classmethod def canonical(value: Any) -> MemoryType` | Canonicalise a type value (legacy names remapped, unknown kept). | PUBLIC |
| `from_suggestion` | `@classmethod def from_suggestion(value: Any) -> MemoryType` | Map a judge ``suggested_type`` (or any string) to a memory type. | PUBLIC |

### `LinkRelation` (str, Enum)

Visibility: **PUBLIC** · Typed edges between graph nodes (used by associative recall).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `canonical` | `@classmethod def canonical(value: Any) -> LinkRelation \| None` | Canonicalise a relation value; ``None`` when it is not one. | PUBLIC |

### `DecayState`

Visibility: **PUBLIC** · Freshness/usage bookkeeping that drives forgetting (Task 5).

| Field | Type | Default |
|---|---|---|
| `last_access` | `float` | `field(default_factory=time.time)` |
| `access_count` | `int` | `0` (confirmed uses — retrieval never raises it) |
| `observations` | `int` | `0` (independent sightings; evidence of stability, not correctness) |
| `retrieval_hits` | `int` | `0` (recalled — relevance only) |
| `confirmations` | `int` | `0` (outcomes that confirmed the belief; the promotion trigger) |
| `contradictions` | `int` | `0` (outcomes that contradicted it; one outweighs several confirmations) |
| `archived` | `bool` | `False` |
| `decay_score` | `float` | `0.0` |

Legacy records (no split keys) load their old `access_count` into `confirmations`, so existing corpora keep their promotion history instead of resetting.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-serialisable dict representation. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any] \| None) -> DecayState` | Build a :class:`DecayState` from a dict (see :meth:`to_dict`). | PUBLIC |

### `MemoryLink`

Visibility: **PUBLIC** · An explicit, typed edge from one memory to another.

| Field | Type | Default |
|---|---|---|
| `target_id` | `str` | `` |
| `relation` | `str` | `LinkRelation.MENTIONS.value` |
| `weight` | `float` | `1.0` |
| `created_at` | `float` | `field(default_factory=time.time)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-serialisable dict representation. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> MemoryLink` | Build a :class:`MemoryLink` from a dict (see :meth:`to_dict`). | PUBLIC |

### `MemoryEntry`

Visibility: **PUBLIC** · One memory, whatever its layer -- the unified entry schema.

| Field | Type | Default |
|---|---|---|
| `content` | `str` | `` |
| `type` | `str` | `MemoryType.EPISODE.value` |
| `id` | `str` | `field(default_factory=lambda: uuid.uuid4().hex)` |
| `created_at` | `float` | `field(default_factory=time.time)` |
| `importance` | `float` | `0.5` |
| `confidence` | `float` | `0.5` |
| `superseded_by` | `str` | `''` |
| `links` | `list[MemoryLink]` | `field(default_factory=list)` |
| `decay` | `DecayState` | `field(default_factory=DecayState)` |
| `version` | `int` | `1` |
| `source` | `str` | `''` |
| `source_refs` | `list[str]` | `field(default_factory=list)` |
| `detail_ref` | `str` | `''` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |
| `project` | `str` | `''` (workspace scope; empty = portable) |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` | Normalise loosely-typed inputs so the entry is always JSON-clean. | PUBLIC |
| `memory_type` | `@property def memory_type() -> MemoryType` | The entry's layer as a :class:`MemoryType` (canonicalised). | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-serialisable dict representation. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> MemoryEntry` | Build a :class:`MemoryEntry` from a dict (see :meth:`to_dict`). | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `iter_due_commitments` | `def iter_due_commitments(entries: list[MemoryEntry] \| tuple[MemoryEntry, ...], now: float) -> tuple[list[tuple[MemoryEntry, int]], list[str]]` | Split commitment entries into due-for-notification and expired. | PUBLIC |
