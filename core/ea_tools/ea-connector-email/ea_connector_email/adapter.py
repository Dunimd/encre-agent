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

"""
Email platform adapter for the Encre gateway.

This adapter lets users interact with Encre by sending and receiving emails.
It uses IMAP (RFC 3501) to receive mail and SMTP (RFC 5321, RFC 5322 MIME
messages with In-Reply-To/References threading) to send replies. The module
also contains the sender-authentication checks (SPF/DKIM/DMARC) that protect
the allowlist from a spoofable ``From:`` header, plus the standalone delivery
helper and the platform-registry glue used when the adapter runs as a bundled
plugin.

Environment variables (``config.extra`` fields with the same names as the
connector UI take precedence when present):
    EMAIL_IMAP_HOST     — IMAP server host (e.g., imap.gmail.com)
    EMAIL_IMAP_PORT     — IMAP server port (default: 993)
    EMAIL_SMTP_HOST     — SMTP server host (e.g., smtp.gmail.com)
    EMAIL_SMTP_PORT     — SMTP server port (default: 587)
    EMAIL_ADDRESS       — Email address for the agent
    EMAIL_PASSWORD      — Email password or app-specific password
    EMAIL_POLL_INTERVAL — Seconds between mailbox checks (default: 15)
    EMAIL_ALLOWED_USERS — Comma-separated list of allowed sender addresses

Connector UI / ``config.extra`` fields: ``address``, ``password``,
``smtp_host``, ``smtp_port``, ``imap_host``, ``imap_port``.

Key collaborators: :class:`encre.gateway.platforms.base.BasePlatformAdapter`
(which provides ``build_source``/``handle_message``) and the platform registry
that exposes this adapter to the gateway.
"""

import asyncio
import email as email_lib
import imaplib
import mimetypes
import os
import re
import smtplib
import socket
import ssl
from email.header import decode_header
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.fs import read_bytes
from encre.pluginapi.system import get_logger
from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageEvent,
    MessageType,
    SendResult,
    cache_document_from_bytes,
    cache_image_from_bytes,
    classify_send_error,
    env_bool,
    env_int,
)

logger = get_logger(__name__)
# These patterns identify automated mailing systems (newsletters, notifications,
# bounces). Silently ignoring them prevents the adapter from responding to
# non-human senders that would never read or acknowledge a reply.
_NOREPLY_PATTERNS = (
    "noreply",
    "no-reply",
    "no_reply",
    "donotreply",
    "do-not-reply",
    "mailer-daemon",
    "postmaster",
    "bounce",
    "notifications@",
    "automated@",
    "auto-confirm",
    "auto-reply",
    "automailer",
)

# RFC-defined headers that signal bulk or automated distribution. Checking
# these catches mailing-list and newsletter messages that lack noreply
# address patterns but still set standard automation markers.
_AUTOMATED_HEADERS = {
    "Auto-Submitted": lambda v: v.lower() != "no",
    "Precedence": lambda v: v.lower() in {"bulk", "list", "junk"},
    "X-Auto-Response-Suppress": lambda v: bool(v),
    "List-Unsubscribe": lambda v: bool(v),
}

# Gmail truncates bodies above this length. Keeping replies under this
# limit ensures the full response is visible in the user's inbox.
MAX_MESSAGE_LENGTH = 50_000

SMTP_CONNECT_TIMEOUT = 30


def _create_ipv4_connection(
    host: str,
    port: int,
    timeout: float,
    source_address: Any = None,
) -> socket.socket:
    """Create a TCP connection using only IPv4 addresses.

    This mirrors ``socket.create_connection`` but constrains DNS resolution to
    ``AF_INET``.  It avoids mutating process-global socket functions, which
    matters because email sends run in executor threads.

    Args:
        host: Target hostname or IPv4 literal.
        port: Target TCP port.
        timeout: Per-socket connect timeout in seconds.
        source_address: Optional local ``(host, port)`` to bind before connect.

    Returns:
        socket.socket: A connected IPv4 TCP socket.

    Raises:
        OSError: If no resolvable IPv4 address connects.
    """
    last_error: OSError | None = None
    for family, socktype, proto, _canonname, sockaddr in socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM):
        sock = socket.socket(family, socktype, proto)
        sock.settimeout(timeout)
        try:
            if source_address:
                sock.bind(source_address)
            sock.connect(sockaddr)
            return sock
        except OSError as exc:
            last_error = exc
            sock.close()
    if last_error is not None:
        raise last_error
    raise OSError(f"No IPv4 address found for {host}:{port}")


class _IPv4SMTP(smtplib.SMTP):
    """SMTP subclass that connects over an IPv4-only socket path."""

    def _get_socket(self, host, port, timeout):  # type: ignore[override]
        """Open the TCP socket used by the SMTP handshake over IPv4 only.

        Overrides :meth:`smtplib.SMTP._get_socket` so the STARTTLS flow
        connects through :func:`_create_ipv4_connection`, which resolves DNS
        with ``AF_INET`` only.  This avoids the default resolver falling onto
        an unreachable IPv6 address and hanging until the socket timeout
        expires, which would otherwise look like a broken SMTP server.
        Honours ``self.source_address`` so operators that pin a local
        interface still work.

        Args:
            host: Target SMTP hostname or literal.
            port: Target SMTP port.
            timeout: Per-socket connect timeout in seconds.

        Returns:
            socket.socket: The connected IPv4 TCP socket, wrapped by
            :meth:`starttls` in the base class if this connection is
            upgraded.

        Raises:
            OSError: Re-raised from :func:`_create_ipv4_connection` when no
            resolvable IPv4 address connects.
        """
        return _create_ipv4_connection(
            host,
            port,
            timeout,
            source_address=self.source_address,
        )


class _IPv4SMTP_SSL(smtplib.SMTP_SSL):
    """SMTP_SSL subclass that connects over an IPv4-only socket path."""

    def _get_socket(self, host, port, timeout):  # type: ignore[override]
        """Open the SSL-wrapped TCP socket used by the SMTP_SSL handshake.

        Overrides :meth:`smtplib.SMTP_SSL._get_socket` so port-465 implicit
        TLS connections go through the IPv4-only resolver first and only then
        get wrapped by ``self.context``, so a server whose DNS returns a
        black-holed IPv6 address cannot make a startup connection hang for
        the full socket timeout.  ``self.context`` is created by the parent
        class in ``__init__`` and is expected to already hold the default
        certificate bundle.

        Args:
            host: Target SMTP hostname or literal.
            port: Target SMTP port, expected to be 465.
            timeout: Per-socket connect timeout in seconds.

        Returns:
            ssl.SSLSocket: The IPv4-connected socket upgraded to TLS, ready
            for the SMTP greeting exchange.

        Raises:
            OSError: Re-raised from :func:`_create_ipv4_connection` when no
            resolvable IPv4 address connects.
        """
        raw_sock = _create_ipv4_connection(
            host,
            port,
            timeout,
            source_address=self.source_address,
        )
        return self.context.wrap_socket(
            raw_sock,
            server_hostname=getattr(self, "_host", host),
        )


