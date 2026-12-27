# `desktop/renderer/src/ui/context-menu.ts`

| Field | Value |
|---|---|
| Size | 471 lines |
| Source | [context-menu.ts](../../../../desktop/renderer/src/ui/context-menu.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `clamp` | function | `export function clamp(v: number, min: number, max: number): number {` | PUBLIC |
| `clampFloatLeft` | function | `export function clampFloatLeft(left: number, width: number): number {` | PUBLIC |
| `clampFloatRight` | function | `export function clampFloatRight(right: number, width: number): number {` | PUBLIC |
| `clampElLeft` | function | `export function clampElLeft(el: HTMLElement, left: number): number {` | PUBLIC |
| `clampElRight` | function | `export function clampElRight(el: HTMLElement, right: number): number {` | PUBLIC |
| `clampIntoViewport` | function | `export function clampIntoViewport(el: HTMLElement): void {` | PUBLIC |
| `showAnchoredDropdown` | function | `export function showAnchoredDropdown(` | PUBLIC |
| `closeContextMenu` | function | `export function closeContextMenu(menu: HTMLElement, onClose?: () => void): void {` | PUBLIC |
| `hideContextMenu` | function | `export function hideContextMenu(menu: HTMLElement): void {` | PUBLIC |
| `showContextMenu` | function | `export function showContextMenu(` | PUBLIC |
| `ContextMenuItemSpec` | interface | `export interface ContextMenuItemSpec {` | PUBLIC |
| `attachMenuClick` | function | `export function attachMenuClick(` | PUBLIC |
| `contextMenuItemHtml` | function | `export function contextMenuItemHtml(spec: ContextMenuItemSpec): string {` | PUBLIC |
| `renderContextMenuItems` | function | `export function renderContextMenuItems(` | PUBLIC |
| `renderMenu` | function | `export function renderMenu(` | PUBLIC |
| `setContextTarget` | function | `export function setContextTarget(target: HTMLElement \| null \| undefined): void {` | PUBLIC |
| `clearContextTargets` | function | `export function clearContextTargets(): void {` | PUBLIC |
| `DROPDOWN_ITEM_H` | const | `export const DROPDOWN_ITEM_H = 34;` | PUBLIC |
| `DROPDOWN_MAX_ROWS` | const | `export const DROPDOWN_MAX_ROWS = 8;` | PUBLIC |
| `DROPDOWN_MAX_H` | const | `export const DROPDOWN_MAX_H = DROPDOWN_MAX_ROWS * DROPDOWN_ITEM_H + 8;` | PUBLIC |
| `capDropdownHeight` | function | `export function capDropdownHeight(el: HTMLElement, maxRows = DROPDOWN_MAX_ROWS): void {` | PUBLIC |

## INTERNAL — non-exported functions

`swapIcons`, `detach`, `ensureOverlay`, `paintOverlay`, `followTarget`, `specFromRow`
