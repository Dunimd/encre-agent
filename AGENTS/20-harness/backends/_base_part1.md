# `harness/encre/backends/_base_part1.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 583 lines |
| Tag | — |
| `__all__` | — |
| Source | [_base_part1.py](../../../harness/encre/backends/_base_part1.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_BaseBackend_Part1`

## Classes

### `_BaseBackend_Part1`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_merge_sampling_overrides` | `def _merge_sampling_overrides(data: dict[str, Any], mapping: dict[str, str] \| None=None) -> dict[str, Any]` | Overlay user-configured sampling params onto a request body. | INTERNAL |
| `supports_thinking` | `def supports_thinking() -> bool` | Return True if the backend can extract reasoning/thinking tokens. | PUBLIC |
| `supports_prompt_caching` | `def supports_prompt_caching() -> bool` | Return True if the backend can request prompt caching. | PUBLIC |
| `count_tokens` | `def count_tokens(_text: str) -> int` | Estimate the token count for a given text string. | PUBLIC |
| `list_models` | `async def list_models() -> list[str]` | Return the list of available model IDs from this provider. | PUBLIC |
| `probe_context_window` | `async def probe_context_window() -> int` | Resolve the model's real context window from provider metadata; default delegates to `context_window_size()`. | PUBLIC |
| `_extract_context_window` | `@staticmethod def _extract_context_window(meta: Any) -> int` | Shared parser for context-window fields across provider model metadata. | INTERNAL |
| `aclose` | `async def aclose() -> None` | Release any resources held by this backend. | PUBLIC |
| `supports_image_generation` | `def supports_image_generation() -> bool` | Return True if the backend can generate or edit images. | PUBLIC |
| `supports_image_edit` | `def supports_image_edit() -> bool` | Return True if the backend can edit (inpaint) images. | PUBLIC |
| `supports_image_variation` | `def supports_image_variation() -> bool` | Return True if the backend can produce image variations. | PUBLIC |
| `supports_embeddings` | `def supports_embeddings() -> bool` | Return True if the backend can produce embedding vectors. | PUBLIC |
| `supports_moderation` | `def supports_moderation() -> bool` | Return True if the backend exposes a moderation endpoint. | PUBLIC |
| `supports_files` | `def supports_files() -> bool` | Return True if the backend exposes a file management endpoint. | PUBLIC |
| `supports_batch` | `def supports_batch() -> bool` | Return True if the backend exposes batch processing endpoints. | PUBLIC |
| `supports_fine_tuning` | `def supports_fine_tuning() -> bool` | Return True if the backend exposes fine-tuning endpoints. | PUBLIC |
| `supports_realtime` | `def supports_realtime() -> bool` | Return True if the backend exposes a Realtime / WebSocket endpoint. | PUBLIC |
| `supports_responses_api` | `def supports_responses_api() -> bool` | Return True if the backend implements the OpenAI Responses API. | PUBLIC |
| `supports_vision_input` | `def supports_vision_input() -> bool` | Return True if the chat() method can accept image inputs. | PUBLIC |
| `generate_image` | `async def generate_image(_prompt: str, _model: str \| None=None, _n: int=1, _size: str='1024x1024', _quality: str='standard', _response_format: str='b64_json', _style: str \| None=None, _user: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> ImageGenerationResponse` | Generate one or more images from a text prompt. | PUBLIC |
| `edit_image` | `async def edit_image(_prompt: str, _image_b64: str, _mask_b64: str \| None=None, _model: str \| None=None, _n: int=1, _size: str='1024x1024', _response_format: str='b64_json', _extra_params: dict[str, Any] \| None=None) -> ImageGenerationResponse` | Edit an image (inpaint) using a prompt and optional mask. | PUBLIC |
| `create_image_variation` | `async def create_image_variation(_image_b64: str, _model: str \| None=None, _n: int=1, _size: str='1024x1024', _response_format: str='b64_json', _extra_params: dict[str, Any] \| None=None) -> ImageGenerationResponse` | Produce variations of a source image. | PUBLIC |
| `translate_audio` | `async def translate_audio(_audio_b64: str, _model: str \| None=None, _response_format: str='json', _temperature: float=0.0, _prompt: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> AudioResult` | Translate non-English audio into English text. | PUBLIC |
| `create_embeddings` | `async def create_embeddings(_input: str \| list[str], _model: str \| None=None, _encoding_format: str='float', _dimensions: int \| None=None, _user: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> EmbeddingResponse` | Generate embedding vectors for the given text input(s). | PUBLIC |
| `create_moderation` | `async def create_moderation(_input: str \| list[str], _model: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> ModerationResponse` | Classify whether text violates the provider's content policy. | PUBLIC |
| `upload_file` | `async def upload_file(_filename: str, _content_b64: str, _purpose: str='assistants', _mime_type: str='application/octet-stream', _extra_params: dict[str, Any] \| None=None) -> FileObject` | Upload a file to the provider's storage. | PUBLIC |
| `list_files` | `async def list_files(_purpose: str \| None=None, _limit: int=100, _after: str \| None=None, _order: str='desc', _extra_params: dict[str, Any] \| None=None) -> FileListResponse` | List files previously uploaded to the provider. | PUBLIC |
| `retrieve_file` | `async def retrieve_file(_file_id: str) -> FileObject` | Fetch metadata for a single uploaded file. | PUBLIC |
| `delete_file` | `async def delete_file(_file_id: str) -> bool` | Delete an uploaded file. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `format_backend_error` | `def format_backend_error(exc: BaseException, prefix: str='') -> str` | Render a backend/HTTP exception into a human-readable message. | PUBLIC |
| `normalize_usage` | `def normalize_usage(raw: dict[str, Any] \| None) -> dict[str, Any]` | Normalize provider-specific usage fields to the standard key set. | PUBLIC |

## Extended capability flags and default methods

`BaseBackend` declares the optional-capability flags and safe default methods used by the
media, video, rerank, and decisions tools:

- Flags (default `False`): `supports_audio_transcription`, `supports_audio_translation`,
  `supports_text_to_speech`, `supports_video_generation`, `supports_rerank`,
  `supports_decisions`.
- Default methods: `transcribe_audio`, `create_speech`, `generate_video`, `retrieve_video`,
  `rerank`, `create_decision`.
- Extended result types come from `encre.utils.types` (`AudioResult`,
  `VideoGenerationResponse`, `VideoResult`, `RerankResponse`, `RerankResult`,
  `DecisionResponse`, `DecisionAnswer`).
