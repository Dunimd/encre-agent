# `harness/encre/device/context/providers/gpu.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `device.context.providers` |
| Size | 157 lines |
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
| `_wmi_video_controllers` | `def _wmi_video_controllers() -> list[dict[str, Any]]` | Query Win32_VideoController in a helper frame so COM proxies release before `CoUninitialize`. | INTERNAL |
| `_detect_gpus` | `def _detect_gpus() -> list[dict[str, Any]]` |  | INTERNAL |
