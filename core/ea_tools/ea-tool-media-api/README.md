# Media API

Wraps the active backend's multimodal capabilities: transcription, translation, speech, embeddings, moderation, and rerank.

## What it does

Six tools that call the configured backend's multimodal endpoints:

- **transcribe_audio** — convert speech in an audio file to text using the backend's Whisper-compatible transcription model (`model`, `language`, `response_format`, `temperature`, `prompt`).
- **translate_audio** — translate speech in an audio file directly to text in one step (OpenAI targets English; Ollama supports `to_language`).
- **create_speech** — synthesise speech from text via the backend's TTS endpoint (`input`, `model`, `voice`, `response_format`, `speed`, `instructions`).
- **create_embeddings** — generate full vector embeddings for one or more text inputs (`input`, `model`, `dimensions`).
- **create_moderation** — classify text against a moderation policy to flag harmful/unsafe content, returning per-category results.
- **rerank** — rerank documents against a query (`query`, `documents`, `model`, `top_n`).

Each returns an unsupported error if the active backend does not implement the operation.

## How to use

Call the matching tool for the task: `transcribe_audio` / `translate_audio` for audio files (mp3/wav/m4a), `create_speech` for TTS, `create_embeddings` for text, `create_moderation` for screening text, and `rerank` for retrieval ordering.

## Configuration

None beyond the active backend (which must implement the relevant operation).

## Requirements

Bundled with Encre Agent; backend-dependent.