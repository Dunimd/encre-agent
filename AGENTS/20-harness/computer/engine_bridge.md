# `harness/encre/computer/engine_bridge.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.computer` |
| Size | 361 lines |
| Tag | — |
| `__all__` | DEFAULT_REQUEST_TIMEOUT_S, EngineRequester |
| Source | [engine_bridge.py](../../../harness/encre/computer/engine_bridge.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EngineRequester` | class | `class EngineRequester` | Awaits the user's choice on an engine install prompt. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_Pending`

## Module constants

| Name | Value |
|---|---|
| `DEFAULT_REQUEST_TIMEOUT_S` | `300.0` |

## Classes

### `_Pending`

Visibility: **INTERNAL** · Internal record for one outstanding engine-install request.

| Field | Type | Default |
|---|---|---|
| `request_id` | `str` | `` |
| `engine` | `str` | `` |
| `title` | `str` | `` |
| `body` | `str` | `` |
| `hint` | `str` | `` |
| `options` | `list[dict[str, Any]]` | `` |
| `future` | `asyncio.Future` | `` |
| `created_at` | `float` | `` |
| `on_progress` | `Any \| None` | `None` |
| `title_code` | `str` | `''` |
| `title_args` | `dict[str, str]` | `field(default_factory=dict)` |
| `body_code` | `str` | `''` |
| `body_args` | `dict[str, str]` | `field(default_factory=dict)` |
| `hint_code` | `str` | `''` |
| `hint_args` | `dict[str, str]` | `field(default_factory=dict)` |

### `EngineRequester`

Visibility: **EXPOSED** · Awaits the user's choice on an engine install prompt.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(*, timeout_s: float=DEFAULT_REQUEST_TIMEOUT_S, on_request: Any \| None=None, on_progress: Any \| None=None, emit: Any \| None=None) -> None` | Configure timeout and the request/progress/emit hook callbacks. | PUBLIC |
| `set_emit` | `def set_emit(emit: Any \| None) -> None` | Install (or replace) the immediate-emit hook. | PUBLIC |
| `__call__` | `async def __call__(*, engine: str, title: str, body: str, hint: str='', options: list[dict[str, Any]] \| None=None, on_progress: Any \| None=None, title_code: str='', title_args: dict[str, str] \| None=None, body_code: str='', body_args: dict[str, str] \| None=None, hint_code: str='', hint_args: dict[str, str] \| None=None) -> str` | Make ``EngineRequester`` itself an async callable so it can | PUBLIC |
| `pending` | `@property def pending() -> dict[str, _Pending]` | Return the mapping of request_id -> outstanding pending request. | PUBLIC |
| `request_install` | `async def request_install(*, engine: str, title: str, body: str, hint: str='', options: list[dict[str, Any]] \| None=None, on_progress: Any \| None=None, title_code: str='', title_args: dict[str, str] \| None=None, body_code: str='', body_args: dict[str, str] \| None=None, hint_code: str='', hint_args: dict[str, str] \| None=None) -> str` | Block until the user (or timeout) picks an option. | PUBLIC |
| `resolve` | `def resolve(request_id: str, choice: str) -> bool` | Resolve a pending request. Returns True if a request was | PUBLIC |
| `cancel_all` | `def cancel_all(reason: str='cancelled') -> int` | Cancel every pending request (used on agent shutdown). | PUBLIC |
| `close` | `def close() -> None` | Mark the requester closed and cancel all pending requests. | PUBLIC |
| `make_event` | `def make_event(request_id: str) -> EngineInstallRequest \| None` | Build an :class:`EngineInstallRequest` event for a pending request. | PUBLIC |
| `drain` | `async def drain() -> AsyncIterator[EngineInstallRequest]` | Yield :class:`EngineInstallRequest` events for every | PUBLIC |
| `progress` | `def progress(request_id: str, *, pct: float, message: str, sub_message: str='', indeterminate: bool=False, status: str='running') -> EngineInstallProgress \| None` | Build an :class:`EngineInstallProgress` event for a | PUBLIC |
