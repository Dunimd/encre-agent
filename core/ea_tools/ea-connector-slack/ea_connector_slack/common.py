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

"""Shared state, pure helpers and retry policies for the Slack connector package."""

import asyncio
import contextvars
import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from slack_sdk.http_retry.builtin_async_handlers import (
    AsyncConnectionErrorRetryHandler,
    AsyncRateLimitErrorRetryHandler,
    AsyncServerErrorRetryHandler,
)

from encre.pluginapi.system import get_logger
from encre.pluginapi.gateway import (
    is_host_excluded_by_no_proxy,
    resolve_proxy_url,
    safe_url_for_log,
)

logger = get_logger(__name__)

# Carries the user_id of the user who invoked the current slash command.
# Written by _handle_slash_command and read by send() so that, when several
# users issue commands in the same channel at once, send() picks the
# stashed response_url belonging to that user. ContextVars are copied into
# child asyncio tasks (Python 3.7+), so the value written in the
# _handle_slash_command task is still visible inside the child task that
# runs _process_message_background.
_slash_user_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "_slash_user_id",
    default=None,
)


@dataclass
class _ThreadContextCache:
    """One cached retrieval of the upstream context of a Slack thread."""

    content: str
    fetched_at: float = field(default_factory=time.monotonic)
    message_count: int = 0
    parent_text: str = ""  # Verbatim text of the thread's parent message, surfaced as reply_to_text.
    parent_only: bool = False  # True for a cheap parent-only cache entry (content is empty).


def check_slack_requirements() -> bool:
    """Report whether the Slack dependency stack is available.

    Returns:
        True because ``slack_bolt``, ``slack_sdk`` and ``aiohttp`` are direct,
        declared dependencies of this bundled plugin.
    """
    return True


def _extract_text_from_slack_blocks(blocks: list) -> str:
    """Turn Slack Block Kit blocks into readable text, quotes included.

    Slack's WYSIWYG composer posts messages whose ``blocks`` array holds
    ``rich_text`` elements. A forwarded or quoted message arrives as nested
    ``rich_text_quote`` elements that the event's plain ``text`` field does
    not contain at all.

    This helper walks that rich-text tree recursively and emits readable
    lines, keeping quotes, list items and preformatted sections intact so the
    agent receives the forwarded/quoted content rather than only the lossy
    plain-text field.

    Args:
        blocks: The ``blocks`` array from a Slack message event.

    Returns:
        The rendered text, or ``""`` when ``blocks`` is empty or holds no
        ``rich_text`` payload.
    """
    if not blocks:
        return ""

    parts: list[str] = []

    def _render_inline_elements(elements: list) -> str:
        """Flatten the inline elements of one ``rich_text`` section to text.

        Args:
            elements: The ``rich_text`` child elements of a section.

        Returns:
            The inline text of those elements, concatenated in order.
        """
        pieces: list[str] = []
        for el in elements:
            el_type = el.get("type", "")
            if el_type == "text":
                pieces.append(el.get("text", ""))
            elif el_type == "link":
                url = el.get("url", "")
                text = el.get("text", "") or url
                pieces.append(f"{text} ({url})")
            elif el_type == "channel":
                pieces.append(f"<#{el.get('channel_id', '')}>")
            elif el_type == "user":
                pieces.append(f"<@{el.get('user_id', '')}>")
            elif el_type == "usergroup":
                pieces.append(f"<!subteam^{el.get('usergroup_id', '')}>")
            elif el_type == "emoji":
                pieces.append(f":{el.get('name', '')}:")
            elif el_type == "broadcast":
                pieces.append(f"<!{el.get('range', 'here')}>")
            elif el_type == "date":
                pieces.append(el.get("fallback", ""))
        return "".join(pieces)

    def _append_line(text: str, quote_depth: int = 0, bullet: str = "") -> None:
        """Append a single rendered Slack block line to the extraction buffer.

        Assembles ``quote prefix + bullet + text`` and appends it to the
        ``parts`` list owned by :func:`_extract_text_from_slack_blocks`,
        which joins the buffer with newlines before returning.

        Args:
            text: The rendered inline content of the line.
            quote_depth: How many ``rich_text_quote`` wrappers enclose the
                line; each level adds one ``"> "`` marker so nested quotes
                remain distinguishable in the prompt.
            bullet: Optional list marker (``"- "`` / ``"1. "``) placed before
                the text.

        Note:
            Lines that are empty or whitespace-only are skipped, so a list or
            quote marker never shows up as a bare empty line in the agent's
            context.
        """
        if not text or not text.strip():
            return
        prefix = ((">" * quote_depth) + " ") if quote_depth else ""
        parts.append(f"{prefix}{bullet}{text}".rstrip())

    def _walk_elements(elements: list, quote_depth: int = 0, bullet: str = "") -> None:
        """Render Slack ``rich_text`` elements to plain lines, recursively.

        Dispatches on each element's ``type`` and emits readable text through
        :func:`_append_line`, passing ``quote_depth`` and ``bullet`` along so
        nested quotes and lists keep their visual structure in the extracted
        string.

        Args:
            elements: ``rich_text`` child elements from one block.
            quote_depth: How many ``rich_text_quote`` wrappers enclose this
                node; each level adds one ``">"`` prefix.
            bullet: List marker to prefix, inherited from an enclosing
                ``rich_text_list``.

        Note:
            ``rich_text_preformatted`` comes back out as a fenced code block so
            the agent sees code as code. An element type that is not
            recognised is rendered inline instead of being discarded.
        """
        for elem in elements:
            elem_type = elem.get("type", "")

            if elem_type == "rich_text_section":
                _append_line(
                    _render_inline_elements(elem.get("elements", [])),
                    quote_depth=quote_depth,
                    bullet=bullet,
                )
            elif elem_type == "rich_text_quote":
                _walk_elements(elem.get("elements", []), quote_depth=quote_depth + 1)
            elif elem_type == "rich_text_list":
                list_style = elem.get("style")
                for idx, item in enumerate(elem.get("elements", [])):
                    item_bullet = "—" if list_style == "bullet" else f"{idx + 1}. "
                    _walk_elements([item], quote_depth=quote_depth, bullet=item_bullet)
            elif elem_type == "rich_text_preformatted":
                code_lines: list[str] = []
                for child in elem.get("elements", []):
                    child_type = child.get("type", "")
                    if child_type == "rich_text_section":
                        rendered = _render_inline_elements(child.get("elements", []))
                    else:
                        rendered = _render_inline_elements([child])
                    if rendered:
                        code_lines.append(rendered)
                code_text = "\n".join(code_lines)
                if code_text:
                    lang = elem.get("language", "")
                    _append_line(
                        f"```{lang}\n{code_text}\n```",
                        quote_depth=quote_depth,
                        bullet=bullet,
                    )
            else:
                rendered = _render_inline_elements([elem])
                if rendered:
                    _append_line(rendered, quote_depth=quote_depth, bullet=bullet)

    for block in blocks:
        if (block or {}).get("type") == "rich_text":
            _walk_elements(block.get("elements", []))

    return "\n".join(parts)


