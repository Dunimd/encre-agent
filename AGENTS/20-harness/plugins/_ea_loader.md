# `harness/encre/plugins/_ea_loader.py`

**Purpose** — Explicit, ``sys.path``-free loader for EA plugin packages.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 227 lines |
| Tag | — |
| `__all__` | — |
| Source | [_ea_loader.py](../../../harness/encre/plugins/_ea_loader.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `load_module_explicit` | function | `def load_module_explicit(pkg_dir: Path, module_name: str, *, fresh: bool=True) -> Any` | Load *module_name* explicitly from *pkg_dir* without touching ``sys.path``. | PUBLIC |
| `bundled_import_guard_kwargs` | function | `def bundled_import_guard_kwargs(pkg_dir: Path, plugin_name: str) -> dict[str, Any]` | Minimal write/network scope for loading byte-verified bundled packages. | PUBLIC |
| `untrusted_import_guard_kwargs` | function | `def untrusted_import_guard_kwargs(pkg: Any, pkg_dir: Path, plugin_name: str) -> dict[str, Any]` | Minimal guard scope for a confirmed untrusted EA package's local import. | PUBLIC |
| `load_ea_plugin_from_package` | function | `def load_ea_plugin_from_package(pkg: Any, *, verify_bundled: bool, factory: str='') -> Any` | Verify, import and instantiate an EA package factory under a guard policy. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_IMPORT_LOCK`, `_is_within_dir`, `_module_entry`, `_module_location`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.plugins.ea_loader')` |
| `_IMPORT_LOCK` | `threading.RLock()` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_is_within_dir` | `def _is_within_dir(file_path: str \| None, directory: Path) -> bool` |  | INTERNAL |
| `_module_entry` | `def _module_entry(pkg_dir: Path, top: str) -> tuple[Path, list[str] \| None]` | Resolve ``top`` strictly inside *pkg_dir* (never via ``sys.path``). | INTERNAL |
| `_module_location` | `def _module_location(mod: Any) -> str \| None` |  | INTERNAL |
| `load_module_explicit` | `def load_module_explicit(pkg_dir: Path, module_name: str, *, fresh: bool=True) -> Any` | Load *module_name* explicitly from *pkg_dir* without touching ``sys.path``. | PUBLIC |
| `bundled_import_guard_kwargs` | `def bundled_import_guard_kwargs(pkg_dir: Path, plugin_name: str) -> dict[str, Any]` | Minimal write/network scope for loading byte-verified bundled packages. | PUBLIC |
| `untrusted_import_guard_kwargs` | `def untrusted_import_guard_kwargs(pkg: Any, pkg_dir: Path, plugin_name: str) -> dict[str, Any]` | Minimal guard scope for a confirmed untrusted EA package's local import. | PUBLIC |
| `load_ea_plugin_from_package` | `def load_ea_plugin_from_package(pkg: Any, *, verify_bundled: bool, factory: str='') -> Any` | Verify, import and instantiate an EA package factory under a guard policy. | PUBLIC |

## Flagship hardening (2026-12-27)

- The EA loader now builds its spec with `importlib.util.spec_from_file_location` (real `SourceFileLoader` metadata) instead of a loader-less `ModuleSpec`, still executing the exact verified source bytes it read itself. After successful execution it sets `spec._initializing = False` to match CPython's import-completion marker so `encre.sandbox.guard._module_for_frame` attributes bundled packages (`ea_connector_*`) correctly.

## 2026-12-27 verified-module trust registration

After reading/compiling verified EA package source (and before executing module top-level code), `load_module_explicit` calls `encre.sandbox.guard._register_verified_module(module, code=code)` so the sealed module owns the exact code-object identities used for frame attribution. This complements the lazy CPython `spec._initializing = False` completion marker.
