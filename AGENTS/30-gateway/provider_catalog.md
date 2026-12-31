# `core/encre_agent/provider_catalog.py`

**Purpose** — Product-layer provider catalog. Declares every concrete vendor as a
`ProviderProfile` and installs them into the harness adapter registry.

The base (`harness/encre/backends`) ships only the four wire protocols. This module
owns the vendor data and the few backends that need a real implementation:

- `provider_ollama` — native `/api/show` and `/api/tags`, dynamic context window
- `provider_copilot` — GitHub token exchange and mandatory Copilot headers
- `provider_local` — HuggingFace Transformers inference
- `provider_bedrock` — AWS Bedrock Converse API

**No built-in models.** Profiles contain no default model, aliases, preset model
lists, or model-name heuristics. Any unverified field stays at its empty default
and `docs` records the official URL for re-checking.

| Field | Value |
|---|---|
| Package | `encre` |
| Tag | — |
| `__all__` | PROFILES, PROVIDERS, catalog_payload, get_label, install_providers, known_provider_labels, provider_label |
| Source | [provider_catalog.py](../../core/encre_agent/provider_catalog.py) |

## Public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PROFILES` | constant | `tuple[ProviderProfile, ...]` | Declarative vendor profiles. | PUBLIC |
| `PROVIDERS` | constant | `list[dict[str, Any]]` | UI provider directory (`id`, `label`, `base_url`, `docs`, `auth`); `catalog_payload` enriches each entry with `supports_protocols` and `default_protocol`. | PUBLIC |
| `catalog_payload` | function | `def catalog_payload() -> dict[str, Any]` | Snapshot with `providers` only (protocol-selector metadata included); no per-provider output budget table. | PUBLIC |
| `install_providers` | function | `def install_providers() -> None` | Register every `ProfileAdapter` and special backend (idempotent). | PUBLIC |
| `get_label` | function | `def get_label(provider: Any) -> str` | Resolve the human-readable provider label with a Title-Case fallback. | PUBLIC |
| `provider_label` | function | `def provider_label(provider: Any) -> str` | Alias for `get_label`. | PUBLIC |
| `known_provider_labels` | function | `def known_provider_labels() -> dict[str, str]` | Return a copy of the catalog-backed `id -> label` mapping. | PUBLIC |
| `CUSTOM_PROVIDER_IDS` | constant | `frozenset[str]` | `openai_compatible`, `anthropic_compatible`, `google_compatible` — user-named custom protocol providers. | PUBLIC |
| `is_custom_provider` | function | `def is_custom_provider(backend_type: Any) -> bool` | True for custom compatible providers (shared by settings uniqueness checks); catalog entries also carry `custom: true`. | PUBLIC |

## Wiring

`PROVIDERS` is generated once at import by `_build_provider_directory()`: the
special non-profile backends come from `_SPECIAL_PROVIDERS`, while every
profile-backed provider derives `base_url` / `docs` / `auth` directly from its
`ProviderProfile` (no hand-maintained vendor endpoint table). Labels come from
the standard English `_PROVIDER_LABELS` map (`_pretty_slug` only for unknown
internal ids), so vendor names never mix marketing/Chinese wording.

`install_providers()` is called at import time by
`core/encre_agent/protocol/handlers/base.py` and `core/encre_agent/server/app.py`.
`core/encre_agent/protocol/handlers/settings.py` reads `PROVIDERS` from this module,
and the product `system` plugin-API source registration registers
`encre_agent.provider_catalog` so `get_label` / `provider_label` /
`known_provider_labels` resolve through `encre.pluginapi.system`.

## Related source files

| File | Purpose |
|---|---|
| [`provider_ollama.py`](../../harness/encre/backends/provider_ollama.py) | Native Ollama API backend. |
| [`provider_copilot.py`](../../harness/encre/backends/provider_copilot.py) | GitHub Copilot backend. |
| [`provider_local.py`](../../harness/encre/backends/provider_local.py) | HuggingFace Transformers backend. |
| [`provider_bedrock.py`](../../harness/encre/backends/provider_bedrock.py) | AWS Bedrock Converse backend. |

