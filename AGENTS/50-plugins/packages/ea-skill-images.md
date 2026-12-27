# `ea-skill-images`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_images.plugin:create_plugin` |
| Module dir | `ea_skill_images` |
| Source | [ea-skill-images/](../../../core/ea_tools/ea-skill-images) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `images` -> `skills/images/SKILL.md` (frontmatter `when_to_use`: `.png .jpg .jpeg .gif .bmp .webp .tiff .tif .avif .heic .ico`, `auto_activate: true`, `hidden: true`; routes tasks to the `image` tool from `ea-tool-image`, `file_read` for visual input, and `terminal` + Pillow/OpenCV for pixel edits)
