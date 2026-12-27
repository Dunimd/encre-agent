# `desktop/renderer/src/ui/tooltip.ts`

| Field | Value |
|---|---|
| Size | 616 lines |
| Source | [tooltip.ts](../../../../desktop/renderer/src/ui/tooltip.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `TooltipRow` | interface | `export interface TooltipRow {` | PUBLIC |
| `TooltipPermission` | interface | `export interface TooltipPermission {` | PUBLIC |
| `TooltipModel` | interface | `export interface TooltipModel {` | PUBLIC |
| `setTooltipModel` | function | `export function setTooltipModel(el: HTMLElement, model: TooltipModel \| null): void {` | PUBLIC |
| `initTooltip` | function | `export function initTooltip(): void {` | PUBLIC |
| `showTooltipAt` | function | `export function showTooltipAt(text: string, x: number, y: number): void {` | PUBLIC |
| `hideTooltip` | function | `export function hideTooltip(): void {` | PUBLIC |

## INTERNAL — non-exported functions

`ensureTooltip`, `tipBody`, `safeIconUrl`, `makeIcon`, `renderText`, `hardEllipsis`, `renderModel`, `resolvePaintedBackground`, `syncBackground`, `position`, `positionAt`, `show`, `restoreAndHide`, `getTooltipText`, `activate`, `handleOver`, `handleOut`, `handleFocus`, `handleBlur`, `stripTitle`
