# Byted LAS ASR Pro

Runs enhanced automatic speech recognition via `las-cli` — noise reduction, VAD, punctuation, language ID, emotion recognition, and speaker diarization.

## What it does

An enhanced ASR skill wrapping the Volcano Engine `las-cli` for production-grade speech-to-text with:

- **Noise reduction** and **voice-activity detection (VAD)**.
- **Punctuation restoration** and **language identification**.
- **Emotion recognition** and **speaker diarization**.

It enforces a strict workflow: the runtime CLI readiness gate ensures `las-cli` is installed before use, Step 1 initializes/prepares the input (upload the `.wav` to a TOS URL), Step 2 estimates the price and **must get user confirmation**, Step 3 executes and presents results directly (never simplified), Step 4 troubleshoots.

## How to use

Trigger it when the user needs enhanced transcription. Follow the strict Step 0–4 order, getting explicit price confirmation before running the job.

## Configuration

Requires `las-cli` installed and authenticated (`npm i -g @volcengine/las-cli@0.3.8`; auth auto-injected at runtime or via `las-cli config show` with `las.apiKey` + `volcengine.region`).

## Requirements

Bundled with Encre Agent; requires Node.js/npm and the `las-cli` package. Activation and the runtime CLI readiness gate declare `requires_bins = ["las-cli"]` and install `@volcengine/las-cli@0.3.8` automatically via `npm install -g` when `las-cli` is missing.
