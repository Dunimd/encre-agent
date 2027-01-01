# `desktop/renderer/src/session/session.ts`

| Field | Value |
|---|---|
| Size | 904 lines |
| Source | [session.ts](../../../../desktop/renderer/src/session/session.ts) |

## Batch delete confirmation

`Session.batchDelete()` asks for confirmation through the shared `Dialog.confirm` (`session.confirmDeleteTitle` / `session.confirmBatchDelete` with the selected count) before sending any `delete_session` message; canceling leaves batch mode and the selection intact. Confirming optimistically removes every selected row from the sidebar/search/tray caches and tears down the active session before the backend acknowledgement arrives.

## Firmiana history exclusion

`Session.render()` always filters out `FIRMIANA_SESSION_ID`, even if an older
backend/index row still labels it as a normal task. Firmiana remains available only
through its dedicated launcher.

Clicking a row switches session through `window.__appResumeSession(sid, { workspace })` — the single app entry that closes Settings (honoring its dirty-form gate), closes the automation page / plugin market synchronously, resets sub-agent state and the transcript, and points the workspace at the row's workspace; clicking the already-active row calls `window.__appRevealChatView()` so any sidebar overlay covering it is dismissed through the same Settings-close gate.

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
