# `harness/encre/improve/evolution/proactive.py`

**Purpose** — The proactive governor: diurnal-autonomy decisions as pure math.

| Field | Value |
|---|---|
| Package | `encre.improve.evolution` |
| Size | 758 lines |
| Tag | — |
| `__all__` | AutonomyPlan, Ewma, ProactiveGovernor, RollingBudget |
| Source | [proactive.py](../../../../harness/encre/improve/evolution/proactive.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `Ewma` | class | `class Ewma` | Exponentially weighted moving average with clamped bounds. | EXPOSED |
| `RollingBudget` | class | `class RollingBudget` | Sliding-window count budget (deque of run timestamps, no I/O). | EXPOSED |
| `AutonomyPlan` | class | `class AutonomyPlan` | One concrete, machine-checkable duty for a bounded self-run. | EXPOSED |
| `ProactiveGovernor` | class | `class ProactiveGovernor` | Decides *whether* and *what* to self-run; never runs anything itself. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_AUTONOMY_ENABLED_KEY`, `_AUTONOMY_ENABLED_DEFAULT`, `_AUTONOMY_IDLE_AFTER_KEY`, `_AUTONOMY_IDLE_AFTER_DEFAULT`, `_AUTONOMY_WATCH_INTERVAL_KEY`, `_AUTONOMY_WATCH_INTERVAL_DEFAULT`, `_AUTONOMY_TICK_KEY`, `_AUTONOMY_TICK_DEFAULT`, `_AUTONOMY_MAX_TURNS_KEY`, `_AUTONOMY_MAX_TURNS_DEFAULT`, `_AUTONOMY_DAILY_BUDGET_KEY`, `_AUTONOMY_DAILY_BUDGET_DEFAULT`, `_AUTONOMY_QUIET_START_KEY`, `_AUTONOMY_QUIET_START_DEFAULT`, `_AUTONOMY_QUIET_END_KEY`, `_AUTONOMY_QUIET_END_DEFAULT`, `_AUTONOMY_SELF_DIRECTED_KEY`, `_AUTONOMY_SELF_DIRECTED_DEFAULT`, `_AUTONOMY_SELF_DIRECTED_INTERVAL_KEY`, `_AUTONOMY_SELF_DIRECTED_INTERVAL_DEFAULT`, `_ENGAGEMENT_HORIZON_SECONDS`, `_EWMA_FLOOR`, `_EWMA_CEILING`, `_EWMA_ALPHA`, `_EWMA_ADMISSION_MIN`, `_hot_config`, `_in_quiet_hours`

## Module constants

| Name | Value |
|---|---|
| `_AUTONOMY_ENABLED_KEY` | `'autonomy_enabled'` |
| `_AUTONOMY_ENABLED_DEFAULT` | `True` |
| `_AUTONOMY_IDLE_AFTER_KEY` | `'autonomy_idle_after'` |
| `_AUTONOMY_IDLE_AFTER_DEFAULT` | `1800.0` (presence/idle threshold for speech, consolidation and same-duty cooldown; not a work gate) |
| `_AUTONOMY_WATCH_INTERVAL_KEY` | `'autonomy_watch_interval'` |
| `_AUTONOMY_WATCH_INTERVAL_DEFAULT` | `1800.0` (minimum seconds between two goal/session watch duties) |
| `_AUTONOMY_TICK_KEY` | `'autonomy_tick'` |
| `_AUTONOMY_TICK_DEFAULT` | `600.0` |
| `_AUTONOMY_MAX_TURNS_KEY` | `'autonomy_max_turns'` |
| `_AUTONOMY_MAX_TURNS_DEFAULT` | `8` |
| `_AUTONOMY_DAILY_BUDGET_KEY` | `'autonomy_daily_budget'` |
| `_AUTONOMY_DAILY_BUDGET_DEFAULT` | `6` |
| `_AUTONOMY_QUIET_START_KEY` | `'autonomy_quiet_start'` |
| `_AUTONOMY_QUIET_START_DEFAULT` | `0` |
| `_AUTONOMY_QUIET_END_KEY` | `'autonomy_quiet_end'` |
| `_AUTONOMY_QUIET_END_DEFAULT` | `7` |
| `_AUTONOMY_SELF_DIRECTED_KEY` | `'autonomy_self_directed'` |
| `_AUTONOMY_SELF_DIRECTED_DEFAULT` | `True` |
| `_AUTONOMY_SELF_DIRECTED_INTERVAL_KEY` | `'autonomy_self_directed_interval'` |
| `_AUTONOMY_SELF_DIRECTED_INTERVAL_DEFAULT` | `6 * 3600.0` (minimum seconds between two self-directed plans) |
| `_ENGAGEMENT_HORIZON_SECONDS` | `6 * 3600.0` |
| `_EWMA_FLOOR` | `0.05` |
| `_EWMA_CEILING` | `0.95` |
| `_EWMA_ALPHA` | `0.3` |
| `_EWMA_ADMISSION_MIN` | `0.35` |
| `_EWMA_PRIOR` | `0.5` (neutral prior the score starts from and relaxes back to) |
| `_EWMA_MEMORY_HALF_LIFE_SECONDS` | `24 * 3600.0` (stale-evidence decay half-life) |

## Classes

### `Ewma`

Visibility: **EXPOSED** · Exponentially weighted moving average with clamped bounds.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(alpha: float=_EWMA_ALPHA, floor: float=_EWMA_FLOOR, ceiling: float=_EWMA_CEILING, prior: float=_EWMA_PRIOR) -> None` | Starts from the neutral prior, not raw data. | PUBLIC |
| `update` | `def update(sample: float) -> float` | Fold one observation in [0, 1] by alpha-blending from the prior; returns the new value. | PUBLIC |
| `restore` | `def restore(value: float) -> None` | Seed the average from a persisted value (cross-restart memory). | PUBLIC |
| `relax` | `def relax(toward: float, factor: float) -> float` | Pull the average toward `toward` by `factor` in [0, 1] (evidence decay). | PUBLIC |
| `admission` | `@property def admission() -> float` | The usefulness score a duty must clear to be admitted. | PUBLIC |

### `RollingBudget`

Visibility: **EXPOSED** · Sliding-window count budget (deque of run timestamps, no I/O).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(window_seconds: float, cap: int, *, calendar_day: bool = False) -> None` | Rolling window by default; `calendar_day=True` resets at local midnight. | PUBLIC |
| `_horizon` | `def _horizon(now: float) -> float` | Start timestamp of the active window (local midnight for calendar-day budgets). | INTERNAL |
| `_sweep` | `def _sweep(now: float) -> None` |  | INTERNAL |
| `allows` | `def allows(now: float) -> bool` | True when one more run fits inside the window cap. | PUBLIC |
| `record` | `def record(now: float) -> None` | Charge one run against the budget. | PUBLIC |
| `spent` | `def spent(now: float) -> int` | Runs charged inside the current window. | PUBLIC |
| `stamps` | `def stamps() -> list[float]` | Snapshot of charged run timestamps (for persistence). | PUBLIC |
| `restore` | `def restore(stamps: Any) -> None` | Restore persisted timestamps (invalid items ignored). | PUBLIC |

### `AutonomyPlan`

Visibility: **EXPOSED** · One concrete, machine-checkable duty for a bounded self-run.

| Field | Type | Default |
|---|---|---|
| `kind` | `str` | `` |
| `prompt` | `str` | `` |
| `max_turns` | `int` | `` |
| `reason` | `str` | `` |
| `key` | `str` | `` |
| `created_at` | `float` | `field(default_factory=time.time)` |

### `ProactiveGovernor`

Visibility: **EXPOSED** · Decides *whether* and *what* to self-run; never runs anything itself.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `_state_path` | `@staticmethod def _state_path() -> Any` | Path of the governor's persisted state (ciphertext at rest). | INTERNAL |
| `_load_state` | `def _load_state() -> None` | Restore the learned usefulness score, budget stamps, watch/self-directed clocks and `last_watch_event_seq` from the last process. | INTERNAL |
| `_save_state` | `def _save_state() -> None` | Persist usefulness score + timestamp, `budget_stamps`, `last_self_directed_at`, `last_watch_at` and `last_watch_event_seq` (best-effort, never raises). | INTERNAL |
| `_relax_usefulness` | `def _relax_usefulness(ts: float) -> None` | Decay stale evidence toward `_EWMA_PRIOR` (1-day half-life) so a low score can recover instead of locking out discretionary duties forever. | INTERNAL |
| `note_activity` | `def note_activity(now: float \| None=None) -> None` | Record user-side activity (a turn ended); resets the idle/presence clock. | PUBLIC |
| `user_idle` | `def user_idle(now: float \| None=None) -> bool` | True when the user has been inactive past the idle threshold; presence signal only, never blocks background work or speech. | PUBLIC |
| `plan` | `def plan(entries: list[Any], *, memory_groom: dict[str, Any] \| None=None, watch_due: dict[str, Any] \| None=None, now: float \| None=None) -> AutonomyPlan \| None` | Return the next duty to self-run, or ``None``. Always-on work gate: never blocked by user activity or quiet hours. Bounded by in-flight, `autonomy_enabled`, and per-duty cadence; the read-only `goal_watch` duty is paced by `autonomy_watch_interval` (unless a new host `watch_due["event_seq"]` exceeds `last_watch_event_seq`, which is urgent and bypasses the interval), and does not consume the shared daily budget. A newer watch event updates and persists `last_watch_event_seq` so one event schedules one watch run. Other duties obey the budget cap and same-duty cooldown (a cap of 0 disables all duties including watch). Records the budget (non-watch), updates `last_watch_at`/`last_self_directed_at` and persists state on admission. | PUBLIC |
| `_select_duty` | `def _select_duty(cfg: dict[str, Any], entries: list[Any], ts: float, memory_groom: dict[str, Any] \| None=None, *, watch_due: dict[str, Any] \| None=None) -> AutonomyPlan \| None` | Priority: due commitment → host-reported goal/session watch when `watch_due["due"]` is true and either `watch_due["event_seq"]` is newer than `last_watch_event_seq` (urgent) or `autonomy_watch_interval` elapsed → qualifying memory review (usefulness-gated) → rate-limited `self_directed` window (only when no owed duty is due, `autonomy_self_directed` is on, usefulness ≥ admission, and the interval since `_last_self_directed_at` elapsed). | INTERNAL |
| `watch_plan` | `def watch_plan(cfg: dict[str, Any], watch_due: dict[str, Any] \| None=None, *, reason: str='', key: str='goal-watch') -> AutonomyPlan` | Build one read-only goal/session watch plan (`kind="goal_watch"`): `self_run_brief()` + the `evolution/self_run_watch` prompt; the host's `watch_due` reason is carried as the plan reason. | PUBLIC |
| `self_directed_plan` | `def self_directed_plan(cfg: dict[str, Any], *, reason: str='', key: str='self-directed') -> AutonomyPlan` | Build the agent's own-initiative plan (`kind="self_directed"`): `self_run_brief()` + the `evolution/self_run_explore` prompt. Doing nothing is an explicit valid outcome. | PUBLIC |
| `memory_review_plan` | `def memory_review_plan(cfg: dict[str, Any], memory_groom: dict[str, Any] \| None=None, *, reason: str='', key: str='memory-groom') -> AutonomyPlan` | Build one model-driven memory review plan: deficits (including `fade_candidates`) and the top `fade_details` (id/type/score/age/half_life/importance/durable/protected/content) are hints in the `self_run_memory` prompt; the model decides whether/how to act with `memory_*` tools. | PUBLIC |
| `_commitment_plan` | `def _commitment_plan(cfg: dict[str, Any], entry: Any) -> AutonomyPlan \| None` | Build the self-run for one due commitment (content-shaped). | INTERNAL |
| `_run_turns` | `def _run_turns(cfg: dict[str, Any]) -> int` | Turn ceiling per run from config (bounded below by 1). | INTERNAL |
| `begin_run` | `def begin_run() -> None` | Mark a run as started (idempotent; :meth:`plan` sets it too). | PUBLIC |
| `finish_run` | `def finish_run(plan: AutonomyPlan \| None) -> None` | Close a run and open the engagement window for its verdict. | PUBLIC |
| `_settle_outcomes` | `def _settle_outcomes(now: float, *, engaged: bool) -> None` | Score finished runs against the engagement horizon. | INTERNAL |
| `heartbeat_maintenance` | `def heartbeat_maintenance() -> None` | Expire verdicts whose horizon passed with no user turn (ignored). | PUBLIC |
| `tick_seconds` | `@property def tick_seconds() -> float` | Heartbeat cadence (hot-read). | PUBLIC |
| `snapshot` | `def snapshot() -> dict[str, Any]` | Diagnostics surface (desktop settings / admin); `enabled` and `budget_cap` hot-read the shared config, while spent count, idleness, in-flight state, usefulness, pending verdicts, `last_self_directed_at`, `last_watch_at` and `last_watch_event_seq` report live process state. | PUBLIC |

