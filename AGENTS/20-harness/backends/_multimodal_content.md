# `harness/encre/backends/_multimodal_content.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 718 lines |
| Tag | — |
| `__all__` | — |
| Source | [_multimodal_content.py](../../../harness/encre/backends/_multimodal_content.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `build_user_content_blocks` | function | `def build_user_content_blocks(prompt: str, attachments: list[dict[str, Any]] \| None, *, max_images: int=_MAX_IMAGES_PER_MESSAGE, text_formatter: Any=None, allowed_media: frozenset[str] \| None=None, notes: list[str] \| None=None) -> list[dict[str, Any]]` | Build a multimodal user content array from a prompt and attachments. | PUBLIC |
| `build_text_attachments` | function | `def build_text_attachments(attachments: list[dict[str, Any]] \| None, text_formatter: Any=None) -> str` | Render every attachment as text for models without vision support. | PUBLIC |
| `dehydrate_image_paths` | function | `def dehydrate_image_paths(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Replace inline base64 image bodies with ``file://`` references. | PUBLIC |
| `hydrate_image_paths` | function | `def hydrate_image_paths(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Expand ``file://`` image references into data URLs before a request. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_cached_image_data_url`, `_PROBE_PNG_CACHE`, `_probe_png_b64`, `_VISION_PROBE_CACHE`, `_VISION_PROBE_MAX_TOKENS`, `_vision_probe_png_b64`, `_vision_answer_verdict`, `_message_text`, `_openai_answer_text`, `_openai_responses_answer_text`, `_is_deepseek_backend`, `_google_answer_text`, `_probe_wav_bytes`, `_anthropic_headers`, `_apply_probe_sampling`, `_probe_openai_chat_protocol`, `_probe_openai_responses_protocol`, `_probe_openai_protocol`

## Module constants

| Name | Value |
|---|---|
| `_PROBE_PNG_CACHE` | `''` |
| `_VISION_PROBE_CACHE` | `''` |
| `_VISION_PROBE_MAX_TOKENS` | `512` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `build_user_content_blocks` | `def build_user_content_blocks(prompt: str, attachments: list[dict[str, Any]] \| None, *, max_images: int=_MAX_IMAGES_PER_MESSAGE, text_formatter: Any=None, allowed_media: frozenset[str] \| None=None) -> list[dict[str, Any]]` | Build a multimodal user content array from a prompt and attachments. | PUBLIC |
| `build_text_attachments` | `def build_text_attachments(attachments: list[dict[str, Any]] \| None, text_formatter: Any=None) -> str` | Render every attachment as text for models without vision support. | PUBLIC |
| `_cached_image_data_url` | `@lru_cache(maxsize=64) def _cached_image_data_url(path: str, _mtime_ns: int, _size: int) -> str` | Load, normalize and cache one on-disk image as a data URL. | INTERNAL |
| `dehydrate_image_paths` | `def dehydrate_image_paths(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Replace inline base64 image bodies with ``file://`` references. | PUBLIC |
| `hydrate_image_paths` | `def hydrate_image_paths(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Expand ``file://`` image references into data URLs before a request. | PUBLIC |
| `_probe_png_b64` | `def _probe_png_b64() -> str` | Return the base64 payload of the probe image. | INTERNAL |
| `_vision_probe_png_b64` | `def _vision_probe_png_b64() -> str` | Return a 128x96 PNG containing the digits ``42``. | INTERNAL |
| `_vision_answer_verdict` | `def _vision_answer_verdict(answer: str) -> str` | Interpret the model's answer to the vision probe. | INTERNAL |
| `_message_text` | `def _message_text(message: Any) -> str` | Extract visible text from an OpenAI-style assistant message, falling back to `reasoning_content`/`reasoning` when `content` is empty. | INTERNAL |
| `_openai_answer_text` | `def _openai_answer_text(data: dict[str, Any]) -> str` | Extract assistant text from an OpenAI chat-completions response body (including reasoning-content fallback). | INTERNAL |
| `_openai_responses_answer_text` | `def _openai_responses_answer_text(data: dict[str, Any]) -> str` | Extract assistant text from an OpenAI Responses API response body, including reasoning summary fallback. | INTERNAL |
| `_is_deepseek_backend` | `def _is_deepseek_backend(backend: Any) -> bool` | Whether the backend targets DeepSeek's OpenAI-compatible endpoint (`api_base_url`/`base_url` or model prefix). | INTERNAL |
| `_google_answer_text` | `def _google_answer_text(data: dict[str, Any]) -> str` | Extract assistant text from a Gemini generateContent response body. | INTERNAL |
| `_probe_wav_bytes` | `def _probe_wav_bytes() -> bytes` | Build a tiny valid mono PCM WAV used to probe audio endpoints. | INTERNAL |
| `_anthropic_headers` | `def _anthropic_headers(backend: Any) -> dict[str, str]` |  | INTERNAL |
| `_apply_probe_sampling` | `def _apply_probe_sampling(backend: Any, payload: dict[str, Any]) -> None` | Merge configured sampling overrides into a probe body when available. | INTERNAL |
| `_probe_openai_chat_protocol` | `async def _probe_openai_chat_protocol(backend: Any) -> str` | Probe vision through `/chat/completions` with a 512-token budget; DeepSeek gets `thinking={"type":"disabled"}`. | INTERNAL |
| `_probe_openai_responses_protocol` | `async def _probe_openai_responses_protocol(backend: Any) -> str` | Probe vision through `/responses` using `input_image`; DeepSeek gets `reasoning={"effort":"none"}`. | INTERNAL |
| `_probe_openai_protocol` | `async def _probe_openai_protocol(backend: Any) -> str` | Probe vision using the backend's selected wire protocol (Chat Completions or Responses). | INTERNAL |
