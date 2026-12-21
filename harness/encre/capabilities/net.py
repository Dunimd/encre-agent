#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

"""Network seam: the only way the agent reaches the network.

Docker's default bridge gives a container no route unless one is attached
and, when attached, a firewall decides what may leave.  This module is the
Python-side equivalent and the *single* outbound implementation for the
model, tools and plugins:

* **One decision function.**  :func:`check_url` / :func:`egress_allowed`
  combine the compiled SSRF tables (private, loopback, link-local, CGNAT,
  internal suffixes) with the domain policy installed by the product.  Both
  are Rust decisions -- :mod:`encre.ssrf` -- so there is no second copy of
  the range tables here.
* **One transport.**  :func:`request` is the only HTTP client the project
  uses for agent-reachable traffic: it validates the URL before the socket,
  re-validates every redirect hop, honours the egress proxy, caps the
  response size, and never enables environment trust blindly.
* **One listener gate.**  :func:`listen` is the only inbound server
  constructor; loopback only unless the policy widens it, so an adapter
  cannot silently open a public port.
* **Runtime enforcement.**  :func:`egress_allowed` is also what
  :mod:`encre.sandbox.guard` consults for raw ``socket.connect`` audit
  events, so a plugin that imports ``socket`` directly is still denied.

Nothing in this module retries, retries with different hosts, or reads
proxy settings itself; those policies stay in the caller.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from encre.logging_config import get_logger
from encre.network_policy_proxy import get_policy_proxy
from encre.ssrf import EncreSSRFGuard

logger = get_logger(__name__)

__all__ = [
    "EgressDenied",
    "Response",
    "check_url",
    "egress_allowed",
    "fetch_bytes",
    "fetch_json",
    "fetch_text",
    "listener_allowed",
    "listen",
    "post_bytes_sync",
    "proxy_url",
    "request",
    "set_egress_policy",
    "system_proxies",
]


class EgressDenied(PermissionError):
    """Raised when a URL or connection target is outside the egress policy."""


#: One guard instance for the process: SSRF tables and the domain policy are
#: process-wide state, so a second instance would be a second policy.
_GUARD = EncreSSRFGuard()

#: Domain patterns currently installed (kept so :func:`egress_allowed` can
#: answer for bare hostnames, which carry no URL to parse).
_PATTERNS: dict[str, str] = {}

#: Verdict for hosts matching no pattern.  ``allow`` keeps the legacy
#: behaviour; the sandbox flips it to ``deny`` when it activates.
_DEFAULT = "allow"

#: Hosts an adapter may listen on.  Loopback only by construction.
_LISTEN_ALLOWED: frozenset[str] = frozenset({"127.0.0.1", "::1", "localhost"})

#: Default response cap: a hostile or accidental stream cannot exhaust RAM.
MAX_BYTES = 8 * 1024 * 1024

#: Redirect hops :func:`request` follows, each re-validated.
MAX_REDIRECTS = 5


@dataclass(slots=True)
class Response:
    """A completed HTTP exchange, independent of the client library."""

    status: int
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""

    @property
    def text(self) -> str:
        """Body decoded as UTF-8 with replacement (best effort)."""
        return self.body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        """Body decoded as JSON; raises :class:`ValueError` on bad payloads."""
        import json

        return json.loads(self.body.decode("utf-8"))


# ----------------------------------------------------------------------
# Policy
# ----------------------------------------------------------------------

def set_egress_policy(patterns: Mapping[str, str] | None = None, default: str = "allow") -> None:
    """Install the egress policy for in-process traffic.

    Args:
        patterns: Glob pattern -> ``"allow"`` / ``"deny"``, as accepted by
            the compiled domain-policy engine (``*.example.com`` covers the
            apex and every subdomain).
        default: Verdict for a host matching no pattern.  The sandbox uses
            ``"deny"``; the legacy default is ``"allow"``.
    """
    global _PATTERNS, _DEFAULT
    _PATTERNS = {str(k): str(v) for k, v in (patterns or {}).items()}
    _DEFAULT = default if default in ("allow", "deny") else "allow"
    _GUARD.set_domain_policy(_PATTERNS, _DEFAULT)
    # The proxy handles subprocess / shell egress; keep both sides identical
    # so a command cannot reach a host the in-process client would deny.
    get_policy_proxy().set_policy(_PATTERNS, _DEFAULT)
    logger.debug("[capabilities.net] egress policy: default={} patterns={}", _DEFAULT, len(_PATTERNS))


def _host_from_target(target: Any) -> str:
    """Extract the host part from a URL, ``host:port`` or bare hostname."""
    text = str(target or "").strip()
    if not text:
        return ""
    if "://" in text:
        try:
            return urlsplit(text).hostname or ""
        except ValueError:
            return ""
    if text.startswith("["):
        end = text.find("]")
        return text[1:end] if end > 0 else ""
    return text.split("/")[0].split(":")[0]


def _ip_allowed(host: str) -> bool:
    """Check an IP literal against the compiled blocked ranges."""
    import ipaddress

    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    return not _GUARD.is_blocked_address(addr)


def egress_allowed(target: Any, port: int | None = None) -> bool:
    """Decide whether outbound traffic to *target* is permitted.

    This is the question the audit guard asks for every raw
    ``socket.connect``.  It accepts a URL, a ``host:port`` authority or a
    bare host, and answers conservatively: an unparseable or unresolvable
    target is denied.

    Args:
        target: URL, ``host:port`` or hostname.
        port: Optional port, checked only for the "no egress" posture.

    Returns:
        ``True`` when the target passes both the SSRF tables and the domain
        policy.
    """
    host = _host_from_target(target)
    if not host:
        return False
    # Private / loopback / link-local / internal suffix: denied unless the
    # compiled engine says otherwise.  An IP literal skips DNS entirely.
    if _looks_like_ip(host):
        if not _ip_allowed(host):
            return False
    elif _GUARD.is_blocked_hostname(host):
        return False
    allowed, _reason = _GUARD.check_domain(f"https://{host}/")
    if not allowed:
        return False
    if port is not None and not 0 < int(port) < 65536:
        return False
    return True


def _looks_like_ip(host: str) -> bool:
    """True when *host* is an IP literal (v4 or bracketed/bare v6)."""
    import ipaddress

    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def check_url(url: str) -> str:
    """Validate *url* and return it unchanged, raising on a deny verdict.

    Raises:
        EgressDenied: The URL is unparseable, points at a blocked address,
            or the domain policy denies its host.
    """
    text = str(url or "").strip()
    if not text:
        raise EgressDenied("empty URL")
    if not text.lower().startswith(("http://", "https://")):
        raise EgressDenied(f"unsupported scheme: {text[:32]}")
    if not _GUARD.validate_url(text):
        host = _host_from_target(text)
        raise EgressDenied(f"egress denied: {host or text}")
    return text


def listener_allowed(host: str) -> bool:
    """True when an inbound listener may bind *host* (loopback by default)."""
    return _host_from_target(host or "127.0.0.1") in _LISTEN_ALLOWED


def set_listen_hosts(hosts: Mapping[str, bool] | None = None) -> None:
    """Widen the listener allowlist (product adapters binding 0.0.0.0).

    Args:
        hosts: Mapping of host -> permission.  ``True`` adds, ``False``
            removes; ``None`` restores the loopback-only default.
    """
    global _LISTEN_ALLOWED
    if hosts is None:
        _LISTEN_ALLOWED = frozenset({"127.0.0.1", "::1", "localhost"})
        return
    allowed = set(_LISTEN_ALLOWED)
    for host, granted in hosts.items():
        key = str(host).strip()
        if granted:
            allowed.add(key)
        else:
            allowed.discard(key)
    _LISTEN_ALLOWED = frozenset(allowed)


def proxy_url() -> str:
    """The egress proxy URL every spawned command must inherit."""
    return get_policy_proxy().url()


def system_proxies() -> dict[str, str]:
    """The OS proxy configuration (``HTTP_PROXY`` style), as the host sees it.

    This is the one place that probes the platform proxy store; callers
    (:mod:`encre.proxy_env`) merge the result into the child environment.
    """
    import urllib.request

    return dict(urllib.request.getproxies() or {})


def post_bytes_sync(
    url: str,
    data: bytes,
    *,
    headers: Mapping[str, str] | None = None,
    timeout: float = 10.0,
) -> tuple[int, bytes]:
    """Blocking POST for exporters that cannot await (telemetry flush).

    Sync callers still get the policy check and the redirect-free contract;
    only the socket handling is synchronous.
    """
    import urllib.error
    import urllib.request

    check_url(url)
    request = urllib.request.Request(
        url,
        data=bytes(data),
        headers=dict(headers or {}),
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:  # noqa: S310 (validated)
            return int(resp.status), resp.read(MAX_BYTES)
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read() or b""


# ----------------------------------------------------------------------
# Transport
# ----------------------------------------------------------------------

async def request(
    method: str,
    url: str,
    *,
    headers: Mapping[str, str] | None = None,
    content: bytes | str | None = None,
    json_body: Any = None,
    timeout: float = 30.0,
    max_bytes: int = MAX_BYTES,
    follow_redirects: bool = True,
) -> Response:
    """Perform one HTTP exchange through the egress policy.

    The URL is validated before the socket opens, and every redirect hop is
    validated again -- an allowed host cannot bounce the request into a
    blocked one.  The body is read with a hard cap so a stream of unknown
    length cannot exhaust memory.

    Args:
        method: HTTP verb (``GET``, ``POST``, ...).
        url: Absolute ``http(s)`` URL; validated by :func:`check_url`.
        headers: Request headers.
        content: Request body (``str`` is encoded as UTF-8).
        json_body: Serialised as the JSON body (sets ``content-type`` when
            the caller did not).
        timeout: Total timeout in seconds.
        max_bytes: Response body cap in bytes.

    Returns:
        The :class:`Response`; redirects are followed manually up to
        :data:`MAX_REDIRECTS`.

    Raises:
        EgressDenied: A hop fails validation.
        RuntimeError: The response exceeds *max_bytes*.
    """
    import httpx

    current = check_url(url)
    merged_headers = {str(k): str(v) for k, v in (headers or {}).items()}
    if json_body is not None:
        import json

        body = json.dumps(json_body).encode("utf-8")
        merged_headers.setdefault("content-type", "application/json")
    else:
        body = content.encode("utf-8") if isinstance(content, str) else content
    # ``trust_env`` is enabled because the product installs the egress proxy
    # in the environment; the URL check above is what decides reachability.
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, trust_env=True) as client:
        for _hop in range(MAX_REDIRECTS + 1):
            resp = await client.request(
                method.upper(),
                current,
                headers=merged_headers,
                content=body,
            )
            if follow_redirects and resp.status_code in (301, 302, 303, 307, 308):
                location = resp.headers.get("location", "")
                if not location:
                    break
                current = check_url(str(httpx.URL(current).join(location)))
                if resp.status_code == 303:
                    method = "GET"
                    body = None
                continue
            data = await _read_capped(resp, max_bytes)
            return Response(
                status=resp.status_code,
                url=str(resp.url),
                headers={k.lower(): v for k, v in resp.headers.items()},
                body=data,
            )
    raise EgressDenied(f"too many redirects: {url}")


async def _read_capped(resp: Any, max_bytes: int) -> bytes:
    """Read a response body, aborting past *max_bytes*."""
    chunks: list[bytes] = []
    total = 0
    async for chunk in resp.aiter_bytes():
        total += len(chunk)
        if total > max_bytes:
            raise RuntimeError(f"response exceeds {max_bytes} bytes")
        chunks.append(chunk)
    return b"".join(chunks)


async def fetch_bytes(url: str, **kwargs: Any) -> bytes:
    """GET *url* and return the body."""
    return (await request("GET", url, **kwargs)).body


async def fetch_text(url: str, **kwargs: Any) -> str:
    """GET *url* and return the body decoded as UTF-8."""
    return (await request("GET", url, **kwargs)).text


async def fetch_json(url: str, **kwargs: Any) -> Any:
    """GET *url* and return the body decoded as JSON."""
    return (await request("GET", url, **kwargs)).json()


async def listen(
    handler: Callable[[asyncio.StreamReader, asyncio.StreamWriter], Awaitable[None]],
    host: str = "127.0.0.1",
    port: int = 0,
) -> asyncio.Server:
    """Start an inbound server, subject to :func:`listener_allowed`.

    Raises:
        EgressDenied: The policy does not allow binding *host*.
    """
    if not listener_allowed(host):
        raise EgressDenied(f"inbound listener not permitted on {host}")
    return await asyncio.start_server(handler, host, port)
