# `desktop/renderer/src/features/pending-dock.ts`

| Field | Value |
|---|---|
| Size | 1355 lines |
| Source | [pending-dock.ts](../../../../desktop/renderer/src/features/pending-dock.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PendingRowAction` | interface | `export interface PendingRowAction {` | PUBLIC |
| `PendingRow` | interface | `export interface PendingRow {` | PUBLIC |
| `PendingSource` | interface | `export interface PendingSource {` | PUBLIC |
| `ModeRunState` | type | `export type ModeRunState = "running" \| "paused";` | PUBLIC |
| `DockSpec` | interface | `export interface DockSpec {` | PUBLIC |
| `initDocks` | function | `export function initDocks(root: HTMLElement): void {` | PUBLIC |
| `registerDock` | function | `export function registerDock(spec: DockSpec): void {` | PUBLIC |
| `registerDockSource` | function | `export function registerDockSource(dockId: string, source: PendingSource): void {` | PUBLIC |
| `unregisterDockSource` | function | `export function unregisterDockSource(dockId: string, sourceId: string): void {` | PUBLIC |
| `toggleDock` | function | `export function toggleDock(dockId: string): void {` | PUBLIC |
| `setDockOpen` | function | `export function setDockOpen(dockId: string, open: boolean): void {` | PUBLIC |
| `refreshDocks` | function | `export function refreshDocks(): void {` | PUBLIC |
| `resetDocks` | function | `export function resetDocks(): void {` | PUBLIC |
| `getActiveDockMode` | function | `export function getActiveDockMode(): { modeId: string; paused: boolean } \| null {` | PUBLIC |
| `setConfirmedMode` | function | `export function setConfirmedMode(` | PUBLIC |
| `startModeTicker` | function | `export function startModeTicker(): void {` | PUBLIC |

## Panel-only docks

`DockSpec` supports `panelOnly?: boolean`, `panelElement?: HTMLElement` and `onPanelToggle?(open: boolean): void`. A panel-only dock (used by the `+` More panel, id `more`) has no square, no sources and no row content: `registerDock` adopts the supplied element (or creates a div), adds `dock-panel hidden`, sets `data-dock`, wraps its children in `.dock-panel-inner`, appends it to `.dock-layer` and returns before the square/source setup. Queue panels use the same `.dock-panel` outer shell with the inner `.dock-panel-inner` wrapping `.dock-panel-body` + `.dock-panel-foot`; all `.dock-panel` elements are always-floating absolutes above the dock layer, so opening/closing never occupies layout space. `renderDock` toggles the panel's `hidden` class from `selectedDockId === dockId` and calls `syncDockPanelHeight`; an `observeDockPanel` `ResizeObserver` on `.dock-panel-inner` re-syncs on every content-driven height change (sub-page swap, empty state, async rows), so open/close use the shared transition while the already-open More panel (`#mention-dropdown`) snaps content-driven resizes through `ea-fold-no-anim` to avoid a collapse/expand motion between sub-pages (`syncDockPanelHeight` tracks `data-dock-open` to distinguish open/close from resize). The More panel's own open/close uses `--motion-enter`. `syncDockPanelHeight` writes the target border-box height (`inner height + border/padding chrome`, or 0 when hidden) onto the panel; `.dock-panel.hidden` overrides global `.hidden` with `display:block !important` so the height can glide down instead of snapping to `display:none`. `onPanelToggle` fires only when the open state actually changes (including when another dock takes the selection), and `updateBarVisibility` ignores panel-only selections so an empty dock bar never appears. Hosts open/close the panel via `setDockOpen(dockId, open)` (closing a dock that is not selected is a no-op); `resetDocks()` closes it through the same render path and fires `onPanelToggle(false)`.

## Icon and layout contract

The execution branch renders inline in the unified full-width bar (`.dock-inline` inside `.dock-content`, same plate/rhythm as the mode bar) whenever the mode branch is inactive — queue rows and Agent background-terminal rows appear directly as icon + text + actions, with no floating panel and no lone square underneath. Only when both the mode branch and execution branch are live simultaneously does the execution dock fall back to the square + floating panel. The execution square's icon and tooltip follow the active live source (`active?.icon || dock.icon`, e.g. `clock` for the queue and `square-terminal` for Agent background terminals). The `exec` floating panel is limited to `min(380px, 100%)`. Sources must only expose rows matching this contract — sidebar terminal tabs are not a dock source; background terminals come from `chat/background-terminals.ts`.

## INTERNAL — non-exported functions

`currentModeEntry`, `entryElapsedMs`, `formatElapsed`, `lucideIcons`, `setGlyph`, `scheduleRefreshDocks`, `liveSources`, `updateBarVisibility`, `renderDock`, `renderModeDock`, `ensureDurationTicker`, `startInlineGoalEdit`, `setStripOpen`, `scheduleStripClose`, `buildSourceSwitcher`, `bindDockReorder`
