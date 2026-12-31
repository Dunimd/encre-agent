# Byted MediaKit Video

Video processing through Volcengine AI MediaKit's `mediakit-cli` — quality enhancement, video understanding, subtitle erasure, and more.

## What it does

Exposes the `video` domain of `mediakit-cli`. The tools are: `analyze-video-highlights`, `analyze-video-storyline`, `asr-subtitles`, `enhance-video`, `enhance-video-generative`, `erase-video-subtitle`, `erase-video-subtitle-pro`, `generate-highlights-microdrama`, `generate-highlights-minigame`, `matte-greenscreen-video`, `matte-portrait-video`, `probe-video-metadata`, `segment-scenes`, `video-ocr`.

Prerequisites and shared rules (auto-installed CLI, auth, mode overrides, schema discovery, async `query-task` polling, `client_token` ≤ 64 chars) are inlined in the skill; the canonical shared reference is the `byted-mediakit-shared` skill.

## How to use

Trigger it when the user needs MediaKit CLI capabilities in the video domain — enhance video quality, analyze highlights/storyline, generate subtitles via ASR, erase subtitles, segment scenes, video OCR, or greenscreen/portrait matting — then call the appropriate `mediakit-cli video <tool>`.

## Configuration

Requires `mediakit-cli` installed and authenticated (see `byted-mediakit-shared`).

## Requirements

Bundled with Encre Agent; requires `mediakit-cli` and Volcengine credentials. Activation and the runtime CLI readiness gate declare `requires_bins = ["mediakit-cli"]` and install `@volcengine/mediakit-cli` automatically via `npm install -g` when `mediakit-cli` is missing.
