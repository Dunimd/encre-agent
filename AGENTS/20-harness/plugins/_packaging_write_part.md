# `harness/encre/plugins/_packaging_write_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 433 lines |
| Tag | — |
| `__all__` | — |
| Source | [_packaging_write_part.py](../../../harness/encre/plugins/_packaging_write_part.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `InstallResult` | class | `class InstallResult` |  | PUBLIC |
| `plugins_root` | function | `def plugins_root() -> Path` | The single plugin install root (shared with discovery). | PUBLIC |
| `write_package` | function | `def write_package(spec: PackageSpec, root: Path \| None=None) -> Path` | Materialise *spec* as a standard EA Python package; returns the directory. | PUBLIC |
| `install_package` | function | `def install_package(registry: Any, spec: PackageSpec, *, root: Path \| None=None) -> InstallResult` | Write *spec* and run it through the registry's single install path. | PUBLIC |
| `uninstall_package` | function | `def uninstall_package(registry: Any, plugin_name: str, *, root: Path \| None=None) -> bool` | Remove a plugin's ledger record, runtime registration and package directory. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_copy_source_tree`, `_module_name`, `_write_relative`, `_toml_key`, `_toml_value`, `_provides_value`, `_manifest_permissions`, `_manifest_resources`, `_spawn_program`, `_manifest_tags`, `_provides_fields`, `_gen_plugin_py`, `_gen_pyproject_toml`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.plugins.packaging')` |

## Classes

### `InstallResult`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `ok` | `bool` | ```` |
| `plugin_name` | `str` | ```` |
| `pkg_dir` | `str` | `''` |
| `reason` | `str` | `''` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `plugins_root` | `def plugins_root() -> Path` | The single plugin install root (shared with discovery). | PUBLIC |
| `write_package` | `def write_package(spec: PackageSpec, root: Path \| None=None) -> Path` | Materialise *spec* as a standard EA Python package; returns the directory. | PUBLIC |
| `install_package` | `def install_package(registry: Any, spec: PackageSpec, *, root: Path \| None=None) -> InstallResult` | Write *spec* and run it through the registry's single install path. | PUBLIC |
| `uninstall_package` | `def uninstall_package(registry: Any, plugin_name: str, *, root: Path \| None=None) -> bool` | Remove a plugin's ledger record, runtime registration and package directory. | PUBLIC |
