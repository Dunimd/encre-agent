# `desktop/renderer/src/ui/dialog.ts`

| Field | Value |
|---|---|
| Size | 1103 lines |
| Source | [dialog.ts](../../../../desktop/renderer/src/ui/dialog.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `DialogPriority` | type | `export type DialogPriority = "low" \| "normal" \| "high" \| "critical";` | PUBLIC |
| `DialogOptions` | interface | `export interface DialogOptions {` | PUBLIC |
| `ConfirmOptions` | interface | `export interface ConfirmOptions extends DialogOptions {` | PUBLIC |
| `PromptOptions` | interface | `export interface PromptOptions extends DialogOptions {` | PUBLIC |
| `ConfirmInstallOptions` | interface | `export interface ConfirmInstallOptions extends DialogOptions {` | PUBLIC |
| `TripleConfirmOptions` | interface | `export interface TripleConfirmOptions extends DialogOptions {` | PUBLIC |
| `ProgressOptions` | interface | `export interface ProgressOptions {` | PUBLIC |
| `ProgressHandle` | interface | `export interface ProgressHandle {` | PUBLIC |
| `Dialog` | class | `export class Dialog {` | PUBLIC |

`Dialog.promptFields(title, fields, options)` fields support `{ label, value?, placeholder?, required?, onBrowse? }`: every field reuses the shared form components — one `.model-form-row` with a `.model-form-label` + `.model-form-input` via `modelFormRow`/`modelFormLabel` (`ui/primitives.ts`), the same markup settings/provider dialogs use; `required` adds the `.model-form-required` star and native `reportValidity()` checks on primary click and Enter (invalid fields focus and stay open); `onBrowse` reuses the review form's `.si-review-field-row` with a shared `.btn` folder-picker button (`settings.chooseFolder`) beside the input.
