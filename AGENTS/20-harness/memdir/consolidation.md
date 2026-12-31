# `harness/encre/memdir/consolidation.py`

**Purpose** — Nightly consolidation: the consolidation half of the memory graph.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 133 lines |
| Tag | — |
| `__all__` | GRAY_ZONE_HI, GRAY_ZONE_LO, ConsolidationPass, evolution_snapshot, evolution_tree, load_evolution_config, resolve_evolution_model, save_evolution_config |
| Source | [consolidation.py](../../../harness/encre/memdir/consolidation.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `load_evolution_config` | function | `def load_evolution_config() -> dict[str, Any]` | Load the evolution config (missing keys -> defaults, corrupt -> all). | EXPOSED |
| `save_evolution_config` | function | `def save_evolution_config(cfg: dict[str, Any]) -> None` | Persist the evolution config (failure logged only). | EXPOSED |
| `resolve_evolution_model` | function | `def resolve_evolution_model(key: str='evolution_model') -> str` | Resolve an explicit evolution model override; empty falls back to the first enabled model, never the active session. | EXPOSED |
| `ConsolidationPass` | class | `class ConsolidationPass` | Scheduled corpus-wide consolidation pass over the memory graph. | EXPOSED |
| `evolution_snapshot` | function | `def evolution_snapshot(store: Any=None, *, queue: Any=None, persist: bool=True) -> dict[str, Any]` | Collect the evolution graph's data for a growth surface. | EXPOSED |
| `evolution_tree` | function | `def evolution_tree(store: Any=None) -> dict[str, Any]` | Collect the memory corpus's evolution graph for the settings surface. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_REEXPORTED_IMPORTS`

## Module constants

| Name | Value |
|---|---|
| `GRAY_ZONE_LO` | `0.45` |
| `GRAY_ZONE_HI` | `0.6` |
| `_EVOLUTION_TREE_MAX_NODES` | `200` |
| `_EVOLUTION_DEFAULTS` | 13-key shared evolution config defaults |

`_EVOLUTION_DEFAULTS` is the single schema/default source for the desktop panel:
the unified autonomy system (`autonomy_enabled`, `autonomy_daily_budget`,
`autonomy_quiet_start/end`, `autonomy_idle_after`, `autonomy_max_turns`,
`autonomy_tick`, `consolidation_interval_hours`, `autonomy_tool_mode`,
`autonomy_tool_budget`), environment observation (`env_app_scan`,
`env_file_scan`) and the shared model override (`evolution_model`). Autonomy, consolidation consolidation and proactive
reports share the one switch, quiet window and daily budget. Readers hot-load
these keys through `load_evolution_config()`; the admin route validates and
merge-writes them.

## Classes

### `ConsolidationPass`

Visibility: **EXPOSED** · Scheduled corpus-wide consolidation pass over the memory
graph. It owns no thread: the autonomy governor's consolidation window offers the clock every
tick and the consolidator gates itself (periodic floor + idle drive), so the
governor only provides the timing.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `maybe_run` | `def maybe_run() -> bool` | Offered by the governor each tick: runs one pass when the periodic floor and the idle gate allow, else no-op. The persisted `autonomy_enabled` switch is hot-read before the enabled gate (constructor flag only fills a missing key), so toggling autonomy/consolidation in the settings panel applies without a restart. | PUBLIC |
| `run_once` | `def run_once() -> dict[str, Any]` | Run one full consolidation pass and write the consolidation report. The decay sweep runs with `archive=False` (the consolidation hides nothing): the summary carries `archived` (0), `fade_candidate_count` and the measured `fade_candidates` for Firmiana's review. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_config_path` | `def _config_path() -> str` | Path of the shared evolution config file (ciphertext at rest). | INTERNAL |
| `load_evolution_config` | `def load_evolution_config() -> dict[str, Any]` | Load the evolution config (missing keys -> defaults, corrupt -> all). | EXPOSED |
| `resolve_evolution_model` | `def resolve_evolution_model(key: str='evolution_model') -> str` | Resolve an explicit evolution model override; empty falls back to the first enabled model, never the active session. | EXPOSED |
| `save_evolution_config` | `def save_evolution_config(cfg: dict[str, Any]) -> None` | Persist the evolution config (failure logged only). | EXPOSED |
| `_read_state` | `def _read_state(name: str) -> dict[str, Any]` | Read one evolution state file (missing/corrupt -> empty dict). | INTERNAL |
| `_local_midnight` | `def _local_midnight(ts: float) -> float` | Local midnight of the calendar day containing `ts`. | INTERNAL |
| `_belief_flow` | `def _belief_flow(entries: Any, days: int = 14) -> dict[str, Any]` | Project the recent belief flow from `metadata.confidence_history[].at\|delta` (positive = strengthened, negative = weakened) and `decay.last_access` (recall, bucketed by the latest recall day). Returns day buckets plus window totals and `confirmation_rate`. | INTERNAL |
| `evolution_snapshot` | `def evolution_snapshot(store: Any=None, *, queue: Any=None, persist: bool=True) -> dict[str, Any]` | Collect the evolution graph's data for a growth surface. Sections include `competence.curve` (per-turn effort) and `learning_eval` (fixed-suite rounds), and — when a store is passed — a `graph` section whose evidence counters (`confirmations`, `contradictions`, `retrieval_hits`) expose noise that was recalled far more often than it was ever confirmed, plus `belief_flow` (the last 14 local calendar days of confidence-history deltas — `strengthened` / `weakened` — and recalls bucketed by `decay.last_access`, with window totals and `confirmation_rate`). | EXPOSED |
| `evolution_tree` | `def evolution_tree(store: Any=None) -> dict[str, Any]` | Collect the memory corpus's evolution graph for the settings surface. Nodes carry the evidence split (`confirmations`, `contradictions`, `retrieval_hits`, `observations`) next to `access_count`. | EXPOSED |
