# `desktop/renderer/src/session/automation.ts`

| Field | Value |
|---|---|
| Size | 1611 lines |
| Source | [automation.ts](../../../../desktop/renderer/src/session/automation.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `Automation` | class | `export class Automation {` | PUBLIC |

## History filters

The three controls above the history list are the app's shared ones, not
page-local copies: `bindHistoryFilters()` fills `#history-filter-status-slot`
and `#history-filter-task-slot` with `ui/dropdown.ts` markup
(`renderDropdownImpl` + `bindDropdownImpl`) and mounts `ui/date_range.ts`
into `#history-date-range-slot`, keeping `historyStatus` / `historyTaskId` /
`historyDateFrom` / `historyDateTo` as the state the renderer reads. The
slots live in `index.html`; the old hand-rolled dropdown and calendar (and
their `renderHistoryDropdown`, `clampDateRange`, `bindDateField`,
`renderCalendar` helpers plus the page-local outside-click closer) are gone —
`bindDropdownImpl` and `mountDateRange` already close their own panels.

## INTERNAL — non-exported functions

`gatewayDisplayName`, `formatSchedule`, `parseCronForUI`, `formatDateTime`
