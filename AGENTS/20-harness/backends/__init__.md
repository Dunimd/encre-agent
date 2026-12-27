# `harness/encre/backends/__init__.py`

**Purpose** — The four wire-protocol LLM adapters (OpenAI Responses/Chat, Anthropic Messages, Google Gemini) plus shared infrastructure. Vendor-specific behaviour is declared as `ProviderProfile` data in the product layer (`encre_agent.provider_catalog`). No built-in models.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Tag | — |
| `__all__` | DEFAULT_RETRY_CONFIG, AdapterRegistry, AnthropicBackend, AuthManager, BackendAdapter, BackendConfig, BaseBackend, ConnectionErrorCategory, ConnectionErrorInfo, ConnectionHealthMonitor, CostTracker, FailoverBackend, GoogleBackend, HeartbeatSession, OpenAIBackend, OpenAICompatibleBackend, OpenAISSEBackend, ProfileAdapter, ProfileBackend, ProviderProfile, RetryConfig, RetryEvent, RouterBackend, TaskCategory, build_thinking_kwargs, default_registry, format_connection_error, register_backend_adapter, retry_with_backoff, unregister_backend_adapter |
| Source | [__init__.py](../../../harness/encre/backends/__init__.py) |

## Exposed / public API

_No public top-level classes or functions._
