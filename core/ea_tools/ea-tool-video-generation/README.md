# Video Generation

Generates or creates videos from structured prompts, optionally conditioned on a reference image.

## What it does

A structured-prompt video generation skill. It walks a three-step workflow to produce a prompt the video model can follow, then executes the generation:

1. **Understand requirements** — identify the subject, style, motion, duration, and mood.
2. **Create a structured JSON prompt** — write `{descriptive-name}.json` in `/mnt/user-data/workspace/` with the full prompt structure.
3. **Add a reference image** (optional) when the `image-generation` skill is available.
4. **Execute** — run the generation script and collect the output.

## How to use

Trigger it on "generate/create/imagine a video". Build the structured JSON prompt first, add a reference image when a specific look is wanted, then run the script.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; the active backend must support video generation.
