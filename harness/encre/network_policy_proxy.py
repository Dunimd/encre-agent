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

__doc__ = """Local policy-enforcing HTTP/HTTPS proxy for process-wide network egress.

Mirrors Codex's network proxy: every HTTP client that honours the standard
``HTTP_PROXY`` / ``HTTPS_PROXY`` environment variables (httpx, requests,
urllib, curl, the IM gateway adapters) is routed through this process-local
proxy, which applies the **same** domain policy as the permission layer
(:func:`encre.ssrf.EncreSSRFGuard.check_domain`).  Deny wins; an unmatched
host falls through to the configured default.

Scope (honest boundary): this covers standard proxy-aware HTTP(S) traffic.
Raw TCP/UDP sockets that deliberately ignore proxy environment variables are
not covered -- those need OS-level sandbox network isolation, which lives in
``native/crates/encre-core/src/sandbox.rs`` (Landlock / Seatbelt / AppContainer).
The two layers are complementary, never duplicative.

The proxy binds to loopback only, chooses an ephemeral port, and runs as a
daemon thread owned by the process that started it.
"""

import contextlib
import http.client
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit

from encre.logging_config import get_logger

logger = get_logger("encre.network_policy_proxy")

_HOP_BY_HOP = frozenset({
    "connection",
    "content-length",
    "host",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "proxy-connection",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
})


def _match(pattern: str, host: str) -> bool:
    host = host.lower().rstrip(".")
    pattern = pattern.lower()
    if pattern == "*":
        return True
    if pattern.startswith("*."):
        return host == pattern[2:] or host.endswith(pattern[1:])
    return host == pattern


class _ProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        logger.debug("proxy: " + fmt, *args)

    def _verdict(self, host: str) -> tuple[bool, str]:
        state: PolicyProxy = self.server.policy_proxy  # type: ignore[attr-defined]
        return state.check(host)

    def do_CONNECT(self) -> None:
        """HTTPS tunnel: authorize the host, then relay raw bytes both ways."""
        authority = urlsplit("//" + self.path)
        host = authority.hostname or ""
        try:
            port = authority.port or 443
        except ValueError:
            port = 0
        if not host or not 0 < port < 65536:
            self.send_response(400)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        allowed, reason = self._verdict(host)
        if not allowed:
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()
            logger.warning("proxy denied CONNECT %s: %s", host, reason)
            return
        try:
            upstream = socket.create_connection((host, port), timeout=10)
        except Exception as exc:
            logger.warning("proxy upstream connect failed for %s: %s", host, exc)
            self.send_response(502)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(200, "Connection Established")
        self.end_headers()
        self.connection.settimeout(None)
        upstream.settimeout(None)

        def relay(src: socket.socket, dst: socket.socket) -> None:
            try:
                while True:
                    data = src.recv(65536)
                    if not data:
                        break
                    dst.sendall(data)
            except OSError as exc:
                logger.debug("proxy relay socket error: %s", exc)
            finally:
                try:
                    dst.shutdown(socket.SHUT_WR)
                except OSError as exc:
                    logger.debug("proxy relay shutdown error: %s", exc)

        t = threading.Thread(target=relay, args=(self.connection, upstream), daemon=True)
        t.start()
        relay(upstream, self.connection)
        t.join(timeout=2)
        upstream.close()

    def _do_absolute(self) -> None:
        """Plain HTTP: authorize absolute-form URL, then forward via http.client."""
        parts = urlsplit(self.path)
        scheme = parts.scheme.lower()
        host = parts.hostname or ""
        if scheme not in ("http", "https") or not host:
            self.send_response(400)
            self.send_header("Content-Length", "0")
            self.end_headers()
            logger.warning("proxy rejected invalid URL %r", self.path[:200])
            return
        allowed, reason = self._verdict(host)
        if not allowed:
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()
            logger.warning("proxy denied %s: %s", host, reason)
            return
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
            port = parts.port or (443 if scheme == "https" else 80)
        except ValueError:
            self.send_response(400)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if length < 0 or not 0 < port < 65536 or self.headers.get("Transfer-Encoding"):
            self.send_response(400)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = self.rfile.read(length) if length else None
        target = parts.path or "/"
        if parts.query:
            target += "?" + parts.query
        host_header = f"[{host}]" if ":" in host else host
        if parts.port:
            host_header += f":{parts.port}"
        conn_cls = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
        conn = conn_cls(host, port, timeout=30)
        response_started = False
        try:
            conn.putrequest(self.command, target, skip_host=True, skip_accept_encoding=True)
            conn.putheader("Host", host_header)
            for key, value in self.headers.items():
                if key.lower() not in _HOP_BY_HOP:
                    conn.putheader(key, value)
            if body is not None:
                conn.putheader("Content-Length", str(len(body)))
            conn.putheader("Connection", "close")
            conn.endheaders(body)
            resp = conn.getresponse()
            payload = resp.read()
            self.send_response(resp.status, resp.reason)
            response_started = True
            for key, value in resp.getheaders():
                if key.lower() not in _HOP_BY_HOP:
                    self.send_header(key, value)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(payload)
        except Exception as exc:
            logger.warning("proxy forward failed for %s: %s", host, exc)
            if not response_started:
                with contextlib.suppress(Exception):
                    self.send_response(502)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
        finally:
            conn.close()

    do_GET = _do_absolute
    do_POST = _do_absolute
    do_PUT = _do_absolute
    do_PATCH = _do_absolute
    do_DELETE = _do_absolute
    do_HEAD = _do_absolute
    do_OPTIONS = _do_absolute


