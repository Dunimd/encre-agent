# `harness/encre/backends/openai_sse.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 183 lines |
| Tag | — |
| `__all__` | — |
| Source | [openai_sse.py](../../../harness/encre/backends/openai_sse.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `project_openai_media` | function | `def project_openai_media(messages: list[dict[str, Any]], *, allow_audio: bool=False, allow_file: bool=False, allow_video: bool=False) -> list[dict[str, Any]]` | Map provider-agnostic `media` parts to OpenAI `input_audio` / `file` / `video_url` parts; the caller passes the backend's `multimodal_input_kinds` membership, everything else degrades to a text note with a file-tool hint. | PUBLIC |
| `sanitize_openai_messages` | function | `def sanitize_openai_messages(messages: list[dict[str, Any]], keep_reasoning: bool=True) -> tuple[list[dict[str, Any]], bool]` | Project Encre history onto the strict OpenAI wire format. | PUBLIC |
| `responses_tools` | function | `def responses_tools(tools: list[dict[str, Any]] \| None) -> list[dict[str, Any]]` | Convert chat tool definitions to the flat Responses function-tool shape. | PUBLIC |
| `responses_tool_choice` | function | `def responses_tool_choice(tool_choice: Any) -> Any` | Map a chat `tool_choice` value onto the Responses vocabulary. | PUBLIC |
| `responses_input_items` | function | `def responses_input_items(messages: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]` | Split chat messages into Responses `instructions` + `input` items. | PUBLIC |
| `OpenAISSEBackend` | class | `class OpenAISSEBackend` | Base backend for OpenAI-protocol SSE streaming. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `OPENAI_PROTOCOL_RESPONSES` | `'openai-responses'` |
| `OPENAI_PROTOCOL_CHAT` | `'openai-chat'` |
| `_OPENAI_PROTOCOLS` | `frozenset({'openai-responses', 'openai-chat'})` |

## Internal-only symbols

Do not import these across components: `_REEXPORTED_IMPORTS`

## Classes

### `OpenAISSEBackend` (MultimodalMixin, BaseBackend)

Visibility: **PUBLIC** · Base backend for OpenAI-protocol SSE streaming.

| Field | Type | Default |
|---|---|---|
| `_include_stream_usage` | `bool` | `True` |
| `protocol_default` | `str` | `'openai-chat'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(api_key: str='', base_url: str='', model: str='', retry_config: RetryConfig=DEFAULT_RETRY_CONFIG, http_timeout: float=120.0, auth_manager: AuthManager \| None=None, connection_monitor: ConnectionHealthMonitor \| None=None, fallback_keys: list[str] \| None=None, reasoning_effort: str='', thinking_enabled: bool=True, extra_headers: dict[str, str] \| None=None, protocol: str='', **_kwargs: Any) -> None` | Initialise the SSE backend. | PUBLIC |
| `set_protocol` | `def set_protocol(protocol: str) -> None` | Select `openai-responses` or `openai-chat`; unknown values raise ValueError (no implicit fallback). | PUBLIC |
| `aclose` | `async def aclose() -> None` | Close the HTTP client and release all connections. | PUBLIC |
| `list_models` | `async def list_models() -> list[str]` | Fetch available models from the provider's GET /models endpoint. | PUBLIC |
| `supports_tool_calling` | `def supports_tool_calling() -> bool` | All OpenAI-protocol backends support tool calling by default. | PUBLIC |
| `context_window_size` | `def context_window_size() -> int` | Return the default context window size (128K tokens). | PUBLIC |
| `chat` | `async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True, enable_caching: bool=False, cache_edits_state: Any=None) -> AsyncGenerator[BackendEvent]` | Send a chat completion request and stream back events; Chat requests include `stream_options.include_usage` by default and fall back once without it when a strict endpoint rejects the field. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `project_openai_media` | `def project_openai_media(messages: list[dict[str, Any]], *, allow_audio: bool=False, allow_file: bool=False) -> list[dict[str, Any]]` | Map provider-agnostic `media` parts to OpenAI `input_audio` / `file` parts, degrading to text per backend capability. | PUBLIC |
| `sanitize_openai_messages` | `def sanitize_openai_messages(messages: list[dict[str, Any]], keep_reasoning: bool=True) -> tuple[list[dict[str, Any]], bool]` | Project Encre history onto the strict OpenAI wire format. | PUBLIC |
| `responses_tools` | `def responses_tools(tools: list[dict[str, Any]] \| None) -> list[dict[str, Any]]` | Convert chat tool definitions to the flat Responses function-tool shape. | PUBLIC |
| `responses_tool_choice` | `def responses_tool_choice(tool_choice: Any) -> Any` | Map a chat `tool_choice` value onto the Responses vocabulary. | PUBLIC |
| `responses_input_items` | `def responses_input_items(messages: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]` | Split chat messages into Responses `instructions` + `input` items. | PUBLIC |
