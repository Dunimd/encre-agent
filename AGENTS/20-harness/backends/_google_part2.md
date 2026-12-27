# `harness/encre/backends/_google_part2.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 574 lines |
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
| `list_models` | `async def list_models() -> list[str]` | Fetch available models from Google's models endpoint. | PUBLIC |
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
| `create_batch` | `async def create_batch(requests, endpoint: str='/v1/models/{model}:generateContent', completion_window: str='24h', metadata: dict[str, Any] \| None=None, extra_params: dict[str, Any] \| None=None)` | Create a Gemini batch via ``batches`` endpoint. | PUBLIC |
| `create_fine_tuning_job` | `async def create_fine_tuning_job(training_file: str, model: str, hyperparameters=None, validation_file: str \| None=None, suffix: str \| None=None, extra_params: dict[str, Any] \| None=None)` | Create a Gemini supervised fine-tuning job. | PUBLIC |
| `_open_gemini_live_transport` | `async def _open_gemini_live_transport(_model_name, _cfg, _extra_params)` |  | INTERNAL |
