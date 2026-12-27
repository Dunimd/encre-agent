# `harness/encre/device/context/providers/sensors.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `device.context.providers` |
| Size | 118 lines |
| Tag | — |
| `__all__` | — |
| Source | [sensors.py](../../../../../harness/encre/device/context/providers/sensors.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SensorInfoProvider` | class | `class SensorInfoProvider` |  | PUBLIC |

## Classes

### `SensorInfoProvider` (DeviceProvider)

Visibility: **PUBLIC**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `collect` | `def collect() -> dict[str, Any] \| None` |  | PUBLIC |
| `collect_async` | `async def collect_async() -> dict[str, Any] \| None` |  | PUBLIC |
| `_get_sensors` | `async def _get_sensors() -> dict[str, Any] \| None` |  | INTERNAL |
| `_get_windows_sensors` | `async def _get_windows_sensors() -> dict[str, Any] \| None` |  | INTERNAL |
