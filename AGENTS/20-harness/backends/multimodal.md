# `harness/encre/backends/multimodal.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 343 lines |
| Tag | — |
| `__all__` | — |
| Source | [multimodal.py](../../../harness/encre/backends/multimodal.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `probe_multimodal_support` | async function | `async def probe_multimodal_support(backend: Any) -> str` | Probe whether a backend endpoint accepts image (multimodal) content. | PUBLIC |
| `probe_backend_capabilities` | async function | `async def probe_backend_capabilities(backend: Any, include_multimodal: bool=False) -> dict[str, str]` | Probe every node/endpoint the backend protocol exposes. | PUBLIC |
| `probe_reasoning_levels` | async function | `async def probe_reasoning_levels(backend_type: str, api_key: str, base_url: str, model_id: str, headers: dict[str, str] \| None=None, sampling: dict[str, float \| int] \| None=None) -> tuple[list[str], str]` | Verify reasoning levels live against the provider endpoint. | PUBLIC |
| `MultimodalMixin` | class | `class MultimodalMixin` | Mixin providing multimodal implementations for OpenAI-protocol backends. | PUBLIC |
| `sniff_image_mime` | function | `def sniff_image_mime(data: bytes) -> str \| None` | Detect an image MIME type from magic bytes; never trusts file extensions. | PUBLIC |
| `image_mime_for_path` | function | `def image_mime_for_path(path: str) -> str \| None` | Resolve an image MIME type from magic bytes, falling back to the extension table. | PUBLIC |
| `read_attachment_payload` | function | `def read_attachment_payload(att: dict[str, Any]) -> tuple[str \| None, bytes] \| None` | Resolve an attachment's raw bytes from inline base64/data URL or its on-disk path. | PUBLIC |
| `normalize_image_payload` | function | `def normalize_image_payload(data: bytes, declared_mime: str \| None) -> tuple[str, bytes] \| None` | Downscale/re-encode images to the intersection of provider limits (1568 px edge, 3.4 MB). | PUBLIC |
| `extract_image_source` | function | `def extract_image_source(part: dict[str, Any]) -> tuple[str, bytes] \| None` | Single decoder for inline image blocks (`image_url` data URL, Anthropic `source.base64`, flat data). | PUBLIC |
| `extract_image_url` | function | `def extract_image_url(part: dict[str, Any]) -> str \| None` | Return the remote `http(s)` image URL of a content part, if any. | PUBLIC |
| `build_user_content_blocks` | function | `def build_user_content_blocks(prompt: str, attachments: list[dict[str, Any]] \| None, *, max_images: int=_MAX_IMAGES_PER_MESSAGE, text_formatter: Any=None, allowed_media: frozenset[str] \| None=None) -> list[dict[str, Any]]` | Build a multimodal user content array; unreadable/over-budget images and media kinds the backend does not accept degrade to text notes. | PUBLIC |
| `describe_image_attachment` | function | `def describe_image_attachment(att: dict[str, Any], payload: tuple[str \| None, bytes] \| None=None) -> str` | Text projection for text-only models: format, dimensions, size, path + local OCR text. | PUBLIC |
| `build_text_attachments` | function | `def build_text_attachments(attachments: list[dict[str, Any]] \| None, text_formatter: Any=None) -> str` | Render every attachment as one text block when the active model has no vision. | PUBLIC |
| `extract_media_source` | function | `def extract_media_source(part: dict[str, Any]) -> tuple[str, bytes] \| None` | Decode a provider-agnostic `media` part (PDF/audio/video). | PUBLIC |
| `media_mime_for_attachment` | function | `def media_mime_for_attachment(att: dict[str, Any], declared: str, payload: tuple[str \| None, bytes] \| None) -> str \| None` | Resolve the PDF/audio/video MIME type of an attachment; SVG is excluded. | PUBLIC |
| `media_kind_of` | function | `def media_kind_of(media_type: str) -> str \| None` | Map a MIME type to the capability kind (`pdf`/`audio`/`video`). | PUBLIC |
| `declared_multimodal_kinds` | function | `def declared_multimodal_kinds(backend: Any) -> frozenset[str]` | Read the provider's `multimodal_input_kinds` declaration (image/pdf/audio/video); an explicit empty declaration stays empty. | PUBLIC |
| `multimodal_kinds_from_capabilities` | function | `def multimodal_kinds_from_capabilities(capabilities: Any) -> frozenset[str] \| None` | Resolve one model's declared input media kinds from its capability map. | PUBLIC |
| `dehydrate_image_paths` | function | `def dehydrate_image_paths(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Replace inline base64 bodies with `file://` references before writing session JSON. | PUBLIC |
| `hydrate_image_paths` | function | `def hydrate_image_paths(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Expand `file://` references back into data URLs and strip the internal `_path` key before a request. | PUBLIC |

**Multimodal input contract** — The harness speaks one lingua franca: an
OpenAI-style `image_url` block containing a `data:` URL. `run.py` builds it via
`build_user_content_blocks`; persistence (`session/persistence.py`) calls
`dehydrate_image_paths` so session JSON stores only `file://<abs path>`; the
model phase calls `hydrate_image_paths` before `backend.chat()` so every
backend receives inline bytes. Per-backend conversion stays in each backend
(`google.py`, `bedrock.py`, `anthropic.py`).

**Media matrix** — images are the universal format; non-image media uses a
provider-agnostic `media` part. The same table is encoded once on each backend
as `multimodal_input_kinds`, consumed both by request conversion and by the
capability probe:

| Provider | Image | PDF | Audio | Video |
|---|---|---|---|---|
| Google Gemini | ✅ | ✅ | ✅ | ✅ (`inline_data`) |
| Anthropic | ✅ | ✅ (`document`) | ❌ text note | ❌ text note |
| OpenAI (official) | ✅ | ✅ (`file`) | ❌ (only audio models accept `input_audio`) | ❌ text note |
| OpenAI-compatible | ✅ | ❌ text note | ❌ text note | ❌ text note |
| Alibaba DashScope | ✅ | ❌ text note | ✅ (`input_audio`, Omni models) | ✅ (`video_url`, VL models) |
| Volcengine Ark | ✅ | ❌ text note | ❌ text note | ✅ (`video_url`, Seed models) |
| Bedrock Converse | ✅ | ✅ (`document`) | ❌ text note | ❌ text note |

Verified against provider docs: Anthropic PDFs are `document` blocks (32 MB
request cap, 600 pages); OpenAI Chat Completions content parts are `text` /
`image_url` / `input_audio` (wav|mp3) / `file`; Gemini inline data accepts
images, audio, video and PDF; the Bedrock Converse support matrix lists
`Vision` and `Document chat` (pdf/csv/doc/docx/xls/xlsx/html/txt/md) — its
`VideoBlock` is Nova-specific and is not declared here.  DashScope documents
`input_audio` / `video` / `video_url`; Ark documents `video_url` (URL or
base64).  Audio/video on those two is model-specific, so the per-model
multimodal toggle is the user's statement that the selected model has it.

**Probe accuracy** — the vision probe sends a 128×96 PNG containing `42` and
checks the answer. `supported` requires the model to read the digits back or
answer without refusing; an explicit "I cannot see images" answer is
`unsupported`; a 200 whose answer is inconclusive is `unknown` (never a false
`supported`). A 400/415/422 only counts as `unsupported` when its body talks
about image/vision/media content; auth, 429, timeouts and 5xx stay `unknown`
instead of being cached as a permanent negative. The backend's declared
`supports_vision_input()` flag is **not** used to short-circuit the probe —
it is a per-class heuristic, and trusting it is what made validation unable to
tell whether a model was really multimodal.

**Capability keys** — `probe_backend_capabilities(..., include_multimodal=True)`
records `multimodal_input` (live image verdict) plus `multimodal_input_pdf`,
`multimodal_input_audio` and `multimodal_input_video` derived from the provider
declaration only when the image probe itself returned `supported` (a text-only
or inconclusive model never inherits its provider's extra media kinds). The
granular keys live in `ModelConfig.capabilities` per model, and
`declared_multimodal_kinds(backend)` returns the model's accepted kinds
intersected with the protocol surface.

## Internal-only symbols

Do not import these across components: `_REEXPORTED_IMPORTS`

## Module constants

| Name | Value |
|---|---|
| `IMAGE_EXTENSION_MIMES` | `{'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.gif': 'image/gif', '.webp': 'image/webp', '.bmp': 'image/bmp', '.tif': 'image/tiff', '.tiff': 'image/tiff', '.ico': 'image/x-icon', '.avif': 'image/avif', '.heic': 'image/heic', '.heif': 'image/heif'}` |
| `_SUPPORTED_IMAGE_MIMES` | `frozenset({'image/png', 'image/jpeg', 'image/webp', 'image/gif'})` |
| `_MAX_IMAGE_EDGE` | `1568` |
| `_MAX_IMAGE_BYTES` | `3400000` |
| `_MAX_MEDIA_BYTES` | `15000000` |
| `MULTIMODAL_INPUT_KINDS` | `('image', 'pdf', 'audio', 'video')` |
| `_MAX_IMAGES_PER_MESSAGE` | `10` |
| `IMAGE_PART_TYPES` | `frozenset({'image_url', 'image', 'input_image'})` |
| `_MAX_OCR_TEXT_CHARS` | `4000` |
| `_LOG` | `logging.getLogger('encre.backend.multimodal')` |
| `_PROBE_PNG_B64` | `'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='` |
| `_PROBE_NODE_TIMEOUT` | `4.0` |
| `_PROBE_CHAT_TIMEOUT` | `12.0` |
| `_PROBE_REASONING_TIMEOUT` | `35.0` |
| `_PROBE_TOTAL_TIMEOUT` | `20.0` |
| `_NODE_CHAT` | `'chat'` |
| `_NODE_RESPONSES` | `'responses'` |
| `_NODE_IMAGES_GENERATION` | `'images_generation'` |
| `_NODE_IMAGES_EDIT` | `'images_edit'` |
| `_NODE_IMAGES_VARIATION` | `'images_variation'` |
| `_NODE_AUDIO_TRANSLATION` | `'audio_translation'` |
| `_NODE_EMBEDDINGS` | `'embeddings'` |
| `_NODE_MODERATION` | `'moderation'` |
| `_NODE_FILES` | `'files'` |
| `_NODE_BATCHES` | `'batches'` |
| `_NODE_FINE_TUNING` | `'fine_tuning'` |
| `_NODE_REALTIME` | `'realtime'` |
| `_NODE_MODELS` | `'models'` |
| `_NODE_MULTIMODAL_INPUT` | `'multimodal_input'` |
| `_ALL_NODES` | `(_NODE_CHAT, _NODE_RESPONSES, _NODE_IMAGES_GENERATION, _NODE_IMAGES_EDIT, _NODE_IMAGES_VARIATION, _NODE_AUDIO_TRANSLATIO…` |
| `_REASONING_LEVEL_CANDIDATES` | `('minimal', 'low', 'medium', 'high', 'xhigh', 'max')` |
| `_LEVEL_KWARG_KEYS` | `('reasoning_effort', 'thinking_level', 'thinking_effort')` |
| `_PROBE_THINKING_BUDGET` | `1024` |
| `_PROBE_THINKING_MAX_TOKENS` | `2048` |

## Classes

### `MultimodalMixin`

Visibility: **PUBLIC** · Mixin providing multimodal implementations for OpenAI-protocol backends.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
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
| `generate_image` | `async def generate_image(prompt: str, model: str \| None=None, n: int=1, size: str='1024x1024', quality: str='standard', response_format: str='b64_json', style: str \| None=None, user: str \| None=None, extra_params: dict[str, Any] \| None=None) -> ImageGenerationResponse` | Generate one or more images using the OpenAI Images API. | PUBLIC |
| `edit_image` | `async def edit_image(prompt: str, image_b64: str, mask_b64: str \| None=None, model: str \| None=None, n: int=1, size: str='1024x1024', response_format: str='b64_json', extra_params: dict[str, Any] \| None=None) -> ImageGenerationResponse` | Edit (inpaint) an image via the OpenAI Images edits endpoint. | PUBLIC |
| `create_image_variation` | `async def create_image_variation(image_b64: str, model: str \| None=None, n: int=1, size: str='1024x1024', response_format: str='b64_json', extra_params: dict[str, Any] \| None=None) -> ImageGenerationResponse` | Produce image variations via the OpenAI Images variations endpoint. | PUBLIC |
| `translate_audio` | `async def translate_audio(audio_b64: str, model: str \| None=None, response_format: str='json', temperature: float=0.0, prompt: str \| None=None, extra_params: dict[str, Any] \| None=None) -> AudioResult` | Translate audio into English text via the OpenAI Whisper endpoint. | PUBLIC |
| `create_embeddings` | `async def create_embeddings(input: str \| list[str], model: str \| None=None, encoding_format: str='float', dimensions: int \| None=None, user: str \| None=None, extra_params: dict[str, Any] \| None=None) -> EmbeddingResponse` | Generate embedding vectors using the OpenAI embeddings endpoint. | PUBLIC |
| `create_moderation` | `async def create_moderation(input: str \| list[str], model: str \| None=None, extra_params: dict[str, Any] \| None=None) -> ModerationResponse` | Classify input text via the OpenAI moderation endpoint. | PUBLIC |
| `upload_file` | `async def upload_file(filename: str, content_b64: str, purpose: str='assistants', mime_type: str='application/octet-stream', extra_params: dict[str, Any] \| None=None) -> FileObject` | Upload a file via the OpenAI Files multipart endpoint. | PUBLIC |
| `list_files` | `async def list_files(purpose: str \| None=None, limit: int=100, after: str \| None=None, order: str='desc', extra_params: dict[str, Any] \| None=None) -> FileListResponse` | List files via the OpenAI Files endpoint. | PUBLIC |
| `retrieve_file` | `async def retrieve_file(file_id: str) -> FileObject` | Fetch a file's metadata by id. | PUBLIC |
| `delete_file` | `async def delete_file(file_id: str) -> bool` | Delete an uploaded file. Returns ``True`` on success. | PUBLIC |
| `download_file` | `async def download_file(file_id: str) -> ProviderFileContent` | Download the raw content of a file. | PUBLIC |
| `create_batch` | `async def create_batch(requests: list[BatchRequest], endpoint: str='/v1/chat/completions', completion_window: str='24h', metadata: dict[str, Any] \| None=None, extra_params: dict[str, Any] \| None=None) -> BatchObject` | Create an OpenAI batch. | PUBLIC |
| `retrieve_batch` | `async def retrieve_batch(batch_id: str) -> BatchObject` | Fetch a batch by id. | PUBLIC |
| `list_batches` | `async def list_batches(limit: int=20, after: str \| None=None, extra_params: dict[str, Any] \| None=None) -> BatchListResponse` | List recent batches. | PUBLIC |
| `cancel_batch` | `async def cancel_batch(batch_id: str) -> BatchObject` | Cancel an in-flight batch. | PUBLIC |
| `create_fine_tuning_job` | `async def create_fine_tuning_job(training_file: str, model: str, hyperparameters: FineTuneHyperparameters \| None=None, validation_file: str \| None=None, suffix: str \| None=None, extra_params: dict[str, Any] \| None=None) -> FineTuneJob` | Create a fine-tuning job. | PUBLIC |
| `retrieve_fine_tuning_job` | `async def retrieve_fine_tuning_job(job_id: str) -> FineTuneJob` | Fetch a fine-tuning job by id. | PUBLIC |
| `list_fine_tuning_jobs` | `async def list_fine_tuning_jobs(limit: int=20, after: str \| None=None, extra_params: dict[str, Any] \| None=None) -> FineTuneJobList` | List recent fine-tuning jobs. | PUBLIC |
| `list_fine_tuning_events` | `async def list_fine_tuning_events(job_id: str, limit: int=20, after: str \| None=None, extra_params: dict[str, Any] \| None=None) -> list[FineTuneEvent]` | List the event log of a fine-tuning job. | PUBLIC |
| `cancel_fine_tuning_job` | `async def cancel_fine_tuning_job(job_id: str) -> FineTuneJob` | Cancel an in-flight fine-tuning job. | PUBLIC |
| `create_response` | `async def create_response(input: str \| list[dict[str, Any]], model: str \| None=None, instructions: str \| None=None, tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_output_tokens: int \| None=None, stream: bool=False, background: bool=False, previous_response_id: str \| None=None, extra_params: dict[str, Any] \| None=None) -> ResponseObject` | Call the OpenAI Responses API. | PUBLIC |
| `retrieve_response` | `async def retrieve_response(response_id: str) -> ResponseObject` | Fetch a previously-created response by id. | PUBLIC |
| `delete_response` | `async def delete_response(response_id: str) -> bool` | Delete a previously-created response by id. | PUBLIC |
| `create_realtime_session` | `async def create_realtime_session(config: RealtimeSessionConfig \| None=None, extra_params: dict[str, Any] \| None=None) -> RealtimeSession` | Open a Realtime WebSocket session. | PUBLIC |
| `close_realtime_session` | `async def close_realtime_session(session: RealtimeSession) -> None` | Close a previously-opened Realtime session. | PUBLIC |
| `provider_name` | `def provider_name() -> str` | Return the provider identifier used for result tagging. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `probe_multimodal_support` | `async def probe_multimodal_support(backend: Any) -> str` | Probe whether a backend endpoint accepts image (multimodal) content. | PUBLIC |
| `probe_backend_capabilities` | `async def probe_backend_capabilities(backend: Any, include_multimodal: bool=False) -> dict[str, str]` | Probe every node/endpoint the backend protocol exposes. | PUBLIC |
| `probe_reasoning_levels` | `async def probe_reasoning_levels(backend_type: str, api_key: str, base_url: str, model_id: str, headers: dict[str, str] \| None=None, sampling: dict[str, float \| int] \| None=None) -> tuple[list[str], str]` | Verify reasoning levels live against the provider endpoint. | PUBLIC |
