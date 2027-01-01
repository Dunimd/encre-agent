# `harness/encre/backends/base.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 195 lines |
| Tag | — |
| `__all__` | — |
| Source | [base.py](../../../harness/encre/backends/base.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `format_backend_error` | function | `def format_backend_error(exc: BaseException, prefix: str='') -> str` | Render a backend/HTTP exception into a human-readable message. | PUBLIC |
| `normalize_usage` | function | `def normalize_usage(raw: dict[str, Any] \| None, *, input_excludes_cache: bool=False) -> dict[str, Any]` | Normalize provider-specific usage fields to the standard key set; `input_tokens_total` is the canonical full prompt count (cache-hit denominator), and duplicate cache-hit/write aliases in one payload are de-duplicated with `max` instead of summed. Covers OpenAI Chat/Responses (`prompt_tokens_details` / `input_tokens_details` cached + cache-write tokens), Anthropic Messages, Google Gemini, AWS Bedrock Converse (`inputTokens` excludes cache reads/writes), DeepSeek, Tencent TokenHub, Kimi/Qwen cache-creation breakdowns, and llama.cpp `timings.cache_n`. | PUBLIC |
| `BaseBackend` | class | `class BaseBackend` | Abstract base class for LLM provider backends. | PUBLIC |
| `NativeCompaction` | class | `@dataclass(frozen=True) class NativeCompaction` | Provider-issued replayable compaction checkpoint: readable `summary`, `protocol`, `scope`, replay payload (`block` or `output_items`), `response_id`, `usage`, `meta`; `is_valid()`/`to_record()`. | PUBLIC |
| `find_native_compaction` | function | `def find_native_compaction(message: Any, *, protocol: str, scope: str) -> dict[str, Any] \| None` | Return a checkpoint message's replay record only when protocol and scope match the active backend. | PUBLIC |
| `NATIVE_COMPACTION_PROTOCOL_ANTHROPIC` | constant | `'anthropic-messages'` | Protocol tag for signed Anthropic compaction blocks. | PUBLIC |
| `NATIVE_COMPACTION_PROTOCOL_OPENAI_RESPONSES` | constant | `'openai-responses'` | Protocol tag for OpenAI Responses encrypted compaction windows. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_USAGE_STANDARD_KEYS` | `('input_tokens', 'output_tokens', 'total_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens', 'cache_delet…` |

## Classes

### `BaseBackend` (ABC)

Visibility: **PUBLIC** · Abstract base class for LLM provider backends.

| Field | Type | Default |
|---|---|---|
| `sampling_overrides` | `dict[str, Any]` | `{}` |
| `multimodal_input_kinds` | `frozenset[str]` | `frozenset({'image'})` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `chat` | `@abstractmethod async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True, enable_caching: bool=False, cache_edits_state: Any=None, response_format: dict[str, Any] \| None=None) -> AsyncGenerator[BackendEvent]` | Send a chat completion request and stream back events. | PUBLIC |
| `supports_tool_calling` | `@abstractmethod def supports_tool_calling() -> bool` | Return True if the backend/model supports function/tool calling. | PUBLIC |
| `context_window_size` | `@abstractmethod def context_window_size() -> int` | Return the maximum context window size in tokens. | PUBLIC |
| `supports_thinking` | `def supports_thinking() -> bool` | Return True if the backend can extract reasoning/thinking tokens. | PUBLIC |
| `supports_prompt_caching` | `def supports_prompt_caching() -> bool` | Return True if the backend can request prompt caching. | PUBLIC |
| `count_tokens` | `def count_tokens(_text: str) -> int` | Estimate the token count for a given text string. | PUBLIC |
| `list_models` | `async def list_models() -> list[str]` | Return the list of available model IDs from this provider. | PUBLIC |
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
| `supports_native_compaction` | `def supports_native_compaction() -> bool` | Return True when the provider exposes a server-side compaction API (default False). | PUBLIC |
| `native_compaction_scope` | `def native_compaction_scope() -> str` | Return the `protocol|provider|base_url` affinity key used to gate checkpoint replay. | PUBLIC |
| `native_compact` | `async def native_compact(messages: list[dict[str, Any]], *, max_tokens: int=4096, tools: list[dict[str, Any]] \| None=None) -> NativeCompaction \| None` | Compact messages server-side into a replayable checkpoint; None falls back to local summarisation. | PUBLIC |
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
| `download_file` | `async def download_file(_file_id: str) -> ProviderFileContent` | Download the raw content of an uploaded file. | PUBLIC |
| `create_batch` | `async def create_batch(_requests: list[BatchRequest], _endpoint: str='/v1/chat/completions', _completion_window: str='24h', _metadata: dict[str, Any] \| None=None, _extra_params: dict[str, Any] \| None=None) -> BatchObject` | Create a batch of API requests for asynchronous processing. | PUBLIC |
| `retrieve_batch` | `async def retrieve_batch(_batch_id: str) -> BatchObject` | Fetch the current state of a batch. | PUBLIC |
| `list_batches` | `async def list_batches(_limit: int=20, _after: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> BatchListResponse` | List the most recent batches. | PUBLIC |
| `cancel_batch` | `async def cancel_batch(_batch_id: str) -> BatchObject` | Cancel an in-flight batch. | PUBLIC |
| `create_fine_tuning_job` | `async def create_fine_tuning_job(_training_file: str, _model: str, _hyperparameters: FineTuneHyperparameters \| None=None, _validation_file: str \| None=None, _suffix: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> FineTuneJob` | Create a supervised fine-tuning job. | PUBLIC |
| `retrieve_fine_tuning_job` | `async def retrieve_fine_tuning_job(_job_id: str) -> FineTuneJob` | Fetch a fine-tuning job by id. | PUBLIC |
| `list_fine_tuning_jobs` | `async def list_fine_tuning_jobs(_limit: int=20, _after: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> FineTuneJobList` | List the most recent fine-tuning jobs. | PUBLIC |
| `list_fine_tuning_events` | `async def list_fine_tuning_events(_job_id: str, _limit: int=20, _after: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> list[FineTuneEvent]` | List the event log of a fine-tuning job. | PUBLIC |
| `cancel_fine_tuning_job` | `async def cancel_fine_tuning_job(_job_id: str) -> FineTuneJob` | Cancel an in-flight fine-tuning job. | PUBLIC |
| `create_realtime_session` | `async def create_realtime_session(_config: RealtimeSessionConfig \| None=None, _extra_params: dict[str, Any] \| None=None) -> RealtimeSession` | Open a Realtime (WebSocket) session with the provider. | PUBLIC |
| `close_realtime_session` | `async def close_realtime_session(_session: RealtimeSession) -> None` | Close a previously-opened Realtime session. | PUBLIC |
| `create_response` | `async def create_response(_input: str \| list[dict[str, Any]], _model: str \| None=None, _instructions: str \| None=None, _tools: list[dict[str, Any]] \| None=None, _tool_choice: str='auto', _temperature: float=0.0, _max_output_tokens: int \| None=None, _stream: bool=False, _background: bool=False, _previous_response_id: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> ResponseObject` | Call the OpenAI Responses API (unified chat + tools endpoint). | PUBLIC |
| `retrieve_response` | `async def retrieve_response(_response_id: str) -> ResponseObject` | Fetch a previously-created response by id. | PUBLIC |
| `delete_response` | `async def delete_response(_response_id: str) -> bool` | Delete a previously-created response by id. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `format_backend_error` | `def format_backend_error(exc: BaseException, prefix: str='') -> str` | Render a backend/HTTP exception into a human-readable message. | PUBLIC |
| `normalize_usage` | `def normalize_usage(raw: dict[str, Any] \| None) -> dict[str, Any]` | Normalize provider-specific usage fields to the standard key set. | PUBLIC |

## Native compaction capability

`NativeCompaction` is the single replayable checkpoint contract shared by all
providers. `native_compact(messages, *, max_tokens=4096, tools=None)` returns a
`NativeCompaction` (readable summary plus opaque provider state) or `None` when
the provider does not advertise `supports_native_compaction()` or the call
fails; the compact engine then falls back to its own summarisation call.
`native_compaction_scope()` pins replay to `protocol|provider|base_url` —
checkpoints from a foreign scope degrade to their readable summary, never
opaque payloads the active API cannot decode.
