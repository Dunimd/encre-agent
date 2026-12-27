# `harness/encre/backends/openai.py`

**Purpose** — No module docstring.

Class attributes: `_include_stream_usage = True`; `multimodal_input_kinds =
frozenset({"image", "pdf"})` (the official Chat Completions API accepts PDF via
a `file` content part). Audio input (`input_audio`) is model-specific and stays
out of the declaration so a text-only model is never sent an audio part.
`protocol_default = "openai-responses"` is the canonical OpenAI-family default;
`openai-chat` must be selected explicitly (`ModelConfig.protocol`) and there is
no implicit downgrade.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 126 lines |
| Tag | — |
| Source | [openai.py](../../../harness/encre/backends/openai.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `OpenAIBackend` | class | `class OpenAIBackend` | OpenAI protocol backend (Responses / Chat Completions); model-agnostic, no built-in model. | PUBLIC |

## Classes

### `OpenAIBackend` (OpenAISSEBackend)

Visibility: **PUBLIC** · OpenAI protocol backend (Responses / Chat Completions); model-agnostic, no built-in model.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(api_key: str='', base_url: str='', model: str='', **kwargs: Any) -> None` | Initialise the OpenAI backend. | PUBLIC |
| `_thinking_request_param` | `def _thinking_request_param() -> dict[str, Any] \| None` | OpenAI chat completions uses ``reasoning_effort``. | INTERNAL |
| `context_window_size` | `def context_window_size() -> int` | Return the context window size for the current model. | PUBLIC |
