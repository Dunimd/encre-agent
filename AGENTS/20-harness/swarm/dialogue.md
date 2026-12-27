# `harness/encre/swarm/dialogue.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.swarm` |
| Size | 730 lines |
| Tag | — |
| `__all__` | DomainKey, PeerDialogueDirectory, PeerDialogueDomain, PeerMessage, RosterEntry, SystemNotice, ORCHESTRATOR_TOOL_NAMES, PEER_TOOL_NAMES, build_orchestrator_tools, build_peer_tools, content_guard, ensure_orchestrator_tools, get_directory, receipt_text, render_notice_block, render_peer_message |
| Source | [dialogue.py](../../../harness/encre/swarm/dialogue.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DomainKey` | class | `class DomainKey` | Mandatory isolation boundary: one workspace + one session. | EXPOSED |
| `PeerMessage` | class | `class PeerMessage` | One peer-to-peer message, host-stamped and host-delivered. | EXPOSED |
| `SystemNotice` | class | `class SystemNotice` | Host-templated administrative fact (never orchestrator free text). | EXPOSED |
| `render_peer_message` | function | `def render_peer_message(msg: PeerMessage) -> str` | Frame one peer message as quoted data for the receiver's prompt. | EXPOSED |
| `render_notice_block` | function | `def render_notice_block(notices: list) -> str` | Render queued notices as the system-prompt tail block (facts only). | EXPOSED |
| `RosterEntry` | class | `class RosterEntry` | One live sub-agent inside a domain. | EXPOSED |
| `PeerDialogueDomain` | class | `class PeerDialogueDomain` | The (workspace, session) collaboration domain. | EXPOSED |
| `content_guard` | function | `def content_guard(content: str) -> tuple` | Sanitise and flag message bodies. | EXPOSED |
| `PeerDialogueDirectory` | class | `class PeerDialogueDirectory` | Process-wide registry of domains, keyed by the mandatory DomainKey. | EXPOSED |
| `get_directory` | function | `def get_directory() -> PeerDialogueDirectory` |  | EXPOSED |
| `build_peer_tools` | function | `def build_peer_tools(entry: RosterEntry, domain: PeerDialogueDomain) -> list` | Peer-facing tools; the sender identity is the closure-bound roster id. | EXPOSED |
| `receipt_text` | function | `def receipt_text(receipt: dict) -> str` |  | EXPOSED |
| `build_orchestrator_tools` | function | `def build_orchestrator_tools(domain: PeerDialogueDomain) -> list` | Moderation tools for the MAIN agent. They hold no message-reading and | EXPOSED |
| `ensure_orchestrator_tools` | function | `def ensure_orchestrator_tools(registry: Any, domain: PeerDialogueDomain) -> list` | Idempotently register the moderation tools on the MAIN agent's registry. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_sanitize_fact_field`, `_DIRECTORY`

## Module constants

| Name | Value |
|---|---|
| `_DIRECTORY` | `None` |

## Classes

### `DomainKey`

Visibility: **EXPOSED** · Mandatory isolation boundary: one workspace + one session.

| Field | Type | Default |
|---|---|---|
| `workspace` | `str` | `` |
| `session_id` | `str` | `` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__str__` | `def __str__() -> str` |  | PUBLIC |

### `PeerMessage`

Visibility: **EXPOSED** · One peer-to-peer message, host-stamped and host-delivered.

| Field | Type | Default |
|---|---|---|
| `seq` | `int` | `` |
| `from_id` | `str` | `` |
| `from_name` | `str` | `` |
| `to` | `str` | `` |
| `kind` | `str` | `` |
| `content` | `str` | `` |
| `flagged` | `bool` | `False` |
| `group` | `str` | `''` |
| `ts` | `float` | `field(default_factory=time.time)` |

### `SystemNotice`

Visibility: **EXPOSED** · Host-templated administrative fact (never orchestrator free text).

| Field | Type | Default |
|---|---|---|
| `kind` | `str` | `` |
| `facts` | `dict` | `field(default_factory=dict)` |
| `ts` | `float` | `field(default_factory=time.time)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `render` | `def render() -> str` |  | PUBLIC |

### `RosterEntry`

Visibility: **EXPOSED** · One live sub-agent inside a domain.

| Field | Type | Default |
|---|---|---|
| `agent_id` | `str` | `` |
| `display_name` | `str` | `` |
| `prompt_snippet` | `str` | `''` |
| `loop_ref` | `Any` | `None` |
| `alive` | `bool` | `True` |
| `terminated` | `bool` | `False` |
| `muted` | `set` | `field(default_factory=set)` |
| `pending` | `deque` | `field(default_factory=lambda: deque(maxlen=PENDING_QUEUE_CAP))` |
| `notices` | `list` | `field(default_factory=list)` |
| `sent_count` | `int` | `0` |
| `received_count` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `queue_message` | `def queue_message(msg: PeerMessage) -> None` | Enqueue (physical eviction past the cap, never a policy refusal). | PUBLIC |
| `queue_notice` | `def queue_notice(notice: SystemNotice) -> None` |  | PUBLIC |
| `is_muted` | `def is_muted(sender_id: str, group: str='') -> bool` |  | PUBLIC |

### `PeerDialogueDomain`

Visibility: **EXPOSED** · The (workspace, session) collaboration domain.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(key: DomainKey, bus: Any=None) -> None` |  | PUBLIC |
| `_publish` | `def _publish(kind: str, payload: dict) -> None` |  | INTERNAL |
| `register_agent` | `def register_agent(agent_id: str, display_name: str='', prompt_snippet: str='', loop_ref: Any=None) -> RosterEntry` |  | PUBLIC |
| `resolve` | `def resolve(handle: str)` | Resolve an agent handle within THIS domain only. | PUBLIC |
| `roster_status` | `def roster_status() -> list` |  | PUBLIC |
| `alive_agents` | `def alive_agents() -> list` |  | PUBLIC |
| `_stamp` | `def _stamp() -> int` |  | INTERNAL |
| `send_direct` | `def send_direct(from_id: str, to: str, kind: str, content: str) -> dict` | Send 1:1. Returns a receipt dict (never raises for policy). | PUBLIC |
| `send_group` | `def send_group(from_id: str, group: str, kind: str, content: str) -> dict` |  | PUBLIC |
| `create_group` | `def create_group(creator_id: str, name: str, members: list) -> dict` |  | PUBLIC |
| `leave_group` | `def leave_group(agent_id: str, group: str) -> dict` |  | PUBLIC |
| `dissolve_group` | `def dissolve_group(group: str) -> dict` |  | PUBLIC |
| `group_status` | `def group_status() -> dict` |  | PUBLIC |
| `mute_peer` | `def mute_peer(agent_id: str, target: str) -> dict` |  | PUBLIC |
| `drain_inbox` | `def drain_inbox(agent_id: str) -> tuple` | Pop the inbox, splitting injectable vs muted-archived traffic. | PUBLIC |
| `take_notices` | `def take_notices(agent_id: str) -> list` | Return and clear queued system-notice lines for one agent. | PUBLIC |
| `terminate_agent` | `def terminate_agent(target: str) -> dict` | Force-terminate a sub-agent. No reason is required or recorded. | PUBLIC |
| `finish_agent` | `def finish_agent(agent_id: str, reason: str='normal') -> None` | Lifecycle close. 'normal' is silent; 'terminated' was already | PUBLIC |
| `forbid_pair` | `def forbid_pair(a: str, b: str) -> dict` |  | PUBLIC |
| `suspend_channel` | `def suspend_channel() -> dict` |  | PUBLIC |
| `status_snapshot` | `def status_snapshot() -> dict` |  | PUBLIC |

### `PeerDialogueDirectory`

Visibility: **EXPOSED** · Process-wide registry of domains, keyed by the mandatory DomainKey.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `get_domain` | `def get_domain(workspace: str, session_id: str, bus: Any=None) -> 'PeerDialogueDomain'` |  | PUBLIC |
| `drop_domain` | `def drop_domain(workspace: str, session_id: str) -> None` |  | PUBLIC |
| `prune` | `def prune() -> int` | Drop domains whose roster holds no live agent. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `render_peer_message` | `def render_peer_message(msg: PeerMessage) -> str` | Frame one peer message as quoted data for the receiver's prompt. | EXPOSED |
| `render_notice_block` | `def render_notice_block(notices: list) -> str` | Render queued notices as the system-prompt tail block (facts only). | EXPOSED |
| `content_guard` | `def content_guard(content: str) -> tuple` | Sanitise and flag message bodies. | EXPOSED |
| `get_directory` | `def get_directory() -> PeerDialogueDirectory` |  | EXPOSED |
| `build_peer_tools` | `def build_peer_tools(entry: RosterEntry, domain: PeerDialogueDomain) -> list` | Peer-facing tools; the sender identity is the closure-bound roster id. | EXPOSED |
| `receipt_text` | `def receipt_text(receipt: dict) -> str` |  | EXPOSED |
| `build_orchestrator_tools` | `def build_orchestrator_tools(domain: PeerDialogueDomain) -> list` | Moderation tools for the MAIN agent. They hold no message-reading and | EXPOSED |
| `ensure_orchestrator_tools` | `def ensure_orchestrator_tools(registry: Any, domain: PeerDialogueDomain) -> list` | Idempotently register the moderation tools on the MAIN agent's registry. | EXPOSED |
