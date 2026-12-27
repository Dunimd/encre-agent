# `desktop/renderer/src/features/datacenter/module.ts`

| Field | Value |
|---|---|
| Size | 578 lines |
| Source | [module.ts](../../../../../desktop/renderer/src/features/datacenter/module.ts) |

## Owner drill-in

`subagents` and `autohistory` open on their **owners**, the workspaces way: `ownerGroups()`
folds the module's rows by `row.owner` (one row per delegating agent / automation task, with
`N records` and the newest activity), a click calls `enterOwner()`, and the page then lists
that owner's own records. **Both levels are the same single-line list** — a sub-agent run draws
its task, and an automation firing draws its state badge, result text and start time
(`executionStateLabel()` reuses the automation panel's wording; the task name is already in the
breadcrumb). Clicking either row calls `onOpenSession()` with the row's session id, so a record
opens the conversation it actually ran in the read-only trace page instead of being a dead row.
The breadcrumb gains a fourth level; `exitDrill()` walks back. Rows whose `owner` is empty are
grouped under `datacenter.ownerUnknown` (未归属) — never under a guessed agent. Nothing is
refetched on drill-in: the rows are already in memory, so the list cannot disagree with the
count that opened it.

## Workspace rows

The `workspaces` module reuses `sessions.ts::buildSessionList` with
`{ icon: "monitor", chips: false, time: false }` (the workspace manager's own glyph): a
workspace row is already inside the scope its breadcrumb names, so it draws no identity
chip and no timestamp — only the name and the `N messages` figure core computed from the
sessions that workspace really holds.

## Run log

The `runlog` module mounts the shared viewer with the data-center toolbar:
`mountLogView(this.slot(), { toolbar: true })`. That gives the log the same top-right
matching as every other module — a level dropdown, a source dropdown and the shared date
range — while the Settings logs page keeps mounting the same viewer bare.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ModulePageOptions` | interface | `export interface ModulePageOptions {` | PUBLIC |
| `ModulePage` | class | `export class ModulePage {` | PUBLIC |

## INTERNAL — non-exported functions

`columnsFor`, `executionStateLabel`
