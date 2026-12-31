# `harness/encre/a2a/models.py`

**Purpose** — Core A2A (Agent-to-Agent) wire models.

| Field | Value |
|---|---|
| Package | `harness.encre.a2a` |
| Size | 470 lines |
| Tag | — |
| `__all__` | A2A_PROTOCOL_VERSION, TERMINAL_STATES, NON_TERMINAL_STATES, TextPart, Message, TaskStatus, A2AArtifact, Task, AgentSkill, AgentCapabilities, extract_text, new_id, part_from_dict, part_to_dict, utc_now_iso |
| Source | [models.py](../../../harness/encre/a2a/models.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TextPart` | class | `class TextPart` | A plain-text A2A Part (``{"kind": "text", "text": ...}``). | PUBLIC |
| `Message` | class | `class Message` | A2A ``Message`` object (``role`` in ``user`` / ``agent``). | PUBLIC |
| `TaskStatus` | class | `class TaskStatus` | A2A ``TaskStatus`` (``state`` plus optional agent ``message``). | PUBLIC |
| `A2AArtifact` | class | `class A2AArtifact` | A2A ``Artifact`` produced by a completed (or streaming) task. | PUBLIC |
| `Task` | class | `class Task` | A2A ``Task`` resource tracked by the task store. | PUBLIC |
| `AgentSkill` | class | `class AgentSkill` | A single capability advertised on an :class:`~encre.a2a.card.AgentCard`. | PUBLIC |
| `AgentCapabilities` | class | `class AgentCapabilities` | A2A ``AgentCapabilities`` advertisement. | PUBLIC |
| `new_id` | function | `def new_id() -> str` | Return a fresh hex identifier. | PUBLIC |
| `utc_now_iso` | function | `def utc_now_iso() -> str` | Return the current UTC time as an ISO-8601 string. | PUBLIC |
| `extract_text` | function | `def extract_text(parts: Any) -> str` | Concatenate text from a list of Part objects or Part dicts. | PUBLIC |
| `part_from_dict` | function | `def part_from_dict(data: dict[str, Any]) -> TextPart \| dict[str, Any]` | Coerce a wire Part dict to :class:`TextPart` (text) or keep rich dicts. | PUBLIC |
| `part_to_dict` | function | `def part_to_dict(part: Any) -> dict[str, Any]` | Serialise a Part object or dict. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `A2A_PROTOCOL_VERSION` | `'0.3.0'` |
| `TERMINAL_STATES` | `frozenset({'completed', 'failed', 'canceled', 'rejected', 'auth-required'})` |
| `NON_TERMINAL_STATES` | `frozenset({'submitted', 'working', 'input-required'})` |

## Classes

### `TextPart`

Visibility: **PUBLIC** · A plain-text A2A Part (``{"kind": "text", "text": ...}``).

| Field | Type | Default |
|---|---|---|
| `text` | `str` | ```` |
| `kind` | `str` | `'text'` |
| `metadata` | `dict[str, Any] \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> TextPart` |  | PUBLIC |

### `Message`

Visibility: **PUBLIC** · A2A ``Message`` object (``role`` in ``user`` / ``agent``).

| Field | Type | Default |
|---|---|---|
| `role` | `str` | `'agent'` |
| `parts` | `list[Any]` | `field(default_factory=list)` |
| `messageId` | `str` | `field(default_factory=new_id)` |
| `contextId` | `str \| None` | `None` |
| `taskId` | `str \| None` | `None` |
| `metadata` | `dict[str, Any] \| None` | `None` |
| `kind` | `str` | `'message'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | INTERNAL |
| `text` | `@property def text() -> str` |  | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> Message` |  | PUBLIC |

### `TaskStatus`

Visibility: **PUBLIC** · A2A ``TaskStatus`` (``state`` plus optional agent ``message``).

| Field | Type | Default |
|---|---|---|
| `state` | `str` | `'submitted'` |
| `message` | `Message \| dict[str, Any] \| None` | `None` |
| `timestamp` | `str \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | INTERNAL |
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> TaskStatus` |  | PUBLIC |

### `A2AArtifact`

Visibility: **PUBLIC** · A2A ``Artifact`` produced by a completed (or streaming) task.

| Field | Type | Default |
|---|---|---|
| `artifactId` | `str` | `field(default_factory=new_id)` |
| `parts` | `list[Any]` | `field(default_factory=list)` |
| `name` | `str \| None` | `None` |
| `description` | `str \| None` | `None` |
| `metadata` | `dict[str, Any] \| None` | `None` |
| `kind` | `str` | `'artifact'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | INTERNAL |
| `text` | `@property def text() -> str` |  | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> A2AArtifact` |  | PUBLIC |

### `Task`

Visibility: **PUBLIC** · A2A ``Task`` resource tracked by the task store.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `field(default_factory=new_id)` |
| `contextId` | `str` | `field(default_factory=new_id)` |
| `status` | `TaskStatus \| dict[str, Any] \| str` | `field(default_factory=lambda: TaskStatus(state='submitted'))` |
| `artifacts` | `list[A2AArtifact \| dict[str, Any]]` | `field(default_factory=list)` |
| `history` | `list[Message \| dict[str, Any]]` | `field(default_factory=list)` |
| `metadata` | `dict[str, Any] \| None` | `None` |
| `kind` | `str` | `'task'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | INTERNAL |
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> Task` |  | PUBLIC |

### `AgentSkill`

Visibility: **PUBLIC** · A single capability advertised on an :class:`~encre.a2a.card.AgentCard`.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | ```` |
| `name` | `str` | ```` |
| `description` | `str` | `''` |
| `tags` | `list[str]` | `field(default_factory=list)` |
| `examples` | `list[str] \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> AgentSkill` |  | PUBLIC |

### `AgentCapabilities`

Visibility: **PUBLIC** · A2A ``AgentCapabilities`` advertisement.

| Field | Type | Default |
|---|---|---|
| `streaming` | `bool` | `True` |
| `pushNotifications` | `bool` | `False` |
| `stateTransitionHistory` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> AgentCapabilities` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `new_id` | `def new_id() -> str` | Return a fresh hex identifier. | PUBLIC |
| `utc_now_iso` | `def utc_now_iso() -> str` | Return the current UTC time as an ISO-8601 string. | PUBLIC |
| `extract_text` | `def extract_text(parts: Any) -> str` | Concatenate text from a list of Part objects or Part dicts. | PUBLIC |
| `part_from_dict` | `def part_from_dict(data: dict[str, Any]) -> TextPart \| dict[str, Any]` | Coerce a wire Part dict to :class:`TextPart` (text) or keep rich dicts. | PUBLIC |
| `part_to_dict` | `def part_to_dict(part: Any) -> dict[str, Any]` | Serialise a Part object or dict. | PUBLIC |

## Extended wire models

- `FilePart` (`kind=file`, `file` dict URI/base64 payload)
- `DataPart` (`kind=data`, structured JSON `data`)
- `PushNotificationConfig` (`url`, `id`, optional `token`, `authentication`)
