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

__doc__ = """
Shared helpers, constants, and third-party imports for the Discord connector.
"""


import asyncio
import discord
import os
import re
import struct
import sys
from contextlib import suppress
from encre.pluginapi.gateway import prefix_within_utf16_limit
from encre.pluginapi.web import EncreSSRFGuard as _G
from encre.pluginapi.system import write_json
from pathlib import Path as _Path
from typing import Any, Dict, List, Optional
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)


class _Snowflake:
    """Minimal object exposing ``.id``.

    Satisfies discord.py's Snowflake protocol for ``channel.history(before=...)``
    without constructing a ``discord.Object`` (which test doubles that stub the
    discord module cannot build). Used to anchor reply-context scans inclusively.
    """

    __slots__ = ("id",)

    def __init__(self, id: int) -> None:  # noqa: A002 - matches discord API
        """Wrap a raw snowflake id as a discord.py Snowflake-protocol object.

        discord.py's history scanners type-check against an object exposing an
        ``.id`` attribute; providing that single attribute is all the protocol
        requires, which is why the parameter is named ``id`` and carries the
        ``A002`` lint suppression.

        Args:
            id: Discord snowflake, accepted in whatever numeric form the
                caller has (``int`` or a value that renders as one).

        Returns:
            None.
        """
        self.id = id


VALID_THREAD_AUTO_ARCHIVE_MINUTES = {60, 1440, 4320, 10080}


_DISCORD_COMMAND_SYNC_POLICIES = {"safe", "bulk", "off"}


_DISCORD_COMMAND_SYNC_STATE_SUBDIR = "gateway/connectors/discord"


_DISCORD_COMMAND_SYNC_STATE_FILENAME = "discord_command_sync_state.json"


_DISCORD_NONCONVERSATIONAL_STATE_FILENAME = "discord_nonconversational_messages.json"


_DISCORD_COMMAND_SYNC_MUTATION_INTERVAL_SECONDS = 4.5


_DISCORD_COMMAND_SYNC_MAX_RATE_LIMIT_SLEEP_SECONDS = 30.0


_DISCORD_MAX_APP_COMMANDS = 100


_DISCORD_SELECT_FIELD_LIMIT = 100


_DISCORD_BUTTON_LABEL_LIMIT = 80


_DISCORD_ELLIPSIS = "\u2026"


_DISCORD_NONCONVERSATIONAL_METADATA_KEYS = frozenset(
    {
        "non_conversational",
        "non_conversational_history",
    }
)


_DISCORD_NONCONVERSATIONAL_HISTORY_MESSAGE_PATTERNS = (
    re.compile(r"^\s*💾\s*Self-improvement review:\s+\S[\s\S]*$", re.IGNORECASE),
    # Compact self-improvement variant: some background-review sends emit the
    # skill-update notice without the full "Self-improvement review:" prefix.
    re.compile(
        r"^\s*💾\s+Skill\s+['\"].+?['\"]\s+(?:created|updated|improved|patched)\.?\s*$",
        re.IGNORECASE,
    ),
    re.compile(r"^\s*⏳\s+Working\s+—\s+\d+\s+min(?:\s|$)", re.IGNORECASE),
    re.compile(
        r"^\s*\[Background process\s+\S+\s+"
        r"(?:finished with exit code|is still running~)[\s\S]*\]\s*$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^\s*(?:✅|❌)\s+Encre update\s+"
        r"(?:finished|failed|timed out)[\s\S]*$",
        re.IGNORECASE,
    ),
    re.compile(r"^\s*♻️?\s+Gateway\s+(?:restarted successfully|online\b)[\s\S]*$", re.IGNORECASE),
)


def atomic_json_write(path, data, *, indent: int | None = 2, **kwargs):
    """Write *data* as encrypted JSON at *path* via the atomic single-write channel."""
    _ = kwargs
    write_json(path, data, indent=indent)


