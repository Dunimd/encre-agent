# Discord Voice

Guidance skill for using Discord voice channels with Encre Agent.

## What it does

Discord voice implementation lives in the `ea-connector-discord` connector; this
package ships the `discord-voice` skill (`skills/discord-voice/SKILL.md`) that
documents how to use it:

- Join and leave channels with the connector's `/voice` slash command
  (`join`, `channel`, `leave`, `on`, `tts`, `off`, `status`).
- Switch voice reply modes (text only, reply to voice messages, reply to all
  messages).
- Tune the `discord.voice_fx` mixer in `config.yaml` (ambient bed, ducking,
  speech gain, spoken acknowledgements).
- Troubleshoot the audio stack: `ffmpeg`, Opus, NaCl transport, DAVE E2EE.

## Configuration

- `DISCORD_BOT_TOKEN` environment variable for the Discord bot.
- `config.yaml` -> `discord.voice_fx` for mixer behaviour (off by default).

## Requirements

Bundled with Encre Agent. The plugin declares `requires_bins = ["ffmpeg"]` and
installs `ffmpeg` automatically on activation (`winget Gyan.FFmpeg` on Windows,
`brew install ffmpeg` on macOS, `apt-get`/`dnf`/`pacman` on Linux); verify with
`ffmpeg -version`. Voice also needs the connector's `all` extra
(`discord.py>=2.3`, `PyNaCl>=1.5`), numpy for the mixer, and an Opus library
loadable by `discord.py`.
