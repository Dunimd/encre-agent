# `core/encre_agent/host_tools/approval.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.host_tools` |
| Size | 203 lines |
| Tag | — |
| `__all__` | — |
| Source | [approval.py](../../../core/encre_agent/host_tools/approval.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `set_current_session_key` | function | `def set_current_session_key(session_key: str) -> contextvars.Token` | Bind *session_key* as the current approval session. | PUBLIC |
| `reset_current_session_key` | function | `def reset_current_session_key(token: contextvars.Token) -> None` | Restore the approval session key to its previous value. | PUBLIC |
| `get_current_session_key` | function | `def get_current_session_key() -> str \| None` | Return the approval session key bound to the current context. | PUBLIC |
| `register_gateway_notify` | function | `def register_gateway_notify(session_key: str, callback: Any=None, **_: Any) -> None` | Register a pending approval for *session_key*. | PUBLIC |
| `unregister_gateway_notify` | function | `def unregister_gateway_notify(session_key: str, **_: Any) -> None` | Drop any pending approval state for *session_key* (idempotent). | PUBLIC |
| `resolve_gateway_approval` | function | `def resolve_gateway_approval(session_key: str, choice: Any, resolve_all: bool=False, **_: Any) -> bool` | Resolve the pending approval for *session_key* with *choice*. | PUBLIC |
| `wait_for_gateway_approval` | function | `def wait_for_gateway_approval(session_key: str, timeout: float \| None=None) -> Any` | Block until a decision arrives for *session_key* or *timeout* elapses. | PUBLIC |
| `has_blocking_approval` | function | `def has_blocking_approval(session_key: str \| None=None, **_: Any) -> bool` | Return ``True`` if an approval is still pending for the session. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger(__name__)` |
| `_notify_callbacks` | `{}` |
| `_pending_events` | `{}` |
| `_resolutions` | `{}` |
| `_registry_lock` | `threading.Lock()` |
| `_current_session_key` | `contextvars.ContextVar('encre_current_session_key', default=None)` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `set_current_session_key` | `def set_current_session_key(session_key: str) -> contextvars.Token` | Bind *session_key* as the current approval session. | PUBLIC |
| `reset_current_session_key` | `def reset_current_session_key(token: contextvars.Token) -> None` | Restore the approval session key to its previous value. | PUBLIC |
| `get_current_session_key` | `def get_current_session_key() -> str \| None` | Return the approval session key bound to the current context. | PUBLIC |
| `register_gateway_notify` | `def register_gateway_notify(session_key: str, callback: Any=None, **_: Any) -> None` | Register a pending approval for *session_key*. | PUBLIC |
| `unregister_gateway_notify` | `def unregister_gateway_notify(session_key: str, **_: Any) -> None` | Drop any pending approval state for *session_key* (idempotent). | PUBLIC |
| `resolve_gateway_approval` | `def resolve_gateway_approval(session_key: str, choice: Any, resolve_all: bool=False, **_: Any) -> bool` | Resolve the pending approval for *session_key* with *choice*. | PUBLIC |
| `wait_for_gateway_approval` | `def wait_for_gateway_approval(session_key: str, timeout: float \| None=None) -> Any` | Block until a decision arrives for *session_key* or *timeout* elapses. | PUBLIC |
| `has_blocking_approval` | `def has_blocking_approval(session_key: str \| None=None, **_: Any) -> bool` | Return ``True`` if an approval is still pending for the session. | PUBLIC |
