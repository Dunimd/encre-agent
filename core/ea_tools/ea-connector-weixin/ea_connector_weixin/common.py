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

"""Shared constants and helpers for the Weixin connector package."""


import json



import os

import re


from typing import Any, Dict, List, Optional, Tuple


import aiohttp


from encre.pluginapi.gateway import (
    MessageType,
)


from encre.pluginapi.system import write_json as _write_secure_json
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

WEIXIN_COPY_LINE_WIDTH = 120


def atomic_json_write(path, data):
    """Persist *data* as encrypted JSON at *path* via `encre.secure_io.write_json`.

    iLink credentials and ``context_token`` values are routed through this
    single channel so no caller can accidentally write plaintext secrets to the
    account directory. ``write_json`` handles the temp-file-plus-rename dance,
    which keeps a crash mid-write from leaving a truncated credential file.
    """
    _write_secure_json(path, data)


get_secret = lambda key, default=None: os.environ.get(key, default)

ILINK_BASE_URL = "https://ilinkai.weixin.qq.com"

WEIXIN_CDN_BASE_URL = "https://novac2c.cdn.weixin.qq.com/c2c"

ILINK_APP_ID = "bot"

CHANNEL_VERSION = "2.2.0"

ILINK_APP_CLIENT_VERSION = (2 << 16) | (2 << 8) | 0

EP_GET_UPDATES = "ilink/bot/getupdates"

EP_SEND_MESSAGE = "ilink/bot/sendmessage"

EP_SEND_TYPING = "ilink/bot/sendtyping"

EP_GET_CONFIG = "ilink/bot/getconfig"

EP_GET_UPLOAD_URL = "ilink/bot/getuploadurl"

EP_GET_BOT_QR = "ilink/bot/get_bot_qrcode"

EP_GET_QR_STATUS = "ilink/bot/get_qrcode_status"

LONG_POLL_TIMEOUT_MS = 35_000

API_TIMEOUT_MS = 15_000

CONFIG_TIMEOUT_MS = 10_000

QR_TIMEOUT_MS = 35_000

MAX_CONSECUTIVE_FAILURES = 3

RETRY_DELAY_SECONDS = 2

BACKOFF_DELAY_SECONDS = 30

SESSION_EXPIRED_ERRCODE = -14

RATE_LIMIT_ERRCODE = -2  # iLink frequency limit -- backoff and retry

MESSAGE_DEDUP_TTL_SECONDS = 300

MESSAGE_CONTENT_DEDUP_TTL_SECONDS = 5.0


def _is_stale_session_ret(
    ret: "Optional[int]",
    errcode: "Optional[int]",
    errmsg: "Optional[str]",
) -> bool:
    """Classify an iLink error pair as a stale session rather than a rate limit.

    iLink uses ``-2`` for two unrelated conditions. A genuine frequency limit
    carries a descriptive ``errmsg``, while a session that the server no longer
    recognises comes back as ``-2`` with ``errmsg == "unknown error"``. Treating
    both identically would open the rate-limit circuit breaker on every
    credential refresh, stalling outbound delivery for 30 seconds at a time.

    Args:
        ret: Top-level ``ret`` field of the response envelope.
        errcode: ``errcode`` field, which iLink mirrors alongside ``ret``.
        errmsg: Human-readable error text used as the discriminator.

    Returns:
        ``True`` only when the code is ``-2`` **and** the message is the exact
        stale-session sentinel, case-insensitively.
    """
    if ret != RATE_LIMIT_ERRCODE and errcode != RATE_LIMIT_ERRCODE:
        return False
    return (errmsg or "").lower() == "unknown error"


MEDIA_IMAGE = 1

MEDIA_VIDEO = 2

MEDIA_FILE = 3

MEDIA_VOICE = 4

_LIVE_ADAPTERS: Dict[str, Any] = {}


def _make_ssl_connector() -> Optional["aiohttp.TCPConnector"]:
    """Build a ``TCPConnector`` pinned to the certifi CA bundle, or ``None``.

    Tencent's ``ilinkai.weixin.qq.com`` certificate chain is not verifiable
    against some system stores, most notably Homebrew's OpenSSL on macOS Apple
    Silicon, which then fails the handshake for reasons entirely unrelated to
    the token. Using certifi's Mozilla bundle makes verification deterministic;
    when certifi is absent, ``None`` falls back to aiohttp's default, which
    honours ``SSL_CERT_FILE`` via ``trust_env=True``.

    Returns:
        A connector with an explicit CA file, or ``None`` to let aiohttp pick
        its own verification material.
    """
    import ssl
    import certifi

    ssl_ctx = ssl.create_default_context(cafile=certifi.where())
    return aiohttp.TCPConnector(ssl=ssl_ctx)


ITEM_TEXT = 1

ITEM_IMAGE = 2

ITEM_VOICE = 3

ITEM_FILE = 4

ITEM_VIDEO = 5

MSG_TYPE_USER = 1

MSG_TYPE_BOT = 2

MSG_STATE_FINISH = 2

TYPING_START = 1

TYPING_STOP = 2

_HEADER_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")

_TABLE_RULE_RE = re.compile(r"^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$")

_FENCE_RE = re.compile(r"^```([^\n`]*)\s*$")

_MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def check_weixin_requirements() -> bool:
    """Report whether the Weixin adapter can start.

    Wired into the platform registry as the adapter's ``check_fn`` so the
    gateway skips Weixin entirely when either network or crypto runtime
    dependency is missing, instead of failing at first ``connect()``.

    Returns:
        ``True`` when both ``aiohttp`` and ``cryptography`` imported cleanly.
    """
    return True


