# `core/encre_agent/host_tools/env_passthrough.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.host_tools` |
| Size | 74 lines |
| Tag | — |
| `__all__` | — |
| Source | [env_passthrough.py](../../../core/encre_agent/host_tools/env_passthrough.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `register_env_passthrough` | function | `def register_env_passthrough(names: list[str] \| tuple[str, ...] \| str) -> None` | Register environment variable name(s) for subprocess passthrough. | PUBLIC |
| `get_env_passthrough` | function | `def get_env_passthrough() -> frozenset[str]` | Return the set of environment variables registered for passthrough. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger(__name__)` |
| `_passthrough` | `set()` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `register_env_passthrough` | `def register_env_passthrough(names: list[str] \| tuple[str, ...] \| str) -> None` | Register environment variable name(s) for subprocess passthrough. | PUBLIC |
| `get_env_passthrough` | `def get_env_passthrough() -> frozenset[str]` | Return the set of environment variables registered for passthrough. | PUBLIC |
