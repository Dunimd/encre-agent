# Video Generation

Generates videos through the active backend's video-generation API and retrieves the finished result.

## Tools

- `generate_video` — submit a video generation request (`prompt`, optional `model`, `image`, `size`, `seconds`).
- `retrieve_video` — poll a video job and, when finished, return or save the video (`video_id`, optional `model`, `download`, `save_path`).

## How to use

Trigger on "generate/create a video". Call `generate_video` first, then poll `retrieve_video` with the returned id until the video is ready.

## Requirements

Bundled with Encre Agent; the active backend must support video generation (`supports_video_generation()`), for example OpenAI Videos or Google Gemini Omni.