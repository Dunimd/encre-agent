# `harness/encre/backends/google.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 137 lines |
| Tag | — |
| `__all__` | — |
| Source | [google.py](../../../harness/encre/backends/google.py) |

## Multimodal input

`_convert_messages` maps image blocks to Gemini `inline_data` through the
shared decoders `multimodal.extract_image_source` / `extract_image_url`: the
`data:<mime>;base64,` header is stripped (Gemini requires the raw base64
payload as `data`), and its MIME type is carried through instead of being
hard-coded to `image/jpeg`. `http(s)` URLs become `file_data.file_uri`;
Anthropic-style `image`/`source` blocks are unwrapped by the same decoder.
Provider-agnostic `media` parts (PDF/audio/video) map to `inline_data` with
their real MIME type — Gemini is the one provider that accepts all of them.

## Native compaction

Google `generateContent` / `streamGenerateContent` has no provider-native
compaction endpoint or request field (Gemini Live's `contextWindowCompression`
belongs to the WebSocket Live API, not this backend). `GoogleBackend` keeps
`supports_native_compaction() == False`; `CompactEngine` compacts older
completed turns with the canonical local summariser and keeps the active tail
verbatim, matching Google's own guidance for long tool-using histories.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `GoogleBackend` | class | `class GoogleBackend` | Google Gemini protocol backend; model-agnostic, no built-in model. | PUBLIC |

## Classes

### `GoogleBackend` (BaseBackend)

Visibility: **PUBLIC** · Google Gemini protocol backend; model-agnostic, no built-in model.

| Field | Type | Default |
|---|---|---|
| `multimodal_input_kinds` | `frozenset[str]` | `frozenset({'image', 'pdf', 'audio', 'video'})` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `chat` | `async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True, enable_caching: bool=False, cache_edits_state: Any=None) -> AsyncGenerator[BackendEvent]` | Send a chat completion request and stream back events. | PUBLIC |
| `supports_tool_calling` | `def supports_tool_calling() -> bool` | Gemini models support function calling via functionDeclarations. | PUBLIC |
| `context_window_size` | `def context_window_size() -> int` | Return the context window size for Gemini models. | PUBLIC |
| `count_tokens` | `def count_tokens(text: str) -> int` | Estimate token count using tiktoken or char/4 heuristic. | PUBLIC |
| `list_models` | `async def list_models() -> list[str]` | Fetch available models from Google's models endpoint. | PUBLIC |
| `aclose` | `async def aclose() -> None` | Close the HTTP client session. | PUBLIC |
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
| `create_realtime_session` | `async def create_realtime_session(config=None, extra_params: dict[str, Any] \| None=None)` | Open a Gemini Live realtime session. | PUBLIC |
| `close_realtime_session` | `async def close_realtime_session(session) -> None` |  | PUBLIC |
| `supports_grounding` | `def supports_grounding() -> bool` | Gemini models support Google Search grounding. | PUBLIC |
