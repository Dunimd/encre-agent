# `ea-skill-audio`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_audio.plugin:create_plugin` |
| Module dir | `ea_skill_audio` |
| Source | [ea-skill-audio/](../../../core/ea_tools/ea-skill-audio) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `audio` -> `skills/audio/SKILL.md` (uses the bundled `media` tool: `audio_info`, `extract_audio`, `transcribe`; audio-only transcodes use `bash` + ffmpeg)

## Requirements

- No external CLI bootstrap. The `media` tool resolves `ffmpeg`/`ffprobe` automatically; transcription needs the `openai-whisper` Python package, installed on demand by the user.
