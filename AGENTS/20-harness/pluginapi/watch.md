# `harness/encre/pluginapi/watch.py`

**Purpose** — Watch-provider SDK facade (explicit export map over `encre.watch`).

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 37 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | sorted(`_EXPORTS`) |
| Source | [watch.py](../../../harness/encre/pluginapi/watch.py) |

## Exports

| Name | Defined in |
|---|---|
| `WatchObservation` | `encre.watch` |
| `WatchProvider` | `encre.watch` |
| `WatchTemplate` | `encre.watch` |
| `get_watch_provider_registry` | `encre.watch` |
| `get_watch_service` | `encre.watch` |
| `register_watch_service` | `encre.watch` |

Plugins normally register providers through `context.watch_providers.register(provider)`
(permission `watch:register`); the base classes are imported from `encre.pluginapi.watch`
(or top-level `encre.pluginapi`). Deactivation runs the recorded undo and removes the provider.
