# `harness/encre/backends/_openai_sse_messages.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 588 lines |
| Tag | — |
| `__all__` | — |
| Source | [_openai_sse_messages.py](../../../harness/encre/backends/_openai_sse_messages.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `project_openai_media` | function | `def project_openai_media(messages: list[dict[str, Any]], *, allow_audio: bool=False, allow_file: bool=False, allow_video: bool=False) -> list[dict[str, Any]]` | Project provider-agnostic ``media`` parts onto the OpenAI wire format. | PUBLIC |
| `sanitize_openai_messages` | function | `def sanitize_openai_messages(messages: list[dict[str, Any]], keep_reasoning: bool=True) -> tuple[list[dict[str, Any]], bool]` | Project Encre history onto the strict OpenAI wire format. | PUBLIC |
| `responses_tools` | function | `def responses_tools(tools: list[dict[str, Any]] \| None) -> list[dict[str, Any]]` | Convert chat-completions tool definitions to the Responses shape. | PUBLIC |
| `responses_tool_choice` | function | `def responses_tool_choice(tool_choice: Any) -> Any` | Map a chat ``tool_choice`` value onto the Responses vocabulary. | PUBLIC |
| `responses_input_items` | function | `def responses_input_items(messages: list[dict[str, Any]], allowed_media: frozenset[str] \| None=None, *, raw_messages: list[dict[str, Any]] \| None=None, native_scope: str='') -> tuple[str, list[dict[str, Any]]]` | Split chat-format messages into Responses ``instructions`` + ``input``; media is gated by the active model's allowed kinds, with videos emitted as `input_video` / `video_url` data URLs. A scoped OpenAI Responses native-compaction checkpoint is expanded verbatim into its stored `output_items`; foreign checkpoints degrade to readable text. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_extract_reasoning_text`, `_coerce_openai_content`, `_responses_content_parts`, `_OpenAISSEMessagesMixin`

## Classes

### `_OpenAISSEMessagesMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `set_protocol` | `def set_protocol(protocol: str) -> None` | Select the OpenAI wire protocol for this backend. | PUBLIC |
| `_get_client` | `def _get_client() -> httpx.AsyncClient` | Return (or create) the shared HTTP client. | INTERNAL |
| `aclose` | `async def aclose() -> None` | Close the HTTP client and release all connections. | PUBLIC |
| `supports_tool_calling` | `def supports_tool_calling() -> bool` | All OpenAI-protocol backends support tool calling by default. | PUBLIC |
| `context_window_size` | `def context_window_size() -> int` | Return the default context window size (128K tokens). | PUBLIC |
| `_keep_reasoning_content` | `@property def _keep_reasoning_content() -> bool` | Whether assistant ``reasoning_content`` is forwarded upstream. | INTERNAL |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `project_openai_media` | `def project_openai_media(messages: list[dict[str, Any]], *, allow_audio: bool=False, allow_file: bool=False, allow_video: bool=False) -> list[dict[str, Any]]` | Project provider-agnostic ``media`` parts onto the OpenAI wire format. | PUBLIC |
| `sanitize_openai_messages` | `def sanitize_openai_messages(messages: list[dict[str, Any]], keep_reasoning: bool=True) -> tuple[list[dict[str, Any]], bool]` | Project Encre history onto the strict OpenAI wire format. | PUBLIC |
| `responses_tools` | `def responses_tools(tools: list[dict[str, Any]] \| None) -> list[dict[str, Any]]` | Convert chat-completions tool definitions to the Responses shape. | PUBLIC |
| `responses_tool_choice` | `def responses_tool_choice(tool_choice: Any) -> Any` | Map a chat ``tool_choice`` value onto the Responses vocabulary. | PUBLIC |
| `responses_input_items` | `def responses_input_items(messages: list[dict[str, Any]], allowed_media: frozenset[str] \| None=None, *, raw_messages: list[dict[str, Any]] \| None=None, native_scope: str='') -> tuple[str, list[dict[str, Any]]]` | Split chat-format messages into Responses ``instructions`` + ``input``; media is gated by the active model's allowed kinds, with videos emitted as `input_video` / `video_url` data URLs. A scoped OpenAI Responses native-compaction checkpoint is expanded verbatim into its stored `output_items`. | PUBLIC |
