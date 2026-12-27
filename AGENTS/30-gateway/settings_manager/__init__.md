# `core/encre_agent/settings_manager/__init__.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.settings_manager` |
| Size | 178 lines |
| Tag | — |
| `__all__` | — |
| Source | [__init__.py](../../../core/encre_agent/settings_manager/__init__.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `load_settings` | function | `def load_settings() -> dict[str, Any]` | Return the flat settings view. | PUBLIC |
| `save_settings` | function | `def save_settings(settings: dict[str, Any]) -> None` | Persist the flat overlay, leaving borrowed keys to their owners. | PUBLIC |
| `is_general_setting` | function | `def is_general_setting(key: str) -> bool` | Return ``True`` when *key* is a general (overlay) setting. | PUBLIC |
| `load_custom_slash_commands` | function | `def load_custom_slash_commands() -> list[dict]` | Return the user-defined slash commands. | PUBLIC |
| `save_custom_slash_commands` | function | `def save_custom_slash_commands(commands: list[dict]) -> None` | Persist the user-defined slash commands. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_GENERAL_SETTINGS_KEYS` | `config_store.UI_SETTING_KEYS` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `load_settings` | `def load_settings() -> dict[str, Any]` | Return the flat settings view. | PUBLIC |
| `save_settings` | `def save_settings(settings: dict[str, Any]) -> None` | Persist the flat overlay, leaving borrowed keys to their owners. | PUBLIC |
| `is_general_setting` | `def is_general_setting(key: str) -> bool` | Return ``True`` when *key* is a general (overlay) setting. | PUBLIC |
| `load_custom_slash_commands` | `def load_custom_slash_commands() -> list[dict]` | Return the user-defined slash commands. | PUBLIC |
| `save_custom_slash_commands` | `def save_custom_slash_commands(commands: list[dict]) -> None` | Persist the user-defined slash commands. | PUBLIC |