def _serialize_slack_blocks_for_agent(blocks: list, max_chars: int = 6000) -> str:
    """Return a compact, redacted JSON view of the message's Block Kit payload.

    Args:
        blocks: The message's ``blocks`` array.
        max_chars: Maximum length of the returned payload; anything longer is
            cut off and marked with an ellipsis.

    Returns:
        A fenced JSON code block holding the pruned Block Kit payload, or
        ``""`` when ``blocks`` is empty or consists solely of ``rich_text``
        blocks (which :func:`_extract_text_from_slack_blocks` renders
        directly).
    """
    if not blocks:
        return ""

    if all((block or {}).get("type") == "rich_text" for block in blocks):
        return ""

    scalar_allowlist = {
        "type",
        "block_id",
        "action_id",
        "style",
        "dispatch_action",
        "optional",
        "multiple",
        "emoji",
    }
    recursive_allowlist = {
        "text",
        "title",
        "description",
        "label",
        "placeholder",
        "accessory",
        "fields",
        "elements",
        "options",
        "option_groups",
        "confirm",
        "submit",
        "close",
        "hint",
    }

    def _sanitize(value):
        """Prune a Block Kit tree down to the fields that matter to the agent.

        Walks the block structure keeping ``scalar_allowlist`` keys as-is and
        recursing into ``recursive_allowlist`` keys, so the JSON view handed to
        the agent shows the shape of the blocks without private URLs, images or
        other bulky payloads.

        Args:
            value: Any node of the Block Kit tree -- a dict, list, or scalar.

        Returns:
            The pruned node. Empty containers collapse to empty values so the
            caller can filter them; unknown scalars degrade to ``repr()``.

        Note:
            The list/dict comprehensions drop empty results at the call sites,
            which is what stops the emitted JSON from being mostly noise.
        """
        if isinstance(value, list):
            return [item for item in (_sanitize(v) for v in value) if item not in (None, {}, [], "")]
        if isinstance(value, dict):
            sanitized = {}
            for key, item in value.items():
                if key in scalar_allowlist:
                    sanitized[key] = item
                elif key in recursive_allowlist:
                    cleaned = _sanitize(item)
                    if cleaned not in (None, {}, [], ""):
                        sanitized[key] = cleaned
            return sanitized
        if isinstance(value, (str, int, float, bool)) or value is None:
            return value
        return repr(value)

    try:
        payload = json.dumps(_sanitize(blocks), ensure_ascii=False, indent=2)
    except Exception:
        payload = repr(blocks)

    if len(payload) > max_chars:
        payload = payload[: max_chars - 18].rstrip() + "\n... [truncated]"

    return f"[Slack Block Kit payload for this message]\n```json\n{payload}\n```"


