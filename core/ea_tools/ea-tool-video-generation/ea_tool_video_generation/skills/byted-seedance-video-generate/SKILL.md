---
name: byted-seedance-video-generate
description: Generate videos with Doubao Seedance models from text prompts, first/last frame images, or reference images/videos/audio, and query pending video tasks.
aliases:
  - seedance
  - volcengine-video
when_to_use: "seedance 豆包 视频生成"
user_invocable: true
context: inline
---

# Seedance Video Generate

Generates videos through the ByteDance Ark video-generation API (`/contents/generations/tasks`). The bundled `scripts/video_generate.py` creates the task, polls it until it succeeds, fails, or the wait budget expires, printing progress lines and a final JSON result object.

## When to Use

1. Generate a video from a text description.
2. Create a video anchored to a first frame and/or last frame image.
3. Create a video from reference materials (images, videos, audio).
4. Query a previously created video task by its task id.

## Prerequisites

- Run the script from this skill's directory (the folder that holds this `SKILL.md`): `python scripts/video_generate.py ...`.
- Python dependency: `httpx` (installed automatically with the `ea-tool-video-generation` package).
- Auth: `ARK_API_KEY`, or `MODEL_VIDEO_API_KEY`, or `MODEL_AGENT_API_KEY`.
- Optional: `ARK_BASE_URL` / `MODEL_VIDEO_API_BASE` (default `https://ark.cn-beijing.volces.com/api/v3`) and `MODEL_VIDEO_NAME` (default `doubao-seedance-1-5-pro-251215`).
- If the script exits with `PermissionError: ARK_API_KEY or MODEL_VIDEO_API_KEY or MODEL_AGENT_API_KEY not found...`, ask the user for the key, set the env var, and retry once. Never fabricate a video URL or task id.

## Command Line Options

| Option | Short | Description |
|---|---|---|
| `--prompt` | `-p` | Text description of the video (required unless `--query-task`). |
| `--name` | `-n` | Video name identifier (default `video`). |
| `--model` | `-m` | Model name (default `MODEL_VIDEO_NAME` or `doubao-seedance-1-5-pro-251215`). |
| `--ratio` | `-r` | `16:9` (default), `9:16`, `4:3`, `3:4`, `1:1`, `2:1`, `21:9`, `adaptive`. |
| `--duration` | `-d` | Video length in seconds, 2–12 depending on the model. |
| `--resolution` | | `480p`, `720p` or `1080p`. |
| `--first-frame` | `-f` | First frame image URL. |
| `--last-frame` | `-l` | Last frame image URL. |
| `--ref-images` | | Reference image URLs (space-separated, 1–4). |
| `--ref-videos` | | Reference video URLs (space-separated, 0–3, mp4/mov, total ≤ 15 s). |
| `--ref-audios` | | Reference audio URLs (space-separated, 0–3, mp3/wav, total ≤ 15 s). |
| `--generate-audio` | | Generate audio (Seedance 1.5 only). |
| `--seed` | | Random seed for reproducibility. |
| `--no-watermark` | | Disable the watermark. |
| `--timeout` | `-t` | Max wait time in seconds (default 1200). |
| `--query-task` | `-q` | Query a task status by task id. |

## Input Modes

1. **Text-to-Video** — prompt only.
2. **First Frame Guidance** — add `first_frame`.
3. **First + Last Frame Guidance** — add both `first_frame` and `last_frame`.
4. **Reference Images** — add `reference_images` (jpeg/png/webp/bmp/tiff/gif).
5. **Multimodal Reference** — combine reference images, videos and audio; at least one image or video is required (audio alone is not supported).

For programmatic batch use, `video_generate(params, batch_size=10, max_wait_seconds=1200, model_name=None)` accepts a list of items with the same fields (`video_name`, `prompt`, plus the optional keys above) and `video_task_query(task_id)` reads one task.

## Output

The final JSON printed by the script (after polling progress lines):

```json
{
  "status": "success | partial_success | error",
  "success_list": [{"video_name": "video_url"}],
  "error_list": ["video_name"],
  "error_details": [{"video_name": "...", "error": {}}],
  "pending_list": [{"video_name": "...", "task_id": "cgt-...", "execution_expires_after": 0, "message": "..."}]
}
```

`--query-task <task_id>` instead prints `{task_id, status, video_url, error, model, created_at, updated_at, execution_expires_after}`.

Report to the user: a short description of the task, the video URL(s) from `success_list` as Markdown (`<video src="https://..." width="640" controls>name</video>` — always the original `https://` URL, never a locally downloaded path), and the local file path when the video was downloaded. For `pending_list` entries, keep the `task_id` and re-check with `--query-task`.

## Examples

```shell
# Text-to-Video
python scripts/video_generate.py -p "A kitten riding a skateboard through the park" -n cat_park -r 16:9 -d 5 --resolution 720p

# First frame guidance
python scripts/video_generate.py -p "Kitten jumps up" -n cat_jump -f "https://example.com/cat.png" -r adaptive -d 5

# First + last frame guidance
python scripts/video_generate.py -p "Smooth transition animation" -n transition -f "https://example.com/start.png" -l "https://example.com/end.png" -d 6

# Reference images
python scripts/video_generate.py -p "[img1] a boy with glasses and [img2] a corgi puppy sitting on the lawn" -n styled --ref-images "https://example.com/boy.png" "https://example.com/dog.png" -r 16:9 -d 5

# Multimodal reference (video + audio)
python scripts/video_generate.py -p "Replace the person in the video with the boy from [img1]" -n multimodal --ref-images "https://example.com/boy.png" --ref-videos "https://example.com/source.mp4" --ref-audios "https://example.com/voice.wav" -d 5

# Audio generation (Seedance 1.5 only)
python scripts/video_generate.py -p "A girl holding a fox, wind and rustling leaves" -n with_audio -f "https://example.com/girl_fox.png" --generate-audio -m doubao-seedance-1-5-pro-251215 -d 6 --resolution 1080p

# Query a task
python scripts/video_generate.py -q "cgt-20260222165751-wsnw8"
```

## Error Handling

- Missing API key: ask the user for `ARK_API_KEY` (or `MODEL_VIDEO_API_KEY`/`MODEL_AGENT_API_KEY`), set the environment variable, then retry the failed call once.
- Model error such as `ModelNotOpen`: retry with a model the account has access to, e.g. `doubao-seedance-1-5-pro-251215` or `doubao-seedance-1-0-pro-250528`.
- Items reported in `pending_list` are still running — do not resubmit; poll with `--query-task`.
- Audio generation is silently dropped for the Seedance 1.0 family (warning printed); use Seedance 1.5 for audio.

## Notes

- Keep the prompt concise (≤ 500 characters recommended).
- First/last frame aspect ratios should match the chosen `--ratio`.
- Reference images: 1–4 (jpeg/png/webp/bmp/tiff/gif); reference videos: 0–3 (mp4/mov, ≤ 15 s total); reference audios: 0–3 (mp3/wav, ≤ 15 s total).
