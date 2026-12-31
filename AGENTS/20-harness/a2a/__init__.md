# `harness/encre/a2a/__init__.py`

**Purpose** — A2A (Agent-to-Agent) interoperability adapter for Encre.

| Field | Value |
|---|---|
| Package | `harness.encre.a2a` |
| Size | 108 lines |
| Tag | — |
| `__all__` | A2A_PROTOCOL_VERSION, TERMINAL_STATES, NON_TERMINAL_STATES, AgentCapabilities, AgentCard, AgentSkill, A2AArtifact, Message, Task, TaskStatus, TextPart, create_agent_card, create_a2a_app, A2AClient, A2AError, A2ARPCError |
| Source | [__init__.py](../../../harness/encre/a2a/__init__.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: none

## Module constants

| Name | Value |
|---|---|
| `_LAZY_ATTRS` | `{'A2A_PROTOCOL_VERSION': ('encre.a2a.models', 'A2A_PROTOCOL_VERSION'), 'TERMINA…` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `__getattr__` | `def __getattr__(name: str) -> Any` |  | INTERNAL |
| `__dir__` | `def __dir__() -> list[str]` |  | INTERNAL |

## Additional lazy exports

`FilePart`, `DataPart`, `PushNotificationConfig`, `A2ABearerAuth`, `A2AClientAuth`, `A2ATaskStore`, `InMemoryA2ATaskStore`, `FileA2ATaskStore`, `send_push_notification`.
