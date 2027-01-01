# `core/encre_agent/host_tools/approval.py`

**Purpose** — Gateway approval routing backed by the live agent loop.

| Field | Value |
|---|---|
| Package | `core.encre_agent.host_tools` |
| Size | 127 lines |
| Tag | — |
| `__all__` | — |
| Source | [approval.py](../../../core/encre_agent/host_tools/approval.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `resolve_gateway_approval` | function | `def resolve_gateway_approval(session_key: str, choice: Any, resolve_all: bool=False, **_: Any) -> bool` | Resolve the pending permission request on the live loop for *session_key*. | PUBLIC |
| `has_blocking_approval` | function | `def has_blocking_approval(session_key: str \| None=None, **_: Any) -> bool` | Return whether the live session for *session_key* awaits a decision. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger(__name__)` |
| `_DENY_CHOICES` | `frozenset({'deny', 'reject', 'no', 'false', 'cancel'})` |
| `_REMEMBER_CHOICES` | `frozenset({'session', 'always', 'remember'})` |
| `_ALLOW_CHOICES` | `frozenset({'once', 'allow', 'yes', 'true', 'approve'})` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_live_loop_for_session_key` | `def _live_loop_for_session_key(session_key: str) -> Any \| None` | Return the live agent loop bound to *session_key*, if any. | INTERNAL |
| `resolve_gateway_approval` | `def resolve_gateway_approval(session_key: str, choice: Any, resolve_all: bool=False, **_: Any) -> bool` | Resolve the pending permission request for *session_key*. | PUBLIC |
| `has_blocking_approval` | `def has_blocking_approval(session_key: str \| None=None, **_: Any) -> bool` | Return whether the live session for *session_key* awaits a decision. | PUBLIC |
