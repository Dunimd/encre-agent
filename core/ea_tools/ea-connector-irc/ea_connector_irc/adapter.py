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

"""IRC platform adapter for Encre Agent's IM gateway.

This module is one of the vendor adapters under the gateway platform layer.
It is dependency-free: the IRC protocol (RFC 1459 / RFC 2812) is implemented
directly on top of Python's standard-library asyncio sockets, so no
third-party IRC client is required to run the platform.  The adapter speaks
IRC over a single TCP (optionally TLS) socket and intentionally implements
only the core protocol -- CAP/SASL negotiation and IRCv3 extensions are not
negotiated.

Inbound, the receive loop reads CRLF-delimited protocol lines, answers PING
with PONG, watches for the ``001`` RPL_WELCOME reply that completes
registration, routes PRIVMSG traffic into
:class:`encre.pluginapi.gateway.MessageEvent` objects, and schedules an
exponential-backoff reconnect when an established connection drops.  Outbound,
agent text is stripped of markdown, split by byte count to respect the IRC
512-byte line limit (510 bytes of payload plus CRLF), sanitized against
command injection, and sent as separate PRIVMSGs paced to stay clear of server
flood limits.

Configuration reads the environment first and falls back to the config
``extra`` mapping, so ``config.yaml`` and exported environment variables can
both drive the platform and environment always wins.  Recognised variables:
``IRC_SERVER``, ``IRC_PORT``, ``IRC_NICKNAME``, ``IRC_CHANNEL``,
``IRC_USE_TLS``, ``IRC_SERVER_PASSWORD``, ``IRC_NICKSERV_PASSWORD``,
``IRC_ALLOWED_USERS``/``IRC_ALLOW_ALL_USERS``, ``IRC_HOME_CHANNEL``, and
``IRC_HOME_CHANNEL_NAME``.

Example ``config.yaml``::

    gateway:
      platforms:
        irc:
          enabled: true
          extra:
            server: irc.libera.chat
            port: 6697
            nickname: encre-bot
            channel: "#encre"
            use_tls: true
            server_password: ""
            nickserv_password: ""
            allowed_users: []
            max_message_length: 450

Access control: ``allow_all_users: true`` allows every nick; otherwise a
non-empty ``allowed_users`` list restricts senders to those nicks
(case-insensitively).  When neither is configured, open access is the
default (matching the historical behaviour for installs without an
allow-list).  An explicit ``allow_all_users: false`` with an empty allow-list
denies every sender, which is what the interactive setup wizard writes.

Registration is stateful: the adapter waits for ``001`` before considering
itself joined, claims a scoped lock on ``server:nick`` so two profiles cannot
share one IRC identity, recovers from nick collisions (``433``) by retrying
with an incremented suffix, and fails fast on permanent registration errors
(``432``, ``464``, ``465``).  Channel messages must address the bot explicitly
(``nick:`` or ``nick,``) before they are answered.

Public API:
    * :class:`IRCAdapter` -- the adapter contract implementation.
    * :func:`check_requirements`, :func:`validate_config`,
      :func:`is_connected` -- readiness and configuration probes.
    * :func:`_env_enablement` -- environment seed for config loading.
    * :func:`_standalone_send` -- out-of-process delivery for callers with
      no live adapter instance.
"""

import asyncio
import os
import random
import re
import ssl
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from encre.pluginapi import Platform
from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageEvent,
    MessageType,
    SendResult,
    acquire_scoped_lock,
    classify_send_error,
    platform_registry,
    release_scoped_lock,
)
from encre.pluginapi.system import get_logger
from encre.pluginapi.system import (
    get_env_value,
    print_header,
    print_info,
    print_success,
    print_warning,
    prompt,
    prompt_yes_no,
    save_env_value,
)

logger = get_logger(__name__)

# RFC 2812 caps a protocol line at 512 bytes including CRLF.
_MAX_IRC_LINE_BYTES = 512
_IRC_LINE_TERMINATOR_BYTES = 2
_MAX_NICK_COLLISIONS = 5
_REGISTRATION_TIMEOUT_SECONDS = 30.0
_CONNECT_TIMEOUT_SECONDS = 30.0
_LINE_PACING_SECONDS = 0.3
_RECONNECT_BASE_DELAY = 2.0
_RECONNECT_MAX_DELAY = 60.0
_RECONNECT_JITTER = 0.2

# -- IRC protocol helpers --
# Minimal RFC 1459 / RFC 2812 line parsing shared by the adapter and the
# standalone sender, so both interpret the wire format identically.


def _parse_irc_message(raw: str) -> dict:
    """Split one raw IRC protocol line into its protocol components.

    IRC lines have an optional ``:prefix``, a command, space-separated
    parameters, and a single optional trailing parameter introduced by `` :``.
    The trailing form is what carries PRIVMSG bodies, because message text
    may itself contain spaces and must not be word-split.

    Args:
        raw: One protocol line with the CRLF terminator already removed.

    Returns:
        Dict with three keys: ``prefix`` (empty string when the line is
        unprefixed, which is common for commands we send), ``command``, and
        ``params`` (list; the trailing parameter, if present, is appended
        last so it keeps its internal whitespace intact, including an empty
        trailing parameter).
    """
    prefix = ""
    trailing = ""
    has_trailing = False

    if raw.startswith(":"):
        try:
            prefix, raw = raw[1:].split(" ", 1)
        except ValueError:
            prefix = raw[1:]
            raw = ""

    if " :" in raw:
        raw, trailing = raw.split(" :", 1)
        has_trailing = True

    parts = raw.split()
    command = parts[0] if parts else ""
    params = parts[1:] if len(parts) > 1 else []
    if has_trailing:
        params.append(trailing)

    return {"prefix": prefix, "command": command, "params": params}


def _extract_nick(prefix: str) -> str:
    """Extract the nickname from an IRC source prefix ``nick!user@host``."""
    return prefix.split("!")[0] if "!" in prefix else prefix


