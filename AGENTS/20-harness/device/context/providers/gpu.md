# `harness/encre/device/context/providers/gpu.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `device.context.providers` |
| Size | 138 lines |
| Tag | — |
| `__all__` | — |
| Source | [gpu.py](../../../../../harness/encre/device/context/providers/gpu.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `GPUInfoProvider` | class | `class GPUInfoProvider` |  | PUBLIC |

## Classes

### `GPUInfoProvider` (DeviceProvider)

Visibility: **PUBLIC**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `collect` | `def collect() -> dict[str, Any] \| None` |  | PUBLIC |
| `_detect_gpus` | `def _detect_gpus() -> list[dict[str, Any]]` |  | INTERNAL |
