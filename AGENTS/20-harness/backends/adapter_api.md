# `harness/encre/backends/adapter_api.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 133 lines |
| Tag | — |
| `__all__` | — |
| Source | [adapter_api.py](../../../harness/encre/backends/adapter_api.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BackendConfig` | class | `class BackendConfig` | Immutable snapshot of one ``create_backend`` request. | PUBLIC |
| `BackendAdapter` | class | `class BackendAdapter` | The structural contract every backend adapter implements. | PUBLIC |

## Classes

### `BackendConfig`

Visibility: **PUBLIC** · Immutable snapshot of one ``create_backend`` request.

| Field | Type | Default |
|---|---|---|
| `backend_type` | `str` | `` |
| `kwargs` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `model` | `@property def model() -> str` | The requested model name (``""`` when not supplied). | PUBLIC |
| `api_key` | `@property def api_key() -> str` | The supplied API key (``""`` when not supplied). | PUBLIC |
| `base_url` | `@property def base_url() -> str` | The supplied API base URL (``""`` when not supplied). | PUBLIC |

### `BackendAdapter` (Protocol)

Visibility: **PUBLIC** · The structural contract every backend adapter implements.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `matches` | `def matches(config: BackendConfig) -> bool` | Return ``True`` when this adapter can serve ``config``. | PUBLIC |
| `create` | `def create(config: BackendConfig) -> BaseBackend` | Construct the real backend for ``config``. | PUBLIC |
| `model_info` | `def model_info(model_name: str, config: BackendConfig \| None=None) -> ModelInfo \| None` | Describe ``model_name``, or ``None`` when the adapter cannot. | PUBLIC |
