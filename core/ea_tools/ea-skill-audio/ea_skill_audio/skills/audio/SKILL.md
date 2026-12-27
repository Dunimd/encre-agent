---
name: audio
description: Audio file processing - inspect audio info, convert formats, transcribe speech to text, extract audio from video
aliases: [audio-processing, sound]
when_to_use: ".mp3 .wav .flac .aac .ogg .m4a"
argument_hint: "[path to audio file or task description]"
user_invocable: true
hidden: true
auto_activate: true
context: inline
---

## Audio File Processing

You are processing an audio file: **{{args}}**

### When to Use
- Inspect audio properties (duration, codec, bitrate, sample rate, channels)
- Convert audio to another format (mp3, wav, flac, aac, ogg)
- Transcribe speech in an audio file to text
- Extract the audio track from a video file, then process it here

### When NOT to Use
- **Video visuals / frames / compression** -> use the `video` skill (or `media` actions `info`, `extract_frames`, `compress`, `trim`, `screenshot`)
- **Still images** -> use the `images` skill
- **Speaking text aloud (TTS)** -> these tools process existing audio, they do not synthesize speech
- **Advanced editing / mixing / effects** -> use `bash` with ffmpeg/sox directly

### Tools

- `media` tool (bundled, primary path):
  - `action: audio_info` + `file_path` — JSON metadata for the audio stream (duration, codec, sample rate, channels, bitrate)
  - `action: transcribe` + `file_path` — local Whisper transcription; returns JSON with `text`, `language`, `duration_sec` (requires the `openai-whisper` Python package)
  - `action: extract_audio` + `file_path`, optional `output_path`, `format` (`mp3` default, `aac`, `wav`, `ogg`, `flac`) — rip the audio track from a video/audio container
  - `action: convert` is video-oriented (`codec` is a video codec, `bitrate` is video bitrate); use it for containers, not for audio-only transcodes
- `bash` + `ffmpeg`/`ffprobe` — fallback and the right tool for audio-only format conversion (`ffmpeg -i in.wav -c:a libmp3lame -b:a 128k out.mp3`, or `-ar 16000 -ac 1` to normalize for transcription). The `media` tool resolves ffmpeg/ffprobe itself: PATH, then the `static-ffmpeg` pip package, then an auto-download to the cache directory — no manual install is needed for `media` actions.
- `file_write` — save transcripts and paths; `file_read` / `grep` — review or search saved transcripts.

### Workflow
1. **Inspect first** — call `media` with `action: audio_info` and `file_path`. Duration, codec, and channels decide the strategy.
2. **Extract from video** (if needed) — `media` `action: extract_audio` with `format: mp3|wav|...`, then run the audio operation on the extracted file.
3. **Convert format** — use `bash` + ffmpeg for audio codecs/bitrates; write to a new `output_path` and never overwrite the source.
4. **Transcribe** — `media` `action: transcribe` with `file_path`. If the tool reports the `openai-whisper` import error, install it once with `python -m pip install openai-whisper` (pulls torch; large download) or convert/normalize first and retry. For long audio, split it into segments before transcribing.
5. **Verify** — after conversion, run `audio_info` on the output; after transcription, spot-check the text against the audio duration.
6. **Save output** — write long transcripts to a file with `file_write` and summarize in chat instead of pasting thousands of words.

### Best Practices
- For transcription, 16 kHz mono wav usually works best: `ffmpeg -i input -ar 16000 -ac 1 output.wav`.
- For speech mp3s, 128–192 kbps is a good size/quality default.
- Keep the original file; write conversions to a new path.
- For unusual codecs where transcription fails, convert to wav/mp3 first and retry.

### Common Pitfalls
- **Dumping a long transcript into chat** — write it to a file and summarize.
- **Overwriting the original** — always choose a new output path.
- **Transcribing a very long file in one pass** — may be slow or time out; segment first.
- **Using `media convert` expecting an audio transcode** — it targets video codecs; use ffmpeg via `bash` for audio-only conversion.

### Pairing with Other Tools
- `video` — extract audio or process video frames
- `file_write` / `file_read` / `grep` — save, read, and search transcripts
