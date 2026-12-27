# `sdk/src/validate.ts`

| Field | Value |
|---|---|
| Size | 618 lines |
| Source | [validate.ts](../../../../sdk/src/validate.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `DiagnosticSeverity` | type | `export type DiagnosticSeverity` | EXPOSED |
| `PluginDiagnostic` | interface | `export interface PluginDiagnostic` | EXPOSED |
| `ValidateOptions` | interface | `export interface ValidateOptions` | EXPOSED |
| `nearestName` | function | `export function nearestName(input: string, candidates: readonly string[]): string {` | EXPOSED |
| `validatePluginHtml` | function | `export function validatePluginHtml(html: string, opts: ValidateOptions = {` | EXPOSED |
| `validatePluginSource` | function | `export function validatePluginSource(source: string, opts: ValidateOptions = {` | EXPOSED |
| `validateContribution` | function | `export function validateContribution(contribution: unknown): PluginDiagnostic[] {` | EXPOSED |
| `formatDiagnostics` | function | `export function formatDiagnostics(diagnostics: PluginDiagnostic[], rootDir?: string): string {` | EXPOSED |

## INTERNAL — non-exported functions

`editDistance`, `lineColumnAt`, `add`, `extractLiterals`, `maskCode`, `stripComments`
