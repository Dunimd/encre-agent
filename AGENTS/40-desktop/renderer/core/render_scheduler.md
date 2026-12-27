# `desktop/renderer/src/core/render_scheduler.ts`

| Field | Value |
|---|---|
| Size | 293 lines |
| Source | [render_scheduler.ts](../../../../desktop/renderer/src/core/render_scheduler.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `RENDER_PRIORITY` | const | `export const RENDER_PRIORITY = {` | PUBLIC |
| `RENDER_BRANCHES` | const | `export const RENDER_BRANCHES = {` | PUBLIC |
| `RenderBranchKey` | type | `export type RenderBranchKey = keyof typeof RENDER_BRANCHES;` | PUBLIC |
| `scheduleBranch` | function | `export function scheduleBranch(branch: RenderBranchKey, fn: () => void): void {` | PUBLIC |
| `runRenderPhase` | function | `export function runRenderPhase(branch: string, phase: string, fn: () => void): void {` | PUBLIC |
| `scheduleRender` | function | `export function scheduleRender(key: string, fn: () => void, priority = 50): void {` | PUBLIC |
| `cancelScheduledRender` | function | `export function cancelScheduledRender(key: string): void {` | PUBLIC |
| `runScheduledRenderNow` | function | `export function runScheduledRenderNow(key: string, fn: () => void, priority = 50): void {` | PUBLIC |
| `flushScheduledRenders` | function | `export function flushScheduledRenders(): void {` | PUBLIC |

## INTERNAL — non-exported functions

`scheduleCooldownFlush`, `flush`
