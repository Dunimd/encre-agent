# `desktop/renderer/src/ui/permission_picker.ts`

| Field | Value |
|---|---|
| Size | 177 lines |
| Source | [permission_picker.ts](../../../../desktop/renderer/src/ui/permission_picker.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PermissionPickerExtra` | interface | `export interface PermissionPickerExtra {` | PUBLIC |
| `permissionModeIconHtml` | function | `export function permissionModeIconHtml(mode: string): string {` | PUBLIC |
| `sandboxPostureIconHtml` | function | `export function sandboxPostureIconHtml(posture: string): string {` | PUBLIC |
| `PermissionPickerOptions` | interface | `export interface PermissionPickerOptions {` | PUBLIC |
| `permissionPickerHtml` | function | `export function permissionPickerHtml(` | PUBLIC |
| `bindPermissionPicker` | function | `export function bindPermissionPicker(` | PUBLIC |

`PermissionPickerOptions.kind` selects the shared option catalogue:
`"permission"` (default, `PERMISSION_MODES` + `guardPermissionMode`) or
`"sandbox"` (`SANDBOX_POSTURES` + `guardSandboxPosture`). Extra entries such as
`inherit` still bypass the guard and both kinds share the same DOM shell,
selection readback on the trigger's `data-value`, and icon renderer.
