# Discord Voice

Guidance skill for using Discord voice channels with Encre Agent.

## What it does

Discord voice is implemented by the `ea-connector-discord` connector; this
package ships the `discord-voice` skill (`ea_tool_discord_voice/skills/discord-voice/SKILL.md`)
so the agent can guide and troubleshoot it:

- Join and leave channels with `/voice join` (alias `channel`) and `/voice leave`.
- Choose reply modes: `/voice on` (voice messages), `/voice tts` (all messages),
  `/voice off` (text only, stays connected), `/voice status`.
- Tune the `discord.voice_fx` mixer in `config.yaml` (ambient bed, ducking,
  speech gain, spoken acknowledgements).
- Explain limits (300 s inactivity auto-leave, one voice channel per guild) and
  troubleshoot playback/listening problems.

Official references:
- Discord permissions (`View Channel`, `Connect`, `Speak`, `Use Voice Activity`):
  <https://discord.dev/topics/permissions>
- Discord voice connections and DAVE E2EE:
  <https://discord.dev/topics/voice-connections>

## Configuration

- `DISCORD_BOT_TOKEN` is configured in the Discord connector, not this package.
- `config.yaml` -> `discord.voice_fx` controls mixer behavior; off by default,
  applied after the connector reloads its configuration.

## Requirements

- `requires_bins = ["ffmpeg"]`; the host readiness gate verifies `ffmpeg`
  before the skill runs.
- FFmpeg only distributes source code, so this package performs no automatic
  install. Install a build from <https://ffmpeg.org/download.html>:
  Windows builds from gyan.dev/BtbN, macOS static builds from evermeet.cx,
  Linux packages from Debian/Ubuntu or Fedora/RHEL via RPM Fusion; ensure
  `ffmpeg` is on `PATH`.
- The Discord connector's `all` extra supplies `discord.py`, `PyNaCl`, `numpy`,
  and optional `davey`; `discord.py` also needs a loadable Opus library.
- Manifest permissions: `process_spawn = ["ffmpeg"]` and standard runtime env
  variables (`PATH`, `HOME`, `USERPROFILE`, `TEMP`, `TMP`, `SYSTEMROOT`,
  `COMSPEC`). No auth, network, file, or credential grants belong to this
  guidance package.
