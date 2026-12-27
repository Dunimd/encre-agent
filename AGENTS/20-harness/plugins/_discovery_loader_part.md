# `harness/encre/plugins/_discovery_loader_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 548 lines |
| Tag | — |
| `__all__` | — |
| Source | [_discovery_loader_part.py](../../../harness/encre/plugins/_discovery_loader_part.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_PluginDiscoveryLoaderMixin`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.plugins')` |

## Classes

### `_PluginDiscoveryLoaderMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_guarded_ea_load` | `def _guarded_ea_load(pkg: Any, plugin_name: str) -> Any` | Explicit host-policy local opt-in load for a confirmed PENDING EA package. | INTERNAL |
| `_instantiate_ea_plugin` | `def _instantiate_ea_plugin(pkg: Any) -> Any` | Instantiate a trust- and digest-verified bundled EA plugin in the host. | INTERNAL |
| `_import_ea_plugin_code` | `@staticmethod def _import_ea_plugin_code(pkg: Any) -> Any` | Verify, import and instantiate an EA package under a guard policy. | INTERNAL |
| `_discover_directory` | `def _discover_directory(dir_path: str, source: PluginSource, *, skip_ea_packages: bool=False) -> None` | Scan a directory for plugin packages and single-file plugins. | INTERNAL |
| `_may_run_in_host` | `def _may_run_in_host(manifest: PluginManifest, source: PluginSource) -> bool` | True when plugin code from *source* may be imported in this process. | INTERNAL |
| `_register_process_shell` | `def _register_process_shell(manifest: PluginManifest, source: PluginSource, *, scan_target: str='') -> bool` | Register an out-of-process lazy shell without importing plugin code. | INTERNAL |
| `_apply_static_meta` | `@staticmethod def _apply_static_meta(manifest: PluginManifest, meta: dict[str, Any]) -> None` | Overlay AST-extracted literal metadata onto *manifest* (no code execution). | INTERNAL |
| `_load_plugin_from_dir` | `def _load_plugin_from_dir(path: Path, source: PluginSource) -> None` | Load a plugin from a directory (declarative-first, 9.1 dual track). | INTERNAL |
| `_load_packaged_plugin` | `def _load_packaged_plugin(path: Path, source: PluginSource) -> None` | Load an installed-style package directory (pyproject + module). | INTERNAL |
| `_merge_manifest` | `@staticmethod def _merge_manifest(target: PluginManifest, overrides: PluginManifest) -> None` | Fill empty fields of a code-built manifest from the JSON one. | INTERNAL |
| `_load_plugin_from_file` | `def _load_plugin_from_file(path: Path, source: PluginSource) -> None` | Load a single-file plugin module from ``path``. | INTERNAL |
| `_load_plugin_package` | `def _load_plugin_package(package_path: str, source: PluginSource) -> None` | Load a plugin package via its ``__init__.py`` (in-process only when trusted). | INTERNAL |
| `_enforce_sdk` | `def _enforce_sdk(path: str, source: PluginSource, plugin: str) -> None` | Refuse a plugin that bypasses the plugin SDK (static scan, never imports). | INTERNAL |
| `_load_module_from_file` | `def _load_module_from_file(filepath: str, name: str, source: PluginSource) -> None` | Load an arbitrary module file (process shell for untrusted code). | INTERNAL |
| `_extract_plugin` | `def _extract_plugin(module: Any, name: str, source: PluginSource) -> None` | Find a plugin inside a loaded module and register it. | INTERNAL |

## Flagship hardening (2026-12-27)

- Both package and single-file plugin load paths set `spec._initializing = False` after `exec_module` succeeds so manually loaded modules match CPython's post-load provenance marker.
- `_merge_manifest` fills empty `requires_bins`, `binaries`, `bootstrap`, `bin_probes`, `env` and `auth` from the JSON/static manifest when the code-built manifest left them blank.
