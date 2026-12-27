# Audio

Processes audio files for the agent: inspect, convert, transcribe, and extract audio from video.

## What it does

An audio-processing skill for common media tasks:

- **Inspect** — read an audio file's metadata (duration, sample rate, channels, codec) via the `media` tool's `audio_info` action.
- **Extract** — pull the audio track out of a video file (`media` `extract_audio`).
- **Transcribe** — turn speech audio into text (`media` `transcribe`, local Whisper).
- **Convert** — transcode between formats (mp3, wav, m4a, flac, ogg) with `ffmpeg` through the `bash` tool (`media convert` targets video codecs).

It also documents when *not* to use audio processing, the processing workflow, and how to pick the right tool.

## How to use

Trigger it when the user provides an audio file or asks to work with audio. The skill walks through the workflow (inspect → choose operation → run `media`/`ffmpeg` → verify output) and pairs naturally with the `video` skill and the `media` tool.

## Configuration

None required.

## Requirements

Bundled with Encre Agent. The `media` tool resolves `ffmpeg`/`ffprobe` automatically (PATH, then `static-ffmpeg`, then a cache download); transcription additionally requires the `openai-whisper` Python package, installed on demand.
