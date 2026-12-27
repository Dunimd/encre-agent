# `desktop/renderer/src/core/plugin_html.ts`

| Field | Value |
|---|---|
| Size | 182 lines |
| Source | [plugin_html.ts](../../../../desktop/renderer/src/core/plugin_html.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `MAX_PLUGIN_HTML` | const | `export const MAX_PLUGIN_HTML = 256 * 1024;` | PUBLIC |
| `MAX_PLUGIN_CSS` | const | `export const MAX_PLUGIN_CSS = 64 * 1024;` | PUBLIC |
| `SanitizeOptions` | interface | `export interface SanitizeOptions {` | PUBLIC |
| `sanitizePluginHtml` | function | `export function sanitizePluginHtml(html: string, options: SanitizeOptions = {}): string {` | PUBLIC |
| `compilePluginHtml` | function | `export function compilePluginHtml(html: string, options: SanitizeOptions = {}): string {` | PUBLIC |
| `pluginDomId` | function | `export function pluginDomId(plugin: string): string {` | PUBLIC |
| `escapePluginAttr` | function | `export function escapePluginAttr(text: string): string {` | PUBLIC |
| `sanitizeThemeCss` | function | `export function sanitizeThemeCss(css: string): string {` | PUBLIC |
| `sanitizePluginCss` | function | `export function sanitizePluginCss(css: string): string {` | PUBLIC |
