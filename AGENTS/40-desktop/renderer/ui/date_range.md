# `desktop/renderer/src/ui/date_range.ts`

| Field | Value |
|---|---|
| Size | 259 lines |
| Source | [date_range.ts](../../../../desktop/renderer/src/ui/date_range.ts) |

The one date-range control in the app. It draws the start/end calendar pair and
a clear button inside a single `.history-date-range` field styled from the
shared control tokens (`styles/140-views-automation.css`), so the automation
history filters and the data-center run-log toolbar are the same control, not
two lookalikes. The markup keeps the class family the automation history always
used (`.history-date-range`, `.history-date-btn`, `.history-calendar-dropdown`)
because that is the control's established look — the shared module owns the
behaviour, not a new appearance.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `DateRange` | interface | `export interface DateRange {` | PUBLIC |
| `DateRangeHandle` | interface | `export interface DateRangeHandle {` | PUBLIC |
| `mountDateRange` | function | `export function mountDateRange(` | PUBLIC |

## Contract

- Values are local `YYYY-MM-DD` day keys produced by
  `core/format.ts::localDayKey` — the same unit the automation history compares
  against, so a picked day means the user's day, not UTC's.
- `clamp()` keeps `from <= to`: picking an end before the start moves the other
  bound instead of producing an empty or inverted range.
- An empty `from`/`to` is "unbounded on that side", and the clear button is
  hidden when both are empty.
- `relabel()` re-renders the placeholder and calendar labels after a locale
  change; `set()` applies a range without firing `onChange`; `destroy()` drops
  the document click listener and empties the host.
- The calendar is Monday-first, uses the `cal-*` class family shared with the
  automation calendar, and its panel is `.history-calendar-dropdown` —
  styled by the shared Fluent Acrylic selectors in `styles/000-foundation.css`. The end field carries
  `.history-date-field--to` so its panel hangs from the right edge instead of
  overflowing the container.

## INTERNAL — non-exported functions

`paintIcons`, `months`, `weekdays`, `closeAll`, `renderCalendar`, `clamp`,
`sync`, `bindField`, `el`
