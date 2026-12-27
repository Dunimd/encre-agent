# `harness/encre/memdir/_consolidation_part1.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 437 lines |
| Tag | — |
| `__all__` | — |
| Source | [_consolidation_part1.py](../../../harness/encre/memdir/_consolidation_part1.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `NightlyConsolidator` | class | `class NightlyConsolidator` | Scheduled corpus-wide consolidation pass over the memory graph. | PUBLIC |
| `load_evolution_config` | function | `def load_evolution_config() -> dict[str, Any]` | Load the evolution config (missing keys -> defaults, corrupt -> all). | PUBLIC |
| `save_evolution_config` | function | `def save_evolution_config(cfg: dict[str, Any]) -> None` | Persist the evolution config (failure logged only). | PUBLIC |
| `resolve_evolution_model` | function | `def resolve_evolution_model(key: str='evolution_model') -> str` | Resolve an explicit evolution model override (never the session model). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_config_path`, `_read_state`, `_local_midnight`, `_belief_flow`

## Classes

### `NightlyConsolidator`

Visibility: **PUBLIC** · Scheduled corpus-wide consolidation pass over the memory graph.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(store: Any, *, curator: Any=None, dream_hour: int=0, enabled: bool=True, queue: Any=None, executor: Any=None, distiller: Any=None, on_run: Any=None, idle_probe: Any=None, reflection_hook: Any=None) -> None` |  | INTERNAL |
| `maybe_run` | `def maybe_run() -> bool` | Run one pass when the dream window is due; return whether it ran. | PUBLIC |
| `_run_pass` | `def _run_pass() -> None` | Run one pass, through the owner's reflection hook when present. | INTERNAL |
| `run_once` | `def run_once() -> dict[str, Any]` | Run one full consolidation pass and write the dream report. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `load_evolution_config` | `def load_evolution_config() -> dict[str, Any]` | Load the evolution config (missing keys -> defaults, corrupt -> all). | PUBLIC |
| `save_evolution_config` | `def save_evolution_config(cfg: dict[str, Any]) -> None` | Persist the evolution config (failure logged only). | PUBLIC |
| `resolve_evolution_model` | `def resolve_evolution_model(key: str='evolution_model') -> str` | Resolve an explicit evolution model override (never the session model). | PUBLIC |
