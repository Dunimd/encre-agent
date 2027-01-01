# `desktop/renderer/src/ui/viewmanager.ts`

| Field | Value |
|---|---|
| Size | 102 lines |
| Source | [viewmanager.ts](../../../../desktop/renderer/src/ui/viewmanager.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ViewManager` | class | `export class ViewManager {` | PUBLIC |

`ViewManager.switchTo(view)` routes through the app-level `window.__appLeaveSettings(action)` gate when present, so switching to the chat view from Settings closes Settings (and honors its dirty-form prompt) before the view toggle runs; without the hook it applies the switch directly.
