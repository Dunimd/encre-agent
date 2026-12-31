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

"""Shared constants, logger, and small helpers for the Google Chat connector."""

import json
import os
import re
from pathlib import Path as _Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from encre.pluginapi import Platform
from encre.pluginapi.gateway import MessageType
from encre.pluginapi.system import get_logger

# Register the dynamic ``google_chat`` enum member at module import time.
# ``_missing_()`` caches the pseudo-member in *both* ``_value2member_map_``
# and ``_member_map_``, so once this call has run ``Platform.GOOGLE_CHAT``
# also resolves through attribute access.
Platform("google_chat")

# Pin the logger name to the gateway's canonical module path so operator
# log filters, grep aliases, and the gateway's bundled log views keep
# matching.
logger = get_logger(__name__)

# Validates the Pub/Sub subscription resource name format expected in config.
_SUBSCRIPTION_PATH_RE = re.compile(r"^projects/(?P<project>[^/]+)/subscriptions/(?P<sub>[^/]+)$")

# Service-account scopes. ``chat.bot`` covers the bot's own messaging
# operations (messages.create / patch / delete, space metadata,
# memberships, and media.download for inbound user attachments). The bot
# cannot call media.upload -- Google requires user OAuth for that
# endpoint, and no scope adjustment changes it.
#
# Native attachment delivery (bot -> user) therefore goes through the
# separate user-OAuth flow in ``oauth.py``: the user grants the bot the
# ``chat.messages.create`` scope ONCE via an in-chat consent flow, and the
# bot then calls media.upload on the user's behalf when sending files.
# See https://developers.google.com/chat/api/guides/auth/users
_CHAT_SCOPES = [
    "https://www.googleapis.com/auth/chat.bot",
    "https://www.googleapis.com/auth/pubsub",
]

# Google Chat's hard text-message limit is 4096 characters; leave margin.
_MAX_TEXT_LENGTH = 4000

# Per-space counter of 429 responses; log a warning once it passes this value.
_RATE_LIMIT_WARN_THRESHOLD = 5

# Outbound retry parameters. Google's Chat REST API returns transient 5xx
# and 429 occasionally -- without a retry wrapper, a single hiccup drops a
# user-visible message. Backoff stays bounded so a genuine outage is still
# surfaced quickly instead of being retried for a long time.
_RETRY_MAX_ATTEMPTS = 3
_RETRY_BASE_DELAY = 1.0
_RETRY_MAX_DELAY = 8.0
_RETRY_JITTER = 0.3
_RETRYABLE_HTTP_STATUSES = frozenset({429, 500, 502, 503, 504})
_CARD_WIDGET_TYPES = frozenset(
    {
        "text",
        "text_paragraph",
        "decorated_text",
        "buttons",
        "button_list",
        "selection",
        "selection_input",
        "image",
        "divider",
    }
)

# Sentinel stored in ``_typing_messages`` once ``send()`` has rewritten the
# typing marker into the agent's real response. It keeps ``send_typing``
# from posting a fresh placeholder and tells ``stop_typing`` to skip the
# delete call so the response we just patched is not replaced by a
# deletion tombstone.
_TYPING_CONSUMED_SENTINEL = "<consumed>"


def check_google_chat_requirements() -> bool:
    """Return whether the Google Chat dependencies are available.

    The google-cloud + googleapiclient stack is declared in pyproject.toml
    and imported eagerly, so a successfully imported module implies the
    dependencies are installed.

    Returns:
        Always ``True`` once this module has been imported.
    """
    return True


