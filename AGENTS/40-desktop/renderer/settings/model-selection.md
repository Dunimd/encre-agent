# `desktop/renderer/src/settings/model-selection.ts`

| Field | Value |
|---|---|
| Size | 219 lines |
| Source | [model-selection.ts](../../../../desktop/renderer/src/settings/model-selection.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `TargetModelSelectionOptions` | interface | `export interface TargetModelSelectionOptions {` | PUBLIC |
| `parseTargetModelSelection` | function | `export function parseTargetModelSelection(raw: string \| undefined \| null): string[] {` | PUBLIC |
| `serializeTargetModelSelection` | function | `export function serializeTargetModelSelection(ids: string[]): string {` | PUBLIC |
| `resolveTargetModelSelectionEnabled` | function | `export function resolveTargetModelSelectionEnabled(raw: unknown, selected: string[]): boolean {` | PUBLIC |
| `renderTargetModelSelection` | function | `export function renderTargetModelSelection(opts: TargetModelSelectionOptions): string {` | PUBLIC |
| `bindTargetModelSelection` | function | `export function bindTargetModelSelection(` | PUBLIC |
| `readTargetModelSelection` | function | `export function readTargetModelSelection(root: HTMLElement, id: string): string[] {` | PUBLIC |
| `readTargetModelSelectionEnabled` | function | `export function readTargetModelSelectionEnabled(root: HTMLElement, id: string): boolean {` | PUBLIC |

## Notes

- Model selection may be left empty: an unchecked pool toggle always reads as
  `[]`, even if hidden rows still carry `.selected`. Clearing all rows while
  the toggle stays on also saves `[]`.
- The model list (`.model-selection-list`) owns the 18px horizontal inset as
  padding and `.auto-push-gateways` has no horizontal padding, so the scroll
  track spans the card edge-to-edge and the overlay scrollbar hugs the card
  border instead of floating inside the padded wrapper.
- Workspace and connector pools share the same switch semantics through
  `resolveTargetModelSelectionEnabled`: explicit `models_enabled` values win,
  and legacy records without the field are on only when models were picked.
  An enabled empty pool is persisted as `enabled + []` and refuses runs rather
  than silently turning the pool off or falling back to global models.
