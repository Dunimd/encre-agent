# `harness/encre/improve/evolution/_engine_profile_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.improve.evolution` |
| Size | 584 lines |
| Tag | — |
| `__all__` | — |
| Source | [_engine_profile_part.py](../../../../harness/encre/improve/evolution/_engine_profile_part.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_STABLE_TYPES`, `_STABLE_EXEMPT_ORIGIN`, `_STABLE_MIN_CONFIDENCE`, `_STABLE_MIN_CONFIRMATIONS`, `_STABLE_MAX_ENTRIES`, `_STABLE_MAX_CHARS`, `_STABLE_ENTRY_CHARS`, `_shingles`, `_SelfEvolutionProfileMixin`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.improve.evolution.engine')` |
| `_STABLE_TYPES` | `frozenset({'preference', 'decision', 'fact', 'lesson'})` |
| `_STABLE_EXEMPT_ORIGIN` | `'explicit_suggestion'` |
| `_STABLE_MIN_CONFIDENCE` | `0.75` |
| `_STABLE_MIN_CONFIRMATIONS` | `2` |
| `_STABLE_MAX_ENTRIES` | `3` |
| `_STABLE_MAX_CHARS` | `420` |
| `_STABLE_ENTRY_CHARS` | `110` |

## Classes

### `_SelfEvolutionProfileMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `stable_profile_entries` | `def stable_profile_entries() -> list[Any]` | Select the graph's high-confidence knowledge about the user. | PUBLIC |
| `stable_profile_block` | `def stable_profile_block() -> str` | Render the stable profile as a prompt block (empty when none). | PUBLIC |
| `note_turn_outcome` | `def note_turn_outcome(*, accepted: bool, correction: str='', session_id: str='') -> dict[str, int]` | Bind the turn that just ended to the memories it actually used. | PUBLIC |
| `snapshot` | `def snapshot() -> dict[str, Any]` | The evolution surface's data (delegates to the one exporter). | PUBLIC |
| `request_reflect` | `def request_reflect(reason: str='', scope: str='') -> dict[str, Any]` | Queue one reflect (consolidation consolidation) duty for the governor. | PUBLIC |
| `request_memory_review` | `def request_memory_review(reason: str='') -> dict[str, Any]` | Queue one model-driven memory review duty for the governor. | PUBLIC |
| `request_verify` | `def request_verify(skill_id: str, reason: str='') -> dict[str, Any]` | Queue one skill-verification duty for the governor. | PUBLIC |
| `_push_control_request` | `def _push_control_request(entry: dict[str, Any]) -> bool` | Append one control request, deduped and bounded. | INTERNAL |
| `drain_control_requests` | `def drain_control_requests() -> list[dict[str, Any]]` | Pop every queued control request (the governor's per-tick feed). | PUBLIC |
| `pending_control_requests` | `def pending_control_requests() -> list[dict[str, Any]]` | Snapshot the queued control requests without draining them. | PUBLIC |
| `submit_veto` | `def submit_veto(task_id: str='', *, entry_id: str='', reason: str='', session_id: str='') -> dict[str, Any]` | Apply a user veto over one evolution decision -- and make it stick. | PUBLIC |
| `_undo_landed_verdict` | `def _undo_landed_verdict(task: Any, veto_reason: str, result: dict[str, Any]) -> None` | Reverse one executed arbitration verdict on the graph. | INTERNAL |
| `_veto_node_direct` | `def _veto_node_direct(entry_id: str, veto_reason: str, result: dict[str, Any]) -> None` | Veto one node without a task: reject the node itself. | INTERNAL |
| `reflect` | `def reflect(budget: Any=None) -> Any` | Run one idle-time self-evolution pass through the port. | PUBLIC |
| `status` | `def status() -> dict[str, Any]` | A tiny liveness record for diagnostics. | PUBLIC |

