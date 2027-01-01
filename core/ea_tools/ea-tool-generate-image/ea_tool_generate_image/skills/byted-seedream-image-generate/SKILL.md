---
name: byted-seedream-image-generate
description: Generate high-quality images from text prompts with Volcano Engine Seedream models (4.0, 4.5, 5.0), including reference-image editing, batch generation, and web search.
aliases:
  - seedream
  - volcengine-image
when_to_use: "seedream 豆包 生图 图片生成"
user_invocable: true
context: inline
---

# Byted Seedream Image Generate

Generates images through the Volcano Engine Ark images API (`/images/generations`). The bundled `scripts/seedream_image_generate.py` supports three Seedream model versions and filters parameters per version.

## When to Use

- Create images from text descriptions, artwork in various styles, or visual content for creative projects.
- Convert reference images to another style (image-to-image, up to 14 reference images).
- Generate several images in one request (batch / sequential generation).
- Need 5.0-only features: `tools` (web search) and `output_format` (png/jpeg).

## Prerequisites

- Run the script from this skill's directory (the folder that holds this `SKILL.md`): `python scripts/seedream_image_generate.py ...`.
- Python dependency: `httpx` (installed automatically with the `ea-tool-generate-image` package).
- Auth (first match wins): `ARK_API_KEY`, `MODEL_IMAGE_API_KEY`, `MODEL_AGENT_API_KEY`.
- Base URL (first match wins): `ARK_BASE_URL`, `MODEL_IMAGE_API_BASE`, default `https://ark.cn-beijing.volces.com/api/v3`.
- Missing key: the script exits with an error naming these variables — ask the user, set the env var, retry once. Never fabricate image URLs.

## Model Versions

| Version | Model | Best for |
|---|---|---|
| `4.0` | `doubao-seedream-4-0-250828` | Fast daily generation. |
| `4.5` | `doubao-seedream-4-5-251128` | Richer detail, complex scenes. |
| `5.0` | `doubao-seedream-5-0-260128` | Highest quality; the only version with `tools` and `output_format`. Default. |

## Command Line Options

| Option | Short | Description | Default |
|---|---|---|---|
| `--prompt` | `-p` | Image description (required unless `--list-versions`). | – |
| `--version` | `-v` | `4.0`, `4.5` or `5.0`. | `5.0` |
| `--size` | `-s` | Dimensions, e.g. `2048x2048`, `2K`, `3K`, `4K`. | `2048x2048` |
| `--image` | `-i` | Single reference image URL. | – |
| `--images` | | Multiple reference image URLs (space-separated, max 14). | – |
| `--group` | `-g` | Enable batch generation (`sequential_image_generation=auto`). | `false` |
| `--max-images` | | Max images for batch generation, range `[1, 15]`. | `15` |
| `--output-format` | | `png` or `jpeg` (5.0 only). | `jpeg` |
| `--response-format` | | `url` or `b64_json`. | `url` |
| `--stream` | | Streaming output — currently rejected by the script. | `false` |
| `--web-search` | | Add the `web_search` tool (5.0 only). | `false` |
| `--optimize-prompt-mode` | | `standard` or `fast` (`fast` is downgraded to `standard` on 4.5/5.0). | – |
| `--timeout` | `-t` | Request timeout in seconds. | `1200` |
| `--no-watermark` | | Disable the watermark. | `false` |
| `--list-versions` | | Print the supported versions and exit. | – |

## Parameter Support by Version

| Parameter | 4.0 | 4.5 | 5.0 |
|---|---|---|---|
| `prompt`, `image`, `size`, `watermark`, `stream` | yes | yes | yes |
| `response_format`, `optimize_prompt_options` | yes | yes | yes |
| `sequential_image_generation(_options)` | yes | yes | yes |
| `tools` (web search) | no | no | yes |
| `output_format` (png/jpeg) | no | no | yes |

Unsupported parameters are dropped automatically for the selected version.

## Examples

```shell
# Basic generation (5.0)
python scripts/seedream_image_generate.py -p "A cute kitten playing in a garden"

# Pick a version
python scripts/seedream_image_generate.py -p "A cute kitten" --version 4.5

# Custom size, no watermark
python scripts/seedream_image_generate.py -p "Beautiful sunset" -s 2048x2048 --no-watermark --version 5.0

# Batch generation
python scripts/seedream_image_generate.py -p "Generate 3 cute dog pictures" -g --max-images 3 --version 4.5

# Image-to-image
python scripts/seedream_image_generate.py -p "Convert this image to anime style" -i "https://example.com/image.jpg" --version 5.0

# Web search + PNG output (5.0 only)
python scripts/seedream_image_generate.py -p "Latest 2026 smartphone" --web-search --output-format png --version 5.0

# List versions
python scripts/seedream_image_generate.py --list-versions
```

## Python API

```python
from seedream_image_generate import seedream_generate

result = await seedream_generate(
    [{"prompt": "A cute kitten", "size": "2048x2048", "watermark": False, "output_format": "png"}],
    version="5.0",
)
```

## Output

The script prints the result as JSON (alongside progress lines):

```json
{
  "status": "success | error",
  "success_list": [{"task_0_image_0": "https://... | data:image/png;base64,..."}],
  "error_list": ["task_0_image_1"],
  "error_detail_list": [{"task_idx": 0, "image_name": "task_0_image_1", "error": {}}],
  "model": "doubao-seedream-5-0-260128",
  "version": "5.0",
  "supported_fields": ["size", "response_format", "..."]
}
```

Return each generated image to the user as Markdown with its original URL (`![generated-image-1](https://...)`); never substitute a local path for the `https://` URL. If `--response-format b64_json` was used, the entry is a `data:` URI.

## Notes

- Generated URLs expire after 24 hours — download promptly if the image must be kept.
- Reference images accept common formats (JPG, PNG) as URL or Base64.
- Only one model version per call; run separate calls to compare versions.
- Prompt shape that works well: subject + style/art movement + lighting/atmosphere + quality; describe perspective and composition explicitly for 5.0.
- Comply with Volcano Engine's terms of service and applicable regulations.

## License

This skill is licensed under the Apache License 2.0. See the LICENSE file for details.
