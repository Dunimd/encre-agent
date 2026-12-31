# `harness/encre/memdir/layers.py`

**Purpose** — Layered memory: one graph of durable node kinds (including session episodes) on one unified entry schema, with the single lexical search entry point.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 313 lines |
| Tag | — |
| `__all__` | ARCHIVE_DECAY_THRESHOLD, DECAY_HALF_LIFE_SECONDS, DECAY_HALF_LIVES, DURABLE_MEMORY_TYPES, DecayState, LinkRelation, MemoryEntry, MemoryLayerStore, MemoryLink, MemorySearchHit, MemoryType, decay_half_life_seconds, project_scope, retention_reference |
| Source | [layers.py](../../../harness/encre/memdir/layers.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MemoryLayerStore` | class | `class MemoryLayerStore` | Typed graph memory store with a short-term buffer and consolidation. | EXPOSED |
| `MemorySearchHit` | class | `class MemorySearchHit` | One lexical hit over the memory graph (`entry`, `score`, `snippet`). | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `DEFAULT_BUFFER_CAPACITY` | `64` |
| `DEFAULT_BUFFER_TTL_SECONDS` | `3600.0` |
| `DECAY_HALF_LIFE_SECONDS` | `30 * 24 * 3600.0` (fallback for an unknown type) |
| `DECAY_HALF_LIVES` | per-type half-lives in seconds: `preference` / `entity` 365d, `fact` / `decision` / `lesson` 180d, `commitment` 90d, `episode` 14d |
| `DURABLE_MEMORY_TYPES` | `frozenset({'fact', 'preference', 'decision', 'lesson', 'entity', 'commitment'})` — decay may flag but never auto-archive them |
| `FADE_CANDIDATE_CAP` | `20` (max fade candidates returned in one measurement batch) |
| `IMPORTANCE_BUMP` | `0.05` (one confirming outcome) |
| `IMPORTANCE_PENALTY` | `0.1` (one contradiction) |
| `CONFIDENCE_BUMP` | `0.03` (one confirming outcome) |
| `CONTRADICTION_PENALTY` | `0.15` (one contradiction — deliberately 5x the bump) |
| `PROMOTION_CONFIRMATION_THRESHOLD` | `2` (confirmed outcomes, never retrievals) |
| `PROVISIONAL_CONFIDENCE` | `0.5` (a rewritten statement restarts here — it may not inherit the belief the old wording earned) |
| `PROMOTION_OBSERVATION_SESSIONS` | `2` (distinct non-machine sessions before repetition alone promotes) |
| `_MACHINE_ORIGINS` | `autonomy`, `insight_distill`, `insight_curate`, `deep_learning`, `environment`, `viola`, `study_user`, `memory_groom` |
| `RETIRE_CONTRADICTIONS` | `2` |
| `RETIRE_CONFIDENCE` | `0.4` |
| `ARCHIVE_DECAY_THRESHOLD` | `0.05` |
| `LAYER_COMPACTION_RATIO` | `2` (compact a layer once its revision log passes 2× the live node count) |
| `LAYER_COMPACTION_MIN_LINES` | `64` (floor, so a small layer is not rewritten per write) |
| `_PROTECTED_MIN_CONFIDENCE` | `0.9` |
| `_PROTECTED_MIN_CONFIRMATIONS` | `8` (user confirmations only) |
| `INGESTED_MEMORY_IMPORTANCE` | `0.6` |
| `INGEST_CONTENT_HASH_KEY` | `'content_hash'` |
| `SESSION_EPISODE_SOURCE_PREFIX` | `'session:'` |
| `SESSION_EPISODE_KEY` | `'session_episode'` |
| `_SESSION_SCAN_INTERVAL_S` | `30.0` |
| `_SESSION_MAX_MESSAGES` | `60` |
| `_SESSION_MAX_CHARS_PER_MESSAGE` | `1200` |
| `_SESSION_MAX_CHARS` | `20000` |
| `_FRONTMATTER_BLOCK_RE` | `re.compile('^---\\s*\\n.*?\\n---\\s*\\n?', re.DOTALL)` |

## Classes

### `MemoryLayerStore`

Visibility: **EXPOSED** · Typed graph memory store with a short-term buffer and consolidation.

| Field | Type | Default |
|---|---|---|
| `LEGACY_TYPE_FILES` | `ClassVar[dict[str, MemoryType]]` | `{'episodic': MemoryType.EPISODE, 'semantic': MemoryType.FACT, 'procedural': Memo…` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `project` | `@property def project() -> str` | The workspace scope this store stamps and recalls within. | PUBLIC |
| `set_project` | `def set_project(project: str) -> None` | Set the durable default workspace scope (seeded once at first loop bind). | PUBLIC |
| `project_scope` | `@contextmanager def project_scope(project: str) -> Iterator[None]` | Scope recall/intake to `project` for the current task, so concurrent sessions never overwrite each other's workspace scope. | PUBLIC |
| `root` | `@property def root() -> Path` | The data root the store persists under. | PUBLIC |
| `layers_dir` | `@property def layers_dir() -> Path` | The directory holding the per-layer files. | PUBLIC |
| `consolidator` | `@property def consolidator() -> MemoryConsolidator` | The consolidator reused for entry-level deduplication. | PUBLIC |
| `load_detail` | `def load_detail(entry: MemoryEntry) -> str` | Load the verbatim detail text for ``entry``. | PUBLIC |
| `load_details` | `def load_details(entries: list[MemoryEntry]) -> dict[str, str]` | Load verbatim detail for many entries with one read per detail file. | PUBLIC |
| `reload` | `def reload() -> None` | (Re)load every layer from disk, replacing the in-memory state. | PUBLIC |
| `unreadable_layers` | `def unreadable_layers() -> list[str]` | Names whose file holds bytes but yielded no readable record (layer files are encrypted at rest, so a missing key or a corrupt payload loads empty); the short-term buffer reports as `buffer`. Lets `status()` distinguish "nothing remembered" from "could not read". | PUBLIC |
| `intake` | `def intake(candidate: MemoryCandidate) -> MemoryEntry` | Take a judged candidate into short-term memory. Matching (long-term and buffer) is type-scoped: a candidate only merges within its own layer. | PUBLIC |
| `commit` | `def commit(candidate: MemoryCandidate) -> MemoryEntry` | Write a manually-submitted candidate (the `memory_create` tool path) straight into long-term memory under its requested type, skipping the intake similarity heuristic entirely. | PUBLIC |
| `consolidate` | `def consolidate(*, now: float \| None=None) -> dict[str, Any]` | Run one consolidation cycle over the short-term buffer. | PUBLIC |
| `retention_reference` | `def retention_reference(entry: MemoryEntry) -> float` | Retention anchor = `decay.last_confirmed` (creation, promotion, explicit rewrite, user confirmation); legacy records fall back to `last_access` / `created_at`. | EXPOSED |
| `decay_half_life_seconds` | `def decay_half_life_seconds(entry_or_type: Any) -> float` | Single lookup over `DECAY_HALF_LIVES` (unknown type → `DECAY_HALF_LIFE_SECONDS`). | EXPOSED |
| `link` | `def link(source_id: str, target_id: str, relation: Any=LinkRelation.MENTIONS.value, *, weight: float=1.0) -> MemoryEntry \| None` | Add a typed edge `source -> target`; links are structure, never evidence, so they never promote or strengthen. | PUBLIC |
| `unlink` | `def unlink(source_id: str, target_id: str, relation: Any=LinkRelation.MENTIONS.value) -> bool` | Remove one typed edge ``source -> target``. | PUBLIC |
| `record_access` | `def record_access(entry_id: str, *, kind: str='retrieve', source: str='user', now: float \| None=None) -> MemoryEntry \| None` | Record one signal: `retrieve` (relevance only; updates `last_access`/`retrieval_hits`/`access_count` and **never** the retention anchor), `confirm` (only `source="user"` bumps confidence, promotes at the user-confirmation threshold, sets `last_confirmed` and recomputes the score), `contradict` (only user corrections move belief, then the score is recomputed). `source="autonomy"` is audit-only. Unknown kinds/sources raise `ValueError`. | PUBLIC |
| `adjust_confidence` | `def adjust_confidence(entry_id: str, delta: float, *, reason: str='', force: bool=False) -> MemoryEntry \| None` | Move a node's belief strength by ``delta`` (human-authored nodes skipped unless ``force``; a node that only *earned* protection may still be demoted). | PUBLIC |
| `supersede` | `def supersede(old_id: str, new_id: str, *, force: bool=False) -> bool` | Tombstone ``old_id`` in favour of ``new_id`` (protected losers refused unless ``force``). | PUBLIC |
| `visible_entries` | `def visible_entries(include_archived: bool=False) -> list[MemoryEntry]` | Long-term + buffer entries that recall and graph views may show. | PUBLIC |
| `visible_for_project` | `def visible_for_project(include_archived: bool=False) -> list[MemoryEntry]` | The same view narrowed to this store's workspace — what recall and the prompt surfaces use. | PUBLIC |
| `evidence` | `def evidence(*, include_archived: bool=False) -> dict[str, Any]` | Outcome evidence over the graph: user/autonomy confirmation split, `contradictions`, `retrieval_hits`, and a user-only `confirmation_rate`. | PUBLIC |
| `search` | `def search(query: str, *, top_k: int=10, min_score: float=0.0, types: Any=None, exclude_session: str='', include_archived: bool=False) -> list[MemorySearchHit]` | Lexically search the graph through the one shared, cached index. | PUBLIC |
| `ingest_sessions` | `def ingest_sessions(sessions_dir: str \| Path \| None=None, *, exclude: str='', force: bool=False) -> int` | Mirror past session transcripts into the graph as ``episode`` nodes. | PUBLIC |
| `archive_entry` | `def archive_entry(entry_id: str, reason: str='', *, force: bool=False) -> bool` | Fade one entry by id (archived flag; record stays on disk; protected nodes skipped unless ``force``). | PUBLIC |
| `purge_session_entries` | `def purge_session_entries(session_id: str, min_turn: int, *, inclusive: bool=False, created_after: float \| None=None) -> int` | Fade memory nodes produced by turns after ``min_turn`` (long-term archived; buffer marked archived in place, never dropped). | PUBLIC |
| `long_term` | `def long_term() -> list[MemoryEntry]` | All long-term memories across the four durable layers. | PUBLIC |
| `by_type` | `def by_type(memory_type: Any) -> list[MemoryEntry]` | Long-term memories of one type (accepts a :class:`MemoryType`). | PUBLIC |
| `get` | `def get(entry_id: str) -> MemoryEntry \| None` | Return a long-term memory by id, or ``None``. | PUBLIC |
| `update_metadata` | `def update_metadata(entry_id: str, patch: dict[str, Any]) -> MemoryEntry \| None` | Merge ``patch`` into an entry's metadata and persist the change. | PUBLIC |
| `buffer` | `def buffer() -> list[MemoryEntry]` | A copy of the current short-term buffer. | PUBLIC |
| `is_protected` | `def is_protected(entry: MemoryEntry) -> bool` | Human-authored / directive nodes, or a belief that earned protection (confidence >= 0.9, >= 8 confirmations, zero contradictions) — the machine may not rewrite or fade it, though a contradiction may still demote it. | PUBLIC |
| `apply_decay` | `def apply_decay(*, now: float \| None=None, threshold: float=ARCHIVE_DECAY_THRESHOLD, force: bool=False, archive: bool=False) -> dict[str, Any]` | Recompute retention scores and return the explainable fade candidates. `archive` defaults to `False` (measurement only); even with `archive=True`, durable kinds and protected nodes are counted (`durable_skipped` / `protected`) and never archived unless `force=True` (only unprotected ephemeral kinds such as episodes may be swept). Returns `scanned`, `archived`, `already_archived`, `protected`, `durable_skipped`, `long_term`, `fade_candidate_count`, `fade_candidates` (capped at `FADE_CANDIDATE_CAP`). | PUBLIC |
| `fade_candidates` | `def fade_candidates(*, now: float \| None=None, threshold: float=ARCHIVE_DECAY_THRESHOLD, limit: int=FADE_CANDIDATE_CAP) -> list[dict[str, Any]]` | Read-only measurement: live long-term entries whose score fell below `threshold` (session episodes excluded), sorted by score then id; durable kinds are reported with `durable=True` as review hints, never instructions. | PUBLIC |
| `archived` | `def archived() -> list[MemoryEntry]` | Audit view: every archived long-term memory. | PUBLIC |
| `store` | `def store(entry: MemoryEntry) -> MemoryEntry` | Persist a fully-formed entry into its layer, without filtering. | PUBLIC |
| `save_working` | `def save_working(working: WorkingMemory) -> MemoryEntry` | Persist a :class:`WorkingMemory` snapshot through the shared schema. | PUBLIC |
| `load_working` | `def load_working() -> WorkingMemory` | Rebuild the persisted :class:`WorkingMemory` (empty when absent). | PUBLIC |
| `export_markdown` | `def export_markdown() -> str` | Render the visible graph to ``<root>/_graph.md`` (projection view). | PUBLIC |
| `ingest_memory_dir` | `def ingest_memory_dir(directory: str \| Path \| None=None) -> int` | Ingest every memory ``.md`` file of ``directory`` as an entry. | PUBLIC |
| `attach` | `def attach(bus: Any) -> None` | Subscribe to ``memory_candidate`` events and intake them. | PUBLIC |

### `MemorySearchHit`

Visibility: **PUBLIC** · Frozen result record returned by `MemoryLayerStore.search`.

| Field | Type | Default |
|---|---|---|
| `entry` | `MemoryEntry` | — |
| `score` | `float` | — |
| `snippet` | `str` | `""` |

## Phase 6.1 additions

- `MemoryLayerStore.update_entry(entry_id, *, content=None, importance=None, confidence=None, keywords=None, metadata_patch=None, force=False)` is the single in-place mutation path: bumps `version`, stamps `metadata.previous_content_hash` / `updated_at`, syncs the detail text, refreshes `decay.last_confirmed` and recomputes the score, and invalidates the search cache. Replacing the text also calls `_reset_earned_belief` (confirmations/contradictions/retrieval_hits/access_count → 0, observations → 1, confidence clamped to `PROVISIONAL_CONFIDENCE`, a `content_rewritten` entry appended to `metadata.confidence_history`), so a rewrite cannot launder authority into new wording. Protected nodes refuse unless `force` is set.

## Retention model (type-aware decay)

- **Score**: `importance * 0.5 ** (age / half_life(type))`; a refresh never lowers `importance`.
- **Anchor**: `DecayState.last_confirmed` — set on creation, promotion, `_merge`, `update_entry`, and user `confirm`; `retrieve` only moves the diagnostic `last_access`, so recall cannot keep a memory fresh. Legacy records without `last_confirmed` fall back to `last_access` / `created_at`.
- **Half-lives**: `DECAY_HALF_LIVES` (preference/entity 365d, fact/decision/lesson 180d, commitment 90d, episode 14d; `DECAY_HALF_LIFE_SECONDS` = 30d fallback).
- **Forgetting is Firmiana's call**: the store never auto-archives durable kinds; `apply_decay` / `fade_candidates` / `groom.assess_memory_groom` only measure and surface candidates. The model reviews them and acts through the `memory_*` tools (`memory_fade`, `memory_merge`, `memory_update`).
- **Merge is not rewrite**: `_merge` keeps the incumbent statement and records the absorbed ids in `metadata.merged_from`; semantic consolidation across nodes belongs to Firmiana (`memory_merge` / `memory_update`).
