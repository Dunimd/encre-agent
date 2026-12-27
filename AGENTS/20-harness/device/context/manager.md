# `harness/encre/device/context/manager.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.device.context` |
| Size | 163 lines |
| Tag | — |
| `__all__` | — |
| Source | [manager.py](../../../../harness/encre/device/context/manager.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DeviceContextManager` | class | `class DeviceContextManager` |  | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_DEFAULT_PROVIDERS` | `[PlatformInfoProvider(), HardwareInfoProvider(), GPUInfoProvider(), DisplayInfoProvider(), NetworkInfoProvider(), Locati…` |

## Classes

### `DeviceContextManager`

Visibility: **PUBLIC**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(config: EncreConfig) -> None` |  | PUBLIC |
| `_resolve_providers` | `def _resolve_providers() -> list[Any]` | Providers active under the LIVE device permission settings. | INTERNAL |
| `build_catalog` | `async def build_catalog() -> str` |  | PUBLIC |
| `get_detail` | `def get_detail(provider_name: str) -> dict[str, Any] \| None` |  | PUBLIC |
| `get_catalog` | `def get_catalog() -> str` |  | PUBLIC |
| `get_all_data` | `def get_all_data() -> dict[str, dict[str, Any] \| None]` |  | PUBLIC |
| `_collect_all` | `async def _collect_all() -> dict[str, dict[str, Any] \| None]` |  | INTERNAL |
| `refresh` | `def refresh() -> None` |  | PUBLIC |
