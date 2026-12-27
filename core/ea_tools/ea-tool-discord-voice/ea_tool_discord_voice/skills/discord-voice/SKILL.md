---
name: discord-voice
description: Use Discord voice channels with Encre Agent — join or leave a channel, switch voice reply modes, tune the ambient/speech mixer, and troubleshoot the ffmpeg + Opus + DAVE audio path.
aliases: [discord-voice, discord-tts, voice-chat]
argument_hint: "What voice channel or conversation you want to set up"
user_invocable: true
hidden: true
metadata:
  requires:
    bins:
      - ffmpeg
  cliHelp: "ffmpeg -version"
---

# Discord Voice

Voice channel support for Encre Agent lives in the `ea-connector-discord`
connector; this package is the guidance skill for it. The connector joins a
voice channel, plays the agent's spoken replies into it, decodes inbound audio
for the listen path, and mixes an optional ambient bed under speech.

## Prerequisites

- `DISCORD_BOT_TOKEN` set in the environment; the Discord connector enabled in
  the gateway.
- Bot permissions: **Connect**, **Speak**, **Use Voice Activity**.
- Python packages from the connector's `all` extra: `discord.py>=2.3`,
  `PyNaCl>=1.5` (voice transport), plus `numpy` for the mixer and optional
  `davey` for DAVE end-to-end decryption.
- An Opus library loadable by `discord.py` (`discord.opus.load_opus(...)`); the
  gateway logs "Opus codec not found — voice channel playback disabled" when it
  is missing.
- `ffmpeg` on `PATH`: `ea-tool-discord-voice` declares it as a required binary
  and installs it on activation (`winget` on Windows, `brew` on macOS,
  `apt-get`/`dnf`/`pacman` on Linux). Verify with `ffmpeg -version`; if it is
  still missing, report that instead of claiming playback works.

## Slash commands

The connector registers a `/voice` slash command with these modes:

| Mode | Effect |
|---|---|
| `/voice join` (alias `/voice channel`) | Join the invoker's voice channel (or move to it). |
| `/voice leave` | Leave the voice channel. |
| `/voice on` | Voice reply to Discord voice messages. |
| `/voice tts` | Voice reply to all messages (TTS in the channel). |
| `/voice off` | Text only; keeps the bot connected in the channel. |
| `/voice status` | Show the current mode. |

`/voice` is forwarded to the gateway command router, so it behaves the same as
typing the command in the linked text channel.

## Configuration (`config.yaml`)

Voice effects live under `discord.voice_fx` (behavioural settings, not secrets);
the feature is off until opted in.

| Key | Default | Meaning |
|---|---|---|
| `discord.voice_fx.enabled` | `false` | Install the continuous mixer on join. |
| `ambient_enabled` | `true` | Play the idle "thinking" bed. |
| `ambient_path` | `""` | Custom ambient loop file; empty synthesises a pad. |
| `ambient_gain` | `0.18` | Ambient bed loudness (0..1). |
| `duck_gain` | `0.06` | Ambient loudness while speech plays. |
| `speech_gain` | `1.0` | TTS / acknowledgement loudness. |
| `ack_enabled` | `true` | Speak a short acknowledgement on the first tool call. |
| `ack_phrases` | list of 5 phrases | Candidate acknowledgement lines. |

Secrets stay in environment variables: `DISCORD_BOT_TOKEN` (required); TTS
speech is produced by the configured text-to-speech tool, not by a provider
configured in this skill.

## How it works

1. **Join** — connect to the channel, start `VoiceReceiver` (RTP decrypt via
   NaCl transport + DAVE E2EE when a `davey` session exists, Opus decode per
   SSRC, 1.5 s silence marks the end of an utterance, 0.5 s minimum).
2. **Listen** — completed utterances are converted from 48 kHz stereo PCM to
   16 kHz mono WAV with `ffmpeg` and forwarded to the transcript hook; the
   allowlist check runs before forwarding.
3. **Reply** — an audio reply is decoded to PCM and layered over the ambient
   bed (ambient ducks), or played one-shot via `FFmpegPCMAudio` when the mixer
   is disabled.
4. **Idle** — the bot leaves after 300 s without voice activity
   (`VOICE_TIMEOUT = 300`); speech and playback re-arm the timer, and the timer
   is skipped while the mode is `off`.

## Troubleshooting

- **Nothing audible**: confirm the bot has Connect + Speak, is not server
  muted, and `ffmpeg` is installed; check gateway logs for Opus load warnings.
- **Bot joins then leaves**: the 300 s inactivity timer fired — speak or send
  audio, or keep the channel active.
- **`ffmpeg` missing**: install it (`winget install --id Gyan.FFmpeg` on
  Windows, `brew install ffmpeg` on macOS, `apt-get install -y ffmpeg` on
  Debian/Ubuntu); never narrate a successful join/playback that did not happen.
- **Voice mode does nothing**: verify `DISCORD_BOT_TOKEN`, the connector, and
  that the channel's linked text channel is allowed by the connector policy.

## Limitations

- One voice channel per guild at a time.
- Inbound transcription depends on the connector's transcript hook; without it
  the receiver still decodes audio but no agent turn is started.
- Discord voice is configured through the Discord connector, not installed as
  a standalone extension.
