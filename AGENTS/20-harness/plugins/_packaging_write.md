# `harness/encre/plugins/_packaging_write.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 604 lines |
| Tag | — |
| `__all__` | — |
| Source | [_packaging_write.py](../../../harness/encre/plugins/_packaging_write.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `InstallResult` | class | `class InstallResult` |  | PUBLIC |
| `plugins_root` | function | `def plugins_root() -> Path` | The single plugin install root (shared with discovery). | PUBLIC |
| `write_package` | function | `def write_package(spec: PackageSpec, root: Path \| None=None) -> Path` | Materialise *spec* as a standard EA Python package; returns the directory. | PUBLIC |
| `install_package` | function | `def install_package(registry: Any, spec: PackageSpec, *, root: Path \| None=None) -> InstallResult` | Write *spec* and run it through the registry's single install path. | PUBLIC |
| `install_local_package` | function | `def install_local_package(registry: Any, source: str \| Path, *, root: Path \| None=None) -> InstallResult` | Install an authored local standard EA package directory. | PUBLIC |
| `uninstall_package` | function | `def uninstall_package(registry: Any, plugin_name: str, *, root: Path \| None=None) -> bool` | Remove a plugin's ledger record, runtime registration and package directory. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_copy_source_tree`, `_local_package_meta`, `_copy_local_tree`, `_module_name`, `_write_relative`, `_toml_key`, `_toml_value`, `_provides_value`, `_manifest_permissions`, `_manifest_resources`, `_spawn_program`, `_manifest_tags`, `_provides_fields`, `_gen_plugin_py`, `_gen_pyproject_toml`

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
| `version` | `str` | `''` |
| `sha256` | `str` | `''` |

## Canonical install finalization

`_finalize_install(registry, *, plugin_name, version, pkg_dir, source, sha256="")` is the single post-write pipeline shared by `install_package`, `install_local_package`, and `_packaging_zip.install_uploaded_package`: it calls shared `_unregister_existing`, forgets the integrity baseline, installs the package's declared third-party dependencies via `encre.plugins.package_deps.install_package_dependencies(..., force=True)` (failure rejects the install), calls `registry.discover_package(pkg_dir)` (falling back to `discover_all` for test doubles), writes the ledger via `record_installed`, and confirms activation. Failure rolls the ledger/runtime registration back and returns `InstallResult(ok=False, ...)`; callers decide whether to delete the landed directory. `InstallResult` now carries `version` and `sha256`.

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `plugins_root` | `def plugins_root() -> Path` | The single plugin install root (shared with discovery). | PUBLIC |
| `write_package` | `def write_package(spec: PackageSpec, root: Path \| None=None) -> Path` | Materialise *spec* as a standard EA Python package; returns the directory. | PUBLIC |
| `install_package` | `def install_package(registry: Any, spec: PackageSpec, *, root: Path \| None=None) -> InstallResult` | Write *spec* and run it through the registry's single install path. | PUBLIC |
| `install_local_package` | `def install_local_package(registry: Any, source: str \| Path, *, root: Path \| None=None) -> InstallResult` | Install an authored local standard EA package directory. | PUBLIC |
| `uninstall_package` | `def uninstall_package(registry: Any, plugin_name: str, *, root: Path \| None=None) -> bool` | Remove a plugin's ledger record, runtime registration and package directory. | PUBLIC |
