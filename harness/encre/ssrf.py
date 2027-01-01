#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

__doc__ = """Server-Side Request Forgery (SSRF) guard for Encre Agent.

Protects against SSRF attacks by blocking requests to private, loopback,
link-local, and other non-routable IP address ranges. This is critical
for any feature that fetches URLs from user input (web search, image
download, document parsing) where an attacker could craft a URL pointing
to internal services.

The verdict kernel -- URL parsing, DNS resolution with a TTL cache, CIDR
matching for IPv4/IPv6 and internal hostname suffixes -- lives in Encre
Agent Core's Rust engine (``native/crates/encre-core/src/ssrf.rs``).  This
module is a thin wrapper that forwards to ``encre.native_api``; no address
range or hostname rule is evaluated in Python.

Usage::

    guard = EncreSSRFGuard()
    if guard.validate_url(user_supplied_url):
        fetch(user_supplied_url)
    else:
        raise ValueError("Blocked URL")
"""


import ipaddress
import os
from typing import Any, ClassVar

from encre import native_api as native


def _compiled_ranges() -> dict:
    """Read the compiled-in block tables, tolerating a missing extension."""
    try:
        return native.ssrf_blocked_ranges()
    except Exception:
        return {"v4": [], "v6": [], "suffixes": []}


_RANGES = _compiled_ranges()


def normalize_domain_policy(patterns: Any) -> dict[str, str]:
    """Normalise the persisted ``fetch_domain_policy`` table.

    A rule value may be the legacy bare verdict (``"allow"`` / ``"deny"``) or
    the settings panel's object ``{"verdict": ..., "enabled": bool}``;
    disabled and malformed rules are dropped.  This is the single normaliser
    shared by the permission guard and the policy proxy, so both enforce the
    exact same table.
    """
    out: dict[str, str] = {}
    if not isinstance(patterns, dict):
        return out
    for raw_pattern, raw_rule in patterns.items():
        pattern = str(raw_pattern or "").strip().lower()
        if not pattern:
            continue
        enabled = True
        if isinstance(raw_rule, str):
            verdict = raw_rule
        elif isinstance(raw_rule, dict):
            verdict = str(raw_rule.get("verdict") or "")
            raw_enabled = raw_rule.get("enabled", True)
            enabled = raw_enabled not in (False, 0, "false", "0", "off", "no")
        else:
            continue
        if enabled and verdict in ("allow", "deny"):
            out[pattern] = verdict
    return out


#: Process-wide fetch domain policy installed by the host/worker.  ``None``
#: means "not explicitly installed" — fall back to the persisted runtime
#: configuration so every ``EncreSSRFGuard`` instance enforces the settings
#: panel's rules without each caller having to wire them up.
_GLOBAL_FETCH_POLICY: tuple[tuple[str, str], ...] | None = None
_PERSISTED_FETCH_POLICY: tuple[tuple[str, str], ...] = ()
_PERSISTED_FETCH_POLICY_STAMP: tuple[int, int] | None = None


def set_fetch_domain_policy(policy: Any) -> None:
    """Install the process-wide fetch domain policy (``fetch_domain_policy``).

    Used by the host when the settings panel saves a patch and by plugin
    worker processes when the host deploys the policy at activation / sync
    time.  Passing an empty table explicitly disables rules for this process.
    """
    global _GLOBAL_FETCH_POLICY
    _GLOBAL_FETCH_POLICY = tuple(normalize_domain_policy(policy).items())


def _persisted_fetch_domain_policy() -> tuple[tuple[str, str], ...]:
    """Lazily load ``fetch_domain_policy`` from ``config/runtime.json``.

    Cached by file mtime/size so repeated URL checks do not re-read the
    encrypted store.  Any storage failure degrades to the cached table.
    """
    global _PERSISTED_FETCH_POLICY, _PERSISTED_FETCH_POLICY_STAMP
    try:
        from encre import config_store
        from encre.storage.io import local_path

        stamp: tuple[int, int] | None = None
        path = local_path(config_store.group_path("runtime", ensure=False))
        if path is not None:
            try:
                st = os.stat(path)
                stamp = (st.st_mtime_ns, st.st_size)
            except OSError:
                stamp = None
        if stamp is not None and stamp == _PERSISTED_FETCH_POLICY_STAMP:
            return _PERSISTED_FETCH_POLICY
        data = config_store.load_group("runtime")
        table = tuple(normalize_domain_policy(data.get("fetch_domain_policy")).items())
        _PERSISTED_FETCH_POLICY = table
        _PERSISTED_FETCH_POLICY_STAMP = stamp
        return table
    except Exception:
        return _PERSISTED_FETCH_POLICY