def _strip_irc_control_chars(text: str) -> str:
    """Strip IRC line terminators and the NUL byte from ``text``.

    IRC commands are CRLF-delimited, so a bare ``\\r`` or ``\\n`` in user
    content lets an attacker inject arbitrary IRC commands (CTCP, JOIN,
    KICK).  ``\\x00`` is a protocol-illegal byte.  Everything else is valid in
    PRIVMSG payloads, so only these three bytes are rewritten.

    Args:
        text: Untrusted text destined for an IRC protocol field.

    Returns:
        The input with ``\\r`` and ``\\n`` replaced by spaces and ``\\x00``
        removed.
    """
    return text.replace("\r", " ").replace("\n", " ").replace("\x00", "")


def _is_safe_irc_token(value: str) -> bool:
    """Return True when ``value`` can be used as a single IRC protocol token."""
    if not value:
        return False
    return not any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in value)


def _is_irc_channel(target: str) -> bool:
    """Report whether ``target`` is an IRC channel rather than a nick.

    Channel names are identified by the RFC 2812 channel prefix characters
    ``#``, ``&``, ``+`` and ``!``.  The latter two cover network-specific
    channel prefix modes.
    """
    return bool(target) and target[0] in "#&+!"


def _strip_markdown(text: str) -> str:
    """Downgrade markdown to plain text for an IRC client."""
    # Emphasis markers are dropped and only the wrapped text survives.
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    # Italic markers; the second pattern needs word boundaries so that
    # a snake_case identifier is not misread as italic text.
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    text = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"\1", text)
    # Inline code backticks are dropped and the code body stays.
    text = re.sub(r"`(.+?)`", r"\1", text)
    # Fence lines are dropped so the code body survives inline.
    text = re.sub(r"```\w*\n?", "", text)
    # Images keep only the URL.  This must run before the link rule below:
    # both patterns match ``![alt](url)`` and matching links first would
    # consume the image form and lose its URL entirely.
    text = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r"\2", text)
    # Links keep the label plus the URL in parentheses.
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
    return text


def _parse_positive_int(value: Any, default: int) -> int:
    """Parse a positive integer config value, falling back to *default*."""
    if value is None:
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def _resolve_max_message_length(extra: Any) -> int:
    """Resolve the outbound per-line character cap for IRC.

    The configured value is applied on top of the protocol byte limit, so it
    can only ever shrink the effective cap.  The registry entry is a fallback
    for installs that set the limit there rather than in the platform config.
    """
    raw = extra.get("max_message_length") if isinstance(extra, dict) else None
    if raw is None:
        entry = platform_registry.get("irc")
        if entry is not None and getattr(entry, "max_message_length", 0):
            raw = entry.max_message_length
    return _parse_positive_int(raw, 450)


def _split_irc_lines(content: str, target: str, max_message_length: int) -> List[str]:
    """Split outbound text into PRIVMSG lines that respect the IRC limits.

    IRC caps a line at 512 bytes including CRLF, so the effective text budget
    is 510 minus the byte length of ``PRIVMSG <target> :``.  The configured
    max length is applied as a second, tighter character cap.  Markdown is
    stripped and control characters are neutralized before byte accounting.

    Returns:
        Ordered list of sendable lines.  Blank paragraphs are dropped.  An
        empty list is returned when the content is empty after normalization
        or when *target* leaves no room for payload.
    """
    normalized = content.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    stripped = _strip_markdown(normalized)
    target_text = target or ""
    overhead = len(f"PRIVMSG {target_text} :".encode("utf-8")) + _IRC_LINE_TERMINATOR_BYTES
    max_bytes = (_MAX_IRC_LINE_BYTES - _IRC_LINE_TERMINATOR_BYTES) - overhead
    if max_bytes <= 0:
        return []
    user_limit = _parse_positive_int(max_message_length, 450)
    limit = min(user_limit, max_bytes)

    lines: List[str] = []
    for paragraph in stripped.split("\n"):
        paragraph = _strip_irc_control_chars(paragraph).strip()
        if not paragraph:
            continue
        while paragraph:
            if len(paragraph.encode("utf-8")) <= limit:
                lines.append(paragraph)
                break
            # Binary search for the largest character prefix that fits in
            # the byte budget, so a multibyte character never straddles it.
            low, high = 1, len(paragraph)
            best = 0
            while low <= high:
                mid = (low + high) // 2
                if len(paragraph[:mid].encode("utf-8")) <= limit:
                    best = mid
                    low = mid + 1
                else:
                    high = mid - 1
            if best == 0:
                # A single codepoint exceeds the remaining byte budget; drop
                # it rather than emitting an oversized protocol line.
                paragraph = paragraph[1:].lstrip()
                continue
            split_at = best
            # Prefer breaking at a word boundary, but not so early that the
            # resulting chunk would be a stub fragment.
            space = paragraph.rfind(" ", 0, split_at)
            if space > split_at // 3:
                split_at = space
            chunk = paragraph[:split_at].rstrip()
            if chunk:
                lines.append(chunk)
            paragraph = paragraph[split_at:].lstrip()
    return lines


