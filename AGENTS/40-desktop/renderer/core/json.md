# `desktop/renderer/src/core/json.ts`

| Field | Value |
|---|---|
| Size | 74 lines |
| Source | [json.ts](../../../../desktop/renderer/src/core/json.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `parseJson` | function | `export function parseJson<T>(raw: string \| null \| undefined, fallback: T): T {` | PUBLIC |
| `tryParseJson` | function | `export function tryParseJson<T>(raw: string \| null \| undefined): T \| null {` | PUBLIC |
| `parseJsonArray` | function | `export function parseJsonArray<T>(raw: string \| null \| undefined): T[] {` | PUBLIC |
| `parseJsonObject` | function | `export function parseJsonObject<T extends Record<string, unknown>>(raw: string \| null \| undefined): T {` | PUBLIC |
| `cloneJson` | function | `export function cloneJson<T>(value: T): T {` | PUBLIC |
| `stringifySafe` | function | `export function stringifySafe(value: unknown): string {` | PUBLIC |
