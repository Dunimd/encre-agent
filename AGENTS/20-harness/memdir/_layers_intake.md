# `harness/encre/memdir/_layers_intake.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 619 lines |
| Tag | — |
| `__all__` | — |
| Source | [_layers_intake.py](../../../harness/encre/memdir/_layers_intake.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_MemoryLayerIntakeMixin`

## Classes

### `_MemoryLayerIntakeMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `intake` | `def intake(candidate: MemoryCandidate) -> MemoryEntry` | Take a judged candidate into short-term memory. | PUBLIC |
| `_hand_over_detail` | `@staticmethod def _hand_over_detail(target: MemoryEntry, incoming: MemoryEntry) -> None` | Move an incoming re-observation's full detail onto ``target``. | INTERNAL |
| `_entry_from_candidate` | `def _entry_from_candidate(candidate: MemoryCandidate, now: float) -> MemoryEntry` | Build a buffered :class:`MemoryEntry` from a judged candidate. | INTERNAL |
| `consolidate` | `def consolidate(*, now: float \| None=None, evict_expired: bool=True, enforce_capacity: bool=True) -> dict[str, Any]` | Run one consolidation cycle over the short-term buffer. | PUBLIC |
| `_merge` | `def _merge(target: MemoryEntry, incoming: MemoryEntry, now: float) -> None` | Fold ``incoming`` into ``target`` (dedupe): count the sighting, keep | INTERNAL |
| `_note_observation` | `@staticmethod def _note_observation(target: MemoryEntry, incoming: MemoryEntry) -> None` | Record the session a sighting came from. | INTERNAL |
| `_distinct_observations` | `def _distinct_observations(entry: MemoryEntry) -> int` | Number of independent sessions that have observed ``entry``. | INTERNAL |
| `_promote` | `def _promote(entry: MemoryEntry, now: float, *, reason: str) -> None` | Move a buffered entry into its long-term layer. | INTERNAL |
| `_decay_score` | `def _decay_score(entry: MemoryEntry, now: float) -> float` | Cached retention score: ``importance * 0.5 ** (age / half_life)``. | INTERNAL |
| `link` | `def link(source_id: str, target_id: str, relation: Any=LinkRelation.MENTIONS.value, *, weight: float=1.0) -> MemoryEntry \| None` | Add a typed edge ``source -> target``; referencing promotes target. | PUBLIC |
| `unlink` | `def unlink(source_id: str, target_id: str, relation: Any=LinkRelation.MENTIONS.value) -> bool` | Remove one typed edge ``source -> target``. | PUBLIC |
| `record_access` | `def record_access(entry_id: str, *, kind: str='retrieve', source: str='user', now: float \| None=None) -> MemoryEntry \| None` | Record one signal about an entry: retrieval, confirmation or doubt. | PUBLIC |
| `_in_scope` | `def _in_scope(entry: MemoryEntry) -> bool` | Whether this store's workspace may recall ``entry``. | INTERNAL |
