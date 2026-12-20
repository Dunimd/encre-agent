//! Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
//!
//! This file is part of Encre Agent.
//! The Encre Agent project belongs to the Dunimd Team.
//!
//! Licensed under the Apache License, Version 2.0 (the "License");
//! You may not use this file except in compliance with the License.
//! You may obtain a copy of the License at
//!
//!     http://www.apache.org/licenses/LICENSE-2.0
//!
//! Unless required by applicable law or agreed to in writing, software
//! distributed under the License is distributed on an "AS IS" BASIS,
//! WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
//! See the License for the specific language governing permissions and
//! limitations under the License.
//!
//! DISCLAIMER: Users must comply with applicable AI regulations.
//! Non-compliance may result in service termination or legal liability.

//! Server-Side Request Forgery egress guard — the single security authority
//! for outbound URL validation.
//!
//! Every URL a tool wants to fetch (web search, image download, document
//! parsing, gateway link previews) is screened here: the scheme must be
//! HTTP(S), the hostname must not denote an internal service, and the
//! resolved addresses must all be public.  Only HTTP(S) is accepted so
//! ``file://``, ``gopher://`` and ``ftp://`` cannot smuggle a local read.
//!
//! DNS resolution happens inside this module with a short TTL cache so a
//! hostname that later starts resolving to ``127.0.0.1`` is still caught,
//! and a resolution failure is treated as unsafe (fail closed) instead of
//! waving the request through.  Operators may widen the policy through the
//! allow lists (exact hostnames, hostname suffixes and explicit CIDR
//! networks) without weakening the defaults, which remain compiled in.

use std::collections::HashMap;
use std::net::{IpAddr, Ipv4Addr, Ipv6Addr, ToSocketAddrs};
use std::sync::{Mutex, MutexGuard, OnceLock};
use std::time::{Duration, Instant};

/// IPv4 ranges that are never reachable as a public destination.
pub const BLOCKED_V4: &[&str] = &[
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "169.254.0.0/16",
    "100.64.0.0/10",
    "0.0.0.0/8",
    "224.0.0.0/4",
    "240.0.0.0/4",
    "198.18.0.0/15",
    "127.0.0.0/8",
];

/// IPv6 ranges that are never reachable as a public destination.
///
/// Every entry MUST be written in CIDR form: ``parse_v6_cidr`` splits on
/// ``/`` and a bare address (``"::1"``) is silently dropped from the table,
/// which previously let the IPv6 loopback and unspecified addresses through.
pub const BLOCKED_V6: &[&str] = &[
    "fc00::/7",
    "fe80::/10",
    "::1/128",
    "::/128",
    "::ffff:0:0/96",
    "2001:db8::/32",
    "ff00::/8",
];

/// Hostname suffixes that denote internal or link-local names.
pub const BLOCKED_SUFFIXES: &[&str] = &[".internal", ".local", ".localhost", ".lan", ".intranet"];

/// How long a resolved hostname is trusted before it is looked up again.
const DNS_CACHE_TTL: Duration = Duration::from_secs(300);

/// Verdict returned for a URL or hostname check.
pub struct SsrfVerdict {
    /// Whether the destination may be fetched.
    pub allowed: bool,
    /// Human-readable refusal reason (empty when allowed).
    pub reason: String,
    /// Normalised host the verdict applies to (empty for malformed input).
    pub host: String,
}

impl SsrfVerdict {
    fn allow(host: impl Into<String>) -> Self {
        Self {
            allowed: true,
            reason: String::new(),
            host: host.into(),
        }
    }

    fn deny(host: impl Into<String>, reason: impl Into<String>) -> Self {
        Self {
            allowed: false,
            reason: reason.into(),
            host: host.into(),
        }
    }
}

#[derive(Clone)]
struct CacheEntry {
    at: Instant,
    addrs: Vec<IpAddr>,
}

fn cache() -> &'static Mutex<HashMap<String, CacheEntry>> {
    static CACHE: OnceLock<Mutex<HashMap<String, CacheEntry>>> = OnceLock::new();
    CACHE.get_or_init(|| Mutex::new(HashMap::new()))
}

fn cache_lock() -> MutexGuard<'static, HashMap<String, CacheEntry>> {
    cache().lock().unwrap_or_else(|poisoned| poisoned.into_inner())
}

/// Parse an IPv4 CIDR (or a bare address, treated as ``/32``).
///
/// A bare address is accepted deliberately: silently dropping it once hid
/// ``"::1"`` from the blocklist, so an unparseable entry must never again
/// widen the allow surface without anyone noticing.
fn parse_v4_cidr(spec: &str) -> Option<(u32, u8)> {
    let spec = spec.trim();
    let (net, len) = match spec.split_once('/') {
        Some((net, len)) => (net, len.trim().parse::<u8>().ok()?),
        None => (spec, 32u8),
    };
    if len > 32 {
        return None;
    }
    let net: Ipv4Addr = net.trim().parse().ok()?;
    Some((u32::from(net), len))
}

