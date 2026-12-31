# `harness/encre/device/context/cache.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.device.context` |
| Size | 73 lines |
| Tag | — |
| `__all__` | — |
| Source | [cache.py](../../../../harness/encre/device/context/cache.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DeviceContextCache` | class | `class DeviceContextCache` |  | PUBLIC |

## Classes

### `DeviceContextCache`

Visibility: **PUBLIC**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(cache_path: str, ttl: int=86400) -> None` |  | PUBLIC |
| `load` | `def load() -> dict[str, dict[str, Any] \| None] \| None` |  | PUBLIC |
| `save` | `def save(data: dict[str, dict[str, Any] \| None]) -> None` |  | PUBLIC |
| `clear` | `def clear() -> None` |  | PUBLIC |
