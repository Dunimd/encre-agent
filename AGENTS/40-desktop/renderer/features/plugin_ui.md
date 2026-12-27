# `desktop/renderer/src/features/plugin_ui.ts`

| Field | Value |
|---|---|
| Size | 447 lines |
| Source | [plugin_ui.ts](../../../../desktop/renderer/src/features/plugin_ui.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PluginMessageHandler` | type | `export type PluginMessageHandler = (` | PUBLIC |
| `onPluginMessage` | function | `export function onPluginMessage(handler: PluginMessageHandler): () => void {` | PUBLIC |
| `syncPluginUiProviders` | function | `export function syncPluginUiProviders(providers: PluginUiProvider[]): void {` | PUBLIC |
| `resetPluginUi` | function | `export function resetPluginUi(): void {` | PUBLIC |

## INTERNAL — non-exported functions

`anchorFor`, `frameFor`, `loadHtmlIntoFrame`, `mount`, `unmount`, `hideSidebarSlotIfEmpty`, `ensurePluginUiEventBridge`, `bridgeScript`, `injectHead`, `loadModuleIntoFrame`

`mount_point: "sidebar"` resolves to `#plugin-sidebar-slot` (reserved panel at the
bottom of the sidebar, revealed on first mount) and falls back to `#sidebar`.
