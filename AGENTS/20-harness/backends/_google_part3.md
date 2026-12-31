# `harness/encre/backends/_google_part3.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 393 lines |
| Tag | — |
| `__all__` | — |
| Source | [_google_part3.py](../../../harness/encre/backends/_google_part3.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_GoogleBackend_Part3`

## Classes

### `_GoogleBackend_Part3`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `create_realtime_session` | `async def create_realtime_session(config=None, extra_params: dict[str, Any] \| None=None)` | Open a Gemini Live realtime session. | PUBLIC |
| `close_realtime_session` | `async def close_realtime_session(session) -> None` |  | PUBLIC |
| `supports_grounding` | `def supports_grounding() -> bool` | Gemini models support Google Search grounding. | PUBLIC |
| `generate_video` | `async def generate_video(prompt, model=None, image_b64=None, image_mime_type='image/png', size=None, seconds=None, extra_params=None)` | Start a Gemini Omni video generation through Interactions. | PUBLIC |
| `retrieve_video` | `async def retrieve_video(video_id, model=None, download=True, extra_params=None)` | Poll an Interaction and attach inline video bytes when needed. | PUBLIC |
| `_parse_google_interaction_video` | `def _parse_google_interaction_video(self, data: dict[str, Any], *, model: str)` | Convert an Interactions video response into `VideoGenerationResponse` using `self._google_interaction_media`. | INTERNAL |
| `retrieve_batch` | `async def retrieve_batch(batch_id: str)` | Fetch a Gemini batch by id. | PUBLIC |
| `list_batches` | `async def list_batches(...)` | List Gemini batches. | PUBLIC |
| `cancel_batch` | `async def cancel_batch(batch_id: str)` | Cancel an in-flight Gemini batch. | PUBLIC |
| `_parse_google_batch` | `def _parse_google_batch(self, data: dict[str, Any])` | Parse a Gemini batch response object. | INTERNAL |
| `create_batch` | `async def create_batch(self, requests, endpoint='/v1/models/{model}:generateContent', completion_window='24h', metadata=None, extra_params=None)` | Create a Gemini batch via the `batches` endpoint. | PUBLIC |
| `_open_gemini_live_transport` | `async def _open_gemini_live_transport(self, _model_name, _cfg, _extra_params)` | Build the Gemini Live WebSocket transport for `create_realtime_session`. | INTERNAL |
