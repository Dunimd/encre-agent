# `ea-tool-image-generation`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_image_generation.plugin:create_plugin` |
| Module dir | `ea_tool_image_generation` |
| Source | [ea-tool-image-generation/](../../../core/ea_tools/ea-tool-image-generation) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/image-generation/scripts/generate.py`

- PUBLIC classes: —
- PUBLIC functions: `validate_image`, `generate_image`
- INTERNAL symbols: `_resolve_provider`, `_minimax_host`, `_check_base_resp`, `_guess_mime`, `_to_data_url`, `_ensure_output_dir`, `_minimax_prompt`, `_generate_image_minimax`, `_generate_image_gemini`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `image-generation` -> `skills/image-generation/SKILL.md`
