# `ea-tool-crypto`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_crypto.plugin:create_plugin` |
| Module dir | `ea_tool_crypto` |
| Source | [ea-tool-crypto/](../../../core/ea_tools/ea-tool-crypto) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `crypto` -> `skills/crypto/SKILL.md` (guidance only; no bundled script)

## Requirements

- No external CLI binary; `requires_bins` / `bootstrap` are empty.
- The skill drives the CCXT library from short Python snippets run through the `bash` tool; the Python package `ccxt` is installed manually (`python -m pip install ccxt`).
