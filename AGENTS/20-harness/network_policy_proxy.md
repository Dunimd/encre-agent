# `harness/encre/network_policy_proxy.py`

**Purpose** — Process-local, domain-policy-enforcing HTTP/HTTPS proxy (Codex network-proxy equivalent). Routes every proxy-aware HTTP client (httpx / requests / urllib / curl / gateway adapters) through one loopback proxy that applies the same domain table as the permission layer.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| `__all__` | PolicyProxy, get_policy_proxy |
| Source | [network_policy_proxy.py](../../harness/encre/network_policy_proxy.py) |

## Exposed / public API

| Symbol | Kind | Signature | Summary | Visibility |
|---|---|---|---|---|
| `PolicyProxy` | class | `PolicyProxy()` | Loopback HTTP proxy with CONNECT/absolute-URL handling; deny wins, unmatched hosts are allowed (no global default policy). | PUBLIC |
| `PolicyProxy.set_policy` | method | `set_policy(patterns: dict[str, Any] \| None, default: str = "allow") -> None` | Replace the domain rule table in place (no restart) through `encre.ssrf.normalize_domain_policy`. Glob patterns: `*.example.com` (apex + subdomains), exact host, `*`. | PUBLIC |
| `PolicyProxy.check` | method | `check(host: str) -> tuple[bool, str]` | Evaluate one host. | PUBLIC |
| `PolicyProxy.start` / `stop` | methods | `start(host="127.0.0.1", port=0) -> str` / `stop() -> None` | Start/stop the daemon proxy; returns its base URL. | PUBLIC |
| `get_policy_proxy` | function | `def get_policy_proxy() -> PolicyProxy` | Process-wide lazy singleton. | PUBLIC |

## Integration

`proxy_env.apply_network_proxy` mode `policy` starts this proxy and mirrors its URL into `HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY` (loopback in `NO_PROXY`). The Settings `configure` handler re-applies it when any `network_proxy_*` **or** `fetch_domain_policy` key changes, borrowing the domain table from the live `EncreConfig` so there is exactly one domain-decision source. Raw TCP/UDP sockets that ignore proxy environment variables are out of scope — OS-level sandbox network isolation (`encre-core/src/sandbox.rs`) covers those.

Plain HTTP forwarding uses `http.client` directly against the authorized upstream (never process proxy environment, so policy mode cannot loop back into itself), accepts only `http`/`https` absolute URLs, forwards upstream status codes and redirects verbatim instead of following them internally, strips hop-by-hop headers, and supports bracketed IPv6 CONNECT authorities with explicit port validation.

## `_ProxyHandler` members

| Member | Signature | Purpose |
|---|---|---|
| `log_message` | `def log_message(self, fmt: str, *args: Any) -> None` | — |
| `do_CONNECT` | `def do_CONNECT(self) -> None` | HTTPS tunnel: authorize the host, then relay raw bytes both ways. |

## `PolicyProxy` members

| Member | Signature | Purpose |
|---|---|---|
| `set_policy` | `def set_policy(patterns: dict[str, str] \| None, default: str='allow') -> None` | — |
| `check` | `def check(host: str) -> tuple[bool, str]` | — |
| `start` | `def start(host: str='127.0.0.1', port: int=0) -> str` | Start the loopback proxy and return its base URL. |
| `url` | `@property def url() -> str` | — |
