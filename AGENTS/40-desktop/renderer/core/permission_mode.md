# `desktop/renderer/src/core/permission_mode.ts`

| Field | Value |
|---|---|
| Size | 141 lines |
| Source | [permission_mode.ts](../../../../desktop/renderer/src/core/permission_mode.ts) |

`guardPermissionMode(next, confirm, current?)` returns the grouped mode to
apply or `null` on rejection. Re-picking the mode already in effect (`current`
groups to the same mode, including `bypass`) returns immediately without a
confirmation prompt; only a real switch to `bypass` asks. Every caller passes
its live current mode. The app-wide default permission mode is `auto`
(自动批准); frontend fallbacks and `EncreConfig.permission_mode` use `auto`.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PermissionModeId` | type | `export type PermissionModeId = "default" \| "auto" \| "bypass" \| "custom";` | PUBLIC |
| `PermissionModeTone` | type | `export type PermissionModeTone = "default" \| "warning";` | PUBLIC |
| `PermissionModeDef` | interface | `export interface PermissionModeDef {` | PUBLIC |
| `PERMISSION_MODES` | const | `export const PERMISSION_MODES: readonly PermissionModeDef[] = [` | PUBLIC |
| `permissionModeGroup` | function | `export function permissionModeGroup(m: string): PermissionModeId {` | PUBLIC |
| `permissionModeLabel` | function | `export function permissionModeLabel(m: string): string {` | PUBLIC |
| `permissionModeIcon` | function | `export function permissionModeIcon(m: string): string {` | PUBLIC |
| `permissionModeTone` | function | `export function permissionModeTone(m: string): PermissionModeTone {` | PUBLIC |
| `isDangerousMode` | function | `export function isDangerousMode(m: string): boolean {` | PUBLIC |
| `PermissionSwitchConfirm` | interface | `export interface PermissionSwitchConfirm {` | PUBLIC |
| `dialogPermissionConfirm` | function | `export async function dialogPermissionConfirm(info: PermissionSwitchConfirm): Promise<boolean> {` | PUBLIC |
| `guardPermissionMode` | function | `export async function guardPermissionMode(` | PUBLIC |

## INTERNAL — non-exported functions

`bypassConfirmInfo`