/// Parse an IPv6 CIDR (or a bare address, treated as ``/128``).
fn parse_v6_cidr(spec: &str) -> Option<(u128, u8)> {
    let spec = spec.trim();
    let (net, len) = match spec.split_once('/') {
        Some((net, len)) => (net, len.trim().parse::<u8>().ok()?),
        None => (spec, 128u8),
    };
    if len > 128 {
        return None;
    }
    let net: Ipv6Addr = net.trim().parse().ok()?;
    Some((u128::from(net), len))
}

fn v4_in(net: u32, len: u8, addr: u32) -> bool {
    if len == 0 {
        return true;
    }
    let mask = u32::MAX << (32 - u32::from(len));
    (net & mask) == (addr & mask)
}

fn v6_in(net: u128, len: u8, addr: u128) -> bool {
    if len == 0 {
        return true;
    }
    let mask = u128::MAX << (128 - u32::from(len));
    (net & mask) == (addr & mask)
}

fn v4_table() -> &'static [(u32, u8)] {
    static TABLE: OnceLock<Vec<(u32, u8)>> = OnceLock::new();
    TABLE.get_or_init(|| BLOCKED_V4.iter().filter_map(|s| parse_v4_cidr(s)).collect())
}

fn v6_table() -> &'static [(u128, u8)] {
    static TABLE: OnceLock<Vec<(u128, u8)>> = OnceLock::new();
    TABLE.get_or_init(|| BLOCKED_V6.iter().filter_map(|s| parse_v6_cidr(s)).collect())
}

fn blocked_v4(addr: Ipv4Addr, allow: &[String]) -> bool {
    let raw = u32::from(addr);
    if allow
        .iter()
        .filter_map(|s| parse_v4_cidr(s))
        .any(|(net, len)| v4_in(net, len, raw))
    {
        return false;
    }
    v4_table().iter().any(|&(net, len)| v4_in(net, len, raw))
}

fn blocked_v6(addr: Ipv6Addr, allow: &[String]) -> bool {
    let raw = u128::from(addr);
    if allow
        .iter()
        .filter_map(|s| parse_v6_cidr(s))
        .any(|(net, len)| v6_in(net, len, raw))
    {
        return false;
    }
    v6_table().iter().any(|&(net, len)| v6_in(net, len, raw))
}

/// Extract the IPv4 address an IPv6 address embeds, if any.
///
/// Covers the three encodings that can tunnel to an internal v4 destination:
/// v4-mapped (``::ffff:a.b.c.d``), IPv4-compatible (``::a.b.c.d``) and 6to4
/// (``2002:aabb:ccdd::``), plus NAT64 (``64:ff9b::/96``).
fn embedded_v4(v6: &Ipv6Addr) -> Option<Ipv4Addr> {
    if let Some(v4) = v6.to_ipv4_mapped() {
        return Some(v4);
    }
    let o = v6.octets();
    if o[..12] == [0u8; 12] {
        return Some(Ipv4Addr::new(o[12], o[13], o[14], o[15]));
    }
    if o[0] == 0x20 && o[1] == 0x02 {
        return Some(Ipv4Addr::new(o[2], o[3], o[4], o[5]));
    }
    if o[..12] == [0x00, 0x64, 0xff, 0x9b, 0, 0, 0, 0, 0, 0, 0, 0] {
        return Some(Ipv4Addr::new(o[12], o[13], o[14], o[15]));
    }
    None
}

fn blocked_addr(addr: IpAddr, allow_v4: &[String], allow_v6: &[String]) -> bool {
    match addr {
        IpAddr::V4(v4) => blocked_v4(v4, allow_v4),
        IpAddr::V6(v6) => match embedded_v4(&v6) {
            Some(v4) => blocked_v4(v4, allow_v4),
            None => blocked_v6(v6, allow_v6),
        },
    }
}

/// Resolve *host* to its addresses, consulting the TTL cache first.
///
/// An IP literal is returned as-is.  DNS failures produce an empty list;
/// callers must treat that as unsafe.
pub fn resolve_host(host: &str) -> Vec<IpAddr> {
    if let Ok(ip) = host.parse::<IpAddr>() {
        return vec![ip];
    }
    let now = Instant::now();
    {
        let guard = cache_lock();
        if let Some(entry) = guard.get(host) {
            if now.duration_since(entry.at) < DNS_CACHE_TTL {
                return entry.addrs.clone();
            }
        }
    }
    let mut addrs: Vec<IpAddr> = Vec::new();
    if let Ok(iter) = (host, 0u16).to_socket_addrs() {
        for sockaddr in iter {
            let ip = sockaddr.ip();
            if !addrs.contains(&ip) {
                addrs.push(ip);
            }
        }
    }
    cache_lock().insert(
        host.to_string(),
        CacheEntry {
            at: now,
            addrs: addrs.clone(),
        },
    );
    addrs
}

