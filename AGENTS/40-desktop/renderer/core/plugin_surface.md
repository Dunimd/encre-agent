# `desktop/renderer/src/core/plugin_surface.ts`

| Field | Value |
|---|---|
| Size | 331 lines |
| Source | [plugin_surface.ts](../../../../desktop/renderer/src/core/plugin_surface.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PluginSurfaceOptions` | interface | `export interface PluginSurfaceOptions {` | PUBLIC |
| `PluginStateScope` | interface | `export interface PluginStateScope {` | PUBLIC |
| `PluginSurfaceHandle` | interface | `export interface PluginSurfaceHandle {` | PUBLIC |
| `pluginStateScope` | function | `export function pluginStateScope(plugin: string, surface = "default"): PluginStateScope {` | PUBLIC |
| `disposePluginState` | function | `export function disposePluginState(plugin: string): void {` | PUBLIC |
| `createPluginSurface` | function | `export function createPluginSurface(options: PluginSurfaceOptions): PluginSurfaceHandle {` | PUBLIC |
| `disposePluginSurfaces` | function | `export function disposePluginSurfaces(plugin: string): void {` | PUBLIC |
| `pluginSurfaceCount` | function | `export function pluginSurfaceCount(): number {` | PUBLIC |

## INTERNAL — non-exported functions

`scopeKey`, `createStateScope`, `appStyleSheets`, `adoptAppStyles`, `faultMarkup`
