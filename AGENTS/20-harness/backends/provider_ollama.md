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

Key members: `chat`, `context_window_size`, `probe_context_window`, `list_models`, `_fetch_model_context_window`.

## Native compaction

Ollama's OpenAI-compatible `/v1/chat/completions` endpoint has no checkpointed
compaction API; its native `truncate`/`shift` options are lossy sliding-window
truncation rather than a replayable summary, so `OllamaBackend` keeps
`supports_native_compaction() == False` and uses `CompactEngine`'s local
summariser (which reports token savings and preserves the active tail).

## `OllamaBackend` members

| Member | Signature | Purpose |
|---|---|---|
| `probe_context_window` | `async def probe_context_window(self) -> int` | Query `/api/show` for the real context length on save, then return it. |
| `supports_image_generation` | `def supports_image_generation(self) -> bool` | Returns `False`. |
| `supports_image_edit` | `def supports_image_edit(self) -> bool` | Returns `False`. |
| `supports_image_variation` | `def supports_image_variation(self) -> bool` | Returns `False`. |
| `supports_embeddings` | `def supports_embeddings(self) -> bool` | Returns `True`. |
| `supports_moderation` | `def supports_moderation(self) -> bool` | Returns `False`. |
| `supports_files` | `def supports_files(self) -> bool` | Returns `False`. |
| `supports_batch` | `def supports_batch(self) -> bool` | Returns `False`. |
| `supports_fine_tuning` | `def supports_fine_tuning(self) -> bool` | Returns `False`. |
| `supports_responses_api` | `def supports_responses_api(self) -> bool` | Returns `True`. |
| `supports_realtime` | `def supports_realtime(self) -> bool` | Returns `False`. |
| `supports_audio_transcription` | `def supports_audio_transcription(self) -> bool` | Returns `True`. |
| `supports_audio_translation` | `def supports_audio_translation(self) -> bool` | Returns `True`. |
| `supports_text_to_speech` | `def supports_text_to_speech(self) -> bool` | Returns `True`. |
| `supports_video_generation` | `def supports_video_generation(self) -> bool` | Returns `False`. |
| `supports_rerank` | `def supports_rerank(self) -> bool` | Returns `False`. |
| `supports_decisions` | `def supports_decisions(self) -> bool` | Returns `True` (`decision_dialect = "systemone"`). |

`__init__` normalises `base_url` (default `http://localhost:11434/v1`): trailing
`/chat/completions` is removed and a version-less root gets `/v1`, so the catalog's
`http://localhost:11434` prefill resolves to the real OpenAI-compatible base.
