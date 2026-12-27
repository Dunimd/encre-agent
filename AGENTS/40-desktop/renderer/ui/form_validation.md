# `desktop/renderer/src/ui/form_validation.ts`

| Field | Value |
|---|---|
| Size | 268 lines |
| Source | [form_validation.ts](../../../../desktop/renderer/src/ui/form_validation.ts) |

## Purpose

Shared form validation UI used by connector and other forms. It replaces the
browser's native validation bubble with the renderer's inline field state:
controls receive `.field-invalid` / `aria-invalid`, the enclosing
`.model-form-row` receives `.has-field-error`, and the `.field-error` message
sits on the label line right-aligned beside the field title (falling back under
the control when a row has no `.model-form-label`). The message is text-only
(no leading glyph), and the first invalid field is focused and scrolled into
view. Errors clear on the next edit.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ValidatableField` | type | `export type ValidatableField = HTMLInputElement \| HTMLTextAreaElement \| HTMLSelectElement;` | PUBLIC |
| `FieldValidationRule` | interface | `export interface FieldValidationRule {` | PUBLIC |
| `FieldValidationRules` | type | `export type FieldValidationRules = Record<string, FieldValidationRule>;` | PUBLIC |
| `FieldValidationIssue` | interface | `export interface FieldValidationIssue {` | PUBLIC |
| `FieldValidationResult` | interface | `export interface FieldValidationResult {` | PUBLIC |
| `FieldValidationOptions` | interface | `export interface FieldValidationOptions {` | PUBLIC |
| `fieldLabelText` | function | `export function fieldLabelText(field: ValidatableField): string {` | PUBLIC |
| `clearFieldError` | function | `export function clearFieldError(field: ValidatableField): void {` | PUBLIC |
| `clearFormErrors` | function | `export function clearFormErrors(root: ParentNode): void {` | PUBLIC |
| `markFieldError` | function | `export function markFieldError(field: ValidatableField, message: string): void {` | PUBLIC |
| `validateFields` | function | `export function validateFields(` | PUBLIC |

## Notes

- `validateFields(root, options)` validates controls that are `required` or
  carry a caller rule. `options.rules` is either a map keyed by
  `data-connector-key`, `name`, or `id`, or a resolver
  `(field) => FieldValidationRule | undefined`. Each rule supports
  `required?: boolean` and `validate(value, field, label)`, which returns a
  localized message for invalid values (URL, e-mail, port, host, JSON, path,
  phone, or any form-specific business check) or `null`/`undefined` when valid.
- `onBeforeReveal` lets the connector two-page wizard switch to page 1 before
  focusing the first invalid field; `messages` overrides the required-field
  wording. Callers pass the page or whole container to scope checks.
- Styling lives in `styles/160-models.css` (`.field-invalid`, `.field-error`,
  `.has-field-error`); no dialog needs its own validation CSS.