## Extended provider declarations

- Profiles with an officially verified capability matrix declare it via the
  shared `_caps(...)` helper (`supports_responses_api`, `supports_embeddings`,
  `supports_rerank`, `supports_image_generation`, `supports_image_edit`,
  `supports_image_variation`, `supports_video_generation`,
  `supports_audio_transcription`, `supports_audio_translation`,
  `supports_text_to_speech`, `supports_moderation`, `supports_files`,
  `supports_batch`, `supports_fine_tuning`, `supports_realtime`,
  `supports_decisions`) plus `multimodal_kinds` / `thinking_mode`. Defaults
  follow the current official API docs (checked 2026-12-30); vendor-native
  media protocols whose paths/shapes differ from `ProfileBackend` (Ark video,
  TokenHub media, Alibaba DashScope speech/rerank/video, Novita media, etc.)
  are intentionally not advertised so direct requests cannot hit wrong paths.
- Pure OpenAI-compatible gateways whose media surface depends on the routed
  model/upstream (`gmi`, `cortecs`, `helicone`, `ionet`, `ollama-cloud`,
  `ovhcloud`, `scaleway`, `stackit`, `zenmux`, `aigateway`, `huggingface`)
  leave `capabilities=()` and rely on on-demand live probing of the user's
  explicit selection instead of provider-name assumptions.
- Wire-shape overrides live in the same profile declaration: GLM / Z.AI video
  uses JSON `/videos/generations` with `/async-result/{id}` polling; xAI video
  uses JSON `/videos/generations`; OpenRouter decisions and Venice decisions
  use the systemone request shape on `/decisions`; Alibaba decisions use the
  systemone dialect on `/systemone`.
- Manual capability selection is always live-probed regardless of a profile's
  declarative defaults, then saved only when `supported`; runtime capability
  flags are gated from the saved selection by `backend._apply_capability_overrides`.
- Verified current defaults include: Groq (embeddings, moderation, audio,
  batch, files), DeepSeek (image input, responses API, effort-envelope
  thinking), Kimi / Xiaomi / Tencent TokenHub / Volcengine Ark / Baseten
  (responses API), Alibaba (responses, image generation, embeddings,
  decisions), MiniMax (image generation + edit, effort-envelope thinking),
  OpenRouter (all OpenAI-compatible media/embeddings/rerank/batch/decisions),
  Novita (embeddings/rerank/files/batch only), DeepInfra (responses,
  embeddings, audio), Nebius (responses, embeddings, rerank, images, files,
  fine-tuning), Venice (responses, images, embeddings, audio, decisions),
  Vercel (responses, embeddings, rerank, images, decisions), xAI
  (`https://api.grok.com/v1`, responses, image, video, files).
- `lmstudio`: `_caps("embeddings", "responses_api")`,
  default `decision_dialect="openai"`.
- `llamacpp`: `_caps("embeddings", "rerank", "decisions")`,
  `decision_dialect="systemone"`.
- `arcee`, `kilocode`, `opencode-zen`, `opencode-go`, `cerebras`,
  `azure-cognitive`, `frogbot`, `atomic-chat` declare
  `multimodal_kinds=()` (text-only / non-chat surface); other profiles default
  to the live-probed image kind. DeepSeek's `multimodal_kinds=("image",)` is
  backed by its vision guide; Xiaomi declares image/audio/video.
- Generic custom protocol entries: `anthropic_compatible` and `google_compatible`
  join `openai_compatible`; all three require a user-defined name + `base_url` and
  use fixed protocol families (no protocol selector for Anthropic/Gemini-compatible
  entries).
- `ollama`: uses the dedicated `OllamaBackend` adapter with
  `decision_dialect="systemone"`.
- Protocol selector metadata: `catalog_payload` marks every OpenAI-family provider
  entry with `supports_protocols=True` and `default_protocol` (`openai-responses`
  for `openai` and `openai_compatible`, `openai-chat` for the other
  OpenAI-compatible profiles); `anthropic`, `google`, `ollama`, `local` and
  `bedrock` expose no OpenAI protocol selector.