def env_float(name: str, default: str) -> float:
    """Read a float environment variable with a string default."""
    return float(os.environ.get(name, default))


def is_safe_url(url):
    """Return whether *url* passes the Encre SSRF guard.

    Thin adapter-local wrapper around :class:`encre.ssrf.EncreSSRFGuard` that
    converts every failure mode (missing scheme, private or loopback target,
    non-HTTP scheme, malformed host) into ``False`` instead of raising. Every
    outbound fetch in this module -- image downloads, animation downloads,
    document attachment fallbacks, and the standalone REST sender -- calls this
    before opening a connection, so an unauthorized URL never reaches the
    network stack.

    Args:
        url: Candidate URL, typically an outbound media URL supplied by the
            agent rather than a Discord-issued CDN URL.

    Returns:
        bool: True only when the guard validates the URL; False on any
        validation error or rejection.
    """
    try:
        return _G().validate_url(url)
    except Exception:
        return False


def _truncate_discord_component_text(text: str, limit: int) -> str:
    """Trim *text* to fit Discord's UTF-16 component-field character budget.

    Discord measures component label/description fields in UTF-16 code units
    (emoji count double), so the length check must use the UTF-16 helper rather
    than a plain code-point slice. Non-positive limits yield ``""``.
    """
    return prefix_within_utf16_limit(str(text or ""), max(0, limit))


def _abort_discord_websocket_transport(websocket: Any) -> bool:
    """Force-abort the underlying aiohttp transport of a Discord WebSocket.

    Walks the aiohttp socket / response / connection / protocol / writer chain
    to reach the transport object and calls ``abort()`` on it, which is what
    releases a WebSocket whose close handshake stalled. Returns ``False`` when
    no abortable transport can be found.
    """
    socket = getattr(websocket, "socket", None)
    response = getattr(socket, "_response", None)
    connection = getattr(socket, "_conn", None)
    if connection is None:
        connection = getattr(response, "connection", None)
    protocol = getattr(connection, "protocol", None)
    writer = getattr(socket, "_writer", None)
    transport = getattr(writer, "transport", None)
    if transport is None:
        transport = getattr(protocol, "transport", None)
    abort = getattr(transport, "abort", None)
    if not callable(abort):
        return False
    abort()
    return True


