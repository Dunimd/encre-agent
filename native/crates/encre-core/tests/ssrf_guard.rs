//! SSRF guard regression tests (P0-2).
//!
//! External integration test: only the public `encre::ssrf` API is used, so
//! no test code lives inside the source module.  Run with:
//!
//! ```text
//! cargo test -p encre --test ssrf_guard
//! ```

use std::net::{Ipv4Addr, Ipv6Addr};
use std::str::FromStr;

use encre::ssrf::{check_url, is_blocked_ip, BLOCKED_V4, BLOCKED_V6};

fn verdict(url: &str) -> bool {
    check_url(url, &[], &[], &[], &[]).allowed
}

/// Every compiled-in blocklist entry must be in CIDR form: a bare address
/// (``"::1"``) used to be silently dropped by the parser, which let the IPv6
/// loopback and unspecified addresses through.
#[test]
fn blocklist_entries_all_use_cidr_form() {
    for spec in BLOCKED_V4.iter().chain(BLOCKED_V6.iter()) {
        assert!(spec.contains('/'), "entry lacks a CIDR prefix: {spec}");
    }
}

/// The first and last address of every blocklist range must be refused.
#[test]
fn every_blocklist_entry_blocks_its_whole_range() {
    for spec in BLOCKED_V4 {
        let (base, prefix) = spec.split_once('/').expect("cidr");
        let base = Ipv4Addr::from_str(base).expect("v4 base");
        let prefix: u32 = prefix.parse().expect("prefix");
        let mask = if prefix == 0 { 0 } else { u32::MAX << (32 - prefix) };
        let base_u32 = u32::from(base);
        assert_eq!(base_u32 & mask, base_u32, "{spec}: host bits set in base");
        let top = Ipv4Addr::from(base_u32 | !mask);
        for ip in [base, top] {
            assert!(
                is_blocked_ip(&ip.to_string(), &[], &[]),
                "{spec}: {ip} must be blocked"
            );
        }
    }
    for spec in BLOCKED_V6 {
        let (base, prefix) = spec.split_once('/').expect("cidr");
        let base = Ipv6Addr::from_str(base).expect("v6 base");
        let prefix: u32 = prefix.parse().expect("prefix");
        let mask: u128 = if prefix == 0 {
            0
        } else {
            u128::MAX << (128 - prefix)
        };
        let base_u128 = u128::from(base);
        assert_eq!(base_u128 & mask, base_u128, "{spec}: host bits set in base");
        let top = Ipv6Addr::from(base_u128 | !mask);
        for ip in [base, top] {
            assert!(
                is_blocked_ip(&ip.to_string(), &[], &[]),
                "{spec}: {ip} must be blocked"
            );
        }
    }
}

#[test]
fn bare_addresses_are_blocked() {
    assert!(is_blocked_ip("127.0.0.1", &[], &[]));
    assert!(is_blocked_ip("::1", &[], &[]));
    assert!(is_blocked_ip("not-an-ip", &[], &[]), "unparseable input fails closed");
}

#[test]
fn v6_loopback_and_unspecified_are_blocked() {
    assert!(!verdict("http://[::1]/"), "IPv6 loopback must be blocked");
    assert!(!verdict("http://[::]/"), "IPv6 unspecified must be blocked");
    assert!(is_blocked_ip("::1", &[], &[]));
    assert!(is_blocked_ip("::", &[], &[]));
}

#[test]
fn v4_private_and_loopback_are_blocked() {
    for url in [
        "http://127.0.0.1/",
        "http://10.0.0.5/",
        "http://172.16.0.1/",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data",
        "http://0.0.0.0/",
    ] {
        assert!(!verdict(url), "{url} must be blocked");
    }
}

#[test]
fn v4_mapped_and_compatible_v6_are_blocked() {
    assert!(!verdict("http://[::ffff:127.0.0.1]/"));
    assert!(!verdict("http://[::ffff:10.0.0.1]/"));
    // Deprecated IPv4-compatible form (::a.b.c.d).
    assert!(!verdict("http://[::127.0.0.1]/"));
}

#[test]
fn tunnelling_encodings_embedding_private_v4_are_blocked() {
    // 6to4 wrapping 10.0.0.1
    assert!(!verdict("http://[2002:0a00:0001::]/"));
    // NAT64 wrapping 192.168.1.1
    assert!(!verdict("http://[64:ff9b::c0a8:0101]/"));
}

#[test]
fn unique_local_and_link_local_v6_are_blocked() {
    assert!(!verdict("http://[fd00::1]/"));
    assert!(!verdict("http://[fe80::1]/"));
}

#[test]
fn public_addresses_are_allowed() {
    assert!(verdict("https://93.184.216.34/"));
    assert!(verdict("http://[2606:2800:220:1:248:1893:25c8:1946]/"));
}

#[test]
fn non_http_schemes_are_blocked() {
    for url in ["file:///etc/passwd", "gopher://127.0.0.1/", "ftp://example.com/"] {
        assert!(!verdict(url), "{url} must be blocked");
    }
    assert!(!verdict("127.0.0.1"), "relative URL must be blocked");
}

#[test]
fn internal_suffixes_are_blocked() {
    for url in [
        "http://service.internal/",
        "http://printer.local/",
        "http://app.localhost/",
        "http://host.lan/",
        "http://db.intranet/",
    ] {
        assert!(!verdict(url), "{url} must be blocked");
    }
}

#[test]
fn allow_list_narrows_without_weakening_defaults() {
    let allow_v4 = vec!["127.0.0.1/32".to_string()];
    assert!(check_url("http://127.0.0.1/", &[], &[], &allow_v4, &[]).allowed);
    // A v4-mapped v6 follows the v4 allow list.
    assert!(check_url("http://[::ffff:127.0.0.1]/", &[], &[], &allow_v4, &[]).allowed);
    // Everything else stays blocked.
    assert!(!check_url("http://10.0.0.1/", &[], &[], &allow_v4, &[]).allowed);
    assert!(!check_url("http://[::1]/", &[], &[], &allow_v4, &[]).allowed);
}

#[test]
fn malformed_urls_fail_closed() {
    assert!(!verdict("http:///path"));
    assert!(!verdict("http://[]/"));
}