# `harness/encre/dag/mailbox.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.dag` |
| Size | 104 lines |
| Tag | — |
| `__all__` | — |
| Source | [mailbox.py](../../../harness/encre/dag/mailbox.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MailboxMessage` | class | `class MailboxMessage` | One message delivered through a mailbox. | PUBLIC |
| `EncreMailbox` | class | `class EncreMailbox` | Async inbox/outbox for a single swarm participant. | PUBLIC |

## Classes

### `MailboxMessage`

Visibility: **PUBLIC** · One message delivered through a mailbox.

| Field | Type | Default |
|---|---|---|
| `sender` | `str` | ```` |
| `content` | `str` | ```` |
| `timestamp` | `float` | `field(default_factory=time.time)` |
| `metadata` | `dict` | `field(default_factory=dict)` |

### `EncreMailbox`

Visibility: **PUBLIC** · Async inbox/outbox for a single swarm participant.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(owner_id: str='', max_messages: int=100, timeout: float=30.0)` |  | INTERNAL |
| `send` | `async def send(recipient_mailbox: EncreMailbox, content: str, metadata: dict \| None=None) -> None` |  | PUBLIC |
| `receive` | `async def receive(timeout: float \| None=None) -> MailboxMessage \| None` |  | PUBLIC |
| `peek` | `def peek() -> list[MailboxMessage]` |  | PUBLIC |
| `clear` | `def clear() -> None` |  | PUBLIC |