async def _wait_for_ready_or_bot_exit(
    ready_event: asyncio.Event,
    bot_task: asyncio.Task,
    timeout: Optional[float],
) -> None:
    """Wait until Discord is ready, or surface early bot startup failure.

    ``discord.py`` startup errors (including SOCKS/proxy failures from
    aiohttp-socks/python-socks) happen inside ``Bot.start()``. If ``connect()``
    only waits on ``ready_event``, a dead background task still burns the full
    ready timeout before the gateway supervisor can reconnect. Racing the ready
    event against the bot task keeps failures fast and preserves the original
    exception for logging/classification.

    Args:
        ready_event: Event set once the gateway handshake completes.
        bot_task: Background ``Bot.start()`` task that can fail during startup.
        timeout: Maximum seconds to wait, or ``None`` to wait indefinitely.

    Raises:
        asyncio.TimeoutError: If neither the ready event nor the bot task
            completes within *timeout*.
        RuntimeError: If the bot task exits cleanly before READY is reached.
    """
    ready_task = asyncio.create_task(ready_event.wait())
    try:
        done, _pending = await asyncio.wait(
            {ready_task, bot_task},
            timeout=timeout,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if not done:
            raise asyncio.TimeoutError
        if bot_task in done:
            exc = bot_task.exception()
            if exc is not None:
                raise exc
            if not ready_task.done():
                raise RuntimeError("Discord bot task exited before ready")
        await ready_task
    finally:
        if not ready_task.done():
            ready_task.cancel()
            with suppress(asyncio.CancelledError):
                await ready_task


def _find_discord_windows_bundled_opus(discord_module: Any = None) -> Optional[str]:
    """Return the path to discord.py's bundled Windows opus DLL, if present.

    Returns ``None`` off Windows, when the discord.opus module has no
    ``__file__``, or when the expected ``bin/libopus-0.{x64|x86}.dll`` sibling
    does not exist on disk.

    Args:
        discord_module: Module to inspect; defaults to the module-global
            ``discord`` when omitted.

    Returns:
        Optional[str]: Absolute path of the bundled DLL, or ``None`` when no
        usable bundled opus library is found.
    """
    if sys.platform != "win32":
        return None
    discord_module = discord if discord_module is None else discord_module
    if discord_module is None:
        return None

    opus_module = getattr(discord_module, "opus", None)
    opus_file = getattr(opus_module, "__file__", None)
    if not opus_file:
        return None

    target = "x64" if struct.calcsize("P") * 8 > 32 else "x86"
    bundled = _Path(opus_file).resolve().parent / "bin" / f"libopus-0.{target}.dll"
    if bundled.is_file():
        return str(bundled)
    return None


class _DiscordNonConversationalMessageTracker:
    """Persistent bounded set of Discord message IDs that are status noise.

    Tracks bot-authored lifecycle/status bumps (self-improvement reviews,
    background-process notices, restart banners) that must not act as
    conversational-history boundaries. The set is persisted to disk so a restart
    keeps excluding the same IDs from history scans.
    """

    _MAX_TRACKED = 2000

    def __init__(self, max_tracked: int = _MAX_TRACKED):
        """Load the persisted non-conversational id set from disk.

        Construction performs a single read of the state file so the tracker is
        immediately usable by history scans; a missing or unreadable file
        yields an empty set rather than an error, since losing this cache only
        costs one extra history scan.

        Args:
            max_tracked: Upper bound on retained ids; older ids are dropped
                from the tail at save time so the file cannot grow without
                bound.

        Returns:
            None.
        """
        self._max_tracked = max_tracked
        self._ids: dict[str, None] = dict.fromkeys(self._load())

    def _state_path(self) -> _Path:
        """Return the on-disk path of the persisted id set.

        Lives beside the command-sync state inside the profile's
        ``gateway/connectors/discord`` directory so it inherits profile
        isolation and is never committed to source control.

        Returns:
            _Path: Absolute path of ``discord_nonconversational_messages.json``.
        """
        from encre.pluginapi.system import get_data_dir

        return get_data_dir() / _DISCORD_COMMAND_SYNC_STATE_SUBDIR / _DISCORD_NONCONVERSATIONAL_STATE_FILENAME

    def _load(self) -> list[str]:
        """Load the stored message ids, tolerating a missing or corrupt file.

        Only entries that survive ``str()`` plus a non-empty check are kept, so
        a partially written file cannot poison the in-memory set.

        Returns:
            list[str]: Message ids loaded from disk, or ``[]`` on any failure.
        """
        path = self._state_path()
        if not path.exists():
            return []
        try:
            from encre.pluginapi.system import read_json

            data = read_json(path, default=None)
            if isinstance(data, list):
                return [str(message_id) for message_id in data if str(message_id).strip()]
        except Exception:
            logger.debug("Failed to load non-conversational Discord IDs", "Discord")
        return []

    def _save(self) -> None:
        """Write the id set to disk, trimming to the configured cap first.

        Writes go through :func:`atomic_json_write` so a crash mid-write cannot
        leave a half-written file behind. Trimming keeps the oldest ids and
        drops the newest overflow, which is the safe direction: a dropped id
        means one message may be re-scanned as history, whereas keeping an
        unbounded set defeats the retention cap.

        Returns:
            None.
        """
        ids = list(self._ids)
        if len(ids) > self._max_tracked:
            ids = ids[-self._max_tracked :]
            self._ids = dict.fromkeys(ids)
        try:
            atomic_json_write(self._state_path(), ids, indent=None)
        except Exception:
            logger.debug("Failed to save non-conversational Discord IDs", "Discord", exc_info=True)

    def mark_many(self, message_ids: List[str]) -> None:
        """Mark outbound message ids as non-conversational in one write.

        Called after every send whose metadata carries a
        ``non_conversational`` marker, so a single persistence pass covers a
        whole split-message delivery. Blank and already-known ids are ignored,
        and the file is only rewritten when something new was added.

        Args:
            message_ids: Outbound Discord message ids produced by the send.

        Returns:
            None.
        """
        changed = False
        for message_id in message_ids:
            key = str(message_id or "").strip()
            if key and key not in self._ids:
                self._ids[key] = None
                changed = True
        if changed:
            self._save()

    def __contains__(self, message_id: str) -> bool:
        """Return whether *message_id* is a tracked non-conversational id.

        Coerces to ``str`` so callers passing ``int`` ids or ``None`` match
        consistently with the stringified keys stored by :meth:`mark_many`.

        Returns:
            bool: True when the id is tracked.
        """
        return str(message_id or "") in self._ids


def _metadata_marks_nonconversational(metadata: Optional[Dict[str, Any]]) -> bool:
    """Return True when an outbound send was explicitly marked as status-only.

    A send is treated as non-conversational when any of the
    ``non_conversational`` / ``non_conversational_history`` metadata flags is
    truthy.

    Args:
        metadata: Send metadata mapping, or ``None`` when no options were given.

    Returns:
        bool: True when the send is marked as status noise.
    """
    if not isinstance(metadata, dict):
        return False
    return any(bool(metadata.get(key)) for key in _DISCORD_NONCONVERSATIONAL_METADATA_KEYS)


def _looks_like_nonconversational_history_message(content: str) -> bool:
    """Recognize status-noise text that lacks a persisted message-ID marker.

    Applies the fallback pattern set so a status bump emitted as plain text
    (rather than through the ``non_conversational`` metadata flag) is still
    excluded from conversational history.

    Args:
        content: Message text to inspect.

    Returns:
        bool: True when the text matches a known status-noise pattern.
    """
    text = content or ""
    return any(pattern.match(text) for pattern in _DISCORD_NONCONVERSATIONAL_HISTORY_MESSAGE_PATTERNS)


def _clean_discord_id(entry: str) -> str:
    """Strip common prefixes from a Discord user ID or username entry.

    Users sometimes paste IDs with prefixes like ``user:123``, ``<@123>``,
    or ``<@!123>`` from Discord's UI or other tools. This normalizes the
    entry to just the bare ID or username.

    Args:
        entry: Raw pasted id or username.

    Returns:
        str: Stripped entry.
    """
    entry = entry.strip()
    # Strip Discord mention syntax: <@123> or <@!123>.
    if entry.startswith("<@") and entry.endswith(">"):
        entry = entry.lstrip("<@!").rstrip(">")
    # Strip a leading "user:" prefix that some Discord tools / onboarding
    # pastes attach to an id.
    if entry.lower().startswith("user:"):
        entry = entry[5:]
    return entry.strip()


_DISCORD_CHANNEL_OBFUSCATED_FLAG = 1 << 17


def _is_obfuscated_channel(channel: Any) -> bool:
    """Return whether Discord channel obfuscation hides this channel's metadata.

    Since 2026-11-16 Discord dispatches channels the bot lacks VIEW_CHANNEL on
    with CHANNEL_OBFUSCATED (1 << 17) set; ``name`` becomes ``"___hidden___"``
    and other fields are placeholders. Inspect the flag rather than the name.
    """
    flags = getattr(channel, "flags", None)
    value = getattr(flags, "value", flags if isinstance(flags, int) else None)
    return bool(value is not None and int(value) & _DISCORD_CHANNEL_OBFUSCATED_FLAG)


def _discord_channel_display_name(channel: Any, default: str = "") -> str:
    """Return a channel name safe to display, falling back for obfuscated channels."""
    if channel is None or _is_obfuscated_channel(channel):
        return default
    return str(getattr(channel, "name", "") or default)


def _build_allowed_mentions():
    """Build Discord ``AllowedMentions`` with safe defaults, overridable via env.

    Discord bots default to parsing ``@everyone``, ``@here``, role pings, and
    user pings when ``allowed_mentions`` is unset on the client — any LLM
    output or echoed user content that contains ``@everyone`` would therefore
    ping the whole server. We explicitly deny ``@everyone`` and role pings
    by default and keep user / replied-user pings enabled so normal
    conversation still works.

    Override via environment variables (or ``discord.allow_mentions.*`` in
    config.yaml):

        DISCORD_ALLOW_MENTION_EVERYONE      default false  — @everyone + @here
        DISCORD_ALLOW_MENTION_ROLES         default false  — @role pings
        DISCORD_ALLOW_MENTION_USERS         default true   — @user pings
        DISCORD_ALLOW_MENTION_REPLIED_USER  default true   — reply-ping author

    Returns:
        discord.AllowedMentions: Configured mentions object.
    """

    def _b(name: str, default: bool) -> bool:
        """Parse one Discord mention toggle from the environment.

        Nested so the four ``DISCORD_ALLOW_MENTION_*`` variables share one
        truthy-spelling convention with :func:`_env_bool` instead of drifting
        into separate parsers.

        Args:
            name: Environment variable name.
            default: Value used when the variable is unset or empty.

        Returns:
            bool: Parsed flag value.
        """
        raw = os.getenv(name, "").strip().lower()
        if not raw:
            return default
        return raw in {"true", "1", "yes", "on"}

    return discord.AllowedMentions(
        everyone=_b("DISCORD_ALLOW_MENTION_EVERYONE", False),
        roles=_b("DISCORD_ALLOW_MENTION_ROLES", False),
        users=_b("DISCORD_ALLOW_MENTION_USERS", True),
        replied_user=_b("DISCORD_ALLOW_MENTION_REPLIED_USER", True),
    )


def _discord_ready_timeout_seconds() -> float:
    """Return the Discord ready wait timeout during gateway startup.

    Reads ``ENCRE_GATEWAY_PLATFORM_CONNECT_TIMEOUT``; a missing, empty or
    invalid value yields the 30-second default, and the result is clamped to
    be non-negative so a negative config cannot abort startup immediately.

    Returns:
        float: Seconds to wait for Discord to reach READY.
    """
    raw = os.getenv("ENCRE_GATEWAY_PLATFORM_CONNECT_TIMEOUT", "").strip()
    if raw:
        try:
            return max(0.0, float(raw))
        except ValueError:
            logger.warning(
                "Ignoring invalid ENCRE_GATEWAY_PLATFORM_CONNECT_TIMEOUT=%r",
                raw,
            )
    return 30.0


def _read_dm_role_auth_guild() -> Optional[int]:
    """Return the guild ID opted-in for DM role-based auth, or None.

    Reads ``discord.dm_role_auth_guild`` from config.yaml. This is
    deliberately a config.yaml-only setting (not an env var): per repo
    policy, the ``data dir env`` is for secrets only, and this is a
    behavioral setting. Guild IDs aren't secrets.

    Accepts ints or numeric strings in the config. Anything else
    (empty, malformed, None) returns None, which keeps the secure
    default (DM role-auth disabled).

    Returns:
        Optional[int]: Positive guild id, or ``None`` when disabled or
        unparseable.
    """
    try:
        read_raw_config = lambda: {}
        cfg = read_raw_config() or {}
        discord_cfg = cfg.get("discord", {}) or {}
        raw = discord_cfg.get("dm_role_auth_guild")
    except Exception:
        return None
    if raw is None or raw == "":
        return None
    try:
        guild_id = int(raw)
    except (TypeError, ValueError):
        return None
    return guild_id if guild_id > 0 else None


_DISCORD_PROMPT_TIMEOUT_DEFAULT = 300


_DISCORD_PROMPT_TIMEOUT_MIN = 30


_DISCORD_PROMPT_TIMEOUT_MAX = 900


def _env_bool(name: str, default: bool = False) -> bool:
    """Read a boolean flag from the environment with an explicit default.

    Used for feature toggles that are set as plain ``DISCORD_*`` environment
    variables (approval mentions, hide slash commands, allow all users) rather
    than through the ``config.yaml`` ``extra`` block. The accepted truthy
    spellings are ``true``, ``1``, ``yes`` and ``on``; anything else, including
    an unset variable, yields *default*.

    Args:
        name: Environment variable name to read.
        default: Value returned when the variable is unset or empty.

    Returns:
        bool: Parsed boolean value of the variable, or *default*.
    """
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"true", "1", "yes", "on"}


