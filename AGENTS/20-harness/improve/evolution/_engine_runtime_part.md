# `harness/encre/improve/evolution/_engine_runtime_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.improve.evolution` |
| Size | 230 lines |
| Tag | — |
| `__all__` | — |
| Source | [_engine_runtime_part.py](../../../../harness/encre/improve/evolution/_engine_runtime_part.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_project_key`, `_SelfEvolutionRuntimeMixin`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.improve.evolution.engine')` |

## Classes

### `_SelfEvolutionRuntimeMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `mark_autonomy_run` | `def mark_autonomy_run(session_id: str, *, kind: str, reason: str, parent_session_id: str='') -> None` | Register a machine-initiated (autonomy) run by its session id. | PUBLIC |
| `autonomy_origin_for` | `def autonomy_origin_for(session_id: str) -> dict[str, Any] \| None` | The origin stamp for a registered autonomy session, or ``None``. | PUBLIC |
| `add_event_listener` | `def add_event_listener(fn: Any) -> None` | Register a sync ``fn(kind, event)`` surface listener. | PUBLIC |
| `_ensure_mirror_subscriptions` | `def _ensure_mirror_subscriptions(bus: Any, *, late: bool) -> None` | Ensure one registry-owned mirror subscription per (engine, bus, kind). | INTERNAL |
| `detach_bus` | `def detach_bus(bus: Any) -> None` | Unwire mirror subscriptions for *bus* from SubscriptionRegistry. | PUBLIC |
| `_dispatch_listeners` | `def _dispatch_listeners(event: Any) -> None` | Mirror one bus event to every surface listener (never raises). | INTERNAL |
| `_prune_runtimes` | `def _prune_runtimes() -> list[Any]` | Drop dead bindings and return the live loops, newest first. | INTERNAL |
| `_resolve_backend` | `def _resolve_backend() -> Any` | Newest live loop backend, or ``None`` when no runtime is bound. | INTERNAL |
| `_resolve_registry` | `def _resolve_registry() -> Any` | Newest live loop tool registry, or ``None`` when none is bound. | INTERNAL |
| `_workspace_of` | `@staticmethod def _workspace_of(loop: Any) -> str` | Workspace root exposed by one loop (``""`` when it has none). | INTERNAL |
| `_resolve_workspace` | `def _resolve_workspace() -> str` | Newest live loop's workspace root, or ``""`` when unresolvable. | INTERNAL |
| `_restore_satellites` | `def _restore_satellites() -> None` | Load persisted satellite state exactly once (process-wide). | INTERNAL |

