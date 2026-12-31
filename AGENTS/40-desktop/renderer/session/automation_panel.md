# `desktop/renderer/src/session/automation_panel.ts`

| Field | Value |
|---|---|
| Size | 92 lines |
| Source | [automation_panel.ts](../../../../desktop/renderer/src/session/automation_panel.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `AutomationPanel` | class | `export class AutomationPanel {` | PUBLIC |

`isActive` reads the logical `_visible` flag rather than the DOM class: `hide()` becomes inactive at once even though `.view-leaving` stays painted through the exit fade. `hide({ immediate })` hands the content slot to another view synchronously; with `immediate` it also snaps away a lingering exit animation of a panel that is already logically hidden.