def _read_discord_prompt_timeout() -> int:
    """Return the timeout (in seconds) for Discord button views.

    Reads ``approvals.discord_prompt_timeout`` from config.yaml. Falls back
    to the 300s default for any missing / malformed value, and clamps the
    result to ``[_DISCORD_PROMPT_TIMEOUT_MIN, _DISCORD_PROMPT_TIMEOUT_MAX]``
    so a typo can't accidentally make interactive prompts disappear (too
    short) or outlive Discord's own 15-minute interaction-token expiry (too
    long).

    Returns:
        int: Clamped timeout in seconds.
    """
    raw: Any = None
    try:
        read_raw_config = lambda: {}
        cfg = read_raw_config() or {}
        approvals_cfg = cfg.get("approvals", {}) or {}
        raw = approvals_cfg.get("discord_prompt_timeout")
    except Exception:
        return _DISCORD_PROMPT_TIMEOUT_DEFAULT
    if raw is None or raw == "":
        return _DISCORD_PROMPT_TIMEOUT_DEFAULT
    try:
        seconds = int(raw)
    except (TypeError, ValueError):
        return _DISCORD_PROMPT_TIMEOUT_DEFAULT
    if seconds < _DISCORD_PROMPT_TIMEOUT_MIN:
        return _DISCORD_PROMPT_TIMEOUT_MIN
    if seconds > _DISCORD_PROMPT_TIMEOUT_MAX:
        return _DISCORD_PROMPT_TIMEOUT_MAX
    return seconds


