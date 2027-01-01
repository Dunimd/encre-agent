# `harness/encre/improve/autonomy/governor.py`

**Purpose** — The self-evolution heartbeat: one scheduler for every idle-time evolution duty.

| Field | Value |
|---|---|
| Package | `encre.improve.autonomy` |
| Size | 776 lines |
| Tag | — |
| `__all__` | AutonomyGovernor, get_shared_autonomy_governor |
| Source | [governor.py](../../../../harness/encre/improve/autonomy/governor.py) |

## Role

`AutonomyGovernor` is the harness-owned, process-level scheduler that
`SelfEvolutionEngine.start()` builds and starts. One tick, strict priority:

1. **Control-plane requests** — `reflect` / `memory_review` / `verify` duties drained from the engine queue (`drain_control_requests`). A memory review runs as an isolated IDLE self-run through delegation.
2. **Commitment scan** — one scanner (`iter_due_commitments`), stage written before announce, emits `commitment_due` on the engine surface mirror.
3. **Consolidation window** — `ConsolidationPass.maybe_run` in a worker thread.
4. **Environment observation** — `env_observer.tick` in a worker thread.
5. **Autonomy duty** — `proactive.plan(...)` (always-on work gate: budget + EWMA admission + duty selection; a host-provided `evolution.watch_due` adds goal/session watch ahead of memory review and self-directed work; the read-only `goal_watch` duty is paced by `autonomy_watch_interval` and does not consume the shared daily budget, while a newer host `event_seq` makes it urgent and bypasses the interval) executed as an isolated `AgentMode.IDLE` child delegation. It is NOT blocked by turns in flight or user activity: the execution host prefers an idle control-surface/other live loop and otherwise uses the control-surface loop's isolated delegation slot so continuous use never starves Firmiana.

The heartbeat is wakeable: `wake()` interrupts the tick sleep (same loop or another thread) so a host signal — e.g. Firmiana's `notify_session_activity` callback — schedules an immediate `_tick()` without waiting for the full cadence; `stop()` prevents further wakes from succeeding.

`_loop_busy(loop)` classifies a live loop as busy when its state is outside `("idle", "stopped")`; `_any_turn_in_flight()` remains as the read-only diagnostic helper over live loops. `_watch_due()` calls the generic `evolution.watch_due` host hook and returns only a truthy `due` dict; when the hook is absent or fails, autonomy duty selection proceeds without a watch.

Tool policy is config-driven (`_plan_tool_policy`): `memory_groom` plans run
with the `memory` policy (memory tools only); other plans are `readonly`
unless the shared evolution config sets `autonomy_tool_mode=write`, then
`all`. The harness names no persona, grants or product surface — the optional
control surface for surface notices comes from the
`evolution.control_surface_session` host hook (skipped when absent).

The persisted work log lives at `storage_key("runtime", "autonomy_runs.json")`
(bounded to 100 records); `status()` feeds the desktop evolution card.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AutonomyGovernor` | class | `class AutonomyGovernor` | The single scheduler of every idle-time evolution duty. | EXPOSED |
| `get_shared_autonomy_governor` | function | `def get_shared_autonomy_governor(engine: Any = None) -> AutonomyGovernor` | Process-wide governor singleton (engine re-bound on start). | PUBLIC |

## Members

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `ensure_started` | `def ensure_started() -> None` | idempotent heartbeat start on the running loop | PUBLIC |
| `wake` | `def wake() -> bool` | thread-safe waker that interrupts the heartbeat sleep for an immediate tick; False when not started or stopped | PUBLIC |
| `stop` | `async def stop() -> None` | cooperative heartbeat stop (clears the loop/wake handles) | PUBLIC |
| `status` | `def status() -> dict[str, Any]` | liveness + work log record for the desktop card | PUBLIC |
| `register_skill_verifier` | `def register_skill_verifier(verifier: Any) -> None` | register a `SkillVerifier` for verify duties (called by `improve.learning.engine`) | PUBLIC |
| `_heartbeat` / `_tick` | `async def` | the single tick loop (waits on stop/wake events up to `proactive.tick_seconds`; a wake clears the event and ticks immediately) | INTERNAL |
| `_execute_control_request` | `async def` | reflect / memory_review / verify duties | INTERNAL |
| `_scan_commitments` | `def` | the ONE commitment scan | INTERNAL |
| `_consolidation_tick` | `async def` | offer the clock to the consolidator | INTERNAL |
| `_execute_plan` | `async def` | self-run through delegation (`AgentMode.IDLE`, isolated child session) | INTERNAL |
| `_plan_tool_policy` | `staticmethod` | config-driven tool policy (`memory` / `readonly` / `all`) | INTERNAL |
| `_control_surface` | `staticmethod` | `evolution.control_surface_session` hook lookup | INTERNAL |
| `_watch_due` | `staticmethod` | `evolution.watch_due` hook lookup: returns the host dict only when `due` is truthy, else `None` | INTERNAL |
| `_loop_busy` | `staticmethod` | True when a live loop's state is not `idle`/`stopped` | INTERNAL |
| `_execution_loop` | `def` | host preference: idle control-surface loop → any idle loop (round-robin) → control-surface loop even when busy → remaining loops (round-robin) | INTERNAL |
| `_any_turn_in_flight` | `def` | diagnostic: True when any live loop is busy | INTERNAL |
| `_environment_capability_note` | `def` | awareness switches brief appended to the plan prompt | INTERNAL |

## Internal-only symbols

Do not import these across components: `_COMMITMENT_SCAN_MIN_INTERVAL`, `_MAX_RUN_LOG`, `_NON_AUTONOMY_RUN_KINDS`, `_shared_governor`.
