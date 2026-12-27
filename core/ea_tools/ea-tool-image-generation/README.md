# Image Generation

Generates images from structured JSON prompts using a Python generator script.

## What it does

A structured-prompt image generation pipeline. It avoids freeform prompt strings in favor of a JSON descriptor that captures style, subject, composition, and mood precisely.

Workflow:

1. **Understand requirements** — identify style, subject, composition, and mood.
2. **Create structured JSON** — write a `{descriptive-name}.json` file in `/mnt/user-data/workspace/`.
3. **Execute** — run the generator, optionally passing reference images.

It ships character-generation examples, common scenarios, and specific templates for reproducible results.

## How to use

Write the structured JSON prompt, then execute the Python script with any reference images. Use the templates for standard scenarios (e.g. character generation) and adapt for custom work.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; requires the configured image-generation backend.
