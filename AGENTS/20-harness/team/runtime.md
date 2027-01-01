# `harness/encre/team/runtime.py`

**Purpose** — Session-owned persistent team runtime: one team per parent session, one persistent Team Leader, leader-managed members, JSON persistence.

| Field | Value |
|---|---|
| Package | `harness.encre.team` |
| Size | 598 lines |
| Tag | — |
| Source | [team.py](../../../harness/encre/team/runtime.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `run_team_task` | async function | `async def run_team_task(prompt: str, leader_role: str = "", timeout_seconds: float = 0.0, progress_callback: Any = None) -> dict[str, Any]` | Send one task to the session's persistent Team Leader (binds the leader role on the first task, reuses the team/leader afterwards). | PUBLIC |
| `ensure_team` | function | `def ensure_team(parent_session_id: str, workspace: str = "") -> dict[str, Any]` | Return the session's single Team, creating its unbound record (`leader_role=""`, no leader session yet) on first use; idempotent. | PUBLIC |
| `load_team` | function | `def load_team(parent_session_id: str) -> dict[str, Any] \| None` | Load the persisted team record for a parent session. | PUBLIC |
| `list_teams` | function | `def list_teams() -> list[tuple[str, dict[str, Any]]]` | Scan every host-routed session root (`sessions` + `session.storage_roots`) for `*/team.json` and return every persisted Team keyed by parent session id (single source for cross-session views). | PUBLIC |
| `list_team_tasks` | function | `def list_team_tasks(parent_session_id: str) -> list[dict[str, Any]]` | Return this Team's shared task board. | PUBLIC |
| `add_team_task` | function | `def add_team_task(parent_session_id: str, subject: str, *, description: str = "", assignee: str = "", created_by: str = "", blocked_by: list[str] \| None = None) -> dict[str, Any]` | Add a task; blockers start it `blocked`. | PUBLIC |
| `claim_team_task` | function | `def claim_team_task(parent_session_id: str, task_id: str, assignee: str) -> dict[str, Any]` | Claim a ready task as `in_progress`; refuses done/blocked or already-claimed tasks. | PUBLIC |
| `update_team_task` | function | `def update_team_task(parent_session_id: str, task_id: str, *, status: str = "", result: str = "", assignee: str = "") -> dict[str, Any]` | Update status/result and auto-unblock tasks whose blockers completed. | PUBLIC |
| `save_team` | function | `def save_team(parent_session_id: str, team: dict[str, Any]) -> None` | Atomically persist the session's team record at `<session root>/<session_id>/team.json` (default `<data>/sessions`, host-routed via `session.storage_root`) next to `files/`. | PUBLIC |
| `delete_team` | function | `def delete_team(parent_session_id: str) -> None` | Remove a session's team record (session deletion cleanup). | PUBLIC |
| `record_team_member` | function | `def record_team_member(...) -> None` | Record a leader-spawned member run on the parent session's team. | PUBLIC |
| `team_path` | function | `def team_path(parent_session_id: str) -> Path` | Path of `<session root>/<session_id>/team.json`, inside the owning session directory alongside `files/`. | PUBLIC |
| `add_team_listener` | function | `def add_team_listener(callback: Callable[[str, dict[str, Any] \| None], None]) -> None` | Register a synchronous observer notified on every Team record save/delete (used by the WS layer to push `team_state` immediately). | PUBLIC |

## Behavior

- The root loop initializes the session's Team through `ensure_team` at the start of prompt building, before the first prompt is assembled; the system prompt then gets an optional non-mandatory "Session Team" note. The record starts with `leader_role=""` and no leader session, so the main agent still chooses the leader role through the first `agent(mode="team", agent_name=...)` call (default `general`).
- `run_team_task` resolves the active loop via `encre.tools.runtime.resolve_loop`, keys the team by the active session id, binds an unbound leader role (or validates a requested role), and refuses to change a leader once bound.
- The leader is a real delegated sub-agent session resumed across calls (`session_id` on creation, `resume_session_id` afterwards); its system prompt combines the leader role prompt with `prompts/skills/team_leader.prompt`.
- Leader and members are ordinary sub-agents in the same session-scoped peer dialogue domain, so Team members can communicate with each other and the leader via peer-dialogue tools while the main agent retains the orchestrator moderation tools.
- Member runs are recorded by `encre.tools.runtime.submit_delegation` while the active loop is a team leader (`metadata.team_leader` + `metadata.team_id`).
- If the persisted leader session is missing, the same team record is kept and a fresh leader session is started.
- Team-record file IO (`load_team`, `save_team`, `delete_team`) runs inside `encre.sandbox.guard.host_scope()` via `_host_io`, so writes to `<session root>/<session_id>/team.json` are not blocked when the SDK team entry is called from a plugin whose writable roots are narrowed to an empty/no-workspace session.
- `save_team` / `delete_team` notify registered listeners with a JSON-safe snapshot (`None` on delete) so the product layer can push `team_state` immediately on Team creation and member completion; there is no polling timer in the UI.