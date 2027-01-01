# Plugins — SDK, CLI, Registry, Bundled Packages

## Plugin SDK (`sdk/`)

Standalone TypeScript package (own `package.json`, `tsconfig.json`, `build.mjs`) plus the
Python backend stub that plugins type-check against.

| File | Purpose |
|---|---|
| `sdk/src/contract.ts` | Frozen contract constants/types |
| `sdk/src/index.ts` | Public entry: merges control classes, modules, RPC names, slots |
| `sdk/src/validate.ts` | Package validator: `validatePluginHtml`, `validatePluginSource`, `validateContribution`, `formatDiagnostics`, `PluginDiagnostic` |
| `sdk/backend/pluginapi.pyi` | Type stub for the full `encre.pluginapi` surface (`EncrePlugin`, `PluginContext`, every facade) |
| `sdk/backend/BACKEND_SDK.md` | Backend plugin contract: lifecycle, manifest permissions, WS/UI action channel, HTTP routes, broadcast |
| `sdk/backend/examples/deep_plugin.py` | Runnable example using tools, commands, WS actions, HTTP routes, broadcast and lifecycle |
| `sdk/build.mjs` | Build script (also copies `sdk/backend/` into `dist/backend/`) |
| `sdk/README.md` | Consumer docs |

Exported from `sdk/src/index.ts`:

- Constants: `EA_UI_CLASS_MAP`, `EA_UI_MODULE_NAMES`, `EA_UI_RPC_NAMES`,
  `EA_UI_IFRAME_RPC_ALLOWLIST`, `PLUGIN_SLOTS`, `PLUGIN_CONTRIBUTION_KINDS`,
  `PLUGIN_SDK_VERSION`, `PLUGIN_UI_CONTRACT_VERSION`.
- Types: `EaUiClassAlias`, `EaUiModuleName`, `EaUiRpcName`, `PluginSlotId`,
  `PluginContributionKind`, `PluginLocationKind`, `SlotOptions`, `PluginWorkerHost`,
  `PluginIframeHost`, `PluginDomEvent`, `PluginUiDefinition`, `PluginSettingsRow`,
  `PluginContribution`, `PluginDiagnostic`, `DiagnosticSeverity`, `ValidateOptions`.
- Functions: `render`, `setSlot(slot, html, opts?)` (additive mount via
  `{mode:"append", anchor}`), `actions.send`, `callIframe`, `request(kind, action, payload?)`
  (Promise correlated by `request_id`), `defineActions` / `ActionClient`, `on(event, cb)`
  (returns unsubscribe), `call(name, ...args)`, `definePluginUi`, `validateContribution`,
  `workerHost`, `iframeHost`, `host`, `isWorkerRuntime`, `isIframeRuntime`.

Two supported plugin hosts: worker modules (`globalThis.Encre`) and iframe providers
(`window.encre`). The compiled SDK is embedded into the CLI at
`cli/ea_plugin_cli/sdk_dist/` (do not hand-edit those copies; rebuild via the CLI).

## Plugin market CLI (`cli/ea_plugin_cli/`)

Distribution `ea-plugin-cli` (`>=3.11`). Entry: `cli/ea_plugin_cli/__main__.py`
(frozen binary `encre-plugin` built by `build.py cli`).

| File | Purpose |
|---|---|
| `__main__.py` | Argument parsing + all commands |
| `rules.py` | Package policy: `ALLOWED_IMPORT_ROOTS`, `PACKAGE_PREFIX`, `RESERVED_PREFIXES`, `VENDOR_TIERS`, `build_catalog_entry`, `check_import_compliance_tree`, `find_ea_entrypoint`, `merge_catalog`, `validate_for_publish` |
| `sdk_dist/` | Embedded plugin SDK (`index.js`, `contract.json`, `backend/pluginapi.pyi`, examples); the stub mirrors the full public surface — every `PluginSource` member and every facade submodule (`tools`, `memory`, `plugin_manage` included) |
| `pyi_entry.py` | PyInstaller entry shim |

Commands:

| Command | Does |
|---|---|
| `init <name> [--kind ui\|backend\|full\|tool\|skill]` | Scaffold a complete package from the live `plugin_api` template; the prefix follows the four-kind mapping (`ui`/`backend`/`full` -> `ea-plugin-*` core, `tool` -> `ea-tool-*`, `skill` -> `ea-skill-*`) and any `ea-` prefix in `<name>` is stripped |
| `sdk [--out DIR]` | Materialise the plugin UI SDK package |
| `build [pkg_dir] [--sign]` | Frontend compile + import-policy check + signature check/sign + wheel/sdist + sha256 digests |
| `sign [pkg_dir] [--check]` | Ed25519 content-sign (`encre-plugin.sig`) or verify against trusted keys |
| `verify [pkg_dir]` | Isolated install + entry-point/manifest probe + real `PluginRegistry.activate()` runtime probe + signature/import/UI gates |
| `dev <pkg_dir>` | Install/local-link into `ENCRE_DATA_DIR/plugins` and update `installed.json` ledger |
| `status` / `enable` / `disable` / `uninstall` / `logs` | Real data-root lifecycle inspection and ledger/plugin management |
| `publish [pkg_dir]` | Signature/manifest/UI/import re-gates + PyPI upload + registry PR |
| `catalog regen\|check` | Rebuild / validate `catalog.json` |

Handoff artifact: `dist/ea-build-info.json` carries the catalog entry plus per-artifact
sha256/size so registry CI never re-hashes.

When frozen, the CLI is not a Python interpreter: it locates a real Python ≥3.11 on PATH
(`_host_python`) and installs missing `build`/`twine` helpers on first use.

## Plugin registry (`ea-cwh/`)

Distribution `ea-cwh`, calendar versioning (`0.20261001.5`). Offline data package read by
the desktop market UI — **no network fetch at render time**.

| Path | Purpose |
|---|---|
| `ea-cwh/ea_cwh/catalog.json` | Index document: `schema_version`, `generated_at`, `registry` (URL string), `plugins` (array) |
| `ea-cwh/ea_cwh/__init__.py` | `catalog()`, `plugins()`, `get(name)`, `by_pypi_package()`, `index_version()`, `validate_catalog()`, `catalog_path()`, `load_raw()` |
| `ea-cwh/catalog.d/` | Per-plugin catalog entry fragments (merged into `catalog.json`) |
| `ea-cwh/tools/regen_catalog.py` | Regeneration helper |
| `ea-cwh/.github/workflows/` | `publish-index.yml`, `validate-catalog.yml` |

Catalog entry fields (built by `build_catalog_entry`): `name`, `version`, `homepage`,
`tier` (`system-default` / `user` / vendor tier), `provides` (non-empty subset of
`tools`, `skills`, `backends`, `context`, `ui`, `connectors`, `memory`, `agents`; `connectors`
is a list of canonical `{"kind": "im"|"mcp", "name": ...}` descriptors), and `artifacts`
(`{filename: {sha256, size}}`). Top-level document also carries `schema_version`,
`generated_at`, `registry`, `plugins`.

## Plugin package contract (`core/ea_tools/`)

The package-name prefix decides the plugin kind (single source of truth:
`PluginKind` / `PLUGIN_KIND_PREFIXES` / `PLUGIN_PACKAGE_PREFIXES` in
`harness/encre/plugins/types.py`):

| Kind | Prefix | Meaning | Bundled count |
|---|---|---|---|
| `skill` | `ea-skill-*` | Pure skill package (SKILL.md and references only) | 58 |
| `connector` | `ea-connector-*` | IM gateway adapters, MCP servers and sub-agents | 24 |
| `tool` | `ea-tool-*` | Agent tools: tool functions, CLI + skill, skill bundles, UI helpers | 100 |
| `core` | `ea-plugin-*` | Core plugins applied to the agent base, product layer or desktop | 0 |

Total bundled packages: 182. Market shelves and packaging conversion use the same
mapping (unified `connector` contributions with `connector_kind` `im`/`mcp` package as
`ea-connector-<im|mcp>-*`, `agent` contributions as `ea-connector-agent-*`, `skill` as
`ea-skill-*`, `rule` as `ea-plugin-rule-*`).