def _smtp_connect(host: str, port: int) -> smtplib.SMTP:
    """Create an SMTP connection, selecting the correct protocol for the port.

    Port 465 uses implicit TLS (``SMTP_SSL``); all other ports use ``SMTP``
    followed by ``STARTTLS`` (RFC 3207).

    Args:
        host: SMTP server hostname.
        port: SMTP server port.

    Returns:
        A connected SMTP object with TLS established, ready for ``login()``.

    Raises:
        OSError: When neither the default nor the IPv4-only path connects.
        ssl.SSLError: When TLS certificate verification fails.
    """
    ctx = ssl.create_default_context()

    def _connect(*, ipv4_only: bool = False) -> smtplib.SMTP:
        """Attempt one SMTP connection over the requested address family."""
        smtp_cls = _IPv4SMTP if ipv4_only else smtplib.SMTP
        smtp_ssl_cls = _IPv4SMTP_SSL if ipv4_only else smtplib.SMTP_SSL
        if port == 465:
            return smtp_ssl_cls(host, port, timeout=SMTP_CONNECT_TIMEOUT, context=ctx)
        smtp = smtp_cls(host, port, timeout=SMTP_CONNECT_TIMEOUT)
        try:
            smtp.starttls(context=ctx)
        except Exception:
            smtp.close()
            raise
        return smtp

    try:
        return _connect()
    except ssl.SSLError:
        raise
    except (socket.timeout, TimeoutError, ConnectionError, OSError):
        # Connection-level failure may be an unreachable IPv6 route; retry
        # through the IPv4-only socket path without mutating global resolver state.
        return _connect(ipv4_only=True)


def _imap_connect(host: str, port: int) -> imaplib.IMAP4:
    """Open an IMAP connection using implicit TLS on 993 and STARTTLS elsewhere.

    Args:
        host: IMAP server hostname.
        port: IMAP server port.

    Returns:
        An IMAP connection with TLS established, ready for ``login()``.
    """
    ctx = ssl.create_default_context()
    if port == 993:
        return imaplib.IMAP4_SSL(host, port, timeout=30, ssl_context=ctx)
    imap = imaplib.IMAP4(host, port, timeout=30)
    try:
        imap.starttls(ssl_context=ctx)
    except Exception:
        try:
            imap.shutdown()
        except Exception:
            pass
        raise
    return imap


def _smtp_deliver(host: str, port: int, username: str, password: str, msg: EmailMessage) -> None:
    """Authenticate and send one prepared message over a fresh SMTP connection.

    Args:
        host: SMTP server hostname.
        port: SMTP server port.
        username: SMTP login identity.
        password: SMTP login secret.
        msg: Message to submit.
    """
    smtp = _smtp_connect(host, port)
    try:
        smtp.login(username, password)
        smtp.send_message(msg)
    finally:
        try:
            smtp.quit()
        except Exception:
            smtp.close()


def _build_email_message(
    from_addr: str,
    to_addr: str,
    body: str,
    *,
    subject: str,
    reply_to_msg_id: Optional[str] = None,
    references: Optional[str] = None,
    attachments: Optional[List[Tuple[str, str]]] = None,
) -> Tuple[EmailMessage, str]:
    """Build an RFC 5322 MIME message with threading headers and attachments.

    Args:
        from_addr: Sender address.
        to_addr: Recipient address.
        body: Plain-text body.
        subject: Subject line.
        reply_to_msg_id: Optional parent Message-ID for ``In-Reply-To``.
        references: Optional space-separated ancestor Message-IDs for the
            ``References`` header. Falls back to *reply_to_msg_id*.
        attachments: Optional ``(filename, local_path)`` pairs. Unreadable
            files are skipped with a warning.

    Returns:
        Tuple of the built message and its generated ``Message-ID``.
    """
    msg = EmailMessage()
    msg["From"] = from_addr
    msg["To"] = to_addr
    msg["Subject"] = " ".join(str(subject).splitlines()) or "Encre Agent"
    if reply_to_msg_id:
        msg["In-Reply-To"] = reply_to_msg_id
    references_value = references or reply_to_msg_id
    if references_value:
        msg["References"] = references_value
    msg["Date"] = formatdate(localtime=True)
    domain = from_addr.rsplit("@", 1)[-1] if "@" in from_addr else "localhost"
    msg_id = make_msgid(domain=domain or "localhost")
    msg["Message-ID"] = msg_id
    msg.set_content(body or "")
    for filename, file_path in attachments or []:
        try:
            data = read_bytes(Path(file_path))
        except Exception as e:
            logger.warning("Failed to attach %s: %s", file_path, e)
            continue
        guessed, _encoding = mimetypes.guess_type(filename or file_path)
        if guessed and "/" in guessed:
            maintype, subtype = guessed.split("/", 1)
        else:
            maintype, subtype = "application", "octet-stream"
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)
    return msg, msg_id


# Supported image extensions for inline detection
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}


def _send_imap_id(imap: "imaplib.IMAP4") -> None:
    """Send RFC 2971 IMAP ID command identifying this client.

    Required by 163/NetEase mailbox after LOGIN: without it, every UID
    SEARCH/FETCH returns ``BYE Unsafe Login`` and disconnects.  Other
    IMAP servers either honor it silently or reject the unknown command;
    we swallow failures so non-supporting servers keep working.

    Args:
        imap: An authenticated IMAP4 connection.
    """
    _encre_version = "0"
    try:
        imap.xatom(
            "ID",
            f'("name" "encre-agent" "version" "{_encre_version}" "vendor" "Dunimd" "support-email" "dunimd@outlook.com")',
        )
    except Exception as e:  # noqa: BLE001 — best-effort, never fatal
        logger.debug("IMAP ID command not accepted: %s", e)


def _is_automated_sender(address: str, headers: dict) -> bool:
    """Return True if this email is from an automated/noreply source.

    Args:
        address: The sender's bare email address (already lower-cased works).
        headers: Mapping of header name to raw header value for the message.

    Returns:
        bool: True when the address matches a known noreply pattern or carries
        a header indicating automated/bulk mail.
    """
    addr = address.lower()
    if any(pattern in addr for pattern in _NOREPLY_PATTERNS):
        return True
    for header, check in _AUTOMATED_HEADERS.items():
        value = headers.get(header, "")
        if value and check(value):
            return True
    return False


def _as_bool(value: Any, default: bool) -> bool:
    """Coerce a config value that may arrive as a string into a boolean.

    Args:
        value: Raw config value (bool, int, or string), or ``None``.
        default: Value returned when *value* is missing or unrecognized.

    Returns:
        The coerced boolean.
    """
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off", ""}:
        return False
    return default


