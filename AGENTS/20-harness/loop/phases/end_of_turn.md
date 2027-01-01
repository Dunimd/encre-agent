# `harness/encre/loop/phases/end_of_turn.py`

**Purpose** — End-of-turn phase: the turn tail of the former monolithic ``_run_impl``.

| Field | Value |
|---|---|
| Package | `encre.loop.phases` |
| Size | 798 lines |
| Tag | LOOP PHASE |
| `__all__` | — |
| Source | [end_of_turn.py](../../../../harness/encre/loop/phases/end_of_turn.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PhaseEndOfTurnMixin` | class | `class PhaseEndOfTurnMixin` | Turn tail bookkeeping for one agent turn. | PUBLIC |
| `EndOfTurnPhase` | class | `class EndOfTurnPhase` | Turn-scoped phase: end-of-turn bookkeeping. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_GUARDRAIL_COUNT_MAX_ENTRIES`, `_MEMORY_SCORER_PROMPT`, `_MEMORY_SCORE_KEEP_THRESHOLD`, `_SCORE_NUMBER_RE`, `_parse_memory_score`, `_make_memory_verifier`, `_prune_recent_entries`, `_cleanup_terminal_sessions`

## Module constants

| Name | Value |
|---|---|
| `_GUARDRAIL_COUNT_MAX_ENTRIES` | `128` |
| `_MEMORY_SCORER_PROMPT` | `PromptLoader().load('memory_scorer', category='memdir')` |
| `_MEMORY_SCORE_KEEP_THRESHOLD` | `0.5` |
| `_SCORE_NUMBER_RE` | `re.compile('\\d+(?:\\.\\d+)?')` |

## Classes

### `PhaseEndOfTurnMixin`

Visibility: **PUBLIC** · Turn tail bookkeeping for one agent turn.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_phase_end_of_turn` | `async def _phase_end_of_turn(t: TurnContext) -> None` | Turn tail: grace call, guardrail ladder, telemetry (recording the active backend model with config fallback), bookkeeping. | INTERNAL |
| `_resolve_event_bus` | `def _resolve_event_bus() -> Any` | Return the event backbone, if one is wired into the loop. | INTERNAL |
| `_collect_turn_experiences` | `def _collect_turn_experiences(t: TurnContext) -> list[Experience]` | Collect this turn's judgeable experiences. | INTERNAL |
| `_dispatch_significance_judgment` | `def _dispatch_significance_judgment(t: TurnContext) -> None` | Send this turn's experiences to the judge without blocking. | INTERNAL |
| `_dispatch_safety_reflow` | `def _dispatch_safety_reflow() -> None` | Compile newly learned corrections into permission policies. | INTERNAL |

### `EndOfTurnPhase` (LoopPhase)

Visibility: **PUBLIC** · Turn-scoped phase: end-of-turn bookkeeping.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `run` | `async def run(ctx: PhaseContext) -> PhaseResult` |  | PUBLIC |

## Notes

- Marks `t.end_of_turn_done = True` at entry so the runner can converge exit paths exactly once.
- Sets `finalizes_turn_exit = True` and passes `t.final_exit` into `_phase_end_of_turn(t, final_exit=...)`; a same-name replacement invoked by `_finalize_exit_turn` therefore skips the budget grace message on a text-only/cancel exit just like the built-in phase.
- Increments `session.turn_count`, commits rollback state, emits `TurnEnded`/turn-end triggers and dispatches memory judgment; it also re-arms the shared retry budget (`recovery_engine.budget.reset_turn()`) for the next completed model/tool iteration.
- Persistent terminal session cleanup is not part of this per-iteration phase; it runs once in `runner._run_owned`'s `finally` so shells survive across tool rounds within one run.
- `_phase_end_of_turn(t, final_exit=True)` (used by `_finalize_exit_turn`) skips scheduling a budget grace message because no follow-up model call will run; `t.budget_usage_accounted` prevents charging the same response twice when auto-continue already recorded it.

