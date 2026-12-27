# `harness/encre/pluginapi/git_policy.py`

**Purpose** — Shared Git workflow policy.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 460 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 9 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [git_policy.py](../../../harness/encre/pluginapi/git_policy.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `FORCE_FLAGS` | `encre.pluginapi.git_policy (defined here)` |
| `NEW_BRANCH_CMDS` | `encre.pluginapi.git_policy (defined here)` |
| `apply_branch_prefix` | `encre.pluginapi.git_policy (defined here)` |
| `argv_apply_branch_prefix` | `encre.pluginapi.git_policy (defined here)` |
| `argv_force_push_violation` | `encre.pluginapi.git_policy (defined here)` |
| `argv_has_force_flag` | `encre.pluginapi.git_policy (defined here)` |
| `coerce_bool` | `encre.pluginapi.git_policy (defined here)` |
| `force_push_violation` | `encre.pluginapi.git_policy (defined here)` |
| `read_git_settings` | `encre.pluginapi.git_policy (defined here)` |

