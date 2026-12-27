# `harness/encre/device/permissions.py`

**Purpose** — Application-wide device permission authority. Turns the persisted
master switch (`device_context_enabled`) and per-category map
(`device_permissions`) into enforcement decisions shared by providers, the
plugin API, the `device` / `computer` tools, the safety engine and the desktop
browser permission bridge.

| Field | Value |
|---|---|
| Package | `encre.device` |
| Source | [permissions.py](../../../harness/encre/device/permissions.py) |

## Categories

`system`, `hardware`, `gpu`, `display`, `network`, `location`, `sensors`,
`battery`, `input`.

Provider mapping: `platform_info`→`system`, `hardware_info`→`hardware`,
`gpu_info`→`gpu`, `display_info`→`display`, `network_info`→`network`,
`location_info`→`location`, `sensor_info`→`sensors`, `battery_info`→`battery`.
`input` has no provider and gates desktop input/clipboard automation.

## Exposed / public API

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `DEVICE_PERMISSION_CATEGORIES` | constant | `tuple[str, ...]` | Canonical category order used by the UI and snapshot |
| `DEVICE_PROVIDER_CATEGORIES` | constant | `dict[str, str]` | Provider class name to category |
| `DEVICE_ACTION_CATEGORIES` | constant | `dict[str, tuple[str, ...]]` | `device` tool action to required categories (all denied → deny) |
| `COMPUTER_ACTION_CATEGORIES` | constant | `dict[str, str]` | `computer` tool action to category |
| `normalize_device_permissions` | function | `def normalize_device_permissions(value: Any) -> dict[str, bool]` | Validate a dict/JSON object and fill omitted categories with `True`; raises `ValueError` for non-mapping input |
| `device_permissions_from_legacy` | function | `def device_permissions_from_legacy(providers: Any) -> dict[str, bool]` | Convert the retired provider whitelist to the category map |
| `device_permission_snapshot` | function | `def device_permission_snapshot(config: Any=None) -> dict[str, Any]` | Effective `{"enabled", "permissions"}` for a config or the persisted store |
| `is_device_permission_allowed` | function | `def is_device_permission_allowed(category: str, config: Any=None) -> bool` | Master switch AND category entry; accepts a provider name too |
| `device_provider_category` | function | `def device_provider_category(provider_name: str) -> str` | Category for a provider name, or `""` |
| `is_device_provider_allowed` | function | `def is_device_provider_allowed(provider_name: str, config: Any=None) -> bool` | Provider-level convenience over `is_device_permission_allowed` |
| `device_denial_message` | function | `def device_denial_message(category: str) -> str` | User/model-facing refusal text |
| `device_tool_denial` | function | `def device_tool_denial(tool_name: str, tool_input: dict[str, Any] \| None, config: Any=None) -> str` | Hard-floor denial for `device` / `computer` calls; empty string means allowed |

## Notes

`_live_settings` reads `config_store.load_settings_file()` when no config object
is supplied, so plugins and tools that have no session handle still follow the
persisted settings. `config_store.load_settings_file` migrates a legacy
`device_context_providers` whitelist into `device_permissions` and drops the old
key. The master switch always wins over a category value. `DeviceProvider`
subclasses wrap `collect` / `collect_async` through this module, and the safety
engine calls `device_tool_denial` before every mode-specific permission check.
`_ResourceApi` in `encre.plugins.context` additionally gates `info` (system),
`clipboard_read` / `clipboard_write` (input) and `screenshot` (display) through
`is_device_permission_allowed`. The `system` category also gates the
system-prompt environment details (`_environment_block`) and foreground-app
observation (`EnvironmentObserver`), so turning it off hides OS/version/arch
facts and app-rhythm directives instead of only refusing the `device` tool.