/// Drop every cached DNS result so the next check performs a fresh lookup.
pub fn clear_dns_cache() {
    cache_lock().clear();
}

/// Whether *ip* is a private, loopback, link-local, multicast or otherwise
/// non-public destination.  Unparseable input is blocked (fail closed).
pub fn is_blocked_ip(ip: &str, allow_v4: &[String], allow_v6: &[String]) -> bool {
    match ip.parse::<IpAddr>() {
        Ok(addr) => blocked_addr(addr, allow_v4, allow_v6),
        Err(_) => true,
    }
}

fn split_scheme(url: &str) -> Option<(&str, &str)> {
    let (scheme, rest) = url.split_once("://")?;
    if scheme.is_empty() || scheme.len() > 16 {
        return None;
    }
    Some((scheme, rest))
}

fn authority_of(rest: &str) -> &str {
    let end = rest
        .find(|c| c == '/' || c == '?' || c == '#')
        .unwrap_or(rest.len());
    &rest[..end]
}

fn host_of(authority: &str) -> Option<String> {
    let hostport = match authority.rsplit_once('@') {
        Some((_, tail)) => tail,
        None => authority,
    };
    if hostport.is_empty() {
        return None;
    }
    if let Some(rest) = hostport.strip_prefix('[') {
        let end = rest.find(']')?;
        if end == 0 {
            return None;
        }
        return Some(rest[..end].to_string());
    }
    let host = match hostport.split_once(':') {
        Some((head, _)) => head,
        None => hostport,
    };
    let host = host.trim_end_matches('.');
    if host.is_empty() {
        None
    } else {
        Some(host.to_string())
    }
}

fn check_host(
    host: &str,
    allow_hosts: &[String],
    allow_suffixes: &[String],
    allow_v4: &[String],
    allow_v6: &[String],
) -> SsrfVerdict {
    let name = host.trim().trim_end_matches('.').to_ascii_lowercase();
    if name.is_empty() {
        return SsrfVerdict::deny("", "empty hostname");
    }
    if allow_hosts.iter().any(|h| h.trim().eq_ignore_ascii_case(&name)) {
        return SsrfVerdict::allow(name);
    }
    if allow_suffixes
        .iter()
        .any(|s| !s.is_empty() && name.ends_with(&s.to_ascii_lowercase()))
    {
        return SsrfVerdict::allow(name);
    }
    for suffix in BLOCKED_SUFFIXES {
        if name == suffix.trim_start_matches('.') || name.ends_with(suffix) {
            return SsrfVerdict::deny(
                name,
                format!("hostname suffix '{suffix}' denotes an internal service"),
            );
        }
    }
    let addrs = resolve_host(&name);
    if addrs.is_empty() {
        return SsrfVerdict::deny(name, "hostname did not resolve to an address");
    }
    if let Some(bad) = addrs
        .iter()
        .find(|addr| blocked_addr(**addr, allow_v4, allow_v6))
    {
        return SsrfVerdict::deny(name, format!("resolves to non-public address {bad}"));
    }
    SsrfVerdict::allow(name)
}

/// Validate a full URL for outbound fetching.
pub fn check_url(
    url: &str,
    allow_hosts: &[String],
    allow_suffixes: &[String],
    allow_v4: &[String],
    allow_v6: &[String],
) -> SsrfVerdict {
    let (scheme, rest) = match split_scheme(url.trim()) {
        Some(parts) => parts,
        None => return SsrfVerdict::deny("", "not an absolute URL"),
    };
    let scheme = scheme.to_ascii_lowercase();
    if scheme != "http" && scheme != "https" {
        return SsrfVerdict::deny("", format!("scheme '{scheme}' is not allowed"));
    }
    let host = match host_of(authority_of(rest)) {
        Some(host) => host,
        None => return SsrfVerdict::deny("", "URL has no hostname"),
    };
    check_host(&host, allow_hosts, allow_suffixes, allow_v4, allow_v6)
}

/// Validate a bare hostname (no scheme, no path).
pub fn check_hostname(
    host: &str,
    allow_hosts: &[String],
    allow_suffixes: &[String],
    allow_v4: &[String],
    allow_v6: &[String],
) -> SsrfVerdict {
    check_host(host, allow_hosts, allow_suffixes, allow_v4, allow_v6)
}
