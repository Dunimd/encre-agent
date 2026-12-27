# `harness/encre/backends/provider_local.py`

**Purpose** — Local Hugging Face Transformers backend. Lazy-loads the configured
model, streams tokens through `TextIteratorStreamer`, and parses tool calls from
generated text. The model is supplied by the caller (no built-in model).

| Field | Value |
|---|---|
| Package | `encre` |
| `__all__` | LocalBackend |
| Source | [provider_local.py](../../../harness/encre/backends/provider_local.py) |

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `LocalBackend` | class | `class LocalBackend(BaseBackend)` | Offline CPU/GPU inference. | PUBLIC |

Key members: `chat`, `_ensure_model`, `_stream_generate`, `context_window_size`, `aclose`.

## `LocalBackend` members

| Member | Signature | Purpose |
|---|---|---|
| `supports_tool_calling` | `def supports_tool_calling(self) -> bool` | Return whether the loaded model supports tool calling. |
| `supports_thinking` | `def supports_thinking(self) -> bool` | Return whether the backend supports extended thinking. |
