# `core/encre_agent/migration.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 963 lines |
| Tag | — |
| `__all__` | export_all, import_all, migrate_firmiana_sessions, migrate_legacy_data_layout, migrate_legacy_workspace_layout, migrate_connector_layout, migrate_session_id_renames |
| Source | [migration.py](../../core/encre_agent/migration.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `export_all` | function | `def export_all(zip_path: str \| Path \| None=None, progress: Progress \| None=None) -> Path` | Decrypt every file under the data dir and bundle it into a plaintext zip. | EXPOSED |
| `import_all` | function | `def import_all(zip_path: str \| Path, mode: str='overwrite', progress: Progress \| None=None) -> dict[str, int]` | Restore a plaintext backup zip into the current machine's data dir. | EXPOSED |
| `migrate_legacy_workspace_layout` | function | `def migrate_legacy_workspace_layout(data_dir: Path \| None=None) -> bool` | Rename the legacy workspace tree and channel tag in place, once per data root. | EXPOSED |
| `migrate_legacy_data_layout` | function | `def migrate_legacy_data_layout(data_dir: Path \| None=None) -> bool` | Fold the legacy duplicate stores into the directories that own them, once per data root. | EXPOSED |
| `migrate_connector_layout` | function | `def migrate_connector_layout(data_dir: Path \| None=None) -> bool` | Fold connector-era data into per-component subtrees (layout v4): soul/rules/plugin_state/events/audit/sandbox/weixin directories plus root-level connector credential files. | EXPOSED |
| `migrate_session_id_renames` | function | `def migrate_session_id_renames(data_dir: Path \| None=None) -> bool` | Relocate sessions whose id was renamed (`eok-main` → `firmiana-main`, targeting `<data>/firmiana/`), retag their meta and drop stale index rows; self-guarding, no marker. | EXPOSED |
| `migrate_firmiana_sessions` | function | `def migrate_firmiana_sessions(data_dir: Path \| None=None) -> bool` | Copy legacy `sessions/firmiana-main` and `sessions|sub_agents/autonomy-*` trees into `<data>/firmiana/`, merging newer target files unchanged and keeping the legacy trees as backup; additive and idempotent. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_MANIFEST_NAME`, `_MANIFEST_VERSION`, `_ZIP_MAGIC`, `_EXCLUDED_DIRS`, `_EXCLUDED_FILES`, `_BACKUP_PREFIX`, `_BASE64_RE`, `_LEGACY_WORKSPACE_DIR`, `_WORKSPACE_DIR`, `_LEGACY_WORKSPACE_CHANNEL`, `_WORKSPACE_CHANNEL`, `_NAMING_MARKER`, `_LAYOUT_MARKER`, `_LEGACY_DIR_NAME`, `_LAYOUT_V4_MARKER`, `_merge_dir`, `_fold_review_tree`, `_fold_root_files`, `_fold_audit_tree`, `_fold_legacy_dirs`, `_move_path`, `_copy_tree_merge`, `_retag_renamed_session_meta`, `_drop_session_index_row`, `_retag_session_channels`, `_iter_sessions_dirs`, `_retag_index_file`, `_retag_node`, `_retag_startup_session_mode`, `_fix_session_workspace`, `_is_excluded`, `_decrypt_or_copy`

## Module constants

| Name | Value |
|---|---|
| `_MANIFEST_NAME` | `'manifest.json'` |
| `_MANIFEST_VERSION` | `1` |
| `_ZIP_MAGIC` | `b'ENCRE-ZIP\x01'` |
| `_EXCLUDED_DIRS` | `frozenset({'logs', 'keys'})` |
| `_EXCLUDED_FILES` | `frozenset({'encre.log', 'encre.pid', 'config.yaml'})` |
| `_BACKUP_PREFIX` | `'encre-backup-'` |
| `_BASE64_RE` | `re.compile('^[A-Za-z0-9+/=]+$')` |
| `_LEGACY_WORKSPACE_DIR` | `'iwork'` |
| `_WORKSPACE_DIR` | `'workspaces'` |
| `_LEGACY_WORKSPACE_CHANNEL` | `'iwork'` |
| `_WORKSPACE_CHANNEL` | `'workspace'` |
| `_NAMING_MARKER` | `'.workspace-naming-v1'` |
| `_LAYOUT_MARKER` | `'.data-layout-v3'` |
| `_ROOT_FILE_MOVES` | `(('ea_manifest_cache.json', ('cache',)), ('market_catalog.json', ('cache',)), …)` |
| `_LAYOUT_V4_MARKER` | `'.data-layout-v4'` |
| `_DOMAIN_DIR_MOVES` | `(('soul', ('memory', 'soul')), ('rules', ('config', 'rules')), ('plugin_state', ('plugins', 'state')), ('events', ('telemetry', 'events')), ('audit', ('telemetry', 'audit')), ('sandbox', ('cache', 'sandbox')), ('weixin', ('gateway', 'connectors', 'weixin')))` |
| `_CONNECTOR_FILE_MOVES` | `(('slack_tokens.json', ('gateway', 'connectors', 'slack')), ('slack-manifest.json', ('gateway', 'connectors', 'slack')), ('auth.json', ('gateway', 'connectors', 'photon')), …)` |
| `_CONNECTOR_DIR_MOVES` | `(('google_chat_user_tokens', ('gateway', 'connectors', 'google_chat')), ('google_chat_user_oauth_pending', ('gateway', 'connectors', 'google_chat')))` |
| `_RENAMED_SESSIONS` | `(('eok-main', 'firmiana-main'),)` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_fix_session_workspace` | `def _fix_session_workspace(data: bytes) -> bytes` | Strip absolute workspace paths that don't exist on the target machine. | INTERNAL |
| `_is_excluded` | `def _is_excluded(rel: Path) -> bool` | Return True when the relative path names a log artefact to skip. | INTERNAL |
| `_retag_session_channels` | `def _retag_session_channels(root: Path) -> None` | Rewrite legacy workspace channel tags in every sessions directory. | INTERNAL |
| `_iter_sessions_dirs` | `def _iter_sessions_dirs(root: Path) -> list[Path]` | List the global sessions directory plus one per workspace. | INTERNAL |
| `_retag_index_file` | `def _retag_index_file(path: Path, store: Any) -> None` | Rewrite the legacy channel tag inside one encrypted session index. | INTERNAL |
| `_retag_node` | `def _retag_node(node: Any) -> bool` | Rewrite ``channel`` values in a decoded JSON tree; report any change. | INTERNAL |
| `_merge_dir` | `def _merge_dir(source: Path, target: Path) -> None` | Move every entry of *source* into *target*, keeping existing targets. | INTERNAL |
| `_fold_review_tree` | `def _fold_review_tree(source: Path, sessions_root: Path) -> None` | Move ``session/<id>/<mode>/`` artifacts under ``sessions/<id>/reviews/``. | INTERNAL |
| `_fold_root_files` | `def _fold_root_files(root: Path) -> None` | Move every root-level loose file into the subtree that owns it. | INTERNAL |
| `_fold_audit_tree` | `def _fold_audit_tree(root: Path) -> None` | Gather both audit domains under one ``audit/`` tree. | INTERNAL |
| `_fold_legacy_dirs` | `def _fold_legacy_dirs(root: Path) -> None` | Merge the live part of the old session tree, archive the rest under ``.legacy/``. | INTERNAL |
| `_move_path` | `def _move_path(source: Path, target: Path) -> None` | Archive a leftover file or directory when the target is free. | INTERNAL |
| `migrate_connector_layout` | `def migrate_connector_layout(data_dir: Path \| None=None) -> bool` | Fold connector-era data into per-component subtrees, once per data root (``.data-layout-v4`` marker). | EXPOSED |
| `_decrypt_or_copy` | `def _decrypt_or_copy(data: bytes) -> tuple[str \| None, bytes]` | Return ``(format, plaintext_bytes)`` for one on-disk file. | INTERNAL |
| `export_all` | `def export_all(zip_path: str \| Path \| None=None, progress: Progress \| None=None) -> Path` | Decrypt every file under the data dir and bundle it into a plaintext zip. | EXPOSED |
| `import_all` | `def import_all(zip_path: str \| Path, mode: str='overwrite', progress: Progress \| None=None) -> dict[str, int]` | Restore a plaintext backup zip into the current machine's data dir. | EXPOSED |
