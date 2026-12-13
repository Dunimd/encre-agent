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
Google Chat (Chat API v1) platform adapter.

Layer
-----
One of the IM platform adapters under the gateway. It subclasses
`BasePlatformAdapter` and is owned by `GatewayRunner`, which drives
``connect`` / ``disconnect``, authorizes inbound senders, resolves the
session key, and hands the resulting `MessageEvent` to the Rust agent
core. Outbound agent output is relayed back through
`GatewayStreamConsumer`, which calls `GoogleChatAdapter.send` and the
attachment variants below.

Data flow
---------
Inbound: Cloud Pub/Sub pull -- or an authenticated HTTP callback for
no-public-URL deployments -- delivers a Chat Events API envelope on a
Pub/Sub worker thread. The envelope is parsed, deduplicated, and
marshalled onto the asyncio loop, where ``handle_message`` (inherited
from the base adapter) dispatches to the agent. Outbound: Chat REST
calls use the synchronous ``googleapiclient``, so every one is wrapped
in ``asyncio.to_thread`` to keep the event loop responsive.

Public API
----------
- `GoogleChatAdapter` -- the adapter implementation.
- `check_google_chat_requirements` -- optional-dependency probe.
- `card_spec_to_cards_v2` -- Encre card spec to Chat ``cardsV2``.
- `_build_adapter` / `_check_requirements` -- registry hooks.
- `_standalone_send` -- SDK-free send for cron without a gateway.
- `interactive_setup` -- ``encre setup`` wizard hook.

