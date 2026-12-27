# `core/encre_agent/keybinds.py`

**Purpose** — Keyboard shortcut configuration (product-layer UI content).

| Field | Value |
|---|---|
| Package | `encre` |
| Size | 624 lines |
| Tag | — |
| `__all__` | default_keybinds, load_keybinds, save_keybinds |
| Source | [keybinds.py](../../core/encre_agent/keybinds.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `default_keybinds` | function | `def default_keybinds() -> dict[str, Any]` | Return the built-in default keybinding set. | EXPOSED |
| `load_keybinds` | function | `def load_keybinds() -> dict[str, Any]` | Load keybinds from the encrypted config file. | EXPOSED |
| `save_keybinds` | function | `def save_keybinds(binds: dict[str, Any]) -> None` | Encrypt and persist keybinds to ``<data_dir>/config/keybinds.json``. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_KEYBINDS_FILE`, `_config_path`

## Module constants

| Name | Value |
|---|---|
| `_KEYBINDS_FILE` | `'keybinds.json'` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_config_path` | `def _config_path() -> Path` |  | INTERNAL |
| `default_keybinds` | `def default_keybinds() -> dict[str, Any]` | Return the built-in default keybinding set. | EXPOSED |
| `load_keybinds` | `def load_keybinds() -> dict[str, Any]` | Load keybinds from the encrypted config file. | EXPOSED |
| `save_keybinds` | `def save_keybinds(binds: dict[str, Any]) -> None` | Encrypt and persist keybinds to ``<data_dir>/config/keybinds.json``. | EXPOSED |
