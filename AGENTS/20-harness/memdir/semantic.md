# `harness/encre/memdir/semantic.py`

**Purpose** — The single lexical index (TF-IDF cosine + Jaccard fallback) over memory documents, plus the working-memory scratchpad and the memory consolidator.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 701 lines |
| Tag | — |
| `__all__` | — |
| Source | [semantic.py](../../../harness/encre/memdir/semantic.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SearchResult` | class | `class SearchResult` | A single memory retrieval hit returned by :class:`SemanticMemorySearch`. | PUBLIC |
| `SemanticMemorySearch` | class | `class SemanticMemorySearch` | The single local lexical index over id -> text documents. | PUBLIC |
| `WorkingMemory` | class | `class WorkingMemory` | A lightweight scratchpad tracking the agent's active reasoning state. | PUBLIC |
| `ConsolidationAction` | class | `class ConsolidationAction` | A proposed change to the memory set produced by the consolidator. | PUBLIC |
| `MemoryConsolidator` | class | `class MemoryConsolidator` | Detect duplicate, conflicting, and stale memory files and propose fixes. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_MEMMATH_BUILD_IDF`, `_MEMMATH_TF_IDF_VECTORIZE`, `_MEMMATH_COSINE_SIMILARITY`, `_MEMMATH_JACCARD_SIMILARITY`, `_build_idf`, `_tf_idf_vectorize`, `_cosine_similarity`, `_jaccard_similarity`, `_jaccard_sets`, `_query_window`, `_BACKTICK_FILE_REF_RE`

## Module constants

| Name | Value |
|---|---|
| `_MEMMATH_BUILD_IDF` | `_native_bridge.memmath_build_idf` |
| `_MEMMATH_TF_IDF_VECTORIZE` | `_native_bridge.memmath_tf_idf_vectorize` |
| `_MEMMATH_COSINE_SIMILARITY` | `_native_bridge.memmath_cosine_similarity` |
| `_MEMMATH_JACCARD_SIMILARITY` | `_native_bridge.memmath_jaccard_similarity` |
| `SNIPPET_WINDOW` | `240` |
| `_BACKTICK_FILE_REF_RE` | `re.compile('`([\\w./-]+\\.[\\w]+):\\d+`\|`([\\w./-]+\\.[\\w]+)`')` |

## Classes

### `SearchResult`

Visibility: **PUBLIC** · A single memory retrieval hit returned by :class:`SemanticMemorySearch`.

| Field | Type | Default |
|---|---|---|
| `file_name` | `str` | `` |
| `score` | `float` | `` |
| `snippet` | `str` | `''` |
| `memory_type` | `str` | `''` |
| `description` | `str` | `''` |

### `SemanticMemorySearch`

Visibility: **PUBLIC** · The single local lexical index over id -> text documents.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(memory_dir: str) -> None` | Create a searcher bound to a memory directory on disk. | PUBLIC |
| `index` | `def index(files: dict[str, str]) -> None` | Build the in-memory corpus, IDF weights, and vocabulary. | PUBLIC |
| `search` | `def search(query: str, top_k: int=5, min_score: float=0.05) -> list[SearchResult]` | Search the indexed documents for the given query. | PUBLIC |
| `search_relevant` | `def search_relevant(query: str, top_k: int=5) -> list[SearchResult]` | Search using a stricter relevance threshold (0.10). | PUBLIC |
| `_rebuild_from_disk` | `def _rebuild_from_disk() -> None` | Index the memory directory through `MemoryLayerStore.ingest_memory_dir`. | INTERNAL |

### `WorkingMemory`

Visibility: **PUBLIC** · A lightweight scratchpad tracking the agent's active reasoning state.

| Field | Type | Default |
|---|---|---|
| `current_goal` | `str` | `''` |
| `subgoals` | `list[str]` | `field(default_factory=list)` |
| `hypotheses` | `list[str]` | `field(default_factory=list)` |
| `findings` | `list[str]` | `field(default_factory=list)` |
| `open_questions` | `list[str]` | `field(default_factory=list)` |
| `scratchpad` | `list[str]` | `field(default_factory=list)` |
| `_created_at` | `float` | `field(default_factory=time.time)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `set_goal` | `def set_goal(goal: str) -> None` | Replace the current goal with a new one. | PUBLIC |
| `add_subgoal` | `def add_subgoal(subgoal: str) -> None` | Record a subgoal, avoiding duplicates. | PUBLIC |
| `complete_subgoal` | `def complete_subgoal(subgoal: str) -> None` | Remove a subgoal once it has been accomplished. | PUBLIC |
| `add_hypothesis` | `def add_hypothesis(hypothesis: str) -> None` | Register a working hypothesis (deduplicated). | PUBLIC |
| `confirm_hypothesis` | `def confirm_hypothesis(hypothesis: str) -> None` | Mark a hypothesis confirmed, moving it to findings. | PUBLIC |
| `reject_hypothesis` | `def reject_hypothesis(hypothesis: str) -> None` | Mark a hypothesis rejected, recording it in findings. | PUBLIC |
| `add_finding` | `def add_finding(finding: str) -> None` | Append a finding (deduplicated). | PUBLIC |
| `add_question` | `def add_question(question: str) -> None` | Record an open question (deduplicated). | PUBLIC |
| `resolve_question` | `def resolve_question(question: str, answer: str='') -> None` | Resolve an open question, recording it as a finding. | PUBLIC |
| `note` | `def note(text: str) -> None` | Append a free-form note to the scratchpad. | PUBLIC |
| `summarize` | `def summarize() -> str` | Render the working memory as a readable Markdown-ish summary. | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialise the working memory to a plain dict for persistence. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> WorkingMemory` | Reconstruct a :class:`WorkingMemory` from a dict (see :meth:`to_dict`). | PUBLIC |

### `ConsolidationAction`

Visibility: **PUBLIC** · A proposed change to the memory set produced by the consolidator.

| Field | Type | Default |
|---|---|---|
| `action` | `str` | `` |
| `file_a` | `str` | `` |
| `file_b` | `str` | `''` |
| `reason` | `str` | `''` |
| `merged_content` | `str` | `''` |

### `MemoryConsolidator`

Visibility: **PUBLIC** · Detect duplicate, conflicting, and stale memory files and propose fixes.

| Field | Type | Default |
|---|---|---|
| `CONFLICT_PATTERNS` | `ClassVar[list[tuple[str, str]]]` | `[("\\b(?:do not\|don't\|never\|should not\|must not\|avoid\|forbidden\|prohibite…` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(memory_dir: str) -> None` | Create a consolidator bound to a memory directory. | PUBLIC |
| `find_duplicates` | `def find_duplicates(files: dict[str, str]) -> list[ConsolidationAction]` | Find near-duplicate memory pairs and propose merging them. | PUBLIC |
| `entry_similarity` | `@staticmethod def entry_similarity(a: Any, b: Any) -> float` | Similarity of two memory entries in ``[0.0, 1.0]``. | PUBLIC |
| `find_entry_match` | `def find_entry_match(entry: Any, pool: list[Any]) -> Any \| None` | Return the first entry in ``pool`` that duplicates ``entry``. | PUBLIC |
| `find_entry_duplicates` | `def find_entry_duplicates(entries: list[Any]) -> list[ConsolidationAction]` | Find near-duplicate entry pairs and propose merging them. | PUBLIC |
| `find_conflicts` | `def find_conflicts(files: dict[str, str]) -> list[ConsolidationAction]` | Detect pairs of memories that make opposing claims. | PUBLIC |
| `find_stale` | `def find_stale(files: dict[str, str], age_days: dict[str, int], stale_threshold_days: int=30) -> list[ConsolidationAction]` | Flag old memories whose file:line references no longer resolve. | PUBLIC |
| `consolidate` | `def consolidate(files: dict[str, str], age_days: dict[str, int] \| None=None) -> list[ConsolidationAction]` | Run all checks and return prioritised consolidation actions. | PUBLIC |
| `_merge_pair` | `@staticmethod def _merge_pair(text_a: str, text_b: str) -> str` | Merge two duplicate texts, keeping lines unique to the shorter one. | INTERNAL |
| `_has_opposing_claims` | `def _has_opposing_claims(text_a: str, text_b: str) -> bool` | Return True if the two texts match any conflicting claim pattern. | INTERNAL |
| `_path_exists` | `def _path_exists(rel_path: str) -> bool` | Check whether a memory-referenced path resolves from the CWD. | INTERNAL |

