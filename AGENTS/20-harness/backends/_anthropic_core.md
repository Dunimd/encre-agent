# `harness/encre/backends/_anthropic_core.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 603 lines |
| Tag | — |
| `__all__` | — |
| Source | [_anthropic_core.py](../../../harness/encre/backends/_anthropic_core.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_AnthropicCoreMixin`

## Classes

### `_AnthropicCoreMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(api_key: str='', model: str='', thinking_budget_tokens: int=16000, thinking_mode: str='enabled', thinking_effort: str='', auth_manager: AuthManager \| None=None, connection_monitor: ConnectionHealthMonitor \| None=None, fallback_keys: list[str] \| None=None, extra_headers: dict[str, str] \| None=None, **kwargs: Any) -> None` | Initialise the Anthropic backend. | INTERNAL |
| `chat` | `async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True, enable_caching: bool=False, cache_edits_state: Any=None) -> AsyncGenerator[BackendEvent]` | Send a chat completion request and stream back events; message_start/message_delta usage captures `cache_read_input_tokens` and `cache_creation_input_tokens` (including TTL breakdown fallback). Replays a signed native compaction block first in the messages projection and adds the `compact-2026-09-04` beta header when present. | PUBLIC |
| `native_compact` | `async def native_compact(messages: list[dict[str, Any]], *, max_tokens: int=4096, tools: list[dict[str, Any]] \| None=None) -> NativeCompaction \| None` | On-demand Claude compaction (`compaction={"type":"summarize"}`, beta `compact-2026-09-04`, `max_tokens >= 16000`); returns the exact signed compaction block with a system/tools prefix fingerprint, or None on failure. | PUBLIC |
| `supports_tool_calling` | `def supports_tool_calling() -> bool` | All Claude models support native tool calling via the tool_use API. | PUBLIC |
| `_build_thinking_param` | `def _build_thinking_param(max_tokens: int) -> dict[str, Any] \| None` | Return the Anthropic extended-thinking parameter, or ``None``. | INTERNAL |
| `context_window_size` | `def context_window_size() -> int` | Return the context window from the user's model registry. | PUBLIC |
| `aclose` | `async def aclose() -> None` | Close the HTTP client session. | PUBLIC |
| `supports_thinking` | `def supports_thinking() -> bool` | Claude Opus and Sonnet support thinking tokens; Haiku does not. | PUBLIC |
| `supports_prompt_caching` | `def supports_prompt_caching() -> bool` | All Claude models support prompt caching at 90% off cache reads. | PUBLIC |
| `count_tokens` | `def count_tokens(text: str) -> int` | Count tokens through the shared estimator (encre.utils.tokens). | PUBLIC |
| `supports_files` | `def supports_files() -> bool` |  | PUBLIC |
| `supports_batch` | `def supports_batch() -> bool` |  | PUBLIC |
| `supports_vision_input` | `def supports_vision_input() -> bool` |  | PUBLIC |

`__init__` accepts `base_url` (default `https://api.anthropic.com/v1`); trailing
`/messages` and version-less roots are normalised with `/v1` so Anthropic-compatible
relays reuse the native Messages client. Duplicate `delete_file`/`retrieve_batch`
definitions were removed from this part; the canonical implementations live in part 2.
