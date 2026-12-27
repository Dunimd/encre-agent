# `harness/encre/device/context/base.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.device.context` |
| Size | 122 lines |
| Tag | — |
| `__all__` | — |
| Source | [base.py](../../../../harness/encre/device/context/base.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DeviceProvider` | class | `class DeviceProvider` | Base class for a single device-information collector. | PUBLIC |

## Classes

### `DeviceProvider` (ABC)

Visibility: **PUBLIC** · Base class for a single device-information collector.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `''` |
| `sensitive` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `collect` | `@abstractmethod def collect() -> dict[str, Any] \| None` | Collect this facet of device information. | PUBLIC |
| `collect_async` | `async def collect_async() -> dict[str, Any] \| None` | Async variant of :meth:`collect`. | PUBLIC |
| `permission_allowed` | `def permission_allowed() -> bool` | Return whether this provider's category is enabled app-wide. | PUBLIC |
| `ready` | `def ready() -> bool` | Return True if the provider's backend is available on this host. | PUBLIC |
