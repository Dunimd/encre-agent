# `desktop/renderer/src/ui/transition-helper.ts`

| Field | Value |
|---|---|
| Size | 73 lines |
| Source | [transition-helper.ts](../../../../desktop/renderer/src/ui/transition-helper.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `TransitionHelper` | class | `export class TransitionHelper {` | PUBLIC |

Motion stays stylesheet-driven; width-folding panels sample their live rendered width per frame through `animateWidthPanelState` in `ui/animate.ts` (documented in `animate.md`).
