---
name: tool-create-speech
description: "Synthesise speech audio from text using the active backend's text-to-speech endpoint (OpenAI /audio/speech, Google Gemini TTS, Ollama)."
hidden: true
context: inline
---

# tool-create_speech

`create_speech` sends text to the active backend's TTS endpoint and returns base64 audio plus its MIME/format. Supported by OpenAI, Google Gemini TTS and Ollama audio speech.

## When to Use

- Read a script or summary aloud.
- Produce an audio clip for a presentation, video voice-over or notification.
- Generate speech with a specific provider voice/style.

## Key Parameters

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `input` | string | yes | Text to synthesise. |
| `model` | string | no | TTS model id (for example `gpt-4o-mini-tts` or a Gemini TTS model). |
| `voice` | string | no | Voice name; defaults to `alloy` (OpenAI) / `Kore` (Google when omitted by the model). |
| `response_format` | string | no | Audio format such as `mp3`, `wav`, `opus`, `pcm`. |
| `speed` | number | no | Speed multiplier (default `1.0`). |
| `instructions` | string | no | Optional style/voice instructions. |

## Common Pitfalls

- Backends without TTS support return an unsupported error.
- The active chat model is usually not a TTS model — pass an explicit TTS `model` when needed.
- Output can be large; the response includes `audio_b64`.
- Google returns PCM (`audio_format: "pcm"`) even when another format is requested.

## Pairing with Other Tools

- `transcribe_audio` — verify or caption generated audio.
- `translate_audio` — translate speech from an audio file.