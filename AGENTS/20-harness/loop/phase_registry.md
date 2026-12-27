# `harness/encre/loop/phase_registry.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 120 lines |
| Tag | — |
| `__all__` | — |
| Source | [phase_registry.py](../../../harness/encre/loop/phase_registry.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PhaseRegistry` | class | `class PhaseRegistry` | Holds the loop's phases keyed by their unique ``name``. | PUBLIC |

## Classes

### `PhaseRegistry`

Visibility: **PUBLIC** · Holds the loop's phases keyed by their unique ``name``.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `register` | `def register(phase: PhaseProtocol) -> None` | Register ``phase`` under its ``name``. | PUBLIC |
| `unregister` | `def unregister(name: str) -> bool` | Remove the phase registered under ``name``. | PUBLIC |
| `get` | `def get(name: str) -> PhaseProtocol \| None` | Return the phase registered under ``name`` (``None`` if absent). | PUBLIC |
| `pipeline` | `def pipeline(mode: AgentMode \| None) -> list[PhaseProtocol]` | Return the phases active for ``mode``, in registration order. | PUBLIC |
| `names` | `def names() -> list[str]` | Return all registered phase names in registration order. | PUBLIC |
