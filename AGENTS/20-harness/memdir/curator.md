# `harness/encre/memdir/curator.py`

**Purpose** — Curator: the self-evolution half of the memory graph.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 1020 lines |
| Tag | — |
| `__all__` | DEFAULT_REINFORCE_DELTA, DEFAULT_SKILL_CONFIDENCE, DEFAULT_SKILL_MIN_USES, DEFAULT_WEAKEN_DELTA, MemoryCurator |
| Source | [curator.py](../../../harness/encre/memdir/curator.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MemoryCurator` | class | `class MemoryCurator` | Post-run graph curator over a :class:`MemoryLayerStore`. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_MEMMATH_TOKEN_COVERAGE`, `_REINFORCE_SIGNALS`, `_WEAKEN_SIGNALS`, `_MATCH_MIN_SCORE`, `_COVER_MIN`, `_ENTITY_MIN_DF`, `_ENTITY_TOP_TOKENS`, `_RELATED_MIN_COSINE`, `_CO_OCCURS_MIN_COSINE`, `_NATURAL_TYPES`, `_HUB_NATURAL_DF_SHARE`, `_HUB_MAX_DF_SHARE`, `_token_coverage`

## Module constants

| Name | Value |
|---|---|
| `_MEMMATH_TOKEN_COVERAGE` | `_native_bridge.memmath_token_coverage` |
| `DEFAULT_REINFORCE_DELTA` | `0.1` |
| `DEFAULT_WEAKEN_DELTA` | `0.15` |
| `DEFAULT_SKILL_CONFIDENCE` | `0.8` |
| `DEFAULT_SKILL_MIN_USES` | `3` |
| `SKILL_CANDIDATE_EVENT` | `'skill_candidate'` |
| `CURATE_TRIGGER_EVENT` | `'phase:turn_end'` |
| `_REINFORCE_SIGNALS` | `('key_decision', 'goal_met')` |
| `_WEAKEN_SIGNALS` | `('user_correction', 'error_or_surprise')` |
| `_MATCH_MIN_SCORE` | `0.12` |
| `_COVER_MIN` | `0.3` |
| `_ENTITY_MIN_DF` | `2` |
| `_ENTITY_TOP_TOKENS` | `8` |
| `_RELATED_MIN_COSINE` | `0.15` |
| `_CO_OCCURS_MIN_COSINE` | `_RELATED_MIN_COSINE / 2.0` |
| `_NATURAL_TYPES` | `{MemoryType.EPISODE, MemoryType.FACT, MemoryType.PREFERENCE, MemoryType.DECISION}` |
| `_HUB_NATURAL_DF_SHARE` | `1.5` |
| `_HUB_MAX_DF_SHARE` | `0.5` |

## Classes

### `MemoryCurator`

Visibility: **EXPOSED** · Post-run graph curator over a :class:`MemoryLayerStore`.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(store: MemoryLayerStore, *, recall_engine: Any=None, reinforce_delta: float=DEFAULT_REINFORCE_DELTA, weaken_delta: float=DEFAULT_WEAKEN_DELTA, skill_confidence: float=DEFAULT_SKILL_CONFIDENCE, skill_min_uses: int=DEFAULT_SKILL_MIN_USES, arbitration: Any=None) -> None` |  | PUBLIC |
| `store` | `@property def store() -> MemoryLayerStore` | The store this curator evolves. | PUBLIC |
| `attach` | `def attach(bus: Any) -> None` | Observe the backbone: buffer candidates, queue curation on turn end. | PUBLIC |
| `_on_event` | `def _on_event(event: Any) -> None` | Bus observer: collect candidates, queue curation when a turn ends. | INTERNAL |
| `_schedule_curate` | `def _schedule_curate(session_id: str) -> None` | Queue one curation pass on the background worker (coalesced per session). | INTERNAL |
| `_curation_loop` | `def _curation_loop() -> None` | Drain queued sessions on a daemon thread; a mid-pass trigger merges into the next iteration. | INTERNAL |
| `note_candidate` | `def note_candidate(candidate: MemoryCandidate) -> None` | Record one judged candidate for the session's curation pass. | PUBLIC |
| `curate` | `def curate(session_id: str) -> dict[str, Any]` | Run one curation pass for ``session_id``. | PUBLIC |
| `_apply_outcome_feedback` | `def _apply_outcome_feedback(candidates: list[dict[str, Any]]) -> dict[str, list[str]]` | Move confidence of existing nodes per the session's signals. | INTERNAL |
| `_enqueue_contradiction` | `def _enqueue_contradiction(old: MemoryEntry, new: MemoryEntry, candidate: dict[str, Any], *, session_id: str='') -> None` | Hand one contradiction pair to the arbitration funnel. | INTERNAL |
| `_match_existing` | `def _match_existing(content: str, top_k: int=3) -> list[tuple[MemoryEntry, int]]` | Existing nodes most similar to ``content``, as ``(entry, hops)``. | INTERNAL |
| `_find_candidate_node` | `def _find_candidate_node(candidate: dict[str, Any]) -> MemoryEntry \| None` | Locate the graph node a stored candidate produced (if it exists). | INTERNAL |
| `_collect_session_nodes` | `def _collect_session_nodes(candidates: list[dict[str, Any]]) -> list[MemoryEntry]` | Distinct graph nodes the session's candidates produced. | INTERNAL |
| `_idf_index` | `@staticmethod def _idf_index(pool: list[MemoryEntry])` | IDF-weighted unit-normalised vectors for every pool entry. | INTERNAL |
| `_wire_co_occurrence` | `def _wire_co_occurrence(session_nodes: list[MemoryEntry]) -> int` | Link the session's nodes pairwise with ``co_occurs`` edges. | INTERNAL |
| `_wire_related` | `def _wire_related() -> int` | Cross-corpus semantic edges over the whole visible pool. | INTERNAL |
| `_prune_weak_links` | `def _prune_weak_links() -> int` | Drop ``co_occurs`` edges whose endpoints no longer share a subject. | INTERNAL |
| `_wire_entities` | `def _wire_entities() -> int` | Statistical entity hubs over the whole visible corpus. | INTERNAL |
| `_hub_for` | `def _hub_for(token: str) -> MemoryEntry \| None` | Get or create the ``entity`` hub node for one recurring token. | INTERNAL |
| `_announce_skill_candidates` | `def _announce_skill_candidates() -> list[str]` | Stamp and announce ``lesson`` nodes that earned verification. | INTERNAL |
| `_publish_skill_candidate` | `def _publish_skill_candidate(entry: MemoryEntry) -> None` | Announce one skill candidate on the backbone (never raises). | INTERNAL |

