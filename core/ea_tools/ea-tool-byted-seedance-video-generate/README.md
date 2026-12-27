# Byted Seedance Video Generate

Generates videos using the Seedance models (Doubao Seedance 1.0 / 1.5) from text prompts, images, or reference materials.

## What it does

A video-generation skill built on the ByteDance Ark video API (`/contents/generations/tasks`) with the bundled `scripts/video_generate.py`. Input modes:

- **Text prompt** — describe the scene; the model generates the video.
- **Image (first/last frame)** — create a video anchored to a starting and/or ending frame.
- **Reference materials** — pass reference images, videos, or audio to condition the generation.
- **Task query** — check a pending task by task id with `--query-task`.

The script creates the task, polls it until it finishes (or the timeout expires, leaving a `pending_list` entry with the task id), and prints one JSON object: `status`, `success_list`, `error_list`, `error_details`, `pending_list`.

## How to use

Trigger it when the user wants to generate videos from text descriptions, create videos based on images (first/last frame), create videos with reference materials, or asks for video-generation capabilities. Run the script from the skill directory (`skills/byted-seedance-video-generate`) and return the original `https://` video URL(s) from `success_list`, optionally with the downloaded local path.

## Configuration

- `ARK_API_KEY` (or `MODEL_VIDEO_API_KEY` / `MODEL_AGENT_API_KEY`) — required.
- `ARK_BASE_URL` / `MODEL_VIDEO_API_BASE` — optional API base (default `https://ark.cn-beijing.volces.com/api/v3`).
- `MODEL_VIDEO_NAME` — optional default model (default `doubao-seedance-1-5-pro-251215`).

## Requirements

Bundled with Encre Agent; requires Volcengine Seedance credentials and the Python package `httpx` (declared in `pyproject.toml`). Manual fallback: `python -m pip install httpx`.
