# `core/encre_agent/gateway/delivery.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 450 lines |
| Tag | — |
| `__all__` | — |
| Source | [delivery.py](../../../core/encre_agent/gateway/delivery.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DeliveryTarget` | class | `class DeliveryTarget` | A resolved delivery destination. | PUBLIC |
| `DeliveryResult` | class | `class DeliveryResult` | Per-target outcome of a :meth:`DeliveryRouter.deliver` call. | PUBLIC |
| `DeliveryRouter` | class | `class DeliveryRouter` | Routes outbound content to one or more platform targets. | PUBLIC |
| `set_active_gateway_runner` | function | `def set_active_gateway_runner(runner: Any) -> None` | Register the process-wide gateway runner backing the SDK connector push. | PUBLIC |
| `clear_active_gateway_runner` | function | `def clear_active_gateway_runner(runner: Any \| None=None) -> None` | Clear the active runner when it is current (or unconditionally). | PUBLIC |
| `get_active_gateway_runner` | function | `def get_active_gateway_runner() -> Any \| None` | Return the active gateway runner, or None before server wiring. | PUBLIC |
| `list_connectors` | function | `def list_connectors() -> list[dict[str, Any]]` | List connected connectors and their resolved default targets for plugins. | PUBLIC |
| `deliver_to_connectors` | function | `async def deliver_to_connectors(content: str, targets: list[str] \| None=None, *, origin: tuple[str, str] \| None=None) -> list[dict[str, Any]]` | Deliver through the gateway's unified connector router (SDK facade). | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `MAX_PLATFORM_OUTPUT` | `4000` |
| `_TRUNCATION_NOTE` | `'... [truncated, full output saved to {path}]'` |
| `_ACTIVE_GATEWAY_RUNNER` | `None` |

## Classes

### `DeliveryTarget`

Visibility: **PUBLIC** · A resolved delivery destination.

| Field | Type | Default |
|---|---|---|
| `raw` | `str` | `` |
| `platform` | `str` | `` |
| `chat_id` | `str \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `parse` | `@classmethod def parse(raw: str) -> 'DeliveryTarget'` | Parse a target string into a :class:`DeliveryTarget`. | PUBLIC |

### `DeliveryResult`

Visibility: **PUBLIC** · Per-target outcome of a :meth:`DeliveryRouter.deliver` call.

| Field | Type | Default |
|---|---|---|
| `target` | `str` | `` |
| `success` | `bool` | `` |
| `message_id` | `str \| None` | `None` |
| `error` | `str \| None` | `None` |
| `truncated` | `bool` | `False` |
| `saved_path` | `str \| None` | `None` |

### `DeliveryRouter`

Visibility: **PUBLIC** · Routes outbound content to one or more platform targets.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(adapter_manager: Any, *, max_output: int=MAX_PLATFORM_OUTPUT, audit_dir: str \| Path \| None=None) -> None` | Initialize the delivery router with an adapter manager and optional config. | PUBLIC |
| `_get_adapter` | `def _get_adapter(platform: str) -> Any \| None` | Look up a live adapter instance by platform name. | INTERNAL |
| `_resolve_default_chat_id` | `def _resolve_default_chat_id(adapter: Any) -> str \| None` | Resolve a bare target's chat id: adapter home channel, gateway home_channels map, then the adapter's last inbound chat. | INTERNAL |
| `_resolve_chat_id` | `def _resolve_chat_id(adapter: Any, target: DeliveryTarget) -> str \| None` | Resolve the chat id for a target, using explicit chat_id or the default target resolution above. | INTERNAL |
| `_maybe_truncate` | `def _maybe_truncate(content: str, adapter: Any) -> tuple[str, bool, str \| None]` | Apply truncation per the adapter's capability bits. | INTERNAL |
| `_save_audit` | `def _save_audit(content: str) -> str` | Save the full content to an encrypted audit file and return its path. | INTERNAL |
| `deliver` | `async def deliver(content: str, targets: list[str] \| None=None, *, origin: tuple[str, str] \| None=None) -> list[DeliveryResult]` | Deliver content to each target. | PUBLIC |

## Active runner lifecycle

`EncreServer` calls `set_active_gateway_runner(self._adapter_manager)` when it constructs
its `GatewayRunner`, and `clear_active_gateway_runner(self._adapter_manager)` after
`stop()`. Plugins reach the same instance through `encre.pluginapi.gateway` without
importing product modules. `list_connectors()` returns `[]` and `deliver_to_connectors()`
raises `RuntimeError("gateway is not running")` when no runner is active.
