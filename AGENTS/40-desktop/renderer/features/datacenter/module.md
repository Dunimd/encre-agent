# `desktop/renderer/src/features/datacenter/module.ts`

| Field | Value |
|---|---|
| Size | 603 lines |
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

The `runlog` module mounts the shared viewer with the data-center toolbar and an
external header host: `mountLogView(this.slot(), { toolbar: true, toolbarHost })`,
where `toolbarHost` is `.dc-log-toolbar-slot` in `.dc-page-bar`. The level/source/date
controls therefore sit on the breadcrumb row like every other module's filter instead of
stacking under it; the `.log-view` uses the page gutter with a 1440px centred cap
(`230-datacenter.css`) rather than the full-bleed edge-to-edge width or the narrower
1080px record-table column. Every module empty state follows the project standard: the
unified `.si-empty-center` (no table/card frame, centred both axes) with the module's own
registry icon (including the shared `subagentGlyph()` for subagents) and
`datacenter.emptyModule` (`暂无{name}`); the workspaces drill-in uses the workspace monitor
icon with the drilled workspace name. The run-log viewer receives that icon/copy through
`emptyIcon` / `emptyText` for both empty and filtered-empty results. The Settings logs
page keeps mounting the same viewer bare.

## Pagination

Every list in the module renders at most `PAGE_SIZE` (50) rows from the shared
`ui/pager.ts` and switches pages with `pagerHtml` instead of extending the page:
generic record tables, session and workspace lists, automation/sub-agent owner and
detail lists, the workspace drill-in, and the run-log viewer (receives `pageSize:
PAGE_SIZE`). `renderPaged(rows, body)` slices the current filtered rows, appends the
pager, and `bindPager(scope, rows, onPage)` re-renders on `[data-page]` clicks; the
workspace drill-in passes its own `mine` rows and repaint closure so page clicks stay
inside the drilled workspace. Page size and pager markup have one canonical
implementation in `ui/pager.ts`.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ModulePageOptions` | interface | `export interface ModulePageOptions {` | PUBLIC |
| `ModulePage` | class | `export class ModulePage {` | PUBLIC |

## INTERNAL — non-exported functions

`columnsFor`, `executionStateLabel`
