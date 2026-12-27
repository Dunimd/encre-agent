# Byted Seedream Image Generate

Generates high-quality images from text prompts using Volcano Engine Seedream models — 4.0, 4.5, and 5.0.

## What it does

An image-generation skill built on the Ark images API (`/images/generations`) with the bundled `scripts/seedream_image_generate.py`. It supports three Seedream model versions, each with its own parameter support:

- **Model versions** — Seedream 4.0 (`doubao-seedream-4-0-250828`), 4.5 (`doubao-seedream-4-5-251128`), 5.0 (`doubao-seedream-5-0-260128`, default).
- **Sizes** — configurable dimensions (`2048x2048`, `2K`, `3K`, `4K`, ...).
- **Reference transfer** — one image (`--image`) or up to 14 reference images (`--images`) for image-to-image.
- **Batch** — sequential generation of up to 15 images (`--group --max-images`).
- **5.0 only** — `--web-search` (`tools`) and `--output-format png|jpeg`.

The script prints a JSON result with `status`, `success_list` (image URLs or `data:` URIs), `error_list`, and `error_detail_list`.

## How to use

Trigger it when users want to create images from text descriptions, generate artwork in various styles, create visual content for creative projects, need AI image generation, convert reference images to different styles, or need batch/high-quality output. Run the script from the skill directory (`skills/byted-seedream-image-generate`) and return each image as Markdown with its original URL.

## Configuration

Credential lookup order: `ARK_API_KEY`, `MODEL_IMAGE_API_KEY`, `MODEL_AGENT_API_KEY`. Base URL order: `ARK_BASE_URL`, `MODEL_IMAGE_API_BASE`, default `https://ark.cn-beijing.volces.com/api/v3`.

## Requirements

Bundled with Encre Agent; requires the Volcengine/Ark API key and the Python package `httpx` (declared in `pyproject.toml`). Manual fallback: `python -m pip install httpx`.
