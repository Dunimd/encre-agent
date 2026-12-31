# `core/encre_agent/protocol/handlers/workspaces.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 614 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [workspaces.py](../../../../core/encre_agent/protocol/handlers/workspaces.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `WorkspacesHandlers` | class | `class WorkspacesHandlers` | Workspace lifecycle and per-workspace config handlers. | PUBLIC |

## Classes

### `WorkspacesHandlers`

Visibility: **PUBLIC** · Workspace lifecycle and per-workspace config handlers.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_h_open_workspace` | `async def _h_open_workspace(ws: Any, msg: ClientOpenWorkspace) -> None` | Register a project folder as the active workspace. | INTERNAL |
| `_h_list_workspaces` | `async def _h_list_workspaces(ws: Any, msg: ClientListWorkspaces) -> None` | Return the registered workspaces with their session counts. | INTERNAL |
| `_h_remove_workspace` | `async def _h_remove_workspace(ws: Any, msg: ClientRemoveWorkspace) -> None` | Remove a workspace record and purge all of its on-disk state. | INTERNAL |
| `_h_close_workspace` | `async def _h_close_workspace(ws: Any, msg: ClientCloseWorkspace) -> None` | Leave the current workspace and return to the global context. | INTERNAL |
| `_h_upload_workspace_icon` | `async def _h_upload_workspace_icon(ws: Any, msg: ClientUploadWorkspaceIcon) -> None` | Replace a workspace's icon with an uploaded image. | INTERNAL |
| `_h_rename_workspace` | `async def _h_rename_workspace(ws: Any, msg: ClientRenameWorkspace) -> None` | Rename a workspace record and refresh its generated avatar. | INTERNAL |
| `_h_get_workspace_config` | `async def _h_get_workspace_config(ws: Any, msg: ClientGetWorkspaceConfig) -> None` | Read the workspace-local config and its context files. | INTERNAL |
| `_h_save_workspace_config` | `async def _h_save_workspace_config(ws: Any, msg: ClientSaveWorkspaceConfig) -> None` | Register the workspace on its first save, write the local config, re-apply it to the live session when it targets the active workspace (so a model-pool edit constrains the next run), and push the refreshed list when a record was created. | INTERNAL |
| `_h_get_gitignore` | `async def _h_get_gitignore(ws: Any, msg: ClientGetGitignore) -> None` | Read ``.encre/.gitignore`` for the active workspace. | INTERNAL |
| `_h_set_gitignore` | `async def _h_set_gitignore(ws: Any, msg: ClientSetGitignore) -> None` | Write ``.encre/.gitignore`` for the active workspace. | INTERNAL |

## Invariants

Opening or closing a workspace never mutates the process working directory. The
active workspace is tracked per connection via ``_workspace_path``; subprocesses
that need the project directory resolve it explicitly instead of relying on
global cwd state. Icon uploads bound the base64 payload length before decoding
and cap the decoded bytes at 8 MB. Workspace record preparation and removal
(read/modify/save plus purge) run in worker threads so encrypted index I/O and
deleting many session files do not block the event loop.
