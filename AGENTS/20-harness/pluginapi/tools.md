# `harness/encre/pluginapi/tools.py`

**Purpose** — Tool definition and policy SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 41 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 9 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [tools.py](../../../harness/encre/pluginapi/tools.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `EncreTool` | `encre.tools.base` |
| `PathGuardResult` | `encre.tools.path_guard` |
| `build_tool` | `encre.tools.base` |
| `dumps` | `encre.tools.base` |
| `get_progress_emitter` | `encre.tools.base` |
| `guard_tool_path` | `encre.tools.path_guard` |
| `resolve_write_target` | `encre.tools.path_guard` |
| `tool` | `encre.tools.base` |
| `validate_path` | `encre.tools.path_guard` |

