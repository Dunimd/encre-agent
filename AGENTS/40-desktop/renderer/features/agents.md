# `desktop/renderer/src/features/agents.ts`

Live cross-session Agent task center projected from server-pushed snapshots.

| Field | Value |
|---|---|
| Source | [agents.ts](../../../../desktop/renderer/src/features/agents.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `Agents` | class | `export class Agents {` | PUBLIC |

## Behavior

- Requests `get_agent_tasks` on `open()` and consumes the pushed `agent_tasks`
  frame via the `encre:agent-tasks` DOM event.
- Re-requests when `team_state` or session-list state changes while visible.
- `open()` adds `#main-content.agents-mode`, marks `#btn-sidebar-agents`
  active, and shows `#agents-view` through `showViewAnimated()`; `close(immediate = false)`
  hides it through `hideViewAnimated()` and removes `agents-mode` in the
  transition's `onHidden` callback (or synchronously with `immediate`) so the
  chat surface only returns after the agents page is fully gone.
- Renders sub-agents (shared `subagentGlyph()`) and Team shared tasks with
  localized status/kind labels; empty states use the shared `emptyCenter`
  primitives.
