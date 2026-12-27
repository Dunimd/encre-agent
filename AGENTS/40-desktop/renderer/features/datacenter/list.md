# `desktop/renderer/src/features/datacenter/list.ts`

| Field | Value |
|---|---|
| Size | 152 lines |
| Source | [list.ts](../../../../../desktop/renderer/src/features/datacenter/list.ts) |

## Timestamp columns

`EPOCH_SECONDS` (`expires`, `time`, `updated`) and `EPOCH_MILLISECONDS` (`visitTime`,
`dateAdded`) are keyed by column id: a new timestamp column must be listed there or the
table prints a raw number. A zero value renders as `—` rather than 1970.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ListInput` | interface | `export interface ListInput {` | PUBLIC |
| `escapeAttr` | const | `export const escapeAttr = escapeHtml;` | PUBLIC |
| `buildList` | function | `export function buildList(input: ListInput): string {` | PUBLIC |
| `buildPager` | function | `export function buildPager(page: number, pages: number): string {` | PUBLIC |

## INTERNAL — non-exported functions

`formatClass`, `cellClasses`, `carriesLongText`, `formatCell`
