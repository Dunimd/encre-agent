# `harness/encre/improve/evolution/port.py`

**Purpose** — The one `EvolutionPort` implementation: signal fan-out, idle reflection, the snapshot write gate and the probation ledger.

| Field | Value |
|---|---|
| Package | `harness.encre.improve.evolution` |
| Tag | — |
| `__all__` | DefaultEvolutionPort, EvolutionWriteGate, FeedbackStrategy, MemoryDreamStrategy, ProbationLedger, SkillCrystallisationStrategy, StrategyBase, ToolExperienceStrategy |
| Source | [port.py](../../../../harness/encre/improve/evolution/port.py) |

The turn engine talks only to this class (via `EncreLoop.evolution_port`). It adds no
second memory and no second agent: strategies wrap the existing learner, feedback learner,
learning engine and nightly consolidator.

## Strategies

| Strategy | `name` | Owns | Wired by |
|---|---|---|---|
| `ToolExperienceStrategy` | `tool_experience` | `EncreEvolutionLearner` (success / error / recovery correction) | `SelfEvolutionEngine` |
| `FeedbackStrategy` | `feedback` | `EncreFeedbackLearner` (`CORRECTION` signals only) | `EncreAgent._bind_evolution_strategies` |
| `SkillCrystallisationStrategy` | `skill_crystallisation` | `LearningEngine.analyze_run` on `TURN_END` | `EncreAgent._bind_evolution_strategies` |
| `MemoryDreamStrategy` | `memory_dream` | `NightlyConsolidator.run_once` (dream) | `SelfEvolutionEngine` |

`StrategyBase` supplies no-op defaults so each adapter overrides only its half.

`SkillCrystallisationStrategy` resolves its default ledger as
`<data>/memory/evolution/skill_candidates.json`: only the parent directory is
created through `get_data_dir`, so an existing ledger file is read rather than
passed to `mkdir`.

## Safety

* `EvolutionWriteGate.snapshot(label)` copies `<data>/memory` to
  `<data>/memory/evolution/snapshots/<id>/memory` plus `manifest.json`.
* `restore(id)` first snapshots the current state (`pre-restore:<id>`), copies the
  snapshot into a sibling staging directory, swaps it in with renames (keeping the
  previous tree as a backup until the new tree is in place), carries the pre-restore
  snapshot over, and calls `MemoryLayerStore.reload()`. Undo is itself undoable.
* `protect(entry)` defers to `MemoryLayerStore.is_protected` (human-authored `md:`,
  origin `directive`, `metadata.protected`, and beliefs that earned protection with
  confidence >= 0.9, >= 8 confirmations and zero contradictions).
* `review(snapshot, before, after)` rolls back when `correction_rate`, `rework_rounds` or
  `restatement_rate` rise, or `first_pass_acceptance` / `confirmation_rate` drops, beyond
  0.02 — and only once the window holds at least `_MIN_WINDOW_SAMPLES` new attempts.
* `ProbationLedger` keeps `probation.json`: `degraded` rolls back immediately, `improved`
  commits, and a window that closes without proof rolls back. The window is adaptive per
  task class (memory 8, skill 5), because three turns cannot resolve a two-point change.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `StrategyBase` | class | `class StrategyBase` | No-op `observe` / `recall` / `reflect` defaults | EXPOSED |
| `ToolExperienceStrategy` | class | `class ToolExperienceStrategy(learner)` | Tool experience adapter | EXPOSED |
| `FeedbackStrategy` | class | `class FeedbackStrategy(feedback)` | User-correction adapter | EXPOSED |
| `SkillCrystallisationStrategy` | class | `class SkillCrystallisationStrategy(engine_getter, *, ledger_path=None)` | Turn-end skill crystallisation | EXPOSED |
| `MemoryDreamStrategy` | class | `class MemoryDreamStrategy(consolidator, tool_host=None)` | Dream adapter | EXPOSED |
| `EvolutionWriteGate` | class | `class EvolutionWriteGate(layers=None, *, memory_root=None, snapshot_root=None)` | Snapshot / restore / protect / review | EXPOSED |
| `ProbationLedger` | class | `class ProbationLedger(path=None)` | Promise-keeping window | EXPOSED |
| `DefaultEvolutionPort` | class | `class DefaultEvolutionPort(*, gate=None, ledger=None, competence=None)` | The one port implementation | EXPOSED |

### `DefaultEvolutionPort`

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(strategy: Any) -> None` | Add a strategy, idempotent by name | PUBLIC |
| `strategies` | `def strategies() -> list[Any]` | Registered strategies | PUBLIC |
| `observe` | `def observe(signal: EvolutionSignal) -> None` | Fan out one signal; counts corrections for competence | PUBLIC |
| `recall` | `def recall(query: str, *, limit: int=5, profile: bool=False) -> list[str]` | Merged, de-duplicated guidance | PUBLIC |
| `reflect` | `def reflect(budget: SleepBudget \| None=None) -> EvolutionReport` | Snapshot → strategies → metrics → settle → review → probation | PUBLIC |
| `settle` | `def settle(task_class: str, outcome: str) -> None` | Settle probation claims, restoring on rollback | PUBLIC |
| `snapshot_state` | `def snapshot_state(label: str='') -> str` | Capture the substrate | PUBLIC |
| `restore_state` | `def restore_state(snapshot_id: str) -> bool` | Restore a snapshot | PUBLIC |
| `status` | `def status() -> dict[str, Any]` | Diagnostics (strategies, probation, curve points, metrics) | PUBLIC |
| `curve` | `def curve(limit: int=200) -> list[dict[str, Any]]` | Trailing effort points from the competence tracker | PUBLIC |
| `digest_session` | `def digest_session(session_id: str, *, depth: str='shallow') -> dict[str, Any]` | Mirror past session history into memory and report what changed. | PUBLIC |
| `groom` | `def groom(*, manual: bool=False) -> dict[str, int]` | Queue a memory grooming pass and report the queue it produced. | PUBLIC |
| `evidence` | `def evidence() -> dict[str, Any]` | Outcome evidence from the memory graph (empty when unavailable). | PUBLIC |

### `EvolutionWriteGate`

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `snapshot` | `def snapshot(label='') -> str` | Copy the memory root; returns the id | PUBLIC |
| `restore` | `def restore(snapshot_id) -> bool` | Mirror a snapshot back | PUBLIC |
| `protect` | `def protect(entry) -> bool` | Machine-immutable node test | PUBLIC |
| `prioritize` | `@staticmethod def prioritize(candidates) -> list` | Corrections > failures/conflicts > repeats | PUBLIC |
| `compare` | `@classmethod def compare(before, after) -> str` | Classify a window as `degraded` / `neutral` / `improved` | PUBLIC |
| `review` | `def review(snapshot_id, before, after) -> bool` | Roll back on regression | PUBLIC |

### `ProbationLedger`

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `open` | `def open(*, task_class, target, snapshot_id, window=None, evidence=None) -> dict` | Register a probationary claim | PUBLIC |
| `settle` | `def settle(task_class: str, outcome: str) -> None` | Advance/close the window | PUBLIC |
| `active` | `def active() -> list[dict]` | Claims still on probation | PUBLIC |
| `all` | `def all() -> list[dict]` | Audit view | PUBLIC |
| `DEFAULT_WINDOW` | `int` | Comparable runs before proof is required (`8`); `_WINDOW_BY_CLASS` overrides it per task class (memory 8, skill 5) | EXPOSED |
