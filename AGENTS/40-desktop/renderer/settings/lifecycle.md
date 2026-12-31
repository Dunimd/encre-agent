# `desktop/renderer/src/settings/lifecycle.ts`

| Field | Value |
|---|---|
| Size | 673 lines |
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
| `closeImpl` | function | `export async function closeImpl(this: any): Promise<void> {` | PUBLIC |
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


`openImpl` leaves nav highlighting to `switchPanel(currentPanel)` so opening settings always shows the active nav item (default `general`) instead of clearing all highlights.

In compact layout `openImpl` calls `showCompactRoot()` (`core/compact.ts`) so opening settings always lands on the sidebar settings-nav root page instead of keeping a content subpage stacked above it.

`switchPanelImpl` crossfades panels with opacity only: outgoing panels get `.settings-panel.leaving` inside `position: relative` `#settings-content-wrap` (`top/left/right: 0`), so they fade out at the exact same centered 720px position and width as the incoming panel instead of anchoring `inset: 0` to full-width `#settings-view`.