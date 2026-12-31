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
| `ConsolidationPass` | class | `class ConsolidationPass` | Scheduled corpus-wide consolidation pass over the memory graph. | PUBLIC |
| `load_evolution_config` | function | `def load_evolution_config() -> dict[str, Any]` | Load the evolution config (missing keys -> defaults, corrupt -> all). | PUBLIC |
| `save_evolution_config` | function | `def save_evolution_config(cfg: dict[str, Any]) -> None` | Persist the evolution config (failure logged only). | PUBLIC |
| `resolve_evolution_model` | function | `def resolve_evolution_model(key: str='evolution_model') -> str` | Resolve an explicit evolution model override (never the session model). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_config_path`, `_read_state`, `_local_midnight`, `_belief_flow`

## Classes

### `ConsolidationPass`

Visibility: **PUBLIC** · Scheduled corpus-wide consolidation pass over the memory graph.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(store: Any, *, curator: Any=None, consolidation_hour: int=0, enabled: bool=False, ...)` |  | INTERNAL |
| `maybe_run` | `def maybe_run() -> bool` | Run one pass when the consolidation window is due; return whether it ran. | PUBLIC |
| `_run_pass` | `def _run_pass() -> None` | Run one pass, through the owner's reflection hook when present. | INTERNAL |
| `run_once` | `def run_once() -> dict[str, Any]` | Run one full consolidation pass and write the consolidation report. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `load_evolution_config` | `def load_evolution_config() -> dict[str, Any]` | Load the evolution config (missing keys -> defaults, corrupt -> all). | PUBLIC |
| `save_evolution_config` | `def save_evolution_config(cfg: dict[str, Any]) -> None` | Persist the evolution config (failure logged only). | PUBLIC |
| `resolve_evolution_model` | `def resolve_evolution_model(key: str='evolution_model') -> str` | Resolve an explicit evolution model override (never the session model). | PUBLIC |
