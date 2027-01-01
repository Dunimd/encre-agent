# `harness/encre/backends/_multimodal_generation.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 826 lines |
| Tag | — |
| `__all__` | — |
| Source | [_multimodal_generation.py](../../../harness/encre/backends/_multimodal_generation.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `probe_reasoning_levels` | function | `async def probe_reasoning_levels(backend_type: str, api_key: str, base_url: str, model_id: str, headers: dict[str, str] \| None=None, sampling: dict[str, float \| int] \| None=None, protocol: str='') -> tuple[list[str], str]` | Verify reasoning levels live against the provider endpoint using the selected wire protocol. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_probe_common_nodes`, `_backend_honors_level`, `_MultimodalGenerationMixin`

## Classes

### `_MultimodalGenerationMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_resolve_media_model` | `def _resolve_media_model(model: str \| None, keywords: tuple[str, ...], openai_fallback: str) -> str` | Resolve operation model and apply official OpenAI fallback when needed. | INTERNAL |
| `supports_image_generation` | `def supports_image_generation() -> bool` |  | PUBLIC |
| `supports_image_edit` | `def supports_image_edit() -> bool` |  | PUBLIC |
| `supports_image_variation` | `def supports_image_variation() -> bool` |  | PUBLIC |
| `supports_embeddings` | `def supports_embeddings() -> bool` |  | PUBLIC |
| `supports_moderation` | `def supports_moderation() -> bool` |  | PUBLIC |
| `supports_files` | `def supports_files() -> bool` |  | PUBLIC |
| `supports_batch` | `def supports_batch() -> bool` |  | PUBLIC |
| `supports_fine_tuning` | `def supports_fine_tuning() -> bool` |  | PUBLIC |
| `supports_responses_api` | `def supports_responses_api() -> bool` |  | PUBLIC |
| `supports_realtime` | `def supports_realtime() -> bool` |  | PUBLIC |
| `_multimodal_base` | `def _multimodal_base() -> str` | Return the API root URL with any ``/chat/completions`` suffix stripped. | INTERNAL |
| `_endpoint_path` | `def _endpoint_path(_key: str, default: str) -> str` | Resolve an optional provider endpoint path override. | INTERNAL |
| `_video_request_transport` | `def _video_request_transport() -> str` | Return the video request encoding (`multipart` / `json`). | INTERNAL |
| `_request_url` | `def _request_url(path: str) -> str` | Join a path to the multimodal base while preserving absolute URLs. | INTERNAL |
| `_post_json` | `def _post_json(_path: str, _payload: dict[str, Any], *, _timeout: float \| None=None) -> dict[str, Any]` | Synchronous wrapper used internally for non-streaming JSON POSTs. | INTERNAL |
| `_post_json_async` | `async def _post_json_async(path: str, payload: dict[str, Any] \| None=None, *, timeout: float \| None=None, headers: dict[str, str] \| None=None) -> dict[str, Any]` | POST a JSON payload (with optional per-request headers) and return the parsed response body. | INTERNAL |
| `_get_json_async` | `async def _get_json_async(path: str, params: dict[str, Any] \| None=None, *, timeout: float \| None=None) -> dict[str, Any]` | GET a JSON endpoint and return the parsed response body. | INTERNAL |
| `_delete_async` | `async def _delete_async(path: str, params: dict[str, Any] \| None=None) -> httpx.Response` | Issue a DELETE request and return the raw response. | INTERNAL |
| `_post_multipart_async` | `async def _post_multipart_async(path: str, data: dict[str, Any], files: dict[str, Any] \| None=None) -> dict[str, Any]` | POST multipart/form-data and return the parsed response body. | INTERNAL |
| `generate_image` | `async def generate_image(prompt: str, model: str \| None=None, n: int=1, size: str='1024x1024', quality: str='standard', response_format: str='b64_json', style: str \| None=None, user: str \| None=None, extra_params: dict[str, Any] \| None=None) -> ImageGenerationResponse` | Generate one or more images using the OpenAI Images API. | PUBLIC |
| `edit_image` | `async def edit_image(prompt: str, image_b64: str, mask_b64: str \| None=None, model: str \| None=None, n: int=1, size: str='1024x1024', response_format: str='b64_json', extra_params: dict[str, Any] \| None=None) -> ImageGenerationResponse` | Edit (inpaint) an image via the OpenAI Images edits endpoint. | PUBLIC |
| `create_image_variation` | `async def create_image_variation(image_b64: str, model: str \| None=None, n: int=1, size: str='1024x1024', response_format: str='b64_json', extra_params: dict[str, Any] \| None=None) -> ImageGenerationResponse` | Produce image variations via the OpenAI Images variations endpoint. | PUBLIC |
| `_transcribe_or_translate` | `async def _transcribe_or_translate(path: str, audio_b64: str, filename: str, mime_type: str, model: str \| None, response_format: str, temperature: float, prompt: str \| None, extra_params: dict[str, Any] \| None) -> AudioResult` |  | INTERNAL |
| `translate_audio` | `async def translate_audio(audio_b64: str, model: str \| None=None, response_format: str='json', temperature: float=0.0, prompt: str \| None=None, extra_params: dict[str, Any] \| None=None) -> AudioResult` | Translate audio into English text via the OpenAI Whisper endpoint. | PUBLIC |
| `retrieve_file` | `async def retrieve_file(file_id: str) -> FileObject` | Fetch a file's metadata by id. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `probe_reasoning_levels` | `async def probe_reasoning_levels(backend_type: str, api_key: str, base_url: str, model_id: str, headers: dict[str, str] \| None=None, sampling: dict[str, float \| int] \| None=None, protocol: str='') -> tuple[list[str], str]` | Verify reasoning levels live against the provider endpoint using the selected wire protocol. | PUBLIC |

## Extended audio capability surface

- Capability flags default to `False` on the mixin; concrete backends/profile flags opt in.
- `_probe_common_nodes(backend, include_multimodal, selected_nodes=None)` probes only selected
  nodes; it also covers transcription, TTS, video generation, rerank and structured decisions.
- `transcribe_audio` posts multipart to `/audio/transcriptions` and returns `AudioResult`.
- `translate_audio` posts multipart to `/audio/translations`; `extra_params["mime_type"]`
  is consumed locally and not sent as a form field (the filename extension follows that MIME
  type). Ollama's `to_language` extension is forwarded only when `provider_name()=="ollama"`.
- `create_speech` posts JSON to `/audio/speech` and returns `AudioResult` with base64 audio.
  Ollama omits `voice` when unset (its default voice applies) and rejects speeds other than 1.0.
- OpenAI operation defaults: images `gpt-image-2.5-sunburst`, transcription `gpt-transcribe`,
  translation `whisper-1`, TTS `gpt-4o-mini-tts` (used only when no operation-specific model
  is configured). Image variations still require an explicit DALL-E 2/legacy model.
- `_post_multipart_async` manually encodes an empty-file multipart body so endpoints such as
  `/v1/videos` remain `multipart/form-data` even without an uploaded file.
- Added flags: `supports_audio_transcription`, `supports_audio_translation`,
  `supports_text_to_speech`, `supports_video_generation`, `supports_rerank`,
  `supports_decisions`.
- Reasoning-level probing resolves the thinking family through `_thinking_protocol_family(backend_type, protocol)`
  so `anthropic_compatible`, `google_compatible` and protocol-carrying OpenAI-compatible
  vendors get their real levels; backends whose `supports_thinking()` is false (Local) are
  skipped instead of being marked reasoning-capable.
