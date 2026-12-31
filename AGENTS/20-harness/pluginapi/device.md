# `harness/encre/pluginapi/device.py`

**Purpose** — Device capability SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 55 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 23 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [device.py](../../../harness/encre/pluginapi/device.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `BatteryInfoProvider` | `encre.device.context.providers.battery` |
| `COMPUTER_ACTION_CATEGORIES` | `encre.device.permissions` |
| `DEVICE_ACTION_CATEGORIES` | `encre.device.permissions` |
| `DEVICE_PERMISSION_CATEGORIES` | `encre.device.permissions` |
| `DEVICE_PROVIDER_CATEGORIES` | `encre.device.permissions` |
| `DeviceProvider` | `encre.device.context.base` |
| `DisplayInfoProvider` | `encre.device.context.providers.display` |
| `GPUInfoProvider` | `encre.device.context.providers.gpu` |
| `HardwareInfoProvider` | `encre.device.context.providers.hardware` |
| `LocationInfoProvider` | `encre.device.context.providers.location` |
| `NetworkInfoProvider` | `encre.device.context.providers.network` |
| `PlatformInfoProvider` | `encre.device.context.providers.platform_` |
| `SensorInfoProvider` | `encre.device.context.providers.sensors` |
| `create_subprocess_run` | `encre.device.context.providers.gpu` |
| `device_denial_message` | `encre.device.permissions` |
| `device_permission_snapshot` | `encre.device.permissions` |
| `device_permissions_from_legacy` | `encre.device.permissions` |
| `device_provider_category` | `encre.device.permissions` |
| `device_tool_denial` | `encre.device.permissions` |
| `get_logger` | `encre.logging_config` |
| `is_device_permission_allowed` | `encre.device.permissions` |
| `is_device_provider_allowed` | `encre.device.permissions` |
| `normalize_device_permissions` | `encre.device.permissions` |

## Notes

Lazy facade over `encre.device.context.providers.*`, `encre.device.context.base`
and `encre.device.permissions`. Plugins can import provider classes, the
`DeviceProvider` base class and the permission helpers
(`is_device_permission_allowed`, `is_device_provider_allowed`,
`device_permission_snapshot`, category constants) through this module. Provider
collection is already guarded by `DeviceProvider.__init_subclass__`, so a
disabled category returns `None` even on direct instantiation.

## Exposed / public API

_No public top-level classes or functions._

## Internal-only symbols

Do not import these across components: `_EXPORTS`

