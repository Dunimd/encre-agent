# `harness/encre/pluginapi/plugin_manage.py`

**Purpose** — Plugin management and packaging SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 54 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 15 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [plugin_manage.py](../../../harness/encre/pluginapi/plugin_manage.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `InstallResult` | `encre.plugins.packaging` |
| `KIND_CONTRIBUTES_KEY` | `encre.plugins.packaging` |
| `PackageSpec` | `encre.plugins.packaging` |
| `agent_spec` | `encre.plugins.packaging` |
| `connector_spec` | `encre.plugins.packaging` |
| `get_shared_plugin_registry` | `encre.pluginapi.plugin_manage` |
| `install_local_package` | `encre.plugins.packaging` |
| `install_package` | `encre.plugins.packaging` |
| `install_uploaded_package` | `encre.plugins.packaging` |
| `package_name` | `encre.plugins.packaging` |
| `plugins_root` | `encre.plugins.packaging` |
| `run_plugin_operation` | `encre.plugins.guard` |
| `skill_spec` | `encre.plugins.packaging` |
| `uninstall_package` | `encre.plugins.packaging` |
| `write_package` | `encre.plugins.packaging` |

