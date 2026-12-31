# `harness/encre/backends/adapters.py`

**Purpose** — Built-in adapter dispatch table. `BUILTIN_ADAPTERS` now contains only the four wire protocols (`openai`, `anthropic`, `google`, `openai_compatible`) plus the composite `failover` and `router` adapters. Vendor adapters are registered from `encre_agent.provider_catalog.install_providers()`.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Tag | — |
| `__all__` | — |
| Source | [adapters.py](../../../harness/encre/backends/adapters.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SimpleBackendAdapter` | class | `class SimpleBackendAdapter` | Adapter for one concrete backend class, matched by exact type string. | PUBLIC |
| `FailoverAdapter` | class | `class FailoverAdapter` | Adapter for the composite failover backend. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_build_thinking_kwargs`, `_build_failover_backends`, `_FAILOVER_ACCEPTED`, `_create_failover`

## Module constants

| Name | Value |
|---|---|
| `_FAILOVER_ACCEPTED` | `frozenset({'retry_config', 'connection_monitor'})` |

## Classes

### `SimpleBackendAdapter`

Visibility: **PUBLIC** · Adapter for one concrete backend class, matched by exact type string.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(name: str, backend_cls: type[BaseBackend], protocol: str='openai-chat') -> None` |  | PUBLIC |
| `matches` | `def matches(config: BackendConfig) -> bool` | Serve only the exact ``backend_type`` this adapter was built for. | PUBLIC |
| `create` | `def create(config: BackendConfig) -> BaseBackend` | Construct the backend with the historical kwarg preprocessing. | PUBLIC |
| `model_info` | `def model_info(model_name: str, config: BackendConfig \| None=None) -> ModelInfo \| None` | Decline: built-in model metadata lives in the static registry. | PUBLIC |

### `FailoverAdapter`

Visibility: **PUBLIC** · Adapter for the composite failover backend.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `matches` | `def matches(config: BackendConfig) -> bool` | Serve only ``backend_type == "failover"``. | PUBLIC |
| `create` | `def create(config: BackendConfig) -> BaseBackend` | Delegate to the failover constructor (children built lazily). | PUBLIC |
| `model_info` | `def model_info(model_name: str, config: BackendConfig \| None=None) -> ModelInfo \| None` | Decline: failover delegates capability queries to its primary. | PUBLIC |

## Built-in protocol adapters

`BUILTIN_ADAPTERS` registers `openai_compatible`, `anthropic_compatible` and
`google_compatible` alongside the native protocols. Anthropic-compatible resolves to
`AnthropicBackend` with the `anthropic` thinking envelope; Gemini-compatible resolves to
`GoogleBackend` with the `google` envelope, so custom relays inherit the same probe and
runtime behavior as the first-party backends.

