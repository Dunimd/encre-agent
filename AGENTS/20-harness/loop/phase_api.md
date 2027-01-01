# `harness/encre/loop/phase_api.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 306 lines |
| Tag | — |
| `__all__` | — |
| Source | [phase_api.py](../../../harness/encre/loop/phase_api.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PhaseScope` | class | `class PhaseScope` | When a phase executes inside one ``run()`` invocation. | PUBLIC |
| `PhaseAction` | class | `class PhaseAction` | Control-flow action a phase asks the runner to take. | PUBLIC |
| `PhaseResult` | class | `class PhaseResult` | The outcome of one phase execution. | PUBLIC |
| `PhaseOutcome` | class | `class PhaseOutcome` | Mutable accumulator a pipeline driver fills while iterating phases. | PUBLIC |
| `PhaseContext` | class | `class PhaseContext` | Everything a phase needs, handed to :meth:`PhaseProtocol.run`. | PUBLIC |
| `PhaseProtocol` | class | `class PhaseProtocol` | The structural contract every pipeline phase implements. | PUBLIC |
| `LoopPhase` | class | `class LoopPhase` | Base class for phases that delegate to a method on the live loop. | PUBLIC |

## Classes

### `PhaseScope` (Enum)

Visibility: **PUBLIC** · When a phase executes inside one ``run()`` invocation.

### `PhaseAction` (Enum)

Visibility: **PUBLIC** · Control-flow action a phase asks the runner to take.

### `PhaseResult`

Visibility: **PUBLIC** · The outcome of one phase execution.

| Field | Type | Default |
|---|---|---|
| `action` | `PhaseAction` | `PhaseAction.CONTINUE` |
| `reason` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `continue_` | `@classmethod def continue_(reason: str='') -> PhaseResult` | Proceed to the next phase in the pipeline. | PUBLIC |
| `end_turn` | `@classmethod def end_turn(reason: str='') -> PhaseResult` | Skip the remaining phases and start the next turn iteration. | PUBLIC |
| `end_run` | `@classmethod def end_run(reason: str='') -> PhaseResult` | Skip the remaining phases and leave the turn loop. | PUBLIC |
| `exit` | `@classmethod def exit(reason: str='') -> PhaseResult` | Terminate the whole run immediately. | PUBLIC |

### `PhaseOutcome`

Visibility: **PUBLIC** · Mutable accumulator a pipeline driver fills while iterating phases.

| Field | Type | Default |
|---|---|---|
| `action` | `PhaseAction` | `PhaseAction.CONTINUE` |
| `reason` | `str` | `''` |

### `PhaseContext`

Visibility: **PUBLIC** · Everything a phase needs, handed to :meth:`PhaseProtocol.run`.

| Field | Type | Default |
|---|---|---|
| `_loop` | `Any` | `` |
| `turn` | `TurnContext` | `` |
| `sink` | `Callable[[Any], Awaitable[None]] \| None` | `None` |

The loop reference is **private on purpose**: a phase reaches the loop only
through the typed accessors below, so loop internals never become a de-facto
phase API. Built-in phases are `LoopPhase` subclasses and read `self._loop`
directly.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `emit` | `async def emit(event: Any) -> None` | Stream one agent event to the pipeline sink (no-op when unset). | PUBLIC |
| `mode` | `@property def mode() -> AgentMode` | The loop's capability profile mode. | PUBLIC |
| `profile` | `@property def profile() -> ModeProfile` | The resolved per-mode tuning profile. | PUBLIC |
| `config` | `@property def config()` | The loop configuration. | PUBLIC |
| `session` | `@property def session()` | The persistent session this loop drives. | PUBLIC |
| `backend` | `@property def backend()` | The lazily created model backend. | PUBLIC |
| `discovery` | `@property def discovery()` | The tool discovery facade. | PUBLIC |
| `event_bus` | `@property def event_bus()` | The append-only event backbone. | PUBLIC |
| `event_stream` | `@property def event_stream()` | The typed event fan-out projected over the backbone. | PUBLIC |
| `memory_layers` | `@property def memory_layers()` | The layered memory store (may be ``None``). | PUBLIC |
| `hook_system` | `@property def hook_system()` | The lifecycle hook system. | PUBLIC |
| `tool_registry` | `@property def tool_registry()` | The tool registry backing discovery. | PUBLIC |
| `sub_agent_depth` | `@property def sub_agent_depth() -> int` | Nesting depth of this loop (0 = top-level agent). | PUBLIC |
| `evolution` | `@property def evolution()` | The self-evolution port (`loop.evolution_port`); every mode reaches evolution through it. | PUBLIC |

### `PhaseProtocol` (Protocol)

Visibility: **PUBLIC** · The structural contract every pipeline phase implements.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `modes` | `frozenset[AgentMode] \| None` | `` |
| `scope` | `PhaseScope` | `` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `run` | `async def run(ctx: PhaseContext) -> PhaseResult` | Execute the phase and return its control-flow outcome. | PUBLIC |

### `LoopPhase`

Visibility: **PUBLIC** · Base class for phases that delegate to a method on the live loop.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `''` |
| `modes` | `frozenset[AgentMode] \| None` | `None` |
| `scope` | `PhaseScope` | `PhaseScope.TURN` |
| `finalizes_turn_exit` | `bool` | `False` |

`finalizes_turn_exit=True` opts a phase into runner-driven convergence when a prior phase raises `TurnExit`; `EndOfTurnPhase` sets it so tail bookkeeping still runs once on text-only/cancel exits and same-name replacements are honoured.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(loop: Any) -> None` |  | PUBLIC |
| `_stream_through` | `async def _stream_through(ctx: PhaseContext, stream: AsyncIterator[Any]) -> None` | Forward every event of ``stream`` through the context sink. | INTERNAL |
| `run` | `async def run(ctx: PhaseContext) -> PhaseResult` | Execute the phase; concrete adapters override this. | PUBLIC |
