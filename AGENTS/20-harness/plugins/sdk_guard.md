# `harness/encre/plugins/sdk_guard.py`

**Purpose** — Plugin SDK conformance: plugins use the SDK, never the internals.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 368 lines |
| Tag | — |
| `__all__` | FORBIDDEN_ATTRS, FORBIDDEN_CALLS, FORBIDDEN_FROM_OS, FORBIDDEN_MODULES, SDK_PACKAGE, PluginRejected, SdkViolation, enforce, is_bundled_skill_cli_script, register_internal_packages, scan_bundled_skill_scripts, scan_source, scan_tree, summarise |
| Source | [sdk_guard.py](../../../harness/encre/plugins/sdk_guard.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `scan_source` | function | `def scan_source(path: str \| os.PathLike[str], source: str \| None=None, *, strict: bool=True, standalone_script: bool=False) -> list[SdkViolation]` | Scan one Python source file for SDK-conformance violations. | PUBLIC |
| `scan_tree` | function | `def scan_tree(root: str \| os.PathLike[str], *, strict: bool=True, include_skills: bool=True) -> list[SdkViolation]` | Scan Python files under *root*, including ``/skills/`` scripts by default. | PUBLIC |
| `enforce` | function | `def enforce(path: str \| os.PathLike[str], *, strict: bool=True, plugin: str='') -> list[SdkViolation]` | Check a plugin before it is loaded. | PUBLIC |
| `summarise` | function | `def summarise(violations: Iterable[SdkViolation]) -> dict[str, int]` | Count violations per rule (used by the arch gate report). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_dedup`, `_iter_python_files`, `_is_shared_module_dir`, `_is_stdlib_dir`, `_enforce_file_scan` (`_Analyzer` lives in `_sdk_guard_analyzer.py`)

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger(__name__)` |

## Classes

### `_Analyzer` (ast.NodeVisitor)

Visibility: **INTERNAL** · Stateful AST walker tracking import aliases and scope-independent bindings.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(filename: str, *, strict: bool, standalone_script: bool=False) -> None` |  | INTERNAL |
| `add` | `def add(line: int, rule: str, detail: str) -> None` |  | PUBLIC |
| `visit_Import` | `def visit_Import(node: ast.Import) -> None` |  | PUBLIC |
| `visit_ImportFrom` | `def visit_ImportFrom(node: ast.ImportFrom) -> None` |  | PUBLIC |
| `visit_Assign` | `def visit_Assign(node: ast.Assign) -> None` |  | PUBLIC |
| `visit_AnnAssign` | `def visit_AnnAssign(node: ast.AnnAssign) -> None` |  | PUBLIC |
| `_is_module_reference` | `def _is_module_reference(node: ast.AST, resolved: str) -> bool` |  | INTERNAL |
| `_track_value_binding` | `def _track_value_binding(value: ast.AST, targets: list[ast.AST], lineno: int) -> None` |  | INTERNAL |
| `_bind_one_value` | `def _bind_one_value(value: ast.AST, target: ast.AST, lineno: int) -> None` |  | INTERNAL |
| `visit_Attribute` | `def visit_Attribute(node: ast.Attribute) -> None` |  | PUBLIC |
| `visit_Subscript` | `def visit_Subscript(node: ast.Subscript) -> None` |  | PUBLIC |
| `visit_Name` | `def visit_Name(node: ast.Name) -> None` |  | PUBLIC |
| `_check_facade_attribute` | `def _check_facade_attribute(node: ast.Attribute) -> None` |  | INTERNAL |
| `visit_Call` | `def visit_Call(node: ast.Call) -> None` |  | PUBLIC |
| `_check_dynamic_import` | `def _check_dynamic_import(node: ast.Call, label: str) -> None` |  | INTERNAL |
| `generic_visit` | `def generic_visit(node: ast.AST) -> None` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `scan_source` | `def scan_source(path: str \| os.PathLike[str], source: str \| None=None, *, strict: bool=True, standalone_script: bool=False) -> list[SdkViolation]` | Scan one Python source file for SDK-conformance violations. | PUBLIC |
| `scan_tree` | `def scan_tree(root: str \| os.PathLike[str], *, strict: bool=True, include_skills: bool=True) -> list[SdkViolation]` | Scan Python files under *root*, including ``/skills/`` scripts by default. | PUBLIC |
| `enforce` | `def enforce(path: str \| os.PathLike[str], *, strict: bool=True, plugin: str='') -> list[SdkViolation]` | Check a plugin before it is loaded. | PUBLIC |
| `summarise` | `def summarise(violations: Iterable[SdkViolation]) -> dict[str, int]` | Count violations per rule (used by the arch gate report). | PUBLIC |

## Core hardening (2026-12-27)

- Path-based `/skills/` exemptions are gone: third-party plugin trees under `skills/` are scanned with the full strict rules (`scan_tree(..., include_skills=True)` never flips to standalone; `enforce` has no directory special case). Bundled `ea-skill-*` / `ea-tool-*` CLI helpers use the explicit, narrowly-scoped `scan_bundled_skill_scripts` / `is_bundled_skill_cli_script` API only.
- Relative imports (`from . import subprocess`, `from .os import system`, relative internal packages) are handled by `_visit_relative_import_from` and report `raw-module` / `internal-import` under strict rules while still tracking aliases.
- The stateful AST visitor moved to `encre.plugins._sdk_guard_analyzer._Analyzer` (imported here); rule tables remain in `_sdk_guard_ast.py`. `is_bundled_skill_cli_script(path, root)` now requires an explicit bundle root instead of resolving a product checkout path.
- Internal package blocking is host-registered: the base guards `encre` implicitly and the product layer calls `register_internal_packages(("encre_agent",))` while loading, so the harness names no product package. `INTERNAL_PACKAGES` was removed.
