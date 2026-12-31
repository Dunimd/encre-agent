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

`ensureTooltip`, `tipBody`, `safeIconUrl`, `makeIcon`, `renderText`, `hardEllipsis`, `renderModel`, `resolvePaintedBackground`, `syncBackground`, `position`, `positionAt`, `clampTip`, `show`, `restoreAndHide`, `getTooltipText`, `activate`, `handleOver`, `handleOut`, `handleFocus`, `handleBlur`, `stripTitle`

Plain tooltips size to their natural content width (`width: max-content`, `box-sizing: border-box`; `max-width: min(280px, calc(100vw - 8px))`, rich tips `min(360px, calc(100vw - 8px))`) and only wrap when the whole tip would exceed the viewport cap or contains a real newline — never because the previous `left` coordinate left too little room. `position` / `positionAt` measure the live `getBoundingClientRect()` and pass the anchor coordinates through `clampTip`, which clamps the final `left` / `top` inside the 4px window inset after sizing so the tip stays fully inside the app.
