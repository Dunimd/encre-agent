# `core/encre_agent/host_tools/slash_confirm.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.host_tools` |
| Size | 124 lines |
| Tag | — |
| `__all__` | — |
| Source | [slash_confirm.py](../../../core/encre_agent/host_tools/slash_confirm.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `register` | function | `def register(confirm_id: str, resolver: Any=None) -> 'asyncio.Future[Any]'` | Register a pending confirmation and return the future to await. | PUBLIC |
| `resolve` | function | `async def resolve(session_key: str, confirm_id: str, choice: Any) -> str \| None` | Resolve a pending confirmation with *choice*. | PUBLIC |
| `cancel` | function | `def cancel(confirm_id: str) -> None` | Cancel a pending confirmation without a choice. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger(__name__)` |
| `_waiters` | `{}` |
| `_resolvers` | `{}` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(confirm_id: str, resolver: Any=None) -> 'asyncio.Future[Any]'` | Register a pending confirmation and return the future to await. | PUBLIC |
| `resolve` | `async def resolve(session_key: str, confirm_id: str, choice: Any) -> str \| None` | Resolve a pending confirmation with *choice*. | PUBLIC |
| `cancel` | `def cancel(confirm_id: str) -> None` | Cancel a pending confirmation without a choice. | PUBLIC |
