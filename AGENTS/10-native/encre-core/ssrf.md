# `native/crates/encre-core/src/ssrf.rs`

**Purpose** — SSRF egress guard: the single security authority for outbound
URL validation (scheme allow-list, internal-suffix rules, CIDR blocking of
private/loopback/link-local/multicast addresses, TTL-cached DNS resolution).

| Field | Value |
|---|---|
| Size | 399 lines |
| Source | [ssrf.rs](../../../native/crates/encre-core/src/ssrf.rs) |
| Tests | [tests/ssrf_guard.rs](../../../native/crates/encre-core/tests/ssrf_guard.rs) (external integration test, no test code in the source module) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `BLOCKED_V4` | `pub const BLOCKED_V4: &[&str]` — 10 IPv4 CIDR ranges |
| `BLOCKED_V6` | `pub const BLOCKED_V6: &[&str]` — 7 IPv6 CIDR ranges, every entry in CIDR form (bare addresses are dropped by `parse_v6_cidr`) |
| `BLOCKED_SUFFIXES` | `pub const BLOCKED_SUFFIXES: &[&str]` — `.internal`, `.local`, `.localhost`, `.lan`, `.intranet` |
| `SsrfVerdict` | `pub struct SsrfVerdict { allowed: bool, reason: String, host: String }` |
| `resolve_host` | `pub fn resolve_host(host: &str) -> Vec<IpAddr>` — TTL-cached, IP literals pass through |
| `clear_dns_cache` | `pub fn clear_dns_cache()` |
| `is_blocked_ip` | `pub fn is_blocked_ip(ip: &str, allow_v4: &[String], allow_v6: &[String]) -> bool` |
| `check_url` | `pub fn check_url(url, allow_hosts, allow_suffixes, allow_v4, allow_v6) -> SsrfVerdict` |
| `check_hostname` | `pub fn check_hostname(host, allow_hosts, allow_suffixes, allow_v4, allow_v6) -> SsrfVerdict` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `DNS_CACHE_TTL` | `const DNS_CACHE_TTL: Duration = Duration::from_secs(300)` |
| `CacheEntry` | `struct CacheEntry { at: Instant, addrs: Vec<IpAddr> }` |
| `cache` / `cache_lock` | `OnceLock<Mutex<HashMap<String, CacheEntry>>>` accessors |
| `parse_v4_cidr` / `parse_v6_cidr` | CIDR string parsers (`Option<(u32,u8)>` / `Option<(u128,u8)>`) |
| `v4_in` / `v6_in` | prefix-mask membership tests |
| `v4_table` / `v6_table` | lazily parsed `OnceLock` tables |
| `blocked_v4` / `blocked_v6` / `blocked_addr` | whitelist-first, then blocked-range verdict |
| `split_scheme` / `authority_of` / `host_of` | minimal URL decomposition (no external crate) |
| `check_host` | shared hostname verdict |

## Behaviour notes

* Only `http` and `https` are accepted, so `file://`, `gopher://` and `ftp://`
  cannot smuggle a local read.
* IPv4-mapped IPv6 addresses are unwrapped and checked as IPv4, matching the
  previous Python semantics.
* A hostname that fails to resolve is **denied** (fail closed).
* Allow lists (exact hostnames, suffixes, CIDR networks) can only widen the
  policy for explicitly configured entries; the block tables stay compiled in.
* IPv6 loopback (`::1/128`), unspecified (`::/128`), IPv4-mapped/compatible
  (`::ffff:0:0/96`), 6to4/NAT64 embeddings, ULA and link-local are blocked;
  the regression tests live in `crates/encre-core/tests/ssrf_guard.rs` and
  assert the first and last address of every CIDR entry.
