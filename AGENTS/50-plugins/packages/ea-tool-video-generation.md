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

- `tool-generate-video` -> `skills/tool-generate-video.md`
- `tool-retrieve-video` -> `skills/tool-retrieve-video.md`
- `byted-seedance-video-generate` -> `skills/byted-seedance-video-generate/SKILL.md` (with `scripts/video_generate.py`)