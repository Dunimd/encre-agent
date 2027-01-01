# `harness/encre/backends/openai_compatible.py`

**Purpose** — No module docstring.

Class attribute: `protocol_default = "openai-responses"` — the OpenAI-family
default applies here too, so a generic endpoint that only implements Chat
Completions must set `ModelConfig.protocol = "openai-chat"` explicitly. There is
no implicit downgrade.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 132 lines |
| Tag | — |
| Source | [openai_compatible.py](../../../harness/encre/backends/openai_compatible.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `OpenAICompatibleBackend` | class | `class OpenAICompatibleBackend` | Generic backend for any OpenAI-compatible API endpoint. | PUBLIC |

## Classes

### `OpenAICompatibleBackend` (OpenAISSEBackend)

Visibility: **PUBLIC** · Generic backend for any OpenAI-compatible API endpoint.

| Field | Type | Default |
|---|---|---|
| `protocol_default` | `str` | `'openai-responses'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(api_key: str='', base_url: str='', model: str='', context_window: int=0, **kwargs: Any) -> None` |  | PUBLIC |
| `supports_native_compaction` | `def supports_native_compaction() -> bool` | True for Responses-protocol endpoints until a 404/405/501 from `/responses/compact` marks the endpoint unavailable (lazy probe, e.g. local vLLM Agentic API). | PUBLIC |
| `_thinking_request_param` | `def _thinking_request_param() -> dict[str, Any] \| None` | Generic OpenAI-compatible endpoints should NOT send ``thinking``. | INTERNAL |
| `context_window_size` | `def context_window_size() -> int` | Return the context window size for this model. | PUBLIC |

## Native compaction

Generic Responses endpoints are probed lazily: `native_compact()` calls
`POST /responses/compact` on the first compaction attempt. A 404/405/501
response (or `_native_compaction_unavailable` already set) permanently
disables the probe for this backend instance and the engine falls back to the
canonical local summariser. This covers local vLLM Agentic API gateways and
any OpenAI-compatible server exposing the standalone compaction endpoint;
Chat-Completions endpoints never claim the capability.

