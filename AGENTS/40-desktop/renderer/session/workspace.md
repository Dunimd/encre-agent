# `desktop/renderer/src/session/workspace.ts`

| Field | Value |
|---|---|
| Size | 1437 lines |
| Source | [workspace.ts](../../../../desktop/renderer/src/session/workspace.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `Workspace` | class | `export class Workspace {` | PUBLIC |
| `syncFirstNavActive` | function | `export function syncFirstNavActive(): void {` | PUBLIC |
| `nameHue` | function | `export function nameHue(name: string): number {` | PUBLIC |
| `WorkspaceManager` | class | `export class WorkspaceManager {` | PUBLIC |

## Notes

- Deleting an archived session optimistically removes it from both the archive view and the canonical session store (sidebar/search/tray derive from it) as a tombstoned deletion (`markSessionDeleted`) before sending `delete_session`.
- Workspace model-pool settings save `models_enabled=true` with `models: []`
  when the user enables the pool and picks nothing; no empty-pool confirmation
  or silent switch-off is performed. Runs are refused by the backend until a
  model is added, and the shared dirty guard still treats toggling the switch
  as an unsaved change.
