# Byted MediaKit Editing

Audio/video editing through Volcengine AI MediaKit's `mediakit-cli` — 18 editing tools covering concatenation, trimming, compositing, and more.

## What it does

Exposes the `editing` domain of `mediakit-cli`. The tools are: `add-image-to-video`, `add-subtitle-to-video`, `adjust-audio-speed`, `adjust-video-speed`, `adjust-video-volume`, `apply-video-filter`, `concat-audio`, `concat-video`, `extract-audio`, `fade-audio`, `fade-video-audio`, `flip-video`, `image-to-video`, `mix-audio`, `mux-audio-video`, `trim-audio`, `trim-video`.

Prerequisites and shared rules (auto-installed CLI, auth, mode overrides, schema discovery, async `query-task` polling, `client_token` ≤ 64 chars) are inlined in the skill; the canonical shared reference is the `byted-mediakit-shared` skill.

## How to use

Trigger it when the user needs MediaKit CLI capabilities in the editing domain — concat clips, trim, mux audio+video, add subtitles, adjust speed/volume, apply filters, or flip — then call the appropriate `mediakit-cli editing <tool>`.

## Configuration

Requires `mediakit-cli` installed and authenticated (see `byted-mediakit-shared`).

## Requirements

Bundled with Encre Agent; requires `mediakit-cli` and Volcengine credentials. Activation and the runtime CLI readiness gate declare `requires_bins = ["mediakit-cli"]` and install `@volcengine/mediakit-cli` automatically via `npm install -g` when `mediakit-cli` is missing.