def _is_retryable_error(exc: BaseException) -> bool:
    """Classify an outbound API failure as transient (retryable) or permanent.

    Treated as transient:
      - HTTP 429 (rate-limited)
      - HTTP 5xx (server errors)
      - Network/transport failures (timeout, connection reset, DNS)

    NOT retried: authentication errors (401/403), client errors (any 4xx
    other than 429), and well-formed non-retryable failures -- those point
    at a misconfiguration or a revoked token rather than a hiccup.
    """
    # googleapiclient.errors.HttpError carries resp.status.
    resp = getattr(exc, "resp", None)
    status = getattr(resp, "status", None)
    if isinstance(status, int):
        return status in _RETRYABLE_HTTP_STATUSES
    # Fallback heuristics for SSL/socket errors that carry no HTTP status:
    # match the wording commonly used at the transport layer.
    text = str(exc).lower()
    if "timeout" in text or "timed out" in text:
        return True
    if "connection" in text and ("reset" in text or "refused" in text or "aborted" in text):
        return True
    if "broken pipe" in text or "remote disconnected" in text:
        return True
    return False


# Hostnames trusted to host Google Chat attachment download URIs. Anything
# else is rejected by `_is_google_owned_host`, which blocks the SSRF scenario
# where a crafted event points downloadUri at a non-Google endpoint (for
# example the GCE/GKE metadata service at 169.254.169.254) and the bot's
# Service Account bearer token gets attached to that outbound request.
_TRUSTED_ATTACHMENT_HOSTS = (
    "googleapis.com",
    "chat.google.com",
    "drive.google.com",
    "docs.google.com",
    "lh3.googleusercontent.com",
    "lh4.googleusercontent.com",
    "lh5.googleusercontent.com",
    "lh6.googleusercontent.com",
)


