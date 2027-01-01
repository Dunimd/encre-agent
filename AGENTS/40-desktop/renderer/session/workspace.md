# `desktop/renderer/src/session/workspace.ts`

| Field | Value |
|---|---|
| Size | 1455 lines |
| Source | [workspace.ts](../../../../desktop/renderer/src/session/workspace.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `Workspace` | class | `export class Workspace {` | PUBLIC |
| `syncFirstNavActive` | function | `export function syncFirstNavActive(): void {` | PUBLIC |
| `nameHue` | function | `export function nameHue(name: string): number {` | PUBLIC |
| `WorkspaceManager` | class | `export class WorkspaceManager {` | PUBLIC |

## Notes

- `open(path)`, `activate(path)`, and `openFolder()` are settings-aware: while `#app.settings-mode` is on they route through `window.__appLeaveSettings`, so Settings (and any dirty config form) closes or cancels before the workspace switch or `open_workspace` request runs.

- Deleting an archived session optimistically removes it from both the archive view and the canonical session store (sidebar/search/tray derive from it) as a tombstoned deletion (`markSessionDeleted`) before sending `delete_session`.
- Workspace model-pool settings save `models_enabled=true` with `models: []`
  when the user enables the pool and picks nothing; no empty-pool confirmation
  or silent switch-off is performed. Runs are refused by the backend until a
  model is added, and the shared dirty guard still treats toggling the switch
  as an unsaved change.

The workspace settings form carries both a default permission-mode picker and a
default sandbox-isolation picker (both using the shared `permission_picker` with
an `inherit` extra entry). Saving writes `permission_mode` and `sandbox_posture`
to `save_workspace_config`, using `null` for `inherit`; the sandbox picker is
built with `kind: "sandbox"` so dangerous postures go through the same guard.