def _parse_bool_value(value: Any, default: Optional[bool] = False) -> Optional[bool]:
    """Parse a boolean-ish config value, returning *default* when unset."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    if text == "":
        return default
    return default


def _parse_allowlist(value: Any) -> List[str]:
    """Normalize an IRC allow-list config value into a list of non-empty nicks."""
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    return [item.strip() for item in str(value).split(",") if item.strip()]


# -- IRC Adapter --


class IRCAdapter(BasePlatformAdapter):
    """Async IRC adapter implementing the base platform adapter contract.

    Instantiated by the adapter factory registered at the bottom of this
    module and driven by the gateway runner.  It owns one TCP (optionally
    TLS) socket for the lifetime of a connection: the same writer is used to
    send registration commands and PRIVMSGs, and the same reader feeds
    :meth:`_receive_loop`.

    Invariants:
        * Sending PRIVMSG requires registration to have completed (``001``).
        * ``_current_nick`` is the nick the server reports we hold, not
          necessarily the configured ``nickname``.
        * ``_allowed_users_lower`` is always lower-cased because IRC nick
          identity is case-insensitive.
        * Editing is not supported (``SUPPORTS_MESSAGE_EDITING = False``), so
          the stream consumer buffers output and calls :meth:`send` once
          instead of duplicating previews as new messages.
    """

    SUPPORTS_MESSAGE_EDITING = False
    splits_long_messages = True

    def __init__(self, config, **kwargs):
        """Resolve configuration and initialize adapter state.

        Construction performs no I/O.  Connection settings read the
        environment first and fall back to ``config.extra``; the allow-list
        reads the environment first as well, then ``config.extra``.
        """
        platform = Platform("irc")
        super().__init__(config=config, platform=platform)

        extra = getattr(config, "extra", {}) or {}

        self.server = str(extra.get("server") or os.getenv("IRC_SERVER") or "").strip()
        try:
            self.port = int(extra.get("port") or os.getenv("IRC_PORT") or 6697)
        except (ValueError, TypeError):
            self.port = 6697
        self.nickname = str(extra.get("nickname") or os.getenv("IRC_NICKNAME") or "encre-bot").strip()
        self.channel = str(extra.get("channel") or os.getenv("IRC_CHANNEL") or "").strip()

        env_tls = os.getenv("IRC_USE_TLS")
        if env_tls is not None and env_tls.strip() != "":
            self.use_tls = bool(_parse_bool_value(env_tls, True))
        else:
            self.use_tls = bool(_parse_bool_value(extra.get("use_tls", True), True))

        self.server_password = str(extra.get("server_password") or os.getenv("IRC_SERVER_PASSWORD") or "")
        self.nickserv_password = str(extra.get("nickserv_password") or os.getenv("IRC_NICKSERV_PASSWORD") or "")

        # Allow-list: env overrides config.extra when explicitly set (even as
        # an empty string written by the setup wizard for deny-all mode).
        env_allowed = os.getenv("IRC_ALLOWED_USERS")
        raw_allowed = env_allowed if env_allowed is not None else extra.get("allowed_users")
        self.allowed_users: List[str] = _parse_allowlist(raw_allowed)
        self._allowed_users_lower: set[str] = {u.lower() for u in self.allowed_users}
        env_allow_all = os.getenv("IRC_ALLOW_ALL_USERS")
        if env_allow_all is not None and env_allow_all.strip() != "":
            self._allow_all_users: Optional[bool] = _parse_bool_value(env_allow_all, None)
        else:
            self._allow_all_users = _parse_bool_value(extra.get("allow_all_users"), None)

        self.max_message_length = _resolve_max_message_length(extra)

        # Runtime connection state, populated by connect() and cleared by
        # disconnect().
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None
        self._recv_task: Optional[asyncio.Task] = None
        self._reconnect_task: Optional[asyncio.Task] = None
        self._lock_key: Optional[str] = None
        self._closing = False
        self._current_nick = self.nickname
        self._registered = False
        self._registration_event = asyncio.Event()
        self._registration_error: Optional[Tuple[str, str, bool]] = None
        self._nick_retry_count = 0

    @property
    def name(self) -> str:
        """Canonical platform name used for routing and logging."""
        return "IRC"

    # -- Allow-list policy --

    def _is_user_allowed(self, nick: str) -> bool:
        """Apply the configured allow-list policy to an inbound nick."""
        if self._allow_all_users is True:
            return True
        if self._allowed_users_lower:
            return nick.lower() in self._allowed_users_lower
        if self._allow_all_users is False:
            return False
        # Neither an allow-list nor an explicit allow_all decision: open
        # access, matching the historical behaviour for unconfigured installs.
        return True

    # -- Connection lifecycle --

    def _release_lock(self) -> None:
        """Release the scoped identity lock if this adapter holds it."""
        key = self._lock_key
        if key:
            self._lock_key = None
            try:
                release_scoped_lock("irc", key)
            except Exception as exc:  # pragma: no cover - defensive boundary
                logger.debug("IRC: failed to release lock %s: %s", key, exc)

    def _validate_connection_config(self) -> Optional[Tuple[str, str, bool]]:
        """Validate static configuration before dialing."""
        if not self.server or not self.channel:
            return ("config_missing", "IRC_SERVER and IRC_CHANNEL must be set", False)
        if not _is_safe_irc_token(self.server):
            return ("config_missing", "IRC_SERVER contains illegal characters", False)
        if not _is_safe_irc_token(self.nickname):
            return ("config_missing", "IRC_NICKNAME contains illegal characters", False)
        channel_parts = [part.strip() for part in self.channel.split(",")]
        if any(not _is_safe_irc_token(part) for part in channel_parts):
            return ("config_missing", "IRC_CHANNEL contains illegal characters", False)
        return None

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Dial the IRC server, register, and join the configured channel.

        Claims the scoped ``server:nick`` identity lock, opens the socket,
        performs the PASS/NICK/USER handshake, waits for ``001``, optionally
        identifies with NickServ, and joins the configured channel.  Any
        failure releases the lock and tears down the socket; permanent
        failures are recorded via :meth:`_set_fatal_error`.
        """
        if self.server and self.channel and self.running and self._registered and self._writer and not self._writer.is_closing():
            return True

        config_error = self._validate_connection_config()
        if config_error is not None:
            code, message, retryable = config_error
            logger.error("IRC: %s", message)
            self._set_fatal_error(code, message, retryable=retryable)
            return False

        if not self._lock_key:
            lock_key = f"{self.server}:{self.nickname}"
            if not acquire_scoped_lock("irc", lock_key):
                logger.error("IRC: %s@%s already in use by another profile", self.nickname, self.server)
                self._set_fatal_error("lock_conflict", "IRC identity in use by another profile", retryable=False)
                return False
            self._lock_key = lock_key

        self._closing = False
        try:
            ok, error = await self._try_dial()
        except asyncio.CancelledError:
            await self._close_connection()
            self._release_lock()
            raise
        if not ok:
            await self._close_connection()
            self._release_lock()
            if error is not None:
                code, message, retryable = error
                logger.error("IRC: connection failed [%s]: %s", code, message)
                self._set_fatal_error(code, message, retryable=retryable)
            return False

        self._mark_connected()
        logger.info("IRC: connected to %s:%s as %s, joined %s", self.server, self.port, self._current_nick, self.channel)
        return True

    async def _try_dial(self) -> Tuple[bool, Optional[Tuple[str, str, bool]]]:
        """Run one dial + registration attempt, converting exceptions to errors."""
        try:
            return await self._dial_and_register()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # pragma: no cover - defensive boundary
            logger.debug("IRC: dial attempt raised", exc_info=True)
            return False, ("connect_failed", str(exc), True)

    async def _dial_and_register(self) -> Tuple[bool, Optional[Tuple[str, str, bool]]]:
        """Open one socket and complete registration + JOIN."""
        ssl_ctx = ssl.create_default_context() if self.use_tls else None
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.server, self.port, ssl=ssl_ctx),
                timeout=_CONNECT_TIMEOUT_SECONDS,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("IRC: failed to connect to %s:%s — %s", self.server, self.port, exc)
            return False, ("connect_failed", str(exc), True)

        self._registered = False
        self._current_nick = self.nickname
        self._registration_error = None
        self._nick_retry_count = 0
        self._registration_event = asyncio.Event()

        # Registration handshake.  Order is mandated by the protocol: the
        # password must precede the nick, and the nick must precede the user.
        try:
            if self.server_password:
                await self._send_raw(f"PASS {_strip_irc_control_chars(self.server_password)}")
            await self._send_raw(f"NICK {self.nickname}")
            await self._send_raw(f"USER {self.nickname} 0 * :Encre Agent")
        except Exception as exc:
            logger.warning("IRC: failed to send registration commands: %s", exc)
            return False, ("connect_failed", str(exc), True)

        self._recv_task = self._spawn_task(self._receive_loop(), name="irc-recv")

        try:
            await asyncio.wait_for(self._registration_event.wait(), timeout=_REGISTRATION_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            logger.error("IRC: registration timed out")
            return False, ("registration_timeout", "IRC server did not send RPL_WELCOME", True)

        if self._registration_error is not None:
            return False, self._registration_error
        if not self._registered:
            return False, ("registration_timeout", "IRC registration did not complete", True)

        # Optional NickServ identification, after which the nick is protected
        # against taking.
        if self.nickserv_password:
            try:
                await self._send_raw(f"PRIVMSG NickServ :IDENTIFY {_strip_irc_control_chars(self.nickserv_password)}")
                # Allow NickServ time to release the nick before we join.
                await asyncio.sleep(2)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                return False, ("connect_failed", str(exc), True)

        try:
            await self._send_raw(f"JOIN {self.channel}")
        except Exception as exc:
            return False, ("connect_failed", str(exc), True)

        return True, None

    async def _close_connection(self) -> None:
        """Cancel the receive task and close the current socket, if any."""
        recv_task = self._recv_task
        self._recv_task = None
        if recv_task is not None and not recv_task.done() and recv_task is not asyncio.current_task():
            recv_task.cancel()
            try:
                await recv_task
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.debug("IRC: receive task ended with error during cleanup: %s", exc)
        writer = self._writer
        self._writer = None
        self._reader = None
        if writer is not None and not writer.is_closing():
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=5.0)
            except (asyncio.TimeoutError, OSError):
                pass
        self._registered = False

    async def disconnect(self) -> None:
        """Quit the server, cancel background tasks, close the socket and release the lock.

        Idempotent: handles are checked and nulled as they are released, so a
        second call and a call before :meth:`connect` are both no-ops.
        """
        self._closing = True
        if self._writer and not self._writer.is_closing():
            try:
                await self._send_raw("QUIT :Encre Agent shutting down")
                await asyncio.sleep(0.2)
            except Exception as exc:
                logger.debug("IRC: failed to send QUIT: %s", exc)
        await self._cancel_background_tasks()
        self._recv_task = None
        self._reconnect_task = None
        await self._close_connection()
        self._release_lock()
        self._registered = False
        self._registration_error = None
        self._registration_event.clear()
        self._mark_disconnected()
        logger.info("IRC: disconnected")

    # -- Reconnect --

    def _ensure_reconnect_task(self) -> None:
        """Start the reconnect loop if one is not already running."""
        if self._closing:
            return
        task = self._reconnect_task
        if task is not None and not task.done():
            return
        self._reconnect_task = self._spawn_task(self._reconnect_loop(), name="irc-reconnect")

    async def _reconnect_loop(self) -> None:
        """Re-dial and re-register with exponential backoff after a drop."""
        delay = _RECONNECT_BASE_DELAY
        while not self._closing:
            jitter = delay * _RECONNECT_JITTER * random.random()
            try:
                await asyncio.sleep(delay + jitter)
            except asyncio.CancelledError:
                return
            if self._closing:
                self._reconnect_task = None
                return
            if self.running and self._registered and self._writer and not self._writer.is_closing():
                self._reconnect_task = None
                return
            ok, error = await self._try_dial()
            if ok:
                self._mark_connected()
                logger.info(
                    "IRC: reconnected to %s:%s as %s, joined %s",
                    self.server,
                    self.port,
                    self._current_nick,
                    self.channel,
                )
                self._reconnect_task = None
                if not (self._registered and self._writer and not self._writer.is_closing()):
                    self._ensure_reconnect_task()
                return
            await self._close_connection()
            if error is not None:
                code, message, retryable = error
                if not retryable:
                    logger.error("IRC: reconnect failed permanently [%s]: %s", code, message)
                    self._reconnect_task = None
                    self._set_fatal_error(code, message, retryable=False)
                    return
                logger.warning(
                    "IRC: reconnect failed [%s]: %s — retrying in %.0fs",
                    code,
                    message,
                    min(delay * 2, _RECONNECT_MAX_DELAY),
                )
            delay = min(delay * 2, _RECONNECT_MAX_DELAY)
        self._reconnect_task = None

    # -- Sending --

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send agent output to *chat_id* as IRC PRIVMSG lines.

        The body is stripped of markdown, sanitized against command injection,
        and split by :func:`_split_irc_lines`; each chunk is sent as its own
        PRIVMSG with pacing between chunks.  IRC has no threading primitive,
        so *reply_to* is ignored.
        """
        if not content:
            return SendResult(success=True)

        if not self._writer or self._writer.is_closing() or not self._registered:
            return SendResult(
                success=False,
                error="IRC is not connected",
                retryable=True,
                error_kind="transient",
            )

        target = str(chat_id or "").strip()
        if not _is_safe_irc_token(target):
            return SendResult(
                success=False,
                error="IRC target contains illegal characters",
                retryable=False,
                error_kind="bad_format",
            )

        lines = _split_irc_lines(content, target, self.max_message_length)
        if not lines:
            if content.strip():
                return SendResult(
                    success=False,
                    error="IRC target leaves no room for message payload",
                    retryable=False,
                    error_kind="bad_format",
                )
            return SendResult(success=True)

        for index, line in enumerate(lines):
            try:
                await self._send_raw(f"PRIVMSG {target} :{line}")
            except (ConnectionError, OSError, ValueError) as exc:
                if isinstance(exc, ValueError):
                    return SendResult(
                        success=False,
                        error=str(exc),
                        retryable=False,
                        error_kind="bad_format",
                    )
                error_kind = classify_send_error(exc, str(exc))
                return SendResult(
                    success=False,
                    error=str(exc),
                    retryable=error_kind in {"transient", "rate_limited"},
                    error_kind=error_kind,
                )
            # Servers enforce a per-second flood limit; pace between lines but
            # not after the final line.
            if index < len(lines) - 1:
                await asyncio.sleep(_LINE_PACING_SECONDS)

        return SendResult(success=True, message_id=str(int(time.time() * 1000)))

    async def send_typing(self, chat_id: str, metadata=None) -> None:
        """No-op typing indicator; IRC has no typing signal."""
        pass

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Describe a chat by its IRC channel prefix."""
        return {
            "name": chat_id,
            "type": "group" if _is_irc_channel(chat_id) else "dm",
        }

    # -- Message splitting --

    def _split_message(self, content: str, target: str) -> List[str]:
        """Split agent output into chunks each within the IRC line limit."""
        return _split_irc_lines(content, target, self.max_message_length)

    @staticmethod
    def _strip_markdown(text: str) -> str:
        """Downgrade markdown to plain text for an IRC client."""
        return _strip_markdown(text)

    # -- Raw IRC I/O --

    async def _send_raw(self, line: str) -> None:
        """Write one IRC protocol line to the socket.

        Raises:
            ValueError: If the line contains CR/LF/NUL or exceeds 512 bytes.
            ConnectionError: If the socket is missing, closing or write fails.
        """
        if any(ch in line for ch in ("\r", "\n", "\x00")):
            raise ValueError("IRC protocol line contains illegal control characters")
        writer = self._writer
        if not writer or writer.is_closing():
            raise ConnectionError("IRC connection is closed")
        encoded = (line + "\r\n").encode("utf-8")
        if len(encoded) > _MAX_IRC_LINE_BYTES:
            raise ValueError("IRC protocol line exceeds 512 bytes")
        try:
            writer.write(encoded)
            await writer.drain()
        except (ConnectionError, OSError) as exc:
            raise ConnectionError(f"IRC write failed: {exc}") from exc

    async def _receive_loop(self) -> None:
        """Read the socket and dispatch every protocol line.

        Preserves lines split across reads and exits cleanly on EOF.  An
        unexpected disconnect during registration wakes the registration
        waiter with an error; an unexpected disconnect after registration
        schedules a reconnect with exponential backoff.
        """
        buffer = b""
        try:
            while self._reader and not self._reader.at_eof():
                data = await self._reader.read(4096)
                if not data:
                    break
                buffer += data
                while b"\r\n" in buffer:
                    line, buffer = buffer.split(b"\r\n", 1)
                    try:
                        decoded = line.decode("utf-8", errors="replace")
                        await self._handle_line(decoded)
                    except Exception as exc:
                        logger.warning("IRC: error handling line: %s", exc)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("IRC: receive loop error: %s", exc)
        finally:
            if self._closing:
                if not self._registered:
                    if self._registration_error is None:
                        self._registration_error = ("connection_lost", "IRC connection closed during registration", True)
                    self._registration_event.set()
            else:
                writer = self._writer
                self._reader = None
                self._writer = None
                if writer is not None:
                    try:
                        writer.close()
                        await asyncio.wait_for(writer.wait_closed(), timeout=2.0)
                    except (asyncio.TimeoutError, OSError):
                        pass
                was_registered = self._registered
                self._registered = False
                if was_registered:
                    logger.warning("IRC: connection lost, scheduling reconnect")
                    self._ensure_reconnect_task()
                else:
                    if self._registration_error is None:
                        self._registration_error = ("connection_lost", "IRC connection closed during registration", True)
                    self._registration_event.set()

    async def _handle_line(self, raw: str) -> None:
        """Route one parsed protocol line to its handler."""
        msg = _parse_irc_message(raw)
        command = msg["command"]
        params = msg["params"]

        # PING is a liveness probe; answer with the payload echoed verbatim.
        if command == "PING":
            payload = _strip_irc_control_chars(params[0] if params else "")
            try:
                await self._send_raw(f"PONG :{payload}")
            except Exception as exc:
                logger.debug("IRC: failed to send PONG: %s", exc)
            return

        # 001 RPL_WELCOME marks registration complete.
        if command == "001":
            self._registered = True
            self._registration_error = None
            self._registration_event.set()
            if params:
                self._current_nick = params[0]
            return

        # 432 ERR_ERRONEUSNICKNAME: the configured/synthesized nick is invalid.
        if command == "432":
            detail = params[-1] if params else "Erroneous nickname"
            self._registration_error = ("invalid_nick", f"IRC server rejected nickname: {detail}", False)
            self._registration_event.set()
            return

        # 433 ERR_NICKNAMEINUSE: another client holds our nick.  Try a new
        # suffix up to a bounded number of attempts before failing fast.
        if command == "433":
            if self._nick_retry_count >= _MAX_NICK_COLLISIONS:
                self._registration_error = (
                    "nick_in_use",
                    f"IRC nickname {self.nickname} is already in use",
                    False,
                )
                self._registration_event.set()
                return
            self._nick_retry_count += 1
            suffix_match = re.search(r"_(\d+)$", self._current_nick)
            if suffix_match:
                next_num = int(suffix_match.group(1)) + 1
                self._current_nick = f"{self.nickname}_{next_num}"
            elif self._current_nick == self.nickname:
                self._current_nick = self.nickname + "_"
            else:
                self._current_nick = f"{self.nickname}_{self._nick_retry_count}"
            try:
                await self._send_raw(f"NICK {self._current_nick}")
            except Exception as exc:
                self._registration_error = ("connect_failed", str(exc), True)
                self._registration_event.set()
            return

        # 464 ERR_PASSWDMISMATCH / 465 ERR_YOUREBANNEDCREEP are permanent.
        if command in {"464", "465"}:
            detail = params[-1] if len(params) > 1 else f"server rejected client ({command})"
            code = "auth_failed" if command == "464" else "banned"
            self._registration_error = (code, f"IRC server rejected client: {detail}", False)
            self._registration_event.set()
            return

        # PRIVMSG is the only line carrying conversational content.
        if command == "PRIVMSG" and len(params) >= 2:
            sender_nick = _extract_nick(msg["prefix"])
            target = params[0]
            text = params[1]

            if not sender_nick:
                return

            # Drop our own echo (nicks are case-insensitive).
            if sender_nick.lower() == self._current_nick.lower():
                return

            # CTCP ACTION is the /me action verb; render it as readable text.
            if text.startswith("\x01ACTION ") and text.endswith("\x01"):
                text = f"* {sender_nick} {text[8:-1]}"

            # Remaining CTCP (VERSION, USERINFO, DCC) is protocol chatter.
            if text.startswith("\x01"):
                return

            is_channel = _is_irc_channel(target)
            chat_id = target if is_channel else sender_nick
            chat_type = "group" if is_channel else "dm"

            # Enforce the allow-list policy on both channels and DMs.
            if not self._is_user_allowed(sender_nick):
                logger.debug("IRC: ignoring message from unauthorized user %s", sender_nick)
                return

            # Channel messages must explicitly address the bot.
            if is_channel:
                addressed = False
                for prefix in (f"{self._current_nick}:", f"{self._current_nick},", f"{self._current_nick} "):
                    if text.lower().startswith(prefix.lower()):
                        text = text[len(prefix) :].strip()
                        addressed = True
                        break
                if not addressed:
                    return
                if not text:
                    return

            await self._dispatch_message(
                text=text,
                chat_id=chat_id,
                chat_type=chat_type,
                user_id=sender_nick,
                user_name=sender_nick,
            )
            return

        # A self-directed NICK means we changed our own nick out of band, so
        # tracking it keeps addressing and echo suppression correct.
        if command == "NICK" and _extract_nick(msg["prefix"]).lower() == self._current_nick.lower():
            if params:
                self._current_nick = params[0]

    async def _dispatch_message(
        self,
        text: str,
        chat_id: str,
        chat_type: str,
        user_id: str,
        user_name: str,
    ) -> None:
        """Turn an inbound PRIVMSG into the gateway's common message event."""
        if not self._message_handler:
            return

        source = self.build_source(
            chat_id=chat_id,
            chat_name=chat_id,
            chat_type=chat_type,
            user_id=user_id,
            user_name=user_name,
        )

        event = MessageEvent(
            text=text,
            message_type=MessageType.TEXT,
            source=source,
            message_id=str(int(time.time() * 1000)),
            timestamp=datetime.now(),
        )

        await self.handle_message(event)


