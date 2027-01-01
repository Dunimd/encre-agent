# `harness/encre/loop/runner_misc.py`

**Purpose** — Auxiliary run-loop methods split out of :mod:`encre.loop.runner`.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 472 lines |
| `__all__` | — |
| Source | [runner_misc.py](../../../harness/encre/loop/runner_misc.py) |

## Exposed / public API

Split out of `runner.py` to keep the loop modules under the
file-size budget; the host module composes/re-exports every name below, so
existing imports keep working.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `RunnerMiscMixin` | class | `class RunnerMiscMixin` | Auxiliary methods for the run loop. |
| `_MAIN_SESSION_HARD_TURN_CAP` | constant | — | Module constant. |

## `RunnerMiscMixin` members

| Member | Signature | Purpose |
|---|---|---|
| `submit_delegation` | `async def submit_delegation(self, request: DelegationRequest) -> Any` | Run one `DelegationRequest` through the loop's delegation engine — the single request-based entry used by SDK, tools, schedulers, teams and autonomy. |
| `_resolve_structured_output` | `async def _resolve_structured_output(self, text, schema_dict, schema_type, prompt) -> tuple[Any, str, str]` | Validate structured output and run at most one corrective model call. |
| `_finish_turn_bookkeeping` | `async def _finish_turn_bookkeeping(self) -> None` | Single canonical path for turn-completion journaling and the optional post-tools checkpoint (normal finish and `TurnExit` finish). |
| `_finalize_exit_turn` | `async def _finalize_exit_turn(self, t: TurnContext, turn_phases: list[Any]) -> None` | Converge the registered turn-tail phase from the run-start pipeline snapshot exactly once on `TurnExit`, then run the shared bookkeeping, orphan-tool repair and session-end attribution. |
| `_emit_session_end_once` | `async def _emit_session_end_once(self) -> None` | Fire `on_session_end` exactly once per run. |
| `_record_session_end` | `def _record_session_end(self, *, exc=None, hint='') -> None` | Attribute session end once; persists audit ledger and `meta.json` through the session's own store key (never a cwd-relative data path). |

## Notes

- `_drive_phases` uses a bounded rendezvous queue; a `TurnExit` becomes `PhaseAction.EXIT`.
- `_finalize_exit_turn` dispatches the phase marked `finalizes_turn_exit` (or named `end_of_turn`) from the run-start `turn_phases` snapshot with `t.final_exit = True`, so a same-name replacement runs and an unregistered tail stays absent on both normal and exit paths. `_finish_turn_bookkeeping` is the single implementation for `TURN_COMPLETED_EVENT_TYPE` journaling and the post-tools checkpoint.
- `_run_owned` calls `_emit_session_end_once()` and cleans persistent terminal sessions in its `finally`; retry iterations never tear down hooks or shells early.
