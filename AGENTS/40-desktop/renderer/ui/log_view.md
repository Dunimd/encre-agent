# `desktop/renderer/src/ui/log_view.ts`

| Field | Value |
|---|---|
| Size | 352 lines |
| Source | [log_view.ts](../../../../desktop/renderer/src/ui/log_view.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `LogViewHandle` | interface | `export interface LogViewHandle {` | PUBLIC |
| `LogViewOptions` | interface | `export interface LogViewOptions {` | PUBLIC |
| `mountLogView` | function | `export function mountLogView(host: HTMLElement, opts: LogViewOptions = {}): LogViewHandle {` | PUBLIC |

## Options

`LogViewOptions.toolbar` (default `false`) adds the top-right filter bar. It is
opt-in because this viewer has two hosts: the Settings logs page mounts it bare,
while the data center's run-log module passes `{ toolbar: true }` and gets the
same matching logic as every other data-center module:

- a **level** dropdown and a **source** dropdown, both built with the shared
  `ui/dropdown.ts` (`renderDropdownImpl` / `bindDropdownImpl`) from the distinct
  values actually present in the loaded entries, with `datacenter.filterAll` as
  the "all" option;
- the shared **date range** (`ui/date_range.ts::mountDateRange`) filtering on the
  day part of the entry timestamp.

The three controls carry stable ids (`log-filter-level`, `log-filter-source`,
`log-filter-range`) and live in `.log-toolbar-slot` spans inside `.log-toolbar`
(`styles/110-settings-shell.css`). `syncToolbar()` rebuilds the dropdowns only
when the option key changes and mounts the date range once; every load-more and
every 5 s poll calls it before repainting, so a new source or level appears in
the bar without a remount.

## Filtering

`visible()` is the single filtered view: level, source and day range applied to
`allEntries`. The table, the right-click context menu (copy row / copy all) and
the count all read it, so a filtered view copies exactly what is on screen. When
lines exist but the filters hide all of them the table shows the shared empty
state (`datacenter.statEmpty`) instead of a blank pane.

## Table

One card, the record table's card: `.log-table` is a `--radius-md` frame with
`--bg-primary`, and its scroller `.log-table-body` holds the header and the rows
together. The header is `position: sticky` inside that scroller, so the four
columns keep one flex layout and one 18px gutter with the rows under them — no
scrollbar-width drift between header and data. Header cells inherit the header's
type (12px/600 uppercase on `--bg-secondary`) through
`.log-table-header .log-cell`, never the data cell's mono format. Rows are
`.log-row` inside `.log-rows`; the level pill follows the app's own badge
(`.model-active-badge`: 11px scale, `--radius-sm`, a 10% tone wash). An empty or
fully filtered view hides the header (`.log-table.is-empty`) instead of labelling
a blank frame.

## INTERNAL — non-exported functions

`paintIcons`, `visible`, `emptyState`, `render`, `syncToolbar`, `loadMore`,
`onCtx`, `onDocClick`, `onScroll`
