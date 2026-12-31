# `harness/encre/hooks/store.py`

**Purpose** — Unified, mode-scoped hook store.

| Field | Value |
|---|---|
| Package | `harness.encre_agent.hooks` |
| Size | 684 lines |
| Tag | — |
| `__all__` | MODE_SCOPES, PROJECT_HOOK_SOURCE, PROJECT_SCOPE, SIMPLE_SCOPES, WORKSPACE_SCOPE, add_workspace, apply_hooks_for_mode, clear_mode_hooks, clear_workspace_hooks, delete_mode_hook, delete_workspace_hook, empty_store, hooks_for_mode, hooks_for_workspace, list_workspaces, load_mode_hooks, normalize_entry, project_hook_file, read_project_hooks, remove_workspace, set_workspace_enabled, upsert_mode_hook, upsert_workspace_hook, workspace_name |
| Source | [store.py](../../../harness/encre/hooks/store.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `empty_store` | function | `def empty_store() -> dict[str, Any]` | Return the canonical, fully-populated store shape. | EXPOSED |
| `normalize_entry` | function | `def normalize_entry(raw: dict[str, Any], *, for_save: bool=False) -> dict[str, Any] \| None` | Validate and normalize one hook entry. | EXPOSED |
| `workspace_name` | function | `def workspace_name(path: str) -> str` | Display name for a workspace row -- its folder name. | EXPOSED |
| `load_mode_hooks` | function | `def load_mode_hooks(scope: str) -> list[dict[str, Any]]` | Return the stored hook entries for a flat *scope* (``enabled`` kept). | EXPOSED |
| `load_workspace_hooks` | function | `def load_workspace_hooks(workspace_path: str) -> list[dict[str, Any]]` | Return one workspace bucket's entries (``enabled`` kept), or ``[]``. | PUBLIC |
| `list_workspaces` | function | `def list_workspaces() -> list[dict[str, Any]]` | Every configured workspace bucket, sorted by path. | EXPOSED |
| `hooks_for_mode` | function | `def hooks_for_mode(mode: str, workspace: str \| None=None) -> list[dict[str, Any]]` | Return the *enabled* hook entries that should run for agent *mode*. | EXPOSED |
| `hooks_for_workspace` | function | `def hooks_for_workspace(workspace_path: str) -> list[dict[str, Any]]` | Every entry of one workspace bucket, regardless of the bucket toggle. | EXPOSED |
| `upsert_mode_hook` | function | `def upsert_mode_hook(scope: str, entry: dict[str, Any]) -> dict[str, Any] \| None` | Insert or update one entry for a flat *scope*. | EXPOSED |
| `delete_mode_hook` | function | `def delete_mode_hook(scope: str, hook_id: str) -> bool` | Remove one entry by id from a flat *scope*. | EXPOSED |
| `clear_mode_hooks` | function | `def clear_mode_hooks(scope: str) -> int` | Drop every entry of a flat *scope*. Returns how many were removed. | EXPOSED |
| `add_workspace` | function | `def add_workspace(workspace_path: str) -> bool` | Create an empty bucket for *workspace_path* unless it already exists. | EXPOSED |
| `remove_workspace` | function | `def remove_workspace(workspace_path: str) -> bool` | Drop a workspace bucket entirely. Returns True when one was removed. | EXPOSED |
| `set_workspace_enabled` | function | `def set_workspace_enabled(workspace_path: str, enabled: bool) -> bool` | Turn a workspace bucket on or off. Returns False when it is unknown. | EXPOSED |
| `clear_workspace_hooks` | function | `def clear_workspace_hooks(workspace_path: str) -> int` | Drop every entry of one workspace bucket. Returns how many were removed. | EXPOSED |
| `upsert_workspace_hook` | function | `def upsert_workspace_hook(workspace_path: str, entry: dict[str, Any]) -> dict[str, Any] \| None` | Insert or update one entry inside a workspace bucket. | EXPOSED |
| `delete_workspace_hook` | function | `def delete_workspace_hook(workspace_path: str, hook_id: str) -> bool` | Remove one entry by id from a workspace bucket. | EXPOSED |
| `apply_hooks_for_mode` | function | `def apply_hooks_for_mode(hook_system: Any, mode: str, workspace: str \| None=None) -> int` | Register the stored hooks for *mode* onto *hook_system*. | EXPOSED |
| `project_hook_file` | function | `def project_hook_file(workspace_path: str) -> str \| None` | Return the absolute path of the project hook file to edit. | EXPOSED |
| `read_project_hooks` | function | `def read_project_hooks(workspace_path: str) -> list[dict[str, Any]]` | Read every hook a workspace declares, in the settings entry format. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_GROUP`, `_WORKSPACES_KEY`, `_DEFAULT_TIMEOUT_MS`, `_coerce_bool`, `_resolve_scope`, `_norm_workspace`, `_normalize_list`, `_read_all`, `_write_all`, `_is_json_path`, `_load_project_raw`, `_project_payload`, `_iter_project_groups`, `_unescape_matcher`, `_ms_from_handler`

## Module constants

| Name | Value |
|---|---|
| `WORKSPACE_SCOPE` | `'workspace'` |
| `PROJECT_SCOPE` | `WORKSPACE_SCOPE` |
| `_GROUP` | `'hooks'` |
| `_WORKSPACES_KEY` | `'workspaces'` |
| `_DEFAULT_TIMEOUT_MS` | `5000` |
| `PROJECT_HOOK_SOURCE` | `'<hooks:workspace>'` |
| `PROJECT_HOOK_RELPATH` | `'.encre/hooks.yaml'` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `empty_store` | `def empty_store() -> dict[str, Any]` | Return the canonical, fully-populated store shape. | EXPOSED |
| `_coerce_bool` | `def _coerce_bool(value: Any, default: bool=True) -> bool` |  | INTERNAL |
| `normalize_entry` | `def normalize_entry(raw: dict[str, Any], *, for_save: bool=False) -> dict[str, Any] \| None` | Validate and normalize one hook entry. | EXPOSED |
| `_resolve_scope` | `def _resolve_scope(scope: str) -> str` |  | INTERNAL |
| `_norm_workspace` | `def _norm_workspace(path: Any) -> str` | Canonical key for a workspace bucket: one path, one spelling. | INTERNAL |
| `workspace_name` | `def workspace_name(path: str) -> str` | Display name for a workspace row -- its folder name. | EXPOSED |
| `_normalize_list` | `def _normalize_list(raw_list: Any) -> list[dict[str, Any]]` |  | INTERNAL |
| `_read_all` | `def _read_all() -> dict[str, Any]` |  | INTERNAL |
| `_write_all` | `def _write_all(store: dict[str, Any]) -> None` |  | INTERNAL |
| `load_mode_hooks` | `def load_mode_hooks(scope: str) -> list[dict[str, Any]]` | Return the stored hook entries for a flat *scope* (``enabled`` kept). | EXPOSED |
| `load_workspace_hooks` | `def load_workspace_hooks(workspace_path: str) -> list[dict[str, Any]]` | Return one workspace bucket's entries (``enabled`` kept), or ``[]``. | PUBLIC |
| `list_workspaces` | `def list_workspaces() -> list[dict[str, Any]]` | Every configured workspace bucket, sorted by path. | EXPOSED |
| `hooks_for_mode` | `def hooks_for_mode(mode: str, workspace: str \| None=None) -> list[dict[str, Any]]` | Return the *enabled* hook entries that should run for agent *mode*. | EXPOSED |
| `hooks_for_workspace` | `def hooks_for_workspace(workspace_path: str) -> list[dict[str, Any]]` | Every entry of one workspace bucket, regardless of the bucket toggle. | EXPOSED |
| `upsert_mode_hook` | `def upsert_mode_hook(scope: str, entry: dict[str, Any]) -> dict[str, Any] \| None` | Insert or update one entry for a flat *scope*. | EXPOSED |
| `delete_mode_hook` | `def delete_mode_hook(scope: str, hook_id: str) -> bool` | Remove one entry by id from a flat *scope*. | EXPOSED |
| `clear_mode_hooks` | `def clear_mode_hooks(scope: str) -> int` | Drop every entry of a flat *scope*. Returns how many were removed. | EXPOSED |
| `add_workspace` | `def add_workspace(workspace_path: str) -> bool` | Create an empty bucket for *workspace_path* unless it already exists. | EXPOSED |
| `remove_workspace` | `def remove_workspace(workspace_path: str) -> bool` | Drop a workspace bucket entirely. Returns True when one was removed. | EXPOSED |
| `set_workspace_enabled` | `def set_workspace_enabled(workspace_path: str, enabled: bool) -> bool` | Turn a workspace bucket on or off. Returns False when it is unknown. | EXPOSED |
| `clear_workspace_hooks` | `def clear_workspace_hooks(workspace_path: str) -> int` | Drop every entry of one workspace bucket. Returns how many were removed. | EXPOSED |
| `upsert_workspace_hook` | `def upsert_workspace_hook(workspace_path: str, entry: dict[str, Any]) -> dict[str, Any] \| None` | Insert or update one entry inside a workspace bucket. | EXPOSED |
| `delete_workspace_hook` | `def delete_workspace_hook(workspace_path: str, hook_id: str) -> bool` | Remove one entry by id from a workspace bucket. | EXPOSED |
| `apply_hooks_for_mode` | `def apply_hooks_for_mode(hook_system: Any, mode: str, workspace: str \| None=None) -> int` | Register the stored hooks for *mode* onto *hook_system*. | EXPOSED |
| `project_hook_file` | `def project_hook_file(workspace_path: str) -> str \| None` | Return the absolute path of the project hook file to edit. | EXPOSED |
| `_is_json_path` | `def _is_json_path(path: str) -> bool` |  | INTERNAL |
| `_load_project_raw` | `def _load_project_raw(path: str) -> dict[str, Any]` |  | INTERNAL |
| `_project_payload` | `def _project_payload(raw: dict[str, Any]) -> dict[str, Any]` | Return the mapping that holds ``event -> [groups]`` for a hook file. | INTERNAL |
| `_iter_project_groups` | `def _iter_project_groups(raw: dict[str, Any])` |  | INTERNAL |
| `_unescape_matcher` | `def _unescape_matcher(raw: Any) -> str` | Undo the escaping ``normalize_entry`` applies to a non-regex matcher. | INTERNAL |
| `_ms_from_handler` | `def _ms_from_handler(handler: dict[str, Any]) -> int` |  | INTERNAL |
| `read_project_hooks` | `def read_project_hooks(workspace_path: str) -> list[dict[str, Any]]` | Read every hook a workspace declares, in the settings entry format. | EXPOSED |
