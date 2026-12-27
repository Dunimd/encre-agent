# `ea-tool-discord-voice`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_discord_voice.plugin:create_plugin` |
| Module dir | `ea_tool_discord_voice` |
| Source | [ea-tool-discord-voice/](../../../core/ea_tools/ea-tool-discord-voice) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`, `_BOOTSTRAP`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `discord-voice` -> `skills/discord-voice/SKILL.md` (frontmatter `metadata.requires.bins: [ffmpeg]`, `cliHelp: "ffmpeg -version"`)

## Requirements

- `requires_bins = ["ffmpeg"]`; activation bootstraps it when missing (`winget install --id Gyan.FFmpeg` on `win32`, `brew install ffmpeg` on `darwin`, `apt-get`/`dnf`/`pacman` on `linux`).
- Voice support itself is implemented by `ea-connector-discord` (`/voice` slash command, `discord.voice_fx` mixer config, `VoiceReceiver`/`VoiceMixer`); this package only carries the skill.
