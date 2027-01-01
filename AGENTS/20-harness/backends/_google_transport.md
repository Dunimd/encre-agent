# `harness/encre/backends/_google_transport.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 595 lines |
| Tag | — |
| `__all__` | — |
| Source | [_google_transport.py](../../../harness/encre/backends/_google_transport.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_GoogleTransportMixin`

## Classes

### `_GoogleTransportMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(api_key: str='', base_url: str='', model: str='', enable_grounding: bool=False, enable_thinking: bool=True, thinking_budget: int=-1, thinking_level: str='', **_kwargs: Any) -> None` | Initialise the Google backend. | INTERNAL |
| `_convert_messages` | `def _convert_messages(messages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any] \| None]` | Convert OpenAI-format messages to Google Generative Language format. | INTERNAL |
| `_convert_tools` | `def _convert_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]` | Convert OpenAI-format tools to Google function declarations. | INTERNAL |
| `_build_thinking_config` | `def _build_thinking_config() -> dict[str, Any] \| None` | Return the Gemini thinking config, or ``None`` when disabled. | INTERNAL |
| `_build_body` | `def _build_body(contents: list[dict[str, Any]], system_instruction: dict[str, Any] \| None, tools: list[dict[str, Any]] \| None, tool_choice: str, temperature: float, max_tokens: int) -> dict[str, Any]` | Build the request body for Gemini API calls. | INTERNAL |
| `supports_structured_output` | `def supports_structured_output() -> bool` | Gemini generateContent supports responseMimeType/responseSchema. | PUBLIC |
| `chat` | `async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True, enable_caching: bool=False, cache_edits_state: Any=None, response_format: dict[str, Any] \| None=None) -> AsyncGenerator[BackendEvent]` | Send a chat completion request and stream back events. | PUBLIC |
| `_stream_with_retry` | `async def _stream_with_retry(url: str, body: dict[str, Any]) -> AsyncGenerator[BackendEvent]` | Stream via the shared ``retry_with_backoff`` engine (unified budget). | INTERNAL |
| `_non_stream_with_retry` | `async def _non_stream_with_retry(url: str, body: dict[str, Any]) -> AsyncGenerator[BackendEvent]` | Non-streaming via the shared ``retry_with_backoff`` engine. | INTERNAL |
| `_do_stream` | `async def _do_stream(url: str, body: dict[str, Any]) -> AsyncGenerator[BackendEvent]` | Execute a single streaming request to Gemini API. | INTERNAL |
| `supports_tool_calling` | `def supports_tool_calling() -> bool` | Gemini models support function calling via functionDeclarations. | PUBLIC |
| `aclose` | `async def aclose() -> None` | Close the HTTP client session. | PUBLIC |

## Base URL normalization

`GoogleBackend.__init__` accepts `base_url` and `extra_headers`. Empty roots use
`DEFAULT_BASE_URL`; any version-less custom root is normalised with `/v1beta` (existing
`/v1`, `/v1beta`, `/v1alpha` suffixes are preserved). `extra_headers` are installed on the
shared `httpx.AsyncClient` so custom Gemini-compatible relays receive them on every call.
