# `desktop/renderer/src/core/extensions.ts`

| Field | Value |
|---|---|
| Size | 222 lines |
| Source | [extensions.ts](../../../../desktop/renderer/src/core/extensions.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `BUILTIN_OWNER` | const | `export const BUILTIN_OWNER = "builtin";` | PUBLIC |
| `SlotEntry` | interface | `export interface SlotEntry {` | PUBLIC |
| `SlotChangeCallback` | type | `export type SlotChangeCallback = (slot: string) => void;` | PUBLIC |
| `ext` | const | `export const ext = {` | PUBLIC |
| `pluginScope` | function | `export function pluginScope(owner: string) {` | PUBLIC |
| `matchesSpec` | function | `export function matchesSpec(spec: ToolMatchSpec \| undefined, value: string): boolean {` | PUBLIC |
| `resolveMatched` | function | `export function resolveMatched<T extends SlotEntry & { match?: ToolMatchSpec }>(` | PUBLIC |
| `ToolMatchSpec` | interface | `export interface ToolMatchSpec {` | PUBLIC |

## INTERNAL — non-exported functions

`slotBucket`, `notify`