# ---------------------------------------------------------------------------
# Plugin registration
# ---------------------------------------------------------------------------


def check_requirements() -> bool:
    """Report whether IRC has a destination configured via the environment.

    The IRC protocol needs no third-party package, so this only checks that
    ``IRC_SERVER`` and ``IRC_CHANNEL`` are present for the setup/requirements
    probe path.
    """
    server = os.getenv("IRC_SERVER", "")
    channel = os.getenv("IRC_CHANNEL", "")
    return bool(server and channel)


def validate_config(config) -> bool:
    """Check that the configuration contains enough to open a connection."""
    extra = getattr(config, "extra", {}) or {}
    server = extra.get("server") or os.getenv("IRC_SERVER") or ""
    channel = extra.get("channel") or os.getenv("IRC_CHANNEL") or ""
    return bool(server and channel)


def interactive_setup() -> None:
    """Interactive ``encre gateway setup`` flow for the IRC platform."""
    print_header("IRC")
    existing_server = get_env_value("IRC_SERVER")
    if existing_server:
        print_info(f"IRC: already configured (server: {existing_server})")
        if not prompt_yes_no("Reconfigure IRC?", False):
            return

    print_info("Connect Encre Agent to an IRC network. Uses Python stdlib — no extra packages needed.")
    print_info("   Works with Libera.Chat, OFTC, your own ZNC/InspIRCd, etc.")
    print()

    server = prompt("IRC server hostname (e.g. irc.libera.chat)", default=existing_server or "")
    if not server:
        print_warning("Server is required — skipping IRC setup")
        return
    save_env_value("IRC_SERVER", server.strip())

    use_tls = prompt_yes_no("Use TLS (recommended)?", True)
    save_env_value("IRC_USE_TLS", "true" if use_tls else "false")

    default_port = "6697" if use_tls else "6667"
    port = prompt(f"Port (default {default_port})", default=get_env_value("IRC_PORT") or "")
    if port:
        try:
            save_env_value("IRC_PORT", str(int(port)))
        except ValueError:
            print_warning(f"Invalid port — using default {default_port}")
    elif get_env_value("IRC_PORT"):
        save_env_value("IRC_PORT", "")

    nickname = prompt(
        "Bot nickname (e.g. encre-bot)",
        default=get_env_value("IRC_NICKNAME") or "",
    )
    if not nickname:
        print_warning("Nickname is required — skipping IRC setup")
        return
    save_env_value("IRC_NICKNAME", nickname.strip())

    channel = prompt(
        "Channel to join (e.g. #encre — comma-separate for multiple)",
        default=get_env_value("IRC_CHANNEL") or "",
    )
    if not channel:
        print_warning("Channel is required — skipping IRC setup")
        return
    save_env_value("IRC_CHANNEL", channel.strip())

    print()
    print_info("🔑 Optional authentication")
    print_info("   Leave blank to skip.")
    if prompt_yes_no("Configure a server password (PASS command)?", False):
        server_password = prompt("Server password", password=True)
        if server_password:
            save_env_value("IRC_SERVER_PASSWORD", server_password)

    if prompt_yes_no("Identify with NickServ on connect?", False):
        nickserv = prompt("NickServ password", password=True)
        if nickserv:
            save_env_value("IRC_NICKSERV_PASSWORD", nickserv)

    print()
    print_info("🔒 Access control: restrict who can message the bot")
    print_info("   IRC nicks are not authenticated — anyone can claim any nick.")
    print_info("   For public channels, pair with NickServ-only mode on your network")
    print_info("   if you want stronger identity guarantees.")
    allow_all = prompt_yes_no("Allow all users in the channel to talk to the bot?", False)
    if allow_all:
        save_env_value("IRC_ALLOW_ALL_USERS", "true")
        save_env_value("IRC_ALLOWED_USERS", "")
        print_warning("⚠️  Open access — any nick in the channel can command the bot.")
    else:
        save_env_value("IRC_ALLOW_ALL_USERS", "false")
        allowed = prompt(
            "Allowed nicks (comma-separated, leave empty to deny everyone)",
            default=get_env_value("IRC_ALLOWED_USERS") or "",
        )
        if allowed:
            save_env_value("IRC_ALLOWED_USERS", allowed.replace(" ", ""))
            print_success("Allowlist configured")
        else:
            save_env_value("IRC_ALLOWED_USERS", "")
            print_info("No nicks allowed — the bot will ignore all messages until you add nicks.")

    print()
    print_success("IRC configuration saved to data dir/.env")
    print_info("Restart the gateway for changes to take effect: encre gateway restart")


