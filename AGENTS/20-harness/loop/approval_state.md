# `harness/encre/loop/approval_state.py`

**Purpose** — Pure permission-decision validation and approval `RunState` construction for HITL suspension.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 143 lines |
| Tag | — |
| `__all__` | build_approval_run_state, resolve_permission_decision |
| Source | [approval_state.py](../../../harness/encre/loop/approval_state.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `resolve_permission_decision` | function | `def resolve_permission_decision(decision: bool \| None, remember: bool, approve: bool \| None) -> tuple[bool, bool]` | Validate public permission arguments and return `(decision, remember)`. | PUBLIC |
| `build_approval_run_state` | function | `def build_approval_run_state(*, run_id_prefix: str, session_id: str, active_branch_id: str, session_messages: list[dict[str, Any]], tool_name: str, args: dict[str, Any], tool_call_id: str, reason: str, batch: list[dict[str, Any]] \| None, mode: str, budget_state: dict[str, Any], permission_mode: str, workspace: str, now_ms: int \| None=None, new_id: Callable[[], str] \| None=None) -> RunState` | Build a JSON-safe suspended approval `RunState`, deduplicating completed results and ordering the current call first. | PUBLIC |

## Notes

- Extracted from `loop/control.py` so suspended-approval ordering/deduplication can be unit-tested without constructing an `EncreLoop` (G4 action ② / G12).
- `LoopControlMixin._build_approval_run_state` remains the live-loop gatherer and delegates here; `_resolve_loop_permission` delegates argument validation to `resolve_permission_decision`.
- Covered by `harness/tests/test_loop_approval_state.py`.
