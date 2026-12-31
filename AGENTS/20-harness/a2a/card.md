# `harness/encre/a2a/card.py`

**Purpose** — A2A ``AgentCard`` model and builder.

| Field | Value |
|---|---|
| Package | `harness.encre.a2a` |
| Size | 182 lines |
| Tag | — |
| `__all__` | AgentCard, create_agent_card |
| Source | [card.py](../../../harness/encre/a2a/card.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AgentCard` | class | `class AgentCard` | Standard A2A Agent Card served at ``/.well-known/agent-card.json``. | PUBLIC |
| `create_agent_card` | function | `def create_agent_card(name: str, description: str='', url: str='', *, version: str='1.0.0', skills: Iterable[AgentSkill \| dict[str, Any]] \| None=None, capabilities: AgentCapabilities \| dict[str, Any] \| None=None, default_input_modes: Iterable[str] \| None=None, default_output_modes: Iterable[str] \| None=None, protocol_version: str=A2A_PROTOCOL_VERSION, preferred_transport: str='JSONRPC') -> AgentCard` | Build an :class:`AgentCard` with sensible A2A defaults. | PUBLIC |

## Classes

### `AgentCard`

Visibility: **PUBLIC** · Standard A2A Agent Card served at ``/.well-known/agent-card.json``.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | ```` |
| `description` | `str` | `''` |
| `url` | `str` | `''` |
| `version` | `str` | `'1.0.0'` |
| `capabilities` | `AgentCapabilities \| dict[str, Any]` | `field(default_factory=AgentCapabilities)` |
| `skills` | `list[AgentSkill \| dict[str, Any]]` | `field(default_factory=list)` |
| `defaultInputModes` | `list[str]` | `field(default_factory=lambda: ['text/plain'])` |
| `defaultOutputModes` | `list[str]` | `field(default_factory=lambda: ['text/plain'])` |
| `protocolVersion` | `str` | `A2A_PROTOCOL_VERSION` |
| `preferredTransport` | `str` | `'JSONRPC'` |
| `provider` | `dict[str, Any] \| None` | `None` |
| `documentationUrl` | `str \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | INTERNAL |
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> AgentCard` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `create_agent_card` | `def create_agent_card(name: str, description: str='', url: str='', *, version: str='1.0.0', skills: Iterable[AgentSkill \| dict[str, Any]] \| None=None, capabilities: AgentCapabilities \| dict[str, Any] \| None=None, default_input_modes: Iterable[str] \| None=None, default_output_modes: Iterable[str] \| None=None, protocol_version: str=A2A_PROTOCOL_VERSION, preferred_transport: str='JSONRPC') -> AgentCard` | Build an :class:`AgentCard` with sensible A2A defaults. | PUBLIC |

## Additional AgentCard fields

`iconUrl`, `securitySchemes`, `security`, `supportsAuthenticatedExtendedCard`, `additionalInterfaces` round-trip through `to_dict`/`from_dict`. `create_agent_card(...)` defaults capabilities to streaming + pushNotifications + stateTransitionHistory and accepts matching keyword arguments.