def is_connected(config) -> bool:
    """Report whether IRC is minimally configured."""
    extra = getattr(config, "extra", {}) or {}
    server = extra.get("server") or os.getenv("IRC_SERVER") or ""
    channel = extra.get("channel") or os.getenv("IRC_CHANNEL") or ""
    return bool(server and channel)


def _env_enablement() -> dict | None:
    """Seed ``PlatformConfig.extra`` from env vars during gateway config load.

    Called by the platform registry's env-enablement hook before adapter
    construction, so ``gateway status`` and ``get_connected_platforms()``
    reflect env-only configuration without instantiating the IRC client.
    Returns ``None`` when IRC is not minimally configured.
    """
    server = os.getenv("IRC_SERVER", "").strip()
    channel = os.getenv("IRC_CHANNEL", "").strip()
    if not (server and channel):
        return None
    seed: dict = {
        "server": server,
        "channel": channel,
    }
    port = os.getenv("IRC_PORT", "").strip()
    if port:
        try:
            seed["port"] = int(port)
        except ValueError:
            pass
    nickname = os.getenv("IRC_NICKNAME", "").strip()
    if nickname:
        seed["nickname"] = nickname
    use_tls = os.getenv("IRC_USE_TLS", "").strip().lower()
    if use_tls:
        seed["use_tls"] = use_tls in {"1", "true", "yes"}
    if os.getenv("IRC_SERVER_PASSWORD"):
        seed["server_password"] = os.getenv("IRC_SERVER_PASSWORD")
    if os.getenv("IRC_NICKSERV_PASSWORD"):
        seed["nickserv_password"] = os.getenv("IRC_NICKSERV_PASSWORD")
    home = os.getenv("IRC_HOME_CHANNEL") or channel
    if home:
        seed["home_channel"] = {
            "chat_id": home,
            "name": os.getenv("IRC_HOME_CHANNEL_NAME", home),
        }
    return seed


