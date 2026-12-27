# `ea-skill-video`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_video.plugin:create_plugin` |
| Module dir | `ea_skill_video` |
| Source | [ea-skill-video/](../../../core/ea_tools/ea-skill-video) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `video` -> `skills/video/SKILL.md` (uses the bundled `media` tool: `info`, `convert`, `extract_audio`, `extract_frames`, `compress`, `trim`, `screenshot`, `transcribe`; custom ffmpeg work falls back to `bash`)

## Requirements

- No external CLI bootstrap. The `media` tool resolves `ffmpeg`/`ffprobe` automatically; transcription needs the `openai-whisper` Python package, installed on demand by the user.
- Pairs with the `images` and `audio` skills.
