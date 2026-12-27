# `harness/encre/pluginapi/triggers.py`

**Purpose** — Trigger SDK facade (explicit export map).

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 17 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 7 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [triggers.py](../../../harness/encre/pluginapi/triggers.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `Action` | `encre.triggers` |
| `NotifyPolicy` | `encre.triggers` |
| `Subscription` | `encre.triggers` |
| `SubscriptionRegistry` | `encre.triggers` |
| `TriggerSource` | `encre.triggers` |
| `get_shared_registry` | `encre.triggers` |
| `should_notify` | `encre.triggers` |

