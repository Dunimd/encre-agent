# `desktop/renderer/src/app-keybinds.ts`

| Field | Value |
|---|---|
| Size | 564 lines |
| Source | [app-keybinds.ts](../../../desktop/renderer/src/app-keybinds.ts) |

## Delete shortcut

The `delete_session` keybind removes the active session from every sidebar/search/tray cache (`removeSessionById`) and leaves any removed session surface before sending `delete_session`, so the row disappears immediately on confirmation.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `initKeybindActionsImpl` | function | `export function initKeybindActionsImpl(this: any): void {` | PUBLIC |
| `applyShortcutHintsImpl` | function | `export function applyShortcutHintsImpl(this: any): void {` | PUBLIC |
| `toggleShortcutsCardImpl` | function | `export function toggleShortcutsCardImpl(this: any): void {` | PUBLIC |
| `bindKeyboardShortcutsImpl` | function | `export function bindKeyboardShortcutsImpl(this: any): void {` | PUBLIC |

`new_session`, `search_global`, and `workspace_open` route through `leaveSettings` so an open Settings view (and any dirty config form) is closed or canceled before the action runs; `new_session` then relies on `closeFirmianaOverlay()` / `cleanupContentArea()` to close the automation page and plugin market synchronously and clear the outgoing transcript; it does not call `automationPanel.hide()` separately.

`toggle_sidebar` delegates to the App's `toggleAppSidebar()` so the app sidebar has one animated state writer instead of mutating `#app.sidebar-collapsed` directly.

The standalone `settings_mcp` shortcut action was removed together with the MCP
settings panel; `settings_gateway` remains the Connector settings action.
