# `desktop/renderer/src/core/permission_mode.ts`

| Field | Value |
|---|---|
| Size | 226 lines |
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
| `SandboxPostureId` | type | `export type SandboxPostureId = "read-only" \| "workspace-write" \| "danger-full-access";` | PUBLIC |
| `SandboxPostureDef` | interface | `export interface SandboxPostureDef {` | PUBLIC |
| `SANDBOX_POSTURES` | const | `export const SANDBOX_POSTURES: readonly SandboxPostureDef[] = [` | PUBLIC |
| `sandboxPostureId` | function | `export function sandboxPostureId(p: string): SandboxPostureId {` | PUBLIC |
| `sandboxPostureLabel` | function | `export function sandboxPostureLabel(p: string): string {` | PUBLIC |
| `sandboxPostureIcon` | function | `export function sandboxPostureIcon(p: string): string {` | PUBLIC |
| `sandboxPostureTone` | function | `export function sandboxPostureTone(p: string): PermissionModeTone {` | PUBLIC |
| `isDangerousSandboxPosture` | function | `export function isDangerousSandboxPosture(p: string): boolean {` | PUBLIC |
| `SandboxPostureSwitchConfirm` | interface | `export interface SandboxPostureSwitchConfirm {` | PUBLIC |
| `dialogSandboxPostureConfirm` | function | `export async function dialogSandboxPostureConfirm(info: SandboxPostureSwitchConfirm): Promise<boolean> {` | PUBLIC |
| `guardSandboxPosture` | function | `export async function guardSandboxPosture(` | PUBLIC |

## INTERNAL — non-exported functions

`bypassConfirmInfo`

## Sandbox confinement

`SANDBOX_POSTURES` is the single product-layer catalogue for the three harness
values (`read-only`, `workspace-write`, `danger-full-access`); unknown stored
strings normalise to `workspace-write`. `guardSandboxPosture(next, confirm,
current?)` applies safe postures immediately and requires danger confirmation
only for a real switch into `danger-full-access`; every sandbox picker routes
through it.
