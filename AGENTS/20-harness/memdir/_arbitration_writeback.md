# `harness/encre/memdir/_arbitration_writeback.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 582 lines |
| Tag | — |
| `__all__` | — |
| Source | [_arbitration_writeback.py](../../../harness/encre/memdir/_arbitration_writeback.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_ArbitrationWritebackMixin`

## Classes

### `_ArbitrationWritebackMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_validate_distill` | `def _validate_distill(verdict: dict[str, Any] \| None) -> dict[str, Any] \| None` | The math gate for distilled hypotheses (fail-closed, zero writes). | INTERNAL |
| `_validate_curate` | `def _validate_curate(verdict: dict[str, Any] \| None) -> dict[str, Any] \| None` | The math gate for batch-curation verdicts (fail-closed). | INTERNAL |
| `_validate_feedback` | `def _validate_feedback(verdict: dict[str, Any] \| None) -> dict[str, Any] \| None` | The math gate for explicit user ratings (fail-closed). | INTERNAL |
| `_write_back_distill` | `def _write_back_distill(task: ArbitrationTask, verdict: dict[str, Any]) -> bool` | Admit one validated hypothesis through the graph's single entry. | INTERNAL |
| `_write_back_curate` | `def _write_back_curate(task: ArbitrationTask, verdict: dict[str, Any]) -> bool` | Apply one validated curation verdict: merge or keep. | INTERNAL |
| `_move_to` | `def _move_to(entry_id: str, target: float, reason: str) -> bool` | Move one node's confidence to ``target`` via outcome feedback. | INTERNAL |
| `_intake_candidate` | `def _intake_candidate(content: str, confidence: float, *, suggested_type: str, task: ArbitrationTask) -> Any \| None` | Intake a new node through the graph's single entry point. | INTERNAL |
| `_write_back` | `def _write_back(task: ArbitrationTask, verdict: dict[str, Any]) -> bool` | Apply one validated verdict through the regular write paths. | INTERNAL |
| `_publish_audit` | `def _publish_audit(task: ArbitrationTask, verdict: dict[str, Any]) -> None` | Announce one accepted verdict on the backbone (audit only). | INTERNAL |
| `_feedback_prompt` | `def _feedback_prompt(task: ArbitrationTask) -> str` | Render one explicit user rating into the user turn of the call. | INTERNAL |
