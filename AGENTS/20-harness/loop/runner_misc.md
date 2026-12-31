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
| `delegate` | `async def delegate(self, prompt: str, system_prompt: str='', max_turns: int=0, max_tokens: int=0, model: str='', api_key: str='', base_url: str='', tool_policy: str='all', progress_callback: Any=None, event_callback: Any=None, session_id: str \| None=None, cache_context: Any=None, permission_mode: str='', model_index: int \| None=None, mode: Any=None, isolated: bool=False, origin_metadata: dict[str, Any] | None=None) -> dict[str, Any]` | Delegate one unit of work to a child agent (public entry). |
| `_resolve_structured_output` | `async def _resolve_structured_output(self, text, schema_dict, schema_type, prompt) -> tuple[Any, str, str]` | Validate structured output and run at most one corrective model call. |
| `_finalize_exit_turn` | `async def _finalize_exit_turn(self, t: TurnContext) -> None` | Converge turn tail, journal, post-tools checkpoint, orphan-tool repair and session-end attribution on `TurnExit`. |
| `_emit_session_end_once` | `async def _emit_session_end_once(self) -> None` | Fire `on_session_end` exactly once per run. |
| `_record_session_end` | `def _record_session_end(self, *, exc=None, hint='') -> None` | Attribute session end once; persists audit ledger and `meta.json` through the session's own store key (never a cwd-relative data path). |

## Notes

- `_drive_phases` uses a bounded rendezvous queue; a `TurnExit` becomes `PhaseAction.EXIT`.
- `_finalize_exit_turn` runs `_phase_end_of_turn` once (unless cancelled) and records `TURN_COMPLETED_EVENT_TYPE`, so normal text-only answers still increment `turn_count`, emit `TurnEnded`, commit rollback snapshots and dispatch memory judgment.
- `_run_owned` calls `_emit_session_end_once()` and cleans persistent terminal sessions in its `finally`; retry iterations never tear down hooks or shells early.
