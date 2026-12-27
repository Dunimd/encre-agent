# `desktop/renderer/src/chat/tool_meta.ts`

| Field | Value |
|---|---|
| Size | 315 lines |
| Source | [tool_meta.ts](../../../../desktop/renderer/src/chat/tool_meta.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ToolUiMeta` | type | `export type ToolUiMeta = PluginToolUiMeta;` | PUBLIC |
| `ToolUiEntry` | type | `export type ToolUiEntry = {` | PUBLIC |
| `ResolvedToolMeta` | type | `export type ResolvedToolMeta = {` | PUBLIC |
| `setToolMetaEntries` | function | `export function setToolMetaEntries(entries: ToolUiEntry[]): boolean {` | PUBLIC |
| `toolMetaCount` | function | `export function toolMetaCount(): number {` | PUBLIC |
| `toolSource` | function | `export function toolSource(name: string): string \| undefined {` | PUBLIC |
| `isPluginTool` | function | `export function isPluginTool(name: string): boolean {` | PUBLIC |
| `metaFor` | function | `export function metaFor(name: string): ResolvedToolMeta {` | PUBLIC |
| `isToolHidden` | function | `export function isToolHidden(name: string): boolean {` | PUBLIC |
| `iconFor` | function | `export function iconFor(name: string): string {` | PUBLIC |
| `toolIconHtml` | function | `export function toolIconHtml(name: string, extraClass?: string): string {` | PUBLIC |

`toolIconHtml` never returns empty markup for a plugin tool: when the resolved
metadata carries no glyph it renders the shared plugin default (`layout-grid`) via
`pluginIconHtml(undefined, source, { extraClass })`, so plugin tool rows always pair
an icon with their name.
| `labelFor` | function | `export function labelFor(name: string, terminal?: string): string {` | PUBLIC |

## INTERNAL — non-exported functions

`normalize`, `mergeResolved`, `titleCase`, `resolveExtends`
