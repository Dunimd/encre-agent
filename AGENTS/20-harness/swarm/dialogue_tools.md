# `harness/encre/swarm/dialogue_tools.py`

**Purpose** — Tool factories for the peer dialogue channel.

| Field | Value |
|---|---|
| Package | `harness.encre.swarm` |
| Size | 309 lines |
| `__all__` | — |
| Source | [dialogue_tools.py](../../../harness/encre/swarm/dialogue_tools.py) |

## Exposed / public API

Split out of the host module to keep files under the size budget; the host
module re-exports every name below, so import from there.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `build_peer_tools` | function | `def build_peer_tools(entry: RosterEntry, domain: PeerDialogueDomain) -> list` | Peer-facing tools; the sender identity is the closure-bound roster id.  Args: |
| `receipt_text` | function | `def receipt_text(receipt: dict) -> str` |  |
| `build_orchestrator_tools` | function | `def build_orchestrator_tools(domain: PeerDialogueDomain) -> list` | Moderation tools for the MAIN agent.  They hold no message-reading and no message-sending capability -- moderation only touches lifecycles and channel policy, and the notices it triggers are host-templated facts. |
| `ensure_orchestrator_tools` | function | `def ensure_orchestrator_tools(registry: Any, domain: PeerDialogueDomain) -> list` | Idempotently register the moderation tools on the MAIN agent's registry. |
