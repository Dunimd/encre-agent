# `harness/encre/backends/provider_profile.py`

**Purpose** — Declarative provider configuration on top of the four wire protocols.

The base layer ships exactly four protocol adapters (OpenAI Responses, OpenAI Chat,
Anthropic Messages, Google Gemini).  A `ProviderProfile` declares one vendor's
protocol, real endpoint, and the serialization/capability switches that vendor
actually documents.  `ProfileBackend` interprets that data; `ProfileAdapter`
constructs it from the factory's `BackendConfig`.

**No built-in models.**  Profiles carry no default model, model aliases, preset
model lists, or model-name heuristics.  The model always comes from user
configuration.  Fields a vendor does not document stay at their empty default.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Tag | — |
| `__all__` | ProfileAdapter, ProfileBackend, ProviderProfile, build_thinking_kwargs, sanitize_tools |
| Source | [provider_profile.py](../../../harness/encre/backends/provider_profile.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ProviderProfile` | class | `class ProviderProfile` | Frozen dataclass describing one vendor on a wire protocol. | PUBLIC |
| `ProfileBackend` | class | `class ProfileBackend(OpenAISSEBackend)` | OpenAI-protocol backend driven by a `ProviderProfile`. | PUBLIC |
| `ProfileAdapter` | class | `class ProfileAdapter` | Adapter that builds a `ProfileBackend` from its profile. | PUBLIC |
| `build_thinking_kwargs` | function | `def build_thinking_kwargs(profile: ProviderProfile, config: ThinkingConfig \| None) -> dict[str, Any]` | Forward generic toggle/level/budget values to the backend constructor. | PUBLIC |
| `sanitize_tools` | function | `def sanitize_tools(tools: list[dict[str, Any]], name_map: dict[str, str] \| None = None) -> list[dict[str, Any]]` | Normalize tool definitions for strict-schema endpoints. | PUBLIC |

## `ProviderProfile` fields

| Field | Type | Default | Meaning |
|---|---|---|---|
| `name` | `str` | — | `backend_type` key. |
| `protocol` | `str` | — | `openai-responses` / `openai-chat` / `anthropic` / `google`. |
| `base_url` | `str` | `""` | Official endpoint; empty when unverified. |
| `docs` | `str` | `""` | Official documentation URL for re-verification. |
| `auth` | `str` | `api_key` | `api_key` / `none` / `aws_iam` / `github_oauth`. |
| `include_stream_usage` | `bool` | `True` | Send `stream_options.include_usage` on OpenAI-chat streams (set False for endpoints that reject the field; the chat path also retries once without it). |
| `normalize_openai_url` | `bool` | `False` | Apply the `/v1` normalization. |
| `multimodal_kinds` | `tuple[str, ...]` | `("image",)` | Documented input kinds. |
| `thinking_mode` | `str` | `none` | `none` / `envelope` / `envelope_force_on` / `envelope_effort` / `enable` / `enable_true_only` / `reasoning` / `effort`. |
| `thinking_effort` | `str` | `""` | Documented default effort level; empty = omit. |
| `thinking_budget_key` | `str` | `""` | Budget field name for `enable` mode. |
| `context_window` | `int` | `0` | Provider-level window; `0` = unknown. |
| `drop_sampling` | `bool` | `False` | Remove `temperature` / `top_p` from the request body. |
| `strip_history_reasoning` | `bool` | `False` | Strip historical `reasoning_content`. |
| `keep_tool_reasoning` | `bool` | `False` | Preserve reasoning on tool-call assistants and drop it elsewhere. |
| `strict_tool_schema` | `bool` | `False` | Normalize tool schemas and names. |
| `headers` | `tuple[tuple[str, str], ...]` | `()` | Extra request headers. |
| `request_extra` | `tuple[tuple[str, Any], ...]` | `()` | Extra body fields (future extension point). |
| `supports_thinking` | `bool` | `True` | Thinking capability flag. |
| `supports_prompt_caching` | `bool` | `False` | Prompt caching capability flag. |
| `capabilities` | `tuple[tuple[str, bool], ...]` | `()` | Per-method overrides (image gen, embeddings, audio, video, rerank, moderation, files, batch, fine-tune, responses, realtime, decisions). |
| `decision_dialect` | `str` | `"openai"` | Decisions payload dialect (`openai` or `systemone`). |
| `decision_path` | `str` | `""` | Optional decisions endpoint path override. |
| `endpoint_paths` | `tuple[tuple[str, str], ...]` | `()` | Per-operation endpoint path overrides (`video_generation`, `video_retrieve`, image/audio, rerank, ...). |
| `video_transport` | `str` | `"multipart"` | Video creation request encoding (`multipart` or `json`). |

## `ProfileBackend` behaviour

- Constructor: empty `base_url` falls back to the profile; `model` defaults to
  `""` (no built-in model); `protocol=` follows the profile.
- Thinking parameter is emitted **only** when the caller supplied a
  `ThinkingConfig` (`thinking_configured`), so an unknown model is never sent a
  guessed field.
- `context_window_size()`: explicit config → user registry → `profile.context_window`
  (> 0) → base default.
- `finalize_history()` runs only when `keep_tool_reasoning` is set.
- Capability methods consult `capabilities`, then the base implementation.
- `supports_thinking()` requires both the flag and a non-`none` `thinking_mode`
  envelope; a profile that emits no wire parameter never advertises thinking.
- `_endpoint_path()` / `_video_request_transport()` resolve profile overrides;
  paths may also be absolute URLs.

## Visibility

`_normalize_tool_schema`, `_sanitize_tool_name`, `_resolve_tool_names`,
`_normalize_openai_base_url` are INTERNAL.

## `ProfileBackend` members

| Member | Signature | Purpose |
|---|---|---|
| `supports_image_generation` | `def supports_image_generation(self) -> bool` | — |
| `supports_image_edit` | `def supports_image_edit(self) -> bool` | — |
| `supports_image_variation` | `def supports_image_variation(self) -> bool` | — |
| `supports_embeddings` | `def supports_embeddings(self) -> bool` | — |
| `supports_moderation` | `def supports_moderation(self) -> bool` | — |
| `supports_files` | `def supports_files(self) -> bool` | — |
| `supports_batch` | `def supports_batch(self) -> bool` | — |
| `supports_fine_tuning` | `def supports_fine_tuning(self) -> bool` | — |
| `supports_realtime` | `def supports_realtime(self) -> bool` | — |
| `supports_responses_api` | `def supports_responses_api(self) -> bool` | — |
| `supports_native_compaction` | `def supports_native_compaction(self) -> bool` | True only when the profile declares `supports_native_compaction`, the active protocol is `openai-responses`, and the endpoint has not returned 404/405/501 from `/responses/compact`. |

## `ProfileAdapter` members

| Member | Signature | Purpose |
|---|---|---|
| `matches` | `def matches(self, config: BackendConfig) -> bool` | — |
| `create` | `def create(self, config: BackendConfig) -> ProfileBackend` | — |
| `model_info` | `def model_info(self, model_name: str, config: BackendConfig \| None=None) -> ModelInfo \| None` | Decline: model metadata comes from the user's registry, not profiles. |

## `ProfileBackend` members

| Member | Signature | Purpose |
|---|---|---|
| `context_window_size` | `def context_window_size() -> int` | Resolve the context window without any built-in model table. |

## `ProfileBackend` members

| Member | Signature | Purpose |
|---|---|---|
| `chat` | `async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, **kwargs: Any) -> AsyncGenerator[Any]` | Stream events, restoring original tool names after strict sanitizing. |

## `ProfileBackend` members

| Member | Signature | Purpose |
|---|---|---|
| `finalize_history` | `def finalize_history(messages: list[dict[str, Any]], session: Any=None) -> list[dict[str, Any]] \| None` | Finalize assistant reasoning once at the tool-loop boundary. |

## Extended capability routing

- `ProviderProfile.decision_dialect` defaults to `"openai"`; `ProfileBackend` stores it as
  `decision_dialect` and the decisions implementation dispatches `/decisions` vs `/systemone`.
- `ProfileBackend` routes `supports_audio_transcription`, `supports_audio_translation`,
  `supports_text_to_speech`, `supports_video_generation`, `supports_rerank`, and
  `supports_decisions` through `_capability()`.
