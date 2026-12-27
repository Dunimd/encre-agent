# `ea-tool-byted-mediakit-video`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_byted_mediakit_video.plugin:create_plugin` |
| Module dir | `ea_tool_byted_mediakit_video` |
| Source | [ea-tool-byted-mediakit-video/](../../../core/ea_tools/ea-tool-byted-mediakit-video) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `byted-mediakit-video` -> `skills/byted-mediakit-video/SKILL.md` (frontmatter `metadata.requires.bins: [mediakit-cli]`, `cliHelp: "mediakit-cli video --help"`)

## Requirements

- `requires_bins = ["mediakit-cli"]`; activation bootstraps `npm install -g @volcengine/mediakit-cli` when `mediakit-cli` is missing.
