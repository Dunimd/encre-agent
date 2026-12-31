# `cli/ea_plugin_cli/__main__.py`

**Purpose** — encre-plugin — the Encre Agent plugin market unified CLI.

| Field | Value |
|---|---|
| Package | `cli.ea_plugin_cli` |
| Size | 1766 lines |
| Tag | CLI ENTRY |
| `__all__` | — |
| Source | [__main__.py](../../../cli/ea_plugin_cli/__main__.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `cmd_init` | function | `def cmd_init(args: argparse.Namespace) -> None` | Scaffold a complete package from the live `encre.pluginapi.template` map; `--kind` selects ui/backend/full/tool/skill and the package prefix. | PUBLIC |
| `cmd_sdk` | function | `def cmd_sdk(args: argparse.Namespace) -> None` | Materialise the plugin UI SDK for frontend development. | PUBLIC |
| `cmd_describe` | function | `def cmd_describe(args: argparse.Namespace) -> None` | Print the live plugin API surface as JSON via `encre.pluginapi.describe`. | PUBLIC |
| `cmd_build` | function | `def cmd_build(args: argparse.Namespace) -> None` | Build a single package: policy-check, produce wheel/sdist, write build-info JSON. | PUBLIC |
| `cmd_vendor` | function | `def cmd_vendor(args: argparse.Namespace) -> None` | Batch-build every official EA package into a registry-ready staging directory. | PUBLIC |
| `cmd_verify` | function | `def cmd_verify(args: argparse.Namespace) -> None` | Gates: manifest schema, UI references, wheel digest, wheel UI assets, plugin UI contract, import compliance, isolated install, entry-point probe. | PUBLIC |
| `cmd_publish` | function | `def cmd_publish(args: argparse.Namespace) -> None` | Build → validate → upload: re-runs the manifest, UI contract and import gates on the wheel before twine + registry PR. | PUBLIC |
| `cmd_catalog_regen` | function | `def cmd_catalog_regen(args: argparse.Namespace) -> None` | Merge all catalog.d/*.json entry files into a single catalog.json document. | PUBLIC |
| `cmd_catalog_check` | function | `def cmd_catalog_check(args: argparse.Namespace) -> None` | Validate a catalog.json file against the ea-cwh schema and exit non-zero on violation. | PUBLIC |
| `main` | function | `def main(argv: list[str] \| None=None) -> None` | Top-level CLI entry point: parse subcommands and dispatch to the matching handler. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_fail`, `_host_python`, `_ensure_pytools`, `_run`, `_read_pkg_readme`, `_pypi_releases`, `_read_skill_details`, `_load_manifest`, `_sdk_dir`, `_ui_contract`, `_esbuild_cmd`, `_validate_ui_contract`, `_validate_ui_text`, `_validate_manifest`, `_validate_declared_permissions`, `_scan_wheel_ui_contract`, `_require_import_compliance`, `_module_dir`, `_resolve_ui_asset`, `_build_frontend`, `_validate_ui_references`, `_ui_module_referenced`, `_verify_wheel_ui_assets`, `_build_one`, `_scan_wheel_imports`, `_registry_cache_dir`, `_resolve_registry`, `_registry_pr`, `_now`

## Module constants

| Name | Value |
|---|---|
| `BUILD_INFO` | `'ea-build-info.json'` |
| `_PROBE` | `'\nimport importlib, json, sys\nmodule_name, _, factory = sys.argv[1].partition(":")\nplugin = getattr(importlib.import_…` |
| `_README_MAX_BYTES` | `256 * 1024` |
| `UI_SOURCES` | `('ui/src/index.ts', 'ui/src/index.tsx', 'ui/src/index.js', 'ui/src/index.mjs')` |
| `UI_OUTPUT` | `'ui/plugin.js'` |
| `UI_INLINE_MAX` | `512 * 1024` |
| `_UI_ROW_TYPES` | `{'toggle', 'select', 'text', 'number', 'textarea', 'color', 'button'}` |
| `_PYPROJECT_TMPL` | `'[build-system]\nrequires = ["setuptools>=68", "wheel"]\nbuild-backend = "setuptools.build_meta"\n\n[project]\nname = "{…` |
| `_PLUGIN_PY` | `'"""{title} — Encre Agent plugin."""\n\nfrom __future__ import annotations\n\n# Import ONLY from the frozen plugin SDK: …` |
| `_PLUGIN_PY_BACKEND` | `'"""{title} — Encre Agent backend plugin (deep host integration)."""\n\nfrom __future__ import annotations\n\nfrom typin…` |
| `_README_TMPL` | `'# {dist}\n\nEncre Agent plugin `{name}`, built with `encre-plugin`.\n\n- `encre-plugin build` — policy check + wheel/sd…` |
| `_UI_ENTRY_TMPL` | `'import {{ definePluginUi }} from "../vendor/encre-plugin-ui-sdk/index.js";\n\n// Runs inside the host\'s sandboxed work…` |
| `_UI_README_TMPL` | `'# {title} UI\n\n`src/index.ts` is compiled by `encre-plugin build` into `../plugin.js`.\n\n- Import controls from `vend…` \|
| `REGISTRY_URL` | `'https://github.com/mf2023/ea-cwh.git'` |

`_PLUGIN_PY_BACKEND` scaffolds a plugin that registers `"plugin_ui_action"` (UI actions
answered with a `plugin_ui_result` frame), broadcasts via `context.broadcast.send(...)`,
logs through `context.logger`, and stores files under `context.data_dir`.

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_fail` | `def _fail(msg: str, code: int=1) -> None` | Print an error message to stderr and exit with the given code. | INTERNAL |
| `_host_python` | `def _host_python() -> str` | Resolve the Python interpreter the CLI shells out to for build/verify/publish. | INTERNAL |
| `_ensure_pytools` | `def _ensure_pytools(py: str, *mods: str) -> None` | Install missing PyPA helper modules into the host interpreter on first use. | INTERNAL |
| `_run` | `def _run(cmd: list[str], cwd: Path \| None=None, env: dict[str, str] \| None=None) -> subprocess.CompletedProcess[str]` | Execute a subprocess, capturing stdout/stderr without raising on failure. | INTERNAL |
| `_read_pkg_readme` | `def _read_pkg_readme(pkg_dir: Path) -> str` | Read the package root's README (any casing), size-capped. | INTERNAL |
| `_pypi_releases` | `def _pypi_releases(dist: str) -> list[dict[str, Any]]` | Pull the distribution's published version history from PyPI. | INTERNAL |
| `_read_skill_details` | `def _read_skill_details(pkg_dir: Path, module: str) -> list[dict[str, str]]` | Extract each bundled skill's front-matter name and description. | INTERNAL |
| `_load_manifest` | `def _load_manifest(pkg_dir: Path) -> dict[str, Any]` | Run the package's entry-point factory in a subprocess and return its manifest dict. | INTERNAL |
| `_sdk_dir` | `def _sdk_dir() -> Path` | Locate the embedded SDK distribution (source checkout or frozen exe). | INTERNAL |
| `_ui_contract` | `def _ui_contract() -> dict[str, Any]` |  | INTERNAL |
| `_esbuild_cmd` | `def _esbuild_cmd(pkg_dir: Path) -> list[str]` | Resolve an esbuild invocation without requiring a pinned install. | INTERNAL |
| `_validate_ui_contract` | `def _validate_ui_contract(source: Path, output: Path) -> dict[str, Any]` | Run `_validate_ui_text` over a plugin's frontend source and output. | INTERNAL |
| `_validate_ui_text` | `def _validate_ui_text(text: str) -> dict[str, Any]` | Shared plugin UI contract gate: `ea-ui-*` classes, RPC names, slot ids and mount anchors. | INTERNAL |
| `_validate_manifest` | `def _validate_manifest(manifest: dict[str, Any]) -> None` | Validate a probed manifest against the host's plugin contract (identity, non-empty icon, tier, activation, permission vocabulary). | INTERNAL |
| `_validate_declared_permissions` | `def _validate_declared_permissions(manifest: dict[str, Any]) -> None` | Check `resources` / `ui_permissions` / `danger_levels` against what `permission_set_plugin_*` understands. | INTERNAL |
| `_scan_wheel_ui_contract` | `def _scan_wheel_ui_contract(wheel: Path) -> None` | Run the UI contract gate over the compiled assets packed in the wheel. | INTERNAL |
| `_verify_wheel_digest` | `def _verify_wheel_digest(wheel: Path, pkg_dir: Path) -> None` | Fail when the wheel no longer matches the sha256 pinned in `dist/ea-build-info.json`. | INTERNAL |
| `_require_import_compliance` | `def _require_import_compliance(wheel: Path) -> None` | Fail when the wheel imports an `encre.*` module that is not public API. | INTERNAL |
| `_module_dir` | `def _module_dir(pkg_dir: Path) -> Path` | Locate the Python package directory that owns `ui/` assets. | INTERNAL |
| `_resolve_ui_asset` | `def _resolve_ui_asset(pkg_dir: Path, rel: str) -> Path \| None` | Resolve a manifest UI path against the module dir first, then project root. | INTERNAL |
| `_build_frontend` | `def _build_frontend(pkg_dir: Path) -> dict[str, Any] \| None` | Compile `ui/src/index.*` into the prebuilt `ui/plugin.js` asset. | INTERNAL |
| `_validate_ui_references` | `def _validate_ui_references(manifest: dict[str, Any], pkg_dir: Path) -> None` | Validate the manifest's declarative UI entries before packaging. | INTERNAL |
| `_ui_module_referenced` | `def _ui_module_referenced(manifest: dict[str, Any], rel: str) -> bool` |  | INTERNAL |
| `_verify_wheel_ui_assets` | `def _verify_wheel_ui_assets(wheel: Path, manifest: dict[str, Any]) -> None` | Ensure every file-backed UI reference is actually inside the wheel. | INTERNAL |
| `cmd_init` | `def cmd_init(args: argparse.Namespace) -> None` | Scaffold a complete package from the live `encre.pluginapi.template` map; `--kind` selects ui/backend/full/tool/skill and the package prefix. | PUBLIC |
| `cmd_sdk` | `def cmd_sdk(args: argparse.Namespace) -> None` | Materialise the plugin UI SDK for frontend development. | PUBLIC |
| `cmd_describe` | `def cmd_describe(args: argparse.Namespace) -> None` | Print the live plugin API surface as JSON via `encre.pluginapi.describe`. | PUBLIC |
| `_build_one` | `def _build_one(pkg_dir: Path, *, allowed_tiers: tuple[str, ...] \| None=None, no_isolation: bool=False) -> dict[str, Any]` | Validate policy, build the wheel/sdist, and return the catalog entry dict. | INTERNAL |
| `cmd_build` | `def cmd_build(args: argparse.Namespace) -> None` | Build a single package: policy-check, produce wheel/sdist, write build-info JSON. | PUBLIC |
| `cmd_vendor` | `def cmd_vendor(args: argparse.Namespace) -> None` | Batch-build every official EA package into a registry-ready staging directory. | PUBLIC |
| `_scan_wheel_imports` | `def _scan_wheel_imports(wheel: Path) -> dict[str, list[str]]` | Run the import-compliance scan over every ``.py`` file inside a built wheel. | INTERNAL |
| `cmd_verify` | `def cmd_verify(args: argparse.Namespace) -> None` | Gates: manifest schema, UI references, wheel digest, wheel UI assets, plugin UI contract, import compliance, isolated install, entry-point probe. | PUBLIC || `_registry_cache_dir` | `def _registry_cache_dir() -> Path` | Return the persistent home directory for the CLI-managed registry clone. | INTERNAL |
| `_resolve_registry` | `def _resolve_registry(args: argparse.Namespace) -> Path` | Resolve or create a local registry checkout for the PR operation. | INTERNAL |
| `cmd_publish` | `def cmd_publish(args: argparse.Namespace) -> None` | Upload the built wheel to PyPI and open a catalog PR against the registry. | PUBLIC |
| `_registry_pr` | `def _registry_pr(registry: Path, entry: dict[str, Any]) -> None` | Drop the catalog entry into the registry checkout and open a PR via gh CLI. | INTERNAL |
| `cmd_catalog_regen` | `def cmd_catalog_regen(args: argparse.Namespace) -> None` | Merge all catalog.d/*.json entry files into a single catalog.json document. | PUBLIC |
| `cmd_catalog_check` | `def cmd_catalog_check(args: argparse.Namespace) -> None` | Validate a catalog.json file against the ea-cwh schema and exit non-zero on violation. | PUBLIC |
| `_now` | `def _now() -> str` | Return the current UTC time as an ISO-8601 timestamp with second precision. | INTERNAL |
| `main` | `def main(argv: list[str] \| None=None) -> None` | Top-level CLI entry point: parse subcommands and dispatch to the matching handler. | PUBLIC |
