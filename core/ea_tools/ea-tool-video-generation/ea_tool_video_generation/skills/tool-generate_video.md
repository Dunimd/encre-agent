---
name: tool-generate-video
description: "Start a video generation job from a prompt (and optional first-frame image) using the active backend's video API."
hidden: true
context: inline
---

# tool-generate_video

`generate_video` starts an asynchronous video generation job through the active backend (OpenAI Videos API or Google Gemini Omni Interactions API) and returns a job/operation id. It does **not** wait for completion — call `retrieve_video` to poll the job.

## When to Use

- Turn a text prompt into a short video clip.
- Animate a still image as the first frame by passing `image`.
- Kick off a long-running Gemini Omni/Sora job and poll it later with `retrieve_video`.

## When NOT to Use

- Generating a still image — use `generate_image`.
- Editing an existing image — use `edit_image`.
- Calling a vendor API directly with a hard-coded key — configure the provider instead.

## Key Parameters

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `prompt` | string | yes | Text description of the video. |
| `model` | string | no | Video model id (for example `sora-2` or `gemini-omni-1.1-flash`). |
| `image` | string | no | Optional first-frame image: local path, URL, data URI or base64. |
| `size` | string | no | Output size (`1280x720`) or aspect ratio (`16:9`, `9:16`). |
| `seconds` | integer | no | Clip duration in seconds. |

## Common Pitfalls

- Backends without video generation support return an unsupported error.
- The active chat model is not automatically a video model — pass `model` when needed.
- Video jobs take minutes; do not call `generate_video` repeatedly for the same prompt.
- Downloading finished video bytes can be large; use `save_path` on `retrieve_video` to write directly to disk.

## Pairing with Other Tools

- `retrieve_video` — poll the returned job id and download/save the finished video.
- `generate_image` — create a first-frame image to pass via `image`.