# `harness/encre/backends/_openai_sse_part2.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 637 lines |
| Tag | — |
| `__all__` | — |
| Source | [_openai_sse_part2.py](../../../harness/encre/backends/_openai_sse_part2.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_OpenAISSEBackend_Part2`

## Classes

### `_OpenAISSEBackend_Part2`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(api_key: str='', base_url: str='', model: str='', retry_config: RetryConfig=DEFAULT_RETRY_CONFIG, http_timeout: float=120.0, auth_manager: AuthManager \| None=None, connection_monitor: ConnectionHealthMonitor \| None=None, fallback_keys: list[str] \| None=None, reasoning_effort: str='', thinking_enabled: bool=True, extra_headers: dict[str, str] \| None=None, protocol: str='', **_kwargs: Any) -> None` | Initialise the SSE backend. | INTERNAL |
| `_fetch_model_entries` | `async def _fetch_model_entries() -> list[dict[str, Any]]` | Fetch and cache raw /models entries; shared by `list_models` and `probe_context_window`. | INTERNAL |
| `list_models` | `async def list_models() -> list[str]` | Fetch available models from the provider's GET /models endpoint. | PUBLIC |
| `probe_context_window` | `async def probe_context_window() -> int` | Read the model's context window from the live /models metadata (and single-model endpoint fallback), then fall back to `context_window_size()`. | PUBLIC |
| `_build_headers` | `def _build_headers() -> dict[str, str]` | Build HTTP headers for the API request. | INTERNAL |
| `_build_request_data` | `def _build_request_data(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True) -> dict[str, Any]` | Build the JSON request body for the chat completions endpoint. | INTERNAL |
| `_thinking_request_param` | `def _thinking_request_param() -> dict[str, Any] \| None` | Return the provider-specific parameter that enables thinking. | INTERNAL |
| `_apply_prompt_caching_openai` | `@staticmethod def _apply_prompt_caching_openai(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Split system messages at ``__PROMPT_CACHE_BOUNDARY__`` for prompt caching. | INTERNAL |
| `_prepare_request_kwargs` | `def _prepare_request_kwargs() -> dict[str, Any]` | Return additional keyword arguments for the HTTP POST request. | INTERNAL |
| `_extract_extra_stream_events` | `def _extract_extra_stream_events(delta: dict[str, Any]) -> list[BackendEvent]` | Extract reasoning/thinking text from SSE deltas. | INTERNAL |
| `_extract_extra_non_stream_events` | `def _extract_extra_non_stream_events(message: dict[str, Any]) -> list[BackendEvent]` | Extract reasoning/thinking text from non-stream responses. | INTERNAL |
| `supports_structured_output` | `def supports_structured_output() -> bool` | OpenAI-compatible chat/responses endpoints support JSON mode/schema. | PUBLIC |
| `chat` | `async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True, enable_caching: bool=False, cache_edits_state: Any=None, response_format: dict[str, Any] \| None=None) -> AsyncGenerator[BackendEvent]` | Send a chat completion request and stream back events; streaming requests include `stream_options.include_usage` by default with a one-shot retry without it when a strict endpoint rejects the field. | PUBLIC |
| `_non_stream_response` | `async def _non_stream_response(client: httpx.AsyncClient, headers: dict[str, str], data: dict[str, Any], extra_kwargs: dict[str, Any]) -> AsyncGenerator[BackendEvent]` | Send a non-streaming request and parse the single JSON response. | INTERNAL |
