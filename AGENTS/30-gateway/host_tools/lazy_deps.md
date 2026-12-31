# `core/encre_agent/host_tools/lazy_deps.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.host_tools` |
| Size | 199 lines |
| Tag | — |
| `__all__` | — |
| Source | [lazy_deps.py](../../../core/encre_agent/host_tools/lazy_deps.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `feature_missing` | function | `def feature_missing(feature: str) -> tuple[str, ...]` | Return the package specs in *feature* that are not yet installed. | PUBLIC |
| `ensure` | function | `def ensure(feature: str, prompt: bool=True) -> bool` | Install every missing package in *feature*. Returns success. | PUBLIC |
| `ensure_and_bind` | function | `def ensure_and_bind(feature: str, import_fn: Callable[[], dict[str, Any] \| None], target_globals: dict[str, Any], prompt: bool=False) -> bool` | Ensure *feature* is importable, then bind imports into module globals. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_module_name`, `_is_available`

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger(__name__)` |
| `FEATURE_PACKAGES` | `{'platform.matrix': ['mautrix', 'Markdown', 'aiosqlite', 'asyncpg', 'aiohttp-so…` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_module_name` | `def _module_name(distribution: str) -> str` | Map a distribution name to its importable top-level module name. | INTERNAL |
| `_is_available` | `def _is_available(distribution: str) -> bool` | Return ``True`` if the distribution's top-level module is importable. | INTERNAL |
| `feature_missing` | `def feature_missing(feature: str) -> tuple[str, ...]` | Return the package specs in *feature* that are not yet installed. | PUBLIC |
| `ensure` | `def ensure(feature: str, prompt: bool=True) -> bool` | Install every missing package in *feature*. Returns success. | PUBLIC |
| `ensure_and_bind` | `def ensure_and_bind(feature: str, import_fn: Callable[[], dict[str, Any] \| None], target_globals: dict[str, Any], prompt: bool=False) -> bool` | Ensure *feature* is importable, then bind imports into module globals. | PUBLIC |