_DISCORD_CHANNEL_TYPE_PROBE_CACHE: Dict[str, bool] = {}


def _remember_channel_is_forum(chat_id: str, is_forum: bool) -> None:
    """Memoise a live channel-type probe result for *chat_id*.

    Called after a ``GET /channels/{id}`` probe in
    :func:`_standalone_send`.  The result is only ever written for channels the
    gateway has to touch at send time, so the cache stays small and always
    agrees with the last server answer.

    Args:
        chat_id: Discord channel id being probed.
        is_forum: Whether Discord reported the channel as type 15 (forum).

    Returns:
        None.
    """
    _DISCORD_CHANNEL_TYPE_PROBE_CACHE[str(chat_id)] = bool(is_forum)


def _probe_is_forum_cached(chat_id: str) -> Optional[bool]:
    """Look up a previously probed channel type.

    Returns:
        Optional[bool]: True/False when this process has probed *chat_id*
        before, otherwise ``None`` so the caller falls through to a live probe.
    """
    return _DISCORD_CHANNEL_TYPE_PROBE_CACHE.get(str(chat_id))


def _derive_forum_thread_name(message: str) -> str:
    """Derive a thread name from the first line of the message, capped at 100 chars."""
    first_line = message.strip().split("\n", 1)[0].strip()
    # Strip common markdown heading prefixes
    first_line = first_line.lstrip("#").strip()
    if not first_line:
        first_line = "New Post"
    return first_line[:100]