Concurrency model
-----------------
The Pub/Sub SubscriberClient invokes its message callback in a background
thread (managed by the client's internal executor). The adapter's
``handle_message`` coroutine must run on the asyncio event loop, so the
callback uses ``asyncio.run_coroutine_threadsafe`` with
``add_done_callback`` (never ``.result()`` -- that would block the callback
thread and saturate the Pub/Sub executor under load).

All outbound Chat REST calls go through ``asyncio.to_thread`` because the
googleapiclient is synchronous. This keeps the event loop responsive.

Pub/Sub delivery diagram::

    Pub/Sub stream   ->  callback thread        ->  asyncio loop
    (streaming_pull)     (_on_pubsub_message)       (handle_message)
         |                       |                        |
         |   at-least-once       |  parse + dedup         |  agent work
         |   delivery            |  _submit_on_loop       |  send() response
         |                       |  message.ack()         |
         v                       v                        v

Event type routing
------------------
Inbound envelope carries ``type`` in [MESSAGE, ADDED_TO_SPACE, REMOVED_FROM_SPACE,
CARD_CLICKED]. Only MESSAGE dispatches to the agent. ADDED_TO_SPACE caches the
bot's resource name (belt-and-suspenders on top of eager resolution in connect()).
CARD_CLICKED is ACK'd only in v1; button interactivity is not implemented here.
"""

import asyncio
import json
import logging
import os
import random
import re
import threading
import time
from pathlib import Path as _Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import httplib2 as _httplib2
from google.api_core import exceptions as _gax_exceptions
from google.auth.transport import requests as google_requests
from google.cloud import pubsub_v1 as _pubsub_v1
from google.oauth2 import id_token, service_account as _service_account
from google_auth_httplib2 import AuthorizedHttp as _AuthorizedHttp
from googleapiclient.discovery import build as _build_service
from googleapiclient.errors import HttpError as _HttpError
from googleapiclient.http import MediaFileUpload as _MediaFileUpload

# The heavy google-cloud + googleapiclient stack is imported lazily, on
# first adapter use. Importing it eagerly in this module cost ~110ms of
# wall time and ~33MB RSS on *every* CLI invocation: the plugin loader
# imports this module at ``model_tools`` import time, so ``encre status``,
# ``encre chat``, and similar commands paid the cost even though they never
# instantiate the adapter.
#
# Every name below is a module global that ``_load_google_modules()``
# rebinds on its first call. The ``HttpError = Exception`` placeholder
# matters: an ``except HttpError as exc:`` clause elsewhere in this module
# binds the *current* module global at try/except evaluation time, so as
# long as ``_load_google_modules()`` has already run (``__init__`` calls
# it), the real ``googleapiclient.errors.HttpError`` class is what the
# except clause matches at runtime.
GOOGLE_CHAT_AVAILABLE: bool = False
httplib2: Any = None  # type: ignore
pubsub_v1: Any = None  # type: ignore
gax_exceptions: Any = None  # type: ignore
service_account: Any = None  # type: ignore
AuthorizedHttp: Any = None  # type: ignore
build_service: Any = None  # type: ignore
HttpError: Any = Exception  # type: ignore
MediaFileUpload: Any = None  # type: ignore

_google_modules_loaded: bool = False
_GOOGLE_ID_TOKEN_CERTS_TTL_SECONDS = 300
_google_id_token_request: Any = None
_google_id_token_request_lock = threading.Lock()


class _CachedGoogleAuthRequest:
    """TTL-memoizing wrapper around a google-auth ``Request`` callable.

    ``google.oauth2.id_token.verify_oauth2_token`` performs a JWKS fetch for
    the audience's OIDC cert bundle on every verification, which made an
    HTTP-callback deployment pay one outbound TLS round-trip per inbound
    event. This wrapper caches any GET response for ``ttl_seconds``, keyed by
    ``(METHOD, url)``; non-GET calls are forwarded untouched because only
    reads are cacheable on that endpoint. Every cache access is guarded by
    ``self._lock`` since Pub/Sub callbacks arrive on several worker threads.

    Attributes:
        request: The wrapped ``google.auth.transport.requests.Request``
            instance that performs the real HTTPS call.
        ttl_seconds: Lifetime of each cache entry; defaults to
            ``_GOOGLE_ID_TOKEN_CERTS_TTL_SECONDS`` (5 min) -- short enough
            that a rotated JWKS key is picked up promptly, long enough to
            avoid per-event traffic.
    """

    def __init__(self, request: Any, ttl_seconds: int = _GOOGLE_ID_TOKEN_CERTS_TTL_SECONDS) -> None:
        """Store *request* and initialise the empty cache.

        Args:
            request: A ``Request``-shaped callable, invoked as
                ``request(url=url, method=..., **kwargs) -> Response``.
            ttl_seconds: Cache lifetime in seconds. Only HTTP 200 responses
                are retained, so a transient non-200 cannot poison the
                entry and the following call retries over the network.
        """
        self._request = request
        self._ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._cache: Dict[Tuple[str, str], Tuple[float, Any]] = {}

    def __call__(self, url: str, method: str = "GET", **kwargs: Any) -> Any:
        """Serve a cached GET response or perform the request and memoize it.

        On a cache miss the only mutation is the cache itself; in every path
        the response object is returned unmodified so
        ``verify_oauth2_token`` can read ``status``/``data`` exactly as it
        would from the real transport. Non-GET methods bypass the cache
        entirely -- the lock and the cache never see them, so a stray POST
        cannot collide with a cached GET.

        Args:
            url: The resource URL, used verbatim as part of the cache key.
            method: HTTP method; only ``GET`` requests are cacheable.
            **kwargs: Forwarded unchanged to the wrapped ``Request``.

        Returns:
            The cached or freshly fetched response object.
        """
        cache_key = (method.upper(), url)
        if cache_key[0] != "GET":
            return self._request(url=url, method=method, **kwargs)

        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(cache_key)
            if cached and cached[0] > now:
                return cached[1]

        response = self._request(url=url, method=method, **kwargs)
        if getattr(response, "status", None) == 200:
            with self._lock:
                self._cache[cache_key] = (now + self._ttl_seconds, response)
        return response


def _get_google_id_token_request() -> Any:
    """Return the process-wide cached google-auth ``Request`` wrapper.

    Imports ``google.auth.transport.requests`` lazily so the optional
    dependency is only pulled in when HTTP callbacks are actually verified
    (i.e. no cost for Pub/Sub-only deployments). Double-checked under
    ``_google_id_token_request_lock`` so concurrent event handlers share one
    cached instance rather than each opening its own JWKS session.

    Raises:
        RuntimeError: If ``google-auth`` is not installed.
    """
    global _google_id_token_request
    with _google_id_token_request_lock:
        if _google_id_token_request is None:
            _google_id_token_request = _CachedGoogleAuthRequest(google_requests.Request())
        return _google_id_token_request


def _verify_google_id_token(token: str, audience: str) -> Dict[str, Any]:
    """Verify an inbound Google ID token and return its decoded claims.

    Thin wrapper over ``google.oauth2.id_token.verify_oauth2_token`` that
    injects the module-level cached request, so the JWKS bundle lookup is
    memoized across calls (see `_CachedGoogleAuthRequest`).

    Args:
        token: The raw OAuth2 ID token from the ``Authorization`` header.
        audience: Expected ``aud`` claim -- normally the callback URL,
            which is what the Chat webhook signing config was told to use.

    Returns:
        Decoded token claims dict (``email``, ``iss``, ``sub``, ...).

    Raises:
        RuntimeError: If ``google-auth`` is not installed.
        ValueError: Propagated by google-auth on an expired, malformed, or
            wrong-audience token; the caller turns it into a rejection code.
    """
    return id_token.verify_oauth2_token(
        token,
        _get_google_id_token_request(),
        audience,
    )


def _load_google_modules() -> bool:
    """Lazily import the heavy google-cloud + googleapiclient stack.

    Idempotent: a second and later call short-circuits on
    ``_google_modules_loaded`` and returns the cached availability flag.
    On success, mutates the module globals so existing code using
    ``pubsub_v1``, ``service_account``, ``HttpError``, etc. transparently
    uses the real classes.

    Why deferred: the import chain pulls in google.cloud.pubsub_v1,
    googleapiclient, grpc, and friends -- about 33MB RSS and 110ms wall
    on a fresh interpreter. Plugin discovery imports this module on
    every CLI invocation, even ones that never touch a encre.gateway.

    Returns:
        ``True`` when the optional deps are installed and were imported
        successfully, ``False`` otherwise.
    """
    global GOOGLE_CHAT_AVAILABLE, _google_modules_loaded
    global httplib2, pubsub_v1, gax_exceptions, service_account
    global AuthorizedHttp, build_service, HttpError, MediaFileUpload
    if _google_modules_loaded:
        return GOOGLE_CHAT_AVAILABLE
    _google_modules_loaded = True
    httplib2 = _httplib2
    pubsub_v1 = _pubsub_v1
    gax_exceptions = _gax_exceptions
    service_account = _service_account
    AuthorizedHttp = _AuthorizedHttp
    build_service = _build_service
    HttpError = _HttpError
    MediaFileUpload = _MediaFileUpload
    GOOGLE_CHAT_AVAILABLE = True
    return True


from encre.pluginapi import Platform, PlatformConfig

# Register the dynamic ``google_chat`` enum member at module import time.
# ``_missing_()`` caches the pseudo-member in *both* ``_value2member_map_``
# and ``_member_map_``, so once this call has run ``Platform.GOOGLE_CHAT``
# also resolves through attribute access. Without this line, any code
# (including tests) that references ``Platform.GOOGLE_CHAT`` before an
# adapter instance exists would hit ``AttributeError``. Built-ins avoid the
# issue because they declare explicit enum members; plugin platforms earn
# the attribute by asking for it once at import time.
Platform("google_chat")
from encre.pluginapi.gateway import MessageDeduplicator
from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageEvent,
    MessageType,
    ProcessingOutcome,
    SendResult,
    cache_audio_from_bytes,
    cache_document_from_bytes,
    cache_image_from_bytes,
    cache_video_from_bytes,
)


# Pin the logger name to the gateway's canonical module path so operator
# log filters, grep aliases, and the gateway's bundled log views keep
# matching. ``__name__`` resolves to
# ``encre_plugins.platforms__google_chat.adapter`` once the plugin loader
# namespaces this module, which would silently break every log monitor that
# greps for ``encre.gateway.platforms.google_chat``.
logger = logging.getLogger("encre.gateway.platforms.google_chat")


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


def _is_retryable_error(exc: BaseException) -> bool:
    """Classify an outbound API failure as transient (retryable) or permanent.

    Treated as transient:
      - HTTP 429 (rate-limited)
      - HTTP 5xx (server errors)
      - Network/transport failures (timeout, connection reset, DNS)

    NOT retried: authentication errors (401/403), client errors (any 4xx
    other than 429), and well-formed non-retryable failures -- those point
    at a misconfiguration or a revoked token rather than a hiccup.

    Args:
        exc: The exception raised by the outbound Chat REST call.

    Returns:
        ``True`` when the failure looks transient and a retry is worthwhile.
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


# Sentinel stored in ``_typing_messages`` once ``send()`` has rewritten the
# typing marker into the agent's real response. It serves two purposes:
#   * ``send_typing`` bails out whenever the slot holds *any* value, so the
#     sentinel keeps ``_keep_typing`` (driven by the base-class timer) from
#     posting a fresh "Encre is thinking" card during the short window
#     between ``send()`` returning and the base class cancelling its
#     typing_task.
#   * ``stop_typing`` recognises the sentinel and skips the delete call
#     instead; otherwise the safety-net cleanup in
#     ``base.py:_process_message_background`` would delete the response we
#     just patched and leave a deletion tombstone behind.
_TYPING_CONSUMED_SENTINEL = "<consumed>"


def check_google_chat_requirements() -> bool:
    """Check whether the optional Google Chat dependencies are installed.

    Drives the lazy import of the google-cloud + googleapiclient stack on
    the first call; later calls return the cached outcome. This is the
    canonical "are the deps available" probe used by the plugin registry
    and by the adapter's own startup gate.

    Returns:
        ``True`` when every optional dependency imported successfully.
    """
    return _load_google_modules()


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
    """Return True iff *url* is https and targets a Google-owned domain.

    Args:
        url: An attachment ``downloadUri`` taken from the Chat event.

    Returns:
        ``True`` only when the scheme is HTTPS and the host is one of
        ``_TRUSTED_ATTACHMENT_HOSTS`` or a subdomain of one of them. Any
        parse failure or missing host yields ``False``.
    """
    try:
        from urllib.parse import urlparse

        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    return any(host == h or host.endswith("." + h) for h in _TRUSTED_ATTACHMENT_HOSTS)


def _redact_sensitive(text: str) -> str:
    """Sanitize subscription paths and email-like tokens from an error string.

    Rewrites Pub/Sub resource paths (``projects/<p>/subscriptions/<s>`` and
    ``projects/<p>/topics/<t>``) and service-account-style addresses such as
    ``<sa>@<project>.iam.gserviceaccount.com`` into placeholders. Log-level
    redaction elsewhere is handled by ``agent/redact.py``; this helper
    exists for the user-facing error messages this adapter produces.

    Args:
        text: The error text to scrub. ``None`` or empty passes through.

    Returns:
        The scrubbed text, unchanged when empty.
    """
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
    """Map a MIME string to an Encre ``MessageType``.

    Args:
        mime: The attachment MIME type; empty/None is allowed.

    Returns:
        ``PHOTO``/``AUDIO``/``VIDEO`` for the matching prefix, and
        ``DOCUMENT`` for anything else (including a missing MIME), so the
        agent still receives the file either way.
    """
    if not mime:
        return MessageType.DOCUMENT
    if mime.startswith("image/"):
        return MessageType.PHOTO
    if mime.startswith("audio/"):
        return MessageType.AUDIO
    if mime.startswith("video/"):
        return MessageType.VIDEO
    return MessageType.DOCUMENT


def _required_str(mapping: Dict[str, Any], key: str, context: str) -> str:
    """Fetch a non-empty string field from *mapping* or raise ``ValueError``.

    Card/widget validation is deliberately strict: Google silently drops
    cards containing malformed widgets, so failing at authoring time with a
    ``ValueError`` that names the owning context is preferable to shipping a
    silently-empty Chat card.

    Args:
        mapping: The spec dict to read from.
        key: Field name to look up.
        context: Human-readable owner, used only in the error message, e.g.
            ``"button"`` or ``"card.header"``.

    Returns:
        The value stripped of surrounding whitespace.

    Raises:
        ValueError: If the key is missing, ``None``, or blank after strip.
    """
    value = mapping.get(key)
    if value is None:
        raise ValueError(f"{context}.{key} is required")
    value = str(value).strip()
    if not value:
        raise ValueError(f"{context}.{key} is required")
    return value


def _button_to_chat(button: Dict[str, Any]) -> Dict[str, Any]:
    """Convert an Encre button spec to a Chat ``buttonList`` button.

    Encre buttons carry a flat ``parameters`` dict of strings; Chat expects
    a sorted list of ``{key, value}`` pairs. Chat sorts them itself, but we
    sort here too so the outgoing JSON is deterministic for tests.

    Args:
        button: Encre button spec with required ``text`` and ``action`` and an
            optional ``parameters`` object.

    Returns:
        Chat ``Button`` dict shaped ``{"text", "onClick": {"action": ...}}``.

    Raises:
        ValueError: If ``text`` or ``action`` is missing/blank, or
            ``parameters`` is present but not an object.
    """
    text = _required_str(button, "text", "button")
    action = _required_str(button, "action", "button")
    raw_params = button.get("parameters") or {}
    if not isinstance(raw_params, dict):
        raise ValueError("button.parameters must be an object")
    parameters = [{"key": str(key), "value": str(value)} for key, value in sorted(raw_params.items())]
    return {
        "text": text,
        "onClick": {"action": {"function": action, "parameters": parameters}},
    }


def _widget_to_chat(widget: Dict[str, Any]) -> Dict[str, Any]:
    """Convert one Encre card widget spec to a Chat ``cardsV2`` widget.

    The Encre spec uses snake_case keys and a ``type`` discriminator; Chat
    expects one key per widget family (``textParagraph``, ``decoratedText``,
    ``buttonList``, ``selectionInput``, ``image``, ``divider``) with
    camelCase inner fields. This function is the single mapping point between
    the two shapes -- callers never see both.

    Text-bearing widgets run the value through
    `GoogleChatAdapter.format_message` so Markdown is already in Chat's
    dialect before it reaches the widget (Chat renders raw text verbatim).

    Args:
        widget: Encre widget spec including a ``type`` discriminator drawn
            from `_CARD_WIDGET_TYPES`.

    Returns:
        A Chat ``cardsV2`` widget dict with exactly one top-level key.

    Raises:
        ValueError: Unknown widget type, a non-object widget, a missing
            required field, or an empty ``buttons`` / ``items`` list.
    """
    if not isinstance(widget, dict):
        raise ValueError("card widgets must be objects")
    widget_type = str(widget.get("type") or "").strip()
    if widget_type not in _CARD_WIDGET_TYPES:
        raise ValueError(f"unsupported widget type: {widget_type or '<missing>'}")

    if widget_type in {"text", "text_paragraph"}:
        return {"textParagraph": {"text": GoogleChatAdapter.format_message(_required_str(widget, "text", "widget"))}}
    if widget_type == "decorated_text":
        decorated: Dict[str, Any] = {
            "text": GoogleChatAdapter.format_message(_required_str(widget, "text", "widget")),
            "wrapText": bool(widget.get("wrap_text", True)),
        }
        if widget.get("top_label"):
            decorated["topLabel"] = str(widget["top_label"])
        if widget.get("bottom_label"):
            decorated["bottomLabel"] = str(widget["bottom_label"])
        return {"decoratedText": decorated}
    if widget_type == "divider":
        return {"divider": {}}
    if widget_type == "image":
        image = {"imageUrl": _required_str(widget, "image_url", "widget")}
        if widget.get("alt_text"):
            image["altText"] = str(widget["alt_text"])
        return {"image": image}
    if widget_type in {"buttons", "button_list"}:
        raw_buttons = widget.get("buttons") or []
        if not isinstance(raw_buttons, list) or not raw_buttons:
            raise ValueError("button widgets require at least one button")
        return {"buttonList": {"buttons": [_button_to_chat(btn) for btn in raw_buttons]}}
    if widget_type in {"selection", "selection_input"}:
        name = _required_str(widget, "name", "widget")
        raw_items = widget.get("items") or []
        if not isinstance(raw_items, list) or not raw_items:
            raise ValueError("selection widgets require at least one item")
        items: List[Dict[str, Any]] = []
        for item in raw_items:
            if not isinstance(item, dict):
                raise ValueError("selection items must be objects")
            items.append(
                {
                    "text": _required_str(item, "text", "selection item"),
                    "value": _required_str(item, "value", "selection item"),
                    "selected": bool(item.get("selected", False)),
                }
            )
        return {
            "selectionInput": {
                "name": name,
                "label": str(widget.get("label") or name),
                "type": str(widget.get("selection_type") or "CHECK_BOX"),
                "items": items,
            }
        }
    raise ValueError(f"unsupported widget type: {widget_type}")


def card_spec_to_cards_v2(card_spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compile a whole Encre card spec into a Chat ``cardsV2`` element.

    Delegates per-widget conversion to `_widget_to_chat` and adds the
    ``header`` and ``cardId`` envelope. The returned dict is the element
    that goes into a message body's ``cardsV2`` list -- not the whole
    message.

    Args:
        card_spec: Encre card spec with ``sections`` (required, non-empty),
            an optional ``header`` object, and an optional ``card_id``
            (defaults to ``"encre-card"``).

    Returns:
        ``{"cardId": str, "card": {"header": ..., "sections": [...]}}``.

    Raises:
        ValueError: Any structural problem -- non-object card, empty
            ``sections``, empty section ``widgets``, or a non-object
            ``card.header``.
    """
    if not isinstance(card_spec, dict):
        raise ValueError("card must be an object")

    raw_sections = card_spec.get("sections") or []
    if not isinstance(raw_sections, list) or not raw_sections:
        raise ValueError("card.sections must contain at least one section")

    sections: List[Dict[str, Any]] = []
    for section in raw_sections:
        if not isinstance(section, dict):
            raise ValueError("card sections must be objects")
        widgets = section.get("widgets") or []
        if not isinstance(widgets, list) or not widgets:
            raise ValueError("card section widgets must contain at least one widget")
        rendered: Dict[str, Any] = {"widgets": [_widget_to_chat(w) for w in widgets]}
        if section.get("header"):
            rendered["header"] = str(section["header"])
        sections.append(rendered)

    card: Dict[str, Any] = {"sections": sections}
    header = card_spec.get("header")
    if header:
        if not isinstance(header, dict):
            raise ValueError("card.header must be an object")
        rendered_header: Dict[str, Any] = {"title": _required_str(header, "title", "card.header")}
        if header.get("subtitle"):
            rendered_header["subtitle"] = str(header["subtitle"])
        if header.get("image_url"):
            rendered_header["imageUrl"] = str(header["image_url"])
            rendered_header["imageType"] = str(header.get("image_type") or "SQUARE")
        if header.get("image_alt_text"):
            rendered_header["imageAltText"] = str(header["image_alt_text"])
        card["header"] = rendered_header

    return {"cardId": str(card_spec.get("card_id") or "encre-card"), "card": card}


class _ThreadCountStore:
    """Per-(chat_id, thread_name) inbound message counter, persisted to disk.

    Drives the DM main-flow vs side-thread heuristic:

    - prev_count == 0 (first time we see this thread) -> "main flow":
      Google Chat just auto-created a fresh thread for the user's
      top-level message. Treat it as part of the shared DM session;
      bot replies at top-level (no thread.name on outbound).
    - prev_count >= 1 (we've already seen this thread) -> "side thread":
      user explicitly engaged a thread that's been around. Isolate
      session by thread, route bot reply into the same thread.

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
        """Store counts on disk at *path* and start empty.

        The JSON file is read only on the first `load` call. Until then
        ``get`` sees zeros and the first `incr` writes a fresh file, so a
        missing or unwritable path degrades instead of raising.

        Args:
            path: Persistence location, normally
                ``<data dir>/google_chat_thread_counts.json``.
        """
        self._path = path
        self._counts: Dict[str, Dict[str, int]] = {}
        self._loaded = False

    def load(self) -> None:
        """Load counts from disk. Idempotent; safe to call repeatedly.

        A missing file leaves the store empty. Corrupt JSON also leaves it
        empty but emits a warning. Disk errors are swallowed the same way:
        the adapter must never fail to start because of this cache.
        """
        self._loaded = True
        if not self._path.exists():
            self._counts = {}
            return
        try:
            from encre.pluginapi.system import read_json

            data = read_json(self._path, default={})
        except json.JSONDecodeError as exc:
            logger.warning(
                "[GoogleChat] thread-count store at %s is corrupt; starting fresh: %s",
                self._path,
                exc,
            )
            self._counts = {}
            return
        except OSError as exc:
            logger.warning(
                "[GoogleChat] could not read thread-count store at %s: %s",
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
        """Return the stored count for ``(chat_id, thread_name)``, or 0.

        Args:
            chat_id: The space resource name, e.g. ``spaces/XXXX``.
            thread_name: The thread resource name, e.g.
                ``spaces/XXXX/threads/YYYY``.

        Returns:
            The number of inbound messages previously recorded for that
            thread, or 0 when it has never been seen.
        """
        return self._counts.get(chat_id, {}).get(thread_name, 0)

    def incr(self, chat_id: str, thread_name: str) -> int:
        """Increment the count and write through to disk.

        Returns the PRE-increment value, which is the actual input to the
        main-flow vs side-thread heuristic: "have we seen this thread
        before this message?".

        Args:
            chat_id: The space resource name.
            thread_name: The thread resource name.

        Returns:
            The count before this increment (0 for a previously unseen thread).
        """
        chat_counts = self._counts.setdefault(chat_id, {})
        prev = chat_counts.get(thread_name, 0)
        chat_counts[thread_name] = prev + 1
        self._save()
        return prev

    def _save(self) -> None:
        """Write the counts dict to disk atomically.

        Failures are non-fatal: they are logged as a warning and swallowed,
        because the in-memory counts stay consistent for the lifetime of
        this process -- only restart recovery is affected.
        """
        try:
            from encre.pluginapi.system import write_json

            write_json(self._path, self._counts, indent=None)
        except OSError as exc:
            logger.warning(
                "[GoogleChat] could not persist thread-count store to %s: %s",
                self._path,
                exc,
            )


class GoogleChatAdapter(BasePlatformAdapter):
    """Google Chat bot adapter built on Cloud Pub/Sub pull + the Chat REST API.

    Inbound events arrive through one of two transports: a Pub/Sub
    subscription (the default) or an authenticated HTTP callback for
    deployments with no public Pub/Sub consumer. Outbound Chat REST calls go
    through the synchronous ``googleapiclient`` discovery client, so every
    call is wrapped in ``asyncio.to_thread`` to keep the event loop free.

    Required configuration (see the Google Chat block in gateway/config.py):

      GOOGLE_CHAT_PROJECT_ID           (or GOOGLE_CLOUD_PROJECT fallback)
      GOOGLE_CHAT_SUBSCRIPTION_NAME    (or GOOGLE_CHAT_SUBSCRIPTION fallback)
      GOOGLE_CHAT_SERVICE_ACCOUNT_JSON (or GOOGLE_APPLICATION_CREDENTIALS)

    Optional:

      GOOGLE_CHAT_ALLOWED_USERS, GOOGLE_CHAT_ALLOW_ALL_USERS
      GOOGLE_CHAT_HOME_CHANNEL
      GOOGLE_CHAT_MAX_MESSAGES (Pub/Sub FlowControl, default 1)
      GOOGLE_CHAT_MAX_BYTES    (Pub/Sub FlowControl, default 16_777_216 = 16 MiB)

    Attributes:
        MAX_MESSAGE_LENGTH: Hard outbound text cap (see ``_MAX_TEXT_LENGTH``);
            messages longer than this are split by ``_chunk_text``.
        _MAX_RECONNECT_ATTEMPTS: Pub/Sub supervisor gives up after this many
            consecutive failed stream reconnects.
        _RECONNECT_BASE_DELAY: Base delay for the supervisor's exponential
            backoff, in seconds.
        _RECONNECT_MAX_DELAY: Upper bound on that backoff, in seconds.
    """

    MAX_MESSAGE_LENGTH = _MAX_TEXT_LENGTH
    # Backoff bounds for the Pub/Sub supervisor reconnect loop.
    _MAX_RECONNECT_ATTEMPTS = 10
    _RECONNECT_BASE_DELAY = 2.0
    _RECONNECT_MAX_DELAY = 120.0

    def __init__(self, config: PlatformConfig):
        """Construct the adapter and initialise every piece of outbound state.

        Runs BEFORE ``connect()`` is ever called, so it must not touch the
        network and must tolerate the optional google-cloud stack being absent
        (the test suite builds adapters without installing it).

        Notable side effects performed here:

        * ``_load_google_modules()`` -- eager enough that any later call sees
          the real ``MediaFileUpload`` / ``HttpError`` classes instead of the
          module-level placeholders.
        * A ``_ThreadCountStore`` is constructed against the data dir (with a
          ``~/.dunimd/encre`` fallback when ``encre.config`` is unavailable) so
          the DM main-flow vs side-thread heuristic survives restarts.
        * Flow-control knobs and the HTTP-callback URL/audience are resolved
          from ``config.extra`` with env fallbacks, and stripped so a trailing
          space never breaks the bearer-token audience match.

        Args:
            config: This platform's ``PlatformConfig``; Google Chat specifics
                live under ``config.extra`` and the optional home space under
                ``config.home_channel``.

        Invariant:
            ``_typing_card_inflight`` and ``_orphan_typing_messages`` start
            empty, which is what makes the first ``send_typing`` call per chat
            take the create path rather than the wait-for-inflight path.
        """
        # ``Platform("google_chat")`` resolves through ``_missing_()`` to a
        # pseudo-member cached in ``_value2member_map_``. No enum attribute is
        # added to the config ``Platform`` on purpose: bundled platform plugins
        # are looked up by value, not by attribute (same as Teams and IRC).
        super().__init__(config, Platform("google_chat"))
        # Trigger the deferred google-cloud + googleapiclient import here so
        # that any code path which constructs the adapter and then calls
        # methods directly (notably the test suite, which builds an adapter
        # and invokes ``_send_file`` / ``_create_message`` / etc. without
        # going through ``connect()``) sees real classes for ``MediaFileUpload``,
        # ``service_account``, ``HttpError``, and friends. Skipping the eager
        # module-level import saves ~110ms / ~33MB on every CLI invocation.
        # Idempotent -- pays the cost exactly once per process.
        _load_google_modules()
        self._subscriber: Optional[Any] = None
        self._chat_api: Optional[Any] = None
        # User-authed Chat API client built lazily from the OAuth refresh token
        # persisted by the plugin's ``oauth.py`` helper. Required for native
        # ``media.upload`` (bot identity is rejected by that endpoint).
        #
        # Multi-user mode: each user runs ``/setup-files`` ONCE in their own
        # DM and the resulting refresh token is stored under their email.
        # ``_send_file`` looks up the requesting user's email via
        # ``_last_sender_by_chat`` and uses THAT user's token, so when
        # User B asks for a file in B's DM the bot uploads as B (not as
        # whoever first set up files long ago).
        #
        # ``_user_credentials`` / ``_user_chat_api`` hold the single-user
        # token (if any) -- used as a last-ditch fallback when the requesting
        # user has no per-user token yet, which keeps pre-multi-user
        # installs working.
        self._user_chat_api: Optional[Any] = None
        self._user_credentials: Optional[Any] = None
        # Per-email caches. Populated lazily by ``_get_user_chat_for_chat``.
        self._user_creds_by_email: Dict[str, Any] = {}
        self._user_chat_api_by_email: Dict[str, Any] = {}
        # chat_id -> most-recent inbound sender's email. Populated in
        # ``_build_message_event`` whenever the inbound event carries a
        # non-empty ``sender.email``. Drives the per-user token lookup
        # in ``_send_file`` so the bot uploads as the user who triggered
        # the request, not as some other authorized user.
        self._last_sender_by_chat: Dict[str, str] = {}
        self._credentials: Optional[Any] = None
        self._project_id: Optional[str] = None
        self._subscription_path: Optional[str] = None
        self._streaming_pull_future: Optional[Any] = None
        self._supervisor_task: Optional[asyncio.Task] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._bot_user_id: Optional[str] = None  # users/{id}
        self._dedup = MessageDeduplicator()
        self._typing_messages: Dict[str, str] = {}
        self._clarify_state: Dict[str, str] = {}
        self._shutting_down = False
        self._rate_limit_hits: Dict[str, int] = {}
        # Most recent inbound thread name per chat_id (space). Google Chat DMs
        # create a NEW thread per top-level user message, but the user
        # views them as one logical conversation. So we:
        #   (a) drop thread_id from the source for DMs (so session_key
        #       stays stable across top-level messages -- see
        #       gateway/session.py:build_session_key).
        #   (b) cache the most recent inbound thread name here so outbound
        #       replies still land in the right visual thread without
        #       re-coupling sessions to threads.
        self._last_inbound_thread: Dict[str, str] = {}
        # Inbound message count per (chat_id, thread_name). Drives the
        # DM main-flow vs side-thread heuristic in _build_message_event
        # and the outbound thread routing in _resolve_thread_id.
        # Persisted to ${data dir}/google_chat_thread_counts.json so active
        # side-threads still resolve as side-threads after a gateway restart.
        try:
            from encre.pluginapi.system import get_data_dir as _get_data_dir

            _data_dir = _get_data_dir()
        except (ModuleNotFoundError, ImportError):
            _data_dir = _Path.home() / "data dir"
        self._thread_count_store = _ThreadCountStore(_data_dir / "google_chat_thread_counts.json")
        # In-flight typing-card creates per chat_id. send_typing() reserves
        # an Event here BEFORE starting the API call so concurrent calls
        # from base.py's _keep_typing wait instead of duplicating cards.
        # Cleared in the create_and_record finally.
        self._typing_card_inflight: Dict[str, asyncio.Event] = {}
        # Orphaned typing cards (created by background tasks that lost a
        # race with send() / another concurrent create). Cleaned up at
        # end-of-turn by on_processing_complete via patch-to-empty so
        # they don't sit in the chat forever as "Encre is thinking".
        self._orphan_typing_messages: Dict[str, List[str]] = {}
        # Pub/Sub FlowControl knobs (env-configurable).
        try:
            self._max_messages = int(os.getenv("GOOGLE_CHAT_MAX_MESSAGES", "1"))
        except (ValueError, TypeError):
            self._max_messages = 1
        try:
            self._max_bytes = int(os.getenv("GOOGLE_CHAT_MAX_BYTES", str(16 * 1024 * 1024)))
        except (ValueError, TypeError):
            self._max_bytes = 16 * 1024 * 1024
        self._http_events_url = (self.config.extra.get("http_events_url") or os.getenv("GOOGLE_CHAT_HTTP_EVENTS_URL", "") or "").strip()
        self._http_events_audience = (
            self.config.extra.get("http_events_audience") or os.getenv("GOOGLE_CHAT_HTTP_EVENTS_AUDIENCE", "") or self._http_events_url
        ).strip()
        self._http_events_service_account_email = (
            (
                self.config.extra.get("http_events_service_account_email")
                or os.getenv("GOOGLE_CHAT_HTTP_EVENTS_SERVICE_ACCOUNT_EMAIL", "")
                or ""
            )
            .strip()
            .lower()
        )

    # ------------------------------------------------------------------
    # Configuration loading and validation
    # ------------------------------------------------------------------
    def _load_sa_credentials(self) -> Any:
        """Load Service Account credentials from env or config.extra,
        falling back to Application Default Credentials.

        Priority:
          1. Explicit ``extra['service_account_json']`` (path or inline JSON)
          2. ``GOOGLE_APPLICATION_CREDENTIALS`` env var (path)
          3. Application Default Credentials via ``google.auth.default()``
             -- works on Cloud Run / GCE / GKE with a workload identity
             attached, or locally via ``gcloud auth application-default
             login``. Lets operators run the gateway in GCP without
             managing SA key files.

        Returns:
            A credentials object carrying ``_CHAT_SCOPES``, suitable for
            both the Chat REST client and the Pub/Sub subscriber.

        Raises:
            FileNotFoundError: The configured SA JSON path does not exist.
            ValueError: The JSON cannot be parsed, or no credentials source
                at all is available (no SA path and ADC unavailable).
        """
        sa_path = self.config.extra.get("service_account_json") or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        if sa_path:
            # Inline JSON (rare, but supported).
            if sa_path.lstrip().startswith("{"):
                try:
                    info = json.loads(sa_path)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Inline SA JSON is not valid JSON: {exc}") from exc
                return service_account.Credentials.from_service_account_info(info, scopes=_CHAT_SCOPES)
            if not os.path.exists(sa_path):
                raise FileNotFoundError("Service Account JSON file not found at configured path.")
            # Parse the file here so a JSON problem reports a clearer error
            # than the one google-auth would raise.
            try:
                with open(sa_path, "r", encoding="utf-8") as fh:
                    info = json.load(fh)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Service Account JSON file is not valid JSON: {exc}") from exc
            return service_account.Credentials.from_service_account_info(info, scopes=_CHAT_SCOPES)

        # No explicit SA configured -- fall back to ADC. This is the
        # Cloud Run / GCE / GKE path; google-auth picks up the workload
        # identity automatically.
        import google.auth as google_auth

        if google_auth is None:
            raise ValueError(
                "No Service Account credentials configured. Set "
                "GOOGLE_CHAT_SERVICE_ACCOUNT_JSON or GOOGLE_APPLICATION_CREDENTIALS, "
                "or install google-auth to use Application Default Credentials."
            )
        try:
            credentials, _project = google_auth.default(scopes=_CHAT_SCOPES)
        except Exception as exc:
            raise ValueError(
                "No Service Account credentials configured and Application "
                "Default Credentials are unavailable. Set "
                "GOOGLE_CHAT_SERVICE_ACCOUNT_JSON or run "
                "``gcloud auth application-default login``. "
                f"ADC error: {exc}"
            ) from exc
        logger.info("[GoogleChat] No SA JSON configured; using Application Default Credentials")
        return credentials

    def _validate_config(self) -> Tuple[str, Optional[str]]:
        """Validate the config and return ``(project_id, subscription_path)``.

        Exactly one inbound transport must be configured. A Pub/Sub
        subscription yields ``(project, projects/.../subscriptions/...)``; an
        HTTP callback URL yields ``(project, None)`` and Pub/Sub is unused.

        Returns:
            The project id and the subscription resource name, or ``None``
            for the subscription when the HTTP-callback transport is in use.

        Raises:
            ValueError: If the subscription resource name is malformed, if
                the project embedded in it disagrees with
                ``GOOGLE_CHAT_PROJECT_ID``, if neither transport is
                configured, or if the project id is missing entirely.
        """
        project_id = (self.config.extra.get("project_id") or "").strip()
        subscription = (self.config.extra.get("subscription_name") or "").strip()
        http_events_url = (self.config.extra.get("http_events_url") or "").strip()

        if subscription:
            match = _SUBSCRIPTION_PATH_RE.match(subscription)
            if not match:
                raise ValueError("GOOGLE_CHAT_SUBSCRIPTION_NAME must match 'projects/<project>/subscriptions/<sub>'.")
            subscription_project = match.group("project")
            if project_id and subscription_project != project_id:
                raise ValueError(
                    "project_id in GOOGLE_CHAT_PROJECT_ID does not match the project embedded in GOOGLE_CHAT_SUBSCRIPTION_NAME."
                )
            return project_id or subscription_project, subscription

        if http_events_url:
            return project_id, None

        if not project_id:
            raise ValueError("GOOGLE_CHAT_PROJECT_ID (or GOOGLE_CLOUD_PROJECT) is not set.")
        raise ValueError(
            "GOOGLE_CHAT_SUBSCRIPTION_NAME (or GOOGLE_CHAT_SUBSCRIPTION) is not set. "
            "Set GOOGLE_CHAT_HTTP_EVENTS_URL for HTTP callback mode."
        )

    # ------------------------------------------------------------------
    # Loop bridge helpers (thread -> asyncio loop)
    # ------------------------------------------------------------------
    @staticmethod
    def _log_background_failure(future: Any) -> None:
        """Done-callback that surfaces a background inbound task's exception.

        Attached with ``future.add_done_callback`` inside ``_submit_on_loop``.
        The Pub/Sub subscriber invokes our message callback on its own worker
        thread and never raises out of it, so an exception raised inside
        ``handle_message`` would otherwise be swallowed with no log line and
        the inbound message lost. Calling ``result()`` here both raises that
        exception into the logger AND consumes it, which also suppresses the
        "exception never retrieved" warning that would otherwise fire when
        the future is garbage-collected.

        Args:
            future: The ``asyncio.run_coroutine_threadsafe`` future that the
                adapter submitted for this inbound event.
        """
        try:
            future.result()
        except Exception:
            logger.exception("[GoogleChat] Background inbound processing failed")

    @staticmethod
    def _loop_accepts_callbacks(loop: Optional[asyncio.AbstractEventLoop]) -> bool:
        """Whether *loop* can still accept callbacks scheduled from another thread.

        ``run_coroutine_threadsafe`` raises ``RuntimeError`` on a closed loop,
        so this pre-check lets ``_submit_on_loop`` log a readable warning and
        drop the event instead of raising into the Pub/Sub callback thread --
        an exception there would nack the message and cause an infinite
        redelivery loop against a shutting-down adapter.

        Args:
            loop: The loop ``connect()`` captured, or ``None`` if
                ``connect()`` never ran (e.g. a test-constructed adapter).

        Returns:
            ``True`` only when the loop exists and is not closed.
        """
        return loop is not None and not bool(getattr(loop, "is_closed", lambda: False)())

    def _submit_on_loop(self, coro: Any) -> None:
        """Schedule a coroutine on the adapter loop from a Pub/Sub callback thread.

        Drops the event (with a warning) when the loop is gone or stops
        accepting callbacks, since Pub/Sub redelivery covers that case.
        """
        loop = self._loop
        if not self._loop_accepts_callbacks(loop):
            # Loop already closed (shutdown race). Safe to drop; Pub/Sub will
            # redeliver on next reconnect.
            logger.warning("[GoogleChat] Loop not accepting callbacks; dropping event")
            return
        try:
            from agent.async_utils import safe_schedule_threadsafe

            future = safe_schedule_threadsafe(
                coro,
                loop,
                logger=logger,
                log_message="[GoogleChat] Failed to schedule background callback",
                log_level=logging.WARNING,
            )
        except RuntimeError:
            logger.warning("[GoogleChat] Loop closed between check and submit")
            return
        if future is None:
            return
        future.add_done_callback(self._log_background_failure)

    # ------------------------------------------------------------------
    # Bot identity resolution
    # ------------------------------------------------------------------
    def _bot_id_cache_path(self) -> _Path:
        """Return the path where the resolved bot ``users/{id}`` is cached.

        An ``ENCRE_HOME`` override wins over the profile data dir, so a single
        operator-controlled location can host the cache. A final fallback of
        ``~/.dunimd/encre`` covers environments where the data-dir helper is
        unavailable.

        Returns:
            The absolute path of the bot-id cache file.
        """
        override = os.getenv("ENCRE_HOME")
        if override:
            return _Path(override) / "gateway" / "connectors" / "google_chat" / "google_chat_bot_id.json"
        try:
            from encre.pluginapi.system import get_data_dir

            return get_data_dir("gateway", "connectors", "google_chat", ensure=False) / "google_chat_bot_id.json"
        except Exception:  # pragma: no cover - defensive
            return _Path.home() / ".dunimd" / "encre" / "gateway" / "connectors" / "google_chat" / "google_chat_bot_id.json"

    def _load_cached_bot_id(self) -> Optional[str]:
        """Read the persisted bot ``users/{id}`` resource name, or ``None``.

        Called first by ``connect()`` so the expensive ``members.list`` scan
        is skipped on every restart. Every failure mode -- missing file,
        unreadable file, malformed JSON, or a payload that isn't a dict --
        returns ``None`` rather than raising, so a corrupt cache can never
        prevent the adapter from coming up; the caller then falls back to
        resolving the id via ``_resolve_bot_user_id``.

        Returns:
            The cached ``users/{id}`` string, or ``None`` when absent/invalid.
        """
        path = self._bot_id_cache_path()
        if not path.exists():
            return None
        try:
            from encre.pluginapi.system import read_json

            data = read_json(path, default=None)
            if not isinstance(data, dict):
                return None
            return data.get("bot_user_id") or None
        except (OSError, json.JSONDecodeError):
            return None

    def _save_cached_bot_id(self, bot_user_id: str) -> None:
        """Persist a freshly resolved bot ``users/{id}`` for the next restart.

        Purely best-effort: a write failure is logged at DEBUG and ignored, so
        a read-only data directory (common in container deployments) cannot
        break an otherwise healthy inbound message. Losing the cache only
        costs one ``members.list`` scan on the following ``connect()``.

        Args:
            bot_user_id: A Chat member resource name of the form
                ``users/{id}``, as returned by ``spaces.members.list``.
        """
        try:
            from encre.pluginapi.system import write_json

            write_json(self._bot_id_cache_path(), {"bot_user_id": bot_user_id})
        except OSError:
            logger.debug("[GoogleChat] Could not persist bot_user_id cache", exc_info=True)

    async def _resolve_bot_user_id(self) -> Optional[str]:
        """Resolve ``users/{id}`` via Chat API ``members.list`` on a known space.

        Tries the home channel first, then any space listed in
        ``GOOGLE_CHAT_BOOTSTRAP_SPACES``. If no space is known, returns
        ``None`` and the self-filter falls back to dropping messages whose
        ``sender.type`` is ``'BOT'`` -- still safe, but less precise, since
        own messages and other bots look alike to that check.

        Returns:
            The bot's ``users/{id}`` resource name, or ``None`` when no
            candidate space yielded a BOT member.
        """
        candidate_spaces: List[str] = []
        if self.config.home_channel and self.config.home_channel.chat_id:
            candidate_spaces.append(self.config.home_channel.chat_id)
        # Optional comma-separated list of extra spaces to probe.
        extra_spaces = os.getenv("GOOGLE_CHAT_BOOTSTRAP_SPACES", "").strip()
        if extra_spaces:
            candidate_spaces.extend(s.strip() for s in extra_spaces.split(",") if s.strip())
        for space in candidate_spaces:
            try:
                members = await asyncio.to_thread(
                    lambda s=space: self._chat_api.spaces().members().list(parent=s, pageSize=50).execute(http=self._new_authed_http())
                )
            except HttpError as exc:
                logger.debug(
                    "[GoogleChat] members.list failed on %s: %s",
                    space,
                    _redact_sensitive(str(exc)),
                )
                continue
            for member in members.get("memberships", []):
                if member.get("member", {}).get("type") == "BOT":
                    name = member.get("member", {}).get("name")
                    if name:
                        return name
        return None

    # ------------------------------------------------------------------
    # Connection lifecycle
    # ------------------------------------------------------------------
    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Validate config, authenticate, start Pub/Sub pull, resolve bot id.

        Establishes every resource the adapter needs to serve traffic: the
        Chat REST client, an optional user-OAuth attachment client, and (for
        Pub/Sub inbound) the streaming subscriber plus its supervisor task.
        Any configuration or credential problem is recorded via
        ``_set_fatal_error`` and reported as ``False``.

        Args:
            is_reconnect: ``True`` when this call is a reconnect attempt
                rather than the initial startup.

        Returns:
            ``True`` when the adapter is ready to handle events.
        """
        # First call into the heavy google-cloud stack -- trigger the lazy
        # import. ``_load_google_modules()`` is idempotent and rebinds the
        # module globals (``pubsub_v1``, ``service_account``, ``HttpError``,
        # etc.) used throughout this file. Anything that runs *before* this
        # call would see the placeholders, so connect() is the natural gate.
        if not _load_google_modules():
            self._set_fatal_error(
                code="missing_deps",
                message="google-cloud-pubsub / google-api-python-client not installed",
                retryable=False,
            )
            return False

        self._loop = asyncio.get_running_loop()
        try:
            project_id, subscription_path = self._validate_config()
            credentials = self._load_sa_credentials()
        except (ValueError, FileNotFoundError) as exc:
            msg = _redact_sensitive(str(exc))
            logger.error("[GoogleChat] Config validation failed: %s", msg)
            self._set_fatal_error(code="config_invalid", message=msg, retryable=False)
            return False

        self._project_id = project_id
        self._subscription_path = subscription_path
        self._credentials = credentials

        # Build the Chat REST client. The discovery client is synchronous, so
        # every later call is wrapped in asyncio.to_thread.
        try:
            self._chat_api = await asyncio.to_thread(
                lambda: build_service(
                    "chat",
                    "v1",
                    credentials=credentials,
                    cache_discovery=False,
                )
            )
        except Exception as exc:
            msg = _redact_sensitive(str(exc))
            logger.error("[GoogleChat] Failed to build Chat API client: %s", msg)
            self._set_fatal_error(code="chat_api_init", message=msg, retryable=False)
            return False

        # Attempt to load the single-user OAuth credentials at startup.
        # In multi-user mode each user's token is loaded lazily by
        # ``_load_per_user_chat_api`` on first send. The single-user slot is
        # kept as a last-ditch fallback for installs that authorized before
        # per-user tokens existed, and for groups where the asker has no
        # per-user token yet. Failure here is NON-fatal: text messaging
        # continues to work; only attachments degrade to a
        # setup-instructions text notice.
        try:
            from .oauth import (
                load_user_credentials as _load_user_creds,
                build_user_chat_service as _build_user_chat,
                list_authorized_emails as _list_emails,
            )

            user_creds = await asyncio.to_thread(_load_user_creds)
            if user_creds is not None:
                self._user_credentials = user_creds
                self._user_chat_api = await asyncio.to_thread(lambda: _build_user_chat(user_creds))
                logger.info("[GoogleChat] Legacy user OAuth loaded —fallback attachment delivery enabled")
            authorized = await asyncio.to_thread(_list_emails)
            if authorized:
                logger.info(
                    "[GoogleChat] %d per-user OAuth tokens on disk: %s",
                    len(authorized),
                    ", ".join(authorized),
                )
            elif user_creds is None:
                logger.info(
                    "[GoogleChat] No user OAuth tokens at setup —file "
                    "attachments will degrade to text-only fallback. "
                    "Each user runs /setup-files once in their own DM "
                    "to enable native attachments."
                )
        except Exception as exc:
            logger.warning(
                "[GoogleChat] User OAuth load failed (attachments will degrade to text-only fallback): %s",
                _redact_sensitive(str(exc)),
            )
            self._user_credentials = None
            self._user_chat_api = None

        # Load the persistent thread-count store so the side-thread
        # heuristic in _build_message_event still works after a restart.
        try:
            await asyncio.to_thread(self._thread_count_store.load)
        except Exception:
            logger.warning(
                "[GoogleChat] thread-count store load failed (treating all threads as fresh)",
                exc_info=True,
            )

        if subscription_path is not None:
            # Confirm the subscription exists and that the SA can read it.
            self._subscriber = pubsub_v1.SubscriberClient(credentials=credentials)
            try:
                await asyncio.to_thread(lambda: self._subscriber.get_subscription(request={"subscription": subscription_path}))
            except gax_exceptions.NotFound:
                self._set_fatal_error(
                    code="subscription_not_found",
                    message="Pub/Sub subscription not found at configured path",
                    retryable=False,
                )
                return False
            except gax_exceptions.PermissionDenied:
                self._set_fatal_error(
                    code="subscription_permission",
                    message=("Service Account lacks roles/pubsub.subscriber on the subscription"),
                    retryable=False,
                )
                return False
            except Exception as exc:
                msg = _redact_sensitive(str(exc))
                logger.error("[GoogleChat] subscription.get failed: %s", msg)
                self._set_fatal_error(code="subscription_check", message=msg, retryable=True)
                return False

        # Resolve bot user_id eagerly: check the on-disk cache first, then
        # fall back to a members.list scan.
        self._bot_user_id = self._load_cached_bot_id()
        if not self._bot_user_id:
            self._bot_user_id = await self._resolve_bot_user_id()
            if self._bot_user_id:
                self._save_cached_bot_id(self._bot_user_id)
            else:
                logger.info("[GoogleChat] bot_user_id not yet resolved; will resolve on first addedToSpace or member lookup")

        if subscription_path is not None:
            # Run the Pub/Sub pull under a supervisor task that applies
            # exponential backoff + jitter on transient errors and gives up
            # after _MAX_RECONNECT_ATTEMPTS retries.
            self._supervisor_task = asyncio.create_task(self._run_supervisor())
            inbound = "pubsub"
        else:
            self._supervisor_task = None
            inbound = "http"

        self._mark_connected()
        logger.info(
            "[GoogleChat] Connected; project=%s, inbound=%s, subscription=%s, bot_user_id=%s, flow_control(msgs=%s, bytes=%s)",
            project_id or "<unset>",
            inbound,
            "<redacted>" if subscription_path else "<none>",
            self._bot_user_id or "<unresolved>",
            self._max_messages,
            self._max_bytes,
        )
        return True

    async def disconnect(self) -> None:
        """Tear down cleanly: stop accepting events, drain in-flight work, close clients.

        Cancels the Pub/Sub supervisor task, stops the streaming pull future,
        and closes the subscriber client. Every step is wrapped so a failure
        in one cannot abort the remaining teardown.
        """
        self._shutting_down = True
        if self._supervisor_task and not self._supervisor_task.done():
            self._supervisor_task.cancel()
            try:
                await asyncio.wait_for(self._supervisor_task, timeout=5.0)
            except (asyncio.CancelledError, asyncio.TimeoutError):
                pass
        if self._streaming_pull_future is not None:
            try:
                self._streaming_pull_future.cancel()
                await asyncio.to_thread(self._streaming_pull_future.result, 10.0)
            except Exception:
                pass
            self._streaming_pull_future = None
        if self._subscriber is not None:
            try:
                await asyncio.to_thread(self._subscriber.close)
            except Exception:
                pass
            self._subscriber = None
        self._mark_disconnected()
        logger.info("[GoogleChat] Disconnected")

    # ------------------------------------------------------------------
    # Pub/Sub supervisor (reconnect loop)
    # ------------------------------------------------------------------
    async def _run_supervisor(self) -> None:
        """Keep the streaming pull alive, reconnecting with exponential backoff.

        ``subscribe()`` returns a ``concurrent.futures.Future`` that resolves
        when the stream dies. This loop awaits ``future.result()`` in a worker
        thread, classifies each failure as fatal (authentication or permission)
        or transient, and gives up after ``_MAX_RECONNECT_ATTEMPTS`` consecutive
        transient failures.

        Returns:
            Nothing; runs until the adapter is shutting down or a fatal error
            is recorded.
        """
        attempt = 0
        while not self._shutting_down:
            flow = pubsub_v1.types.FlowControl(
                max_messages=self._max_messages,
                max_bytes=self._max_bytes,
            )
            try:
                future = self._subscriber.subscribe(
                    self._subscription_path,
                    callback=self._on_pubsub_message,
                    flow_control=flow,
                )
                self._streaming_pull_future = future
                if attempt > 0:
                    logger.info("[GoogleChat] Pub/Sub stream reconnected after %d attempts", attempt)
                attempt = 0
                # Blocks until the stream dies or is cancelled.
                await asyncio.to_thread(future.result)
                # Reaching this point normally means a shutdown was requested.
                if self._shutting_down:
                    return
            except asyncio.CancelledError:
                return
            except gax_exceptions.Unauthenticated:
                self._set_fatal_error(
                    code="pubsub_auth",
                    message="Pub/Sub authentication failed (SA key invalid/revoked)",
                    retryable=False,
                )
                return
            except gax_exceptions.PermissionDenied:
                self._set_fatal_error(
                    code="pubsub_permission",
                    message="SA lacks pubsub.subscriber on the subscription",
                    retryable=False,
                )
                return
            except Exception as exc:
                attempt += 1
                msg = _redact_sensitive(str(exc))
                logger.warning(
                    "[GoogleChat] Pub/Sub stream died (attempt %d/%d): %s",
                    attempt,
                    self._MAX_RECONNECT_ATTEMPTS,
                    msg,
                )
                if attempt >= self._MAX_RECONNECT_ATTEMPTS:
                    self._set_fatal_error(
                        code="pubsub_reconnect_exhausted",
                        message=f"Pub/Sub reconnect failed {attempt} times; giving up",
                        retryable=False,
                    )
                    return
                delay = min(
                    self._RECONNECT_MAX_DELAY,
                    self._RECONNECT_BASE_DELAY * (2 ** (attempt - 1)),
                )
                # Full jitter: pick uniformly in [0, delay].
                sleep_for = random.uniform(0, delay)
                try:
                    await asyncio.sleep(sleep_for)
                except asyncio.CancelledError:
                    return

    # ------------------------------------------------------------------
    # Inbound event handling (Pub/Sub callback runs in a thread)
    # ------------------------------------------------------------------
    @staticmethod
    def _extract_message_payload(envelope: Dict[str, Any], ce_type: str = "") -> Optional[Tuple[Dict[str, Any], Dict[str, Any], str]]:
        """Detect the Pub/Sub envelope format and return ``(message, space, format_name)``.

        Three envelope shapes are accepted. Returns ``None`` when the
        envelope is unrecognised, is a non-MESSAGE event, or otherwise
        should be silently dropped.

        Format 1 -- Workspace Add-ons (canonical, ce-type-driven)::

            {"chat": {"messagePayload": {"message": {...}, "space": {...}}}}

        Format 2 -- Native Chat API Pub/Sub (alternative configuration where
        the Chat app publishes events directly without the Workspace
        Add-ons wrapper)::

            {"type": "MESSAGE", "message": {...}, "space": {...}}

        Format 3 -- Relay / flat (a custom Cloud Run relay that flattens the
        Chat event into top-level fields)::

            {"event_type": "MESSAGE", "sender_email": "...", "text": "...",
             "space_name": "spaces/X", "thread_name": "spaces/X/threads/Y",
             "message_name": "spaces/X/messages/M.M"}

        For format 3 the helper synthesises a Chat-API-shaped ``message``
        dict so downstream code (`_dispatch_message` ->
        `_build_message_event`) can consume it without branching.

        Args:
            envelope: The decoded JSON body of the inbound event.
            ce_type: The Pub/Sub ``ce-type`` attribute, used to disambiguate
                Workspace Add-ons event kinds.

        Returns:
            ``(message, space, format_name)`` for a MESSAGE event, else
            ``None``.
        """
        # Format 1: Workspace Add-ons. The chat block carries one of
        # messagePayload / membershipPayload / cardClickedPayload depending
        # on the ce-type. ``_on_pubsub_message`` handles the membership and
        # card branches earlier, so this helper only needs to accept
        # message payloads.
        chat_block = envelope.get("chat") or {}
        msg_payload_wrapper = chat_block.get("messagePayload") if chat_block else None
        if msg_payload_wrapper:
            msg = msg_payload_wrapper.get("message") or {}
            space = msg_payload_wrapper.get("space") or msg.get("space") or {}
            return msg, space, "workspace_addons"

        # Format 2: Native Chat API Pub/Sub. Recognised by a top-level
        # ``message`` object together with a ``type`` field; only MESSAGE
        # events reach this branch.
        if isinstance(envelope.get("message"), dict):
            if envelope.get("type", "") != "MESSAGE":
                return None
            msg = envelope["message"]
            space = envelope.get("space") or msg.get("space") or {}
            return msg, space, "native_chat_api"

        # Format 3: Relay / flat. A relay such as a Cloud Run function
        # typically forwards Chat events in this flattened shape so the bot
        # can run without direct GCP credentials.
        if "event_type" in envelope or "sender_email" in envelope:
            if envelope.get("event_type", "MESSAGE") != "MESSAGE":
                return None
            sender_email = (envelope.get("sender_email") or "").strip()
            sender_display = envelope.get("sender_display_name") or sender_email or "Unknown"
            # Relay envelopes carry no Chat resource name for the sender, so
            # derive a stable surrogate from the email: dedup keys and session
            # ids then stay deterministic across redelivery.
            sender_name_surrogate = "users/relay-" + (sender_email or "unknown").replace("@", "_at_").replace(".", "_")
            text = envelope.get("text", "") or ""
            # Trust the relay's declared sender_type when present, so the
            # downstream BOT self-filter (sender_type == "BOT") fires for
            # bot-originated messages that the relay forwards. A hardcoded
            # "HUMAN" would make the bot re-process its own replies and would
            # let a relay envelope impersonate any allowlisted user without
            # ever being marked as a bot. When the field is absent, default to
            # "HUMAN".
            #
            # Operator contract: the relay MUST forward sender.type from the
            # upstream Chat event as ``sender_type``. A relay that reports bot
            # replies as HUMAN (or omits the field) cannot be told apart from
            # a genuine human here.
            sender_type_raw = envelope.get("sender_type") or "HUMAN"
            sender_type = str(sender_type_raw).strip().upper() or "HUMAN"
            if sender_type not in {"HUMAN", "BOT"}:
                sender_type = "HUMAN"
            msg: Dict[str, Any] = {
                "name": envelope.get("message_name", "") or "",
                "sender": {
                    "name": sender_name_surrogate,
                    "email": sender_email,
                    "displayName": sender_display,
                    "type": sender_type,
                },
                "text": text,
                "argumentText": text,
            }
            thread_name = envelope.get("thread_name") or ""
            if thread_name:
                msg["thread"] = {"name": thread_name}
            space = {
                "name": envelope.get("space_name", "") or "",
                "spaceType": envelope.get("space_type", "SPACE"),
            }
            return msg, space, "relay_flat"

        return None

    def _on_pubsub_message(self, message: Any) -> None:
        """Pub/Sub callback -- parse the envelope and hand it to the asyncio loop.

        Runs on a Pub/Sub SubscriberClient worker thread, NOT the event loop.
        It must never block and never raise: an exception out of this
        callback nacks the message and triggers infinite redelivery.

        Google Chat Events API messages are CloudEvents-style Pub/Sub
        messages. The event type lives in a Pub/Sub message attribute
        (``ce-type``), not in the JSON body. The body is wrapped in a
        ``chat`` object whose keys depend on the event type:

          - google.workspace.chat.message.v1.created
              -> envelope["chat"]["messagePayload"] = {space, message}
          - google.workspace.chat.membership.v1.created
              -> envelope["chat"]["membershipPayload"] = {space, membership}
          - google.workspace.chat.membership.v1.deleted
              -> envelope["chat"]["membershipPayload"] = {space, membership}
        """
        if self._shutting_down:
            message.nack()
            return
        try:
            envelope = json.loads(message.data.decode("utf-8"))
        except Exception:
            logger.exception("[GoogleChat] Could not parse Pub/Sub envelope")
            message.ack()
            return

        attrs = dict(getattr(message, "attributes", {}) or {})
        ce_type = attrs.get("ce-type") or ""
        logger.debug(
            "[GoogleChat] Envelope keys=%s, ce-type=%s",
            list(envelope.keys()),
            ce_type,
        )
        if os.getenv("GOOGLE_CHAT_DEBUG_RAW"):
            # Dangerous flag: the dump contains message text and sender
            # emails. It goes through the global redaction filter and stays
            # gated at DEBUG level so default log configurations never show
            # it. An operator must enable DEBUG logging AND set the env var.
            try:
                from agent.redact import redact_sensitive_text

                dump = redact_sensitive_text(json.dumps(envelope))
            except Exception:
                dump = "<redact filter unavailable>"
            logger.debug("[GoogleChat] RAW envelope (redacted): %s", dump[:2000])

        try:
            chat_block = envelope.get("chat") or {}

            # --- Membership (space add/remove) events ---
            if "membership" in ce_type or "MEMBERSHIP" in ce_type:
                mpl = chat_block.get("membershipPayload") or {}
                space = mpl.get("space") or {}
                membership = mpl.get("membership") or {}
                if "created" in ce_type:
                    # ADDED_TO_SPACE for this bot -- resolve our own user_id.
                    member = membership.get("member") or {}
                    if member.get("type") == "BOT" and not self._bot_user_id:
                        name = member.get("name")
                        if name:
                            self._bot_user_id = name
                            self._save_cached_bot_id(name)
                    logger.info("[GoogleChat] ADDED_TO_SPACE %s", space.get("name", "?"))
                else:
                    logger.info("[GoogleChat] REMOVED_FROM_SPACE %s", space.get("name", "?"))
                message.ack()
                return

            # --- Card / widget click events (v2 follow-up) ---
            if "widget" in ce_type or "card" in ce_type.lower():
                logger.info("[GoogleChat] Card/widget event ack'd (v2 feature, deferred)")
                message.ack()
                return

            # --- Message events: extract the payload and dispatch it ---
            extracted = self._extract_message_payload(envelope, ce_type)
            if extracted is None:
                logger.debug(
                    "[GoogleChat] Envelope did not match a known message format; ce-type=%s, keys=%s", ce_type, list(envelope.keys())
                )
                message.ack()
                return

            msg, space, _fmt = extracted
            sender = msg.get("sender") or {}
            sender_type = sender.get("type") or ""

            # Self-filter: drop messages originating from a bot (our own
            # replies and other bots' traffic).
            if sender_type == "BOT":
                message.ack()
                return

            # Dedup guard -- Pub/Sub delivery is at-least-once.
            msg_name = msg.get("name") or ""
            if msg_name and self._dedup.is_duplicate(msg_name):
                logger.debug("[GoogleChat] Dedup drop for %s", msg_name)
                message.ack()
                return

            # Attach the parent-level space to the message dict so
            # _build_message_event can always find it.
            msg_with_space = dict(msg)
            if "space" not in msg_with_space and space:
                msg_with_space["space"] = space

            # Add a synthetic top-level "space" field to the envelope so the
            # dispatch path sees one consistent shape regardless of format.
            enriched_env = dict(envelope)
            if "space" not in enriched_env and space:
                enriched_env["space"] = space

            self._submit_on_loop(self._dispatch_message(msg_with_space, enriched_env))
            message.ack()
        except Exception:
            logger.exception("[GoogleChat] Error in _on_pubsub_message")
            try:
                message.ack()
            except Exception:
                pass

    async def dispatch_http_event(self, envelope: Dict[str, Any]) -> Dict[str, Any]:
        """Handle one inbound Chat event delivered over an HTTP callback.

        This is the HTTP fallback for deployments with no public Pub/Sub
        consumer: a Cloud Run function (or any reverse proxy) forwards the
        webhook body here after ``verify_http_event_request`` has checked the
        bearer token. The semantics mirror the Pub/Sub path
        (``_on_pubsub_message``) exactly -- same bot self-filter, same
        ``MessageDeduplicator`` guard, same ``_dispatch_message`` handoff --
        so a message arriving through either transport is processed once.

        Args:
            envelope: The decoded Chat Events API JSON body, in any of the
                three shapes `_extract_message_payload` accepts.

        Returns:
            Always ``{}`` -- the empty dict tells the HTTP responder to
            reply ``204 No Content``, which is the 2xx Google Chat requires
            to consider the event delivered and stop retrying.
        """
        extracted = self._extract_message_payload(envelope)
        if extracted is None:
            return {}

        msg, space, _fmt = extracted
        sender = msg.get("sender") or {}
        if sender.get("type") == "BOT":
            return {}

        msg_name = msg.get("name") or ""
        if msg_name and self._dedup.is_duplicate(msg_name):
            return {}

        msg_with_space = dict(msg)
        if "space" not in msg_with_space and space:
            msg_with_space["space"] = space

        enriched_env = dict(envelope)
        if "space" not in enriched_env and space:
            enriched_env["space"] = space

        await self._dispatch_message(msg_with_space, enriched_env)
        return {}

    def verify_http_event_request(self, auth_header: str) -> Tuple[bool, str]:
        """Authenticate an inbound HTTP webhook by its Google bearer token.

        HTTP callback mode replaces Pub/Sub as the inbound transport, so this
        replaces the implicit trust Pub/Sub provides: the caller must prove
        the request came from the Google service account that Chat configured
        in the webhook signing settings.

        On top of token validity the ``email`` claim is matched against the
        configured service-account allowlist (comma-separated), so a valid
        token minted for a different service account is still rejected --
        otherwise anyone who could obtain a Chat ID token could post events
        into this bot.

        Args:
            auth_header: The raw ``Authorization`` header value, expected to
                be ``Bearer <token>``.

        Returns:
            ``(True, "")`` when the token is valid and the identity is
            allowlisted, otherwise ``(False, <reason_code>)`` with one of
            ``google_chat_http_events_not_configured``,
            ``missing_google_bearer``, ``invalid_google_bearer``, or
            ``unexpected_google_bearer_identity``.
        """
        if not self._http_events_audience or not self._http_events_service_account_email:
            return False, "google_chat_http_events_not_configured"

        if not auth_header.startswith("Bearer "):
            return False, "missing_google_bearer"

        token = auth_header[7:].strip()
        if not token:
            return False, "missing_google_bearer"

        try:
            claims = _verify_google_id_token(token, self._http_events_audience)
        except Exception as exc:
            logger.warning(
                "[GoogleChat] HTTP event bearer verification failed: %s",
                _redact_sensitive(str(exc)),
            )
            return False, "invalid_google_bearer"

        expected = {item.strip().lower() for item in self._http_events_service_account_email.split(",") if item.strip()}
        claim_email = str(claims.get("email") or "").strip().lower()
        if not claim_email or claim_email not in expected:
            return False, "unexpected_google_bearer_identity"

        return True, ""

    async def _dispatch_message(self, msg: Dict[str, Any], envelope: Dict[str, Any]) -> None:
        """Translate a Chat message payload into a MessageEvent and hand it off.

        Intercepts the ``/setup-files`` admin command BEFORE the agent sees
        it, because that is a bot-local OAuth setup flow rather than a prompt.
        Everything else flows to ``handle_message`` unchanged. Failures are
        logged and swallowed so one bad event cannot take down the loop task.
        """
        try:
            event = await self._build_message_event(msg, envelope)
            if event is None:
                return

            # Short-circuit /setup-files ahead of the agent dispatch.
            text = (event.text or "").strip()
            if text.startswith("/setup-files") and event.source is not None:
                # The sender's email (user_id_alt) is the per-user OAuth key:
                # the bot stores that user's token at
                # <data dir>/google_chat_user_tokens/<sanitized>.json, so when
                # User B asks for a file later in B's DM it is B's token that
                # gets used rather than the first person to run the setup.
                sender_email = event.source.user_id_alt if event.source and event.source.user_id_alt else None
                handled = await self._handle_setup_files_command(
                    chat_id=event.source.chat_id,
                    thread_id=event.source.thread_id,
                    raw_text=text,
                    sender_email=sender_email,
                )
                if handled:
                    return

            await self.handle_message(event)
        except Exception:
            logger.exception("[GoogleChat] _dispatch_message failed")

    async def _handle_setup_files_command(
        self,
        chat_id: str,
        thread_id: Optional[str],
        raw_text: str,
        sender_email: Optional[str] = None,
    ) -> bool:
        """Run the in-chat OAuth setup flow for native attachment delivery.

        Returns ``True`` if the message was consumed (no agent dispatch),
        ``False`` if it should fall through to the agent.

        Multi-user mode: ``sender_email`` is the asker's identity, which is
        also the per-user OAuth key. Status, start, revoke and code-exchange
        all operate on THIS user's token slot. When ``sender_email`` is
        ``None`` (e.g. tests, or inbound events without a populated email
        field) the handler falls back to the single-user token path so
        installs that authorized before per-user tokens existed keep working.

        Subcommands:
          /setup-files                  -> show status + next step
          /setup-files start            -> print OAuth URL
          /setup-files revoke           -> revoke and delete stored token
          /setup-files <CODE_OR_URL>    -> exchange auth code for token

        Pre-requisite: client_secret.json must already be on the host
        (one-time terminal step). The status reply tells the user how to
        do that if it's missing.
        """
        from . import oauth as oauth_helper

        # Normalise the email: lowercase + strip. The on-disk token path is
        # sanitized further inside the helper, but applying the same
        # normalization at both ends keeps the cache lookups consistent.
        sender_key = sender_email.strip().lower() if sender_email else None

        parts = raw_text.split(maxsplit=1)
        # parts[0] is "/setup-files"; parts[1:] is the optional argument.
        arg = parts[1].strip() if len(parts) > 1 else ""

        async def _reply(text: str) -> None:
            """Post a ``/setup-files`` status reply back into the conversation.

            The reply is threaded to *thread_id* when the setup request
            arrived in a thread, so it lands next to the question instead of
            at top level. Delivery failures are swallowed (DEBUG only):
            setup errors must never propagate out of
            ``_handle_setup_files_command`` and abort the turn.

            Args:
                text: Markdown-formatted reply body.
            """
            body: Dict[str, Any] = {"text": text}
            if thread_id:
                body["thread"] = {"name": thread_id}
            try:
                await self._create_message(chat_id, body)
            except Exception:
                logger.debug(
                    "[GoogleChat] /setup-files reply send failed",
                    exc_info=True,
                )

        # No argument: report what is already configured and the next step.
        if not arg:
            client_secret_present = oauth_helper._client_secret_path().exists()
            token_path = oauth_helper._token_path(sender_key)
            token_present = token_path.exists()
            creds = oauth_helper.load_user_credentials(sender_key) if token_present else None
            if creds is not None:
                who = sender_key or "shared (legacy)"
                await _reply(
                    "✅Native attachment delivery is **active** for "
                    f"`{who}`.\n"
                    f"Token: `{token_path}`\n"
                    "Send `/setup-files revoke` to disable."
                )
                return True
            if not client_secret_present:
                await _reply(
                    "🔧 Native attachment delivery is **not configured**.\n"
                    "**Step 1 (one-time, on the host):** create OAuth client "
                    "credentials at "
                    "https://console.cloud.google.com/apis/credentials →"
                    "*Create credentials* →*OAuth client ID* →*Desktop app*. "
                    "Download the JSON. Then on the host run:\n"
                    "```\n"
                    "python -m plugins.platforms.google_chat.oauth "
                    "--client-secret /path/to/client_secret.json\n"
                    "```\n"
                    "**Step 2:** come back here and send `/setup-files start`."
                )
                return True
            await _reply("🔧 Client credentials are stored but you haven't authorized yet. Send `/setup-files start` to begin.")
            return True

        if arg == "start":
            if not oauth_helper._client_secret_path().exists():
                await _reply("⚠️ No client credentials stored for this profile. Send `/setup-files` (no args) for setup instructions.")
                return True
            try:
                # Reuse the helper's URL generation, but capture stdout on a sync
                # thread so nothing is printed into the gateway terminal.
                import io
                import contextlib

                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    await asyncio.to_thread(
                        oauth_helper.get_auth_url,
                        sender_key,
                    )
                auth_url = buf.getvalue().strip().splitlines()[-1]
            except SystemExit:
                await _reply("❌Couldn't generate the OAuth URL. Check the gateway logs and verify the client_secret.json is valid.")
                return True
            except Exception as exc:
                logger.warning(
                    "[GoogleChat] /setup-files start failed: %s",
                    exc,
                )
                await _reply(f"❌Error: {exc}")
                return True
            await _reply(
                "1. Open this URL in your browser and authorize:\n"
                f"{auth_url}\n\n"
                "2. After clicking *Allow*, your browser will fail to load "
                "`http://localhost:1/?...&code=...`. That's expected.\n\n"
                "3. Copy the entire failed URL from the browser's URL bar "
                "and paste it back here as: `/setup-files <PASTE_URL>` "
                "(or just the `code=...` value).\n\n"
                "Tip: the URL contains your access grant —keep it private."
            )
            return True

        if arg == "revoke":
            try:
                import io
                import contextlib

                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    await asyncio.to_thread(oauth_helper.revoke, sender_key)
                output = buf.getvalue().strip() or "Revoked."
            except SystemExit:
                output = "Revoke completed (some steps may have been skipped)."
            except Exception as exc:
                logger.warning(
                    "[GoogleChat] /setup-files revoke failed: %s",
                    exc,
                )
                await _reply(f"❌Error revoking: {exc}")
                return True
            # Drop the cached credentials so subsequent uploads fall through to
            # the setup-instructions text notice right away. Evict only the
            # sender's slot -- Bob revoking must not break Alice's per-user
            # token, nor the shared single-user fallback that other users
            # may still rely on.
            if sender_key:
                self._user_creds_by_email.pop(sender_key, None)
                self._user_chat_api_by_email.pop(sender_key, None)
            else:
                self._user_credentials = None
                self._user_chat_api = None
            await _reply(f"✅Done.\n```\n{output}\n```")
            return True

        # Anything else is treated as the auth code, or the failed-redirect
        # URL the user pasted back.
        try:
            import io
            import contextlib

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                await asyncio.to_thread(
                    oauth_helper.exchange_auth_code,
                    arg,
                    sender_key,
                )
            output = buf.getvalue().strip()
        except SystemExit:
            await _reply(
                "❌Token exchange failed. The code may have expired or "
                "the URL is malformed. Send `/setup-files start` to get "
                "a fresh OAuth URL."
            )
            return True
        except Exception as exc:
            logger.warning(
                "[GoogleChat] /setup-files exchange failed: %s",
                exc,
            )
            await _reply(f"❌Error: {exc}")
            return True

        # Re-load credentials into the adapter so the next file send uses
        # them WITHOUT a gateway restart.
        try:
            new_creds = await asyncio.to_thread(
                oauth_helper.load_user_credentials,
                sender_key,
            )
            if new_creds is not None:
                new_api = await asyncio.to_thread(lambda: oauth_helper.build_user_chat_service(new_creds))
                if sender_key:
                    self._user_creds_by_email[sender_key] = new_creds
                    self._user_chat_api_by_email[sender_key] = new_api
                else:
                    self._user_credentials = new_creds
                    self._user_chat_api = new_api
                await _reply("✅Authorized! Native attachment delivery is now active. Try asking me to send you a PDF.")
                return True
        except Exception as exc:
            logger.warning(
                "[GoogleChat] post-exchange creds load failed: %s",
                exc,
            )

        await _reply(
            "⚠️ Token exchanged but the gateway couldn't load the new "
            "credentials in-memory. Restart the gateway and the token "
            f"at `{oauth_helper._token_path(sender_key)}` will be picked "
            f"up.\nHelper output:\n```\n{output}\n```"
        )
        return True

    async def _build_message_event(self, msg: Dict[str, Any], envelope: Dict[str, Any]) -> Optional[MessageEvent]:
        """Parse a Chat API message into an Encre MessageEvent.

        Builds the source identity, downloads any attachments, decides the
        session/thread routing, and returns ``None`` when there is nothing
        to dispatch.
        """
        space = envelope.get("space") or msg.get("space") or {}
        space_name = space.get("name") or ""  # "spaces/XXX"
        space_type = (space.get("type") or space.get("spaceType") or "").upper()
        thread = msg.get("thread") or {}
        thread_name = thread.get("name") or None
        sender = msg.get("sender") or {}
        sender_name = sender.get("name") or ""
        sender_display = sender.get("displayName") or sender.get("email") or sender_name
        sender_email = sender.get("email") or ""

        # Remember the asker's email per chat_id so _send_file can pick the
        # correct per-user OAuth token when the agent later wants to send an
        # attachment in this conversation. Lowercased so cache hits line up
        # with the sanitized token-file lookup.
        if sender_email and space_name:
            self._last_sender_by_chat[space_name] = sender_email.strip().lower()

        chat_type = "dm" if space_type in {"DIRECT_MESSAGE", "DM"} else "group"
        text = msg.get("argumentText") or msg.get("text") or ""
        text = text.strip()

        # Slash command: emit MessageType.COMMAND with normalised text.
        slash = msg.get("slashCommand") or {}
        is_slash = bool(slash)
        if is_slash:
            command_id = str(slash.get("commandId") or "")
            if command_id and not text.startswith("/"):
                text = f"/cmd_{command_id} {text}".strip()

        # Attachments: download each one and cache it locally.
        media_urls: List[str] = []
        media_types: List[str] = []
        message_type = MessageType.TEXT
        attachments = msg.get("attachment") or []
        for att in attachments:
            try:
                local_path, mime = await self._download_attachment(att)
            except Exception:
                logger.exception("[GoogleChat] attachment download failed")
                continue
            if not local_path:
                continue
            media_urls.append(local_path)
            media_types.append(mime or "application/octet-stream")
            # When the message has no text, derive MessageType from the
            # first attachment's MIME type.
            if message_type == MessageType.TEXT and not text:
                message_type = _mime_for_message_type(mime or "")

        if is_slash:
            message_type = MessageType.COMMAND

        # Increment the persistent inbound count for this thread. The
        # PRE-increment value (0 the very first time this thread is seen,
        # persisted across gateway restarts) drives the main-flow vs
        # side-thread heuristic below.
        prev_thread_count = 0
        if thread_name and space_name:
            prev_thread_count = self._thread_count_store.incr(space_name, thread_name)

        # Session-thread + outbound-thread routing for DMs:
        # - prev_count == 0  -> first message in this thread. Google Chat
        #   creates a fresh thread per top-level message in the DM input
        #   box; treat it as "main flow" so all top-level messages share
        #   one DM session and the user keeps continuity. The bot's reply
        #   ALSO must NOT thread with the user message -- passing thread.name
        #   on outbound makes Chat render the pair as an expandable thread
        #   under the user's message instead of two adjacent top-level cards.
        # - prev_count >= 1  -> user explicitly engaged a thread that
        #   already had messages (clicked "Reply in thread" on a prior
        #   message). Isolate session by chat_id+thread_id, AND keep the
        #   bot's reply inside that thread.
        #
        # For groups, threads ARE meaningful conversational containers
        # (Telegram forum / Discord thread parity); always isolate AND
        # always reply in-thread.
        if chat_type == "dm":
            is_side_thread = prev_thread_count > 0
            session_thread_id = thread_name if is_side_thread else None
            # Populate the outbound thread cache only for side threads, so
            # _resolve_thread_id falls through to "no thread" on the main
            # flow and the bot reply lands as a top-level sibling.
            if thread_name and space_name and is_side_thread:
                self._last_inbound_thread[space_name] = thread_name
            elif space_name:
                self._last_inbound_thread.pop(space_name, None)
        else:
            session_thread_id = thread_name
            # Group replies always stay inside the thread.
            if thread_name and space_name:
                self._last_inbound_thread[space_name] = thread_name

        source = self.build_source(
            chat_id=space_name,
            chat_name=space.get("displayName") or space.get("name") or "",
            chat_type=chat_type,
            # ``user_id`` is the canonical identity used by allowlists, session keys,
            # and audit. Operators configure ``GOOGLE_CHAT_ALLOWED_USERS``
            # with email addresses (the value Google Chat surfaces in its UI),
            # so the email is the natural canonical id. The Chat resource name
            # ``users/{id}`` moves to ``user_id_alt`` for traceability and for
            # Chat-API operations that need it. Falls back to the resource name
            # when the sender has no email (rare -- bot-to-bot or system events).
            user_id=(sender_email or sender_name),
            user_name=sender_display,
            thread_id=session_thread_id,
            user_id_alt=(sender_name or None),
        )
        return MessageEvent(
            text=text,
            message_type=message_type,
            source=source,
            raw_message=msg,
            message_id=msg.get("name") or None,
            media_urls=media_urls,
            media_types=media_types,
        )

    async def _download_attachment(self, attachment: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
        """Download an inbound attachment to the local cache; return (path, mime).

        Priority for bot Service Accounts:

          1. ``attachmentDataRef.resourceName`` via ``chat.media.download`` --
             the supported bot path. The Service Account bearer token has
             ``chat.bot`` scope which the Chat API authorises against the
             space membership.
          2. Drive-hosted files (``source == 'DRIVE_FILE'``) require user
             OAuth and Drive scope; skip with a log.
          3. Direct HTTP fetch of ``downloadUri`` only as a last resort --
             that URL is meant for user OAuth tokens (chat.google.com
             returns 401 for SA bearer tokens) and is unlikely to work,
             but we keep the path for forward-compat with Google changes.

        Returns:
            A ``(local_path, mime)`` pair, or ``(None, mime)`` when the
            attachment cannot be retrieved.
        """
        mime = attachment.get("contentType") or ""
        source = attachment.get("source") or ""
        name = attachment.get("name") or ""
        attachment_data_ref = attachment.get("attachmentDataRef") or {}
        resource_name = attachment_data_ref.get("resourceName") or ""
        download_uri = attachment.get("downloadUri") or ""

        # Note on ``source == "DRIVE_FILE"``: Google Chat tags BOTH drag-and-drop
        # chat uploads AND Drive-picker shares with this source string, but
        # the two have different access models. Drag-and-drop uploads come
        # with an ``attachmentDataRef.resourceName`` that a bot SA token CAN
        # download via ``media.download_media``. Pure Drive-picker shares often
        # lack that field and require user OAuth + Drive scope (which we
        # deliberately do not request). So short-circuit only when there is
        # nothing the bot path can use -- otherwise try the bot path first.
        if source == "DRIVE_FILE" and not resource_name:
            logger.info("[GoogleChat] Skipping Drive-picker attachment (no resourceName, would need user-OAuth Drive scope)")
            return None, mime

        data: Optional[bytes] = None

        # Path 1: media.download using attachmentDataRef.resourceName (bot path).
        if resource_name:

            def _fetch_media() -> bytes:
                """Stream the attachment through Chat's ``media.download_media``.

                The canonical bot path: the service-account bearer token is
                authorised against the space membership, so this works for
                drag-and-drop uploads. Downloaded in chunks via
                ``MediaIoBaseDownload`` because ``googleapiclient``'s buffered
                download helper is unsuitable for large files (it cannot be
                resumed and holds the whole body twice). Runs on a worker
                thread -- it is synchronous and must not block the loop.
                """
                req = self._chat_api.media().download_media(
                    resourceName=resource_name,
                )
                from googleapiclient.http import MediaIoBaseDownload
                import io

                buf = io.BytesIO()
                downloader = MediaIoBaseDownload(buf, req)
                done = False
                while not done:
                    _status, done = downloader.next_chunk()
                return buf.getvalue()

            try:
                data = await asyncio.to_thread(_fetch_media)
            except HttpError as exc:
                logger.warning(
                    "[GoogleChat] media.download_media failed: %s",
                    _redact_sensitive(str(exc)),
                )
                data = None

        # Path 2: downloadUri fallback (rarely succeeds with SA tokens, but try).
        if data is None and download_uri:
            if not _is_google_owned_host(download_uri):
                logger.warning("[GoogleChat] Rejecting attachment fetch: non-Google host")
                return None, mime

            def _fetch_uri() -> bytes:
                """Fetch ``downloadUri`` over HTTPS with SA credentials.

                Last-resort fallback: Google provisions ``downloadUri`` for
                user-OAuth tokens, so a service-account bearer token usually
                gets 401 here. Kept for forward-compat with Google changing
                that policy. Only reached after
                ``_is_google_owned_host`` has vouched for the host, which is
                the SSRF guard that stops a crafted event from pointing at
                the metadata service and exfiltrating the SA token.
                """
                import google.auth.transport.requests as gar

                authed_session = gar.AuthorizedSession(self._credentials)
                resp = authed_session.get(download_uri, timeout=30)
                resp.raise_for_status()
                return resp.content

            try:
                data = await asyncio.to_thread(_fetch_uri)
            except Exception as exc:
                logger.warning(
                    "[GoogleChat] downloadUri fetch failed (SA tokens often "
                    "lack access here; this is expected for user-uploaded "
                    "content): %s",
                    _redact_sensitive(str(exc)),
                )
                return None, mime

        if data is None:
            return None, mime

        # Cache by MIME type. The cache_* helpers take an ``ext`` keyword for
        # media (image/audio/video) but a positional ``filename`` for docs.
        filename = name.split("/")[-1] if name else "attachment"
        if "." in filename:
            ext = "." + filename.rsplit(".", 1)[-1].lower()
        else:
            ext = ""
        if mime.startswith("image/"):
            local = cache_image_from_bytes(data, ext=ext or ".jpg")
        elif mime.startswith("audio/"):
            local = cache_audio_from_bytes(data, ext=ext or ".ogg")
        elif mime.startswith("video/"):
            local = cache_video_from_bytes(data, ext=ext or ".mp4")
        else:
            local = cache_document_from_bytes(data, filename)
        return local, mime

    # ------------------------------------------------------------------
    # Outbound send paths
    # ------------------------------------------------------------------
    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a text message.

        The signature matches ``BasePlatformAdapter.send``: ``content`` is the
        message body, ``reply_to`` is an optional message_id (the inbound
        message to thread under), and ``metadata`` may carry ``thread_id``
        (the resolved Google Chat ``spaces/X/threads/Y`` resource name).

        When a typing card is tracked for this chat it is transformed in place
        via ``messages.patch`` -- never delete+create. Deleting shows a
        tombstone ("Message deleted by its author"), which is visual noise;
        patching rewrites the existing message's text seamlessly.

        The base class's ``_keep_typing`` loop is paused for this chat while
        sending so it cannot post a racing typing card between the patch and
        the reply.

        Content longer than MAX_MESSAGE_LENGTH is split: the first chunk
        patches the typing card (when present), later chunks become new
        messages.

        Args:
            chat_id: The target space resource name.
            content: Markdown text to send.
            reply_to: Optional message id to thread the reply under.
            metadata: Optional mapping; ``thread_id`` is honoured.

        Returns:
            The ``SendResult`` of the last chunk posted.
        """
        thread_id = self._resolve_thread_id(reply_to, metadata, chat_id=chat_id)
        self.pause_typing_for_chat(chat_id)
        try:
            # Convert the standard Markdown the LLM emits into Chat's dialect
            # and strip invisible Unicode that renders as a missing-glyph box.
            # Done BEFORE chunking so the size limit applies to the rendered
            # form, not the source markdown.
            chunks = self._chunk_text(self.format_message(content))
            if not chunks:
                return SendResult(success=False, error="empty message")

            last_result: Optional[SendResult] = None
            typing_msg_name = self._typing_messages.pop(chat_id, None)
            # Treat a leftover sentinel as "no real card to patch" -- defensive.
            if typing_msg_name == _TYPING_CONSUMED_SENTINEL:
                typing_msg_name = None
            patched_typing = False

            for idx, chunk in enumerate(chunks):
                body: Dict[str, Any] = {"text": chunk}
                # Only new-message creates need a thread; a patch inherits it.
                if thread_id and (idx > 0 or not typing_msg_name):
                    body["thread"] = {"name": thread_id}
                try:
                    if idx == 0 and typing_msg_name:
                        result = await self._patch_message(typing_msg_name, body)
                        patched_typing = True
                    else:
                        result = await self._create_message(chat_id, body)
                    last_result = result
                except HttpError as exc:
                    status = getattr(getattr(exc, "resp", None), "status", None)
                    if status == 403:
                        self._set_fatal_error(
                            code="chat_forbidden",
                            message="Bot lacks access (removed from space or perms revoked)",
                            retryable=False,
                        )
                        return SendResult(success=False, error=str(exc))
                    if status == 404:
                        # The typing card was deleted out from under us, or the
                        # space is gone. For a first-chunk patch failure, create
                        # a fresh message instead.
                        if idx == 0 and typing_msg_name:
                            logger.info("[GoogleChat] Typing card disappeared; creating new message")
                            typing_msg_name = None
                            result = await self._create_message(chat_id, body)
                            last_result = result
                            continue
                        logger.info("[GoogleChat] send target 404; skipping")
                        return SendResult(success=False, error="target not found")
                    if status == 429:
                        self._rate_limit_hits[chat_id] = self._rate_limit_hits.get(chat_id, 0) + 1
                        if self._rate_limit_hits[chat_id] >= _RATE_LIMIT_WARN_THRESHOLD:
                            logger.warning(
                                "[GoogleChat] Rate limit hit %d times on chat; throttling",
                                self._rate_limit_hits[chat_id],
                            )
                        raise
                    raise
            if last_result is None:
                return SendResult(success=False, error="empty message")
            # Mark the chat's typing slot as "consumed". The base class's
            # _keep_typing loop can still iterate once more before
            # typing_task.cancel() lands; the sentinel stops it from posting
            # a fresh marker that the safety-net stop_typing would then delete
            # and tombstone. Cleared in on_processing_complete.
            if patched_typing:
                self._typing_messages[chat_id] = _TYPING_CONSUMED_SENTINEL
            return last_result
        finally:
            self.resume_typing_for_chat(chat_id)

    async def send_card(
        self,
        chat_id: str,
        card: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a rich card compiled by `card_spec_to_cards_v2`.

        Wraps the already-compiled ``cardsV2`` element into a message body
        (cards go in a list, never bare) and resolves the reply thread the
        same way `send` does. Unlike `send`, failures never raise: card
        delivery is best-effort UI, so a bad card is reported as a
        ``SendResult`` and the caller falls back to plain text.

        Args:
            chat_id: Target space resource name, e.g. ``spaces/AAAA``.
            card: A Chat ``cardsV2`` element, normally the output of
                `card_spec_to_cards_v2`.
            metadata: Optional mapping; ``thread_id`` is honoured.

        Returns:
            A ``SendResult``; on success ``raw_response`` carries the
            submitted ``cardsV2`` payload so tooling that echoes the result
            can tell a card from text.
        """
        body: Dict[str, Any] = {"cardsV2": [card]}
        thread_id = self._resolve_thread_id(None, metadata, chat_id=chat_id)
        if thread_id:
            body["thread"] = {"name": thread_id}
        try:
            result = await self._create_message(chat_id, body)
            result.raw_response = result.raw_response or {"cardsV2": body["cardsV2"]}
            return result
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            return SendResult(
                success=False,
                error=_redact_sensitive(str(exc)),
                retryable=status in _RETRYABLE_HTTP_STATUSES,
            )
        except Exception as exc:
            logger.debug("[GoogleChat] send_card failed", exc_info=True)
            return SendResult(
                success=False,
                error=_redact_sensitive(str(exc)),
                retryable=_is_retryable_error(exc),
            )

    async def send_clarify(
        self,
        chat_id: str,
        question: str,
        choices: Optional[list],
        clarify_id: str,
        session_key: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Render an agent clarification as a Chat card with reply buttons.

        Google Chat has no native quick-reply or poll widget, so choices
        become a ``buttonList`` where each button fires the synthetic
        ``encre_clarify`` action. Button labels are capped at 80 chars (Chat
        truncates silently beyond that) and an explicit "Other / type
        answer" escape hatch is always appended, since Chat buttons cannot
        capture free text.

        The clarify id is only recorded in ``_clarify_state`` AFTER the card
        is posted successfully; otherwise a click would arrive with no
        pending clarification to resolve.

        Args:
            chat_id: Target space resource name.
            question: The question text shown above the buttons.
            choices: Candidate answers; blank entries are dropped.
            clarify_id: Correlates a later click back to this turn.
            session_key: Session this clarification is pending for.
            metadata: Optional mapping; ``thread_id`` is honoured.

        Returns:
            The card's ``SendResult``, or the base-class plain-text result
            when there are no choices or the card fails to post.
        """
        if not choices:
            return await super().send_clarify(chat_id, question, choices, clarify_id, session_key, metadata)

        buttons: List[Dict[str, Any]] = []
        for choice in choices:
            choice_text = str(choice).strip()
            if not choice_text:
                continue
            label = choice_text if len(choice_text) <= 80 else choice_text[:77] + "..."
            buttons.append(
                {
                    "text": label,
                    "action": "encre_clarify",
                    "parameters": {
                        "clarify_id": clarify_id,
                        "choice": choice_text,
                    },
                }
            )
        buttons.append(
            {
                "text": "Other / type answer",
                "action": "encre_clarify",
                "parameters": {
                    "clarify_id": clarify_id,
                    "choice": "__other__",
                },
            }
        )
        if not buttons:
            return await super().send_clarify(chat_id, question, choices, clarify_id, session_key, metadata)

        card = card_spec_to_cards_v2(
            {
                "card_id": f"clarify-{clarify_id}",
                "header": {"title": "Question"},
                "sections": [
                    {
                        "widgets": [
                            {"type": "text", "text": f"❌{question}"},
                            {"type": "buttons", "buttons": buttons},
                        ]
                    }
                ],
            }
        )
        result = await self.send_card(chat_id, card, metadata=metadata)
        if result.success:
            self._clarify_state[clarify_id] = session_key
            return result
        return await super().send_clarify(chat_id, question, choices, clarify_id, session_key, metadata)

    async def edit_message(
        self,
        chat_id: str,
        message_id: str,
        content: str,
        *,
        finalize: bool = False,
    ) -> SendResult:
        """Edit a previously sent message via ``messages.patch``.

        Required for the gateway tool-progress + token-streaming pipeline:
        ``GatewayStreamConsumer`` and ``send_progress_messages`` both gate on
        this method being overridden (see gateway/run.py and
        gateway/stream_consumer.py). Without it Google Chat shows no tool
        activity at all (no "web_search started" line, no progressive token
        edits).

        ``message_id`` is the Google Chat resource name
        ``spaces/X/messages/Y``. ``finalize`` is unused here -- Google Chat's
        patch API has no streaming lifecycle state, so the same patch both
        closes the stream and supersedes any prior edit.

        404 (message gone) and 403 (permissions revoked) are reported as
        non-success; the gateway falls back to ``send()`` on the next edit
        cycle.

        Args:
            chat_id: The space resource name the message lives in.
            message_id: The ``spaces/X/messages/Y`` resource name to patch.
            content: The replacement text.
            finalize: Accepted for signature parity; ignored.

        Returns:
            A ``SendResult`` describing the outcome of the patch.
        """
        if not message_id:
            return SendResult(success=False, error="missing message_id")
        # Google Chat caps message text at 4096 characters; we stay under it
        # elsewhere too, so truncate here rather than fail the edit.
        if len(content) > _MAX_TEXT_LENGTH:
            content = content[: _MAX_TEXT_LENGTH - 1] + "…"
        try:
            return await self._patch_message(message_id, {"text": content})
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            if status == 429:
                self._rate_limit_hits[chat_id] = self._rate_limit_hits.get(chat_id, 0) + 1
            return SendResult(success=False, error=_redact_sensitive(str(exc)))
        except Exception as exc:
            logger.debug("[GoogleChat] edit_message failed", exc_info=True)
            return SendResult(success=False, error=str(exc))

    async def delete_message(self, chat_id: str, message_id: str) -> bool:
        """Delete a message -- used sparingly (deletion creates a tombstone).

        The base contract returns False when deletion is unsupported. This
        adapter does support it, but most internal callers should prefer
        ``edit_message`` to avoid the "Message deleted by its author"
        tombstone. Provided so the gateway's stream-consumer fallback paths
        (for example removing an aborted partial preview) work correctly when
        explicit deletion really is the right call.

        Returns:
            ``True`` when the message was deleted, ``False`` on any failure
            or when the id is empty.
        """
        if not message_id:
            return False

        def _do_delete() -> None:
            """Synchronous ``spaces.messages.delete`` for the worker thread.

            Deleting is deliberately the least-used outbound path: Chat
            renders a "Message deleted by its author" tombstone where the
            message was, so most callers prefer `edit_message`.
            ``message_id`` must be the full ``spaces/X/messages/Y`` resource
            name -- a bare id would 404.
            """
            (self._chat_api.spaces().messages().delete(name=message_id).execute(http=self._new_authed_http()))

        try:
            await asyncio.to_thread(_do_delete)
            return True
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            if status in {403, 404}:
                return False
            logger.debug(
                "[GoogleChat] delete_message failed: %s",
                _redact_sensitive(str(exc)),
            )
            return False
        except Exception:
            logger.debug("[GoogleChat] delete_message failed", exc_info=True)
            return False

    async def _patch_message(self, message_name: str, body: Dict[str, Any]) -> SendResult:
        """Update a message's text (and optionally cards) in place.

        Args:
            message_name: The ``spaces/X/messages/Y`` resource name to patch.
            body: Fields to change; ``text`` and/or ``cardsV2``.

        Returns:
            A successful ``SendResult`` whose ``message_id`` is the
            canonical message name returned by the API.
        """
        update_mask_fields = []
        if "text" in body:
            update_mask_fields.append("text")
        if "cardsV2" in body:
            update_mask_fields.append("cardsV2")
        update_mask = ",".join(update_mask_fields) or "text"

        # A patch body cannot carry thread -- the thread is immutable.
        patch_body = {
            k: v
            for k, v in body.items()
            if k
            not in {
                "thread",
            }
        }

        def _do_patch() -> Dict[str, Any]:
            """Synchronous ``spaces.messages.patch`` for the worker thread.

            ``updateMask`` must enumerate every field being changed -- Chat
            ignores unlisted fields rather than erroring, so omitting
            ``cardsV2`` here would silently drop a card update. The response
            carries the canonical message ``name``, which callers reuse as
            the message id.
            """
            return (
                self._chat_api.spaces()
                .messages()
                .patch(name=message_name, updateMask=update_mask, body=patch_body)
                .execute(http=self._new_authed_http())
            )

        resp = await asyncio.to_thread(_do_patch)
        return SendResult(success=True, message_id=resp.get("name", message_name))

    def _chunk_text(self, text: str) -> List[str]:
        """Split *text* into Chat-size-safe pieces without breaking paragraphs.

        Google Chat's hard limit is 4096 characters per message;
        ``_MAX_TEXT_LENGTH`` (4000) leaves margin for UTF-8 expansion and
        Chat-side escaping. The split point prefers the last newline before
        the cutoff so a chunk doesn't start mid-paragraph, but only if that
        newline is in the back half of the window -- otherwise a paragraph
        longer than the whole limit would stall the split and the
        half-empty chunk would be a waste. A message this long becomes a
        visible list of adjacent cards, which Chat renders fine.

        Args:
            text: The rendered message body to split.

        Returns:
            Ordered chunks; ``[]`` for empty input. Joining the chunks back
            reproduces the input modulo whitespace at the cut points.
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
            # Prefer splitting on a newline near the cutoff.
            cut = remaining.rfind("\n", 0, _MAX_TEXT_LENGTH)
            if cut < _MAX_TEXT_LENGTH // 2:
                cut = _MAX_TEXT_LENGTH
            chunks.append(remaining[:cut])
            remaining = remaining[cut:].lstrip()
        return chunks

    # ------------------------------------------------------------------
    # Outbound formatting
    # ------------------------------------------------------------------
    # Invisible Unicode codepoints that render as a missing-glyph box in Google
    # Chat's restricted font stack. ZWJ/ZWNJ/ZWS are the glue inside
    # composite emoji and bidirectional text; Variation Selectors
    # control text-vs-emoji presentation but Chat ignores them and
    # often shows a blank box.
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

    @classmethod
    def format_message(cls, content: str) -> str:
        """Convert standard Markdown to Google Chat's formatting dialect.

        Google Chat renders a small subset: ``*bold*``, ``_italic_``,
        ``~strikethrough~``, fenced/inline code. Standard Markdown
        constructs (``**bold**``, ``# headers``, ``[text](url)``) do not
        render and need conversion before they reach Chat.

        Code blocks (fenced AND inline) are protected from transformation
        via placeholder substitution so backticks-wrapped content with
        literal asterisks or brackets stays intact. Invisible Unicode
        codepoints that render as tofu in Chat's restricted font stack are
        stripped at the end. Empty/None input passes through unchanged.

        Args:
            content: The Markdown text produced by the agent.

        Returns:
            The Chat-dialect rendering of *content*, or *content* itself
            when it is empty/None.
        """
        if not content:
            return content

        text = content
        placeholders: Dict[str, str] = {}
        counter = [0]

        def _ph(value: str) -> str:
            """Hide *value* behind a unique placeholder until restoration.

            ``format_message`` applies several overlapping regex passes
            (fenced code, inline code, headers, bold, links). Without
            placeholders an earlier pass's output would be re-matched by a
            later one -- e.g. ``**code**`` inside a fenced block would be
            bold-converted even though it is literal. Keys use NUL bytes
            that cannot legally appear in Markdown source, so restoration
            can never collide with user text.

            Args:
                value: The exact source substring to protect verbatim.

            Returns:
                A placeholder key that ``value`` is swapped back for after
                all passes complete.
            """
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

        # Bold: **text** -> *text*, since Google Chat uses single
        # asterisks for emphasis.
        text = re.sub(
            r"\*\*(.+?)\*\*",
            lambda m: _ph(f"*{m.group(1)}*"),
            text,
        )

        # Markdown link [text](url) -> <url|text>, the Slack-style
        # angle-bracket link syntax Google Chat renders as a hyperlink.
        text = re.sub(
            r"\[([^\]]+)\]\(([^)]+)\)",
            lambda m: _ph(f"<{m.group(2)}|{m.group(1)}>"),
            text,
        )

        # Drop the invisible codepoints that would render as tofu boxes.
        text = cls._INVISIBLE_RE.sub("", text)

        # Collapse the double spaces left behind by the stripping.
        text = re.sub(r"  +", " ", text)

        # Hand the protected spans back as literal text.
        for key, value in placeholders.items():
            text = text.replace(key, value)

        return text

    def _resolve_thread_id(
        self,
        reply_to: Optional[str],
        metadata: Optional[Dict[str, Any]],
        chat_id: Optional[str] = None,
    ) -> Optional[str]:
        """Resolve the Google Chat thread resource name a reply should go under.

        Priority order:
          1. ``metadata['thread_id']`` -- populated by the gateway's session
             plumbing from ``SessionSource.thread_id`` (the inbound
             ``thread.name``). Canonical path for groups.
          2. ``metadata['thread_name']`` / ``metadata['thread_ts']`` -- Slack
             precedent aliases that the broader codebase sometimes passes.
          3. ``reply_to`` if it already looks like a thread resource name
             (``spaces/X/threads/Y``). Message names ``spaces/X/messages/Y``
             cannot be converted to threads without an extra API call.
          4. ``self._last_inbound_thread[chat_id]`` -- Google Chat DMs spawn
             a new thread per top-level user message, and the adapter
             intentionally drops thread_id from the source so the session
             key stays stable. Without this fallback, DM replies would
             land at top-level (a fresh thread separate from the user's),
             visually disconnected from the user's question.
        Returns:
            The ``spaces/X/threads/Y`` resource name to reply under, or
            ``None`` to post at top level.
        """
        if metadata:
            for key in ("thread_id", "thread_name", "thread_ts"):
                value = metadata.get(key)
                if value:
                    return str(value)
        if reply_to and "/threads/" in reply_to and "/messages/" not in reply_to:
            return reply_to
        if chat_id:
            cached = self._last_inbound_thread.get(chat_id)
            if cached:
                return cached
        return None

    def _new_authed_http(self) -> Any:
        """Return a fresh ``AuthorizedHttp`` instance.

        The googleapiclient discovery client is not thread-safe: httplib2
        shares SSL state between calls, so passing the client's own ``http``
        into concurrent ``execute()`` calls corrupts the connection layer.
        Supplying a brand-new ``http=`` per call avoids those record-layer
        failures when calls run inside ``asyncio.to_thread`` workers. Cheap
        -- it performs no network I/O.
        """
        return AuthorizedHttp(self._credentials, http=httplib2.Http(timeout=30))

    async def _call_with_retry(
        self,
        sync_fn: Callable[[], Any],
        *,
        op_name: str = "chat-api-call",
    ) -> Any:
        """Run ``sync_fn`` in a worker thread with bounded retry and jittered backoff.

        Wraps a synchronous Chat API call (typically a ``.execute()``) so
        transient 429 / 5xx / timeout failures do not drop a user-visible
        message. Permanent failures -- authentication problems, client
        errors, validation -- re-raise on the first attempt; the
        classification rules live in `_is_retryable_error`. Cancellation
        propagates immediately, with no further retries after a
        ``CancelledError``.

        Args:
            sync_fn: Zero-argument callable performing the blocking API call.
            op_name: Short label identifying the operation in retry log lines.

        Returns:
            Whatever ``sync_fn`` returns on the first successful attempt.

        Raises:
            asyncio.CancelledError: Re-raised immediately, never retried.
            Exception: Re-raised when the failure is not retryable or the
                retry budget is exhausted.
        """
        delay = _RETRY_BASE_DELAY
        last_exc: Optional[BaseException] = None
        for attempt in range(1, _RETRY_MAX_ATTEMPTS + 1):
            try:
                return await asyncio.to_thread(sync_fn)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                last_exc = exc
                retryable = _is_retryable_error(exc)
                if not retryable or attempt >= _RETRY_MAX_ATTEMPTS:
                    raise
                jitter = delay * _RETRY_JITTER * random.random()
                wait = min(delay + jitter, _RETRY_MAX_DELAY + _RETRY_JITTER)
                logger.warning(
                    "[GoogleChat] %s attempt %d/%d failed (%s); retrying in %.2fs",
                    op_name,
                    attempt,
                    _RETRY_MAX_ATTEMPTS,
                    _redact_sensitive(str(exc)),
                    wait,
                )
                try:
                    await asyncio.sleep(wait)
                except asyncio.CancelledError:
                    raise
                delay = min(delay * 2, _RETRY_MAX_DELAY)
        # Defensive -- the loop above always either returns or re-raises.
        if last_exc is not None:
            raise last_exc
        raise RuntimeError(f"{op_name}: retry loop exited without result")

    async def _create_message(self, chat_id: str, body: Dict[str, Any]) -> SendResult:
        """Create a message via ``POST spaces/{space}/messages``.

        Whenever ``body`` carries a ``thread.name`` we must also pass
        ``messageReplyOption=REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD``.
        Without that flag Google Chat silently ignores ``thread.name`` and
        starts a brand-new thread anyway. The default option is documented
        as "Starts a new thread. Using this option ignores any thread ID or
        threadKey that's included."

        See
        https://developers.google.com/workspace/chat/api/reference/rest/v1/spaces.messages/create

        Args:
            chat_id: The destination space resource name.
            body: The message body to submit, optionally including
                ``thread``.

        Returns:
            A successful ``SendResult`` whose ``message_id`` is the new
            message's canonical resource name.
        """
        kwargs: Dict[str, Any] = {"parent": chat_id, "body": body}
        thread_meta = body.get("thread") or {}
        if thread_meta.get("name"):
            # FALLBACK_TO_NEW_THREAD: attempt the requested thread first
            # and, if Chat cannot route there (for example the thread no
            # longer exists), create a new one instead of failing. Safer
            # than REPLY_MESSAGE_OR_FAIL for a chat bot, where a stale
            # thread name is unlikely but possible.
            kwargs["messageReplyOption"] = "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"

        def _do_create() -> Dict[str, Any]:
            """Synchronous ``spaces.messages.create`` for the worker thread.

            Executes under `_call_with_retry`, so a transient 429 or 5xx
            is retried with jittered backoff before the message is
            dropped. The returned ``thread.name`` is what the caller feeds
            into the thread-count store (see the block after this call).
            """
            return self._chat_api.spaces().messages().create(**kwargs).execute(http=self._new_authed_http())

        resp = await self._call_with_retry(_do_create, op_name="messages.create")
        # Record the outbound destination thread in the persistent count
        # store, so a later user "Reply in thread" on the bot's message
        # resolves as an already-known thread (prev_count >= 1 -> side
        # thread). Without this, a thread that the bot itself created
        # looks brand new the first time the user engages it, and the
        # heuristic wrongly classifies that engagement as main flow --
        # the bot then replies at top level instead of inside the thread.
        resp_thread = (resp.get("thread") or {}).get("name") or ""
        if chat_id and resp_thread:
            try:
                self._thread_count_store.incr(chat_id, resp_thread)
            except Exception:
                logger.debug(
                    "[GoogleChat] outbound thread-count incr failed",
                    exc_info=True,
                )
        return SendResult(success=True, message_id=resp.get("name"))

    async def send_typing(self, chat_id: str, metadata: Any = None) -> None:
        """Post a visible "Encre is thinking" marker message.

        Deliberately not ephemeral: outside slash-command responses Google
        Chat has no ephemeral text message. ``send()`` patches this marker
        in place with the real response, so no deletion tombstone appears.
        The card is eventually rewritten by either ``send()`` on success or
        ``on_processing_complete`` on failure or cancellation.

        Important -- the typing card must land in the user's thread.
        ``messages.patch`` cannot change a message's ``thread`` because it is
        immutable on update. Creating the card at top level while the user
        is replying inside thread T would make ``send()`` patch the
        top-level card, stranding the bot's entire reply outside the
        user's thread. The thread is therefore resolved exactly the way
        ``send()`` resolves it.

        Important -- cancellation safety. The base class invokes this method
        through ``asyncio.wait_for(send_typing, timeout=1.5)``. If the create
        call runs past 1.5s, ``wait_for`` cancels ``send_typing`` mid-flight,
        yet the underlying ``asyncio.to_thread`` keeps going and creates a
        card that we could not record (the storage line never ran). The next
        ``_keep_typing`` tick would then see an empty slot and create a second
        card, leaving one orphan marker in the chat forever plus one card
        that gets patched into the reply.

        The fix is to reserve the slot with an in-flight ``Event``, create
        the card in a background task, and shield it from the awaiter.
        Cancelling this coroutine no longer cancels the create: the task
        always runs to completion and the message id lands in the slot.
        """
        # Bail out if this chat already has a card: a real message id, the
        # consumed sentinel, or an in-flight create.
        if chat_id in self._typing_messages:
            return
        if chat_id in self._typing_card_inflight:
            # Another create is already running for this chat. Wait for it so
            # the contract "if called, the card is up when we return" holds.
            # The wait is bounded -- if the background task hangs,
            # _keep_typing will retry on a later tick.
            try:
                await asyncio.wait_for(
                    self._typing_card_inflight[chat_id].wait(),
                    timeout=5.0,
                )
            except (asyncio.TimeoutError, KeyError):
                pass
            return

        thread_id = self._resolve_thread_id(
            reply_to=None,
            metadata=metadata,
            chat_id=chat_id,
        )
        body: Dict[str, Any] = {"text": getattr(self.config, "typing_status_text", None) or "Encre is thinking…"}
        if thread_id:
            body["thread"] = {"name": thread_id}

        completed = asyncio.Event()
        self._typing_card_inflight[chat_id] = completed

        async def _create_and_record() -> None:
            """Create the typing card and claim this chat's typing slot.

            Runs as a detached task shielded from the awaiter's cancellation,
            so the card still comes into existence when the base class's
            1.5s ``wait_for`` gives up on us. The claim is conditional: if
            ``send()`` populated the slot in the meantime, our card has
            nothing left to patch, so it is recorded as an orphan for
            ``on_processing_complete`` to retire rather than leaking a
            permanent "Encre is thinking" message.

            The in-flight ``Event`` is always cleared and set in ``finally``
            so a create that raises still releases any waiter and cannot
            wedge the chat's typing path.
            """
            try:
                result = await self._create_message(chat_id, body)
                if result.success and result.message_id:
                    # Overwrite the slot only if nobody else has claimed it
                    # meanwhile, for example ``send()`` racing ahead of us.
                    if chat_id not in self._typing_messages:
                        self._typing_messages[chat_id] = result.message_id
                    else:
                        # The slot was taken first, either because send()
                        # patched something or another create finished ahead
                        # of us. Our card is now an orphan -- but a known one,
                        # so end-of-turn cleanup can still retire it.
                        self._orphan_typing_messages.setdefault(chat_id, []).append(result.message_id)
            except Exception:
                logger.debug(
                    "[GoogleChat] send_typing background create failed",
                    exc_info=True,
                )
            finally:
                self._typing_card_inflight.pop(chat_id, None)
                completed.set()

        task = asyncio.create_task(_create_and_record())
        # Shield the task from our awaiter's cancellation. If the base
        # class's wait_for times out, this coroutine is cancelled while the
        # task keeps running, so the message id still reaches the slot even
        # when the API call is slow.
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            # The shielded task carries on. Re-raise so the caller's
            # cancellation semantics are preserved.
            raise

    async def stop_typing(self, chat_id: str) -> None:
        """Stop the typing indicator -- deliberately a no-op for a live card.

        Google Chat has no separate typing-indicator API. The
        "Encre is thinking" marker is a real message that ``send()`` patches
        in place with the agent's reply. Deleting the marker would leave a
        "Message deleted by its author" tombstone, which is pure visual noise.

        The gateway and the base adapter call ``stop_typing`` at several
        points during a turn -- typically BEFORE ``send()`` runs. Actually
        deleting the slot would leave ``send()`` with nothing to patch,
        forcing it to create a fresh message and orphan the original card as
        a tombstone. To work around that without changing any upstream
        contract, ``stop_typing`` here intentionally does nothing while the
        slot holds a real message name, so the card stays available for
        ``send()`` to patch.

        The three cases handled:

          * Slot empty -- nothing to do.
          * Slot holds the sentinel -- ``send()`` already patched the card;
            pop the sentinel so the next turn starts clean.
          * Slot holds a real message name -- leave it for ``send()`` to
            consume. No-op.

        Cards stranded by an error or cancellation path, where ``send()``
        never runs at all, are reaped by ``on_processing_complete``; see that
        hook for the patch-to-final-state cleanup.
        """
        current = self._typing_messages.get(chat_id)
        if not current:
            return
        if current == _TYPING_CONSUMED_SENTINEL:
            self._typing_messages.pop(chat_id, None)
            return
        # Real message name -- leave it for send() to patch. Deliberate no-op.
        return

    async def on_processing_complete(self, event: MessageEvent, outcome: ProcessingOutcome) -> None:
        """Reap the typing card(s) once the message-handling cycle finishes.

        On success ``send()`` set the sentinel after patching, so simply pop
        it and exit.

        On failure or cancellation ``send()`` may never have run, leaving a
        real message name in the slot. Patch that card to a final label
        (``"(interrupted)"``) rather than deleting it, to avoid the tombstone
        that ``messages.delete`` would leave behind. If ``send()`` did run --
        for example the base class's error-send branch already patched the
        card -- the slot holds the sentinel, and the same pop-and-exit path
        applies.

        Orphan cards: when a background ``send_typing`` task creates a card
        AFTER ``send()`` already claimed the slot (the race window where the
        API call outlasts ``_keep_typing``'s ``wait_for`` timeout), the orphan
        id is stashed in ``self._orphan_typing_messages``. Each orphan is
        patched to an empty-looking marker so the user is not left staring at
        a "Encre is thinking" card that will never change.

        Args:
            event: The inbound event whose turn just ended.
            outcome: How the turn finished; ``CANCELLED`` picks the
                "(interrupted)" label, everything else "(no reply)".
        """
        if event.source is None:
            return
        chat_id = event.source.chat_id
        try:
            current = self._typing_messages.pop(chat_id, None)
            if current and current != _TYPING_CONSUMED_SENTINEL:
                # A real message name is still in the slot, meaning send()
                # never ran. Patch a benign final state instead of deleting
                # so no tombstone appears.
                label = "(interrupted)" if outcome == ProcessingOutcome.CANCELLED else "(no reply)"
                try:
                    await self._patch_message(current, {"text": label})
                except Exception:
                    logger.debug(
                        "[GoogleChat] on_processing_complete patch fallback failed",
                        exc_info=True,
                    )
            # Reap orphaned typing cards -- background creates that lost the race
            # with send(). Patch each to a single ideographic character
            # so it retires quietly: the user already saw the real reply in
            # another card, so this one is just visual noise to clear away.
            orphans = self._orphan_typing_messages.pop(chat_id, [])
            for orphan_id in orphans:
                try:
                    await self._patch_message(orphan_id, {"text": "路"})
                except Exception:
                    logger.debug(
                        "[GoogleChat] orphan typing-card patch failed: %s",
                        orphan_id,
                        exc_info=True,
                    )
        except Exception:
            logger.debug("[GoogleChat] cleanup in on_processing_complete failed", exc_info=True)

    # ------------------------------------------------------------------
    # Attachment send paths
    # ------------------------------------------------------------------
    async def _consume_typing_card_with_text(self, chat_id: str, text: str) -> Optional[SendResult]:
        """Patch the tracked typing card with *text*, avoiding a tombstone.

        Returns ``None`` when there is no real typing card to patch, in which
        case the caller should create a fresh message. Otherwise returns the
        patch result. Transient ``HttpError``s propagate so the caller can
        decide whether to fall back to ``_create_message``.

        The sentinel is left in place when present: an earlier ``send()``
        already consumed the typing card, and the sentinel must stay in the
        slot so the base class's ``_keep_typing`` loop does not post a new
        "Encre is thinking" card during any subsequent attachment send, which
        would later be reaped as "(no reply)".

        Args:
            chat_id: The space resource name whose typing slot is consulted.
            text: The replacement text to patch into the card.

        Returns:
            The patch's ``SendResult``, or ``None`` when no card is tracked.
        """
        current = self._typing_messages.get(chat_id)
        if not current or current == _TYPING_CONSUMED_SENTINEL:
            return None
        # Real msg_id -- pop and patch.
        self._typing_messages.pop(chat_id, None)
        try:
            result = await self._patch_message(current, {"text": text})
            self._typing_messages[chat_id] = _TYPING_CONSUMED_SENTINEL
            return result
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            if status == 404:
                # Card is gone -- signal the caller to create a new message instead.
                return None
            raise

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an inline image by URL -- no file upload involved.

        When a typing card is tracked for this chat it is patched in place
        with the image text (caption plus URL), the same anti-tombstone
        pattern ``send()`` uses; otherwise a fresh message is created.

        Args:
            chat_id: Target space resource name.
            image_url: Public URL rendered as the image in the message.
            caption: Optional text placed above the URL.
            reply_to: Optional message id to thread under.
            metadata: Optional mapping; ``thread_id`` is honoured.

        Returns:
            The ``SendResult`` of the patch or the created message.
        """
        thread_id = self._resolve_thread_id(reply_to, metadata, chat_id=chat_id)
        text_parts: List[str] = []
        if caption:
            text_parts.append(caption)
        text_parts.append(image_url)
        text = "\n".join(text_parts)

        try:
            patched = await self._consume_typing_card_with_text(chat_id, text)
            if patched is not None:
                return patched
            body: Dict[str, Any] = {"text": text}
            if thread_id:
                body["thread"] = {"name": thread_id}
            return await self._create_message(chat_id, body)
        except HttpError as exc:
            return SendResult(success=False, error=_redact_sensitive(str(exc)))

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs: Any,
    ) -> SendResult:
        """Send a local image file as a native Chat attachment.

        A thin signature shim over `_send_file` that supplies the image MIME
        hint and resolves the reply thread from ``kwargs['metadata']``. It is
        kept distinct from `send_document` so the gateway's media-type-aware
        dispatch can route images, documents, audio, and video through
        separate entrypoints even though all of them share one upload path.

        Args:
            chat_id: Target space resource name.
            image_path: Local path of the image to upload.
            caption: Optional text accompanying the image.
            reply_to: Optional message id to thread under.
            **kwargs: Forwarded mapping; ``metadata['thread_id']`` is honoured.

        Returns:
            The upload's ``SendResult``.
        """
        return await self._send_file(
            chat_id,
            image_path,
            caption,
            mime_hint="image/*",
            thread_id=self._resolve_thread_id(reply_to, kwargs.get("metadata"), chat_id=chat_id),
        )

    async def send_document(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs: Any,
    ) -> SendResult:
        """Send a local document as a native Chat attachment.

        Unlike the media variants there is no MIME hint: Chat derives the
        type from the filename extension, so ``override_filename`` (fed from
        *file_name*) is what actually controls how the attachment renders in
        the recipient's client.

        Args:
            chat_id: Target space resource name.
            file_path: Local path of the document to upload.
            caption: Optional text accompanying the document.
            file_name: Optional display filename, which also fixes the
                rendered MIME type.
            reply_to: Optional message id to thread under.
            **kwargs: Forwarded mapping; ``metadata['thread_id']`` is honoured.

        Returns:
            The upload's ``SendResult``.
        """
        return await self._send_file(
            chat_id,
            file_path,
            caption,
            mime_hint=None,
            thread_id=self._resolve_thread_id(reply_to, kwargs.get("metadata"), chat_id=chat_id),
            override_filename=file_name,
        )

    async def send_voice(
        self,
        chat_id: str,
        audio_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs: Any,
    ) -> SendResult:
        """Send a local audio file as a native Chat attachment.

        Pins ``audio/ogg`` because Chat's inline voice player only decodes
        OGG Vorbis; the gateway's voice pipeline is expected to have
        converted to that container before calling here.

        Args:
            chat_id: Target space resource name.
            audio_path: Local path of the audio file to upload.
            caption: Optional text accompanying the audio.
            reply_to: Optional message id to thread under.
            **kwargs: Forwarded mapping; ``metadata['thread_id']`` is honoured.

        Returns:
            The upload's ``SendResult``.
        """
        return await self._send_file(
            chat_id,
            audio_path,
            caption,
            mime_hint="audio/ogg",
            thread_id=self._resolve_thread_id(reply_to, kwargs.get("metadata"), chat_id=chat_id),
        )

    async def send_video(
        self,
        chat_id: str,
        video_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs: Any,
    ) -> SendResult:
        """Send a local video file as a native Chat attachment.

        Pins ``video/mp4`` for the same reason `send_voice` pins OGG: Chat
        only previews H.264-in-MP4 inline, so a mismatched container renders
        as a bare download link rather than a playable clip.

        Args:
            chat_id: Target space resource name.
            video_path: Local path of the video file to upload.
            caption: Optional text accompanying the video.
            reply_to: Optional message id to thread under.
            **kwargs: Forwarded mapping; ``metadata['thread_id']`` is honoured.

        Returns:
            The upload's ``SendResult``.
        """
        return await self._send_file(
            chat_id,
            video_path,
            caption,
            mime_hint="video/mp4",
            thread_id=self._resolve_thread_id(reply_to, kwargs.get("metadata"), chat_id=chat_id),
        )

    async def send_animation(
        self,
        chat_id: str,
        animation_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a URL-based animation; Google Chat has no native animation type.

        Falls back to `send_image`, since an animated GIF delivered as an
        inline image URL is the closest Chat supports.

        Args:
            chat_id: Target space resource name.
            animation_url: Public URL of the animated image.
            caption: Optional text placed above the URL.
            reply_to: Optional message id to thread under.
            metadata: Optional mapping; ``thread_id`` is honoured.

        Returns:
            The ``SendResult`` produced by the image send path.
        """
        return await self.send_image(
            chat_id,
            animation_url,
            caption=caption,
            reply_to=reply_to,
            metadata=metadata,
        )

    # ------------------------------------------------------------------
    # Native attachment delivery via user OAuth
    #
    # Google Chat's media.upload endpoint rejects service-account
    # authentication outright ("This method doesn't support app
    # authentication with a service account"), so the bot cannot upload
    # files on its own identity. Instead each user grants the bot the
    # chat.messages.create scope ONCE through an in-chat OAuth consent flow
    # (``/setup-files``); the resulting refresh token lets the bot call
    # media.upload on the user's behalf, which is what produces a native
    # Chat attachment (file widget, inline preview, click-to-download).
    #
    # See https://developers.google.com/chat/api/guides/auth/users for the
    # upstream limitation that makes user OAuth necessary, and the
    # ``oauth.py`` helper module of this plugin for the script and library
    # functions this path is built on.
    # ------------------------------------------------------------------
    @staticmethod
    def _is_app_auth_attachment_error(exc: HttpError) -> bool:
        """Detect Google Chat's media.upload rejection of bot authentication.

        Matches the canonical "doesn't support app authentication" wording,
        plus the ``ACCESS_TOKEN_SCOPE_INSUFFICIENT`` code that some older
        clients still return for the same condition.

        The check exists to catch a misroute -- calling ``media.upload``
        through the service-account-authenticated Chat API client instead of
        the user-authenticated one. With correct routing it never fires inside
        this adapter; it is retained as a defensive probe.

        Args:
            exc: The ``HttpError`` raised by the failed upload.

        Returns:
            ``True`` when the error text identifies a bot-auth rejection.
        """
        text = str(exc) or ""
        return "doesn't support app authentication" in text or "ACCESS_TOKEN_SCOPE_INSUFFICIENT" in text

    _LEGACY_USER_IDENTITY = "__legacy__"

    async def _load_per_user_chat_api(self, email: str) -> Optional[Any]:
        """Return a user-authenticated Chat client for *email*, building and caching one on a miss.

        Checks ``self._user_chat_api_by_email`` first. On a miss it loads
        that user's token from disk, refreshes it when needed, builds an API
        client, and caches both. A refresh failure evicts the slot so the
        next request goes back through the disk path -- and, if the user has
        revoked, ends up at the text-notice fallback.

        Args:
            email: Normalised sender email identifying the token to use.

        Returns:
            A user-authenticated Chat service client, or ``None`` when this
            user has no usable token.
        """
        from .oauth import (
            load_user_credentials as _load,
            build_user_chat_service as _build,
            refresh_or_none as _refresh,
        )

        cached_api = self._user_chat_api_by_email.get(email)
        cached_creds = self._user_creds_by_email.get(email)
        if cached_api is not None and cached_creds is not None:
            try:
                refreshed = await asyncio.to_thread(_refresh, cached_creds, email)
            except Exception:
                logger.debug(
                    "[GoogleChat] cached per-user refresh raised",
                    exc_info=True,
                )
                refreshed = None
            if refreshed is None:
                self._user_chat_api_by_email.pop(email, None)
                self._user_creds_by_email.pop(email, None)
                return None
            self._user_creds_by_email[email] = refreshed
            return cached_api

        try:
            creds = await asyncio.to_thread(_load, email)
            if creds is None:
                return None
            api = await asyncio.to_thread(lambda: _build(creds))
        except Exception:
            logger.debug(
                "[GoogleChat] per-user creds load/build failed for %s",
                email,
                exc_info=True,
            )
            return None

        self._user_creds_by_email[email] = creds
        self._user_chat_api_by_email[email] = api
        return api

    async def _acquire_user_chat_api(self, sender_email: Optional[str]) -> Tuple[Optional[Any], Optional[str]]:
        """Pick the user-authenticated Chat client for an outbound attachment.

        Lookup order:

          1. The per-user token of ``sender_email`` -- the asker's own
             identity.
          2. The single-user fallback (``self._user_chat_api``) for installs
             that authorized before per-user tokens existed.
          3. Nothing at all -- the caller then posts the setup-instructions
             text notice instead.

        Args:
            sender_email: Normalised email of the user who triggered the
                attachment request, or ``None``.

        Returns:
            ``(client, identity_label)`` where ``identity_label`` is the
            sender email, or the ``__legacy__`` sentinel when the single-user
            fallback was used. `_invalidate_user_creds` consumes that label
            to evict the correct slot on an auth failure; both parts are
            ``None`` when no client is available.
        """
        if sender_email:
            api = await self._load_per_user_chat_api(sender_email)
            if api is not None:
                return api, sender_email

        if self._user_chat_api is not None:
            try:
                from .oauth import (
                    refresh_or_none as _refresh,
                )

                refreshed = await asyncio.to_thread(
                    _refresh,
                    self._user_credentials,
                    None,
                )
            except Exception:
                logger.debug(
                    "[GoogleChat] legacy creds refresh raised",
                    exc_info=True,
                )
                refreshed = None
            if refreshed is None:
                logger.warning("[GoogleChat] legacy user-OAuth refresh returned None —evicting fallback creds")
                self._user_credentials = None
                self._user_chat_api = None
                return None, None
            self._user_credentials = refreshed
            return self._user_chat_api, self._LEGACY_USER_IDENTITY

        return None, None

    def _invalidate_user_creds(self, identity: Optional[str]) -> None:
        """Discard the credentials for *identity* after an authentication failure.

        The label arrives from ``_acquire_user_chat_api``: either the sender
        email (a per-user slot) or ``__legacy__`` (the shared fallback slot).
        Passing ``None`` is a no-op.

        Args:
            identity: The identity label whose credentials to evict.
        """
        if not identity:
            return
        if identity == self._LEGACY_USER_IDENTITY:
            self._user_credentials = None
            self._user_chat_api = None
            return
        self._user_creds_by_email.pop(identity, None)
        self._user_chat_api_by_email.pop(identity, None)

    async def _send_file(
        self,
        chat_id: str,
        path: str,
        caption: Optional[str],
        mime_hint: Optional[str],
        thread_id: Optional[str] = None,
        override_filename: Optional[str] = None,
    ) -> SendResult:
        """Deliver a local file as a native Chat attachment via user-OAuth ``media.upload``.

        Two wire calls: ``media.upload``, then ``spaces.messages.create``
        carrying the ``attachmentDataRef`` that upload returned. Both must go
        through a user-authenticated Chat API client -- the
        service-account client is rejected by ``media.upload`` no matter
        which scopes it holds.

        Per-user routing: the bot looks up the most recent inbound sender for
        this ``chat_id`` and uses that user's stored OAuth token, so the
        upload happens as the person who asked for the file. When that user
        has no token it falls back to the shared single-user token if one
        exists, and to a setup-instructions text notice when neither is
        available.

        Google Chat's ``messages.patch`` cannot add an attachment to an
        existing message, so the typing card cannot be turned into the file
        message. Instead the card is patched with the caption (or a single
        space when there is none) so it retires without a tombstone, and
        the attachment is then posted as its own message.

        Args:
            chat_id: Target space resource name.
            path: Local path of the file to upload.
            caption: Optional text posted alongside the attachment.
            mime_hint: MIME type to advertise, or ``None`` to use
                ``application/octet-stream``.
            thread_id: Thread resource name to post into, if any.
            override_filename: Display filename, which also fixes the
                rendered type; defaults to the basename of *path*.

        Returns:
            A ``SendResult`` describing whether the attachment was posted.
        """
        if not os.path.exists(path):
            return SendResult(success=False, error=f"file not found: {path}")

        filename = override_filename or os.path.basename(path) or "upload.bin"
        mime = mime_hint or "application/octet-stream"

        sender_email = self._last_sender_by_chat.get(chat_id)
        chat_api, identity = await self._acquire_user_chat_api(sender_email)

        # Without a user OAuth token a native upload is impossible, so post
        # explicit setup instructions into the chat instead of failing
        # silently.
        if chat_api is None:
            return await self._post_attachment_fallback(
                chat_id=chat_id,
                path=path,
                filename=filename,
                caption=caption,
                thread_id=thread_id,
            )

        # Patch the typing card with the caption (or a single space) first,
        # so it retires without a tombstone before the attachment message is
        # posted.
        try:
            await self._consume_typing_card_with_text(chat_id, caption or " ")
        except Exception:
            logger.debug(
                "[GoogleChat] _send_file pre-patch typing-card failed",
                exc_info=True,
            )

        def _upload() -> Dict[str, Any]:
            """Upload the file through user-authenticated ``chat.media.upload``.

            Two constraints dictate this exact shape: ``media.upload``
            rejects service-account authentication outright, so *chat_api*
            must be the user-authenticated client, and ``resumable=False``
            is required because the follow-on ``messages.create`` needs the
            ``attachmentDataRef`` synchronously -- a resumable session would
            hand back a session URI instead.

            Returns:
                The upload response, whose ``attachmentDataRef`` the caller
                embeds in the accompanying ``messages.create``.
            """
            media = MediaFileUpload(path, mimetype=mime, resumable=False)
            return (
                chat_api.media()
                .upload(
                    parent=chat_id,
                    body={"filename": filename},
                    media_body=media,
                )
                .execute()
            )

        try:
            upload_resp = await asyncio.to_thread(_upload)
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            if status in {401, 403}:
                logger.warning(
                    "[GoogleChat] media.upload auth failure for identity=%s "
                    "(token revoked or scope missing) —falling back to "
                    "text notice. Status=%s",
                    identity,
                    status,
                )
                self._invalidate_user_creds(identity)
                return await self._post_attachment_fallback(
                    chat_id=chat_id,
                    path=path,
                    filename=filename,
                    caption=caption,
                    thread_id=thread_id,
                )
            return SendResult(success=False, error=_redact_sensitive(str(exc)))

        attachment_ref = upload_resp.get("attachmentDataRef")
        if not attachment_ref:
            return SendResult(
                success=False,
                error="upload returned no attachmentDataRef",
            )

        body: Dict[str, Any] = {
            "attachment": [{"attachmentDataRef": attachment_ref}],
        }
        if caption:
            body["text"] = caption
        if thread_id:
            body["thread"] = {"name": thread_id}

        # The messages.create that references the attachment must also use user
        # auth: the attachmentDataRef is bound to the uploading principal.
        # messageReplyOption is likewise required for the body's
        # thread.name to be honoured -- the same quirk documented on
        # _create_message.
        create_kwargs: Dict[str, Any] = {"parent": chat_id, "body": body}
        if thread_id:
            create_kwargs["messageReplyOption"] = "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"

        def _create_with_attachment() -> Dict[str, Any]:
            """Post the attachment message as the same user who uploaded it.

            ``attachmentDataRef`` is bound to the uploading principal, so
            this call must also use the user-authenticated client -- the
            service-account client would be refused even though it could
            otherwise post to the space. Thread targeting needs the same
            ``messageReplyOption`` workaround as `_create_message`.

            Returns:
                The ``messages.create`` response carrying the new message's
                canonical resource name.
            """
            return chat_api.spaces().messages().create(**create_kwargs).execute()

        try:
            resp = await asyncio.to_thread(_create_with_attachment)
            # Record the outbound destination thread. The rationale is the same as
            # the equivalent block in _create_message and applies just as
            # strongly to this user-OAuth attachment path.
            resp_thread = (resp.get("thread") or {}).get("name") or ""
            if chat_id and resp_thread:
                try:
                    self._thread_count_store.incr(chat_id, resp_thread)
                except Exception:
                    logger.debug(
                        "[GoogleChat] outbound thread-count incr failed",
                        exc_info=True,
                    )
            return SendResult(
                success=True,
                message_id=resp.get("name"),
            )
        except HttpError as exc:
            return SendResult(success=False, error=_redact_sensitive(str(exc)))

    async def _post_attachment_fallback(
        self,
        chat_id: str,
        path: str,
        filename: str,
        caption: Optional[str],
        thread_id: Optional[str],
    ) -> SendResult:
        """Post a text notice in place of a native attachment when one cannot be sent.

        Explains to the user that file delivery needs a one-time consent flow
        (``/setup-files``) and reports the file's path on this host so the
        file is not lost. Always returns ``success=False`` so callers can tell
        that the attachment itself did not land.

        Args:
            chat_id: Target space resource name.
            path: Local path of the file that could not be attached.
            filename: Display name of that file, shown in the notice.
            caption: Any caption to preserve above the notice.
            thread_id: Thread resource name to post into, if any.

        Returns:
            A failed ``SendResult`` naming the missing user OAuth consent.
        """
        lines = []
        if caption:
            lines.append(caption)
        lines.extend(
            [
                f"⚠️ No he podido adjuntar **{filename}**.",
                "Google Chat s贸lo permite adjuntar archivos cuando el bot tiene "
                "permiso expl铆cito tuyo (OAuth de usuario). Es un consentimiento "
                "煤nico que se hace desde este chat.",
                "**Para activarlo:** env铆a `/setup-files` y sigue las instrucciones.",
                f"Mientras tanto el archivo est谩 en el host: `{path}`",
            ]
        )
        body: Dict[str, Any] = {"text": "\n".join(lines)}
        if thread_id:
            body["thread"] = {"name": thread_id}
        try:
            await self._create_message(chat_id, body)
        except Exception:
            logger.debug(
                "[GoogleChat] attachment fallback notice send failed",
                exc_info=True,
            )
        return SendResult(
            success=False,
            error="google_chat: native attachment requires user OAuth —run /setup-files in chat",
        )

    # ------------------------------------------------------------------
    # Metadata
    # ------------------------------------------------------------------
    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Look up a space's display name and conversation type.

        Args:
            chat_id: The space resource name to query.

        Returns:
            A dict with ``name``, ``type`` (``"dm"`` or ``"group"``) and
            ``chat_id``. On any lookup failure a conservative
            ``{"name": chat_id, "type": "group", "chat_id": chat_id}``
            placeholder is returned so the caller never crashes.
        """
        try:
            info = await asyncio.to_thread(lambda: self._chat_api.spaces().get(name=chat_id).execute(http=self._new_authed_http()))
        except HttpError as exc:
            logger.debug("[GoogleChat] get_chat_info failed: %s", _redact_sensitive(str(exc)))
            return {"name": chat_id, "type": "group", "chat_id": chat_id}
        space_type = (info.get("spaceType") or info.get("type") or "").upper()
        display = info.get("displayName") or chat_id
        return {
            "name": display,
            "type": "dm" if space_type in {"DIRECT_MESSAGE", "DM"} else "group",
            "chat_id": chat_id,
        }


# ---------------------------------------------------------------------------
# Plugin entry point
# ---------------------------------------------------------------------------


def _validate_config(config: PlatformConfig) -> bool:
    """Return whether *config* describes a usable Google Chat inbound transport.

        Exactly one transport must be configured: an HTTP callback URL, or a
        Pub/Sub pair of project id plus subscription name.

        Args:
            config: The platform config being probed; the relevant keys live
                under ``config.extra``.

        Returns:
            ``True`` when either transport is fully specified.
        """
    extra = getattr(config, "extra", {}) or {}
    return bool(extra.get("http_events_url") or (extra.get("project_id") and extra.get("subscription_name")))


def _check_for_registry() -> bool:
    """Registry ``check_fn``: dependencies installed AND transport configured.

        Stricter than ``check_google_chat_requirements``, which only probes
        the optional dependencies. The registry pass at
        ``gateway/config.py:_apply_env_overrides`` appends the platform to
        ``cfg.platforms`` whenever this returns ``True``, so the env-var gate
        here is what stops an unconfigured user from accidentally finding
        ``google_chat`` enabled -- it requires either an HTTP callback URL or
        both Pub/Sub identifiers to be present.

        Returns:
            ``True`` when the dependencies are available and at least one
            inbound transport is configured via environment.
        """
    if not check_google_chat_requirements():
        return False
    project = os.getenv("GOOGLE_CHAT_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT")
    subscription = os.getenv("GOOGLE_CHAT_SUBSCRIPTION_NAME") or os.getenv("GOOGLE_CHAT_SUBSCRIPTION")
    http_events_url = os.getenv("GOOGLE_CHAT_HTTP_EVENTS_URL")
    return bool(http_events_url or (project and subscription))


def _is_connected(config: PlatformConfig) -> bool:
    """Report whether this platform is currently connected.

    Polled by ``GatewayConfig.get_connected_platforms()``.

    Args:
        config: The platform config being polled.

    Returns:
        ``True`` when the platform is enabled and its inbound transport is
        configured.
    """
    return bool(getattr(config, "enabled", False)) and _validate_config(config)


def _env_enablement() -> Optional[Dict[str, Any]]:
    """Seed ``PlatformConfig.extra`` from environment variables.

    Runs during ``_apply_env_overrides``, which happens before any adapter
    object exists, so ``gateway status`` and ``get_connected_platforms()``
    can reflect env-only configuration without instantiating a Pub/Sub
    client.

    Returns ``None`` when neither an HTTP callback URL nor both Pub/Sub
    identifiers are set; the caller then skips auto-enabling the platform.

    The ``home_channel`` key is a special case: the core hook converts it
    into a real ``HomeChannel`` dataclass on the ``PlatformConfig`` rather
    than merging it into ``extra``.

    Returns:
        The seed mapping of env-sourced keys, or ``None`` when no inbound
        transport is configured through the environment.
    """
    project = os.getenv("GOOGLE_CHAT_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT")
    subscription = os.getenv("GOOGLE_CHAT_SUBSCRIPTION_NAME") or os.getenv("GOOGLE_CHAT_SUBSCRIPTION")
    http_events_url = os.getenv("GOOGLE_CHAT_HTTP_EVENTS_URL")
    if not (http_events_url or (project and subscription)):
        return None
    seed: Dict[str, Any] = {}
    if project:
        seed["project_id"] = project
    if subscription:
        seed["subscription_name"] = subscription
    if http_events_url:
        seed["http_events_url"] = http_events_url
    http_events_audience = os.getenv("GOOGLE_CHAT_HTTP_EVENTS_AUDIENCE")
    if http_events_audience:
        seed["http_events_audience"] = http_events_audience
    http_events_sa_email = os.getenv("GOOGLE_CHAT_HTTP_EVENTS_SERVICE_ACCOUNT_EMAIL")
    if http_events_sa_email:
        seed["http_events_service_account_email"] = http_events_sa_email
    sa_json = os.getenv("GOOGLE_CHAT_SERVICE_ACCOUNT_JSON") or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    if sa_json:
        seed["service_account_json"] = sa_json
    home = os.getenv("GOOGLE_CHAT_HOME_CHANNEL")
    if home:
        seed["home_channel"] = {
            "chat_id": home,
            "name": os.getenv("GOOGLE_CHAT_HOME_CHANNEL_NAME", "Home"),
        }
    return seed


def interactive_setup() -> None:
    """Interactive Google Chat configuration wizard.

    Called by the ``encre setup`` flow, which uses these wizard hooks for
    platform packages rather than a static platform data block. The steps
    mirror those of the built-in platforms: print the GCP prerequisites,
    prompt for the environment variables, and persist them to
    ``<data dir>/.env`` so the next gateway start picks them up.
    """
    from encre.pluginapi.system import (
        print_info,
        print_success,
        print_warning,
        prompt,
        prompt_yes_no,
    )
    from encre.pluginapi.system import get_env_value, save_env_value

    existing_sub = get_env_value("GOOGLE_CHAT_SUBSCRIPTION_NAME")
    if existing_sub:
        print_info(f"Google Chat: already configured (subscription: {existing_sub})")
        if not prompt_yes_no("Reconfigure Google Chat?", False):
            return

    print_info("Google Chat needs a GCP project, a Pub/Sub topic + subscription,")
    print_info("and a Service Account with Pub/Sub Subscriber on the subscription.")
    print_info("Walkthrough:")
    print_info("  1. Create or select a GCP project; enable Google Chat API + Cloud Pub/Sub API.")
    print_info("  2. Create a Service Account (no project-level IAM role needed).")
    print_info("  3. Create a Pub/Sub topic (e.g. encre-chat-events) and a Pull subscription.")
    print_info("  4. On the TOPIC: add chat-api-push@system.gserviceaccount.com as Pub/Sub Publisher.")
    print_info("  5. On the SUBSCRIPTION: grant your Service Account Pub/Sub Subscriber.")
    print_info("  6. Download the Service Account JSON key.")
    print_info("  7. Google Chat API console →Configuration: connection = Cloud Pub/Sub,")
    print_info("     point at the topic, enable 1:1 + group, restrict visibility.")
    print_info("  8. Install the bot in a space (fires ADDED_TO_SPACE and resolves its user_id).")
    print_info("")
    print_info("Full guide: website/docs/user-guide/messaging/google_chat.md")
    print_info("")

    project = prompt(
        "GCP project ID (e.g. my-project)",
        default=get_env_value("GOOGLE_CHAT_PROJECT_ID") or "",
    )
    if not project:
        print_warning("Project ID is required —skipping Google Chat setup")
        return
    save_env_value("GOOGLE_CHAT_PROJECT_ID", project.strip())

    subscription = prompt(
        "Pub/Sub subscription (projects/<proj>/subscriptions/<sub>)",
        default=get_env_value("GOOGLE_CHAT_SUBSCRIPTION_NAME") or "",
    )
    if not subscription:
        print_warning("Subscription is required —skipping Google Chat setup")
        return
    save_env_value("GOOGLE_CHAT_SUBSCRIPTION_NAME", subscription.strip())

    sa_path = prompt(
        "Path to Service Account JSON (or inline JSON)",
        default=get_env_value("GOOGLE_CHAT_SERVICE_ACCOUNT_JSON") or "",
        password=True,
    )
    if sa_path:
        save_env_value("GOOGLE_CHAT_SERVICE_ACCOUNT_JSON", sa_path.strip())

    if prompt_yes_no("Restrict access to specific users? (recommended)", True):
        allowed = prompt(
            "Allowed user emails (comma-separated)",
            default=get_env_value("GOOGLE_CHAT_ALLOWED_USERS") or "",
        )
        if allowed:
            save_env_value("GOOGLE_CHAT_ALLOWED_USERS", allowed.replace(" ", ""))
            print_success("Allowlist configured")
        else:
            save_env_value("GOOGLE_CHAT_ALLOWED_USERS", "")
    else:
        save_env_value("GOOGLE_CHAT_ALLOW_ALL_USERS", "true")
        print_warning("⚠️  Open access —anyone who can DM the bot can command it.")

    home = prompt(
        "Home space for cron/notification delivery (e.g. spaces/AAAA, or empty)",
        default=get_env_value("GOOGLE_CHAT_HOME_CHANNEL") or "",
    )
    if home:
        save_env_value("GOOGLE_CHAT_HOME_CHANNEL", home.strip())

    print()
    print_success("Google Chat configuration saved to data dir/.env")
    print_info("Restart the gateway: encre gateway restart")


# Strict resource-name pattern. ``spaces/<id>`` and ``users/<id>`` may only
# contain Google Chat's documented character set; anything else means a
# tampered chat_id attempting to break out of the REST URL path (path
# traversal, ``?`` query injection, ``#`` fragment truncation).
_GCHAT_CHAT_ID_RE = re.compile(r"^(?:spaces|users)/[A-Za-z0-9_-]+$")


async def _standalone_send(
    pconfig,
    chat_id: str,
    message: str,
    *,
    thread_id: Optional[str] = None,
    media_files: Optional[List[str]] = None,
    force_document: bool = False,
) -> Dict[str, Any]:
    """POST one Google Chat message over REST, without the google-cloud SDK.

    Used by ``tools/send_message_tool._send_via_adapter`` when the gateway
    runner is not running in this process -- for example ``encre cron`` as a
    separate process from ``encre gateway``. Without this hook a cron job
    with ``deliver=google_chat`` fails with "No live adapter for platform".

    Configuration: service-account credentials from
    ``GOOGLE_CHAT_SERVICE_ACCOUNT_JSON``, ``GOOGLE_APPLICATION_CREDENTIALS``,
    or Application Default Credentials, plus a space resource name as
    ``chat_id`` (e.g. ``spaces/AAAA-BBBB`` or ``users/<id>``).

    Security: ``chat_id`` and ``thread_id`` are validated against Google
    Chat's documented resource-name character set before substitution into
    the REST URL, so a tampered value cannot path-traverse or inject a query
    or fragment.

    ``media_files`` and ``force_document`` are accepted only for signature
    parity; the standalone path does not implement attachments, so such
    messages go out text-only. The live adapter handles attachments properly.

    Args:
        pconfig: The platform config carrying optional ``extra`` overrides.
        chat_id: Space resource name, e.g. ``spaces/AAAA``.
        message: Plain text body to send.
        thread_id: Optional thread resource name to reply into.
        media_files: Accepted for parity; ignored on this path.
        force_document: Accepted for parity; ignored on this path.

    Returns:
        A dict with either the created message info or an ``error`` string.
    """
    if not chat_id:
        return {"error": "Google Chat standalone send: chat_id (space resource) is required"}
    if not _GCHAT_CHAT_ID_RE.match(chat_id):
        return {
            "error": (
                f"Google Chat standalone send: chat_id {chat_id!r} must match "
                f"'spaces/<id>' or 'users/<id>' with only [A-Za-z0-9_-] in the id"
            )
        }
    if thread_id is not None and not re.match(r"^spaces/[A-Za-z0-9_-]+/threads/[A-Za-z0-9_-]+$", thread_id):
        return {"error": (f"Google Chat standalone send: thread_id {thread_id!r} must match 'spaces/<id>/threads/<id>'")}

    extra = getattr(pconfig, "extra", {}) or {}
    sa_value = (
        extra.get("service_account_json") or os.getenv("GOOGLE_CHAT_SERVICE_ACCOUNT_JSON") or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    )

    if service_account is None:
        return {"error": "Google Chat standalone send: google-auth not installed"}

    from google.auth.transport.requests import Request as _GoogleAuthRequest

    try:
        if sa_value:
            stripped = sa_value.lstrip()
            if stripped.startswith("{"):
                try:
                    info = json.loads(sa_value)
                except json.JSONDecodeError as exc:
                    return {"error": f"Google Chat standalone send: inline SA JSON is invalid: {exc}"}
                creds = service_account.Credentials.from_service_account_info(info, scopes=_CHAT_SCOPES)
            else:
                if not os.path.exists(sa_value):
                    return {"error": f"Google Chat standalone send: SA JSON file not found at {sa_value}"}
                try:
                    with open(sa_value, "r", encoding="utf-8") as fh:
                        info = json.load(fh)
                except json.JSONDecodeError as exc:
                    return {"error": f"Google Chat standalone send: SA JSON file is invalid: {exc}"}
                creds = service_account.Credentials.from_service_account_info(info, scopes=_CHAT_SCOPES)
        else:
            import google.auth as _google_auth

            try:
                creds, _project = _google_auth.default(scopes=_CHAT_SCOPES)
            except Exception as exc:
                return {
                    "error": (
                        f"Google Chat standalone send: no SA credentials configured "
                        f"and Application Default Credentials are unavailable: {exc}"
                    )
                }
    except asyncio.CancelledError:
        raise
    except Exception as e:
        return {"error": f"Google Chat standalone send: credential load failed: {e}"}

    # Bound the synchronous urllib3-backed token refresh so a hung Google
    # STS endpoint cannot stall the cron scheduler indefinitely.
    try:
        await asyncio.wait_for(
            asyncio.to_thread(creds.refresh, _GoogleAuthRequest()),
            timeout=10.0,
        )
    except asyncio.TimeoutError:
        return {"error": "Google Chat standalone send: token refresh timed out"}
    except asyncio.CancelledError:
        raise
    except Exception as e:
        return {"error": f"Google Chat standalone send: token refresh failed: {e}"}

    token = getattr(creds, "token", None)
    if not token:
        return {"error": "Google Chat standalone send: refreshed credentials have no token"}

    body: Dict[str, Any] = {"text": message}
    if thread_id:
        body["thread"] = {"name": thread_id}

    url = f"https://chat.googleapis.com/v1/{chat_id}/messages"
    import aiohttp as _aiohttp

    try:
        async with _aiohttp.ClientSession(timeout=_aiohttp.ClientTimeout(total=30.0), trust_env=True) as session:
            async with session.post(
                url,
                json=body,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
            ) as resp:
                if resp.status >= 400:
                    text = await resp.text()
                    return {"error": (f"Google Chat standalone send: API returned {resp.status}: {text[:300]}")}
                payload = await resp.json()
        return {
            "success": True,
            "message_id": payload.get("name"),
        }
    except asyncio.CancelledError:
        raise
    except Exception as e:
        logger.debug("Google Chat standalone send raised", exc_info=True)
        return {"error": f"Google Chat standalone send failed: {e}"}


def _build_adapter(config):
    """Adapter factory: construct an adapter from a platform config.

    Wired into ``GatewayAdapterSpec.adapter_factory`` by ``plugin.py`` and
    invoked by the gateway runner on lookup, so it must stay synchronous and
    cheap -- no network calls, no credential parsing.
    ``GoogleChatAdapter.__init__`` only defers the google-cloud stack; the
    real work happens in ``connect()``.

    Args:
        config: The ``PlatformConfig`` to build the adapter from.

    Returns:
        A ready-to-connect ``GoogleChatAdapter`` instance.
    """
    return GoogleChatAdapter(config)


def _check_requirements():
    """Adapter-spec availability probe: always report the platform as available.

    Deliberately a trivial ``True``. The real gates are
    `check_google_chat_requirements` (can the optional google-cloud
    dependencies be imported) and `_check_for_registry` (are the Pub/Sub or
    HTTP-callback environment variables actually configured), and the latter
    is what decides whether ``google_chat`` ends up in ``cfg.platforms`` at
    all. Making this probe strict would make ``gateway status`` hide the
    platform for users who configure it through ``config.yaml`` rather than
    the environment.

    Returns:
        Always ``True``.
    """
    return True
