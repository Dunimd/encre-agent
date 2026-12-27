# `harness/encre/device/context/providers/display.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `device.context.providers` |
| Size | 189 lines |
| Tag | — |
| `__all__` | — |
| Source | [display.py](../../../../../harness/encre/device/context/providers/display.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DisplayInfoProvider` | class | `class DisplayInfoProvider` |  | PUBLIC |

## Classes

### `DisplayInfoProvider` (DeviceProvider)

Visibility: **PUBLIC**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `collect` | `def collect() -> dict[str, Any] \| None` |  | PUBLIC |
| `_detect_displays` | `def _detect_displays() -> list[dict[str, Any]]` |  | INTERNAL |
| `_windows_displays` | `def _windows_displays() -> list[dict[str, Any]]` |  | INTERNAL |
| `_macos_displays` | `def _macos_displays() -> list[dict[str, Any]]` |  | INTERNAL |
| `_linux_displays` | `def _linux_displays() -> list[dict[str, Any]]` |  | INTERNAL |
