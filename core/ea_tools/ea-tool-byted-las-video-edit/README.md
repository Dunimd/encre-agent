# Byted LAS Video Edit

Smart video editing via `las-cli`: describe segments/people/events to keep in natural language, and automatically extract clips from long videos.

## What it does

A smart video-editing skill built on Volcano Engine's `las-cli`. It lets the agent find the segments the user actually wants from a long video by describing them in natural language — keeping a person, a speaker, or a specific event — and then automatically extracts those clips. Reference images can be used for person/object matching.

The workflow is strictly ordered:

1. **Runtime readiness** — the host ensures `las-cli` is installed before the workflow runs.
2. **Initialization & preparation** — upload the source video and prepare the input reference.
3. **Price estimation** — the `las-cli price` output is authoritative and must be confirmed by the user before executing.
4. **Execute & present** — run the task and present the command results directly; do **not** simplify, modify, or summarize them.
5. **Troubleshooting** — if a step fails, follow the skill's diagnostic checklist.

## How to use

Trigger it when the user wants to edit, trim, or search video content through natural-language descriptions — "find the segment where X happens", "extract the highlight", or "smart edit this video".

## Configuration

Requires the `las-cli` (Volcengine) CLI installed and authenticated, plus the configured region/credentials. Pricing must be confirmed before any billed run.

## Requirements

Bundled with Encre Agent; requires Node.js/npm, `las-cli` and Volcengine credentials. Activation and the runtime CLI readiness gate declare `requires_bins = ["las-cli"]` and install `@volcengine/las-cli@0.3.8` automatically via `npm install -g` when `las-cli` is missing.
