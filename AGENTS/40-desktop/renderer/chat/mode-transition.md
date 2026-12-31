# `desktop/renderer/src/chat/mode-transition.ts`

| Field | Value |
|---|---|
| Size | 151 lines |
| Source | [mode-transition.ts](../../../../desktop/renderer/src/chat/mode-transition.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `AppMode` | type | `export type AppMode = "normal" \| "workspace";` | PUBLIC |
| `ModeTransitionManager` | class | `export class ModeTransitionManager {` | PUBLIC |

`closeAutomation({ immediate })` runs the `onLeaveAutomation` teardown when the automation page is logically open and forwards the hide options to `AutomationPanel.hide()`; `immediate` is used by content-slot hand-offs (sessions, Firmiana, plugin market).
