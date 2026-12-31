---
name: tool-retrieve-video
description: "Poll a video generation job/operation and download the finished video (base64 or saved to a local path)."
hidden: true
context: inline
---

# tool-retrieve_video

`retrieve_video` checks a video job/operation by id. While the provider is still rendering it returns a non-completed status; once completed it downloads the video bytes by default (or saves them when `save_path` is provided).

## When to Use

- Poll a job id returned by `generate_video`.
- Get the completed video as base64 or write it to a local file with `save_path`.
- Check whether a failed job reports an error.

## Key Parameters

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `video_id` | string | yes | Job or operation id returned by `generate_video`. |
| `model` | string | no | Optional model id for providers that require it on retrieval. |
| `download` | boolean | no | Download finished video bytes (default `true`). |
| `save_path` | string | no | Local file or directory path to save completed videos. |

## Common Pitfalls

- Calling with a prompt instead of the returned `video_id` will fail.
- Video generation jobs can remain `in_progress` for several minutes.
- `b64_data` is large; prefer `save_path` when you only need the file on disk.
- If `download=false`, the response contains provider URLs/metadata instead of bytes.

## Pairing with Other Tools

- `generate_video` — starts the job whose id this tool polls.