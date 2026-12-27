# `harness/encre/backends/registry.py`

**Purpose** — Model metadata registry for user-supplied model info. The registry starts
empty and the base ships no built-in model or vendor table; unknown models resolve to a
neutral `ModelInfo` record.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 204 lines |
| Tag | — |
| `__all__` | — |
| Source | [registry.py](../../../harness/encre/backends/registry.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ModelInfo` | class | `class ModelInfo` | Metadata for a single LLM model. | PUBLIC |
| `BackendRegistry` | class | `class BackendRegistry` | Thread-safe registry for model metadata. | PUBLIC |
| `resolve_model_info` | function | `def resolve_model_info(model_name: str, provider: str \| None=None) -> ModelInfo` | Resolve model metadata from the registry, adapters, or a neutral record. | PUBLIC |

## Internal-only symbols

None — the registry starts empty and resolves only user-registered models.

## Module constants

| Name | Value |
|---|---|
| `REGISTRY` | `BackendRegistry()` |

## Classes

### `ModelInfo`

Visibility: **PUBLIC** · Metadata for a single LLM model.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `provider` | `str` | `` |
| `context_window` | `int` | `128000` |
| `max_output_tokens` | `int` | `8192` |
| `supports_tools` | `bool` | `True` |
| `supports_thinking` | `bool` | `False` |
| `supports_images` | `bool` | `False` |
| `supports_prompt_caching` | `bool` | `False` |
| `supports_streaming` | `bool` | `True` |
| `aliases` | `list[str] \| None` | `None` |
| `pricing_input_per_1m` | `float` | `0.0` |
| `pricing_output_per_1m` | `float` | `0.0` |
| `extra` | `dict[str, Any] \| None` | `None` |

### `BackendRegistry`

Visibility: **PUBLIC** · Thread-safe registry for model metadata.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` | Initialise an empty registry (no built-in model list). | PUBLIC |
| `register` | `def register(model: ModelInfo) -> None` | Register a new model or update an existing one. | PUBLIC |
| `resolve` | `def resolve(model_name: str) -> ModelInfo \| None` | Look up a model by name or alias. | PUBLIC |
| `unregister` | `def unregister(model_name: str) -> None` | Remove a model from the registry. | PUBLIC |
| `list_models` | `def list_models() -> list[ModelInfo]` | Return a snapshot of all registered models. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `resolve_model_info` | `def resolve_model_info(model_name: str, provider: str \| None=None) -> ModelInfo` | Resolve model metadata from the registry, adapters, or a neutral record. | PUBLIC |
