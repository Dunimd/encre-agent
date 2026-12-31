# `harness/encre/plugins/ea_scan.py`

**Purpose** — Automatic discovery of bundled EA extension packages.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 720 lines |
| Tag | — |
| `__all__` | — |
| Source | [ea_scan.py](../../../harness/encre/plugins/ea_scan.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EaPackageInfo` | class | `class EaPackageInfo` | Metadata + resolution info for one discovered EA package. | PUBLIC |
| `set_bundled_source_provider` | function | `def set_bundled_source_provider(provider: Callable[[], Path \| None] \| None) -> None` | Register the host product's bundled-plugin locator (`None` clears it). | PUBLIC |
| `packaged_skills` | function | `def packaged_skills(pkg: EaPackageInfo) -> list[str]` | Skill names a package actually ships, read off its own files. | PUBLIC |
| `ea_tools_root` | function | `def ea_tools_root() -> Path` | Return the directory containing installed plugin packages. | PUBLIC |
| `bundled_deployed_names` | function | `def bundled_deployed_names() -> set[str]` | Names of the packages the current build deployed into the install dir. | PUBLIC |
| `iter_ea_packages` | function | `def iter_ea_packages() -> Iterator[EaPackageInfo]` | Yield one :class:`EaPackageInfo` per bundled EA package directory. | PUBLIC |
| `scan_ea_package` | function | `def scan_ea_package(pkg_dir: Path, *, bundled: set[str] \| None=None) -> EaPackageInfo \| None` | Scan one package directory through the same skip/parse/trust/tier rules as full discovery; `iter_ea_packages()` calls it per candidate directory and `discover_package()` calls it for single-package install discovery. | PUBLIC |
| `is_trusted_ea_package` | function | `def is_trusted_ea_package(pkg_dir: Path, tier: str, *, bundled: set[str] \| None=None) -> bool` | True only when *pkg_dir* is a host-verified bundled package of *tier*. | PUBLIC |

`iter_ea_packages()` never scans harness built-ins: directory/project names in
`encre.builtin_plugins.BUILTIN_PLUGIN_NAMES` are skipped before parsing, and
directories without a readable `pyproject.toml` (stale/empty leftovers) are
skipped quietly instead of being reported as degraded user packages.
It also skips the retired product-generated `ea-plugin-mcp-exa` package
(`_RETIRED_INTERNAL_PACKAGE_NAMES`) — Exa is called inside the built-in
`web_search` tool by `EncreSearchManager`, not shipped as a plugin.

## Internal-only symbols

Do not import these across components: `_EA_TOOLS_DIRNAME`, `_ENTRY_POINT_GROUP`, `_RETIRED_INTERNAL_PACKAGE_NAMES`, `_BUNDLED_STAMP_SCHEMA`, `_plugin_install_root`, `_bundled_source`, `_walk_files`, `_source_fingerprint`, `_DEPLOY_CHECKED`, `_safe_pkg_name`, `_deploy_one_package`, `_ensure_deployed`, `_parse_pyproject`, `_extract_tool_ea`, `_extract_tier`, `_derive_module_name`, `_module_entry_present`

## Module constants

| Name | Value |
|---|---|
| `TIER_MANDATORY` | `'mandatory'` |
| `TIER_SYSTEM_DEFAULT` | `'system-default'` |
| `TIER_USER` | `'user'` |
| `_EA_TOOLS_DIRNAME` | `'ea_tools'` |
| `_ENTRY_POINT_GROUP` | `'ea.plugins'` |
| `_RETIRED_INTERNAL_PACKAGE_NAMES` | `frozenset({'ea-plugin-mcp-exa'})` |
| `_BUNDLED_SOURCE_PROVIDER` | `None` |
| `_DEPLOY_CHECKED` | `False` |

## Classes

### `EaPackageInfo`

Visibility: **PUBLIC** · Metadata + resolution info for one discovered EA package.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `version` | `str` | `` |
| `description` | `str` | `` |
| `author` | `str` | `` |
| `co_authors` | `list[str]` | `field(default_factory=list)` |
| `tier` | `str` | `` |
| `module_name` | `str` | `` |
| `factory_target` | `str` | `` |
| `pkg_dir` | `Path` | `` |
| `skills_dir` | `Path \| None` | `` |
| `tool_ea` | `dict[str, Any]` | `field(default_factory=dict)` |

## Module constants

| Name | Value | Purpose |
|---|---|---|
| `_BUNDLED_STAMP_SCHEMA` | `"v2:"` | Prefix mixed into `.bundled.stamp`; bumping it forces one redeploy of existing installs when the deployment contract changes. |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `packaged_skills` | `def packaged_skills(pkg: EaPackageInfo) -> list[str]` | Skill names a package actually ships, read off its own files. | PUBLIC |
| `set_bundled_source_provider` | `def set_bundled_source_provider(provider: Callable[[], Path \| None] \| None) -> None` | Register the host's bundled-plugin locator (`None` clears it). | PUBLIC |
| `ea_tools_root` | `def ea_tools_root() -> Path` | Return the directory containing installed plugin packages. | PUBLIC |
| `bundled_deployed_names` | `def bundled_deployed_names() -> set[str]` | Names of the packages the current build deployed into the install dir. | PUBLIC |
| `iter_ea_packages` | `def iter_ea_packages() -> Iterator[EaPackageInfo]` | Yield one :class:`EaPackageInfo` per bundled EA package directory (reuses `scan_ea_package`). | PUBLIC |
| `scan_ea_package` | `def scan_ea_package(pkg_dir: Path, *, bundled: set[str] \| None=None) -> EaPackageInfo \| None` | Single-package scan entry shared by full directory walk and `discover_package`. | PUBLIC |

## Plugin-only contributions (sync)

- `packaged_skill_entries(pkg)` returns `{name, path}` for `<module>/skills/**` (dir `SKILL.md` and flat `*.md` except `MEMORY.md`); `packaged_rules(pkg)` does the same for `<module>/rules/*.md`.
- EA package scan prefixes come from `PLUGIN_PACKAGE_PREFIXES` (`ea-skill-`, `ea-connector-`, `ea-tool-`, `ea-plugin-`); the legacy `ea-rule-` prefix is gone.

## Module-level functions

| Function | Signature | Purpose |
|---|---|---|
| `packaged_rules` | `def packaged_rules(pkg: EaPackageInfo) -> list[dict[str, str]]` | Return ``{name, path}`` entries for rule documents shipped in ``rules/``. |

## Module-level functions

| Function | Signature | Purpose |
|---|---|---|
| `packaged_skill_entries` | `def packaged_skill_entries(pkg: EaPackageInfo) -> list[dict[str, str]]` | Return ``{name, path}`` entries for every skill document *pkg* ships. |
