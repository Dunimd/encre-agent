# `harness/encre/contracts/evolution_lookup.py`

**Purpose** — Provider hook for locating the shared evolution engine without layering cycles.

| Field | Value |
|---|---|
| Package | `harness.encre.contracts` |
| Size | 48 lines |
| Tag | — |
| `__all__` | get_shared_evolution_engine, set_evolution_engine_provider |
| Source | [evolution_lookup.py](../../../harness/encre/contracts/evolution_lookup.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `set_evolution_engine_provider` | function | `def set_evolution_engine_provider(provider: Callable[[], Any] \| None) -> None` | Register (or clear with ``None``) the shared engine factory. | PUBLIC |
| `get_shared_evolution_engine` | function | `def get_shared_evolution_engine() -> Any \| None` | Return the shared evolution engine, or ``None`` when none is registered. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_provider` | `None` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `set_evolution_engine_provider` | `def set_evolution_engine_provider(provider: Callable[[], Any] \| None) -> None` | Register (or clear with ``None``) the shared engine factory. | PUBLIC |
| `get_shared_evolution_engine` | `def get_shared_evolution_engine() -> Any \| None` | Return the shared evolution engine, or ``None`` when none is registered. | PUBLIC |
