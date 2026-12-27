# `desktop/renderer/src/settings/model-selection.ts`

| Field | Value |
|---|---|
| Size | 202 lines |
| Source | [model-selection.ts](../../../../desktop/renderer/src/settings/model-selection.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `TargetModelSelectionOptions` | interface | `export interface TargetModelSelectionOptions {` | PUBLIC |
| `parseTargetModelSelection` | function | `export function parseTargetModelSelection(raw: string \| undefined \| null): string[] {` | PUBLIC |
| `serializeTargetModelSelection` | function | `export function serializeTargetModelSelection(ids: string[]): string {` | PUBLIC |
| `renderTargetModelSelection` | function | `export function renderTargetModelSelection(opts: TargetModelSelectionOptions): string {` | PUBLIC |
| `bindTargetModelSelection` | function | `export function bindTargetModelSelection(` | PUBLIC |
| `readTargetModelSelection` | function | `export function readTargetModelSelection(root: HTMLElement, id: string): string[] {` | PUBLIC |
| `readTargetModelSelectionEnabled` | function | `export function readTargetModelSelectionEnabled(root: HTMLElement, id: string): boolean {` | PUBLIC |
