# `desktop/renderer/src/settings/lifecycle.ts`

| Field | Value |
|---|---|
| Size | 784 lines |
| Source | [lifecycle.ts](../../../../desktop/renderer/src/settings/lifecycle.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `bindVersionTapUnlockImpl` | function | `export function bindVersionTapUnlockImpl(this: any): void {` | PUBLIC |
| `loadVersionsImpl` | function | `export async function loadVersionsImpl(this: any): Promise<void> {` | PUBLIC |
| `handleAgentTapImpl` | function | `export function handleAgentTapImpl(this: any): void {` | PUBLIC |
| `handleDesktopTapImpl` | function | `export function handleDesktopTapImpl(this: any): void {` | PUBLIC |
| `openImpl` | function | `export function openImpl(this: any): void {` | PUBLIC |
| `openModelCreateImpl` | function | `export function openModelCreateImpl(this: any): void {` | PUBLIC |
| `updateSidebarNavImpl` | function | `export function updateSidebarNavImpl(this: any): void {` | PUBLIC |
| `closeImpl` | function | `export function closeImpl(this: any): boolean \| Promise<boolean> {` | PUBLIC |
| `_cleanupTransientOverlaysImpl` | function | `export function _cleanupTransientOverlaysImpl(this: any): void {` | PUBLIC |
| `focusSearchImpl` | function | `export function focusSearchImpl(this: any): void {` | PUBLIC |
| `onSearchInputImpl` | function | `export function onSearchInputImpl(this: any): void {` | PUBLIC |
| `filterNavItemsImpl` | function | `export function filterNavItemsImpl(this: any, q: string): void {` | PUBLIC |
| `_updateDividerVisibilityImpl` | function | `export function _updateDividerVisibilityImpl(this: any): void {` | PUBLIC |
| `highlightInPanelImpl` | function | `export function highlightInPanelImpl(this: any, panelId: PanelId, query: string): void {` | PUBLIC |
| `isHighlightableImpl` | function | `export function isHighlightableImpl(el: HTMLElement, panel: HTMLElement): boolean {` | PUBLIC |
| `clearHighlightsImpl` | function | `export function clearHighlightsImpl(): void {` | PUBLIC |
| `refreshCurrentPanelImpl` | function | `export function refreshCurrentPanelImpl(this: any): void {` | PUBLIC |
| `syncSidebarNavActive` | function | `export function syncSidebarNavActive(this: any): void {` | PUBLIC |
| `switchPanelImpl` | function | `export function switchPanelImpl(this: any, id: PanelId): void {` | PUBLIC |
| `showSkillDetailImpl` | function | `export function showSkillDetailImpl(this: any, skillName: string, isEdit = false): void {` | PUBLIC |
| `showSkillListImpl` | function | `export function showSkillListImpl(this: any): void {` | PUBLIC |
| `showAgentCreateImpl` | function | `export function showAgentCreateImpl(this: any, existing?: import("../core/types.js").SubAgentConfig): void {` | PUBLIC |
| `showAgentListImpl` | function | `export function showAgentListImpl(this: any): void {` | PUBLIC |
| `showProviderCreateImpl` | function | `export function showProviderCreateImpl(this: any): void {` | PUBLIC |
| `showProviderEditImpl` | function | `export function showProviderEditImpl(this: any, idx: number): void {` | PUBLIC |
| `renderAllImpl` | function | `export function renderAllImpl(this: any): void {` | PUBLIC |

## INTERNAL — non-exported functions

`isDevModeEnabled`, `setDevModeEnabled`

## Panel painting (open cost)

`renderAllImpl` still queues one keyed render per panel, but only for panels the
reader can see: the active panel plus every panel that `switchPanelImpl` has
activated at least once this session (`Settings._paintedPanels`). A panel that
has never been on screen has no visible DOM to keep fresh, so painting all
sixteen of them on open was pure cost — opening Settings now paints one panel,
and each further panel paints on first activation. Later `renderAll` calls
(data push, locale change) refresh exactly the painted set, so a panel that is
revealed again is never stale.

## Connector freshness

`switchPanelImpl` sends `get_gateway_status` whenever the `gateway` panel opens,
so the connector list is re-synchronised with the backend even if a plugin was
registered or hot-reloaded after the WebSocket connected. The reply is the
regular `gateway_status` event, which re-renders the panel through the existing
state subscription. The panel serves both Connector modes: `renderAllImpl` runs
`renderGateway()` for the merged `gateway` panel only (the standalone `mcp`
panel, its switch branch and its `showMcp*` helpers are removed), and
`renderGatewayImpl` dispatches to the MCP list when MCP mode is active. The
`ssh` panel similarly sends `get_config` on open so the snapshot's
`ssh_local_hosts` reflects the current local `~/.ssh/config`.

## Account panel

`updateSidebarNavImpl` localizes the leading `account` nav item
(`sidebar.account`), `switchPanelImpl` paints `#panel-account` through
`renderAccountImpl`, and `renderAllImpl` refreshes it with the other painted
panels.


`openImpl` leaves nav highlighting to `switchPanel(currentPanel)` so opening settings always shows the active nav item (default `general`) instead of clearing all highlights. Opening also calls `window.__appCloseContentViews()` so automation, the plugin market, the agents page, and any active search view leave through the shared sequential transition before `#settings-view` fades in; re-opening an already displayed settings view skips the entrance replay.

In compact layout `openImpl` calls `showCompactRoot()` (`core/compact.ts`) so opening settings always lands on the sidebar settings-nav root page instead of keeping a content subpage stacked above it.

`closeImpl` is the navigation-safe close gate: it returns `true` synchronously when no form editor is dirty (or settings is already closed), returns `false` when the user cancels the unsaved-changes prompt, and returns one shared promise while that prompt is pending. Dirty detection covers both inline `.panel-editor` and modal `.toast-overlay` forms via `Settings._dirtyFormEditors()`. On close it clears the transition, hides `#settings-view` immediately, removes `#app.settings-mode` synchronously, clears `setSurfacePanel(null)`, calls `Dialog.cancelScope("panel")`, and then `swapSurfacePanel(currentPanel, "")` which now closes every panel surface and drops every panel shelf; it never shelves a stale config editor for a later reopen. Settings no longer writes inline opacity; the shared `.view-enter-pending`/`.view-leaving` transition in `ui/animate.ts` owns both directions.

`switchPanelImpl` first calls `Dialog.cancelScope("panel")` after `setSurfacePanel(id)` so pending panel-scoped confirms/progress dialogs cannot survive the hop, then swaps panel surfaces (`restore: true` draft editors shelf, transient surfaces discard), and swaps panels sequentially with no overlap: the outgoing panel keeps `.active` and gains `.leaving` (absolute inside `position: relative` `#settings-content-wrap`, `top/left/right: 0`) so its panel-specific settled layout (`#panel-about.active` flex/padding/height/scroll, workspace fill, plugins full-bleed) stays unchanged during the fade; it plays `settings-panel-leave` and `.active` is removed only at the exit-complete signal. the incoming panel is painted synchronously for its data/render side effects but held invisible via `.panel-enter-pending`. Its `animationend` exit-complete signal (with a duration fallback timer) clears the leaving/pending classes so only then does the incoming panel fade in. `clearPanelTransition()` owns the single timer/listener cleanup handle and is also called from `closeImpl`, so interrupted/rapid switches and close-reopen never leave a ghost panel or stale class. The full-bleed settings layouts (Plugins in `110-settings-shell.css`, Firmiana in `270-firmiana.css`, both via `:has()` rules) apply only while their panel is a settled active panel or a `.leaving` overlay, never while it is `.panel-enter-pending`; the content column keeps the outgoing panel's 720px measure through the fade-out and flips to full width only at the reveal frame while the incoming panel is still at `opacity: 0`, avoiding a centered → edge layout jump.