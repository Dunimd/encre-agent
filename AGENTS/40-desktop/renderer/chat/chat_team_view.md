# `desktop/renderer/src/chat/chat_team_view.ts`

| Field | Value |
|---|---|
| Size | 184 lines |
| Source | [chat_team_view.ts](../../../../desktop/renderer/src/chat/chat_team_view.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `TeamMemberStatus` | type | `export type TeamMemberStatus = "idle" \| "running" \| "completed" \| "failed";` | PUBLIC |
| `TeamMemberRun` | interface | `export interface TeamMemberRun { ... }` | PUBLIC |
| `collectTeamMembers` | function | `export function collectTeamMembers(messages: Message[], team: TeamRecord \| null): TeamMemberRun[]` | PUBLIC |
| `teamStatusLabel` | function | `export function teamStatusLabel(status: TeamMemberStatus): string` | PUBLIC |
| `renderTeamViewImpl` | function | `export function renderTeamViewImpl(root: HTMLElement, messages: Message[], team: TeamRecord \| null, onOpen?: (sessionId: string, name: string, status: TeamMemberStatus, isLeader: boolean) => void): void` | PUBLIC |

Renders the session Team's roster in the right-hand Sub-agents tab from the
canonical persistent Team record (`TeamRecord`, supplied by the `get_team` /
`team_state` snapshot and live backend pushes), not from the leader's final
tool-result transcript. The leader card is ALWAYS the first row — even before a
leader session is bound and when there are zero members. It shows only the
Leader title (`chat.orchestrationLeader`) plus a shared `statusDot(...)`
indicator next to it (no role tag, no idle hint, no task summary line), and is
always clickable into the tab's Leader identity profile (emits
`isLeader: true`, never resumes a session). Non-leader `members` render below as
borderless compact `.team-member-row` records (not boxed cards) with the
`sessionInner.fromSubAgents` tag and an edge-to-edge empty state built with
`emptyState(...)` when none exist. The latest Team tool call only decides
whether the leader is still `running`. Cards use the shared `subagentGlyph()`
and call the sidebar's `onOpen(sessionId, name, status, isLeader)` callback,
which opens the Leader identity profile or the member's transcript INSIDE the
Sub-agents tab — Team members never enter the conversation breadcrumb. Ordinary
sub-agents keep using the breadcrumb path. The roster layout has a fixed top
`.team-leader-slot` that holds the Leader card and never scrolls, followed by a
scrollable `.team-members-scroll` list of delegated member records.