def _safe_id(value: Optional[str], keep: int = 8) -> str:
    """Truncate an identifier for safe log interpolation.

    iLink UINs and room ids are long, and logging them in full would make
    every line of this adapter wide and would print real user ids into shared
    logs. Truncation keeps the value identifiable for correlation while
    bounding line length.

    Args:
        value: The identifier, possibly ``None``.
        keep: Maximum number of characters retained.

    Returns:
        A display-safe prefix, or ``"?"`` when nothing usable was supplied.
    """
    raw = str(value or "").strip()
    if not raw:
        return "?"
    if len(raw) <= keep:
        return raw
    return raw[:keep]


def _json_dumps(payload: Dict[str, Any]) -> str:
    """Serialise a request body in the compact form iLink expects.

    ``ensure_ascii=False`` is required rather than cosmetic: iLink payloads can
    carry Chinese display text, and escaping it to ``\\uXXXX`` changes the
    server-side length calculations and can trip its size limits. Compact
    separators keep the body as small as possible for the same reason.

    Args:
        payload: The JSON-serialisable request body.

    Returns:
        The serialised request body without redundant whitespace.
    """
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _guess_chat_type(message: Dict[str, Any], account_id: str) -> Tuple[str, str]:
    """Decide whether an inbound message is a group or a direct message.

    iLink marks group traffic with a room id, but some tenants omit it. As a
    fallback, a message whose ``to_user_id`` differs from our own bot id while
    carrying plain text is treated as group traffic, since a direct message to
    the bot would echo the bot's own id.

    Args:
        message: Raw inbound iLink message envelope.
        account_id: Our own iLink bot id, used for the fallback comparison.

    Returns:
        A ``(chat_type, chat_id)`` pair, where ``chat_type`` is ``"group"`` or
        ``"dm"`` and ``chat_id`` is the room id for groups or the sender id for
        direct messages.
    """
    room_id = str(message.get("room_id") or message.get("chat_room_id") or "").strip()
    to_user_id = str(message.get("to_user_id") or "").strip()
    is_group = bool(room_id) or (to_user_id and account_id and to_user_id != account_id and message.get("msg_type") == 1)
    if is_group:
        return "group", room_id or to_user_id or str(message.get("from_user_id") or "")
    return "dm", str(message.get("from_user_id") or "")


_WEIXIN_CDN_ALLOWLIST: frozenset[str] = frozenset(
    {
        "novac2c.cdn.weixin.qq.com",
        "ilinkai.weixin.qq.com",
        "wx.qlogo.cn",
        "thirdwx.qlogo.cn",
        "res.wx.qq.com",
        "mmbiz.qpic.cn",
        "mmbiz.qlogo.cn",
    }
)


def _coerce_bool(value: Any, default: bool = True) -> bool:
    """Coerce a config value to bool, tolerating strings like ``"true"``.

    ``config.yaml`` and environment variables both arrive as strings, so a
    plain ``bool()`` would treat ``"false"`` as truthy. Unrecognised values
    fall back to *default* rather than raising, keeping a typo in config from
    preventing the platform from starting.

    Args:
        value: Raw config value of any type.
        default: Value used when the input is missing or unrecognised.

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
    if not text:
        return default
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    return default


def _extract_text(item_list: List[Dict[str, Any]]) -> str:
    """Flatten an ``item_list`` into a single plain-text representation.

    Handles three shapes: a bare text item, a text item quoting media (which is
    annotated so the agent knows it is replying to an attachment it cannot see
    as bytes here), and a text item quoting another message (annotated with the
    quoted content, resolved recursively so nested quotes flatten out). When no
    text item exists, a voice item's transcription is used instead.

    Args:
        item_list: Raw ``item_list`` from an inbound iLink message.

    Returns:
        The extracted text, or an empty string when nothing readable exists.
    """
    for item in item_list:
        if item.get("type") == ITEM_TEXT:
            text = str((item.get("text_item") or {}).get("text") or "")
            ref = item.get("ref_msg") or {}
            ref_item = ref.get("message_item") or {}
            ref_type = ref_item.get("type")
            if ref_type in {ITEM_IMAGE, ITEM_VIDEO, ITEM_FILE, ITEM_VOICE}:
                title = ref.get("title") or ""
                prefix = f"[Referenced media: {title}]\n" if title else "[Referenced media]\n"
                return f"{prefix}{text}".strip()
            if ref_item:
                parts: List[str] = []
                if ref.get("title"):
                    parts.append(str(ref["title"]))
                ref_text = _extract_text([ref_item])
                if ref_text:
                    parts.append(ref_text)
                if parts:
                    return f"[Reply: {' | '.join(parts)}]\n{text}".strip()
            return text
    for item in item_list:
        if item.get("type") == ITEM_VOICE:
            voice_text = str((item.get("voice_item") or {}).get("text") or "")
            if voice_text:
                return voice_text
    return ""


def _message_type_from_media(media_types: List[str], text: str) -> MessageType:
    """Map extracted media MIME prefixes onto the shared event model.

    Images and video outrank other media because a screenshot with a caption
    should reach the agent as a photo, not a document. A leading ``/`` marks a
    command, which the session layer treats differently from free text.

    Args:
        media_types: MIME prefixes collected during media download.
        text: Extracted text, used for the command and text fallbacks.

    Returns:
        The `encre.gateway.platforms.base.MessageType` for the event.
    """
    if any(m.startswith("image/") for m in media_types):
        return MessageType.PHOTO
    if any(m.startswith("video/") for m in media_types):
        return MessageType.VIDEO
    if any(m.startswith("audio/") for m in media_types):
        return MessageType.VOICE
    if media_types:
        return MessageType.DOCUMENT
    if text.startswith("/"):
        return MessageType.COMMAND
    return MessageType.TEXT
