# `ea-tool-video-generation`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_video_generation.plugin:create_plugin` |
| Module dir | `ea_tool_video_generation` |
| Source | [ea-tool-video-generation/](../../../core/ea_tools/ea-tool-video-generation) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_VideoGenerationPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- Tools: `generate_video`, `retrieve_video`
- Both tools call the active backend's `generate_video` / `retrieve_video` methods and gate on `supports_video_generation()`. OpenAI Videos and Google Gemini Omni Interactions are supported.

## Skills

- `tool-generate_video` -> `skills/tool-generate_video.md`
- `tool-retrieve_video` -> `skills/tool-retrieve_video.md`