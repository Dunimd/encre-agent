# `harness/encre/triggers/registry.py`

**Purpose** — Unified bus-subscription registry (SPEC I.2).

| Field | Value |
|---|---|
| Package | `harness.encre.triggers` |
| Size | 349 lines |
| Tag | — |
| `__all__` | SubscriptionRegistry, get_shared_registry, reset_shared_registry |
| Source | [registry.py](../../../harness/encre/triggers/registry.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SubscriptionRegistry` | class | `class SubscriptionRegistry` | Single place where bus subscriptions are declared and wired. | PUBLIC |
| `get_shared_registry` | function | `def get_shared_registry(bus: Any \| None=None) -> SubscriptionRegistry` |  | PUBLIC |
| `reset_shared_registry` | function | `def reset_shared_registry() -> None` | Clear shared registry state (tests only). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_HandlerResolver`, `_bus_ref`, `_handler_resolver`, `_SHARED_LOCK`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger(__name__)` |
| `_HandlerResolver` | `Callable[[], Callable[[Any], Any] \| None]` |
| `_SHARED` | `None` |
| `_SHARED_LOCK` | `threading.Lock()` |

## Classes

### `SubscriptionRegistry`

Visibility: **PUBLIC** · Single place where bus subscriptions are declared and wired.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(bus: Any \| None=None) -> None` |  | INTERNAL |
| `_live_attached_buses` | `def _live_attached_buses() -> list[Any]` |  | INTERNAL |
| `_prune_dead` | `def _prune_dead() -> None` | Drop subscriptions whose bound-method receiver died. | INTERNAL |
| `attach_bus` | `def attach_bus(bus: Any) -> None` | Bind registry to ``bus`` and wire unbound subscriptions onto it. | PUBLIC |
| `_wired_buses_for_bus` | `def _wired_buses_for_bus(bus: Any, key: tuple) -> dict[str, bool]` |  | INTERNAL |
| `detach_bus` | `def detach_bus(bus: Any) -> int` | Unwire all subscriptions on ``bus`` and stop tracking it; returns count. | PUBLIC |
| `register` | `def register(subscription: Subscription, handler: Callable[[Any], Any], *, bus: Any \| None=None) -> Subscription` | Register ``subscription`` -> ``handler(event)``. | PUBLIC |
| `subscribe_kinds` | `def subscribe_kinds(*, owner: str, kinds: str \| Iterable[str], handler: Callable[[Any], Any], bus: Any=None, name: str='', source: TriggerSource=TriggerSource.EVENT) -> Subscription` | Convenience API for internal observers (``Action.OBSERVE``). | PUBLIC |
| `unregister` | `def unregister(subscription: Subscription) -> bool` | Unsubscribe ``subscription`` everywhere it was wired. Idempotent. | PUBLIC |
| `_wire` | `def _wire(sub: Subscription, resolver: _HandlerResolver, bus: Any, *, append_only: bool=False) -> None` |  | INTERNAL |
| `describe` | `def describe() -> list[dict[str, Any]]` |  | PUBLIC |
| `wildcard_count` | `def wildcard_count() -> int` |  | PUBLIC |
| `publish` | `def publish(event: Any) -> None` | Forward an event to the bound bus (used by trigger firing glue). | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_shared_registry` | `def get_shared_registry(bus: Any \| None=None) -> SubscriptionRegistry` |  | PUBLIC |
| `reset_shared_registry` | `def reset_shared_registry() -> None` | Clear shared registry state (tests only). | PUBLIC |
