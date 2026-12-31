# `harness/encre/plugins/packaging.py`

**Purpose** — Unified install pipeline: convert anything into a standard EA Python plugin package.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 164 lines |
| Tag | — |
| `__all__` | KIND_CONTRIBUTES_KEY, InstallResult, PackageSpec, agent_spec, connector_spec, install_local_package, install_package, install_uploaded_package, package_name, plugins_root, remove_conflicting_installs, skill_spec, uninstall_package, write_package |
| Source | [packaging.py](../../../harness/encre/plugins/packaging.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PackageSpec` | class | `class PackageSpec` | A contribution converted into a standard EA Python plugin package. | PUBLIC |
| `InstallResult` | class | `class InstallResult` | Outcome of :func:`install_package` (ok, plugin name, package dir, reason). | PUBLIC |
| `package_name` | function | `def package_name(kind: str, name: str, *, connector_kind: str='') -> str` | Return the canonical plugin identity for a converted contribution. | PUBLIC |
| `skill_spec` | function | `def skill_spec(name: str, description: str, body: str, *, source: str='user') -> PackageSpec` | Convert a skill (SKILL.md text) into a standard package spec. | PUBLIC |
| `connector_spec` | function | `def connector_spec(kind: ConnectorKind \| str, name: str, payload: dict[str, Any] \| None=None, *, source: str='user') -> PackageSpec` | Convert an IM/MCP connector payload into a unified connector package spec (`kind='connector'`, `connector_kind` selects `im`/`mcp`). | PUBLIC |
| `agent_spec` | function | `def agent_spec(definition: dict[str, Any], *, source: str='user') -> PackageSpec` | Convert a sub-agent definition into a standard package spec. | PUBLIC |
| `plugins_root` | function | `def plugins_root() -> Path` | The single plugin install root (shared with discovery). | PUBLIC |
| `write_package` | function | `def write_package(spec: PackageSpec, root: Path \| None=None) -> Path` | Materialise *spec* as a standard EA Python package directory; returns the directory. | PUBLIC |
| `install_package` | function | `def install_package(registry: Any, spec: PackageSpec, *, root: Path \| None=None) -> InstallResult` | Write *spec* and run it through the registry's single install path. | PUBLIC |
| `install_local_package` | function | `def install_local_package(registry: Any, source: str \| Path, *, root: Path \| None=None) -> InstallResult` | Install an authored local standard EA package directory. | PUBLIC |
| `uninstall_package` | function | `def uninstall_package(registry: Any, plugin_name: str, *, root: Path \| None=None) -> bool` | Remove a plugin's ledger record, runtime registration and package directory. | PUBLIC |
| `install_uploaded_package` | function | `def install_uploaded_package(registry: Any, data_b64: str, filename: str='') -> InstallResult` | Install an uploaded wheel or standard EA Python package zip through the canonical install finalization. | PUBLIC |

## Internal-only symbols

Do not import these across components: none

## Module constants

| Name | Value |
|---|---|
| `KIND_CONTRIBUTES_KEY` | `{'skill': 'skills', 'rule': 'rules', 'connector': 'connectors', 'agent': 'agents'}` |
| `KIND_PROVIDES_FIELD` | `{'skill': 'provides_skills', 'rule': 'provides_rules', 'connector': 'provides_connectors', 'agent': 'provides_agent'}` |
| `_KIND_ICONS` | `{'skill': 'sparkles', 'rule': 'list-checks', 'connector': 'plug', 'agent': 'bot'}` |
| `_SAFE_RE` | `re.compile('[^\\w.-]+', re.UNICODE)` |
| `_SIG_FILENAME` | `'encre-plugin.sig'` |
| `_MAX_ZIP_BYTES` | `32 * 1024 * 1024` |
| `_MAX_UNPACKED_BYTES` | `128 * 1024 * 1024` |
| `_EA_PKG_PREFIXES` | `PLUGIN_PACKAGE_PREFIXES` (`('ea-skill-', 'ea-connector-', 'ea-tool-', 'ea-plugin-')`) |

## Classes

### `PackageSpec`

Visibility: **PUBLIC** · A contribution converted into a standard EA Python plugin package.

| Field | Type | Default |
|---|---|---|
| `kind` | `str` | `` |
| `name` | `str` | `` |
| `description` | `str` | `''` |
| `connector_kind` | `str` | `''` |
| `entries` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `files` | `dict[str, str]` | `field(default_factory=dict)` |
| `source_dir` | `Path \| None` | `None` |
| `ident` | `str` | `''` |
| `display_name` | `str` | `''` |
| `author` | `str` | `'user'` |
| `source` | `str` | `'user'` |
| `provides` | `dict[str, Any]` | `field(default_factory=dict)` |
| `root_payload` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `plugin_name` | `@property def plugin_name() -> str` | ``ident`` when set, otherwise the canonical prefix + optional subtype/kind + sanitised name (`connector` requires `connector_kind` `im`/`mcp`). | PUBLIC |

### `InstallResult`

Visibility: **PUBLIC** · Outcome of :func:`install_package`.

| Field | Type | Default |
|---|---|---|
| `ok` | `bool` | `` |
| `plugin_name` | `str` | `` |
| `pkg_dir` | `str` | `''` |
| `reason` | `str` | `''` |
| `version` | `str` | `''` |
| `sha256` | `str` | `''` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `package_name` | `def package_name(kind: str, name: str, *, connector_kind: str='') -> str` | Lowercase the name, collapse everything outside ``\w``/``.``/``-`` to ``-`` (Unicode-aware), trim to 64 chars, fall back to ``item``, then prefix the canonical plugin kind (`ea-connector-<subtype>-` for connectors, `ea-connector-agent-` for sub-agents, `ea-skill-` for skills, `ea-plugin-rule-` for rules). | PUBLIC |
| `skill_spec` | `def skill_spec(name: str, description: str, body: str, *, source: str='user') -> PackageSpec` | Convert a skill (SKILL.md text) into a standard package spec (normalised YAML frontmatter). | PUBLIC |
| `connector_spec` | `def connector_spec(kind: ConnectorKind \| str, name: str, payload: dict[str, Any] \| None=None, *, source: str='user') -> PackageSpec` | Convert one IM/MCP connector payload into a unified `kind='connector'` package spec; validates MCP config (including rejecting internal Exa) and IM platform name. | PUBLIC |
| `agent_spec` | `def agent_spec(definition: dict[str, Any], *, source: str='user') -> PackageSpec` | Convert a sub-agent definition into a package spec. | PUBLIC |
| `plugins_root` | `def plugins_root() -> Path` | The single plugin install root (shared with discovery). | PUBLIC |
| `write_package` | `def write_package(spec: PackageSpec, root: Path \| None=None) -> Path` | Replace the target package: drop its integrity baseline, write ``pyproject.toml``, ``<module>/__init__.py``, ``<module>/plugin.py`` and the static payload (skill payload under ``<module>/skills/<name>/``). | PUBLIC |
| `install_package` | `def install_package(registry: Any, spec: PackageSpec, *, root: Path \| None=None) -> InstallResult` | Unregister a same-name plugin, write, discover, record the ledger entry and confirm activation; any failure rolls the entry and directory back. | PUBLIC |
| `install_local_package` | `def install_local_package(registry: Any, source: str \| Path, *, root: Path \| None=None) -> InstallResult` | Validate an authored local package directory, stage-copy it into the plugin root, discover, record the ledger entry and confirm activation; failure rolls back the staged/target directory and registration. | PUBLIC |
| `uninstall_package` | `def uninstall_package(registry: Any, plugin_name: str, *, root: Path \| None=None) -> bool` | Drop the ledger entry, unregister (deactivating), then delete the package directory if it resolves inside the plugin root. | PUBLIC |
| `install_uploaded_package` | `def install_uploaded_package(registry: Any, data_b64: str, filename: str='') -> InstallResult` | Accept a ``.whl``, a standard EA Python package zip, a plain ``SKILL.md`` zip or a legacy ``encre-plugin.json`` zip (the latter two converted into generated standard packages); lands the package and runs `_finalize_install` (discovers only that package, writes ledger, confirms activation). | PUBLIC |

## Archive conversion notes

- Zip extraction strips a single top-level directory, ignores OS metadata
  (`__MACOSX`, `.DS_Store`, `Thumbs.db`) and is zip-slip guarded.
- Standard package zips keep their layout (`<name>/pyproject.toml` + `ea_*`
  module); their `[tool.ea]` tier is forced to `user` so uploads never
  auto-activate.
- Plain skill zips (`SKILL.md` + assets) go through `skill_spec` + `write_package`,
  producing `ea-skill-<name>` with payload under `<module>/skills/<name>/`.
- Legacy `encre-plugin.json` zips are converted from `contributes.skills` /
  `contributes.connectors` (`im`/`mcp` descriptors) / `contributes.agents` into one generated standard package (multi-contribution
  packages use `PackageSpec.provides` + `root_payload`); archives shipping
  `plugin.py`/`pyproject.toml` are rejected.

## Generated package contract

- Directory: ``<plugins_root>/<canonical plugin name>`` (canonical prefixes:
  ``ea-skill-``, ``ea-connector-``, ``ea-tool-``, ``ea-plugin-``) with ``pyproject.toml``
  (``[project]`` + ``[project.entry-points."ea.plugins"] <module> = "<module>.plugin:create_plugin"``
  + ``[tool.ea]``) and an importable ``ea_*`` module.
- ``<module>/plugin.py`` defines an ``EncrePlugin`` subclass whose ``PluginManifest`` declares
  ``provides_skills`` / ``provides_connectors`` / ``provides_agent``, ``transport="local"`` and
  ``allow_local=False``, plus ``create_plugin()``. Connector packages declare
  ``permissions=["connectors:register"]`` and tags ``connector`` + subtype + ``generated``.
- Skill payloads land at ``<module>/skills/<safe>/SKILL.md`` so the EA package scanner and the
  agent's plugin loader pick them up; connector/agent entries live in the manifest itself.

## Phase 6.1 additions

- `uninstall_package()` refuses built-in plugins via `manifest_is_builtin` (no registry removal, no directory deletion).

## Plugin-only contributions (sync)

- Rule kind maps to `contributes.rules` / `provides_rules`; icon `list-checks`; packaged as a core plugin with prefix `ea-plugin-rule-`.
