# `desktop/renderer/src/features/tools.ts`

| Field | Value |
|---|---|
| Size | 190 lines |
| Source | [tools.ts](../../../../desktop/renderer/src/features/tools.ts) |

## Panel visibility

`Tools.setPanelVisible()` is the single writer of `#detail-panel.hidden`; `hidePanel(clearContent)` hides through it (optionally clearing the content) and `render()` calls it before painting. The panel width travels through the shared CSS width fold while `animateWidthPanelState` drives `--panel-content-opacity` from the panel's live rendered width each frame (no independent CSS opacity transition).

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `Tools` | class | `export class Tools {` | PUBLIC |
