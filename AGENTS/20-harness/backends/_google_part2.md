# `harness/encre/backends/_google_part2.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 759 lines |
| Tag | — |
| `__all__` | — |
| Source | [_google_part2.py](../../../harness/encre/backends/_google_part2.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_GoogleBackend_Part2`

## Classes

### `_GoogleBackend_Part2`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_do_non_stream` | `async def _do_non_stream(url: str, body: dict[str, Any]) -> AsyncGenerator[BackendEvent]` | Execute a single non-streaming request to Gemini API. | INTERNAL |
| `_map_finish_reason` | `def _map_finish_reason(reason: str) -> str` | Map Google finish reasons to unified finish reasons. | INTERNAL |
| `context_window_size` | `def context_window_size() -> int` | Return the context window from the user's model registry. | PUBLIC |
| `count_tokens` | `def count_tokens(text: str) -> int` | Count tokens through the shared estimator (encre.utils.tokens). | PUBLIC |
| `_fetch_model_entries` | `async def _fetch_model_entries() -> list[dict[str, Any]]` | Fetch and cache raw /models entries; shared by `list_models` and `probe_context_window`. | INTERNAL |
| `list_models` | `async def list_models() -> list[str]` | Fetch available models from Google's models endpoint. | PUBLIC |
| `probe_context_window` | `async def probe_context_window() -> int` | Read the model's input token limit (`inputTokenLimit`) from Google's models endpoint, falling back to `context_window_size()`. | PUBLIC |
| `supports_thinking` | `def supports_thinking() -> bool` | Gemini 2.5 models support thinking/reasoning tokens. | PUBLIC |
| `supports_embeddings` | `def supports_embeddings() -> bool` |  | PUBLIC |
| `supports_files` | `def supports_files() -> bool` |  | PUBLIC |
| `supports_batch` | `def supports_batch() -> bool` |  | PUBLIC |
| `supports_fine_tuning` | `def supports_fine_tuning() -> bool` |  | PUBLIC |
| `supports_realtime` | `def supports_realtime() -> bool` |  | PUBLIC |
| `supports_vision_input` | `def supports_vision_input() -> bool` |  | PUBLIC |
| `create_embeddings` | `async def create_embeddings(input: str \| list[str], model: str \| None=None, _encoding_format: str='float', dimensions: int \| None=None, _user: str \| None=None, extra_params: dict[str, Any] \| None=None)` | Generate embedding vectors via ``models/{model}:batchEmbedContents``. | PUBLIC |
| `upload_file` | `async def upload_file(filename: str, content_b64: str, purpose: str='', mime_type: str='application/octet-stream', extra_params: dict[str, Any] \| None=None)` | Upload a file via the Gemini Files API (resumable upload). | PUBLIC |
| `list_files` | `async def list_files(_purpose: str \| None=None, limit: int=100, _after: str \| None=None, _order: str='desc', extra_params: dict[str, Any] \| None=None)` | List files via the Gemini Files API. | PUBLIC |
| `retrieve_file` | `async def retrieve_file(file_id: str)` | Fetch a file's metadata. | PUBLIC |
| `delete_file` | `async def delete_file(file_id: str) -> bool` | Delete an uploaded file by id. | PUBLIC |
| `create_fine_tuning_job` | `async def create_fine_tuning_job(training_file: str, model: str, hyperparameters=None, validation_file: str \| None=None, suffix: str \| None=None, extra_params: dict[str, Any] \| None=None)` | Create a Gemini supervised fine-tuning job. | PUBLIC |
| `_google_interaction` | `async def _google_interaction(payload: dict[str, Any]) -> dict[str, Any]` | POST an Interactions API request and return the decoded body. | INTERNAL |
| `_google_get_interaction` | `async def _google_get_interaction(interaction_id: str) -> dict[str, Any]` | GET an Interactions API object by id. | INTERNAL |
| `_google_aspect_ratio` | `@staticmethod def _google_aspect_ratio(size: str \| None) -> str \| None` | Convert `WxH` or ratio size to an Interactions aspect ratio. | INTERNAL |
| `_google_interaction_media` | `@staticmethod def _google_interaction_media(data: dict[str, Any], kind: str) -> list[dict[str, Any]]` | Collect `image` / `audio` / `video` blocks from Interaction steps. | INTERNAL |
| `_google_default_media_model` | `@staticmethod def _google_default_media_model(explicit, current, keywords, fallback) -> str` | Resolve a media model with an official Google default fallback. | INTERNAL |
| `_gemini_image` | `async def _gemini_image(prompt, model, *, image_b64=None, image_mime_type='image/png', n=1, size='1024x1024', extra_params=None)` | Generate/edit images through the Gemini Interactions API. | INTERNAL |
| `create_speech` | `async def create_speech(input, model=None, voice='Kore', response_format='pcm', speed=1.0, instructions=None, extra_params=None)` | Synthesise speech through the Gemini Interactions TTS API. | PUBLIC |

## Extended capability surface

- Capabilities: `supports_image_generation`, `supports_image_edit`, `supports_text_to_speech`,
  and `supports_video_generation` return `True`; `supports_fine_tuning` is not declared.
- Image generation/editing posts to `POST /interactions` with `response_format.type="image"`
  (`model`, `input` text/image blocks, `response_format.aspect_ratio`) and reads
  `steps[].type="model_output"` image blocks; default model is `gemini-nano-banana-2.1`.
  Legacy Imagen `:predict` and `generateContent` image payloads were removed.
- `create_speech` posts to `/interactions` with `response_format.type="audio"`,
  `generation_config.speech_config=[{voice}]`, and style annotations; default model is
  `gemini-3.8-flash-tts`.
- `generate_video` posts to `/interactions` with `response_format.type="video"` (and
  `generation_config.video_config.task="image_to_video"` for image input); default model is
  `gemini-omni-1.1-flash`. `retrieve_video` reads `GET /interactions/{id}` and parses
  `steps[].type="model_output"` video `data` / `uri` blocks.
- File upload strips any existing `/v1beta` suffix before joining `/upload/v1beta/files`;
  `download_file` returns raw content.
- Batch support includes `retrieve_batch`, `list_batches`, and `cancel_batch` over
  `batches/*`.
- `create_embeddings` sends the official `gemini-embedding-2`-style REST contract:
  each item in `requests[]` includes `model: "models/<id>"`, and both `gemini-embedding-2`
  and `gemini-embedding-001` are accepted by capability probing (404 falls through).