def get_fetch_domain_policy() -> tuple[tuple[str, str], ...]:
    """Return the active fetch domain policy table for this process."""
    if _GLOBAL_FETCH_POLICY is not None:
        return _GLOBAL_FETCH_POLICY
    return _persisted_fetch_domain_policy()


class EncreSSRFGuard:
    """Validates URLs against SSRF by blocking private and non-routable IPs.

    The guard maintains two levels of protection, both enforced in Rust:

    1. **IP range blocking** — Blocks all addresses in RFC 1918, link-local,
       loopback, and other non-public ranges. Both IPv4 and IPv6 are checked.
    2. **Hostname suffix blocking** — Blocks hostnames ending in common
       internal suffixes (``.internal``, ``.local``, ``.localhost``, ``.lan``,
       ``.intranet``) unless explicitly whitelisted.

    Whitelisting is possible via class-level ``ALLOWED_HOSTNAMES`` and
    ``ALLOWED_SUFFIXES`` overrides, or instance-level ``_whitelist_v4`` /
    ``_whitelist_v6`` network lists. These are passed to the engine and
    checked before blocked ranges, so an explicitly allowed address
    bypasses the block.

    ``BLOCKED_V4`` / ``BLOCKED_V6`` / ``BLOCKED_SUFFIXES`` mirror the tables
    compiled into the Rust engine (read back through ``_native``) so the UI
    and docs stay in sync; they are not consulted for decisions here.
    """

    BLOCKED_V4: ClassVar[list[str]] = list(_RANGES.get("v4", []))
    BLOCKED_V6: ClassVar[list[str]] = list(_RANGES.get("v6", []))
    WHITELIST_V4: ClassVar[list[str]] = []
    WHITELIST_V6: ClassVar[list[str]] = []
    #: Hostname suffixes that must never be fetched (internal/link-local names)
    #: unless explicitly allowed via ``ALLOWED_HOSTNAMES``/``ALLOWED_SUFFIXES``.
    BLOCKED_SUFFIXES: ClassVar[tuple[str, ...]] = tuple(_RANGES.get("suffixes", []))
    #: Explicitly allowed hostnames (exact match, lowercase) and suffixes.
    ALLOWED_HOSTNAMES: ClassVar[frozenset[str]] = frozenset()
    ALLOWED_SUFFIXES: ClassVar[tuple[str, ...]] = ()

    def __init__(self) -> None:
        """Bind the instance-level whitelists handed to the Rust engine."""
        self._whitelist_v4: list[str] = list(self.WHITELIST_V4)
        self._whitelist_v6: list[str] = list(self.WHITELIST_V6)
        # Scoped egress policy (sandbox / safety engine); the process-wide
        # fetch_domain_policy is always enforced in addition to this table.
        self._domain_patterns: tuple[tuple[str, str], ...] = ()
        self._domain_default = "allow"
        self._domain_policy_set = False

    def _allow_lists(self) -> tuple[list[str], list[str], list[str], list[str]]:
        """The four allow lists the engine expects, in call order."""
        return (
            [str(h) for h in self.ALLOWED_HOSTNAMES],
            [str(s) for s in self.ALLOWED_SUFFIXES],
            self._whitelist_v4,
            self._whitelist_v6,
        )

    def is_blocked_hostname(self, hostname: str) -> bool:
        """Check if a hostname resolves to a blocked address or internal suffix.

        Args:
            hostname: The hostname to check.

        Returns:
            ``True`` if the hostname should be blocked, ``False`` otherwise.
            Empty strings return ``False`` (nothing to block).
        """
        if not hostname:
            return False
        allowed, _reason = native.ssrf_check_host(hostname, *self._allow_lists())
        return not allowed

    def is_blocked_address(self, addr: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
        """Check if an IP address falls within a blocked range.

        Args:
            addr: The IP address to check.

        Returns:
            ``True`` if the address is in a blocked range, ``False`` otherwise.
        """
        return bool(
            native.ssrf_is_blocked_ip(str(addr), self._whitelist_v4, self._whitelist_v6)
        )

    def validate_url(self, url_str: str) -> bool:
        """Validate a URL for SSRF safety.

        Checks that the URL:
        - Parses successfully with a valid scheme (``http`` or ``https`` only)
        - Has a hostname component
        - Does not resolve to a blocked address
        - Passes the domain-level fetch policy when one is configured
          (:meth:`set_domain_policy` / :meth:`check_domain`)

        Args:
            url_str: The URL string to validate.

        Returns:
            ``True`` if the URL is safe to fetch, ``False`` otherwise.
        """
        allowed, _reason, _host = native.ssrf_check_url(url_str, *self._allow_lists())
        if not allowed:
            return False
        domain_ok, _policy_reason = self.check_domain(url_str)
        return domain_ok

    # ── Domain-level fetch policy ───────────────────────────────────────

    def set_domain_policy(
        self,
        patterns: dict[str, str],
        default: str = "allow",
    ) -> None:
        """Install the domain-level fetch policy (Codex-style network rules).

        Args:
            patterns: Mapping of glob pattern -> ``"allow"`` / ``"deny"``.
                ``*.example.com`` matches the apex domain and all subdomains,
                ``api.example.com`` matches exactly, ``*`` matches everything.
            default: Verdict for hosts matching no pattern — ``"allow"``
                (legacy behaviour) or ``"deny"`` (default-deny posture).
                Values outside these two are ignored.
        """
        self._domain_patterns: tuple[tuple[str, str], ...] = tuple(
            normalize_domain_policy(patterns).items()
        )
        self._domain_default = default if default in ("allow", "deny") else "allow"
        self._domain_policy_set = True

    @staticmethod
    def _domain_matches(pattern: str, host: str) -> bool:
        """Return ``True`` when *host* matches *pattern*.

        ``*.example.com`` matches ``example.com`` and every subdomain;
        any other pattern is a case-insensitive exact match.
        """
        host = host.lower().rstrip(".")
        pattern = pattern.lower()
        if pattern == "*":
            return True
        if pattern.startswith("*."):
            suffix = pattern[1:]  # ".example.com"
            return host == pattern[2:] or host.endswith(suffix)
        return host == pattern

    def check_domain(self, url_str: str) -> tuple[bool, str]:
        """Evaluate the domain-level fetch policy for one URL.

        Two layers are checked: the process-wide ``fetch_domain_policy``
        configured in the settings panel (always enforced, deny wins) and the
        optional instance-scoped egress policy installed via
        :meth:`set_domain_policy` (used by sandbox scopes; deny wins, unmatched
        hosts fall through to that scope's default).

        Args:
            url_str: The URL whose hostname is evaluated.

        Returns:
            ``(allowed, reason)`` — ``reason`` explains a deny verdict and is
            empty for allow.
        """
        global_patterns = get_fetch_domain_policy()
        patterns = getattr(self, "_domain_patterns", ())
        scoped = bool(getattr(self, "_domain_policy_set", False))
        default = getattr(self, "_domain_default", "allow")
        if not global_patterns and not (scoped and (patterns or default == "deny")):
            return True, ""
        host = ""
        try:
            from urllib.parse import urlsplit
            host = (urlsplit(url_str).hostname or "").lower()
        except Exception:
            return False, "unparseable URL"
        if not host:
            return False, "URL has no hostname"
        for pattern, value in global_patterns:
            if value == "deny" and self._domain_matches(pattern, host):
                return False, f"blocked by fetch domain policy ({pattern})"
        if scoped and (patterns or default == "deny"):
            matched_allow = False
            for pattern, value in patterns:
                if self._domain_matches(pattern, host):
                    if value == "deny":
                        return False, f"blocked by egress policy ({pattern})"
                    matched_allow = True
            if not matched_allow and default == "deny":
                return False, "blocked by fetch domain default-deny (no allow pattern matched)"
        return True, ""

    def extract_safe_hostname(self, url_str: str) -> str | None:
        """Extract the hostname from a URL if it passes SSRF validation.

        This is a convenience wrapper that combines URL parsing, hostname
        extraction, and SSRF blocking into a single call. Returns ``None``
        for invalid URLs or blocked hostnames.

        Args:
            url_str: The URL string to process.

        Returns:
            The hostname if the URL is valid and not blocked, ``None`` otherwise.
        """
        allowed, _reason, host = native.ssrf_check_url(url_str, *self._allow_lists())
        return str(host) if allowed and host else None

    def clear_dns_cache(self) -> None:
        """Clear the engine's DNS resolution cache.

        Forces subsequent hostname checks to perform fresh DNS lookups.
        Useful when the local DNS configuration changes (e.g., switching
        VPN profiles) or when long-running processes need to avoid stale
        resolution results.
        """
        native.ssrf_clear_dns_cache()


def ssrf_redirect_guard(url: str) -> str:
    """Return *url* when it passes SSRF validation, else ``""``."""
    return url if EncreSSRFGuard().validate_url(url) else ""


__all__ = [
    "EncreSSRFGuard",
    "get_fetch_domain_policy",
    "normalize_domain_policy",
    "set_fetch_domain_policy",
    "ssrf_redirect_guard",
]
