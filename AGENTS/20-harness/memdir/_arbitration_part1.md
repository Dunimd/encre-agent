# `harness/encre/memdir/_arbitration_part1.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 584 lines |
| Tag | — |
| `__all__` | — |
| Source | [_arbitration_part1.py](../../../harness/encre/memdir/_arbitration_part1.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ArbitrationTask` | class | `class ArbitrationTask` | The single task shape of the funnel. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_has_distill_key`, `_arbitration_path`, `_subject_fingerprint`, `_ArbitrationQueue_Part1`, `_ArbitrationExecutor_Part1`

## Classes

### `ArbitrationTask`

Visibility: **PUBLIC** · The single task shape of the funnel.

| Field | Type | Default |
|---|---|---|
| `kind` | `str` | ```` |
| `subject` | `dict[str, Any]` | `field(default_factory=dict)` |
| `session_id` | `str` | `''` |
| `task_id` | `str` | `''` |
| `created_at` | `float` | `field(default_factory=time.time)` |
| `status` | `str` | `'pending'` |
| `verdict` | `dict[str, Any]` | `field(default_factory=dict)` |
| `attempts` | `int` | `0` |
| `fingerprint` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | INTERNAL |
| `dedupe_key` | `def dedupe_key() -> str` | Identity used to keep duplicate questions out of the funnel. | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-serialisable dict representation. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> ArbitrationTask` | Rebuild a task from a dict (see :meth:`to_dict`). | PUBLIC |

### `_ArbitrationQueue_Part1`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(state_path: str \| None=None) -> None` |  | INTERNAL |
| `_load` | `def _load() -> None` | Rebuild the pending queue from the ledger (latest wins). | INTERNAL |
| `_append` | `def _append(task: ArbitrationTask) -> None` | Append one task snapshot to the ledger (failure logged only). | INTERNAL |
| `enqueue` | `def enqueue(kind: str, subject: dict[str, Any], *, session_id: str='') -> ArbitrationTask \| None` | Enqueue one arbitration task (deduplicated, budget-capped). | PUBLIC |
| `enqueue_replay` | `def enqueue_replay(experience: Any, significance: float) -> ArbitrationTask \| None` | Producer door for the judge's edge band (duck-typed experience). | PUBLIC |
| `enqueue_contradiction` | `def enqueue_contradiction(old_id: str, old_content: str, new_id: str, new_content: str, *, old_confidence: float=0.0, new_confidence: float=0.0, session_id: str='') -> ArbitrationTask \| None` | Producer door for the curator's contradiction pairs. | PUBLIC |
| `enqueue_distill` | `def enqueue_distill(subject: dict[str, Any], *, session_id: str='') -> ArbitrationTask \| None` | Producer door for the periodic distiller's mined hypotheses. | PUBLIC |
| `enqueue_curate` | `def enqueue_curate(subject: dict[str, Any], *, session_id: str='') -> ArbitrationTask \| None` | Producer door for the periodic batch-curation pass. | PUBLIC |
| `enqueue_feedback` | `def enqueue_feedback(record: dict[str, Any]) -> ArbitrationTask \| None` | Producer door for explicit user ratings (thumbs up / down). | PUBLIC |
| `claim` | `def claim(limit: int) -> list[ArbitrationTask]` | Atomically claim up to ``limit`` pending tasks for one drain. | PUBLIC |
| `release` | `def release(task: ArbitrationTask) -> None` | Release a claimed task that received no verdict this window. | PUBLIC |
| `pending` | `def pending() -> list[ArbitrationTask]` | A snapshot copy of the pending tasks, oldest first. | PUBLIC |
| `mark_done` | `def mark_done(task: ArbitrationTask, verdict: dict[str, Any]) -> None` | Record an accepted verdict (removes the task from pending). | PUBLIC |
| `mark_dropped` | `def mark_dropped(task: ArbitrationTask, reason: str) -> None` | Record a dropped task (invalid verdict, budget, or identity). | PUBLIC |
| `stats` | `def stats() -> dict[str, Any]` | Funnel statistics for the evolution surface. | PUBLIC |
| `find` | `def find(task_id: str) -> ArbitrationTask \| None` | One task by id: pending deque first, then the full ledger. | PUBLIC |

### `_ArbitrationExecutor_Part1`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(store: Any, queue: ArbitrationQueue, *, bus: Any=None, submit_fn: Callable[..., Any] \| None=None, max_per_run: int=8) -> None` |  | INTERNAL |
| `_parse_verdict` | `def _parse_verdict(text: str) -> dict[str, Any] \| None` | Extract the first JSON object from a model answer. | INTERNAL |
| `_validate_verdict` | `def _validate_verdict(verdict: dict[str, Any] \| None) -> dict[str, Any] \| None` | The math gate: structure, action set and confidence range. | INTERNAL |
| `_find_distilled` | `def _find_distilled(distill_key: str) -> bool` | True when a node carrying this ``distill_key`` already exists. | INTERNAL |

