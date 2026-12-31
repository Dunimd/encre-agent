# `core/encre_agent/protocol/handlers/team.py`

**Purpose** — Team snapshot query handlers.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 197 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [team.py](../../../../core/encre_agent/protocol/handlers/team.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TeamHandlers` | class | `class TeamHandlers` | Read-only Team record handler mixin plus change push. | PUBLIC |

## Classes

### `TeamHandlers`

Visibility: **PUBLIC** · Read-only Team record handler mixin plus change push.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_ensure_team_listener` | `def _ensure_team_listener() -> None` | Bind the Team runtime change callback once per handler. | INTERNAL |
| `_on_team_changed` | `def _on_team_changed(session_id: str, team: dict[str, Any] \| None) -> None` | Fan out `team_state` to all connections on every Team record save/delete. | INTERNAL |
| `_h_get_team` | `async def _h_get_team(ws: Any, msg: ClientGetTeam) -> None` | Reply with `team_state` carrying the asked session's persisted Team record (or `None`). | INTERNAL |
| `_h_get_agent_tasks` | `async def _h_get_agent_tasks(ws: Any, msg: ClientGetAgentTasks) -> None` | Push `agent_tasks` with the cross-session projection of sub-agent sessions and Team records. | INTERNAL |