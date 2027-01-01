# `desktop/renderer/src/core/format.ts`

| Field | Value |
|---|---|
| Size | 396 lines |
| Source | [format.ts](../../../../desktop/renderer/src/core/format.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `fmtSize` | function | `export function fmtSize(bytes: number): string {` | PUBLIC |
| `formatBytes` | function | `export function formatBytes(n: number): string {` | PUBLIC |
| `formatFileSize` | function | `export function formatFileSize(bytes: number): string {` | PUBLIC |
| `formatTimestamp` | function | `export function formatTimestamp(ms: number, _locale?: string): string {` | PUBLIC |
| `formatDateMs` | function | `export function formatDateMs(ms: number): string {` | PUBLIC |
| `formatDateShort` | function | `export function formatDateShort(unixTs: number): string {` | PUBLIC |
| `relativeTime` | function | `export function relativeTime(ts: number): string {` | PUBLIC |
| `formatLocaleDateTime` | function | `export function formatLocaleDateTime(ms: number): string {` | PUBLIC |
| `getTimeDisplaySettings` | function | `export function getTimeDisplaySettings(): TimeDisplaySettings` | PUBLIC |
| `formatConfiguredDate` | function | `export function formatConfiguredDate(ms: number, override?: Partial<TimeDisplaySettings>): string` | PUBLIC |
| `formatConfiguredTime` | function | `export function formatConfiguredTime(ms: number, options?): string` | PUBLIC |
| `formatConfiguredWeekday` | function | `export function formatConfiguredWeekday(ms: number): string` | PUBLIC |
| `formatConfiguredDateTime` | function | `export function formatConfiguredDateTime(ms: number, options?): string` | PUBLIC |
| `formatCalendarDate` | function | `export function formatCalendarDate(year, month, day, override?): string` | PUBLIC |
| `formatDayKey` | function | `export function formatDayKey(dayKey: string, override?): string` | PUBLIC |
| `localDayKey` | function | `export function localDayKey(ms?: number, timezone?: string): string` | PUBLIC |
| `localMonthKey` | function | `export function localMonthKey(ms?: number, timezone?: string): string` | PUBLIC |
| `localDateParts` | function | `export function localDateParts(ms: number, timezone?: string): ZonedParts` | PUBLIC |
| `localHour` | function | `export function localHour(ms?: number, timezone?: string): number` | PUBLIC |
| `getAvailableTimezones` | function | `export function getAvailableTimezones(): string[]` | PUBLIC |
| `LOCALE_TIME_DEFAULTS` | constant | best-fit `{timezone, dateFormat, timeFormat}` per UI locale | PUBLIC |
| `getLocaleTimeDefaults` | function | `export function getLocaleTimeDefaults(locale: string): LocaleTimeDefaults` | PUBLIC |
| `DateFormatId` | type | `export type DateFormatId = "YYYY-MM-DD" \| "MM/DD/YYYY" \| "DD/MM/YYYY" \| "YYYY/MM/DD" \| "DD.MM.YYYY";` | PUBLIC |
| `TimeFormatId` | type | `export type TimeFormatId = "24h" \| "12h";` | PUBLIC |
| `DATE_FORMAT_IDS` | const | `export const DATE_FORMAT_IDS: readonly DateFormatId[] = [` | PUBLIC |
| `TIME_FORMAT_IDS` | const | `export const TIME_FORMAT_IDS: readonly TimeFormatId[] = ["24h", "12h"];` | PUBLIC |
| `LocaleTimeDefaults` | interface | `export interface LocaleTimeDefaults` | PUBLIC |
| `TimeDisplaySettings` | interface | `export interface TimeDisplaySettings` | PUBLIC |

## Notes

All date/time formatters read the flat UI settings bag (`getState().settings`)
on each call: `timezone` (default `system`), `date_format` (default
`YYYY-MM-DD`) and `time_format` (default `24h`). Non-`system` zones are
converted with `Intl.DateTimeFormat(..., { timeZone, hourCycle: "h23" })` so
displayed dates and calendar buckets follow the selected zone rather than the
OS zone. `formatConfiguredWeekday` resolves the zoned calendar day through the
same `zonedParts` path (safe for `system`/invalid zones) and names it in the
active UI locale. `formatTimestamp`, `formatDateMs`, `formatDateShort` and
`formatLocaleDateTime` are thin wrappers over the configured formatters.
`LOCALE_TIME_DEFAULTS` / `getLocaleTimeDefaults` supply each UI language's
best-fit timezone, date format and clock format for the language-change
auto-adjust path.
