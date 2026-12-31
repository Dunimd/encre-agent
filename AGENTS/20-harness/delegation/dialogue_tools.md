# `harness/encre/delegation/dialogue_tools.py`

**Purpose** — Tool factories for the peer dialogue channel.

| Field | Value |
|---|---|
| Package | `harness.encre.delegation` |
| Size | 743 lines |
| `__all__` | — |
| Source | [dialogue_tools.py](../../../harness/encre/delegation/dialogue_tools.py) |

## Exposed / public API

Split out of the host module to keep files under the size budget; the host
module re-exports every name below, so import from there.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `build_peer_tools` | function | `def build_peer_tools(entry: RosterEntry, domain: PeerDialogueDomain) -> list` | Peer-facing tools; the sender identity is the closure-bound roster id.  Args: |
| `receipt_text` | function | `def receipt_text(receipt: dict) -> str` |  |
| `build_orchestrator_tools` | function | `def build_orchestrator_tools(domain: PeerDialogueDomain) -> list` | Moderation + observation tools for the MAIN agent. Jurisdiction (mandatory, 2026-12-29): the orchestrator READS everything (roster, traffic ledger) and governs team LEADERS and non-team agents; team members are refused with ``governed_by_leader``. Owns the downward half of the leader channel (``message_team_leader``). |
| `build_team_leader_tools` | function | `def build_team_leader_tools(entry: RosterEntry, domain: PeerDialogueDomain) -> list` | Member-scoped moderation tools for the TEAM LEADER (``terminate_team_member`` / ``forbid_team_communication`` / ``dissolve_team_group``); every domain call passes ``caller="team_leader"`` + the leader's team id, and the domain rejects anything outside that team. Never registered on members. |
| `ensure_orchestrator_tools` | function | `def ensure_orchestrator_tools(registry: Any, domain: PeerDialogueDomain) -> list` | Idempotently register the moderation tools on the MAIN agent's registry; also (re-)registers the orchestrator's permanent roster entry as the Team Leader's delivery target. |

Tool-name sets: `PEER_TOOL_NAMES` (6 peer-only tools),
`ORCHESTRATOR_TOOL_NAMES` (7 root-only tools, including `message_team_leader`
and `read_team_traffic`), `TEAM_LEADER_TOOL_NAMES` (3 leader-only tools,
stripped from every child loop that is not the team leader), and
`SHARED_COLLAB_TOOL_NAMES` (the 4 Team task-board tools
`list_team_tasks`, `create_team_task`, `claim_team_task`, `update_team_task`
plus the 3 cross-session messaging tools `send_session_message`,
`list_session_messages`, `list_session_targets`). The three role-exclusive
sets are pairwise disjoint and disjoint from the shared set.

`build_peer_tools`, `build_orchestrator_tools`, and `build_team_leader_tools`
all prepend the single shared builder `_build_shared_collab_tools`, which
registers exactly `SHARED_COLLAB_TOOL_NAMES` (sender bound to the active loop
session id via `_current_session_id`). The
task-board tools resolve the owning root session from the active loop's
`session.metadata` (`team_parent_session_id` / `parent_session_id` / `team_id`).
