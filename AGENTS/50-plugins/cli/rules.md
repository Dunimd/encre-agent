# `cli/ea_plugin_cli/rules.py`

**Purpose** — Shared publish-time rules for the Encre Agent plugin central repository.

| Field | Value |
|---|---|
| Package | `cli.ea_plugin_cli` |
| Size | 617 lines |
| Tag | — |
| `__all__` | — |
| Source | [rules.py](../../../cli/ea_plugin_cli/rules.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `normalize_module` | function | `def normalize_module(name: str) -> str` | Turn a plugin name into a PEP 508-compatible importable module slug. | PUBLIC |
| `sha256_file` | function | `def sha256_file(path: Path, chunk: int=1 << 20) -> str` | Compute the hex sha256 digest of a distribution file, streamed in 1 MiB chunks. | PUBLIC |
| `read_pyproject` | function | `def read_pyproject(pkg_dir: Path) -> dict[str, Any]` | Parse ``pyproject.toml`` from a plugin source directory. | PUBLIC |
| `find_ea_entrypoint` | function | `def find_ea_entrypoint(py: dict[str, Any]) -> tuple[str, str] \| None` | Return the plugin's ``(ep_name, "module:factory")`` EA entry point. | PUBLIC |
| `validate_for_publish` | function | `def validate_for_publish(py: dict[str, Any], manifest: dict[str, Any], *, extra_entry_points: int=0, allowed_tiers: tuple[str, ...] \| None=None) -> list[str]` | Check a plugin package against the central-repository publishing policy (description, author, license and icon are all required for market display). | PUBLIC |
| `check_import_compliance` | function | `def check_import_compliance(source: str) -> list[str]` | Scan Python source for imports outside the sanctioned plugin surface. | PUBLIC |
| `check_import_compliance_tree` | function | `def check_import_compliance_tree(sources: dict[str, str]) -> dict[str, list[str]]` | Run :func:`check_import_compliance` over a batch of source files. | PUBLIC |
| `build_catalog_entry` | function | `def build_catalog_entry(manifest: dict[str, Any], *, pypi_package: str, artifacts: dict[str, dict[str, Any]], published_at: str) -> dict[str, Any]` | Assemble the ea-cwh catalog entry document for one published plugin. | PUBLIC |
| `merge_catalog` | function | `def merge_catalog(entries: list[dict[str, Any]], *, registry_url: str='https://pypi.org') -> dict[str, Any]` | Merge per-plugin entries into a full catalog document. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_is_allowed_import`, `_utc_now`

## Module constants

| Name | Value |
|---|---|
| `PACKAGE_PREFIX` | `'ea-plugin-'` |
| `RESERVED_PREFIXES` | `('ea-plugin-', 'ea-connector-', 'ea-tool-', 'ea-skill-')` |
| `CENTRAL_TIERS` | `{'user'}` |
| `VENDOR_TIERS` | `('user', 'system-default')` |
| `_ENTRY_TARGET_RE` | `re.compile('^[A-Za-z_][\\w.]*:[A-Za-z_]\\w*$')` |
| `ALLOWED_IMPORT_ROOTS` | `('encre.pluginapi',)` |
| `PERMISSION_TOKENS` | Frozen set of the 17 real surface tokens (`tools:register`, `skills:register`, `backends:register`, `loop:intercept`, `permissions:register`, `commands:register`, `sub_agents:register`, `templates:register`, `context:register`, `connectors:register`, `rules:register`, `ui:register`, `memory:register`, `ws:register`, `http:register`, `lifecycle:register`, `*`) |
| `RESOURCE_KEYS` | Frozen set of the 15 real resource keys (`network`, `network_listen`, `file_read`, `file_write`, `process_spawn`, `environment`, `clipboard`, `screen`, `memory_read`, `memory_write`, `session_read`, `llm_call`, `config_read`, `config_write`, `system_info`) |
| `FORBIDDEN_INTERNAL_PREFIXES` | `('encre.backends', 'encre.capabilities', 'encre.computer', 'encre.config', 'encre.dag', 'encre.device', 'encre.logging_config', 'encre.loop', 'encre.native_api', 'encre.notebook', 'encre.scheduler', 'encre.search', 'encre.session', 'encre.ssrf', 'encre.sub_agent', 'encre.team', 'encre.tools.base', 'encre.tools.runtime', 'encre.tools.tool_ui', 'encre.utils')` — host-internal prefix names used only to make import-violation errors self-explanatory |
| `_IMPORT_LINE_RE` | `re.compile('^(?:from\\s+([\\w.]+)\\s+import\\b\|import\\s+(.+?)\\s*$)')` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `normalize_module` | `def normalize_module(name: str) -> str` | Turn a plugin name into a PEP 508-compatible importable module slug. | PUBLIC |
| `sha256_file` | `def sha256_file(path: Path, chunk: int=1 << 20) -> str` | Compute the hex sha256 digest of a distribution file, streamed in 1 MiB chunks. | PUBLIC |
| `read_pyproject` | `def read_pyproject(pkg_dir: Path) -> dict[str, Any]` | Parse ``pyproject.toml`` from a plugin source directory. | PUBLIC |
| `find_ea_entrypoint` | `def find_ea_entrypoint(py: dict[str, Any]) -> tuple[str, str] \| None` | Return the plugin's ``(ep_name, "module:factory")`` EA entry point. | PUBLIC |
| `validate_for_publish` | `def validate_for_publish(py: dict[str, Any], manifest: dict[str, Any], *, extra_entry_points: int=0, allowed_tiers: tuple[str, ...] \| None=None) -> list[str]` | Check a plugin package against the central-repository publishing policy. Also rejects unknown `permissions` tokens (against `PERMISSION_TOKENS` plus the live runtime `SURFACE_PERMISSIONS`, accepting the `surface:*` wildcard) and unknown `resources` keys (against `RESOURCE_KEYS`), so a manifest can no longer ship a grant the engine will never honour. | PUBLIC |
| `_live_permission_tokens` | `def _live_permission_tokens() -> set[str]` | Surface tokens the installed runtime knows, so a newer engine never gets rejected; empty when the harness is not importable (the CLI also ships as a standalone binary). | INTERNAL |
| `_is_allowed_import` | `def _is_allowed_import(module: str) -> bool` | Return True when *module* resolves to a sanctioned plugin import root. | INTERNAL |
| `check_import_compliance` | `def check_import_compliance(source: str) -> list[str]` | Scan Python source for imports outside the sanctioned plugin surface. | PUBLIC |
| `check_import_compliance_tree` | `def check_import_compliance_tree(sources: dict[str, str]) -> dict[str, list[str]]` | Run :func:`check_import_compliance` over a batch of source files. | PUBLIC |
| `build_catalog_entry` | `def build_catalog_entry(manifest: dict[str, Any], *, pypi_package: str, artifacts: dict[str, dict[str, Any]], published_at: str) -> dict[str, Any]` | Assemble the ea-cwh catalog entry document for one published plugin; `provides.connectors` is emitted as canonical `{"kind": "im"|"mcp", "name": ...}` descriptors. | PUBLIC |
| `merge_catalog` | `def merge_catalog(entries: list[dict[str, Any]], *, registry_url: str='https://pypi.org') -> dict[str, Any]` | Merge per-plugin entries into a full catalog document. | PUBLIC |
| `_utc_now` | `def _utc_now() -> str` | Return the current UTC time as an ISO-8601 timestamp with second precision. | INTERNAL |
