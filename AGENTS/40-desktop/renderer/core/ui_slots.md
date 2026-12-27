# `desktop/renderer/src/core/ui_slots.ts`

| Field | Value |
|---|---|
| Size | 206 lines |
| Source | [ui_slots.ts](../../../../desktop/renderer/src/core/ui_slots.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `escSlotValue` | function | `export function escSlotValue(text: string): string {` | PUBLIC |
| `SlotTemplate` | type | `export type SlotTemplate = (ctx: Record<string, unknown>) => string;` | PUBLIC |
| `compileSlotTemplate` | function | `export function compileSlotTemplate(template: string): SlotTemplate {` | PUBLIC |
| `registerSlotOverride` | function | `export function registerSlotOverride(slot: string, plugin: string, render: SlotTemplate, priority = 0): () => void {` | PUBLIC |
| `clearPluginSlotOverrides` | function | `export function clearPluginSlotOverrides(plugin: string): void {` | PUBLIC |
| `clearAllSlotOverrides` | function | `export function clearAllSlotOverrides(): void {` | PUBLIC |
| `setDynamicSlotOverride` | function | `export function setDynamicSlotOverride(slot: string, plugin: string, get: () => string, priority = 0): void {` | PUBLIC |
| `clearDynamicSlotOverrides` | function | `export function clearDynamicSlotOverrides(plugin: string): void {` | PUBLIC |
| `renderSlot` | function | `export function renderSlot(` | PUBLIC |

## INTERNAL — non-exported functions

`wrapSlotFragment`
