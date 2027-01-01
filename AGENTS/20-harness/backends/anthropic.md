# `harness/encre/backends/anthropic.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 159 lines |
| Tag | — |
| `__all__` | — |
| Source | [anthropic.py](../../../harness/encre/backends/anthropic.py) |

## Multimodal input

`_normalize_media_blocks` converts harness blocks into native Anthropic
blocks using the shared decoders `multimodal.extract_image_source`
(inline data URLs / Anthropic sources), `extract_image_url` (remote URLs) and
`extract_media_source` (PDF → `document`; audio/video → text note with a
file-tool hint, because Claude does not accept them). Data-URL parsing is not
duplicated here, and the `multimodal_input_kinds` declaration decides which
media kinds become native parts.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AnthropicBackend` | class | `class AnthropicBackend` | Anthropic Messages protocol backend; model-agnostic, no built-in model. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_REEXPORTED_IMPORTS`

## Classes

### `AnthropicBackend` (BaseBackend)

Visibility: **PUBLIC** · Anthropic Messages protocol backend; model-agnostic, no built-in model.

| Field | Type | Default |
|---|---|---|
| `multimodal_input_kinds` | `frozenset[str]` | `frozenset({'image', 'pdf'})` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `chat` | `async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True, enable_caching: bool=False, cache_edits_state: Any=None) -> AsyncGenerator[BackendEvent]` | Send a chat completion request and stream back events. | PUBLIC |
| `supports_tool_calling` | `def supports_tool_calling() -> bool` | All Claude models support native tool calling via the tool_use API. | PUBLIC |
| `context_window_size` | `def context_window_size() -> int` | Return the context window size for Claude models. | PUBLIC |
| `aclose` | `async def aclose() -> None` | Close the HTTP client session. | PUBLIC |
| `supports_thinking` | `def supports_thinking() -> bool` | Claude Opus and Sonnet support thinking tokens; Haiku does not. | PUBLIC |
| `supports_prompt_caching` | `def supports_prompt_caching() -> bool` | All Claude models support prompt caching at 90% off cache reads. | PUBLIC |
| `count_tokens` | `def count_tokens(text: str) -> int` | Estimate token count using tiktoken or char/4 heuristic. | PUBLIC |
| `list_models` | `async def list_models() -> list[str]` | Fetch available models from Anthropic's models endpoint. | PUBLIC |
| `supports_files` | `def supports_files() -> bool` |  | PUBLIC |
| `supports_batch` | `def supports_batch() -> bool` |  | PUBLIC |
| `supports_vision_input` | `def supports_vision_input() -> bool` |  | PUBLIC |
| `upload_file` | `async def upload_file(filename: str, content_b64: str, purpose: str='', mime_type: str='application/octet-stream', extra_params: dict[str, Any] \| None=None)` | Upload a file to Anthropic via the ``/v1/files`` endpoint. | PUBLIC |
| `list_files` | `async def list_files(_purpose: str \| None=None, limit: int=100, after: str \| None=None, order: str='desc', extra_params: dict[str, Any] \| None=None)` | List files via the Anthropic ``/v1/files`` endpoint. | PUBLIC |
| `retrieve_file` | `async def retrieve_file(file_id: str)` | Fetch metadata for a single uploaded file. | PUBLIC |
| `delete_file` | `async def delete_file(file_id: str) -> bool` | Delete an Anthropic file by id. | PUBLIC |
| `download_file` | `async def download_file(file_id: str)` | Download the raw content of an Anthropic file. | PUBLIC |
| `create_batch` | `async def create_batch(requests, _endpoint: str='/v1/messages', _completion_window: str='24h', metadata: dict[str, Any] \| None=None, extra_params: dict[str, Any] \| None=None)` | Create an Anthropic Messages Batch. | PUBLIC |
| `retrieve_batch` | `async def retrieve_batch(batch_id: str)` | Fetch the current state of an Anthropic Messages Batch. | PUBLIC |
| `list_batches` | `async def list_batches(limit: int=20, after: str \| None=None, extra_params: dict[str, Any] \| None=None)` | List recent Anthropic Messages Batches. | PUBLIC |
| `cancel_batch` | `async def cancel_batch(batch_id: str)` | Cancel an in-flight Anthropic Messages Batch. | PUBLIC |

## Native compaction

`AnthropicBackend.native_compact()` uses Claude's on-demand compaction API:
`POST /messages` with `anthropic-beta: compact-2026-09-04`,
`compaction: {"type": "summarize"}`, the same system/tools as the chat request
and `max_tokens >= 16000` for summary room. The response must contain exactly
one non-empty signed `compaction` block, which is preserved verbatim in
`NativeCompaction.block` (with a `prefix_fingerprint` over system+tools in
`meta`). Subsequent chat requests replay that signed block first in the
Anthropic messages projection (only for the issuing scope), always carry the
same beta header, and omit kept-tail thinking blocks when the system/tools
fingerprint changed so kept thinking stays valid; failures fall back to the
local summariser. Anthropic-compatible relays that return 200 without a
`compaction` block (or 404/405/501, or a 400 explicitly rejecting
compaction/beta) set `_native_compaction_unavailable`, so later compactions
skip the probe and use the local summariser without repeated failed calls.
