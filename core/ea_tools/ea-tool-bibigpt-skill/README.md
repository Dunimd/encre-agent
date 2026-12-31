# BibiGPT

Summarizes videos, audio, and podcasts from the terminal using the BibiGPT CLI (`bibi`).

## What it does

A thin wrapper around the BibiGPT command-line tool for content summarization:

- **Summarize** — feed a URL (video, audio, or podcast) to `bibi summarize` and get a Markdown summary on stdout (`--json` for the raw API response, `--subtitle` for the transcript, `--chapter` for section summaries, `--async` for long videos).
- **Auth** — check, log in, or store a token so the CLI can call the summarization service (`bibi auth check|login|set-token`).

## How to use

Trigger it when the user wants a summary of a video/audio/podcast URL. The `ea-tool-bibigpt-skill` plugin provisions the CLI through activation or the runtime CLI readiness gate when `bibi` is missing, then run `bibi summarize "<url>"`.

## Configuration

BibiGPT account authentication via `bibi auth login`, `bibi auth set-token <TOKEN>`, or the `BIBI_API_TOKEN` environment variable.

## Requirements

Bundled with Encre Agent. `requires_bins = ["bibi"]`; activation and the runtime CLI readiness gate bootstrap the CLI when missing (`winget install BibiGPT --source winget` on Windows, `brew install --cask jimmylv/bibigpt/bibigpt` on macOS). On platforms without an automatic install, download it from https://bibigpt.co/download/computer.
