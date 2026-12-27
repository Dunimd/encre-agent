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
| `PROVIDERS` | constant | `list[dict[str, Any]]` | UI provider directory (`id`, `label`, `base_url`, `docs`, `auth`). | PUBLIC |
| `catalog_payload` | function | `def catalog_payload() -> dict[str, Any]` | Snapshot with `providers` only; no per-provider output budget table. | PUBLIC |
| `install_providers` | function | `def install_providers() -> None` | Register every `ProfileAdapter` and special backend (idempotent). | PUBLIC |
| `get_label` | function | `def get_label(provider: Any) -> str` | Resolve the human-readable provider label with a Title-Case fallback. | PUBLIC |
| `provider_label` | function | `def provider_label(provider: Any) -> str` | Alias for `get_label`. | PUBLIC |
| `known_provider_labels` | function | `def known_provider_labels() -> dict[str, str]` | Return a copy of the catalog-backed `id -> label` mapping. | PUBLIC |

## Wiring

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
