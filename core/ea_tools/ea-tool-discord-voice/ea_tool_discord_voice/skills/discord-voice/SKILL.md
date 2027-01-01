---
name: discord-voice
description: "Control Discord voice channels with Encre Agent: join or leave a channel, choose voice reply modes (on, tts, off), tune the ambient/speech mixer, and troubleshoot voice playback or listening."
aliases: [discord-voice, discord-tts, voice-chat]
when_to_use: "User asks to join or leave a Discord voice channel, enable TTS or voice replies, change voice mode, tune voice_fx mixer settings, or fix no-sound/voice issues on Discord"
argument_hint: "What voice channel or conversation you want to set up"
user_invocable: true
metadata:
  requires:
    bins:
      - ffmpeg
  cliHelp: "ffmpeg -version"
---

# Discord Voice

Encre's Discord connector handles voice channels for the linked text channel.
Use this skill when the user wants the bot to join or leave a Discord voice
channel, change how replies are spoken, tune the mixer, or troubleshoot voice
audio.

## Commands

Voice is controlled with `/voice` in the linked Discord text channel:

| Command | Effect |
|---|---|
| `/voice join` (alias `/voice channel`) | Join the invoker's voice channel, or move to it. |
| `/voice leave` | Leave the voice channel. |
| `/voice on` | Voice reply to Discord voice messages. |
| `/voice tts` | Voice reply to all messages (TTS in the channel). |
| `/voice off` | Text only; keeps the bot connected in the channel. |
| `/voice status` | Show the current mode. |

Typical sequence: `/voice join`, then `/voice on` or `/voice tts`; use
`/voice off` to silence spoken replies without disconnecting, and
`/voice leave` to disconnect.

## Mixer settings

Mixer behavior is configured in `config.yaml` under `discord.voice_fx`
(behavioural settings, not secrets). The mixer is off until
`discord.voice_fx.enabled` is `true`; changes take effect after the Discord
connector reloads its config (restart or reconnect).

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `false` | Install the continuous mixer on join. |
| `ambient_enabled` | `true` | Play the idle "thinking" bed. |
| `ambient_path` | `""` | Custom ambient loop file; empty synthesises a pad. |
| `ambient_gain` | `0.18` | Ambient bed loudness (0..1). |
| `duck_gain` | `0.06` | Ambient loudness while speech plays. |
| `speech_gain` | `1.0` | TTS / acknowledgement loudness. |
| `ack_enabled` | `true` | Speak a short acknowledgement on the first tool call. |
| `ack_phrases` | list of 5 phrases | Candidate acknowledgement lines. |

Bot credentials stay in the Discord connector configuration
(`DISCORD_BOT_TOKEN`); TTS speech comes from the configured text-to-speech
tool, not from this skill.

## Behavior and limits

- The bot leaves after 300 s without voice activity; spoken replies, heard
  speech, and playback re-arm the timer. Under `/voice off` the inactivity
  timer is skipped so the bot stays connected.
- One voice channel per guild at a time (Discord voice connection rule).
- Inbound transcription needs the connector's transcript hook; without it the
  bot still decodes voice audio but starts no agent turn.
- Bot permissions in the target voice channel: **View Channel**, **Connect**,
  **Speak**, and **Use Voice Activity** (`USE_VAD`). View Channel is required
  to join a voice channel.

## Troubleshooting

- **Nothing audible**: confirm View Channel + Connect + Speak and that the bot
  is not server muted; check whether another member or the bot itself is
  deafened.
- **Bot joins then leaves**: the 300 s inactivity timeout fired. Speak or send
  voice audio, set `/voice on` or `/voice tts`, or use `/voice off` to keep the
  bot connected silently.
- **Voice replies missing**: confirm the Discord connector is enabled with a
  valid bot token and that the channel's linked text channel is allowed by the
  connector policy.
- **Audio stack unavailable**: if the host reports `ffmpeg` or the Opus library
  missing, say that voice playback/listening is unavailable; never claim a
  successful join or playback that did not happen.
