# `ea-tool-generate-image`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_generate_image.plugin:create_plugin` |
| Module dir | `ea_tool_generate_image` |
| Source | [ea-tool-generate-image/](../../../core/ea_tools/ea-tool-generate-image) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_GenerateImagePlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- Tools: `generate_image`, `edit_image`, `image_variation`
- Inputs accept local paths, URLs, data URIs, or raw base64; each tool gates on the backend's `supports_image_generation` / `supports_image_edit` / `supports_image_variation`.
- Visibility: all tool instances are exposed through `create_plugin().get_tools()`; helpers are internal.

## Skills

- `tool-generate-image` -> `skills/tool-generate-image.md`
- `tool-edit-image` -> `skills/tool-edit-image.md`
- `tool-image-variation` -> `skills/tool-image-variation.md`
- `gpt-image-1-5` -> `skills/gpt-image-1-5/SKILL.md` (with `scripts/generate_image.py`)
- `byted-seedream-image-generate` -> `skills/byted-seedream-image-generate/SKILL.md` (with `scripts/seedream_image_generate.py`)