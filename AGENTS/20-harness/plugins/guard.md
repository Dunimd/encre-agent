# `harness/encre/plugins/guard.py`

**Purpose** — Plugin isolation helpers: call third-party code without letting it kill the app.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 117 lines |
| Tag | — |
| `__all__` | — |
| Source | [guard.py](../../../harness/encre/plugins/guard.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `is_fatal` | function | `def is_fatal(exc: BaseException) -> bool` | True when *exc* must propagate instead of being absorbed. | PUBLIC |
| `absorb` | function | `def absorb(fn: Callable[..., Any], *args: Any, default: Any=_MISSING, context: str='plugin', log: Literal['debug', 'warning']='warning', **kwargs: Any) -> Any` | Call ``fn(*args, **kwargs)``; return *default* when it raises. | PUBLIC |
| `absorb_async` | async function | `async def absorb_async(coro: Awaitable[Any], *, timeout: float \| None=None, default: Any=_MISSING, context: str='plugin') -> Any` | Await *coro*; return *default* when it raises or exceeds *timeout*. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_MISSING`, `_default`

## Module constants

| Name | Value |
|---|---|
| `_MISSING` | `object()` |
| `SENTINEL` | `object()` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_default` | `def _default(default: Any) -> Any` |  | INTERNAL |
| `is_fatal` | `def is_fatal(exc: BaseException) -> bool` | True when *exc* must propagate instead of being absorbed. | PUBLIC |
| `absorb` | `def absorb(fn: Callable[..., Any], *args: Any, default: Any=_MISSING, context: str='plugin', log: Literal['debug', 'warning']='warning', **kwargs: Any) -> Any` | Call ``fn(*args, **kwargs)``; return *default* when it raises. | PUBLIC |
| `absorb_async` | `async def absorb_async(coro: Awaitable[Any], *, timeout: float \| None=None, default: Any=_MISSING, context: str='plugin') -> Any` | Await *coro*; return *default* when it raises or exceeds *timeout*. | PUBLIC |
