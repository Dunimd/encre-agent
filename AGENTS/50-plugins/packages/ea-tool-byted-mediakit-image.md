# `ea-tool-byted-mediakit-image`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_byted_mediakit_image.plugin:create_plugin` |
| Module dir | `ea_tool_byted_mediakit_image` |
| Source | [ea-tool-byted-mediakit-image/](../../../core/ea_tools/ea-tool-byted-mediakit-image) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `byted-mediakit-image` -> `skills/byted-mediakit-image/SKILL.md` (frontmatter `metadata.requires.bins: [mediakit-cli]`, `cliHelp: "mediakit-cli image --help"`)

## Requirements

- `requires_bins = ["mediakit-cli"]`; activation bootstraps `npm install -g @volcengine/mediakit-cli` when `mediakit-cli` is missing.
