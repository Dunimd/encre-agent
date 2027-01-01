# `desktop/renderer/src/ui/plugin_assets.ts`

| Field | Value |
|---|---|
| Size | 121 lines |
| Source | [plugin_assets.ts](../../../../desktop/renderer/src/ui/plugin_assets.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PLUGIN_ASSET_ORIGIN` | const | `export const PLUGIN_ASSET_ORIGIN = "plugin-asset://assets";` | PUBLIC |
| `DEFAULT_PLUGIN_ICON` | const | `export const DEFAULT_PLUGIN_ICON = "layout-grid";` | PUBLIC |
| `isPluginAssetIcon` | function | `export function isPluginAssetIcon(icon: string): boolean {` | PUBLIC |
| `pluginAssetUrl` | function | `export function pluginAssetUrl(pluginName: string, relpath: string): string {` | PUBLIC |
| `pluginIconHtml` | function | `export function pluginIconHtml(` | PUBLIC |

`pluginIconHtml` renders the declared asset, lucide name, or emoji. A blank or
malformed declaration renders `layout-grid` (the Settings → Plugins glyph), and
a declared asset that fails to load swaps to the same default. There is one
shared default; the renderer never invents a per-plugin fallback.

Plugin SVG icons are monochrome ink. `000-foundation.css` normalizes every
`img.plugin-icon[src$=".svg" i]` with `filter: brightness(0)` and flips it to
white under `[data-theme="dark"]` (never relying on the SVG's internal
`prefers-color-scheme` palette), while `240-market.css` keeps the white
`.market-tile` plate dark (both its `.lucide` glyph and SVG asset) in dark mode.
