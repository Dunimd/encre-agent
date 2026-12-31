# `harness/encre/improve/evolution/engine.py`

**Purpose** — The Self-Evolution engine: one owner for everything that learns.

| Field | Value |
|---|---|
| Package | `encre.improve.evolution` |
| Size | 775 lines |
| Tag | — |
| `__all__` | SelfEvolutionEngine, bridge_gateway_hooks, emit_gateway_hook, get_shared_evolution_engine |
| Source | [engine.py](../../../../harness/encre/improve/evolution/engine.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SelfEvolutionEngine` | class | `class SelfEvolutionEngine` | Owns every learning component with one lifecycle and one config. | EXPOSED |
| `get_shared_evolution_engine` | function | `def get_shared_evolution_engine(evolution: Any=None) -> SelfEvolutionEngine` | Return the process-wide :class:`SelfEvolutionEngine`, creating it once. | EXPOSED |
| `emit_gateway_hook` | function | `def emit_gateway_hook(kind: str, payload: Any) -> None` | Fire one gateway hook event, fire-and-forget and fully defensive. | EXPOSED |
| `bridge_gateway_hooks` | function | `def bridge_gateway_hooks(bus: Any) -> None` | Subscribe one bridge per bus mirroring memory/skill events to hooks. | EXPOSED |
| `get_running_evolution_engine` | function | `def get_running_evolution_engine() -> SelfEvolutionEngine \| None` | Return the shared engine when it is already running, else ``None``. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_SurfaceEvent`

## Module constants

| Name | Value |
|---|---|
| `_STABLE_TYPES` | `frozenset({'preference', 'decision', 'fact', 'lesson'})` |
| `_STABLE_EXEMPT_ORIGIN` | `'explicit_suggestion'` |
| `_STABLE_MIN_CONFIDENCE` | `0.75` |
| `_STABLE_MIN_CONFIRMATIONS` | `2` (confirmed outcomes, never retrieval count) |
| `_STABLE_MAX_ENTRIES` | `6` |
| `_STABLE_MAX_CHARS` | `900` |
| `_STABLE_ENTRY_CHARS` | `200` |

## Classes

### `SelfEvolutionEngine`

Visibility: **EXPOSED** · Owns every learning component with one lifecycle and one config.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(*, event_bus: Any=None, evolution: Any=None) -> None` |  | PUBLIC |
| `bind_runtime` | `def bind_runtime(loop: Any) -> None` | Register a loop as a live runtime (weakly). | PUBLIC |
| `unbind_runtime` | `def unbind_runtime(loop: Any) -> None` | Drop one loop's runtime binding (loop closing). | PUBLIC |
| `mark_autonomy_run` | `def mark_autonomy_run(session_id: str, *, kind: str, reason: str, parent_session_id: str='') -> None` | Register a machine-initiated (autonomy) run by its session id. | PUBLIC |
| `autonomy_origin_for` | `def autonomy_origin_for(session_id: str) -> dict[str, Any] \| None` | The origin stamp for a registered autonomy session, or ``None``. | PUBLIC |
| `add_event_listener` | `def add_event_listener(fn: Any) -> None` | Register a sync ``fn(kind, event)`` surface listener. | PUBLIC |
| `notify_surface` | `def notify_surface(kind: str, session_id: str='', payload: Any=None) -> None` | Push a non-bus engine event to the surface listeners. | PUBLIC |
| `attach` | `def attach(bus: Any) -> None` | Bind graph, curator and satellites to an event backbone. | PUBLIC |
| `start` | `def start() -> None` | Start the engine's daemon side: the harness-owned autonomy governor (`encre.improve.autonomy.governor`). | PUBLIC |
| `stop` | `def stop() -> None` | Stop the governor heartbeat (awaits or schedules the async stop). | PUBLIC |
| `stable_profile_entries` | `def stable_profile_entries() -> list[Any]` | Select the graph's high-confidence knowledge about the user: project-scoped, never contradicted, confirmed by real user outcomes (never retrieval or autonomy acceptance), de-duplicated and capped at 6. | PUBLIC |
| `stable_profile_block` | `def stable_profile_block() -> str` | Render the stable profile as a prompt block (empty when none). | PUBLIC |
| `snapshot` | `def snapshot() -> dict[str, Any]` | The evolution surface's data (delegates to the one exporter). | PUBLIC |
| `note_turn_outcome` | `def note_turn_outcome(*, accepted: bool, correction: str='', session_id: str='') -> dict[str, int]` | Bind the turn that just ended to the memories it used: confirm up to 8 hits on acceptance, contradict up to 3 *seed* hits on correction. Sessions registered by `mark_autonomy_run` emit `source="autonomy"` and are audit-only. | PUBLIC |
| `reflect` | `def reflect(budget: Any=None) -> Any` | Run one idle-time self-evolution pass through the port. | PUBLIC |
| `request_memory_review` | `def request_memory_review(reason: str='') -> dict[str, Any]` | Queue one model-driven memory review duty (`kind="memory_review"`) for the governor; the bottom layer only queues, the model decides with `memory_*` tools. | PUBLIC |
| `status` | `def status() -> dict[str, Any]` | A tiny liveness record for diagnostics (includes the port's status); `long_term` / `buffer` count only entries exposed by `visible_entries()` so archived nodes and superseded tombstones are excluded. `memory_unreadable` / `unreadable_layers` flag the case where a layer file holds bytes but decrypted to no record, so a caller can show "unknown" instead of a silent zero. | PUBLIC |

Owned port handles (set in `__init__`, `None` when construction failed):
`evolution_port` (`DefaultEvolutionPort`), `write_gate` (`EvolutionWriteGate`),
`probation` (`ProbationLedger`).  The engine registers `ToolExperienceStrategy` and
`MemoryConsolidationStrategy`; the agent surface registers `FeedbackStrategy` and
`SkillCrystallisationStrategy`.

### `_SurfaceEvent`

Visibility: **INTERNAL** · Minimal event shape for non-bus engine notifications.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(kind: str, session_id: str='', payload: Any=None) -> None` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_shared_evolution_engine` | `def get_shared_evolution_engine(evolution: Any=None) -> SelfEvolutionEngine` | Return the process-wide :class:`SelfEvolutionEngine`, creating it once. | EXPOSED |
| `record_user_feedback` | `def record_user_feedback(*, session_id: str, message_id: str, rating: str, prompt: str='', answer: str='', source: str='desktop') -> dict[str, Any]` | Persist one thumbs-up/down rating in the feedback ledger, feed answer lessons, and enqueue a Firmiana-judged arbitration task. | EXPOSED |
| `emit_gateway_hook` | `def emit_gateway_hook(kind: str, payload: Any) -> None` | Fire one gateway hook event, fire-and-forget and fully defensive. | EXPOSED |
| `bridge_gateway_hooks` | `def bridge_gateway_hooks(bus: Any) -> None` | Subscribe one bridge per bus mirroring memory/skill events to hooks. | EXPOSED |
