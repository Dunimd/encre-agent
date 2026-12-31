# Byted MediaKit Audio

Splits vocals from background audio (`separate-voice`) and reads audio container/stream metadata (`probe-audio-metadata`) through Volcengine AI MediaKit's `mediakit-cli`.

## What it does

Drives the `audio` domain of `mediakit-cli` to produce vocal/background stems or to inspect an audio file's container and stream metadata. Commands follow `mediakit-cli [--cloud|--local] audio <tool> [flags]`; cloud tools are asynchronous and return a `task_id` that `shared query-task` resolves.

- **separate-voice** — split vocals from the background music into separate stems, for karaoke or dubbing prep.
- **probe-audio-metadata** — inspect an audio file before processing: sample rate, channels, codec, and duration.

Key rules: `client_token` is limited to 64 characters (reuse the same value when retrying the same request, use a fresh one for a deliberate re-run); `callback_args` is opaque data echoed back through callbacks. The CLI's audio domain also exposes voice-activity detection and audio transcoding, which this skill does not document — run `mediakit-cli audio --help` when a request needs them.

## How to use

Use it for karaoke stems, dubbing prep, or inspecting an audio file's metadata before editing. Local files are uploaded automatically as `mediakit://`; the returned `task_id` is resolved via the shared task query.

## Configuration

Requires the `mediakit-cli` CLI installed and authenticated (per `byted-mediakit-shared`), with credentials from env vars or `~/.mediakit/config.json`.

## Requirements

Bundled with Encre Agent; requires `mediakit-cli` and Volcengine credentials. Activation and the runtime CLI readiness gate declare `requires_bins = ["mediakit-cli"]` and install `@volcengine/mediakit-cli` automatically via `npm install -g` when `mediakit-cli` is missing.
