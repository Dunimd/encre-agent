# `core/encre_agent/protocol/handlers/workspace_store.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 712 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [workspace_store.py](../../../../core/encre_agent/protocol/handlers/workspace_store.py) |

## Exposed / public API

_No public top-level classes or functions._

## Internal-only symbols

Do not import these across components: `_workspace_config_path`, `_load_workspace_config`, `_save_workspace_config`, `_register_workspace_if_missing`, `_apply_workspace_config`, `_get_workspaces_path`, `_make_workspace_id`, `_get_workspace_dir`, `_remove_session_from_workspace_indices`, `_ensure_workspace_dirs`, `_load_workspaces`, `_save_workspaces`, `_ICON_SIZE`, `_get_workspace_icon_file`, `_write_workspace_icon_file`, `_remove_workspace_icon_file`, `_read_workspace_icon_data_url`, `_ICON_FONT_STACK`, `_generate_default_workspace_icon`, `_normalize_workspace_icon`, `_workspaces_with_session_counts`

## Module constants

| Name | Value |
|---|---|
| `_ICON_SIZE` | `128` |
| `_ICON_FONT_STACK` | `"'Microsoft YaHei','PingFang SC','Noto Sans SC',Arial,sans-serif"` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_workspace_config_path` | `def _workspace_config_path(workspace_path: str) -> str` | Path to the per-workspace config file. | INTERNAL |
| `_load_workspace_config` | `def _load_workspace_config(workspace_path: str) -> dict[str, Any]` | Read the per-workspace config document. | INTERNAL |
| `_save_workspace_config` | `def _save_workspace_config(workspace_path: str, partial: dict[str, Any]) -> dict[str, Any]` | Merge a partial per-workspace config into ``.encre/config.json``. | INTERNAL |
| `_register_workspace_if_missing` | `def _register_workspace_if_missing(folder_path: str, name: str='') -> list[dict[str, Any]] \| None` | Register a folder on the first save of its workspace editor; repeat saves are a no-op. | INTERNAL |
| `_apply_workspace_config` | `def _apply_workspace_config(config: Any, workspace_path: str) -> None` | Overlay the workspace config onto a live agent config. | INTERNAL |
| `_get_workspaces_path` | `def _get_workspaces_path() -> str` | Path of the encrypted workspace registry file. | INTERNAL |
| `_make_workspace_id` | `def _make_workspace_id(folder_path: str) -> str` | Generate a stable workspace id from the folder path. | INTERNAL |
| `_get_workspace_dir` | `def _get_workspace_dir(ws_id: str) -> str` | Data directory for a workspace. | INTERNAL |
| `_remove_session_from_workspace_indices` | `def _remove_session_from_workspace_indices(session_id: str) -> None` | Remove a session id from every workspace session index. | INTERNAL |
| `_ensure_workspace_dirs` | `def _ensure_workspace_dirs(ws_id: str) -> str` | Create the workspace data directories. | INTERNAL |
| `_load_workspaces` | `def _load_workspaces() -> list[dict[str, Any]]` | Load the encrypted workspace registry, migrating legacy records. | INTERNAL |
| `_save_workspaces` | `def _save_workspaces(workspaces: list[dict[str, Any]]) -> None` | Persist the workspace registry as an encrypted JSON document. | INTERNAL |
| `_get_workspace_icon_file` | `def _get_workspace_icon_file(ws_id: str, ext: str) -> str` | Path of the workspace's on-disk icon file. | INTERNAL |
| `_write_workspace_icon_file` | `def _write_workspace_icon_file(ws_id: str, ext: str, data: bytes) -> None` | Persist icon bytes to ``<ws_dir>/icon.<ext>`` with an atomic replace. | INTERNAL |
| `_remove_workspace_icon_file` | `def _remove_workspace_icon_file(ws_id: str, ext: str) -> None` | Delete a workspace icon file, ignoring a missing file. | INTERNAL |
| `_read_workspace_icon_data_url` | `def _read_workspace_icon_data_url(ws_id: str) -> str \| None` | Load the workspace icon and return it as a ``data:`` URL. | INTERNAL |
| `_generate_default_workspace_icon` | `def _generate_default_workspace_icon(name: str) -> bytes` | Render the fallback icon for a workspace name as SVG bytes. | INTERNAL |
| `_normalize_workspace_icon` | `def _normalize_workspace_icon(raw: bytes) -> bytes \| None` | Decode uploaded image bytes into square 128px PNG bytes. | INTERNAL |
| `_workspaces_with_session_counts` | `def _workspaces_with_session_counts(workspaces: list[dict[str, Any]]) -> list[dict[str, Any]]` | Return workspace records enriched with live counts and icons; `session_count` comes from `encre_agent.session_inventory.count_sessions` (real conversations only). | INTERNAL |

## Notes

- `_apply_workspace_config` applies `sandbox_posture` through the strict
  `parse_sandbox_posture`; an invalid stored value logs a warning and leaves the
  inherited posture unchanged without aborting the rest of the overlay.
  `_save_workspace_config` includes `sandbox_posture` in its allowlist (`None` clears
  the override).
- `_apply_workspace_config` reads the pool through the shared
  `target_models_from_config_dict`. `models_enabled=true` with no models maps
  to `workspace_pool_state="empty"` (runs refused); false or legacy
  unconfigured records map to `"off"`.
