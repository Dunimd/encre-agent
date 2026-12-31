# `harness/encre/ssrf.py`

**Purpose** — Thin wrapper over Encre Agent Core's Rust SSRF engine
(`native/crates/encre-core/src/ssrf.rs`): URL parsing, DNS resolution with a
TTL cache, CIDR matching and internal-suffix rules all run in `_native`.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 291 lines |
| Tag | NATIVE DELEGATE |
| `__all__` | EncreSSRFGuard, ssrf_redirect_guard |
| Source | [ssrf.py](../../harness/encre/ssrf.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreSSRFGuard` | class | `class EncreSSRFGuard` | Validates URLs against SSRF by blocking private and non-routable IPs. | PUBLIC |
| `ssrf_redirect_guard` | function | `def ssrf_redirect_guard(url: str) -> str` | Return *url* when it passes SSRF validation, else ``""``. | PUBLIC |

## Classes

### `EncreSSRFGuard`

Visibility: **PUBLIC** · Validates URLs against SSRF by blocking private and non-routable IPs.

`BLOCKED_V4` / `BLOCKED_V6` / `BLOCKED_SUFFIXES` are read back from
`_native.ssrf_blocked_ranges()` at import, so they mirror the compiled tables
instead of restating them.

| Field | Type | Default |
|---|---|---|
| `BLOCKED_V4` | `ClassVar[list[str]]` | `['10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16', '100.64.0.0/…` |
| `BLOCKED_V6` | `ClassVar[list[str]]` | `['fc00::/7', 'fe80::/10', '::1', '::ffff:0:0/96', '2001:db8::/32', 'ff00::/8']` |
| `WHITELIST_V4` | `ClassVar[list[str]]` | `[]` |
| `WHITELIST_V6` | `ClassVar[list[str]]` | `[]` |
| `BLOCKED_SUFFIXES` | `ClassVar[tuple[str, ...]]` | `('.internal', '.local', '.localhost', '.lan', '.intranet')` |
| `ALLOWED_HOSTNAMES` | `ClassVar[frozenset[str]]` | `frozenset()` |
| `ALLOWED_SUFFIXES` | `ClassVar[tuple[str, ...]]` | `()` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` | Bind the instance-level whitelists handed to the Rust engine. | PUBLIC |
| `_allow_lists` | `def _allow_lists() -> tuple[list[str], list[str], list[str], list[str]]` | The four allow lists the engine expects, in call order. | INTERNAL |
| `_resolve_hostname` | `def _resolve_hostname(hostname: str) -> list[ipaddress.IPv4Address \| ipaddress.IPv6Address]` | Resolve via `_native.ssrf_resolve_hostname` (engine TTL cache). | INTERNAL |
| `is_blocked_hostname` | `def is_blocked_hostname(hostname: str) -> bool` | Delegates to `_native.ssrf_check_host`. | PUBLIC |
| `is_blocked_address` | `def is_blocked_address(addr: ipaddress.IPv4Address \| ipaddress.IPv6Address) -> bool` | Delegates to `_native.ssrf_is_blocked_ip`. | PUBLIC |
| `validate_url` | `def validate_url(url_str: str) -> bool` | Delegates to `_native.ssrf_check_url`. | PUBLIC |
| `extract_safe_hostname` | `def extract_safe_hostname(url_str: str) -> str \| None` | Same native verdict, returns the normalised host. | PUBLIC |
| `clear_dns_cache` | `def clear_dns_cache() -> None` | Delegates to `_native.ssrf_clear_dns_cache`. | PUBLIC |
| `set_domain_policy` | `def set_domain_policy(patterns: dict[str, str], default: str='allow') -> None` | Install the domain-level fetch policy (Codex-style network rules). | PUBLIC |
| `check_domain` | `def check_domain(url_str: str) -> tuple[bool, str]` | Evaluate the domain-level fetch policy for one URL. | PUBLIC |

Removed: `_is_blocked_v4`, `_is_blocked_v6`, the parsed `ipaddress` network
lists and the Python DNS cache — all superseded by the Rust engine.
