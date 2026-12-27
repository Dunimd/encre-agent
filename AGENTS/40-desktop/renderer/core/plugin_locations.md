# `desktop/renderer/src/core/plugin_locations.ts`

| Field | Value |
|---|---|
| Size | 464 lines |
| Source | [plugin_locations.ts](../../../../desktop/renderer/src/core/plugin_locations.ts) |

Plugin-contributed fragments mounted into host anchors. `initLocationAnchors()` starts
a body-wide `MutationObserver` (child list + subtree + `class` / `id` /
`data-ea-anchor` / `data-panel` / `data-tab` / `data-view` / `data-surface`) that
re-mounts auto-anchored fragments; because the app writes the DOM on every streamed
token, `refreshLocations()` keeps an O(1) `_autoMounted` flag and returns before any
query when no location is registered and no auto fragment is live. Only an actual
insertion flips the flag; the cleanup sweep clears it again once the last fragment is
gone, so the no-plugin steady state costs nothing per mutation.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PluginLocationInput` | interface | `export interface PluginLocationInput {` | PUBLIC |
| `registerLocation` | function | `export function registerLocation(plugin: string, input: PluginLocationInput): () => void {` | PUBLIC |
| `replaceDynamicLocation` | function | `export function replaceDynamicLocation(plugin: string, input: PluginLocationInput): () => void {` | PUBLIC |
| `removePluginLocations` | function | `export function removePluginLocations(plugin: string): void {` | PUBLIC |
| `clearAllLocations` | function | `export function clearAllLocations(): void {` | PUBLIC |
| `renderLocationsHtml` | function | `export function renderLocationsHtml(anchor: string, ctx: Record<string, unknown> = {}): string {` | PUBLIC |
| `AnchorInfo` | interface | `export interface AnchorInfo {` | PUBLIC |
| `availableAnchors` | function | `export function availableAnchors(): AnchorInfo[] {` | PUBLIC |
| `refreshLocations` | function | `export function refreshLocations(): void {` | PUBLIC |
| `initLocationAnchors` | function | `export function initLocationAnchors(): () => void {` | PUBLIC |
| `locationCount` | function | `export function locationCount(): number {` | PUBLIC |
| `registeredAnchors` | function | `export function registeredAnchors(): string[] {` | PUBLIC |

## INTERNAL — non-exported functions

`sortedFor`, `cssId`, `makeEntry`, `wrapLocation`, `fragmentHtml`, `scopeCss`, `syncPluginStyles`, `targetsFor`, `insertFragment`, `mountAll`, `sortedAnchors`
