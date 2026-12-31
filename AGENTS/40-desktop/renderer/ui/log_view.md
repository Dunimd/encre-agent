# `desktop/renderer/src/ui/log_view.ts`

| Field | Value |
|---|---|
| Size | 448 lines |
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
while the data center's run-log module passes `{ toolbar: true, toolbarHost }`
and mounts the bar in the module page header row (beside the breadcrumb) instead
of stacking it above the table. Both get the same matching logic as every other
data-center module:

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

`LogViewOptions.emptyIcon` / `emptyText` override the empty and filtered-empty state's icon and copy; the data center passes the run-log module's own icon and module-specific label, while the default stays `scroll-text` + `settings.aboutLogNoLogs`.

`LogViewOptions.pageSize` (optional) enables paged mode: at most `pageSize` entries are
rendered per page and the shared `ui/pager.ts::pagerHtml` switcher appears in
`.log-pager` below the table. In this mode `loadMore()` pulls all entries via batched
`getLogs` calls so pages and filters cover the whole log; the scroll-based infinite
loader is disabled and the 5 s refresh poll re-fetches the full set. Changing a filter
resets to page 1. Without `pageSize` the viewer keeps its original windowed scroll
loading (Settings logs).

## Canonical log record parsing

`electronAPI.getLogs` reads the active `encre.log` and parses the unified
Encre Agent record format: canonical text lines
`ts | LEVEL | logger | module:line | message | k=v ...`, JSONL records
(`ts`, `level`, `logger`, `module`, `function`, `line`, `message`, `extra`,
`exc`), and the legacy `YYYY-MM-DD HH:MM:SS,mmm [LEVEL] source: message`
shape for old rotated files. Each row exposes `timestamp`, `level`, `source`
(the canonical logger component), `message`, optional `module` (`file:line`)
and optional `extra` (`k=v` structured fields); traceback lines continue the
previous entry's message. Notifications are a separate channel persisted in
`config/notifications.enc` and never appear in the diagnostic log stream.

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
(`.model-active-badge`: 11px scale, `--radius-sm`, a 10% tone wash). When there are no
entries or the filters hide them all, the table frame is hidden outright and
`.log-empty-slot` fills the available height with the project's unified `.si-empty-center`
state (icon + copy centred both axes, no border/card), matching every other panel's
default empty state.

## INTERNAL — non-exported functions

`paintIcons`, `visible`, `emptyState`, `render`, `syncToolbar`, `fetchAllLogs`, `loadMore`,
`onPagerClick`, `onCtx`, `onDocClick`, `onScroll`
