# Generate Image

Generates, edits, and varies images with the active backend's image model.

## What it does

Three tools, each mapping to a distinct image operation:

- **generate_image** — create one or more images from a text prompt using the active backend's image-generation API (`prompt`, optional `model`, `n`, `size`, `quality`, `response_format`, `style`, `user`).
- **edit_image** — edit an existing image with a text prompt, optionally constrained by a mask (`image`, `prompt`, optional `mask`, `model`, `n`, `size`, `response_format`).
- **image_variation** — generate alternative variations of a source image (`image`, optional `model`, `n`, `size`, `response_format`).

`image` and `mask` accept a local path, URL, data URI, or raw base64.

## How to use

The agent calls the appropriate tool for the task. The active backend must implement the corresponding operation (`supports_image_generation`, `supports_image_edit`, `supports_image_variation`) — not all providers support every one.

## Configuration

None beyond the active Encre Agent provider and its image model.

## Requirements

Bundled with Encre Agent; backend-dependent.