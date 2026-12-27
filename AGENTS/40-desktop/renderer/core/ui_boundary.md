# `desktop/renderer/src/core/ui_boundary.ts`

| Field | Value |
|---|---|
| Size | 222 lines |
| Source | [ui_boundary.ts](../../../../desktop/renderer/src/core/ui_boundary.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `UiFault` | interface | `export interface UiFault {` | PUBLIC |
| `reportUiFault` | function | `export function reportUiFault(kind: string, key: string, error: unknown): void {` | PUBLIC |
| `guardValue` | function | `export function guardValue<T>(kind: string, key: string, fn: () => T, fallback: T): T {` | PUBLIC |
| `guardHtml` | function | `export function guardHtml(kind: string, key: string, fn: () => string, fallbackHtml = ""): string {` | PUBLIC |
| `guardAsync` | function | `export async function guardAsync(kind: string, key: string, fn: () => Promise<unknown>): Promise<void> {` | PUBLIC |
| `uiFaults` | function | `export function uiFaults(): ReadonlyArray<UiFault> {` | PUBLIC |
| `installUiErrorBoundaries` | function | `export function installUiErrorBoundaries(): void {` | PUBLIC |
| `safeCreateIcons` | function | `export function safeCreateIcons(root: HTMLElement \| null \| undefined): void {` | PUBLIC |

## INTERNAL — non-exported functions

`isBlocked`, `noteFailure`, `noteSuccess`, `messageOf`
