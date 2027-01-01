# `harness/encre/backend.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 222 lines |
| Tag | — |
| `__all__` | — |
| Source | [backend.py](../../harness/encre/backend.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `create_backend` | function | `def create_backend(type: str, **kwargs: Any) -> BaseBackend \| None` | Construct the backend for ``type`` through the adapter registry. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_override_context_window`, `_apply_sampling_overrides`, `_apply_protocol`, `_apply_capability_overrides`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_override_context_window` | `def _override_context_window(backend: BaseBackend, window: int) -> None` | Force ``context_window_size()`` to return an explicit per-model value. | INTERNAL |
| `_apply_sampling_overrides` | `def _apply_sampling_overrides(backend: BaseBackend, temperature: float \| None, top_p: float \| None, top_k: int \| None) -> None` | Stamp user-configured sampling overrides onto ANY backend instance. | INTERNAL |
| `_apply_protocol` | `def _apply_protocol(backend: BaseBackend, protocol: str) -> None` | Select the wire protocol on backends that support protocol choice (`set_protocol`); unsupported values raise ValueError. | INTERNAL |
| `_apply_capability_overrides` | `def _apply_capability_overrides(backend: Any, capabilities: Any) -> None` | Apply the active model's verified capability map to runtime `supports_*` predicates (`None` keeps protocol defaults; an empty dict disables all optional capabilities; multimodal input is intersected with the model's own image/PDF/audio/video verdicts, retaining the provider surface only for legacy rows carrying the image verdict alone). | INTERNAL |
| `create_backend` | `def create_backend(type: str, **kwargs: Any) -> BaseBackend \| None` | Construct the backend for ``type`` through the adapter registry; consumes `protocol` and `capabilities` kwargs and applies them after construction. | PUBLIC |