def _apply_slack_proxy(client: Any, proxy_url: Optional[str]) -> None:
    """Set a resolved proxy on a Slack SDK client, or clear it explicitly.

    Args:
        client: The Slack SDK client (``AsyncApp``/``AsyncWebClient``)
            exposing a writable ``proxy`` attribute.
        proxy_url: The proxy URL to assign, or ``None`` to remove any value
            that is already set.
    """
    if hasattr(client, "proxy"):
        client.proxy = proxy_url


_SLACK_PROXY_HOSTS = (
    "slack.com",
    "files.slack.com",
    "wss-primary.slack.com",
)


def _resolve_slack_proxy_url() -> Optional[str]:
    """Resolve a proxy URL that the Slack SDK clients can use safely.

    Returns:
        The proxy URL when one is configured with an ``http``/``https`` scheme
        and ``NO_PROXY`` does not bypass Slack hosts; otherwise ``None``.
    """
    proxy_url = resolve_proxy_url()
    if not proxy_url:
        return None

    normalized = proxy_url.lower()
    if not normalized.startswith(("http://", "https://")):
        logger.info(
            "Ignoring unsupported proxy scheme for Slack transport: %s",
            safe_url_for_log(proxy_url),
        )
        return None

    if any(is_host_excluded_by_no_proxy(host) for host in _SLACK_PROXY_HOSTS):
        logger.info("NO_PROXY bypasses Slack proxy configuration")
        return None

    return proxy_url


# Slack audio mimetype -> cache extension for the container the bytes really
# are. Slack's in-app "record a clip" voice messages are MP4/AAC containers
# (``audio/mp4``, filename ``audio_message*.mp4``), never Ogg, so the cached
# extension has to be one a downstream STT backend (OpenAI Whisper /
# gpt-4o-transcribe) accepts for that container. OpenAI sniffs the container
# off the FILENAME extension, so a wrong one (e.g. MP4 bytes stored as
# ``.ogg``) makes transcription fail outright. Mirrors the proven map in
# gateway/platforms/bluebubbles.py.
_SLACK_AUDIO_MIME_TO_EXT = {
    "audio/ogg": ".ogg",
    "audio/opus": ".ogg",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/webm": ".webm",
    "audio/mp4": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/m4a": ".m4a",
    "audio/aac": ".m4a",
    "audio/flac": ".flac",
    "audio/x-flac": ".flac",
}

