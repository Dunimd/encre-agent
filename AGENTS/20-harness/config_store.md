# `harness/encre/config_store.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 743 lines |
| Tag | — |
| `__all__` | PANEL_SETTING_KEYS, UI_SETTING_KEYS, adapter_flat_view, config_dir, group_path, is_legacy_config_path, legacy_config_path, legacy_settings_path, load_config, load_group, load_settings_file, migrate_legacy, overlay_view, save_config, save_group, save_overlay, save_settings_file, set_plugin_config, delete_plugin_config |
| Source | [config_store.py](../../harness/encre/config_store.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `config_dir` | function | `def config_dir(ensure: bool=True) -> Path` | Return the directory holding the split configuration files. | EXPOSED |
| `group_path` | function | `def group_path(group: str, ensure: bool=True) -> Path` | Return the file backing *group* (see :data:`GROUP_FILES`). | EXPOSED |
| `legacy_config_path` | function | `def legacy_config_path() -> Path` | Return the pre-split ``model/config.toml`` path (read-only use). | EXPOSED |
| `legacy_settings_path` | function | `def legacy_settings_path() -> Path` | Return the pre-split top-level ``settings.json`` path. | EXPOSED |
| `is_legacy_config_path` | function | `def is_legacy_config_path(path: str \| os.PathLike[str] \| None) -> bool` | True when *path* refers to the pre-split config file. | EXPOSED |
| `group_of` | function | `def group_of(key: str) -> str` | Return the group that owns *key*. | PUBLIC |
| `load_settings_file` | function | `def load_settings_file() -> dict[str, Any]` | Return the flat UI/overlay store (``config/ui.json``). | EXPOSED |
| `save_settings_file` | function | `def save_settings_file(settings: dict[str, Any]) -> None` | Merge *settings* into the flat UI/overlay store. | EXPOSED |
| `overlay_view` | function | `def overlay_view() -> dict[str, Any]` | Flat key/value view for the consumers of the old ``settings.json``. | EXPOSED |
| `save_overlay` | function | `def save_overlay(settings: dict[str, Any]) -> None` | Persist the flat overlay, ignoring borrowed keys. | EXPOSED |
| `adapter_flat_view` | function | `def adapter_flat_view() -> dict[str, Any]` | Return the flattened ``adapter_<id>_<field>`` credentials. | EXPOSED |
| `load_config` | function | `def load_config() -> dict[str, Any]` | Load the whole configuration as one flat dict. | EXPOSED |
| `save_config` | function | `def save_config(data: dict[str, Any]) -> None` | Split *data* by responsibility and write every group file. | EXPOSED |
| `save_group` | function | `def save_group(group: str, data: dict[str, Any]) -> None` | Write a single group, replacing its file contents. | EXPOSED |
| `load_group` | function | `def load_group(group: str) -> dict[str, Any]` | Read a single group file, returning ``{}`` when absent or empty. | EXPOSED |
| `migrate_legacy` | function | `def migrate_legacy(force: bool=False) -> dict[str, Any]` | Split the pre-split config files into the new layout. | EXPOSED |
| `set_plugin_config` | function | `def set_plugin_config(key: str, value: Any) -> None` | Write one plugin setting in the canonical ``plugin_config`` group. | EXPOSED |
| `delete_plugin_config` | function | `def delete_plugin_config(key: str) -> bool` | Remove one ``plugin_config/<plugin>/<field>`` entry; returns whether it existed. | EXPOSED |

> `save_config` **merges** the _independent groups_ (`plugin_config`, `hooks`) instead of
> rewriting them: `EncreConfig.to_dict()` carries no keys for those groups, so a plain config
> save used to erase every plugin setting and every user hook. A save that carries no keys for
> an independent group leaves its file untouched and merges keys when present.
> `set_plugin_config` is the canonical single-key writer for plugin settings
> (namespace `plugin_config/<plugin>/<field>`, shared with
> `PluginContext.plugin_config_set`); `save_group` remains the whole-group writer.

## Internal-only symbols

Do not import these across components: `_SCHEMA_KEY`, `_SCHEMA_VERSION`, `_INDEPENDENT_GROUPS`, `_LEGACY_CONFIG_PARTS`, `_LEGACY_SETTINGS_NAME`, `_MODEL_FIELDS`, `_AGENT_FIELDS`, `_ADAPTER_PREFIX`, `_BORROWED_KEYS`, `_read_encrypted_json`, `_write_encrypted_json`, `_coerce_ui`, `_read_groups`, `_overlay_owned`, `_rename_aside`

## Module constants

| Name | Value |
|---|---|
| `CONFIG_DIR_NAME` | `'config'` |
| `_SCHEMA_KEY` | `'_encre_config_schema'` |
| `_SCHEMA_VERSION` | `2` |
| `_LEGACY_CONFIG_PARTS` | `('model', 'config.toml')` |
| `_LEGACY_SETTINGS_NAME` | `'settings.json'` |
| `_MODEL_FIELDS` | `frozenset({'providers', 'models', 'active_model_index', 'model', 'api_key', 'base_url', 'max_tokens', 'backend_type', 'b…` |
| `_AGENT_FIELDS` | `frozenset({'agents', 'active_agent_index', 'sub_agents', 'system_prompt', 'default_specialty', 'enabled_skills', 'curren…` |
| `UI_SETTING_KEYS` | `frozenset({'shortcut_send_mode', 'language', 'language_preference', 'sub_agent_language_preference', 'account_display_name', …` |
| `PANEL_SETTING_KEYS` | `UI_SETTING_KEYS \| frozenset({'fetch_domain_policy'})` — every process-global key the settings panel renders; the backend ships exactly this set to the desktop as the `ui_settings` bag of `config_data` / `config_patch` |
| `_INDEPENDENT_GROUPS` | `frozenset({'plugin_config', 'hooks'})` — groups owned by a dedicated store; `save_config` merges into them instead of rewriting |

`UI_SETTING_KEYS` also includes the time-display preferences `timezone`,
`date_format`, and `time_format` (all `str` per their `EncreConfig` defaults),
so they persist in the encrypted `config/ui.json` overlay and ride the
`ui_settings` bag of `config_data` / `config_patch`. `device_permissions` is a
`dict` field on `EncreConfig`; `load_settings_file` migrates a legacy
`device_context_providers` list into that map and removes the old key.
`UI_SETTING_KEYS` also owns the SSH settings (`ssh_default_user`,
`ssh_default_port`, `ssh_connect_timeout`, `ssh_command_timeout`,
`ssh_transfer_timeout`, `ssh_host_key_policy`, `ssh_known_hosts_path`,
`ssh_default_key_path`, `ssh_hosts`); `encre.capabilities.ssh` reads them back
through `load_config()`, so settings-panel edits apply to every SSH tool call
without a restart. `ssh_hosts` is a `dict` field on `EncreConfig`.

The UI coercion types are no longer a hand-maintained table: `_ui_key_types()`
derives them from the `EncreConfig` field defaults (cached in
`_UI_KEY_TYPES_CACHE`) for every key in `UI_SETTING_KEYS`, so a new
settings-panel key added to the dataclass is coerced without a second table.

| `_ADAPTER_PREFIX` | `'adapter_'` |
| `_BORROWED_KEYS` | `frozenset({'permission_settings'})` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `config_dir` | `def config_dir(ensure: bool=True) -> Path` | Return the directory holding the split configuration files. | EXPOSED |
| `group_path` | `def group_path(group: str, ensure: bool=True) -> Path` | Return the file backing *group* (see :data:`GROUP_FILES`). | EXPOSED |
| `legacy_config_path` | `def legacy_config_path() -> Path` | Return the pre-split ``model/config.toml`` path (read-only use). | EXPOSED |
| `legacy_settings_path` | `def legacy_settings_path() -> Path` | Return the pre-split top-level ``settings.json`` path. | EXPOSED |
| `is_legacy_config_path` | `def is_legacy_config_path(path: str \| os.PathLike[str] \| None) -> bool` | True when *path* refers to the pre-split config file. | EXPOSED |
| `_read_encrypted_json` | `def _read_encrypted_json(path: Path) -> dict[str, Any] \| None` | Read and decode an encrypted JSON file, or ``None`` if unusable. | INTERNAL |
| `_write_encrypted_json` | `def _write_encrypted_json(path: Path, data: dict[str, Any]) -> None` | Encrypt *data* and replace *path* atomically. | INTERNAL |
| `_ui_key_types` | `def _ui_key_types() -> dict[str, type]` | Return the UI-setting coercion map derived from `EncreConfig` field defaults (cached in `_UI_KEY_TYPES_CACHE`). | INTERNAL |
| `_coerce_ui` | `def _coerce_ui(key: str, value: Any) -> Any` | Coerce a UI setting to its declared type when one is known. | INTERNAL |
| `group_of` | `def group_of(key: str) -> str` | Return the group that owns *key*. | PUBLIC |
| `_read_groups` | `def _read_groups() -> dict[str, dict[str, Any]]` | Read every group file, omitting the empty ones. | INTERNAL |
| `load_settings_file` | `def load_settings_file() -> dict[str, Any]` | Return the flat UI/overlay store (``config/ui.json``). | EXPOSED |
| `save_settings_file` | `def save_settings_file(settings: dict[str, Any]) -> None` | Merge *settings* into the flat UI/overlay store. | EXPOSED |
| `overlay_view` | `def overlay_view() -> dict[str, Any]` | Flat key/value view for the consumers of the old ``settings.json``. | EXPOSED |
| `_overlay_owned` | `def _overlay_owned(key: str) -> bool` | True when the flat overlay is allowed to *store* (not just surface) *key*. | INTERNAL |
| `save_overlay` | `def save_overlay(settings: dict[str, Any]) -> None` | Persist the flat overlay, ignoring borrowed keys. | EXPOSED |
| `adapter_flat_view` | `def adapter_flat_view() -> dict[str, Any]` | Return the flattened ``adapter_<id>_<field>`` credentials. | EXPOSED |
| `load_config` | `def load_config() -> dict[str, Any]` | Load the whole configuration as one flat dict. | EXPOSED |
| `save_config` | `def save_config(data: dict[str, Any]) -> None` | Split *data* by responsibility and write every group file. | EXPOSED |
| `save_group` | `def save_group(group: str, data: dict[str, Any]) -> None` | Write a single group, replacing its file contents. | EXPOSED |
| `load_group` | `def load_group(group: str) -> dict[str, Any]` | Read a single group file, returning ``{}`` when absent or empty. | EXPOSED |
| `set_plugin_config` | `def set_plugin_config(key: str, value: Any) -> None` | Write one plugin setting in the canonical ``plugin_config`` group. | EXPOSED |
| `_rename_aside` | `def _rename_aside(path: Path, stamp: str) -> str \| None` | Rename *path* to ``<name>.migrated-<stamp>``; return the new name. | INTERNAL |
| `migrate_legacy` | `def migrate_legacy(force: bool=False) -> dict[str, Any]` | Split the pre-split config files into the new layout. | EXPOSED |
