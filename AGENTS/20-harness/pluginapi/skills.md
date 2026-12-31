# `harness/encre/pluginapi/skills.py`

**Purpose** — Skill plugin SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 33 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 1 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [skills.py](../../../harness/encre/pluginapi/skills.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `SkillPlugin` | `encre.skills.plugin` |

