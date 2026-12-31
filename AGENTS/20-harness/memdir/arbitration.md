# `harness/encre/memdir/arbitration.py`

**Purpose** — Model-assisted arbitration: the single second-look funnel.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 268 lines |
| Tag | — |
| `__all__` | ARBITRATION_MAX_PENDING, KIND_CONTRADICTION, KIND_CURATE, KIND_DISTILL, KIND_FEEDBACK, KIND_GRAY_REVIEW, KIND_REPLAY, VERDICT_ACTIONS, ArbitrationExecutor, ArbitrationQueue, ArbitrationTask, make_arbitration_scorer |
| Source | [arbitration.py](../../../harness/encre/memdir/arbitration.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ArbitrationTask` | class | `class ArbitrationTask` | The single task shape of the funnel. | EXPOSED |
| `ArbitrationQueue` | class | `class ArbitrationQueue` | Durable, deduplicated, budget-capped arbitration task list. | EXPOSED |
| `ArbitrationExecutor` | class | `class ArbitrationExecutor` | The single executor: drain the queue through the math gate. | EXPOSED |
| `make_arbitration_scorer` | function | `def make_arbitration_scorer(backend_getter: Callable[[], Any]) -> Callable[..., Any]` | Build the injected ``submit_fn`` from a backend getter. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_REEXPORTED_IMPORTS`

## Module constants

| Name | Value |
|---|---|
| `KIND_GRAY_REVIEW` | `'gray_review'` |
| `KIND_REPLAY` | `'low_density_replay'` |
| `KIND_CONTRADICTION` | `'contradiction_arbiter'` |
| `KIND_DISTILL` | `'distill_hypothesis'` |
| `KIND_CURATE` | `'memory_curate'` |
| `KIND_FEEDBACK` | `'user_feedback'` |
| `ARBITRATION_MAX_PENDING` | `200` |
| `_MAX_REPLACE_CHARS` | `2000` |
| `_DISTILL_CONFIDENCE_CAP` | `0.6` |
| `_DISTILL_CONFIDENCE_FLOOR` | `0.3` |
| `_DISTILL_CROSSCHECK_HI` | `0.55` |
| `_DISTILL_CROSSCHECK_TOLERANCE` | `0.25` |
| `_DISTILL_TYPE_WHITELIST` | `('fact', 'preference', 'decision', 'lesson')` |

## Classes

### `ArbitrationTask`

Visibility: **EXPOSED** · The single task shape of the funnel.

| Field | Type | Default |
|---|---|---|
| `kind` | `str` | `` |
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
| `dedupe_key` | `def dedupe_key() -> str` | Identity used to keep duplicate questions out of the funnel. | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-serialisable dict representation. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> ArbitrationTask` | Rebuild a task from a dict (see :meth:`to_dict`). | PUBLIC |

### `ArbitrationQueue`

Visibility: **EXPOSED** · Durable, deduplicated, budget-capped arbitration task list.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `enqueue` | `def enqueue(kind: str, subject: dict[str, Any], *, session_id: str='') -> ArbitrationTask \| None` | Enqueue one arbitration task (deduplicated, budget-capped). | PUBLIC |
| `enqueue_replay` | `def enqueue_replay(experience: Any, significance: float) -> ArbitrationTask \| None` | Producer door for the judge's edge band (duck-typed experience). | PUBLIC |
| `enqueue_contradiction` | `def enqueue_contradiction(old_id: str, old_content: str, new_id: str, new_content: str, *, old_confidence: float=0.0, new_confidence: float=0.0, session_id: str='') -> ArbitrationTask \| None` | Producer door for the curator's contradiction pairs. | PUBLIC |
| `enqueue_distill` | `def enqueue_distill(subject: dict[str, Any], *, session_id: str='') -> ArbitrationTask \| None` | Producer door for the periodic distiller's mined hypotheses. | PUBLIC |
| `enqueue_curate` | `def enqueue_curate(subject: dict[str, Any], *, session_id: str='') -> ArbitrationTask \| None` | Producer door for the periodic batch-curation pass. | PUBLIC |
| `enqueue_feedback` | `def enqueue_feedback(record: dict[str, Any]) -> ArbitrationTask \| None` | Producer door for explicit user thumbs-up/down ratings. | PUBLIC |
| `pending` | `def pending() -> list[ArbitrationTask]` | A snapshot copy of the pending tasks, oldest first. | PUBLIC |
| `claim` | `def claim(limit: int) -> list[ArbitrationTask]` | Atomically reserve up to `limit` pending tasks for one drain. | PUBLIC |
| `release` | `def release(task: ArbitrationTask) -> None` | Release a claim that produced no verdict this window. | PUBLIC |
| `mark_done` | `def mark_done(task: ArbitrationTask, verdict: dict[str, Any]) -> None` | Record an accepted verdict (removes the task from pending). | PUBLIC |
| `mark_dropped` | `def mark_dropped(task: ArbitrationTask, reason: str) -> None` | Record a dropped task (invalid verdict, budget, or identity). | PUBLIC |
| `stats` | `def stats() -> dict[str, Any]` | Funnel statistics for the evolution surface. | PUBLIC |

### `ArbitrationExecutor`

Visibility: **EXPOSED** · The single executor: drain the queue through the math gate.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `drain_async` | `async def drain_async(limit: int \| None=None) -> dict[str, int]` | Process up to ``limit`` pending tasks (async context). | PUBLIC |
| `drain` | `def drain(limit: int \| None=None) -> dict[str, int]` | Sync wrapper around :meth:`drain_async` for daemon threads. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `make_arbitration_scorer` | `def make_arbitration_scorer(backend_getter: Callable[[], Any]) -> Callable[..., Any]` | Build the injected ``submit_fn`` from a backend getter. | EXPOSED |