# File extensions the OpenAI/Whisper-family STT backends will accept, held in
# lockstep with tools/transcription_tools.SUPPORTED_FORMATS.
_SLACK_STT_SUPPORTED_EXTS = frozenset({".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".wav", ".webm", ".ogg", ".aac", ".flac"})

# Cached extension -> the ``audio/*`` mimetype to report for it. Used when a
# voice clip labelled ``video/mp4`` is pushed onto the audio path, so the
# reported media_type stays coherent with the cached bytes (the gateway's STT
# gate keys on the ``audio/`` prefix plus the cached filename extension, but
# matching the mimetype avoids surprising consumers that inspect it).
# Unmapped extensions fall back to ``audio/mp4`` -- Slack voice clips are
# MP4/AAC.
_SLACK_EXT_TO_AUDIO_MIME = {
    ".mp4": "audio/mp4",
    ".m4a": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".mpeg": "audio/mpeg",
    ".mpga": "audio/mpeg",
    ".wav": "audio/wav",
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
}


def _resolve_slack_audio_ext(file_obj: Dict[str, Any], mimetype: str) -> str:
    """Choose the cache extension that matches an inbound Slack audio file's bytes.

    Resolution order (same shape as the video branch and bluebubbles.py):

    1. The extension taken from the uploaded filename, when that extension is
       one a Whisper-family STT backend accepts (so ``audio_message.mp4`` ->
       ``.mp4``, ``clip.m4a`` -> ``.m4a``).
    2. A mimetype-to-extension lookup (so ``audio/mp4`` -> ``.m4a``).
    3. ``.m4a`` as a last resort -- never ``.ogg``: OpenAI rejects an MP4/AAC
       voice message cached as ``.ogg`` because the bytes do not match the
       container the extension claims.

    Args:
        file_obj: The Slack file object (its ``name`` field drives step 1).
        mimetype: The reported ``audio/*`` mimetype.

    Returns:
        The cache extension to use for this file.
    """
    name = (file_obj.get("name") or "").strip()
    _, name_ext = os.path.splitext(name)
    name_ext = name_ext.lower()
    if name_ext in _SLACK_STT_SUPPORTED_EXTS:
        return name_ext

    mime_key = (mimetype or "").split(";", 1)[0].strip().lower()
    if mime_key in _SLACK_AUDIO_MIME_TO_EXT:
        return _SLACK_AUDIO_MIME_TO_EXT[mime_key]

    return ".m4a"


def _is_slack_voice_clip(file_obj: Dict[str, Any]) -> bool:
    """Return True when a Slack file is an audio-only voice clip.

    Slack's in-app voice recordings are audio-only MP4 containers, but Slack
    sometimes reports them with a ``video/mp4`` mimetype, which would send
    them to video understanding instead of speech-to-text. They are detected
    through Slack's stable markers -- the ``slack_audio`` subtype and the
    ``audio_message*`` filename pattern -- so genuine videos are left alone.

    Args:
        file_obj: The Slack file object.

    Returns:
        True when the file should be treated as a voice clip.
    """
    subtype = (file_obj.get("subtype") or "").strip().lower()
    if subtype == "slack_audio":
        # ``slack_audio`` files are always audio-only; ``slack_video`` clips carry a
        # real video track and are intentionally excluded here.
        return True
    name = (file_obj.get("name") or "").strip().lower()
    return name.startswith("audio_message")


_SLACK_RETRY_MAX_DELAY = 60.0


def _slack_header_value(headers: Any, name: str) -> Optional[str]:
    """Return one header value from a case-insensitive mapping, if present."""
    if not headers:
        return None
    target = name.lower()
    items = getattr(headers, "items", None)
    if not callable(items):
        return None
    try:
        for key, value in items():
            if str(key).lower() == target:
                return str(value)
    except Exception:
        return None
    return None


def slack_retry_after(exc: Exception) -> Optional[float]:
    """Return the ``Retry-After`` delay (seconds) advertised by a Slack 429."""
    response = getattr(exc, "response", None)
    if response is None:
        return None
    headers = getattr(response, "headers", None)
    if headers is None and hasattr(response, "get"):
        try:
            headers = response.get("headers")
        except Exception:
            headers = None
    raw = _slack_header_value(headers, "Retry-After")
    if raw:
        try:
            return max(0.0, float(raw))
        except ValueError:
            return None
    return None


def slack_retry_delay(exc: Exception, attempt: int, *, base: float = 1.5) -> float:
    """Compute the retry delay for a transient Slack failure.

    Uses Slack's ``Retry-After`` header when present, otherwise linear backoff.
    """
    retry_after = slack_retry_after(exc)
    if retry_after is not None:
        return min(retry_after, _SLACK_RETRY_MAX_DELAY)
    return min(base * (attempt + 1), _SLACK_RETRY_MAX_DELAY)


def slack_response_error(exc: Exception) -> str:
    """Return the Slack ``error`` code attached to an SDK exception, if any."""
    response = getattr(exc, "response", None)
    if response is None:
        return ""
    data = getattr(response, "data", None)
    if isinstance(data, dict):
        return str(data.get("error", "") or "").strip()
    getter = getattr(response, "get", None)
    if callable(getter):
        try:
            return str(getter("error", "") or "").strip()
        except Exception:
            return ""
    return ""


def slack_response_status(exc: Exception) -> int:
    """Return the HTTP status code attached to an SDK exception, or 0."""
    response = getattr(exc, "response", None)
    if response is None:
        return 0
    status = getattr(response, "status_code", None)
    if status is None:
        status = getattr(response, "status", None)
    try:
        return int(status or 0)
    except (TypeError, ValueError):
        return 0


_RETRYABLE_SLACK_ERRORS = frozenset(
    {
        "ratelimited",
        "rate_limited",
        "internal_error",
        "fatal_error",
        "request_timeout",
        "service_unavailable",
    }
)


def is_retryable_slack_error(exc: Exception) -> bool:
    """Return True for transient Slack API/transport failures worth retrying."""
    status = slack_response_status(exc)
    if status == 429 or status >= 500:
        return True
    code = slack_response_error(exc).lower()
    if code:
        return code in _RETRYABLE_SLACK_ERRORS
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return True
    body = str(exc).lower()
    return any(
        marker in body
        for marker in (
            "ratelimited",
            "rate_limited",
            "429",
            "connection reset",
            "service unavailable",
            "temporarily unavailable",
        )
    )


def slack_retry_handlers() -> list:
    """Build the slack-sdk async retry handlers shared by every WebClient.

    Covers connection blips, HTTP 429 ``Retry-After`` and transient 5xx
    responses for all Web API calls (chat.postMessage, chat.update, ...).
    """
    return [
        AsyncConnectionErrorRetryHandler(max_retry_count=2),
        AsyncRateLimitErrorRetryHandler(max_retry_count=2),
        AsyncServerErrorRetryHandler(max_retry_count=1),
    ]