def _is_google_owned_host(url: str) -> bool:
    """Return True iff *url* is https and targets a Google-owned domain."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    return any(host == h or host.endswith("." + h) for h in _TRUSTED_ATTACHMENT_HOSTS)


def _redact_sensitive(text: str) -> str:
    """Sanitize subscription paths and email-like tokens from an error string."""
    if not text:
        return text
    text = re.sub(
        r"projects/[^/\s]+/subscriptions/[^/\s]+",
        "projects/<redacted>/subscriptions/<redacted>",
        text,
    )
    text = re.sub(
        r"projects/[^/\s]+/topics/[^/\s]+",
        "projects/<redacted>/topics/<redacted>",
        text,
    )
    text = re.sub(
        r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.iam\.gserviceaccount\.com",
        "<sa>@<project>.iam.gserviceaccount.com",
        text,
    )
    return text


def _mime_for_message_type(mime: str) -> MessageType:
    """Map a MIME string to an Encre ``MessageType``."""
    if not mime:
        return MessageType.DOCUMENT
    if mime.startswith("image/"):
        return MessageType.PHOTO
    if mime.startswith("audio/"):
        return MessageType.AUDIO
    if mime.startswith("video/"):
        return MessageType.VIDEO
    return MessageType.DOCUMENT


# Invisible Unicode codepoints that render as a missing-glyph box in Google
# Chat's restricted font stack. ZWJ/ZWNJ/ZWS are the glue inside composite
# emoji and bidirectional text; Variation Selectors control text-vs-emoji
# presentation but Chat ignores them and often shows a blank box.
_INVISIBLE_RE = re.compile(
    "["
    "\u200b"  # Zero-Width Space
    "\u200c"  # Zero-Width Non-Joiner
    "\u200d"  # Zero-Width Joiner (ZWJ)
    "\u200e\u200f"  # LTR / RTL marks
    "\u2060"  # Word Joiner
    "\ufeff"  # BOM / Zero-Width No-Break Space
    "\ufe00-\ufe0f"  # Variation Selectors 1-16 (VS1-VS16)
    "\U000e0100-\U000e01ef"  # Variation Selectors 17-256
    "]"
)


def format_message(content: str) -> str:
    """Convert standard Markdown to Google Chat's formatting dialect.

    Google Chat renders a small subset: ``*bold*``, ``_italic_``,
    ``~strikethrough~``, fenced/inline code. Standard Markdown constructs
    (``**bold**``, ``# headers``, ``[text](url)``) do not render and need
    conversion before they reach Chat.

    Code blocks (fenced AND inline) are protected from transformation via
    placeholder substitution so backticks-wrapped content with literal
    asterisks or brackets stays intact. Invisible Unicode codepoints that
    render as tofu in Chat's restricted font stack are stripped at the end.
    Empty/None input passes through unchanged.
    """
    if not content:
        return content

    text = content
    placeholders: Dict[str, str] = {}
    counter = [0]

    def _ph(value: str) -> str:
        key = f"\x00GC{counter[0]}\x00"
        counter[0] += 1
        placeholders[key] = value
        return key

    # Shield fenced and inline code spans from every later pass. Fenced
    # blocks are protected before inline spans so a backtick inside a
    # fenced block cannot open a false span.
    text = re.sub(
        r"(```(?:[^\n]*\n)?[\s\S]*?```)",
        lambda m: _ph(m.group(0)),
        text,
    )
    text = re.sub(r"(`[^`]+`)", lambda m: _ph(m.group(0)), text)

    # Heading (## Title) -> *Title*: Google Chat has no heading concept, so
    # a bolded line is the closest visual equivalent.
    text = re.sub(
        r"^#{1,6}\s+(.+)$",
        lambda m: _ph(f"*{m.group(1).strip()}*"),
        text,
        flags=re.MULTILINE,
    )

    # Bold and italic together: ***text*** -> *_text_*.
    text = re.sub(
        r"\*\*\*(.+?)\*\*\*",
        lambda m: _ph(f"*_{m.group(1)}_*"),
        text,
    )

    # Bold: **text** -> *text*, since Google Chat uses single asterisks
    # for emphasis.
    text = re.sub(
        r"\*\*(.+?)\*\*",
        lambda m: _ph(f"*{m.group(1)}*"),
        text,
    )

    # Markdown link [text](url) -> <url|text>, the angle-bracket link
    # syntax Google Chat renders as a hyperlink.
    text = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda m: _ph(f"<{m.group(2)}|{m.group(1)}>"),
        text,
    )

    # Drop the invisible codepoints that would render as tofu boxes.
    text = _INVISIBLE_RE.sub("", text)

    # Collapse the double spaces left behind by the stripping.
    text = re.sub(r"  +", " ", text)

    # Hand the protected spans back as literal text.
    for key, value in placeholders.items():
        text = text.replace(key, value)

    return text


class _ThreadCountStore:
    """Per-(chat_id, thread_name) inbound message counter, persisted to disk.

    Drives the DM main-flow vs side-thread heuristic:

    - prev_count == 0 (first time we see this thread) -> "main flow":
      Google Chat just auto-created a fresh thread for the user's
      top-level message. Treat it as part of the shared DM session;
      bot replies at top-level (no thread.name on outbound).
    - prev_count >= 1 (we've already seen this thread) -> "side thread":
      user explicitly engaged a thread that's been around. Isolate
      session by thread, route bot reply into that thread.

    Persistence is essential: without it, every gateway restart wipes
    counts and active side-threads silently demote to "main flow",
    which leaks main-flow context into the user's isolated thread.

    File format (JSON):
        {"<chat_id>": {"<thread_name>": <int_count>, ...}, ...}

    Failure modes are non-fatal: a missing or corrupt file resets to
    empty (logged as warning) so the adapter never crashes on disk
    issues. The next ``incr`` will write a fresh file.

    Save strategy: write-through after every ``incr``. The file is
    tiny (a few KB even for very active bots), so the simplicity of
    write-through outweighs the cost of debouncing.
    """

    def __init__(self, path: _Path):
        self._path = path
        self._counts: Dict[str, Dict[str, int]] = {}
        self._loaded = False

    def load(self) -> None:
        """Load counts from disk. Idempotent; safe to call repeatedly."""
        self._loaded = True
        if not self._path.exists():
            self._counts = {}
            return
        try:
            from encre.pluginapi.system import read_json

            data = read_json(self._path, default={})
        except json.JSONDecodeError as exc:
            logger.warning(
                "thread-count store at %s is corrupt; starting fresh: %s",
                self._path,
                exc,
            )
            self._counts = {}
            return
        except OSError as exc:
            logger.warning(
                "could not read thread-count store at %s: %s",
                self._path,
                exc,
            )
            self._counts = {}
            return
        # Validate the shape: anything off-schema is dropped rather than raising.
        clean: Dict[str, Dict[str, int]] = {}
        if isinstance(data, dict):
            for chat_id, threads in data.items():
                if not isinstance(chat_id, str) or not isinstance(threads, dict):
                    continue
                clean_threads: Dict[str, int] = {}
                for thread_name, count in threads.items():
                    if isinstance(thread_name, str) and isinstance(count, int):
                        clean_threads[thread_name] = count
                if clean_threads:
                    clean[chat_id] = clean_threads
        self._counts = clean

    def get(self, chat_id: str, thread_name: str) -> int:
        """Return the stored count for ``(chat_id, thread_name)``, or 0."""
        return self._counts.get(chat_id, {}).get(thread_name, 0)

    def incr(self, chat_id: str, thread_name: str) -> int:
        """Increment the count and write through to disk.

        Returns the PRE-increment value, which is the actual input to the
        main-flow vs side-thread heuristic.
        """
        chat_counts = self._counts.setdefault(chat_id, {})
        prev = chat_counts.get(thread_name, 0)
        chat_counts[thread_name] = prev + 1
        self._save()
        return prev

    def _save(self) -> None:
        """Write the counts dict to disk. Failures are non-fatal."""
        try:
            from encre.pluginapi.system import write_json

            write_json(self._path, self._counts, indent=None)
        except OSError as exc:
            logger.warning(
                "could not persist thread-count store to %s: %s",
                self._path,
                exc,
            )


def _resolve_env_setting(extra: Dict[str, Any], key: str, env_name: str) -> str:
    """Return a config value with its environment-variable fallback."""
    value = extra.get(key)
    if value is not None:
        text = str(value).strip()
        if text:
            return text
    return str(os.getenv(env_name, "") or "").strip()


def resolve_transport_settings(extra: Optional[Dict[str, Any]] = None) -> Tuple[str, str, str]:
    """Resolve ``(project_id, subscription_name, http_events_url)``.

    Config ``extra`` wins; environment variables provide documented
    fallbacks so env-only deployments behave identically whether or not
    ``_env_enablement`` seeded the config.
    """
    extra = extra or {}
    project = _resolve_env_setting(extra, "project_id", "GOOGLE_CHAT_PROJECT_ID")
    subscription = _resolve_env_setting(extra, "subscription_name", "GOOGLE_CHAT_SUBSCRIPTION_NAME")
    http_events_url = _resolve_env_setting(extra, "http_events_url", "GOOGLE_CHAT_HTTP_EVENTS_URL")
    return project, subscription, http_events_url


def chunk_text(text: str) -> List[str]:
    """Split *text* into Chat-size-safe pieces without breaking paragraphs.

    Google Chat's hard limit is 4096 characters per message;
    ``_MAX_TEXT_LENGTH`` (4000) leaves margin for UTF-8 expansion and
    Chat-side escaping. The split point prefers the last newline before the
    cutoff if it lies in the back half of the window.
    """
    if not text:
        return []
    if len(text) <= _MAX_TEXT_LENGTH:
        return [text]
    chunks: List[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= _MAX_TEXT_LENGTH:
            chunks.append(remaining)
            break
        cut = remaining.rfind("\n", 0, _MAX_TEXT_LENGTH)
        if cut < _MAX_TEXT_LENGTH // 2:
            cut = _MAX_TEXT_LENGTH
        chunks.append(remaining[:cut])
        remaining = remaining[cut:].lstrip()
    return chunks