def _as_port(value: Any, default: int) -> int:
    """Coerce a TCP port value into a valid port number.

    Args:
        value: Raw port value (int or string), or ``None``.
        default: Port returned when *value* is missing or invalid.

    Returns:
        An integer port in ``1..65535``.
    """
    try:
        port = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return port if 1 <= port <= 65535 else default


def _resolve_email_settings(extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Resolve email connection settings from config fields and environment.

    Explicit ``config.extra`` values (the connector UI fields) take precedence
    over ambient ``EMAIL_*`` environment variables.

    Args:
        extra: The ``PlatformConfig.extra`` mapping, or ``None``.

    Returns:
        Mapping with ``address``, ``password``, ``imap_host``, ``imap_port``,
        ``smtp_host``, ``smtp_port``, ``poll_interval``, ``skip_attachments``,
        ``require_authenticated_sender`` and ``authserv_id``.
    """
    extra = extra or {}
    address = str(extra.get("address") or os.getenv("EMAIL_ADDRESS", "")).strip()
    password = str(extra.get("password") or os.getenv("EMAIL_PASSWORD", ""))
    imap_host = str(extra.get("imap_host") or os.getenv("EMAIL_IMAP_HOST", "")).strip()
    imap_port = _as_port(extra.get("imap_port"), env_int("EMAIL_IMAP_PORT", 993))
    smtp_host = str(extra.get("smtp_host") or os.getenv("EMAIL_SMTP_HOST", "")).strip()
    smtp_port = _as_port(extra.get("smtp_port"), env_int("EMAIL_SMTP_PORT", 587))
    poll_interval = max(1, env_int("EMAIL_POLL_INTERVAL", 15))
    skip_attachments = _as_bool(extra.get("skip_attachments"), False)
    if "require_authenticated_sender" in extra:
        require_authenticated_sender = _as_bool(extra.get("require_authenticated_sender"), True)
    else:
        require_authenticated_sender = not env_bool("EMAIL_TRUST_FROM_HEADER", False)
    authserv_id = str(extra.get("authserv_id") or os.getenv("EMAIL_AUTHSERV_ID", "")).strip().lower()
    return {
        "address": address,
        "password": password,
        "imap_host": imap_host,
        "imap_port": imap_port,
        "smtp_host": smtp_host,
        "smtp_port": smtp_port,
        "poll_interval": poll_interval,
        "skip_attachments": skip_attachments,
        "require_authenticated_sender": require_authenticated_sender,
        "authserv_id": authserv_id,
    }


def _dependencies_available() -> bool:
    """Return whether the email transport dependencies are available.

    Email uses only the Python standard library, so the modules needed by this
    adapter are imported unconditionally at module load; configuration
    completeness is enforced by :func:`validate_email_config`.

    Returns:
        bool: Always ``True`` when this module could be imported.
    """
    return True


def check_email_requirements() -> bool:
    """Check if environment-based email settings are available and non-blank.

    Treats blank/whitespace-only values as missing so an abandoned setup that
    left empty ``EMAIL_*`` keys in ``.env`` does not enable the platform.

    Returns:
        bool: True only when address, password, IMAP host and SMTP host are set.
    """
    settings = _resolve_email_settings()
    return all(
        [
            settings["address"],
            settings["password"].strip(),
            settings["imap_host"],
            settings["smtp_host"],
        ]
    )


def validate_email_config(config: PlatformConfig) -> bool:
    """Check whether a platform configuration carries usable email settings.

    Reads ``config.extra`` (connector UI fields) first and falls back to
    ``EMAIL_*`` environment variables.

    Args:
        config: Platform configuration to inspect.

    Returns:
        bool: True when address, password, IMAP host and SMTP host are set.
    """
    extra = getattr(config, "extra", None) or {}
    settings = _resolve_email_settings(extra)
    return all(
        [
            settings["address"],
            settings["password"].strip(),
            settings["imap_host"],
            settings["smtp_host"],
        ]
    )


def _decode_header_value(raw: str) -> str:
    """Decode an RFC 2047 encoded email header into a plain string.

    Args:
        raw: The raw header value, possibly with ``=?...?=`` encoded words.

    Returns:
        str: The decoded header text, with unknown charsets replaced.
    """
    parts = decode_header(raw)
    decoded = []
    for part, charset in parts:
        if isinstance(part, bytes):
            decoded.append(part.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(part)
    return "".join(decoded)


def _extract_text_body(msg: email_lib.message.Message) -> str:
    """Extract the plain-text body from a potentially multipart email.

    Prefers ``text/plain``; falls back to stripping tags from ``text/html``;
    attachment parts are skipped.

    Args:
        msg: A parsed email message object.

    Returns:
        str: The extracted body text, or an empty string when none is found.
    """
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            disposition = str(part.get("Content-Disposition", ""))
            # Skip attachments
            if "attachment" in disposition:
                continue
            if content_type == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(charset, errors="replace")
        # Fallback: try text/html and strip tags
        for part in msg.walk():
            content_type = part.get_content_type()
            disposition = str(part.get("Content-Disposition", ""))
            if "attachment" in disposition:
                continue
            if content_type == "text/html":
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    html = payload.decode(charset, errors="replace")
                    return _strip_html(html)
        return ""
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            text = payload.decode(charset, errors="replace")
            if msg.get_content_type() == "text/html":
                return _strip_html(text)
            return text
        return ""


def _strip_html(html: str) -> str:
    """Naive HTML tag stripper for fallback text extraction.

    Converts the most common block/line elements to newlines, decodes a handful
    of HTML entities, and collapses runs of blank lines.

    Args:
        html: Raw HTML markup.

    Returns:
        str: Plain-text approximation with normalized whitespace.
    """
    text = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
    text = re.sub(r"<p[^>]*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</p>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_email_address(raw: str) -> str:
    """Extract bare email address from 'Name <addr>' format.

    Args:
        raw: A raw ``From``/``To`` header value.

    Returns:
        str: The bare address, lower-cased (or the trimmed input if no angle
        brackets are present).
    """
    match = re.search(r"<([^>]+)>", raw)
    if match:
        return match.group(1).strip().lower()
    return raw.strip().lower()


def _domain_of(address: str) -> str:
    """Return the lowercased domain part of an email address, or ''.

    Args:
        address: A bare email address.

    Returns:
        str: The substring after the last ``@``, or ``''`` when absent.
    """
    _, _, domain = address.rpartition("@")
    return domain.strip().lower()


def _domains_aligned(a: str, b: str) -> bool:
    """Return True if two domains are equal or in an organizational
    parent/subdomain relationship (relaxed DMARC alignment).

    DMARC relaxed alignment treats ``mail.example.com`` as aligned with
    ``example.com``. We approximate organizational alignment by checking
    exact equality or that one domain is a dot-suffix of the other.

    Args:
        a: First domain string.
        b: Second domain string.

    Returns:
        bool: True when the domains are equal or one is a subdomain of the other.
    """
    a = (a or "").strip().lower().rstrip(".")
    b = (b or "").strip().lower().rstrip(".")
    if not a or not b:
        return False
    if a == b:
        return True
    return a.endswith("." + b) or b.endswith("." + a)


# Match a single "method=result" token in an Authentication-Results header,
# e.g. ``dmarc=pass`` or ``spf=fail``.
_AUTH_METHOD_RE = re.compile(r"\b(dmarc|dkim|spf)\s*=\s*([a-z]+)", re.IGNORECASE)
# Match a property value like ``header.from=example.com`` or
# ``smtp.mailfrom=user@example.com``.
_AUTH_PROP_RE = re.compile(
    r"\b(header\.from|header\.d|smtp\.mailfrom|smtp\.from|envelope-from)\s*=\s*([^\s;]+)",
    re.IGNORECASE,
)


def _verify_sender_authentication(
    msg: email_lib.message.Message,
    from_addr: str,
    *,
    authserv_id: str = "",
) -> Tuple[bool, str]:
    """Verify that the message's ``From:`` domain is authenticated.

    The ``From:`` header is attacker-controlled and is never authenticated by
    IMAP delivery, so an allowlist keyed on ``From:`` alone is trivially
    spoofable (GHSA-rxqh-5572-8m77). The only trustworthy signal is the
    ``Authentication-Results`` header that the *receiving* mail server (the one
    we IMAP into) stamps after running SPF/DKIM/DMARC. That header is prepended
    by our own server, so the topmost instance is the one we trust; any
    ``Authentication-Results`` an attacker injected into the body of their
    message sorts below it.

    Args:
        msg: The parsed email message (used to read Authentication-Results).
        from_addr: The bare ``From:`` address whose domain we authenticate.
        authserv_id: Optional authserv-id to pin the trusted header to the
            operator's own receiving server.

    Returns:
        Tuple[bool, str]: ``(authenticated, reason)``. ``authenticated`` is
        True when a DMARC pass is recorded for the From domain, or an SPF/DKIM
        pass aligned with the From domain. When no ``Authentication-Results``
        header is present at all we fail-closed with reason
        ``"no Authentication-Results header"``.
    """
    from_domain = _domain_of(from_addr)
    if not from_domain:
        return False, "missing From domain"

    # get_all preserves header order; the receiving server prepends its result,
    # so the FIRST Authentication-Results is the trusted one. We pin to the
    # configured authserv-id when provided to defend against an injected header
    # that happens to sort first.
    headers = msg.get_all("Authentication-Results") or []
    if not headers:
        return False, "no Authentication-Results header"

    trusted = None
    for raw in headers:
        value = " ".join(str(raw).split())
        if authserv_id:
            # authserv-id is the first token before the first ';'
            serv = value.split(";", 1)[0].strip().lower()
            if not _domains_aligned(serv, authserv_id) and serv != authserv_id.lower():
                continue
        trusted = value
        break
    if trusted is None:
        return False, "no Authentication-Results from trusted authserv-id"

    methods = {m.lower(): r.lower() for m, r in _AUTH_METHOD_RE.findall(trusted)}
    props = {p.lower(): v.strip().strip('"') for p, v in _AUTH_PROP_RE.findall(trusted)}

    # 1) DMARC pass is the strongest signal — DMARC already enforces From
    #    alignment, so a pass means the From domain is authenticated.
    if methods.get("dmarc") == "pass":
        return True, "dmarc=pass"

    # 2) SPF pass aligned with the From domain (the envelope/MAIL FROM domain
    #    must match the From domain).
    if methods.get("spf") == "pass":
        spf_domain = _domain_of(props.get("smtp.mailfrom", "")) or props.get("smtp.from", "") or props.get("envelope-from", "")
        spf_domain = _domain_of(spf_domain) if "@" in spf_domain else spf_domain
        if _domains_aligned(spf_domain, from_domain):
            return True, "spf=pass aligned"

    # 3) DKIM pass aligned with the From domain (the signing domain header.d
    #    must align with the From domain).
    if methods.get("dkim") == "pass":
        dkim_domain = props.get("header.d", "") or _domain_of(props.get("header.from", ""))
        if _domains_aligned(dkim_domain, from_domain):
            return True, "dkim=pass aligned"

    return False, f"authentication failed ({trusted[:120]})"


def _extract_attachments(
    msg: email_lib.message.Message,
    skip_attachments: bool = False,
) -> List[Dict[str, Any]]:
    """Extract attachment metadata and cache files locally.

    When *skip_attachments* is True, all attachment/inline parts are ignored
    (useful for malware protection or bandwidth savings). Image parts are
    cached through ``cache_image_from_bytes`` (which validates magic bytes),
    while other parts go through ``cache_document_from_bytes``.

    Args:
        msg: A parsed multipart email message.
        skip_attachments: When True, ignore every attachment/inline part.

    Returns:
        List[Dict[str, Any]]: Each entry carries ``path``, ``filename``,
        ``type`` (``"image"`` or ``"document"``) and ``media_type``.
    """
    attachments = []
    if not msg.is_multipart():
        return attachments

    for part in msg.walk():
        disposition = str(part.get("Content-Disposition", ""))
        if skip_attachments and ("attachment" in disposition or "inline" in disposition):
            continue
        if "attachment" not in disposition and "inline" not in disposition:
            continue
        # Skip text/plain and text/html body parts
        content_type = part.get_content_type()
        if content_type in {"text/plain", "text/html"} and "attachment" not in disposition:
            continue

        filename = part.get_filename()
        if filename:
            filename = _decode_header_value(filename)
        else:
            ext = part.get_content_subtype() or "bin"
            filename = f"attachment.{ext}"

        payload = part.get_payload(decode=True)
        if not payload:
            continue

        ext = Path(filename).suffix.lower()
        if ext in _IMAGE_EXTS:
            try:
                cached_path = cache_image_from_bytes(payload, ext)
            except ValueError:
                logger.debug("Skipping non-image attachment %s (invalid magic bytes)", filename)
                continue
            attachments.append(
                {
                    "path": cached_path,
                    "filename": filename,
                    "type": "image",
                    "media_type": content_type,
                }
            )
        else:
            cached_path = cache_document_from_bytes(payload, filename)
            attachments.append(
                {
                    "path": cached_path,
                    "filename": filename,
                    "type": "document",
                    "media_type": content_type,
                }
            )

    return attachments


class EmailAdapter(BasePlatformAdapter):
    """Email gateway adapter using IMAP (receive) and SMTP (send).

    The adapter connects to an IMAP server to poll an INBOX for unseen mail and
    to an SMTP server to deliver replies. It enforces sender authentication and
    an optional allowlist, threads replies using stored subject/message-id
    context, and caches attachments locally before handing them to the gateway
    core via :class:`BasePlatformAdapter` hooks.

    Attributes:
        _address: The agent's own email address (login identity).
        _password: The login secret (config or environment; never logged).
        _imap_host/_imap_port: IMAP endpoint used for receiving.
        _smtp_host/_smtp_port: SMTP endpoint used for sending.
        _poll_interval: Seconds between INBOX checks.
        _seen_uids: Deduplication set of already-processed IMAP UIDs.
        _thread_context: Per-sender reply-threading context.
    """

    # Email has no edit primitive: a progressive edit would send a new message.
    SUPPORTS_MESSAGE_EDITING = False
    splits_long_messages = False
    max_message_length = MAX_MESSAGE_LENGTH

    def __init__(self, config: PlatformConfig):
        """Initialise the email adapter from a platform configuration.

        Connection settings resolve from ``config.extra`` (connector UI fields
        ``address``/``password``/``smtp_host``/``smtp_port``/``imap_host``/
        ``imap_port``) first and fall back to the ``EMAIL_*`` environment
        variables. Host and address values are stripped because a stray space
        makes IMAP4_SSL raise an unresolvable-hostname error.

        Sender authentication is on by default and only disabled when the
        operator opts out explicitly, so a spoofable ``From:`` header is
        never silently accepted (see GHSA-rxqh-5572-8m77).

        Args:
            config: The per-platform config block; ``config.extra`` carries the
                connector fields plus ``skip_attachments``,
                ``require_authenticated_sender`` and ``authserv_id``.
        """
        super().__init__(config, Platform.EMAIL)

        extra = config.extra or {}
        settings = _resolve_email_settings(extra)
        self._address: str = settings["address"]
        self._password: str = settings["password"]
        self._imap_host: str = settings["imap_host"]
        self._imap_port: int = settings["imap_port"]
        self._smtp_host: str = settings["smtp_host"]
        self._smtp_port: int = settings["smtp_port"]
        self._poll_interval: int = settings["poll_interval"]
        self._skip_attachments: bool = settings["skip_attachments"]
        self._require_authenticated_sender: bool = settings["require_authenticated_sender"]
        self._authserv_id: str = settings["authserv_id"]

        # Track UIDs already processed during this process. The startup UID
        # watermark prevents re-processing the existing UNSEEN backlog without
        # marking the user's mailbox as read.
        self._seen_uids: set = set()
        self._seen_uids_max: int = 2000
        self._uid_validity: Optional[str] = None
        self._uid_watermark: int = 0
        self._poll_task: Optional[asyncio.Task] = None

        # Map chat_id (sender email) -> last subject + message-id for threading
        self._thread_context: Dict[str, Dict[str, str]] = {}

        logger.info("Adapter initialized for %s", self._address)

    def _trim_seen_uids(self) -> None:
        """Keep only the most recent UIDs to prevent unbounded memory growth."""
        if len(self._seen_uids) <= self._seen_uids_max:
            return
        try:
            sorted_uids = sorted(self._seen_uids, key=lambda u: int(u))
            keep = self._seen_uids_max // 2
            self._seen_uids = set(sorted_uids[-keep:])
            logger.debug("Trimmed seen UIDs to %d entries", len(self._seen_uids))
        except (ValueError, TypeError):
            self._seen_uids = set(list(self._seen_uids)[-self._seen_uids_max // 2 :])

    def _connect_smtp(self) -> smtplib.SMTP:
        """Create an SMTP connection using the adapter's configured endpoint."""
        return _smtp_connect(self._smtp_host, self._smtp_port)

    @staticmethod
    def _select_inbox(imap: imaplib.IMAP4, *, collect_highest: bool = True) -> tuple[Optional[str], int]:
        """Select INBOX and return its UIDVALIDITY and highest existing UID.

        Args:
            imap: An authenticated IMAP4 connection.
            collect_highest: When True, also run an ``UID SEARCH ALL`` to find
                the highest existing UID (an O(mailbox) operation).

        Returns:
            Tuple of the UIDVALIDITY string (when the server reports one) and
            the highest UID currently in the mailbox (``0`` when not collected
            or the mailbox is empty).
        """
        status, data = imap.select("INBOX")
        if status != "OK":
            detail = data[0].decode(errors="replace") if data and isinstance(data[0], (bytes, bytearray)) else data
            raise RuntimeError(f"IMAP SELECT INBOX failed: {detail}")
        validity: Optional[str] = None
        try:
            _typ, data = imap.response("UIDVALIDITY")
            if data and data[0]:
                raw_validity = data[0]
                validity = raw_validity.decode() if isinstance(raw_validity, (bytes, bytearray)) else str(raw_validity)
        except Exception as e:
            logger.debug("UIDVALIDITY not reported: %s", e)
        highest_uid = 0
        if collect_highest:
            status, data = imap.uid("search", None, "ALL")
            if status == "OK" and data and data[0]:
                uids = data[0].split()
                if uids:
                    try:
                        highest_uid = max(int(uid) for uid in uids)
                    except (TypeError, ValueError):
                        highest_uid = 0
        return validity, highest_uid

    @staticmethod
    def _mark_uid_seen(imap: imaplib.IMAP4, uid: bytes) -> None:
        """Best-effort mark a UID as ``\\Seen`` so the UNSEEN search stops returning it."""
        try:
            imap.uid("store", uid, "+FLAGS", "(\\Seen)")
        except Exception as e:
            logger.debug("Failed to mark UID %s seen: %s", uid, e)

    def _test_imap_connection(self) -> tuple[bool, str]:
        """Synchronously verify IMAP login and record the existing-UID watermark.

        Runs in an executor thread so the event loop stays responsive during
        network I/O.

        Returns:
            Tuple of success flag and diagnostic message.
        """
        try:
            imap = _imap_connect(self._imap_host, self._imap_port)
            try:
                imap.login(self._address, self._password)
                _send_imap_id(imap)
                validity, highest_uid = self._select_inbox(imap)
            finally:
                try:
                    imap.logout()
                except Exception:
                    pass
            if self._uid_validity is not None and validity is not None and validity != self._uid_validity:
                logger.warning("INBOX UIDVALIDITY changed; resetting UID watermark")
                self._seen_uids.clear()
                self._uid_watermark = 0
            self._uid_validity = validity
            self._uid_watermark = max(self._uid_watermark, highest_uid)
            return True, f"existing messages up to UID {self._uid_watermark} skipped"
        except Exception as e:
            return False, str(e)

    def _test_smtp_connection(self) -> tuple[bool, str]:
        """Synchronously verify SMTP login and discard the connection."""
        try:
            smtp = self._connect_smtp()
            try:
                smtp.login(self._address, self._password)
            finally:
                try:
                    smtp.quit()
                except Exception:
                    smtp.close()
            return True, "ok"
        except Exception as e:
            return False, str(e)

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Connect to the IMAP server and start polling for new messages.

        Validates configuration up front, tests IMAP and SMTP in worker threads,
        records the UID watermark for existing mail, then launches the poll loop.
        Missing configuration is recorded as a fatal, non-retryable error.

        Args:
            is_reconnect: Accepted for base-contract signature compatibility.

        Returns:
            bool: True when both connection tests pass and polling starts.
        """
        missing = [
            name
            for name, value in (
                ("EMAIL_ADDRESS", self._address),
                ("EMAIL_PASSWORD", self._password),
                ("EMAIL_IMAP_HOST", self._imap_host),
                ("EMAIL_SMTP_HOST", self._smtp_host),
            )
            if not value
        ]
        if missing:
            message = (
                "Not configured — missing " + ", ".join(missing) + ". Set it via the connector settings or EMAIL_* environment variables."
            )
            logger.error("%s", message)
            self._set_fatal_error("email_missing_configuration", message, retryable=False)
            return False

        ok, detail = await asyncio.to_thread(self._test_imap_connection)
        if not ok:
            logger.error("IMAP connection failed: %s", detail)
            return False
        logger.info("IMAP connection test passed. %s.", detail)

        ok, detail = await asyncio.to_thread(self._test_smtp_connection)
        if not ok:
            logger.error("SMTP connection failed: %s", detail)
            return False
        logger.info("SMTP connection test passed.")

        self._mark_connected()
        self._poll_task = self._spawn_task(self._poll_loop(), name="email-poll-loop")
        logger.info("Connected as %s", self._address)
        return True

    async def disconnect(self) -> None:
        """Stop polling and disconnect."""
        self._running = False
        if self._poll_task:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
            self._poll_task = None
        await self._cancel_background_tasks()
        self._mark_disconnected()

    async def _poll_loop(self) -> None:
        """Poll IMAP for new messages at regular intervals.

        Loops until ``_running`` is cleared, checking the INBOX and then sleeping
        for ``_poll_interval`` seconds. Surfaces per-iteration errors as logs so a
        single failure does not stop future polling.
        """
        while self._running:
            try:
                await self._check_inbox()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error("Poll error: %s", e)
            if not self._running:
                break
            try:
                await asyncio.sleep(self._poll_interval)
            except asyncio.CancelledError:
                raise

    async def _check_inbox(self) -> None:
        """Check INBOX for unseen messages and dispatch them.

        Runs the blocking IMAP fetch in an executor thread and dispatches each
        parsed result to :meth:`_dispatch_message`.
        """
        # Run IMAP operations in a thread to avoid blocking the event loop
        loop = asyncio.get_running_loop()
        messages = await loop.run_in_executor(None, self._fetch_new_messages)
        for msg_data in messages:
            await self._dispatch_message(msg_data)

    def _parse_fetched_message(self, uid: bytes, raw_email: bytes) -> Optional[Dict[str, Any]]:
        """Parse one raw IMAP message into the dispatch payload.

        Args:
            uid: IMAP UID of the message, used only for diagnostics.
            raw_email: Raw RFC 5322 bytes from the ``BODY.PEEK[]`` fetch.

        Returns:
            Parsed message dict, or ``None`` for automated/noreply senders that
            should be acknowledged without dispatch.
        """
        msg = email_lib.message_from_bytes(raw_email)

        sender_raw = msg.get("From", "")
        sender_addr = _extract_email_address(sender_raw)
        sender_name = _decode_header_value(sender_raw)
        # Remove email from name if present
        if "<" in sender_name:
            sender_name = sender_name.split("<")[0].strip().strip('"')

        subject = _decode_header_value(msg.get("Subject", "(no subject)"))
        message_id = msg.get("Message-ID", "")
        in_reply_to = msg.get("In-Reply-To", "")
        references = msg.get("References", "")
        # Skip automated/noreply senders before any processing
        msg_headers = dict(msg.items())
        if _is_automated_sender(sender_addr, msg_headers):
            logger.debug("Skipping automated sender: %s", sender_addr)
            return None

        # Verify the From: domain is authenticated (SPF/DKIM/DMARC)
        # while the raw message — and its trusted
        # Authentication-Results header — is still in scope. The
        # verdict is consumed at dispatch where authorization is
        # decided. From: is attacker-controlled, so this is the only
        # place a spoof can be caught (GHSA-rxqh-5572-8m77).
        sender_authenticated, auth_reason = _verify_sender_authentication(msg, sender_addr, authserv_id=self._authserv_id)

        body = _extract_text_body(msg)
        attachments = _extract_attachments(msg, skip_attachments=self._skip_attachments)

        return {
            "uid": uid,
            "sender_addr": sender_addr,
            "sender_name": sender_name,
            "subject": subject,
            "message_id": message_id,
            "in_reply_to": in_reply_to,
            "references": references,
            "body": body,
            "attachments": attachments,
            "date": msg.get("Date", ""),
            "sender_authenticated": sender_authenticated,
            "auth_reason": auth_reason,
        }

    def _fetch_new_messages(self) -> List[Dict[str, Any]]:
        """Fetch new (unseen) messages from IMAP. Runs in executor thread.

        Returns:
            List[Dict[str, Any]]: One dict per fetched message carrying sender,
            subject, body, attachments, threading headers and the
            ``sender_authenticated`` verdict.
        """
        results = []
        try:
            imap = _imap_connect(self._imap_host, self._imap_port)
            try:
                imap.login(self._address, self._password)
                _send_imap_id(imap)
                validity, _highest = self._select_inbox(imap, collect_highest=False)
                if validity is not None and self._uid_validity is not None and validity != self._uid_validity:
                    logger.warning("INBOX UIDVALIDITY changed; resetting UID watermark")
                    self._seen_uids.clear()
                    self._uid_watermark = 0
                if validity is not None:
                    self._uid_validity = validity

                status, data = imap.uid("search", None, "UNSEEN")
                if status != "OK" or not data or not data[0]:
                    return results

                for uid in data[0].split():
                    if uid in self._seen_uids:
                        continue
                    try:
                        uid_num = int(uid)
                    except (TypeError, ValueError):
                        logger.warning("Non-numeric IMAP UID %r, skipping", uid)
                        continue
                    # Skip the backlog that existed at connect time so startup
                    # never floods the agent with historical unread mail.
                    if uid_num <= self._uid_watermark:
                        continue

                    # BODY.PEEK[] neither marks the message \Seen nor depends on
                    # the server's seen-flag behaviour; we set \Seen explicitly
                    # only after the message has been parsed successfully.
                    status, msg_data = imap.uid("fetch", uid, "(BODY.PEEK[])")
                    if status != "OK":
                        continue

                    # IMAP fetch can return unexpected structures (e.g. a
                    # single bytes item instead of a list of tuples). Guard
                    # against IndexError / TypeError so one malformed response
                    # does not abort the batch; the UID is not marked seen, so
                    # it can be retried on the next poll.
                    try:
                        raw_email = msg_data[0][1]
                    except (IndexError, TypeError):
                        logger.warning(
                            "Unexpected IMAP response structure for UID %s, skipping",
                            uid,
                        )
                        continue
                    if not isinstance(raw_email, (bytes, bytearray)):
                        logger.warning("Non-bytes IMAP payload for UID %s, skipping", uid)
                        continue
                    try:
                        parsed = self._parse_fetched_message(bytes(uid), bytes(raw_email))
                    except Exception as e:
                        logger.warning("Failed to parse UID %s: %s", uid, e)
                        parsed = None
                    self._seen_uids.add(uid)
                    self._trim_seen_uids()
                    self._mark_uid_seen(imap, uid)
                    if parsed is not None:
                        results.append(parsed)
            finally:
                try:
                    imap.logout()
                except Exception:
                    pass
        except Exception as e:
            logger.error("IMAP fetch error: %s", e)
        return results

    @staticmethod
    def _allow_all_senders() -> bool:
        """Return True when the operator opted into accepting any sender.

        Mirrors the gateway authz allow-all resolution: the per-platform
        EMAIL_ALLOW_ALL_USERS flag or the global GATEWAY_ALLOW_ALL_USERS flag.
        When either is set, sender identity is moot, so the From: authentication
        gate is skipped.

        Returns:
            bool: True when allow-all is enabled via either env flag.
        """
        truthy = {"true", "1", "yes"}
        return (
            os.getenv("EMAIL_ALLOW_ALL_USERS", "").strip().lower() in truthy
            or os.getenv("GATEWAY_ALLOW_ALL_USERS", "").strip().lower() in truthy
        )

    @staticmethod
    def _allowlist_in_effect() -> bool:
        """Return True when a sender allowlist gates email access.

        Authorization keys on the From: address only when an allowlist is
        configured — the per-platform EMAIL_ALLOWED_USERS or the global
        GATEWAY_ALLOWED_USERS. When neither is set the gateway default-denies
        every sender regardless, so the spoofable From: identity grants nothing
        and the authentication gate is unnecessary.

        Returns:
            bool: True when an allowlist is configured via either env flag.
        """
        return bool(os.getenv("EMAIL_ALLOWED_USERS", "").strip() or os.getenv("GATEWAY_ALLOWED_USERS", "").strip())

    async def _dispatch_message(self, msg_data: Dict[str, Any]) -> None:
        """Convert a fetched email into a MessageEvent and dispatch it.

        Applies the full authorization pipeline before building a
        :class:`MessageEvent`: drops self-messages and automated senders, honors
        the sender allowlist and the allow-all opt-out, and rejects senders whose
        ``From:`` domain failed authentication when an allowlist is in effect.
        Then it derives the message type from attachments, records thread context
        and hands the event to ``handle_message``.

        Args:
            msg_data: A parsed-message dict from :meth:`_fetch_new_messages`.
        """
        sender_addr = msg_data["sender_addr"]

        # Skip self-messages
        if sender_addr == self._address.lower():
            return

        # Never reply to automated senders
        if _is_automated_sender(sender_addr, {}):
            logger.debug("Dropping automated sender at dispatch: %s", sender_addr)
            return

        # Skip senders not in EMAIL_ALLOWED_USERS — prevents the adapter
        # from creating a MessageEvent (and thus thread context) for senders
        # that the gateway will never authorize.  Without this early guard,
        # a race between dispatch and authorization can result in the adapter
        # sending a reply even though the handler returned None.
        allowed_raw = os.getenv("EMAIL_ALLOWED_USERS", "").strip()
        if not allowed_raw:
            if os.getenv("EMAIL_ALLOW_ALL_USERS", "").strip().lower() not in {"true", "1", "yes"} and (
                os.getenv("GATEWAY_ALLOW_ALL_USERS", "").strip().lower() not in {"true", "1", "yes"}
            ):
                logger.debug(
                    "Dropping sender at dispatch — EMAIL_ALLOWED_USERS is unset and open access is not opted in: %s",
                    sender_addr,
                )
                return
        else:
            allowed = {addr.strip().lower() for addr in allowed_raw.split(",") if addr.strip()}
            if sender_addr.lower() not in allowed:
                logger.debug("Dropping non-allowlisted sender at dispatch: %s", sender_addr)
                return

        # Reject spoofed senders. The allowlist (and the gateway's own authz)
        # key on sender_addr, which comes straight from the attacker-controlled
        # From: header — so an attacker can forge From: an-allowlisted@addr to
        # get authorized (GHSA-rxqh-5572-8m77). This only matters when an
        # allowlist is actually being used to GRANT access: if no allowlist is
        # configured the gateway default-denies everyone anyway, and if allow-all
        # is on the operator already accepts any sender. So enforce From:
        # authentication exactly when an allowlist is in effect and allow-all is
        # off. Fail-closed: an unauthenticated From: is dropped before it can be
        # matched against the allowlist.
        if (
            self._require_authenticated_sender
            and self._allowlist_in_effect()
            and not self._allow_all_senders()
            and not msg_data.get("sender_authenticated", False)
        ):
            logger.warning(
                "Dropping sender with unauthenticated From: %s (%s). "
                "If your mail server does not stamp Authentication-Results, set "
                "platforms.email.require_authenticated_sender: false (or "
                "EMAIL_TRUST_FROM_HEADER=true) to accept the risk.",
                sender_addr,
                msg_data.get("auth_reason", "no verdict"),
            )
            return

        subject = msg_data["subject"]
        body = msg_data["body"].strip()
        attachments = msg_data["attachments"]

        # Build message text: include subject as context
        text = body
        if subject and not subject.lower().startswith("re:"):
            text = f"[Subject: {subject}]\n\n{body}"

        # Determine message type and media
        media_urls = []
        media_types = []
        msg_type = MessageType.TEXT

        for att in attachments:
            media_urls.append(att["path"])
            media_types.append(att["media_type"])
            if att["type"] == "image" and msg_type == MessageType.TEXT:
                msg_type = MessageType.PHOTO
            elif att["type"] == "document":
                # Document wins over PHOTO for mixed attachments: run.py's
                # image handling keys off the per-path image/* mime type
                # regardless of message_type, but document-context injection
                # gates strictly on MessageType.DOCUMENT — so DOCUMENT is the
                # only classification that surfaces both.
                msg_type = MessageType.DOCUMENT

        # Store thread context for reply threading
        self._thread_context[sender_addr] = {
            "subject": subject,
            "message_id": msg_data["message_id"],
            "references": msg_data.get("references", ""),
        }

        source = self.build_source(
            chat_id=sender_addr,
            chat_name=msg_data["sender_name"] or sender_addr,
            chat_type="dm",
            user_id=sender_addr,
            user_name=msg_data["sender_name"] or sender_addr,
        )

        event = MessageEvent(
            text=text or "(empty email)",
            message_type=msg_type,
            source=source,
            message_id=msg_data["message_id"],
            media_urls=media_urls,
            media_types=media_types,
            reply_to_message_id=msg_data["in_reply_to"] or None,
        )

        logger.info("New message from %s: %s", sender_addr, subject)
        await self.handle_message(event)

    async def _deliver(
        self,
        to_addr: str,
        body: str,
        reply_to_msg_id: Optional[str],
        attachments: List[Tuple[str, str]],
    ) -> SendResult:
        """Deliver one message on a worker thread and classify failures.

        Args:
            to_addr: Recipient address.
            body: Plain-text body.
            reply_to_msg_id: Optional Message-ID to thread under.
            attachments: ``(filename, local_path)`` pairs to attach.

        Returns:
            SendResult: Success flag plus generated Message-ID, or a classified
            error.
        """
        try:
            message_id = await asyncio.to_thread(self._send_now, to_addr, body, reply_to_msg_id, attachments)
            return SendResult(success=True, message_id=message_id)
        except Exception as e:
            logger.error("Send failed to %s: %s", to_addr, e)
            kind = classify_send_error(exc=e)
            return SendResult(
                success=False,
                error=str(e),
                retryable=kind in {"transient", "rate_limited"},
                error_kind=kind,
            )

    def _send_now(
        self,
        to_addr: str,
        body: str,
        reply_to_msg_id: Optional[str],
        attachments: List[Tuple[str, str]],
    ) -> str:
        """Build a threaded reply and deliver it over SMTP (worker thread).

        Args:
            to_addr: Recipient address.
            body: Plain-text body.
            reply_to_msg_id: Optional Message-ID to thread under.
            attachments: ``(filename, local_path)`` pairs to attach.

        Returns:
            str: The generated Message-ID of the sent mail.
        """
        ctx = self._thread_context.get(to_addr, {})
        subject = ctx.get("subject") or "Encre Agent"
        if not subject.lower().startswith("re:"):
            subject = f"Re: {subject}"
        original_msg_id = reply_to_msg_id or ctx.get("message_id")
        thread_refs: List[str] = []
        for token in ctx.get("references", "").split():
            if token.startswith("<") and token not in thread_refs:
                thread_refs.append(token)
        if original_msg_id and original_msg_id not in thread_refs:
            thread_refs.append(original_msg_id)
        references = " ".join(thread_refs) if thread_refs else None
        msg, msg_id = _build_email_message(
            self._address,
            to_addr,
            body,
            subject=subject,
            reply_to_msg_id=original_msg_id,
            references=references,
            attachments=attachments,
        )
        _smtp_deliver(self._smtp_host, self._smtp_port, self._address, self._password, msg)
        logger.info("Sent message to %s (subject: %s)", to_addr, subject)
        return msg_id

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an email reply to the given address.

        Runs the blocking SMTP send in an executor thread and wraps the outcome
        in a :class:`SendResult`.

        Args:
            chat_id: Recipient email address.
            content: Plain-text body of the reply.
            reply_to: Optional original Message-ID to set as In-Reply-To.
            metadata: Optional metadata (accepted for the base contract).

        Returns:
            SendResult: Success flag plus the generated Message-ID, or an error
            string on failure.
        """
        return await self._deliver(chat_id, content, reply_to, [])

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an image as a MIME attachment or as a link in the body.

        A local path is attached with a MIME type guessed from its filename;
        a remote URL is included as a link because fetching arbitrary remote
        content would require SSRF validation and a download budget.

        Args:
            chat_id: Recipient address.
            image_url: Local image path or remote URL.
            caption: Optional caption prepended to the body.
            reply_to: Optional Message-ID to thread under.
            metadata: Optional metadata (accepted for the base contract).

        Returns:
            SendResult: Result of the underlying delivery.
        """
        path = Path(image_url)
        if path.is_file():
            return await self._deliver(chat_id, caption or "", reply_to, [(path.name, str(path))])
        text = caption or ""
        text += f"\n\nImage: {image_url}"
        return await self.send(chat_id, text.strip(), reply_to, metadata)

    async def send_document(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send a file as an email attachment.

        Args:
            chat_id: Recipient address.
            file_path: Local path of the file to attach.
            caption: Optional body text.
            file_name: Optional override for the attachment filename.
            reply_to: Optional Message-ID to thread under.
            **kwargs: Extra base-class keyword arguments (ignored).

        Returns:
            SendResult: Success flag plus generated Message-ID, or error string.
        """
        path = Path(file_path)
        if not path.is_file():
            return SendResult(
                success=False,
                error=f"File not found: {file_path}",
                retryable=False,
                error_kind="not_found",
            )
        return await self._deliver(chat_id, caption or "", reply_to, [(file_name or path.name, str(path))])

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Return basic info about the email chat.

        Args:
            chat_id: Sender email address used as the chat identifier.

        Returns:
            Dict[str, Any]: A small dict with name, type, chat_id and subject.
        """
        ctx = self._thread_context.get(chat_id, {})
        return {
            "name": chat_id,
            "type": "dm",
            "chat_id": chat_id,
            "subject": ctx.get("subject", ""),
        }


async def _standalone_send(
    pconfig,
    chat_id,
    message,
    *,
    thread_id=None,
    media_files=None,
    force_document=False,
):
    """Out-of-process Email delivery via SMTP (one-shot).

    Uses the same settings resolution and MIME builder as :class:`EmailAdapter`
    so ``config.extra`` connector fields and ``EMAIL_*`` environment variables
    behave identically in both paths.

    Args:
        pconfig: Platform configuration object; ``extra`` carries the connector
            fields and ``EMAIL_*`` env vars act as fallbacks.
        chat_id: Recipient address.
        message: Plain-text body to send.
        thread_id: Optional parent Message-ID (``<...>``) used for threading.
        media_files: Optional media file list (unused for plain-text delivery).
        force_document: Optional flag (unused for plain-text delivery).

    Returns:
        dict: ``{"success": True, "platform": "email", "chat_id": ...}`` on
        success, or ``{"error": ...}`` when misconfigured or sending fails.
    """
    extra = getattr(pconfig, "extra", None) or {}
    settings = _resolve_email_settings(extra)
    missing = [
        name
        for name, value in (
            ("EMAIL_ADDRESS", settings["address"]),
            ("EMAIL_PASSWORD", settings["password"]),
            ("EMAIL_SMTP_HOST", settings["smtp_host"]),
        )
        if not value
    ]
    if missing:
        return {"error": "Email not configured (missing " + ", ".join(missing) + ")"}

    reply_to = thread_id if isinstance(thread_id, str) and thread_id.strip().startswith("<") else None
    try:
        msg, _msg_id = _build_email_message(
            settings["address"],
            chat_id,
            message or "",
            subject="Encre Agent",
            reply_to_msg_id=reply_to,
        )
        await asyncio.to_thread(
            _smtp_deliver,
            settings["smtp_host"],
            settings["smtp_port"],
            settings["address"],
            settings["password"],
            msg,
        )
        return {"success": True, "platform": "email", "chat_id": chat_id}
    except Exception as e:
        return {"error": f"Email send failed: {e}"}


def _build_adapter(config):
    """Factory wrapper that constructs EmailAdapter from a PlatformConfig.

    Args:
        config: The platform configuration object.

    Returns:
        EmailAdapter: A freshly constructed adapter instance.
    """
    return EmailAdapter(config)
