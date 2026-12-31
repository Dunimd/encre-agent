# `harness/encre/capabilities/net.py`

**Purpose** — Network seam: the only way the agent reaches the network.

| Field | Value |
|---|---|
| Package | `harness.encre.capabilities` |
| Size | 714 lines |
| Tag | — |
| `__all__` | EgressDenied, Response, check_url, egress_allowed, fetch_bytes, fetch_bytes_sync, fetch_json, fetch_json_sync, fetch_text, fetch_text_sync, listener_allowed, listen, post_bytes_sync, proxy_url, request, request_sync, set_egress_policy, system_proxies, use_egress_policy, use_listen_hosts |
| Source | [net.py](../../../harness/encre/capabilities/net.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EgressDenied` | class | `class EgressDenied` | Raised when a URL or connection target is outside the egress policy. | PUBLIC |
| `Response` | class | `class Response` | A completed HTTP exchange, independent of the client library. | PUBLIC |
| `set_egress_policy` | function | `def set_egress_policy(patterns: Mapping[str, str] \| None=None, default: str='allow') -> None` | Install the process-default egress policy (host startup initialisation only). | PUBLIC |
| `use_egress_policy` | function | `@contextlib.contextmanager def use_egress_policy(patterns: Mapping[str, str] \| None=None, default: str='allow', *, allow_loopback: bool=False) -> Iterator[None]` | Context-local egress policy for the current scope. | PUBLIC |
| `use_listen_hosts` | function | `@contextlib.contextmanager def use_listen_hosts(hosts: Iterable[str] \| Mapping[str, bool] \| None=None) -> Iterator[None]` | Context-local inbound listener allowlist (restored on exit). | PUBLIC |
| `egress_allowed` | function | `def egress_allowed(target: Any, port: int \| None=None) -> bool` | Decide whether outbound traffic to *target* is permitted. | PUBLIC |
| `check_url` | function | `def check_url(url: str) -> str` | Validate *url* and return it unchanged, raising on a deny verdict. | PUBLIC |
| `listener_allowed` | function | `def listener_allowed(host: str) -> bool` | True when an inbound listener may bind *host* (loopback by default). | PUBLIC |
| `set_listen_hosts` | function | `def set_listen_hosts(hosts: Mapping[str, bool] \| None=None) -> None` | Widen the process-default listener allowlist (host startup only). | PUBLIC |
| `proxy_url` | function | `def proxy_url() -> str` | The egress proxy URL every spawned command must inherit. | PUBLIC |
| `system_proxies` | function | `def system_proxies() -> dict[str, str]` | The OS proxy configuration (``HTTP_PROXY`` style), as the host sees it. | PUBLIC |
| `post_bytes_sync` | function | `def post_bytes_sync(url: str, data: bytes, *, headers: Mapping[str, str] \| None=None, timeout: float=10.0) -> tuple[int, bytes]` | Blocking POST for exporters that cannot await (telemetry flush). | PUBLIC |
| `request` | function | `async def request(method: str, url: str, *, headers: Mapping[str, str] \| None=None, content: bytes \| str \| None=None, json_body: Any=None, timeout: float=30.0, max_bytes: int=MAX_BYTES, follow_redirects: bool=True) -> Response` | Perform one HTTP exchange through the egress policy. | PUBLIC |
| `fetch_bytes` | function | `async def fetch_bytes(url: str, **kwargs: Any) -> bytes` | GET *url* and return the body. | PUBLIC |
| `fetch_text` | function | `async def fetch_text(url: str, **kwargs: Any) -> str` | GET *url* and return the body decoded as UTF-8. | PUBLIC |
| `fetch_json` | function | `async def fetch_json(url: str, **kwargs: Any) -> Any` | GET *url* and return the body decoded as JSON. | PUBLIC |
| `request_sync` | function | `def request_sync(method: str, url: str, *, headers: Mapping[str, str] \| None=None, content: bytes \| str \| None=None, timeout: float=30.0, max_bytes: int=MAX_BYTES, follow_redirects: bool=True) -> Response` | Blocking equivalent of :func:`request` for sync product callers. | PUBLIC |
| `fetch_bytes_sync` | function | `def fetch_bytes_sync(url: str, **kwargs: Any) -> bytes` | Blocking GET *url*; returns the body bytes. | PUBLIC |
| `fetch_text_sync` | function | `def fetch_text_sync(url: str, **kwargs: Any) -> str` | Blocking GET *url*; returns the body decoded as UTF-8. | PUBLIC |
| `fetch_json_sync` | function | `def fetch_json_sync(url: str, **kwargs: Any) -> Any` | Blocking GET *url*; returns the body decoded as JSON. | PUBLIC |
| `listen` | function | `async def listen(handler: Callable[[asyncio.StreamReader, asyncio.StreamWriter], Awaitable[None]], host: str='127.0.0.1', port: int=0) -> asyncio.Server` | Start an inbound server, subject to :func:`listener_allowed`. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_GUARD`, `_DEFAULT`, `_DEFAULT_LISTEN_HOSTS`, `_EgressScope`, `_active_scope`, `_active_guard`, `_use_process_egress_policy`, `_LOOPBACK_V4_CIDR`, `_LOOPBACK_V6_CIDR`, `_build_scope`, `_host_from_target`, `_ip_allowed`, `_looks_like_ip`, `_read_capped`, `_read_capped_sync`

`_use_process_egress_policy()` temporarily sets the task-scoped egress `ContextVar` to `None` so trusted host work (guard host boundary) uses process-level network policy; the previous scope is restored on exit.

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger(__name__)` |
| `_GUARD` | `EncreSSRFGuard()` |
| `_PATTERNS` | `{}` |
| `_DEFAULT` | `'allow'` |
| `_LISTEN_ALLOWED` | `frozenset({'127.0.0.1', '::1', 'localhost'})` |
| `_DEFAULT_LISTEN_HOSTS` | `_LISTEN_ALLOWED` |
| `_EGRESS_VAR` | `contextvars.ContextVar('encre_net_egress_policy', default=None)` |
| `_LOOPBACK_V4_CIDR` | `'127.0.0.0/8'` |
| `_LOOPBACK_V6_CIDR` | `'::1/128'` |
| `MAX_BYTES` | `8 * 1024 * 1024` |
| `MAX_REDIRECTS` | `5` |

## Classes

### `EgressDenied` (PermissionError)

Visibility: **PUBLIC** · Raised when a URL or connection target is outside the egress policy.

### `_EgressScope`

Visibility: **INTERNAL** · Context-local egress policy (never mutates process-global state).

| Field | Type | Default |
|---|---|---|
| `patterns` | `tuple[tuple[str, str], ...]` | ```` |
| `default` | `str` | ```` |
| `guard` | `EncreSSRFGuard` | `field(repr=False, compare=False)` |
| `listen_hosts` | `frozenset[str]` | `_DEFAULT_LISTEN_HOSTS` |
| `allow_loopback` | `bool` | `False` |

### `Response`

Visibility: **PUBLIC** · A completed HTTP exchange, independent of the client library.

| Field | Type | Default |
|---|---|---|
| `status` | `int` | ```` |
| `url` | `str` | ```` |
| `headers` | `dict[str, str]` | `field(default_factory=dict)` |
| `body` | `bytes` | `b''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `text` | `@property def text() -> str` | Body decoded as UTF-8 with replacement (best effort). | PUBLIC |
| `json` | `def json() -> Any` | Body decoded as JSON; raises :class:`ValueError` on bad payloads. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `set_egress_policy` | `def set_egress_policy(patterns: Mapping[str, str] \| None=None, default: str='allow') -> None` | Install the process-default egress policy (host startup initialisation only). | PUBLIC |
| `use_egress_policy` | `@contextlib.contextmanager def use_egress_policy(patterns: Mapping[str, str] \| None=None, default: str='allow', *, allow_loopback: bool=False) -> Iterator[None]` | Context-local egress policy for the current scope. | PUBLIC |
| `use_listen_hosts` | `@contextlib.contextmanager def use_listen_hosts(hosts: Iterable[str] \| Mapping[str, bool] \| None=None) -> Iterator[None]` | Context-local inbound listener allowlist (restored on exit). | PUBLIC |
| `egress_allowed` | `def egress_allowed(target: Any, port: int \| None=None) -> bool` | Decide whether outbound traffic to *target* is permitted. | PUBLIC |
| `check_url` | `def check_url(url: str) -> str` | Validate *url* and return it unchanged, raising on a deny verdict. | PUBLIC |
| `listener_allowed` | `def listener_allowed(host: str) -> bool` | True when an inbound listener may bind *host* (loopback by default). | PUBLIC |
| `set_listen_hosts` | `def set_listen_hosts(hosts: Mapping[str, bool] \| None=None) -> None` | Widen the process-default listener allowlist (host startup only). | PUBLIC |
| `proxy_url` | `def proxy_url() -> str` | The egress proxy URL every spawned command must inherit. | PUBLIC |
| `system_proxies` | `def system_proxies() -> dict[str, str]` | The OS proxy configuration (``HTTP_PROXY`` style), as the host sees it. | PUBLIC |
| `post_bytes_sync` | `def post_bytes_sync(url: str, data: bytes, *, headers: Mapping[str, str] \| None=None, timeout: float=10.0) -> tuple[int, bytes]` | Blocking POST for exporters that cannot await (telemetry flush). | PUBLIC |
| `request` | `async def request(method: str, url: str, *, headers: Mapping[str, str] \| None=None, content: bytes \| str \| None=None, json_body: Any=None, timeout: float=30.0, max_bytes: int=MAX_BYTES, follow_redirects: bool=True) -> Response` | Perform one HTTP exchange through the egress policy. | PUBLIC |
| `fetch_bytes` | `async def fetch_bytes(url: str, **kwargs: Any) -> bytes` | GET *url* and return the body. | PUBLIC |
| `fetch_text` | `async def fetch_text(url: str, **kwargs: Any) -> str` | GET *url* and return the body decoded as UTF-8. | PUBLIC |
| `fetch_json` | `async def fetch_json(url: str, **kwargs: Any) -> Any` | GET *url* and return the body decoded as JSON. | PUBLIC |
| `request_sync` | `def request_sync(method: str, url: str, *, headers: Mapping[str, str] \| None=None, content: bytes \| str \| None=None, timeout: float=30.0, max_bytes: int=MAX_BYTES, follow_redirects: bool=True) -> Response` | Blocking equivalent of :func:`request` for sync product callers. | PUBLIC |
| `fetch_bytes_sync` | `def fetch_bytes_sync(url: str, **kwargs: Any) -> bytes` | Blocking GET *url*; returns the body bytes. | PUBLIC |
| `fetch_text_sync` | `def fetch_text_sync(url: str, **kwargs: Any) -> str` | Blocking GET *url*; returns the body decoded as UTF-8. | PUBLIC |
| `fetch_json_sync` | `def fetch_json_sync(url: str, **kwargs: Any) -> Any` | Blocking GET *url*; returns the body decoded as JSON. | PUBLIC |
| `listen` | `async def listen(handler: Callable[[asyncio.StreamReader, asyncio.StreamWriter], Awaitable[None]], host: str='127.0.0.1', port: int=0) -> asyncio.Server` | Start an inbound server, subject to :func:`listener_allowed`. | PUBLIC |
