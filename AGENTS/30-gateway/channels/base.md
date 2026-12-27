# `core/encre_agent/channels/base.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.channels` |
| Size | 152 lines |
| Tag | — |
| `__all__` | — |
| Source | [base.py](../../../core/encre_agent/channels/base.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `Channel` | class | `class Channel` | Abstract transport surface between one client endpoint and the agent runtime. | PUBLIC |

## Classes

### `Channel` (ABC)

Visibility: **PUBLIC** · Abstract transport surface between one client endpoint and the agent runtime.

| Field | Type | Default |
|---|---|---|
| `name` | `ClassVar[str]` | `` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `start` | `@abstractmethod async def start(router: EventRouter) -> None` | Start the channel's listening loop and begin dispatching messages. | PUBLIC |
| `stop` | `@abstractmethod async def stop() -> None` | Stop the channel's listening loop and release channel-local resources. | PUBLIC |
