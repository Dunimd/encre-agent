# `harness/encre/skills/builtin/plugin_dev/templates/plugin.py`

**Purpose** — Complete plugin skeleton: tool + slash command + UI action + sidebar panel.

| Field | Value |
|---|---|
| Package | `harness.encre.skills.builtin.plugin_dev.templates` |
| Size | 131 lines |
| Tag | — |
| `__all__` | — |
| Source | [plugin.py](../../../../../../harness/encre/skills/builtin/plugin_dev/templates/plugin.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `create_plugin` | function | `def create_plugin() -> _TimerPlugin` | Entry point named in pyproject.toml: must return the plugin instance. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_TimerTool`, `_TimerPlugin`

## Module constants

| Name | Value |
|---|---|
| `PLUGIN_NAME` | `'ea-plugin-<name>'` |

## Classes

### `_TimerTool`

Visibility: **INTERNAL** · A model-callable tool: name + description + input_schema + execute().

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(plugin: '_TimerPlugin') -> None` |  | INTERNAL |
| `execute` | `async def execute(**kwargs: Any) -> str` |  | PUBLIC |

### `_TimerPlugin` (EncrePlugin)

Visibility: **INTERNAL**

| Field | Type | Default |
|---|---|---|
| `_context` | `Any` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | INTERNAL |
| `get_tools` | `def get_tools() -> list` |  | PUBLIC |
| `on_activate` | `def on_activate(context: Any=None) -> None` |  | PUBLIC |
| `start` | `def start(minutes: int) -> dict[str, Any]` |  | PUBLIC |
| `status` | `def status() -> dict[str, Any]` |  | PUBLIC |
| `_on_command` | `async def _on_command(args: str, **_: Any) -> str` |  | INTERNAL |
| `_on_ui_action` | `async def _on_ui_action(action: str, payload: dict[str, Any]) -> dict[str, Any]` | UI -> backend. Reply with {"ok": True, "data": {...}}. | INTERNAL |
| `_set_state` | `def _set_state(timer: dict[str, Any]) -> None` |  | INTERNAL |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `create_plugin` | `def create_plugin() -> _TimerPlugin` | Entry point named in pyproject.toml: must return the plugin instance. | PUBLIC |
