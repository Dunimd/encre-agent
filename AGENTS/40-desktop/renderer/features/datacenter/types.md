# `desktop/renderer/src/features/datacenter/types.ts`

| Field | Value |
|---|---|
| Size | 274 lines |
| Source | [types.ts](../../../../../desktop/renderer/src/features/datacenter/types.ts) |

## Module icons

`ModuleMeta.icon` is a kebab-case lucide name, with one exception: `subagent` selects the
shared sub-agent glyph (`ui/primitives.ts::subagentGlyph`) instead of a lucide lookup, so a
delegated run wears the same mark everywhere in the app.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ColumnType` | type | `export type ColumnType =` | PUBLIC |
| `ColumnWidth` | type | `export type ColumnWidth = "mid" \| "date" \| "flag" \| "action";` | PUBLIC |
| `ColumnDef` | interface | `export interface ColumnDef {` | PUBLIC |
| `Row` | interface | `export interface Row {` | PUBLIC |
| `CategoryDef` | interface | `export interface CategoryDef {` | PUBLIC |
| `CategoryCount` | interface | `export interface CategoryCount {` | PUBLIC |
| `ModuleStat` | interface | `export interface ModuleStat {` | PUBLIC |
| `SurveyModule` | interface | `export interface SurveyModule {` | PUBLIC |
| `SurveyCategory` | interface | `export interface SurveyCategory {` | PUBLIC |
| `SurveyPayload` | interface | `export interface SurveyPayload {` | PUBLIC |
| `ModuleRows` | interface | `export interface ModuleRows {` | PUBLIC |
| `ModuleMeta` | interface | `export interface ModuleMeta {` | PUBLIC |
| `TraceToolCall` | interface | `export interface TraceToolCall {` | PUBLIC |
| `TraceMessage` | interface | `export interface TraceMessage {` | PUBLIC |
| `TraceTurnSummary` | interface | `export interface TraceTurnSummary {` | PUBLIC |
| `TraceEvent` | interface | `export interface TraceEvent {` | PUBLIC |
| `SessionTracePayload` | interface | `export interface SessionTracePayload {` | PUBLIC |
| `DataProvider` | interface | `export interface DataProvider {` | PUBLIC |
