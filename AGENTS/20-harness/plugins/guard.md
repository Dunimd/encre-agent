# `harness/encre/plugins/guard.py`

**Purpose** — Plugin isolation helpers: call third-party code without letting it kill the app, with one bounded deadline for host-side plugin lifecycle operations.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 175 lines |
| Tag | — |
| `__all__` | — |
| Source | [guard.py](../../../harness/encre/plugins/guard.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `is_fatal` | function | `def is_fatal(exc: BaseException) -> bool` | True when *exc* must propagate instead of being absorbed. | PUBLIC |
| `absorb` | function | `def absorb(fn: Callable[..., Any], *args: Any, default: Any=_MISSING, context: str='plugin', log: Literal['debug', 'warning']='warning', **kwargs: Any) -> Any` | Call ``fn(*args, **kwargs)``; return *default* when it raises. | PUBLIC |
| `absorb_async` | async function | `async def absorb_async(coro: Awaitable[Any], *, timeout: float \| None=None, default: Any=_MISSING, context: str='plugin') -> Any` | Await *coro*; return *default* when it raises or exceeds *timeout*. | PUBLIC |
| `plugin_operation_timeout` | function | `def plugin_operation_timeout() -> float` | Deadline in seconds for one plugin lifecycle operation (default 180s, `ENCRE_PLUGIN_OP_TIMEOUT` positive float override). | PUBLIC |
| `run_plugin_operation` | async function | `async def run_plugin_operation(label: str, operation: Callable[..., Any], *args: Any, timeout: float \| None=None, **kwargs: Any) -> Any` | Run one plugin lifecycle call (sync via thread, async on the loop) under the shared deadline; raises `TimeoutError` on expiry. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_MISSING`, `_default`

## Module constants

| Name | Value |
|---|---|
| `_MISSING` | `object()` |
| `SENTINEL` | `object()` |
| `PLUGIN_OP_TIMEOUT_ENV` | `'ENCRE_PLUGIN_OP_TIMEOUT'` |
| `_DEFAULT_PLUGIN_OP_TIMEOUT_S` | `180.0` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_default` | `def _default(default: Any) -> Any` |  | INTERNAL |
| `is_fatal` | `def is_fatal(exc: BaseException) -> bool` | True when *exc* must propagate instead of being absorbed. | PUBLIC |
| `absorb` | `def absorb(fn: Callable[..., Any], *args: Any, default: Any=_MISSING, context: str='plugin', log: Literal['debug', 'warning']='warning', **kwargs: Any) -> Any` | Call ``fn(*args, **kwargs)``; return *default* when it raises. | PUBLIC |
| `absorb_async` | `async def absorb_async(coro: Awaitable[Any], *, timeout: float \| None=None, default: Any=_MISSING, context: str='plugin') -> Any` | Await *coro*; return *default* when it raises or exceeds *timeout*. | PUBLIC |
| `plugin_operation_timeout` | `def plugin_operation_timeout() -> float` | Return the bounded plugin lifecycle deadline (default 180s, `ENCRE_PLUGIN_OP_TIMEOUT` override). | PUBLIC |
| `run_plugin_operation` | `async def run_plugin_operation(label: str, operation: Callable[..., Any], *args: Any, timeout: float \| None=None, **kwargs: Any) -> Any` | Run one plugin lifecycle call with the shared bounded deadline; raises `TimeoutError` on expiry. | PUBLIC |

## Bounded lifecycle operations (2026-12-31)

`plugin_operation_timeout()` and `run_plugin_operation()` are the single timeout policy used by the plugin registry activation wave, product-layer plugin/skill handlers, hot reload, agent plugin loading, and the manage tool. No layer defines its own duplicate timeout wrapper.
