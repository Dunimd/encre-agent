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
Matrix connector shared constants and pure helpers.

No adapter state lives here: this module is imported by every Matrix mixin.

"""

import mimetypes
import os
import re
from pathlib import Path
from typing import Any, Dict
from urllib.parse import urlsplit, urlunsplit


from encre.pluginapi.system import get_data_dir
from encre.pluginapi.system import get_logger


logger = get_logger(__name__)

# Outbound chunk size. Matrix permits very large events (~65 KB), but some
# clients render oversized bodies poorly, so long messages are split here.
# _resolve_max_message_length clamps any configured value into [500, ceiling],
# keeping Markdown tables from being cut mid-row at small chunk sizes.
DEFAULT_MAX_MESSAGE_LENGTH = 16000

MATRIX_MAX_MESSAGE_LENGTH_CEILING = 65535


def _resolve_max_message_length(config) -> int:
    """Resolve the outbound chunk size.

    Resolution order: ``config.extra["max_message_length"]``, then the
    ``MATRIX_MAX_MESSAGE_LENGTH`` environment variable, then the ``max_message_length``
    advertised by the ``matrix`` entry in the plugin registry, and finally
    :data:`DEFAULT_MAX_MESSAGE_LENGTH`.

    Args:
        config: Platform configuration carrying an ``extra`` mapping.

    Returns:
        An integer chunk size clamped to ``[500, MATRIX_MAX_MESSAGE_LENGTH_CEILING]``.
        A value that cannot be parsed as an integer falls back to the default.
    """

    extra = getattr(config, "extra", {}) or {}

    raw = extra.get("max_message_length")

    if raw is None:
        raw = os.getenv("MATRIX_MAX_MESSAGE_LENGTH")

    if raw is None:
        try:
            from encre.pluginapi.gateway import platform_registry

            entry = platform_registry.get("matrix")

            if entry and entry.max_message_length:
                raw = entry.max_message_length

        except Exception:
            pass

    if raw is None:
        return DEFAULT_MAX_MESSAGE_LENGTH

    try:
        value = int(raw)

    except (TypeError, ValueError):
        return DEFAULT_MAX_MESSAGE_LENGTH

    return max(500, min(value, MATRIX_MAX_MESSAGE_LENGTH_CEILING))


# Module-level alias kept for callers and tests that read a constant name.

MAX_MESSAGE_LENGTH = DEFAULT_MAX_MESSAGE_LENGTH


# E2EE key and sync-state store location. Going through get_data_dir() means
# every configured profile owns its own Matrix store instead of sharing one.


def _get_encre_dir(*paths):
    """Join *paths* onto the per-profile Encre data directory.

    Routing through :func:`encre.config.get_data_dir` rather than a fixed path
    is what lets each configured profile keep separate Matrix store and sync
    state on disk.

    Args:
        paths: Path segments appended after the data directory.

    Returns:
        A :class:`pathlib.Path` for the composed location. The directory is not
        created here; callers create it lazily on first write.
    """

    from pathlib import Path

    return Path(get_data_dir(), *paths)


_STORE_DIR = _get_encre_dir("gateway", "connectors", "matrix", "store")

_CRYPTO_DB_PATH = _STORE_DIR / "crypto.db"


# Grace period in seconds: messages timestamped further before startup than this
# are treated as initial-sync backfill and dropped.

_STARTUP_GRACE_SECONDS = 5


_OUTBOUND_MENTION_RE = re.compile(r"(?<![\w/])(@[0-9A-Za-z._=/-]+:[0-9A-Za-z.-]+(?::\d+)?)")


_E2EE_INSTALL_HINT = "Install with: pip install 'mautrix[encryption]' asyncpg aiosqlite  (requires libolm C library)"


_MATRIX_IMAGE_FILENAME_EXTS = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".png",
        ".gif",
        ".webp",
        ".bmp",
        ".svg",
        ".heic",
        ".heif",
        ".avif",
    }
)


_MATRIX_MODEL_PICKER_REACTIONS = (
    "1\ufe0f\u20e3",
    "2\ufe0f\u20e3",
    "3\ufe0f\u20e3",
    "4\ufe0f\u20e3",
    "5\ufe0f\u20e3",
    "6\ufe0f\u20e3",
    "7\ufe0f\u20e3",
    "8\ufe0f\u20e3",
    "9\ufe0f\u20e3",
    "\U0001f51f",
)


# Choice pickers (/reasoning, /fast) can need more than ten slots (eight effort
# levels + none + reset/show/hide = 12), so the keycap set is extended with
# lettered squares.

_MATRIX_CHOICE_PICKER_REACTIONS = _MATRIX_MODEL_PICKER_REACTIONS + (
    "\U0001f170\ufe0f",  # keycap A
    "\U0001f171\ufe0f",  # keycap B
)


_MATRIX_CAPABILITIES: Dict[str, str] = {
    "text": "yes",
    "threads": "yes",
    "reactions": "yes",
    "approvals": "yes",
    "model picker": "yes",
    "thinking panes": "yes",
    "images": "yes",
    "multiple images": "yes",
    "files": "yes",
    "voice/audio": "yes",
    "video": "yes",
    "E2EE": "off / optional / required",
    "diagnostics": "yes",
}


def get_matrix_capabilities() -> Dict[str, str]:
    """Return a copy of the Matrix gateway capability matrix.

    Consumed by docs generation and release checks to report which features the
    Matrix connector exposes.

    Returns:
        A fresh dict of ``capability -> description`` pairs that callers are free
        to mutate.
    """

    return dict(_MATRIX_CAPABILITIES)


def _looks_like_matrix_image_filename(text: str) -> bool:
    """Return True when Matrix image body text is just the transport filename.

    Matrix ``m.image`` events populate ``content.body`` with the uploaded filename
    when the user added no caption. Treating that filename as user-authored text
    would confuse downstream vision enrichment.

    Returns:
        True only for a single path component carrying an image extension, either
        recognised by :func:`mimetypes.guess_type` or listed in
        ``_MATRIX_IMAGE_FILENAME_EXTS``. Multi-line text, directory-looking input,
        and extensionless names return False.
    """

    candidate = str(text or "").strip()

    if not candidate or "\n" in candidate or candidate.endswith("/"):
        return False

    name = Path(candidate).name

    if not name or name != candidate:
        return False

    suffix = Path(name).suffix.lower()

    if not suffix:
        return False

    guessed_type, _ = mimetypes.guess_type(name)

    if guessed_type and guessed_type.startswith("image/"):
        return True

    return suffix in _MATRIX_IMAGE_FILENAME_EXTS


def _matrix_event_timestamp_seconds(event: Any) -> float:
    """Return a Matrix event timestamp in seconds, accepting ms or sec values.

    Reads ``event.timestamp`` first and falls back to
    ``event.server_timestamp``.

    Args:
        event: Matrix event carrying an integer timestamp.

    Returns:
        The timestamp in seconds, or ``0.0`` when it is absent or unparsable.
        Values above ``10_000_000_000`` are treated as milliseconds and scaled
        down by a thousand.
    """

    raw_ts = getattr(event, "timestamp", None) or getattr(event, "server_timestamp", None) or 0

    if not raw_ts:
        return 0.0

    try:
        ts = float(raw_ts)

    except (TypeError, ValueError):
        return 0.0

    # Matrix origin_server_ts is in milliseconds, but some test doubles and SDK
    # objects expose seconds; leave those untouched so they do not become
    # 1970-era timestamps.

    if ts > 10_000_000_000:
        return ts / 1000.0

    return ts


def _create_matrix_session(proxy_url: str | None):
    """Create an ``aiohttp.ClientSession`` whose proxy applies to every request.

    mautrix's ``HTTPAPI._send()`` calls ``session.request()`` without forwarding
    per-request ``proxy=`` kwargs, so the proxy has to be attached at session
    scope. HTTP(S) proxies use aiohttp's native ``proxy=`` parameter, which sets
    a default for all requests; SOCKS proxies need ``aiohttp_socks.ProxyConnector``
    instead (connector-level).

    Args:
        proxy_url: Resolved proxy URL, or ``None`` when no proxy is configured.

    Returns:
        A ``ClientSession`` with :data:`trust_env` enabled when no proxy is set,
        so ``HTTP_PROXY`` / ``HTTPS_PROXY`` are honoured automatically.
    """

    import aiohttp

    if not proxy_url:
        return aiohttp.ClientSession(trust_env=True)

    if proxy_url.split("://")[0].lower().startswith("socks"):
        from aiohttp_socks import ProxyConnector

        return aiohttp.ClientSession(
            connector=ProxyConnector.from_url(proxy_url, rdns=True),
        )

    return aiohttp.ClientSession(proxy=proxy_url)


def _redact_matrix_value(value: Any) -> str:
    """Return a safe, non-reversible placeholder for Matrix diagnostics.

    Anything non-empty collapses to ``"***"`` so tokens, keys, and device
    identifiers never appear in logs; empty input stays empty.

    Args:
        value: Value to redact.

    Returns:
        ``"***"`` for non-blank input, ``""`` for blank input.
    """

    text = str(value or "").strip()

    if not text:
        return ""

    return "***"


def _redact_url_for_log(url: str) -> str:
    """Strip the query string and fragment from a URL before logging it.

    Signed Matrix media links carry bearer-style tokens in their query string, so
    only scheme, host, and path are safe to print. Input that carries neither a
    scheme nor a host is handled by splitting on ``?`` and ``#`` directly.

    Args:
        url: URL to redact.

    Returns:
        The redacted URL, or ``"<url>"`` when it cannot be parsed at all.
    """

    try:
        parts = urlsplit(str(url))

        if not parts.scheme and not parts.netloc:
            return str(url).split("?", 1)[0].split("#", 1)[0]

        return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))

    except Exception:
        return "<url>"
