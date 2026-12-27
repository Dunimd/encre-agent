# `desktop/renderer/src/chat/plugin_error_card.ts`

| Field | Value |
|---|---|
| Size | 293 lines |
| Source | [plugin_error_card.ts](../../../../desktop/renderer/src/chat/plugin_error_card.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PLUGIN_ERROR_SLOT` | const | `export const PLUGIN_ERROR_SLOT = "chat.card.plugin-error";` | PUBLIC |
| `PluginErrorContext` | interface | `export interface PluginErrorContext {` | PUBLIC |
| `PluginErrorSpec` | type | `export type PluginErrorSpec = {` | PUBLIC |
| `renderPluginErrorCard` | function | `export function renderPluginErrorCard(ctx: PluginErrorContext): string {` | PUBLIC |
| `renderPluginError` | function | `export function renderPluginError(ctx: PluginErrorContext): string {` | PUBLIC |
| `registerPluginError` | function | `export function registerPluginError(spec: PluginErrorSpec): () => void {` | PUBLIC |
| `unregisterPluginError` | function | `export function unregisterPluginError(id: string): boolean {` | PUBLIC |
| `listPluginErrors` | function | `export function listPluginErrors(): PluginErrorSpec[] {` | PUBLIC |

## INTERNAL — non-exported functions

`requestVersions`, `repaint`, `faultSubject`, `formatIncidentTime`, `pluginGlyphHtml`, `resolvePluginError`, `ensurePluginErrors`
