# `harness/encre/improve/autonomy/governor.py`

**Purpose** — The Firmiana governor: the ONE heartbeat of the self-evolution
system. It replaced four uncoordinated triggers (the loop's autonomy
heartbeat, the dream's timer thread, the Firmiana memory-followup poll and the
core `CommitmentWatcher` scan loop): every idle-time duty flows through
exactly one tick, in strict priority order — control requests → commitment
scan → dream window → autonomy duty. The user always wins: the governor
yields whenever any live loop reports a turn in flight. Self-runs go
through the delegation engine as isolated child loops with a per-request
`AgentMode.IDLE` override.

| Field | Value |
|---|---|
| Package | `encre.improve.autonomy.governor` |
| `__all__` | AutonomyGovernor, get_shared_autonomy_governor |
| Source | [governor.py](../../../../harness/encre/improve/autonomy/governor.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AutonomyGovernor` | class | `class AutonomyGovernor` | The single scheduler of every idle-time evolution duty (owns the heartbeat task, the commitment-scan clock and the skill-verifier registry). | EXPOSED |
| `get_shared_autonomy_governor` | function | `def get_shared_autonomy_governor(engine: Any=None) -> AutonomyGovernor` | Process-level singleton bound to the shared evolution engine. | EXPOSED |

## Classes

### `AutonomyGovernor`

Visibility: **EXPOSED**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(engine: Any) -> None` | Bind the shared evolution engine. | PUBLIC |
| `ensure_started` | `def ensure_started() -> None` | Idempotently start the heartbeat task on the running event loop (no-op without one). | PUBLIC |
| `stop` | `async def stop() -> None` | Cooperative stop; safe to call twice. | PUBLIC |
| `status` | `def status() -> dict[str, Any]` | Liveness record for the manage tool and the desktop Firmiana card (`running`, `live_loops`, tick cadence, last commitment scan, verifier count, local `today`, `autonomy_runs_today` counted from the work log, and runs). | PUBLIC |
| `wake_firmiana` | `def wake_firmiana(*, reason: str='', source: str='wake_word', session_id: str=FIRMIANA_SESSION_ID) -> dict[str, Any]` | Wake Firmiana: queue one model-driven memory review (`request_memory_review`), never editing memory in the bottom layer (requires `memory` grant). | PUBLIC |
| `set_task_creator` | `def set_task_creator(creator: Any) -> None` | Register the product-layer bridge that creates real scheduled tasks for Firmiana. | PUBLIC |
| `firmiana_speak` | `def firmiana_speak(text: str, *, kind: str='conversation', reason: str='', evidence: Any=None) -> dict[str, Any]` | Initiate a proactive Firmiana conversation on `firmiana-main` (requires the `proactive` grant; denial audits `missing_scope="proactive"`). | PUBLIC |
| `firmiana_create_task` | `def firmiana_create_task(*, title: str, prompt: str, cron: str='', fire_at: float \| None=None, reason: str='', metadata: dict[str, Any] \| None=None) -> dict[str, Any]` | Create a real scheduled task on the user's behalf (requires the `proactive` grant). | PUBLIC |
| `register_skill_verifier` | `def register_skill_verifier(verifier: Any) -> None` | Register a verify-duty executor (idempotent by identity). | PUBLIC |
| `_heartbeat` | `async def _heartbeat() -> None` | Tick on the proactive governor's cadence until stopped. | INTERNAL |
| `_tick` | `async def _tick() -> None` | One tick: control requests → commitment scan → dream window → autonomy duty. The duty stage first requires a live loop that owns a delegation engine, so planning can never burn a daily budget slot for a self-run that nothing can host. | INTERNAL |
| `_execute_control_request` | `async def _execute_control_request(request: dict[str, Any]) -> None` | Run one Firmiana/user-requested duty (`reflect` / `verify` / `memory_review`; the review runs as a model-driven self-run). | INTERNAL |
| `_scan_commitments` | `def _scan_commitments() -> None` | One pass over due commitments; stage metadata is written before the `commitment_due` announcement (write-before-announce). | INTERNAL |
| `_dream_tick` | `async def _dream_tick() -> None` | Offer the clock to `NightlyConsolidator.maybe_run` in a worker thread via `asyncio.to_thread`, so gated dream tools do not refuse a nested asyncio loop on the heartbeat thread; the consolidator gates itself. | INTERNAL |
| `_execute_plan` | `async def _execute_plan(plan: Any) -> None` | Run the proactive math governor's plan through the one delegation path (origin stamp + `autonomy_run` event). Authority is deny-by-default **per duty**: `_PLAN_SCOPES` maps `memory_groom → memory`, `commitment` / `self_directed → proactive`, any other kind → `evolution`; a missing scope audits `plan_denied` and skips the plan. `memory_groom` plans without the `system` grant run with `tool_policy="memory"` (memory tools only, nothing wider); other plans drop to `tool_policy="readonly"` without `system` (audited as `tool_policy_downgraded`). The model decides and uses the tools itself — no bottom-layer consolidation, curation or forced arbitration drain. | INTERNAL |
| `_builtin_skill_check` | `def _builtin_skill_check(skill_id: str, reason: str) -> None` | Fallback verify duty when no `SkillVerifier` is registered: reports whether the skill still resolves in a live loop's registry (`verify_result` / `verify_unavailable`), never fabricating acceptance results. | INTERNAL |
| `_execution_loop` | `def _execution_loop() -> Any` | Round-robin over live loops with a delegation engine, so one workspace cannot starve the others. | INTERNAL |

## Module constants

| Name | Value |
|---|---|
| `_COMMITMENT_SCAN_MIN_INTERVAL` | `60.0` |
| `_PLAN_SCOPES` | `{'memory_groom': 'memory', 'commitment': 'proactive', 'self_directed': 'proactive'}` |

[End of file.]
