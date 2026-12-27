# `harness/encre/backend.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 155 lines |
| Tag | — |
| `__all__` | — |
| Source | [backend.py](../../harness/encre/backend.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `create_backend` | function | `def create_backend(type: str, **kwargs: Any) -> BaseBackend \| None` | Construct the backend for ``type`` through the adapter registry. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_override_context_window`, `_apply_sampling_overrides`, `_apply_protocol`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_override_context_window` | `def _override_context_window(backend: BaseBackend, window: int) -> None` | Force ``context_window_size()`` to return an explicit per-model value. | INTERNAL |
| `_apply_sampling_overrides` | `def _apply_sampling_overrides(backend: BaseBackend, temperature: float \| None, top_p: float \| None, top_k: int \| None) -> None` | Stamp user-configured sampling overrides onto ANY backend instance. | INTERNAL |
| `_apply_protocol` | `def _apply_protocol(backend: BaseBackend, protocol: str) -> None` | Select the wire protocol on backends that support protocol choice (`set_protocol`); unsupported values raise ValueError. | INTERNAL |
| `create_backend` | `def create_backend(type: str, **kwargs: Any) -> BaseBackend \| None` | Construct the backend for ``type`` through the adapter registry. | PUBLIC |
