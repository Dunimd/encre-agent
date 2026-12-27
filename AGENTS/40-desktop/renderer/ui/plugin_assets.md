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
