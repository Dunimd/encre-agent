# `harness/encre/memdir/recall.py`

**Purpose** — Associative recall: similarity seeds + spreading activation over links.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 720 lines |
| Tag | — |
| `__all__` | DEFAULT_RELATION_WEIGHTS, EmbeddingBackend, RecallEngine, RecallHit |
| Source | [recall.py](../../../harness/encre/memdir/recall.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EmbeddingBackend` | class | `class EmbeddingBackend` | Selectable scoring backend for recall seeds. | EXPOSED |
| `RecallHit` | class | `class RecallHit` | One recalled memory, with the provenance needed to audit the recall. | EXPOSED |
| `RecallEngine` | class | `class RecallEngine` | Associative recall over a :class:`MemoryLayerStore`. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_FAMILY_SEED_FLOOR`, `_FAMILY_BOOST`, `_Activation`

## Module constants

| Name | Value |
|---|---|
| `DEFAULT_UNKNOWN_RELATION_WEIGHT` | `0.5` |
| `DEFAULT_HOP_DECAY` | `0.5` |
| `DEFAULT_MAX_HOPS` | `2` |
| `DEFAULT_MIN_ACTIVATION` | `0.05` |
| `DEFAULT_SEED_MIN_SCORE` | `0.05` |
| `DEFAULT_SEED_LIMIT` | `10` |
| `DEFAULT_RESULT_LIMIT` | `10` |
| `_FAMILY_SEED_FLOOR` | `0.08` |
| `_FAMILY_BOOST` | `0.5` |

## Classes

### `EmbeddingBackend` (str, Enum)

Visibility: **EXPOSED** · Selectable scoring backend for recall seeds.

### `_Activation`

Visibility: **INTERNAL** · Internal activation bookkeeping for one entry.

| Field | Type | Default |
|---|---|---|
| `score` | `float` | `` |
| `hops` | `int` | `` |
| `path` | `list[dict[str, Any]]` | `` |
| `origin_id` | `str` | `` |

### `RecallHit`

Visibility: **EXPOSED** · One recalled memory, with the provenance needed to audit the recall.

| Field | Type | Default |
|---|---|---|
| `entry` | `MemoryEntry` | `` |
| `score` | `float` | `` |
| `hops` | `int` | `0` |
| `via_links` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `origin_id` | `str` | `''` |
| `backend` | `str` | `EmbeddingBackend.LOCAL.value` |
| `detail_text` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `entry_id` | `@property def entry_id() -> str` | Id of the recalled entry. | PUBLIC |
| `is_seed` | `@property def is_seed() -> bool` | Whether this hit came straight from similarity search. | PUBLIC |
| `access_count` | `@property def access_count() -> int` | Confirmed uses of the recalled memory (retrieval alone never raises it). | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-serialisable dict representation with provenance (source, refs, detail). | PUBLIC |

### `RecallEngine`

Visibility: **EXPOSED** · Associative recall over a :class:`MemoryLayerStore`.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(store: MemoryLayerStore, *, backend: str=EmbeddingBackend.AUTO.value, embedding_fn: Callable[[str], list[float]] \| None=None, embedding_index: dict[str, list[float]] \| None=None, relation_weights: dict[str, float] \| None=None, hop_decay: float=DEFAULT_HOP_DECAY, max_hops: int=DEFAULT_MAX_HOPS, min_activation: float=DEFAULT_MIN_ACTIVATION, seed_min_score: float=DEFAULT_SEED_MIN_SCORE, seed_limit: int=DEFAULT_SEED_LIMIT, limit: int=DEFAULT_RESULT_LIMIT, record_access: bool=True) -> None` |  | PUBLIC |
| `_native_usable` | `def _native_usable() -> bool` | Whether native embedding scoring is genuinely available here. | INTERNAL |
| `_resolve_backend` | `def _resolve_backend() -> EmbeddingBackend` | Resolve the requested backend to the one actually used. | INTERNAL |
| `backend` | `@property def backend() -> str` | The scoring backend actually in use (``"local"`` / ``"native"``). | PUBLIC |
| `store` | `@property def store() -> MemoryLayerStore` | The store this engine recalls from. | PUBLIC |
| `recall` | `def recall(query: str, *, top_k: int \| None=None, max_hops: int \| None=None, min_activation: float \| None=None, include_archived: bool=False, record_access: bool \| None=None) -> list[RecallHit]` | Recall memories for ``query``, spreading activation along links. A hit records a retrieval only: relevance, never truth. | PUBLIC |
| `_load_detail_text` | `def _load_detail_text(entry: MemoryEntry) -> str` | Fetch the verbatim detail for ``entry`` from its store. | INTERNAL |
| `_record_hits` | `def _record_hits(hits: list[RecallHit]) -> None` | Record one *retrieval* per recalled (non-archived) memory — `retrieval_hits` only, never belief or promotion — and retain the delivered ids for the turn-outcome binder. | INTERNAL |
| `drain_recalled` | `def drain_recalled() -> list[tuple[str, bool]]` | Take (and clear) the `(entry_id, is_seed)` pairs delivered since the last drain; the seed flag tells the binder which nodes a correction may contradict. | PUBLIC |
| `_visible_pool` | `def _visible_pool(include_archived: bool) -> list[MemoryEntry]` | Visible graph nodes, resolved by the store's canonical rule. | INTERNAL |
| `_seed_scores` | `def _seed_scores(query: str, pool: list[MemoryEntry], *, include_archived: bool=False) -> dict[str, float]` | Score ``query`` against the pool, returning ``{entry_id: score}``. | INTERNAL |
| `_local_seed_scores` | `def _local_seed_scores(query: str, pool: list[MemoryEntry], *, include_archived: bool=False) -> dict[str, float]` | Seed scoring through the graph's one lexical index (`MemoryLayerStore.search`), passing the audit flag through so archived nodes can seed an explicit audit recall. | INTERNAL |
| `_native_seed_scores` | `def _native_seed_scores(query: str, pool: list[MemoryEntry]) -> dict[str, float] \| None` | Seed scoring through the native embedding backend. | INTERNAL |
| `_relation_weight` | `def _relation_weight(relation: Any) -> float` | Propagation weight for a link relation (free-form tolerated). | INTERNAL |
| `_adjacency` | `def _adjacency(pool: list[MemoryEntry]) -> dict[str, list[tuple[str, str, float]]]` | Build the association graph from explicit links. | INTERNAL |
| `_spread` | `def _spread(seed_scores: dict[str, float], pool_by_id: dict[str, MemoryEntry], max_hops: int, floor: float, adjacency: dict[str, list[tuple[str, str, float]]]) -> dict[str, _Activation]` | Propagate activation from the seeds along the association graph. | INTERNAL |
| `_expand_family` | `def _expand_family(seed_scores: dict[str, float], adjacency: dict[str, list[tuple[str, str, float]]], activations: dict[str, _Activation], pool_by_id: dict[str, MemoryEntry], floor: float) -> None` | Pull in a seed's family through entity hubs, in one fixed burst. | INTERNAL |
| `forget` | `def forget(*, now: float \| None=None, threshold: float \| None=None) -> dict[str, Any]` | Run the store's long-term decay sweep (archival, never deletion). | PUBLIC |
| `archived` | `def archived() -> list[MemoryEntry]` | Audit view: archived memories that default recall cannot see. | PUBLIC |
