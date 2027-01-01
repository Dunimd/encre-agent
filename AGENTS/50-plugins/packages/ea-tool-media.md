# `ea-tool-media`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_media.plugin:create_plugin` |
| Module dir | `ea_tool_media` |
| Source | [ea-tool-media/](../../../core/ea_tools/ea-tool-media) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_MediaPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `_fetch_static_ffbin`, `_ffmpeg_bin`, `_check_ffmpeg`, `_parse_ffprobe_output`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `tool-media` -> `skills/tool-media.md`
- `audio` -> `skills/audio/SKILL.md`
- `video` -> `skills/video/SKILL.md`
