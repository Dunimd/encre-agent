# `harness/encre/memdir/competence.py`

**Purpose** — Task competence: the growth curve that turns guidance into autonomy.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 466 lines |
| Tag | — |
| `__all__` | CLASS_MATCH_JACCARD, COMPETENCE_EWMA_ALPHA, DEMOTION_CUT, DEMOTION_X, TIER_AUTONOMOUS, TIER_GUIDED, TIER_SEMI, CompetenceTracker |
| Source | [competence.py](../../../harness/encre/memdir/competence.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CompetenceTracker` | class | `class CompetenceTracker` | Per-task-class competence curve with a mathematical autonomy ladder. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_CANDIDATE_EVENT`, `_TURN_END_EVENT`, `_SIGNAL_CORRECTION`, `_SIGNAL_SURPRISE`, `_CURVE_MAX_POINTS`, `_load_state`

## Module constants

| Name | Value |
|---|---|
| `CLASS_MATCH_JACCARD` | `0.6` |
| `COMPETENCE_EWMA_ALPHA` | `0.3` |
| `DEMOTION_X` | `0.3` |
| `DEMOTION_CUT` | `0.1` |
| `TIER_GUIDED` | `'guided'` |
| `TIER_SEMI` | `'semi'` |
| `TIER_AUTONOMOUS` | `'autonomous'` |
| `_CANDIDATE_EVENT` | `'memory_candidate'` |
| `_TURN_END_EVENT` | `'phase:turn_end'` |
| `_SIGNAL_CORRECTION` | `'user_correction'` |
| `_SIGNAL_SURPRISE` | `'error_or_surprise'` |

## Classes

### `CompetenceTracker`

Visibility: **EXPOSED** · Per-task-class competence curve with a mathematical autonomy ladder.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(state_path: str \| None=None) -> None` |  | PUBLIC |
| `attach` | `def attach(bus: Any) -> None` | Observe the backbone for judge signals and turn ends. | PUBLIC |
| `_on_event` | `def _on_event(event: Any) -> None` | Bus observer: collect signals, finalise the turn on turn end. | INTERNAL |
| `_note_signals` | `def _note_signals(session_id: str, payload: dict[str, Any]) -> None` | Accumulate judge signals of one candidate into the open turn. | INTERNAL |
| `observe_turn_activity` | `def observe_turn_activity(session_id: str, tool_names: list[str] \| None=None, tool_errors: int=0) -> None` | Record the mechanical shape of the in-flight turn. | PUBLIC |
| `note_correction` | `def note_correction(session_id: str) -> None` | Count one user correction in the open turn (fed by the evolution port). | PUBLIC |
| `finalize_turn` | `def finalize_turn(session_id: str) -> dict[str, Any] \| None` | Close the open turn: score it, update the task class, persist. | PUBLIC |
| `_turn_score` | `@staticmethod def _turn_score(buf: dict[str, Any]) -> float` | Single-turn score: fewer interventions and failures score higher. | INTERNAL |
| `_match_class` | `def _match_class(tools: set[str]) -> dict[str, Any]` | Find the task class whose fingerprint matches, or grow a new one. | INTERNAL |
| `tier_of` | `@staticmethod def tier_of(c: float) -> str` | Map a competence score to its autonomy tier (pure function). | PUBLIC |
| `directive` | `def directive() -> str` | Render the autonomy directive block for the context compiler. | PUBLIC |
| `summary` | `def summary() -> dict[str, Any]` | Aggregate ``attempts`` / ``interventions`` / ``classes`` for the effort metrics. | PUBLIC |
| `curve` | `def curve(limit: int=200) -> list[dict[str, Any]]` | Trailing cumulative effort points (``correction_rate`` per scored turn). | PUBLIC |
| `_save` | `def _save() -> None` | Persist state (called with the lock held; failure is logged only). | INTERNAL |

