# `harness/encre/backends/provider_ollama.py`

**Purpose** — Local Ollama backend. Extends `OpenAISSEBackend`; queries Ollama's
native `/api/show` for the loaded model's real context length and `/api/tags`
for the model list. The model is supplied by the caller (no built-in model).

| Field | Value |
|---|---|
| Package | `encre` |
| `__all__` | OllamaBackend |
| Source | [provider_ollama.py](../../../harness/encre/backends/provider_ollama.py) |

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `OllamaBackend` | class | `class OllamaBackend(OpenAISSEBackend)` | Local Ollama inference. | PUBLIC |

Key members: `chat`, `context_window_size`, `list_models`, `_fetch_model_context_window`.

## `OllamaBackend` members

| Member | Signature | Purpose |
|---|---|---|
| `supports_image_generation` | `def supports_image_generation(self) -> bool` | — |
| `supports_image_edit` | `def supports_image_edit(self) -> bool` | — |
| `supports_image_variation` | `def supports_image_variation(self) -> bool` | — |
| `supports_moderation` | `def supports_moderation(self) -> bool` | — |
| `supports_files` | `def supports_files(self) -> bool` | — |
| `supports_batch` | `def supports_batch(self) -> bool` | — |
| `supports_fine_tuning` | `def supports_fine_tuning(self) -> bool` | — |
| `supports_responses_api` | `def supports_responses_api(self) -> bool` | — |
| `supports_realtime` | `def supports_realtime(self) -> bool` | — |
