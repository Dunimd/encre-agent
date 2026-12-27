# `harness/encre/device/context/providers/location.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `device.context.providers` |
| Size | 194 lines |
| Tag | — |
| `__all__` | — |
| Source | [location.py](../../../../../harness/encre/device/context/providers/location.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `LocationInfoProvider` | class | `class LocationInfoProvider` |  | PUBLIC |

## Classes

### `LocationInfoProvider` (DeviceProvider)

Visibility: **PUBLIC**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `collect` | `def collect() -> dict[str, Any] \| None` | Synchronous wrapper — runs the async collection on a fresh loop. | PUBLIC |
| `collect_async` | `async def collect_async() -> dict[str, Any] \| None` |  | PUBLIC |
| `_get_timezone` | `def _get_timezone() -> str` |  | INTERNAL |
| `_get_utc_offset` | `def _get_utc_offset() -> str` |  | INTERNAL |
| `_get_gps` | `async def _get_gps() -> dict[str, Any] \| None` | Fetch coordinates from the OS-native location service (non-blocking). | INTERNAL |
| `_get_gps_windows` | `async def _get_gps_windows() -> dict[str, Any] \| None` |  | INTERNAL |
| `_get_gps_macos` | `def _get_gps_macos() -> dict[str, Any] \| None` |  | INTERNAL |
| `_get_gps_linux` | `def _get_gps_linux() -> dict[str, Any] \| None` |  | INTERNAL |
