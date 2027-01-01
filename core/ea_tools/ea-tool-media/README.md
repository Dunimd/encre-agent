# Media

Processes audio and video files with ffmpeg, plus local Whisper-based speech transcription.

## What it does

A media tool that converts, trims, extracts audio, transcribes, and reports info for video/audio files via ffmpeg. Actions:

- **info** — probe video/audio metadata (codec, resolution, duration, bitrate).
- **convert** — transcode between containers/codecs.
- **extract_audio** — pull the audio track out of a video.
- **extract_frames** — dump still frames at a time interval.
- **compress** — re-encode to reduce file size.
- **trim** — cut a segment by start/end time.
- **screenshot** — capture a single frame at a timestamp.
- **audio_info** — inspect audio-specific metadata.
- **transcribe** — local Whisper-based speech-to-text.

## How to use

Call `media` with the `action` and an input path (plus output path and per-action parameters such as format, start/end, fps). Prefer ffmpeg for processing and the `media_api` tool for transcription.

## Configuration

Python dependencies declared in `pyproject.toml`: `static-ffmpeg>=2.5` (bundled `ffmpeg`/`ffprobe` resolution) and `openai-whisper>=20231117` (speech transcription), installed automatically with the plugin package.

## Requirements

Bundled with Encre Agent; Python dependencies are installed automatically with the package. A system `ffmpeg`/`ffprobe` on `PATH` is used first when present, otherwise the bundled `static-ffmpeg` package or the automatic cache download is used.
