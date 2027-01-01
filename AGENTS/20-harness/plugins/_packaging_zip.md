# `harness/encre/plugins/_packaging_zip.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 628 lines |
| Tag | — |
| `__all__` | — |
| Source | [_packaging_zip.py](../../../harness/encre/plugins/_packaging_zip.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `remove_conflicting_installs` | function | `def remove_conflicting_installs(*, root: Path, canonical_name: str='', factory_target: str='', keep_dir: Path \| None=None, dir_names: tuple[str, ...] \| list[str]=()) -> list[Path]` | Remove other unpacked directories in *root* belonging to the same plugin. | PUBLIC |
| `install_uploaded_package` | function | `def install_uploaded_package(registry: Any, data_b64: str, filename: str='') -> InstallResult` | Decode, validate and install one uploaded plugin archive through the canonical `_finalize_install` pipeline; deletes the landed directory on failure. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_ea_names`, `_is_junk_zip_name`, `_clean_zip_names`, `_single_top_dir`, `_unpack_zip_into`, `_toml_scalar`, `_gen_wheel_pyproject`, `_staging_dir`, `_force_user_tier`, `_legacy_ident`, `_promote_staging`, `_canonical_ep_section`, `_install_wheel_package`, `_install_ea_package_zip`, `_install_skill_zip`, `_convert_legacy_zip`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.plugins.packaging')` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_ea_names` | `def _ea_names(safe: str) -> tuple[str, str]` | Normalize a package suffix into ``(project_name, module_name)``. | INTERNAL |
| `_is_junk_zip_name` | `def _is_junk_zip_name(name: str) -> bool` | True for OS metadata entries that are never part of a package. | INTERNAL |
| `_clean_zip_names` | `def _clean_zip_names(zf: zipfile.ZipFile) -> list[str]` | Return the archive's regular, non-junk member paths. | INTERNAL |
| `_single_top_dir` | `def _single_top_dir(names: list[str]) -> str \| None` | Return the archive's single top-level directory, if there is one. | INTERNAL |
| `_unpack_zip_into` | `def _unpack_zip_into(zf: zipfile.ZipFile, dest: Path, strip_top: bool) -> None` | Extract every regular file of *zf* into *dest* (zip-slip guarded). | INTERNAL |
| `_toml_scalar` | `def _toml_scalar(value: Any) -> str` | Escape *value* as a TOML basic string. | INTERNAL |
| `_gen_wheel_pyproject` | `def _gen_wheel_pyproject(project: str, factory_target: str, version: str, entry_key: str \| None=None, dependencies: list[str] \| None=None) -> str` | Render the ``pyproject.toml`` beside an unpacked wheel, preserving wheel `Requires-Dist` dependencies. | INTERNAL |
| `_staging_dir` | `def _staging_dir(name: str) -> Path` | Return a fresh staging directory under the plugin root. | INTERNAL |
| `_force_user_tier` | `def _force_user_tier(text: str) -> str` | Ensure an uploaded package's pyproject declares ``tier = "user"``. | INTERNAL |
| `_legacy_ident` | `def _legacy_ident(name: str) -> str` | Derive a valid standard EA plugin identity for a converted package. | INTERNAL |
| `_promote_staging` | `def _promote_staging(staging: Path, target: Path) -> Path` | Atomically move a finished staging tree onto *target* (replacing it). | INTERNAL |
| `_canonical_ep_section` | `def _canonical_ep_section(cp: Any) -> str \| None` | Pick canonical ``ea.plugins`` or legacy ``encre.plugins`` section (exactly 1 key). | INTERNAL |
| `remove_conflicting_installs` | `def remove_conflicting_installs(*, root: Path, canonical_name: str='', factory_target: str='', keep_dir: Path \| None=None, dir_names: tuple[str, ...] \| list[str]=()) -> list[Path]` | Remove other unpacked directories in *root* belonging to the same plugin. | PUBLIC |
| `_install_wheel_package` | `def _install_wheel_package(zf: zipfile.ZipFile, filename: str) -> tuple[Path, str, str]` | Install a standard plugin wheel by unpacking it as an EA package. | INTERNAL |
| `_install_ea_package_zip` | `def _install_ea_package_zip(zf: zipfile.ZipFile) -> tuple[Path, str, str]` | Install a zip that already IS a standard EA Python package. | INTERNAL |
| `_install_skill_zip` | `def _install_skill_zip(zf: zipfile.ZipFile, filename: str) -> tuple[Path, str, str]` | Convert a plain skill zip (``SKILL.md`` + assets) into a standard package. | INTERNAL |
| `_convert_legacy_zip` | `def _convert_legacy_zip(zf: zipfile.ZipFile, filename: str) -> tuple[Path, str, str]` | Convert a legacy declarative ``encre-plugin.json`` zip into a standard package; parses `contributes.connectors` descriptors (im/mcp) into a unified connector `PackageSpec`. | INTERNAL |
| `install_uploaded_package` | `def install_uploaded_package(registry: Any, data_b64: str, filename: str='') -> InstallResult` | Decode, validate and install one uploaded plugin archive; delegates registration/ledger/confirmation to `_finalize_install`. | PUBLIC |
