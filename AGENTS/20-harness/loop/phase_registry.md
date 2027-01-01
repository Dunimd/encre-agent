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
| `REQUIRED_PHASE_NAMES` | constant | `frozenset[str]` | Lifecycle-required phase names; optional phases may be unregistered freely. | PUBLIC |
| `missing_required_phases` | function | `def missing_required_phases(phases: list[PhaseProtocol]) -> list[str]` | Return required phase names absent from `phases`, sorted. | PUBLIC |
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

## Notes

- `REQUIRED_PHASE_NAMES` = `system_prompt`, `model`, `post_stream`, `prepare_tools`, `execute_tools`, `end_of_turn`. The runner calls `missing_required_phases()` on the active mode pipeline and raises `ValueError` before any model call if a required phase is absent; `session_start`, `pre_model_compact`, `secondary_tools` and `post_tool_compact` are optional and removable.
