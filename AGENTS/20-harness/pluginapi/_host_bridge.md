# `harness/encre/pluginapi/_host_bridge.py`

**Purpose** — Private host-boundary bridge for harness-shipped builtin plugins.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 44 lines |
| Tag | — |
| `__all__` | 1 name (`host_scoped_call`) |
| Source | [_host_bridge.py](../../../harness/encre/pluginapi/_host_bridge.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `host_scoped_call` | function | `def host_scoped_call(operation: Callable[..., Any], *args: Any, **kwargs: Any) -> Any` | Run a builtin plugin's host-owned operation outside the active tool guard. | PRIVATE |

## Boundary

Only callers whose `__name__` starts with `encre.builtin_plugins.` are accepted; third-party plugins are rejected by `sdk_guard` because private `encre.pluginapi._*` modules are not public facade exports. The actual guard suspension runs in `encre.kernel.services.host_scoped_call`.