class _Server(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, addr: tuple[str, int], owner: PolicyProxy) -> None:
        self.policy_proxy = owner
        super().__init__(addr, _ProxyHandler)


class PolicyProxy:
    """Process-local domain-policy HTTP proxy.

    ``set_policy`` replaces the rules in-place without restarting the server,
    so a settings change takes effect on the next request.
    """

    def __init__(self) -> None:
        self._patterns: tuple[tuple[str, str], ...] = ()
        self._default = "allow"
        self._server: _Server | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def set_policy(self, patterns: dict[str, str] | None, default: str = "allow") -> None:
        with self._lock:
            self._patterns = tuple(
                (str(p), str(v)) for p, v in (patterns or {}).items()
                if v in ("allow", "deny")
            )
            self._default = default if default in ("allow", "deny") else "allow"

    def check(self, host: str) -> tuple[bool, str]:
        host = (host or "").lower().rstrip(".")
        if not host:
            return False, "proxy request has no hostname"
        with self._lock:
            patterns, default = self._patterns, self._default
        if not patterns and default == "allow":
            return True, ""
        for pattern, verdict in patterns:
            if _match(pattern, host):
                if verdict == "deny":
                    return False, f"proxy blocked by domain policy ({pattern})"
                return True, ""
        if default == "deny":
            return False, "proxy blocked by default-deny (no allow pattern matched)"
        return True, ""

    def start(self, host: str = "127.0.0.1", port: int = 0) -> str:
        """Start the loopback proxy and return its base URL."""
        if self._server is not None:
            return self.url
        self._server = _Server((host, port), self)
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="encre-policy-proxy",
            daemon=True,
        )
        self._thread.start()
        logger.info("policy proxy listening on %s", self.url)
        return self.url

    @property
    def url(self) -> str:
        if self._server is None:
            return ""
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def stop(self) -> None:
        if self._server is None:
            return
        self._server.shutdown()
        self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=3)
        self._server = None
        self._thread = None


_proxy: PolicyProxy | None = None
_proxy_lock = threading.Lock()


def get_policy_proxy() -> PolicyProxy:
    """Return the process-wide proxy instance (created lazily, never mocked)."""
    global _proxy
    with _proxy_lock:
        if _proxy is None:
            _proxy = PolicyProxy()
        return _proxy


__all__ = ["PolicyProxy", "get_policy_proxy"]
