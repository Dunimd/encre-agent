# `desktop/renderer/src/session/session.ts`

| Field | Value |
|---|---|
| Size | 891 lines |
| Source | [session.ts](../../../../desktop/renderer/src/session/session.ts) |

## Firmiana history exclusion

`Session.render()` always filters out `FIRMIANA_SESSION_ID`, even if an older
backend/index row still labels it as a normal task. Firmiana remains available only
through its dedicated launcher.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `Session` | class | `export class Session {` | PUBLIC |
| `RenameConfirmCallback` | interface | `export interface RenameConfirmCallback {` | PUBLIC |
| `showRenameDialog` | function | `export function showRenameDialog(currentName: string, onConfirm: RenameConfirmCallback): void {` | PUBLIC |
| `showSessionContextMenu` | function | `export function showSessionContextMenu(` | PUBLIC |
| `showRenameDialogForSession` | function | `export function showRenameDialogForSession(sid: string): void {` | PUBLIC |

## INTERNAL — non-exported functions

`sessionDisplayName`, `workspacesSig`
