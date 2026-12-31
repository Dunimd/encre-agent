# `harness/encre/loop/phases/tools_prepare.py`

**Purpose** — Primary tool-call preparation and gating for the tools phase.

| Field | Value |
|---|---|
| Package | `harness.encre.loop.phases` |
| Size | 729 lines |
| `__all__` | — |
| Source | [tools_prepare.py](../../../../harness/encre/loop/phases/tools_prepare.py) |

## Exposed / public API

Split out of `tools.py` to keep the loop modules under the
file-size budget; the host module composes/re-exports every name below, so
existing imports keep working.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `PrepareToolsMixin` | class | `class PrepareToolsMixin` | Primary tool preparation and permission gating. Records `policy_decision` (`PolicyDecision.allow`) after the permission engine allows/grants a tool call. |
| `_session_has_tool_work` | function | `def _session_has_tool_work(messages: list[dict[str, Any]]) -> bool` | True when the transcript holds at least one non-``submit_review`` tool call. |
