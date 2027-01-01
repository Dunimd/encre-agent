# `desktop/renderer/src/core/scope.ts`

| Field | Value |
|---|---|
| Size | 381 lines |
| Source | [scope.ts](../../../../desktop/renderer/src/core/scope.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `SurfaceScope` | type | `export type SurfaceScope = "app" \| "session" \| "panel" \| "ephemeral";` | PUBLIC |
| `SurfaceMode` | type | `export type SurfaceMode = "detach" \| "self";` | PUBLIC |
| `SurfaceOptions` | interface | `export interface SurfaceOptions {` | PUBLIC |
| `activeContentRoot` | function | `export function activeContentRoot(): HTMLElement {` | PUBLIC |
| `isChatContentVisible` | function | `export function isChatContentVisible(): boolean {` | PUBLIC |
| `isContentSurfaceRoot` | function | `export function isContentSurfaceRoot(el: Element \| null): boolean {` | PUBLIC |
| `surfaceRoot` | function | `export function surfaceRoot(scope: SurfaceScope): HTMLElement {` | PUBLIC |
| `currentSurfaceSession` | function | `export function currentSurfaceSession(): string {` | PUBLIC |
| `currentSurfacePanel` | function | `export function currentSurfacePanel(): string {` | PUBLIC |
| `defaultSurfaceScope` | function | `export function defaultSurfaceScope(): "session" \| "panel" {` | PUBLIC |
| `setSurfaceSession` | function | `export function setSurfaceSession(sid: string): void {` | PUBLIC |
| `setSurfacePanel` | function | `export function setSurfacePanel(id: string \| null): void {` | PUBLIC |
| `hasSurface` | function | `export function hasSurface(el: Element): boolean {` | PUBLIC |
| `registerSurface` | function | `export function registerSurface(el: HTMLElement, opts?: SurfaceOptions & { scope?: SurfaceScope }): void {` | PUBLIC |
| `unregisterSurface` | function | `export function unregisterSurface(el: HTMLElement): void {` | PUBLIC |
| `swapSession` | function | `export function swapSession(oldSid: string, newSid: string, live: (sid: string) => boolean = () => false): void {` | PUBLIC |
| `swapPanel` | function | `export function swapPanel(oldPanel: string, newPanel: string): void {` | PUBLIC |
| `closePanelSurfaces` | function | `export function closePanelSurfaces(): void {` | PUBLIC |
| `closeEphemeralSurfaces` | function | `export function closeEphemeralSurfaces(): void {` | PUBLIC |
| `evictScope` | function | `export function evictScope(scope: SurfaceScope, key: string): void {` | PUBLIC |
| `surfaceCount` | function | `export function surfaceCount(scope?: SurfaceScope): number {` | PUBLIC |

## INTERNAL — non-exported functions

`fallbackRoot`, `isViewShown`, `_shelves`, `_detach`, `_reattach`, `_discard`, `_find`

## View visibility

`isChatContentVisible()` is the single authority for whether the chat view occupies the content slot: it returns false in settings/child mode, while `#main-content.agents-mode` is active, and whenever any full-page sibling view (`search-view`, `agents-view`, `automation-view`, `market-view`) is displayed and not `.view-leaving`.

## Panel lifecycle

Panel surfaces are split by `restore`: draft editors (`restore: true`, mounted through `registerPanelEditorSurface`) shelf on a panel-to-panel hop and restore when their panel returns, while transient panel surfaces (confirms, pickers, progress) are discarded. Leaving settings calls `swapPanel(panel, "")`, which delegates to `closePanelSurfaces()`: every panel surface is discarded and removed from the DOM, every `_panelShelf` entry is dropped, and nothing can reappear on reopening a panel.
