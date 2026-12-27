# `ea-tool-byted-las-video-edit`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_byted_las_video_edit.plugin:create_plugin` |
| Module dir | `ea_tool_byted_las_video_edit` |
| Source | [ea-tool-byted-las-video-edit/](../../../core/ea_tools/ea-tool-byted-las-video-edit) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `byted-las-video-edit` -> `skills/byted-las-video-edit/SKILL.md` (frontmatter `metadata.requires.bins: [las-cli]`, `cliHelp: "las-cli operators help las_video_edit"`)

## Requirements

- `requires_bins = ["las-cli"]`; activation bootstraps `npm install -g @volcengine/las-cli@0.3.8` when `las-cli` is missing.