async def _standalone_send(
    pconfig,
    chat_id: str,
    message: str,
    *,
    thread_id: Optional[str] = None,
    media_files: Optional[List[str]] = None,
    force_document: bool = False,
) -> Dict[str, Any]:
    """Open an ephemeral IRC connection, send a PRIVMSG, and quit.

    Used when the gateway runner is not in this process (for example cron
    delivery).  The standalone client uses a distinct nick suffix (``-cron``)
    so it does not collide with the long-running gateway adapter that may
    already hold the configured nickname.  When the target is a channel, the
    client JOINs it before sending PRIVMSG so networks with the default
    ``+n`` channel mode accept the delivery.  ``thread_id`` and
    ``media_files`` are accepted for signature parity but are not meaningful
    on IRC.
    """
    extra = getattr(pconfig, "extra", {}) or {}
    server = extra.get("server") or os.getenv("IRC_SERVER") or ""
    channel = extra.get("channel") or os.getenv("IRC_CHANNEL") or ""
    if not server or not channel:
        return {"error": "IRC standalone send: IRC_SERVER and IRC_CHANNEL must be configured"}

    port_value = extra.get("port") or os.getenv("IRC_PORT") or 6697
    try:
        port = int(port_value)
    except (TypeError, ValueError):
        return {"error": f"IRC standalone send: invalid port {port_value!r}"}

    nickname = extra.get("nickname") or os.getenv("IRC_NICKNAME") or "encre-bot"
    use_tls_env = os.getenv("IRC_USE_TLS")
    if use_tls_env is not None and use_tls_env.strip() != "":
        use_tls = bool(_parse_bool_value(use_tls_env, True))
    else:
        use_tls = bool(_parse_bool_value(extra.get("use_tls", True), True))

    server_password = extra.get("server_password") or os.getenv("IRC_SERVER_PASSWORD") or ""
    nickserv_password = extra.get("nickserv_password") or os.getenv("IRC_NICKSERV_PASSWORD") or ""

    raw_target = (chat_id or channel).strip()
    if not _is_safe_irc_token(raw_target):
        return {"error": "IRC standalone send: chat_id contains illegal IRC characters"}
    target = raw_target

    # Distinct nick prevents NICK collision with a live gateway adapter that
    # may already hold the configured nickname.  Cap to 24 chars so collision
    # retries do not overflow the 30-char NICKLEN most networks enforce.
    nick_base = str(nickname).rstrip("_0123456789-")[:24] or "encre-bot"
    standalone_nick = f"{nick_base}-cron"[:30]
    max_message_length = _resolve_max_message_length(extra)

    ssl_ctx = ssl.create_default_context() if use_tls else None
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(server, port, ssl=ssl_ctx),
            timeout=15.0,
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        return {"error": f"IRC standalone connect failed: {exc}"}

    async def _raw(line: str) -> None:
        if any(ch in line for ch in ("\r", "\n", "\x00")):
            raise ValueError("IRC protocol line contains illegal control characters")
        writer.write((line + "\r\n").encode("utf-8"))
        await writer.drain()

    nick_attempts = 0
    max_nick_attempts = _MAX_NICK_COLLISIONS
    try:
        if server_password:
            await _raw(f"PASS {_strip_irc_control_chars(server_password)}")
        await _raw(f"NICK {standalone_nick}")
        await _raw(f"USER {standalone_nick} 0 * :Encre Agent (cron)")

        loop = asyncio.get_running_loop()
        deadline = loop.time() + 15.0
        registered = False
        while not registered:
            remaining = deadline - loop.time()
            if remaining <= 0:
                return {"error": "IRC standalone send: registration timeout (no RPL_WELCOME)"}
            try:
                raw_line = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=remaining)
            except asyncio.TimeoutError:
                return {"error": "IRC standalone send: registration timeout (no RPL_WELCOME)"}
            except asyncio.IncompleteReadError:
                return {"error": "IRC standalone send: server closed connection during registration"}
            decoded = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
            msg = _parse_irc_message(decoded)
            cmd = msg["command"]
            if cmd == "PING":
                payload = _strip_irc_control_chars(msg["params"][0] if msg["params"] else "")
                await _raw(f"PONG :{payload}")
            elif cmd == "001":
                registered = True
            elif cmd in {"432", "433"}:
                nick_attempts += 1
                if nick_attempts > max_nick_attempts:
                    return {"error": "IRC standalone send: too many nick collisions"}
                standalone_nick = f"{nick_base}-cron-{nick_attempts}"[:30]
                await _raw(f"NICK {standalone_nick}")
            elif cmd in {"464", "465"}:
                return {"error": f"IRC standalone send: server rejected client ({cmd})"}

        if nickserv_password:
            await _raw(f"PRIVMSG NickServ :IDENTIFY {_strip_irc_control_chars(nickserv_password)}")
            await asyncio.sleep(2)

        # JOIN before PRIVMSG so +n channels accept messages from non-members.
        if _is_irc_channel(target):
            await _raw(f"JOIN {target}")
            join_deadline = loop.time() + 5.0
            joined = False
            while not joined:
                remaining = join_deadline - loop.time()
                if remaining <= 0:
                    break
                try:
                    raw_line = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=remaining)
                except (asyncio.TimeoutError, asyncio.IncompleteReadError):
                    break
                decoded = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
                jmsg = _parse_irc_message(decoded)
                jcmd = jmsg["command"]
                if jcmd == "PING":
                    payload = _strip_irc_control_chars(jmsg["params"][0] if jmsg["params"] else "")
                    await _raw(f"PONG :{payload}")
                elif jcmd in {"366", "JOIN"}:
                    joined = True
                elif jcmd in {"403", "405", "471", "473", "474", "475"}:
                    return {"error": f"IRC standalone send: JOIN {target} rejected ({jcmd})"}

        # Shared bytes-aware splitting keeps standalone and live adapter
        # output identical, including markdown stripping and CRLF protection.
        lines = _split_irc_lines(message, target, max_message_length)
        if not lines:
            return {"error": "IRC standalone send: empty message after stripping"}

        for index, line in enumerate(lines):
            await _raw(f"PRIVMSG {target} :{line}")
            if index < len(lines) - 1:
                await asyncio.sleep(_LINE_PACING_SECONDS)

        await _raw("QUIT :delivered")
        try:
            await asyncio.wait_for(reader.read(1024), timeout=2.0)
        except asyncio.TimeoutError:
            pass

        return {"success": True, "message_id": str(int(time.time() * 1000))}
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.debug("IRC standalone send raised", exc_info=True)
        return {"error": f"IRC standalone send failed: {exc}"}
    finally:
        try:
            writer.close()
            await asyncio.wait_for(writer.wait_closed(), timeout=5.0)
        except (asyncio.TimeoutError, OSError):
            pass


def _build_adapter(config):
    """Construct the adapter for the plugin gateway-adapter spec."""
    return IRCAdapter(config)


def _check_requirements():
    """Requirement check bound to the plugin gateway-adapter spec."""
    return True