```text
ea-<kind>-<name>/
├── pyproject.toml          # name = "ea-<kind>-<name>"; version = 0.5.1
│                           # [project.entry-points."ea.plugins"]
│                           # <name> = "ea_<kind>_<name>.plugin:create_plugin"
├── README.md
├── assets/icon.svg         # optional
├── encre-plugin.sig        # generated by `python build.py sign` (Ed25519 sidecar)
└── ea_<kind>_<name>/
    ├── __init__.py
    ├── plugin.py           # create_plugin() -> EncrePlugin (manifest carrier)
    ├── tool.py             # ea-tool-* only
    ├── adapter.py          # ea-connector-* only
    ├── bin/                # optional bundled CLI binaries (declared in manifest.binaries)
    ├── ui/                 # ea-plugin-* only (panel.html and/or src/index.ts)
    └── skills/<skill>/SKILL.md   # ea-skill-* and skill-carrying ea-tool-* packages
```

Manifest fields used by the loader/catalog: `name`, `version`, `tier`, `homepage`,
`provides_tools`, `provides_skills`, `provides_backends`, `provides_connectors`,
`provides_context`, `provides_ui`, `provides_memory`, `provides_agent`,
`provides_rules`, `requires_bins`, `binaries`, `bootstrap`, `bin_probes`, `env`, `auth`, plus `source`
(`PluginSource.BUNDLED` for shipped defaults). `provides_connectors` is the single
connector surface: each descriptor carries `kind` (`im`/`mcp`) and `name`, and both
subtypes require the unified `connectors:register` permission. Connector packages also
declare the engine `resources` they actually use (`network` for IM adapters plus
`network_listen` / `process_spawn` where applicable; generated MCP packages declare
`network` for URL servers or `process_spawn` for stdio commands). Connector authorization
previews and the plugin manager read the same plugin permission vocabulary and labels.

Environment provisioning: every standard EA package is self-contained, and its
third-party dependencies are installed automatically by the plugin system
(`encre.plugins.package_deps.install_package_dependencies`): Python
`[project].dependencies` / `requirements*.txt` via pip, Node/TypeScript
`package.json` via npm, and Rust `Cargo.toml` via cargo fetch. Explicit installs
run this pass before discovery/activation and reject the install on failure;
already-deployed packages self-heal on activation off the activation path.
`manifest.bootstrap` remains the general environment-initialisation step list
(CLI installation is one case via `requires_bins` + `binaries` + `when:
"bin_missing:<bin>"`; `when: "always"` steps run on activation even without
`requires_bins` so a package can prepare cloud/local environments).
`encre.plugins.bootstrap.ensure_plugin_requirements` runs off the activation
path; untrusted `tier="user"` packages never execute bootstrap commands.
`manifest.bin_probes` lets a developer override the CLI version probe with a
command string, argv list, or `{"command": ..., "pattern": "regex"}`. Skills
advertise the same requirement via frontmatter `metadata.requires.bins` /
`metadata.cliHelp`, parsed into `BundledSkillDefinition.requires_bins` /
`cli_help`.

Authentication: `manifest.auth` declares the login/credential contract (`kind`, `fields`,
`env`, `status`, `apply`, `logout`, or `connector` delegation). Encrypted copies live in
`plugin_config/<plugin>/auth`; `apply`/`logout` write/clear the CLI profile for trusted tiers,
`status` probes login state (masked in snapshots), and effective `environment` grants gate the
derived env vars injected into CLI processes. Wire frames: `plugin_auth_get` /
`plugin_auth_save` / `plugin_auth_clear`. See `AGENTS/20-harness/plugins/auth.md`.

Rules:

- Every package is standalone: own `pyproject.toml`, no cross-package imports.
- Signing is package-level, not manifest-level: `build.py sign` writes `encre-plugin.sig`
  (Ed25519 over the package digest) and records the public key in
  `harness/encre/plugins/trust/plugin_keys.json`; runtime verification lives in
  `harness/encre/plugins/signing.py`.
- SSH access goes through the sandbox-aware `encre.pluginapi.ssh` facade
  (`ssh_exec`, `ssh_script`, `ssh_ping`, `ssh_upload`, `ssh_download`,
  `ssh_ls`, `ssh_stat`, `ssh_mkdir`, `ssh_remove`, `ssh_rename`, `ssh_scan`,
  `ssh_settings`, `ssh_host_profiles`, `ssh_config_hosts`, `SSHError`);
  plugins must not import `asyncssh`, `paramiko`, or socket libraries directly.
