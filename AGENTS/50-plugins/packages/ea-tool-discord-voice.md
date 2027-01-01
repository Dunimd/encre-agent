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
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `discord-voice` -> `skills/discord-voice/SKILL.md` (frontmatter `aliases: [discord-voice, discord-tts, voice-chat]`, `when_to_use` covering `/voice` join/leave, reply modes, mixer settings and audio troubleshooting, `user_invocable: true`, discoverable (no `hidden`), `metadata.requires.bins: [ffmpeg]`, `cliHelp: "ffmpeg -version"`). The skill is a compact operational guide: `/voice` modes, `discord.voice_fx` keys, bot permissions (`View Channel`, `Connect`, `Speak`, `Use Voice Activity`), 300 s inactivity / one-channel-per-guild limits, and troubleshooting. It contains no installation/version checks or internal implementation plumbing; readiness is enforced by the host gate. Manifest `description` and `tags` carry the same trigger vocabulary for discover ranking.

## Permissions

- `process_spawn = ["ffmpeg"]` — required for CLI governance; the Discord connector uses ffmpeg for TTS playback and inbound 48 kHz stereo PCM → 16 kHz mono WAV resampling.
- `environment` allows standard runtime/temp variables only (`PATH`, `HOME`, `USERPROFILE`, `TEMP`, `TMP`, `SYSTEMROOT`, `COMSPEC`). No network, file, or credential grants are declared by this guidance package — workspace files are implicit and Discord network/token access belongs to `ea-connector-discord`.
- `plugin.py` imports `SkillPlugin` from `encre.pluginapi` (SDK-only).

## Authentication

- No `auth` contract: the Discord bot token belongs to the `ea-connector-discord` connector, not this guidance package.

## Requirements

- `requires_bins = ["ffmpeg"]`; no bootstrap steps. FFmpeg only distributes source code, so users install binaries from the official download page (<https://ffmpeg.org/download.html> — Windows builds from gyan.dev/BtbN, macOS static builds from evermeet.cx, Linux packages from Debian/Ubuntu and Fedora/RHEL via RPM Fusion).
- Manifest declares `author = "Discord"`, `co_authors = ["Dunimd Team <dunimd@outlook.com>"]`, `homepage = "https://discord.com"`, `docs = "https://discord.dev/topics/voice-connections"`, `license = "Apache-2.0"`.
- Voice support itself is implemented by `ea-connector-discord` (`/voice` slash command and the `discord.voice_fx` mixer config); this package carries the guidance skill and ffmpeg readiness contract.
