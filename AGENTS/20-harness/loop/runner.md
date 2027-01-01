# `harness/encre/loop/runner.py`

**Purpose** — The agent loop runner: assembles the loop from mixins and drives the phase pipeline.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 758 lines |
| Tag | — |
| `__all__` | — |
| Source | [runner.py](../../../harness/encre/loop/runner.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreLoop` | class | `class EncreLoop` | Turn-by-turn conversational agent loop with full recovery and tooling. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_MAIN_SESSION_HARD_TURN_CAP` | `int(os.environ.get('ENCRE_MAX_TURNS_HARD_CAP', '100000'))` |

## Classes

### `EncreLoop` (_LoopWiringMixin, LoopControlMixin, LoopSupportMixin, PhasePromptMixin, PhaseCompactMixin, PhaseModelMixin, PhaseRecoveryMixin, PhaseEndOfTurnMixin, PhaseToolsMixin, PhaseExecuteMixin)

Visibility: **PUBLIC** · Turn-by-turn conversational agent loop with full recovery and tooling.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `current_context_usage` | `def current_context_usage() -> dict[str, Any] \| None` | Recompute the per-request context composition on demand. | PUBLIC |
| `run` | `async def run(prompt: str, system_prompt: str \| None=None, custom_instructions: str='', slash_command_mode: str='', slash_commands: list[dict[str, Any]] \| None=None, output_schema: dict \| type \| None=None) -> AsyncGenerator[AgentEvent]` | Acquire the durable session execution claim, run one turn, renew its lease and settle the fence. | PUBLIC |
| `_run_owned` | `async def _run_owned(prompt: str, system_prompt: str \| None=None, custom_instructions: str='', slash_command_mode: str='', slash_commands: list[dict[str, Any]] \| None=None) -> AsyncGenerator[AgentEvent]` | Run body executed while the caller owns the per-loop run lease; installs the memory project scope for the run. | INTERNAL |
| `_run_impl` | `async def _run_impl(prompt: str, system_prompt: str \| None=None, custom_instructions: str='', slash_command_mode: str='', slash_commands: list[dict[str, Any]] \| None=None) -> AsyncGenerator[AgentEvent]` | Execute one agent turn; the pluggable phase-pipeline driver. | INTERNAL |
| `submit_delegation` | `async def submit_delegation(request: DelegationRequest) -> Any` | Run one `DelegationRequest` through the loop's delegation engine — the single request-based delegation entry. | PUBLIC |

## Notes

- `run()` acquires the durable claim from `ExecutionKernel` before touching run-scoped state. Another process or loop cannot own the same session concurrently; stale owners are rejected by the fencing token.
- The active run renews its lease and settles `completed`, `failed` or `cancelled` through the same claim. A lost fence is logged and cannot overwrite the new owner.
- Each run installs a fresh cancellation event (`_cancel_event`) and rebinds the mode driver to it, so a cancel that arrives for run N can never pre-cancel run N+1.
- Session sidecars (idempotency journal, trajectory log) are bound at run start from `session.store_key` through `StorePort`; a resumed session keeps writing to its own directory instead of a guessed `data/sessions/<id>` path.
- The run body executes inside `project_scope(loop._memory_project)`, so concurrent sessions in different workspaces keep independent memory recall scope.
- Before `_run_impl`, `_run_owned` sets the bash workspace ContextVar from `sandbox.confinement_workspace(self)`: general mode always binds the session files directory (sub-agents use the parent's via `loop.files_session_id`), and workspace mode binds the configured workspace when it exists. Shells therefore never receive an empty confinement root in general mode.
- `_run_impl` resets `recovery_engine.budget` once per run; a completed `EndOfTurn` re-arms it for the next model/tool iteration, while post-stream retry iterations (which skip `EndOfTurn`) keep their spent budget and stop when exhausted. It also calls `_finalize_cancelled_turn()` before the first model request so a prior cancelled run's deferred cleanup cannot leave orphan `tool_use` blocks for the new turn.
- A `TurnExit` (`PhaseAction.EXIT`) from `PostStreamPhase` converges the skipped turn tail via `runner_misc._finalize_exit_turn()`, which dispatches the registered tail phase from the run-start pipeline snapshot and then runs the shared turn bookkeeping (turn_count, hooks, TurnEnded, rollback commit, phase journal, post-tools checkpoint), so normal text-only answers receive full turn bookkeeping and phase replacement is respected on exit paths too.
- Before entering the turn loop, `_run_impl` validates the active pipeline with `missing_required_phases()` and raises `ValueError("phase pipeline is missing required phase(s): ...")` when a lifecycle-required phase is absent; optional phases (`session_start`, `pre_model_compact`, `secondary_tools`, `post_tool_compact`) remain removable.
- `_run_owned`'s `finally` emits the session-end hook once (`_emit_session_end_once`) and cleans up persistent terminal sessions once per run; neither fires inside retry iterations.

## Split modules

Implementation methods/helpers live in [runner_misc.md](runner_misc.md) and are composed into the class above (re-exported where noted).
