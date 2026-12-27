# `harness/encre/rules/loader.py`

**Purpose** — Plugin-contributed rules loader. Rules are plugin contributions only: activated plugins expose them through `PluginRegistry.get_all_rules()` (manifest `contributes.rules` / `provides_rules` or a plugin's `get_rules` override). The legacy global `config/rules/*.md`, workspace convention-file (`.cursorrules`, `.encre/rules.md`, …) and Codex/`AGENTS.md` instruction-chain scans are no longer supported.

| Field | Value |
|---|---|
| Package | `harness.encre.rules` |
| Size | ~125 lines |
| Tag | — |
| `__all__` | — |
| Source | [loader.py](../../../harness/encre/rules/loader.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `RuleFile` | class | `class RuleFile` | A single loaded rule document with its source label and priority (`source`, `content`, `priority`). | PUBLIC |
| `RulesLoader` | class | `class RulesLoader` | Builds the rules prompt from rules contributed by activated plugins. | PUBLIC |

## Classes

### `RuleFile`

Visibility: **PUBLIC** · A single loaded rule document with its source label and priority.

| Field | Type | Default |
|---|---|---|
| `source` | `str` | `` |
| `content` | `str` | `` |
| `priority` | `int` | `0` |

### `RulesLoader`

Visibility: **PUBLIC** · Builds the rules prompt from rules contributed by activated plugins.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` | Initialise the loader bound to the shared plugin registry. | PUBLIC |
| `set_plugin_registry` | `def set_plugin_registry(registry: Any) -> None` | Bind the plugin registry rules are read from. | PUBLIC |
| `clear_cache` | `def clear_cache() -> None` | Kept for the hot-reload interface; no local cache (the plugin registry owns its rule cache). | PUBLIC |
| `_plugin_registry` | `def _plugin_registry() -> Any` | Resolve the bound registry, falling back to the shared raw plugin registry. | INTERNAL |
| `load_plugin_rules` | `def load_plugin_rules() -> list[RuleFile]` | Return the rules of every activated plugin as rule documents. | PUBLIC |
| `build_rules_prompt` | `def build_rules_prompt(workspace_path: str='', enable_project: bool=True, enable_global: bool=True) -> str` | Assemble plugin-contributed rules into one prompt string. | PUBLIC |