- Only `encre.pluginapi` (frozen API) may be imported by plugins, with no
  exception: every plugin — including the nine built-ins under
  `harness/encre/builtin_plugins/` (file_read, file_write, file_edit, manage, memory,
  terminal, web_search, content_watch, plugin_api) — must use the SDK surface instead
  of reaching into harness/product internals or bypassing it through raw host/native
  calls. Anything installed or published goes through the SDK stub and the
  `encre.pluginapi` surface only.
- Bundled connectors are the IM adapters; `core/encre_agent/gateway/platforms/` holds only the
  base contract. The connector kind also covers MCP servers and sub-agent contributions
  (`provides_connectors` descriptors with subtype `im`/`mcp`, plus `provides_agent`).
- **Co-creators (共创者)**: `PluginManifest.author` is the first author and the default
  displayed author; `PluginManifest.co_authors` lists co-creators from the second author
  onwards. Packages built on an official platform/CLI name that platform as first author
  and the Encre team as second author (e.g. `ea-tool-github` declares
  `author="GitHub"`, `co_authors=["Dunimd Team <dunimd@outlook.com>"]`), declared in both
  `[project] authors` (first entry = first author, the rest = co-authors) and the manifest.
  The market detail shows the first author and lists co-creators after a "共创者 /
  Co-creators" label; snapshot contact, catalog entries and generated pyprojects carry the
  same `co_authors` list.
- `SkillPlugin.build_manifest` derives the default tag/description from the package prefix,
  so skill-carrying `ea-tool-*` packages advertise themselves as tools.
- `sdk_guard.is_bundled_skill_cli_script` treats helper scripts under `skills/` in both
  `ea-skill-*` and `ea-tool-*` bundled packages as trusted standalone CLI scripts.

## Workflow: add a plugin

```powershell
encre-plugin describe                 # live API + frontend contract + template kinds
encre-plugin init my-skill --kind skill --dir core/ea_tools
# or: init pomodoro --kind full      -> ea-plugin-pomodoro (working sidebar timer)
# implement core/ea_tools/ea-skill-my-skill/ea_skill_my_skill/plugin.py
encre-plugin build core/ea_tools/ea-skill-my-skill
encre-plugin verify core/ea_tools/ea-skill-my-skill
encre-plugin publish core/ea_tools/ea-skill-my-skill
encre-plugin catalog regen
```

The same generator is exposed to the agent as `plugin_api`:
`action="contract"` returns slots, `ea-ui-*` classes, RPC names, widget markup,
runtimes and install paths; `action="template"` (`kind` full/backend/ui/tool/skill)
returns every file to write; the scaffolded package prefix follows the canonical
four-kind mapping. `kind="full"` is a working 25/5 Pomodoro with a
sidebar iframe panel and needs no frontend build. For the no-shell path, write
the generated package directory under the session files directory (or
workspace) and call `manage(action="plugin_install", path="<package-dir>")`:
it copies the package into `<data_root>/plugins/<dist>/`, discovers and
auto-activates it in one call (no manual copy or separate activate/restart
step), then check the returned state / `plugin_list`. Loading or enabling a plugin makes it active; its tools are registered and
callable directly, with no model-facing activation gate. The default request
payload lists only the host built-in tools (bare definitions); plugin tools
are explored through `manage(action="discover")`, which never activates
anything. `plugin_activate` is the explicit activation path for a registered but inactive
plugin (for example a newly written local plugin whose activation was deferred);
it reports `already_active` for an active plugin and refuses disabled plugins. A plugin whose `enabled` preference is off is
deactivated and stays out of automatic activation across restarts; enabling it
activates it live and makes its tools, commands and panel available. `PluginState.PENDING` / `confirm_activation`
remain for third-party confirmation; `plugin_install(name=...)` without `path`
approves a pending package and activates it immediately. Discovery loads the
standard `pyproject.toml` + `<module>/plugin.py` layout and records
`manifest.pkg_dir` so `/plugin-assets/...` serves the panel. The
`plugin-development` builtin skill owns the end-to-end workflow and references
`reference/tools.md` and `reference/skills.md` for package authoring.
