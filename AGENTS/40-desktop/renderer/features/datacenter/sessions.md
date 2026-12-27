# `desktop/renderer/src/features/datacenter/sessions.ts`

| Field | Value |
|---|---|
| Size | 157 lines |
| Source | [sessions.ts](../../../../../desktop/renderer/src/features/datacenter/sessions.ts) |

## Chips

通用 is the default kind and carries **no** chip — the absence of an identity chip is the
通用 label. Only 工作 (`mode.workspace`) and connector platforms (`row.platform`) get an
identity chip, and `archived` adds its own. `channelLabel()` (used by the module page's
filter dropdown) still maps `normal` → `mode.normal` and `workspace` → `mode.workspace`.

## Sibling lists

`buildSessionList` is shared beyond conversations: `countKey` swaps the trailing figure
(`datacenter.sessMessages` by default, `datacenter.ownerRecords` for the record-owner lists),
`chips`/`time`/`count` hide parts of the row, `badgeKey` draws a leading badge from a row
property (an automation firing's state), and `idKey` chooses which row property becomes
`data-sid` — automation rows hand over `session_id` so a firing opens the conversation it ran.
`icon: "subagent"` draws the shared sub-agent glyph instead of a lucide icon.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `channelLabel` | function | `export function channelLabel(channel: string): string {` | PUBLIC |
| `SessionListOptions` | type | `export type SessionListOptions = { icon?: string; chips?: boolean; time?: boolean; countKey?: string; badgeKey?: string; idKey?: string; count?: boolean };` | PUBLIC |
| `buildSessionList` | function | `export function buildSessionList(rows: Row[], opts: SessionListOptions = {}): string {` | PUBLIC |

## INTERNAL — non-exported functions

`sessionChips`
