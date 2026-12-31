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

"""LINE Messaging API platform adapter for Encre.

Runs an aiohttp webhook server that verifies the `X-Line-Signature` header
against the raw request body, acknowledges LINE quickly, and processes events
on tracked background tasks. Outbound messages prefer the single-use reply
token and fall back to Push, which is retried with `X-Line-Retry-Key` on
transient failures. Media is served over a public HTTPS endpoint because the
Messaging API accepts URLs rather than binary uploads.
"""

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import json
import mimetypes
import os
import re
import secrets
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import quote as _urlquote
from urllib.parse import urlparse

import aiohttp
from aiohttp import web

from encre.pluginapi import Platform
from encre.pluginapi.fs import remove, temp_file
from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageDeduplicator,
    MessageEvent,
    MessageType,
    SendResult,
    acquire_scoped_lock,
    cache_audio_from_bytes,
    cache_document_from_bytes,
    cache_image_from_bytes,
    cache_video_from_bytes,
    classify_send_error,
    get_data_dir,
    release_scoped_lock,
)
from encre.pluginapi.system import get_logger
from encre.pluginapi.system import (
    get_env_value,
    masked_secret_prompt,
    save_env_value,
)

logger = get_logger(__name__)

# LINE Messaging API endpoints (https://developers.line.biz/en/reference/messaging-api/)
LINE_REPLY_URL = "https://api.line.me/v2/bot/message/reply"
LINE_PUSH_URL = "https://api.line.me/v2/bot/message/push"
LINE_LOADING_URL = "https://api.line.me/v2/bot/chat/loading/start"
LINE_CONTENT_URL_FMT = "https://api-data.line.me/v2/bot/message/{message_id}/content"
LINE_BOT_INFO_URL = "https://api.line.me/v2/bot/info"

# LINE Messaging API hard limits
LINE_PER_BUBBLE_CHARS = 5000
LINE_SAFE_BUBBLE_CHARS = 4500
LINE_MAX_MESSAGES_PER_CALL = 5
LINE_REPLY_TOKEN_TTL_SECONDS = 50
LINE_PUSH_MAX_RETRIES = 2

# Webhook hardening
WEBHOOK_BODY_MAX_BYTES = 1_048_576
DEFAULT_WEBHOOK_PORT = 8646
DEFAULT_WEBHOOK_PATH = "/line/webhook"
DEFAULT_MEDIA_PATH_PREFIX = "/line/media"

# Media defaults
MEDIA_TOKEN_TTL_SECONDS = 1800
LINE_IMAGE_MAX_BYTES = 10 * 1024 * 1024
LINE_AUDIO_MAX_BYTES = 200 * 1024 * 1024
LINE_VIDEO_MAX_BYTES = 200 * 1024 * 1024

_LINE_MESSAGE_TYPES = {
    "text": MessageType.TEXT,
    "image": MessageType.PHOTO,
    "video": MessageType.VIDEO,
    "audio": MessageType.VOICE,
    "file": MessageType.DOCUMENT,
    "location": MessageType.LOCATION,
    "sticker": MessageType.STICKER,
}

_LINE_MEDIA_MIME = {
    "image": "image/jpeg",
    "audio": "audio/mp4",
    "video": "video/mp4",
    "file": "application/octet-stream",
}

_FALLBACK_PNG_PREVIEW = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000d49444154789c63000100000005000100377a7ff20000000049454e"
    "44ae426082"
)

# ---------------------------------------------------------------------------
# Markdown stripping (URL-preserving)
# ---------------------------------------------------------------------------

_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
_MD_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_MD_ITAL_RE = re.compile(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)")
_MD_CODE_INLINE_RE = re.compile(r"`([^`]+)`")
_MD_CODE_BLOCK_RE = re.compile(r"```[a-zA-Z0-9_+-]*\n?(.*?)```", re.DOTALL)
_MD_HEADING_RE = re.compile(r"^#{1,6}\s+", re.MULTILINE)
_MD_BULLET_RE = re.compile(r"^[\s]*[-*+]\s+", re.MULTILINE)


def strip_markdown_preserving_urls(text: str) -> str:
    """Strip Markdown that LINE renders literally while keeping URLs usable."""
    if not text:
        return text

    def _unfence(match: re.Match) -> str:
        return match.group(1).rstrip("\n")

    text = _MD_CODE_BLOCK_RE.sub(_unfence, text)
    text = _MD_CODE_INLINE_RE.sub(r"\1", text)
    text = _MD_LINK_RE.sub(lambda m: f"{m.group(1)} ({m.group(2)})", text)
    text = _MD_BOLD_RE.sub(r"\1", text)
    text = _MD_ITAL_RE.sub(r"\1", text)
    text = _MD_HEADING_RE.sub("", text)
    text = _MD_BULLET_RE.sub("—", text)
    return text


def split_for_line(text: str, max_chars: int = LINE_SAFE_BUBBLE_CHARS) -> List[str]:
    """Split text into LINE-sized bubbles without truncating any content."""
    if not text:
        return []
    if max_chars <= 0:
        max_chars = LINE_SAFE_BUBBLE_CHARS
    if len(text) <= max_chars:
        return [text]

    chunks: List[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= max_chars:
            chunk = remaining.strip()
            if chunk:
                chunks.append(chunk)
            break
        cut = remaining.rfind("\n\n", 0, max_chars)
        if cut < int(max_chars * 0.5):
            cut = remaining.rfind("\n", 0, max_chars)
        if cut < int(max_chars * 0.5):
            cut = remaining.rfind(" ", 0, max_chars)
        if cut <= 0:
            cut = max_chars
        chunk = remaining[:cut].rstrip()
        if chunk:
            chunks.append(chunk)
        remaining = remaining[cut:].lstrip()
    return chunks


# ---------------------------------------------------------------------------
# Webhook signature verification
# ---------------------------------------------------------------------------


def verify_line_signature(body: bytes, signature: str, channel_secret: str) -> bool:
    """Verify the `X-Line-Signature` header (HMAC-SHA256, base64) over the raw body."""
    if not signature or not channel_secret or body is None:
        return False
    try:
        digest = hmac.new(
            channel_secret.encode("utf-8"),
            body,
            hashlib.sha256,
        ).digest()
        expected = base64.b64encode(digest).decode("utf-8")
    except Exception:
        return False
    return hmac.compare_digest(expected.encode(), signature.encode())


# ---------------------------------------------------------------------------
# Source / chat-id resolution
# ---------------------------------------------------------------------------


def _resolve_chat(source: Dict[str, Any]) -> Tuple[str, str]:
    """Return `(chat_id, chat_type)` from a LINE event `source` block."""
    source = source or {}
    src_type = source.get("type", "")
    if src_type == "group":
        return source.get("groupId", ""), "group"
    if src_type == "room":
        return source.get("roomId", ""), "room"
    if src_type == "user":
        return source.get("userId", ""), "dm"
    return "", "dm"


def _allowed_for_source(
    source: Dict[str, Any],
    *,
    allow_all: bool,
    user_ids: Set[str],
    group_ids: Set[str],
    room_ids: Set[str],
) -> bool:
    """Three-list access gate keyed by LINE source type."""
    if allow_all:
        return True
    source = source or {}
    src_type = source.get("type", "")
    if src_type == "user":
        uid = source.get("userId", "")
        return bool(uid) and uid in user_ids
    if src_type == "group":
        gid = source.get("groupId", "")
        return bool(gid) and gid in group_ids
    if src_type == "room":
        rid = source.get("roomId", "")
        return bool(rid) and rid in room_ids
    return False


# ---------------------------------------------------------------------------
# LINE Reply / Push HTTP client
# ---------------------------------------------------------------------------


class _LineApiError(Exception):
    """Structured error from a LINE Messaging API call."""

    def __init__(
        self,
        message: str,
        *,
        status: int = 0,
        error_kind: str = "unknown",
        retryable: bool = False,
        retry_after: Optional[float] = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.error_kind = error_kind
        self.retryable = retryable
        self.retry_after = retry_after


def _extract_error_message(body: str) -> str:
    try:
        data = json.loads(body)
    except (TypeError, ValueError):
        return body[:200]
    if isinstance(data, dict):
        message = data.get("message")
        if isinstance(message, str) and message:
            return message[:200]
    return body[:200]


def _parse_retry_after(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    try:
        delay = float(value.strip())
    except ValueError:
        return None
    return delay if delay >= 0 else None


def _classify_status(status: int, body: str) -> Tuple[str, bool]:
    if status == 429:
        return "rate_limited", True
    if status in {401, 403}:
        return "forbidden", False
    if status == 404:
        return "not_found", False
    if status in {400, 413, 422}:
        return "bad_format", False
    if status >= 500:
        return "transient", True
    return classify_send_error(error_text=f"{status} {body}"), False


class _LineClient:
    """Thin async wrapper around the LINE Messaging API using a shared session."""

    def __init__(
        self,
        channel_access_token: str,
        session: aiohttp.ClientSession,
        *,
        timeout: float = 15.0,
    ) -> None:
        self._token = channel_access_token
        self._session = session
        self._timeout = timeout
        self._headers = {
            "Authorization": f"Bearer {channel_access_token}",
            "Content-Type": "application/json",
        }

    async def _post(
        self,
        url: str,
        payload: Dict[str, Any],
        *,
        retries: int = 0,
        use_retry_key: bool = False,
    ) -> None:
        headers = dict(self._headers)
        if use_retry_key:
            headers["X-Line-Retry-Key"] = str(uuid.uuid4())
        attempt = 0
        while True:
            try:
                async with self._session.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=self._timeout),
                ) as resp:
                    body = await resp.text()
                    if resp.status == 409 and use_retry_key:
                        logger.info("LINE: push already accepted (retry key conflict)")
                        return
                    if resp.status < 400:
                        return
                    message = _extract_error_message(body)
                    error_kind, retryable = _classify_status(resp.status, body)
                    retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
                    if use_retry_key and resp.status == 429 and attempt < retries:
                        attempt += 1
                        delay = retry_after if retry_after is not None else 0.5 * (2**attempt)
                        await asyncio.sleep(min(30.0, delay))
                        continue
                    if use_retry_key and resp.status >= 500 and attempt < retries:
                        attempt += 1
                        await asyncio.sleep(min(8.0, 0.5 * (2**attempt)))
                        continue
                    raise _LineApiError(
                        f"LINE API {resp.status}: {message}",
                        status=resp.status,
                        error_kind=error_kind,
                        retryable=retryable,
                        retry_after=retry_after,
                    )
            except _LineApiError:
                raise
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                if use_retry_key and attempt < retries:
                    attempt += 1
                    await asyncio.sleep(min(8.0, 0.5 * (2**attempt)))
                    continue
                raise _LineApiError(
                    f"LINE API request failed: {exc}",
                    error_kind="transient",
                    retryable=True,
                ) from exc

    async def reply(self, reply_token: str, messages: List[Dict[str, Any]]) -> None:
        await self._post(
            LINE_REPLY_URL,
            {"replyToken": reply_token, "messages": messages},
        )

    async def push(self, chat_id: str, messages: List[Dict[str, Any]]) -> None:
        await self._post(
            LINE_PUSH_URL,
            {"to": chat_id, "messages": messages},
            retries=LINE_PUSH_MAX_RETRIES,
            use_retry_key=True,
        )

    async def loading(self, chat_id: str, seconds: int = 60) -> None:
        """Display the loading animation (1:1 chats only, 5-60 seconds)."""
        if not chat_id or not chat_id.startswith("U"):
            return
        try:
            requested = int(seconds)
        except (TypeError, ValueError):
            requested = 60
        clamped = max(5, min(60, (max(1, requested) // 5) * 5))
        try:
            async with self._session.post(
                LINE_LOADING_URL,
                headers=self._headers,
                json={"chatId": chat_id, "loadingSeconds": clamped},
                timeout=aiohttp.ClientTimeout(total=5.0),
            ) as resp:
                if resp.status >= 400:
                    logger.debug("LINE loading indicator returned %s", resp.status)
        except Exception as exc:
            logger.debug("LINE loading indicator failed: %s", exc)

    async def fetch_content(self, message_id: str) -> bytes:
        url = LINE_CONTENT_URL_FMT.format(message_id=_urlquote(message_id, safe=""))
        headers = {"Authorization": f"Bearer {self._token}"}
        try:
            async with self._session.get(
                url,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=30.0),
            ) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    error_kind, retryable = _classify_status(resp.status, body)
                    raise _LineApiError(
                        f"LINE content download failed ({resp.status}): {_extract_error_message(body)}",
                        status=resp.status,
                        error_kind=error_kind,
                        retryable=retryable,
                    )
                return await resp.read()
        except _LineApiError:
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            raise _LineApiError(
                f"LINE content download failed: {exc}",
                error_kind="transient",
                retryable=True,
            ) from exc

    async def get_bot_user_id(self) -> Optional[str]:
        try:
            async with self._session.get(
                LINE_BOT_INFO_URL,
                headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=10.0),
            ) as resp:
                if resp.status >= 400:
                    return None
                data = await resp.json()
                if isinstance(data, dict):
                    user_id = data.get("userId")
                    return user_id if isinstance(user_id, str) else None
                return None
        except Exception:
            return None


# ---------------------------------------------------------------------------
# Message builders
# ---------------------------------------------------------------------------


def _text_message(text: str) -> Dict[str, Any]:
    if len(text) > LINE_PER_BUBBLE_CHARS:
        text = text[: LINE_PER_BUBBLE_CHARS - 1] + "…"
    return {"type": "text", "text": text}


def _image_message(original_url: str, preview_url: Optional[str] = None) -> Dict[str, Any]:
    return {
        "type": "image",
        "originalContentUrl": original_url,
        "previewImageUrl": preview_url or original_url,
    }


def _audio_message(url: str, duration_ms: int = 1000) -> Dict[str, Any]:
    return {
        "type": "audio",
        "originalContentUrl": url,
        "duration": int(duration_ms),
    }


def _video_message(url: str, preview_url: str) -> Dict[str, Any]:
    return {
        "type": "video",
        "originalContentUrl": url,
        "previewImageUrl": preview_url,
    }


# ---------------------------------------------------------------------------
# Configuration helpers
# ---------------------------------------------------------------------------


def _csv_set(value: str) -> Set[str]:
    if not value:
        return set()
    return {item.strip() for item in value.split(",") if item.strip()}


def _config_id_set(extra: Dict[str, Any], key: str, env_name: str) -> Set[str]:
    raw = extra.get(key, [])
    if isinstance(raw, str):
        extra_ids = _csv_set(raw)
    elif isinstance(raw, (list, tuple, set)):
        extra_ids = {str(item).strip() for item in raw if str(item).strip()}
    else:
        extra_ids = set()
    return _csv_set(os.getenv(env_name, "")) | extra_ids


def _truthy_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


# ---------------------------------------------------------------------------
# Adapter
# ---------------------------------------------------------------------------


class LineAdapter(BasePlatformAdapter):
    """LINE Messaging API gateway adapter running an embedded webhook server."""

    SUPPORTS_MESSAGE_EDITING = False
    splits_long_messages = True
    max_message_length = LINE_SAFE_BUBBLE_CHARS

    def __init__(self, config, **kwargs):
        platform = Platform("line")
        super().__init__(config=config, platform=platform)

        extra = getattr(config, "extra", {}) or {}

        self.channel_access_token = extra.get("channel_access_token") or os.getenv("LINE_CHANNEL_ACCESS_TOKEN") or ""
        self.channel_secret = extra.get("channel_secret") or os.getenv("LINE_CHANNEL_SECRET") or ""

        self.webhook_host = extra.get("host") or os.getenv("LINE_HOST") or "0.0.0.0"
        try:
            self.webhook_port = int(extra.get("port") or os.getenv("LINE_PORT") or DEFAULT_WEBHOOK_PORT)
        except (TypeError, ValueError):
            self.webhook_port = DEFAULT_WEBHOOK_PORT
        raw_path = str(extra.get("webhook_path", DEFAULT_WEBHOOK_PATH) or "")
        if not raw_path.startswith("/"):
            raw_path = f"/{raw_path}"
        self.webhook_path = raw_path

        self.public_base_url = (extra.get("public_url") or os.getenv("LINE_PUBLIC_URL") or "").rstrip("/")

        self.allow_all = _truthy_env("LINE_ALLOW_ALL_USERS", bool(extra.get("allow_all_users", False)))
        self.allowed_users = _config_id_set(extra, "allowed_users", "LINE_ALLOWED_USERS")
        self.allowed_groups = _config_id_set(extra, "allowed_groups", "LINE_ALLOWED_GROUPS")
        self.allowed_rooms = _config_id_set(extra, "allowed_rooms", "LINE_ALLOWED_ROOMS")

        self._session: Optional[aiohttp.ClientSession] = None
        self._client: Optional[_LineClient] = None
        self._app: Optional[web.Application] = None
        self._runner: Optional[web.AppRunner] = None
        self._site: Optional[web.TCPSite] = None
        # Reply tokens are single-use; message_id-keyed entries serve the exact
        # event being answered while the per-chat entry backs media sends.
        self._reply_tokens: Dict[str, Tuple[str, float]] = {}
        self._latest_reply_tokens: Dict[str, Tuple[str, float]] = {}
        self._dedup = MessageDeduplicator(max_size=5000, ttl_seconds=3600.0)
        self._bot_user_id: Optional[str] = None
        self._lock_key: Optional[str] = None
        self._media_tokens: Dict[str, Tuple[str, float]] = {}
        self._media_temp_paths: Set[str] = set()
        self._media_ttl = MEDIA_TOKEN_TTL_SECONDS

    # ------------------------------------------------------------------
    # Connection lifecycle
    # ------------------------------------------------------------------

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        if not self.channel_access_token or not self.channel_secret:
            self._set_fatal_error(
                "config_missing",
                "LINE_CHANNEL_ACCESS_TOKEN and LINE_CHANNEL_SECRET must be set",
                retryable=False,
            )
            return False

        if self._site is not None and self._running:
            return True

        token_hash = hashlib.sha256(self.channel_access_token.encode()).hexdigest()[:16]
        if not acquire_scoped_lock("line", token_hash):
            self._set_fatal_error(
                "lock_conflict",
                "LINE channel already in use by another profile",
                retryable=False,
            )
            return False
        self._lock_key = token_hash

        try:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=15.0),
                trust_env=True,
            )
            self._client = _LineClient(self.channel_access_token, self._session)
            self._bot_user_id = await self._client.get_bot_user_id()

            self._app = web.Application(client_max_size=WEBHOOK_BODY_MAX_BYTES)
            self._app.router.add_post(self.webhook_path, self._handle_webhook)
            self._app.router.add_get(f"{self.webhook_path}/health", self._handle_health)
            self._app.router.add_get(
                f"{DEFAULT_MEDIA_PATH_PREFIX}/{{token}}/{{filename}}",
                self._handle_media,
            )
            self._runner = web.AppRunner(self._app)
            await self._runner.setup()
            self._site = web.TCPSite(
                self._runner,
                self.webhook_host,
                self.webhook_port,
            )
            await self._site.start()
        except OSError as exc:
            await self._teardown_runtime()
            self._set_fatal_error(
                "bind_failed",
                f"Could not bind LINE webhook on {self.webhook_host}:{self.webhook_port}: {exc}",
                retryable=True,
            )
            return False
        except Exception as exc:
            await self._teardown_runtime()
            self._set_fatal_error(
                "connect_failed",
                f"LINE webhook server failed to start: {exc}",
                retryable=True,
            )
            return False

        self._mark_connected()
        logger.info(
            "LINE: webhook listening on %s:%s%s%s",
            self.webhook_host,
            self.webhook_port,
            self.webhook_path,
            f" (public: {self.public_base_url})" if self.public_base_url else "",
        )
        return True

    async def _teardown_runtime(self) -> None:
        if self._site is not None:
            try:
                await self._site.stop()
            except Exception:
                pass
            self._site = None
        if self._runner is not None:
            try:
                await self._runner.cleanup()
            except Exception:
                pass
            self._runner = None
        self._app = None
        if self._session is not None and not self._session.closed:
            try:
                await self._session.close()
            except Exception:
                pass
        self._session = None
        self._client = None
        if self._lock_key:
            try:
                release_scoped_lock("line", self._lock_key)
            except Exception:
                pass
            self._lock_key = None

    async def disconnect(self) -> None:
        self._mark_disconnected()
        await self._cancel_background_tasks()
        await self._teardown_runtime()

        for path in list(self._media_temp_paths):
            try:
                remove(path)
            except OSError:
                pass
        self._media_temp_paths.clear()
        self._media_tokens.clear()
        self._reply_tokens.clear()
        self._latest_reply_tokens.clear()
        logger.info("LINE: adapter disconnected")

    # ------------------------------------------------------------------
    # Webhook handlers
    # ------------------------------------------------------------------

    async def _handle_health(self, request) -> Any:
        return web.json_response({"status": "ok", "platform": "line"})

    async def _handle_webhook(self, request) -> Any:
        """Verify signature, claim dedup synchronously, and acknowledge fast.

        LINE retries deliveries that time out, so event processing is moved to
        tracked background tasks and the HTTP response is returned immediately.
        """
        try:
            body = await request.read()
        except web.HTTPRequestEntityTooLarge:
            return web.Response(status=413, text="payload too large")
        except Exception as exc:
            logger.debug("LINE: webhook read failed: %s", exc)
            return web.Response(status=400, text="bad request")
        if len(body) > WEBHOOK_BODY_MAX_BYTES:
            return web.Response(status=413, text="payload too large")

        signature = request.headers.get("X-Line-Signature", "")
        if not verify_line_signature(body, signature, self.channel_secret):
            return web.Response(status=401, text="invalid signature")

        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return web.Response(status=400, text="bad json")
        if not isinstance(payload, dict):
            return web.Response(status=400, text="bad json")

        events = payload.get("events", [])
        if not isinstance(events, list):
            events = []
        for event in events:
            if not isinstance(event, dict):
                continue
            webhook_event_id = event.get("webhookEventId") or ""
            if webhook_event_id and self._dedup.is_duplicate("line-event", webhook_event_id):
                logger.debug("LINE: ignoring duplicate webhook event %s", webhook_event_id)
                continue
            self._spawn_task(self._run_event(event), name="line-event")

        return web.Response(status=200, text="ok")

    async def _run_event(self, event: Dict[str, Any]) -> None:
        try:
            await self._dispatch_event(event)
        except Exception:
            logger.exception("LINE: event processing failed")

    async def _dispatch_event(self, event: Dict[str, Any]) -> None:
        event_type = event.get("type")
        source = event.get("source") or {}

        sender_user_id = source.get("userId", "")
        if self._bot_user_id and sender_user_id == self._bot_user_id:
            return

        if not _allowed_for_source(
            source,
            allow_all=self.allow_all,
            user_ids=self.allowed_users,
            group_ids=self.allowed_groups,
            room_ids=self.allowed_rooms,
        ):
            logger.info("LINE: rejecting unauthorized source %s", source)
            return

        if event_type == "message":
            await self._handle_message_event(event)
        elif event_type in {"follow", "unfollow", "join", "leave"}:
            logger.info("LINE: lifecycle event %s from %s", event_type, source)
        else:
            logger.debug("LINE: ignoring event type %r", event_type)

    async def _handle_message_event(self, event: Dict[str, Any]) -> None:
        msg = event.get("message") or {}
        msg_type = msg.get("type", "")
        message_id = msg.get("id", "")
        reply_token = event.get("replyToken", "")
        source = event.get("source") or {}
        chat_id, chat_type = _resolve_chat(source)
        user_id = source.get("userId", "") or chat_id

        if chat_id and reply_token:
            expires_at = time.time() + LINE_REPLY_TOKEN_TTL_SECONDS
            if message_id:
                self._reply_tokens[message_id] = (reply_token, expires_at)
            self._latest_reply_tokens[chat_id] = (reply_token, expires_at)
            self._prune_reply_tokens()

        media_urls: List[str] = []
        media_types: List[str] = []
        text = ""

        if msg_type == "text":
            text = msg.get("text", "") or ""
        elif msg_type in {"image", "audio", "video", "file"}:
            file_name = msg.get("fileName", "") or ""
            local_path = await self._download_media(message_id, msg_type, file_name)
            if local_path:
                media_urls.append(local_path)
                if msg_type == "file":
                    mime = mimetypes.guess_type(file_name or local_path)[0]
                    media_types.append(mime or _LINE_MEDIA_MIME["file"])
                else:
                    media_types.append(_LINE_MEDIA_MIME.get(msg_type, "application/octet-stream"))
            text = f"[{msg_type}]"
        elif msg_type == "sticker":
            keywords = msg.get("keywords") or []
            text = f"[sticker: {', '.join(keywords)}]" if keywords else "[sticker]"
        elif msg_type == "location":
            title = msg.get("title", "")
            address = msg.get("address", "")
            text = f"[location: {title} {address}]".strip()
        else:
            text = f"[unsupported message type: {msg_type}]"

        if chat_type == "dm" and self._client and chat_id:
            self._spawn_task(self._client.loading(chat_id), name="line-loading")

        source_obj = self.build_source(
            chat_id=chat_id,
            chat_type=chat_type,
            user_id=user_id,
            user_name=user_id,
            chat_name=chat_id,
        )

        event_obj = MessageEvent(
            text=text,
            message_type=_LINE_MESSAGE_TYPES.get(msg_type, MessageType.TEXT),
            source=source_obj,
            raw_message=event,
            message_id=message_id or None,
            media_urls=media_urls,
            media_types=media_types,
        )

        await self.handle_message(event_obj)

    async def _download_media(
        self,
        message_id: str,
        msg_type: str,
        file_name: str = "",
    ) -> Optional[str]:
        if not self._client or not message_id:
            return None
        try:
            data = await self._client.fetch_content(message_id)
        except Exception as exc:
            logger.warning(
                "LINE: failed to fetch %s content for %s: %s",
                msg_type,
                message_id,
                exc,
            )
            return None
        try:
            if msg_type == "image":
                return cache_image_from_bytes(data, ext=".jpg")
            if msg_type == "audio":
                return cache_audio_from_bytes(data, ext=".m4a")
            if msg_type == "video":
                return cache_video_from_bytes(data, ext=".mp4")
            return cache_document_from_bytes(data, file_name or "document.bin")
        except Exception as exc:
            logger.warning("LINE: failed to cache %s payload: %s", msg_type, exc)
            return None

    # ------------------------------------------------------------------
    # Reply token bookkeeping
    # ------------------------------------------------------------------

    def _prune_reply_tokens(self) -> None:
        now = time.time()
        for key in [k for k, (_, exp) in self._reply_tokens.items() if exp <= now]:
            self._reply_tokens.pop(key, None)
        for key in [k for k, (_, exp) in self._latest_reply_tokens.items() if exp <= now]:
            self._latest_reply_tokens.pop(key, None)

    def _consume_reply_token(
        self,
        chat_id: str,
        reply_to: Optional[str] = None,
    ) -> Tuple[str, bool]:
        now = time.time()
        entry: Optional[Tuple[str, float]] = None
        if reply_to:
            entry = self._reply_tokens.pop(reply_to, None)
        if entry is None:
            entry = self._latest_reply_tokens.pop(chat_id, None)
            if entry is not None:
                token = entry[0]
                for message_id, value in list(self._reply_tokens.items()):
                    if value[0] == token:
                        self._reply_tokens.pop(message_id, None)
        else:
            token = entry[0]
            latest = self._latest_reply_tokens.get(chat_id)
            if latest is not None and latest[0] == token:
                self._latest_reply_tokens.pop(chat_id, None)
        if entry is None:
            return "", False
        token, expires_at = entry
        if not token or now >= expires_at:
            return "", False
        return token, True

    # ------------------------------------------------------------------
    # Outbound send (text)
    # ------------------------------------------------------------------

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        if not self._client:
            return SendResult(
                success=False,
                error="LINE adapter not connected",
                error_kind="transient",
                retryable=True,
            )
        return await self._send_text_chunks(chat_id, content, reply_to=reply_to)

    async def _send_text_chunks(
        self,
        chat_id: str,
        content: str,
        *,
        reply_to: Optional[str] = None,
    ) -> SendResult:
        chunks = split_for_line(strip_markdown_preserving_urls(content))
        if not chunks:
            return SendResult(success=True, message_id=None)
        messages = [_text_message(chunk) for chunk in chunks]
        return await self._send_messages(chat_id, messages, reply_to=reply_to)

    async def _send_messages(
        self,
        chat_id: str,
        messages: List[Dict[str, Any]],
        *,
        reply_to: Optional[str] = None,
    ) -> SendResult:
        if not self._client:
            return SendResult(
                success=False,
                error="LINE adapter not connected",
                error_kind="transient",
                retryable=True,
            )
        if not messages:
            return SendResult(success=True, message_id=None)

        token, has_reply_token = self._consume_reply_token(chat_id, reply_to)
        is_first_batch = True
        for index in range(0, len(messages), LINE_MAX_MESSAGES_PER_CALL):
            batch = messages[index : index + LINE_MAX_MESSAGES_PER_CALL]
            if is_first_batch and has_reply_token:
                try:
                    await self._client.reply(token, batch)
                    is_first_batch = False
                    continue
                except _LineApiError as exc:
                    logger.info("LINE: reply token rejected (%s); falling back to push", exc)
                    has_reply_token = False
                except Exception as exc:
                    logger.info("LINE: reply failed (%s); falling back to push", exc)
                    has_reply_token = False
            try:
                await self._client.push(chat_id, batch)
            except _LineApiError as exc:
                logger.error("LINE: push send failed: %s", exc)
                return SendResult(
                    success=False,
                    error=str(exc),
                    error_kind=exc.error_kind,
                    retryable=exc.retryable,
                    retry_after=exc.retry_after,
                )
            except Exception as exc:
                logger.error("LINE: push send failed: %s", exc)
                return SendResult(
                    success=False,
                    error=str(exc),
                    error_kind="unknown",
                )
            is_first_batch = False

        return SendResult(success=True, message_id=None)

    async def send_typing(self, chat_id: str, metadata=None) -> None:
        if self._client and chat_id:
            await self._client.loading(chat_id)

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        prefix = (chat_id or "")[:1]
        chat_type = {"U": "dm", "C": "group", "R": "group"}.get(prefix, "dm")
        return {"name": chat_id or "", "type": chat_type}

    def format_message(self, content: str) -> str:
        return strip_markdown_preserving_urls(content)

    # ------------------------------------------------------------------
    # Outbound media (image / voice / video)
    # ------------------------------------------------------------------

    def _register_media(self, file_path: str, *, cleanup: bool = False) -> str:
        now = time.time()
        for token in list(self._media_tokens.keys()):
            path, expires_at = self._media_tokens[token]
            if now > expires_at:
                self._media_tokens.pop(token, None)
                if path in self._media_temp_paths:
                    self._media_temp_paths.discard(path)
                    try:
                        remove(path)
                    except OSError:
                        pass

        resolved = str(Path(file_path).resolve())
        token = secrets.token_urlsafe(32)
        self._media_tokens[token] = (resolved, now + self._media_ttl)
        if cleanup:
            self._media_temp_paths.add(resolved)
        return token

    def _public_media_base(self) -> Optional[str]:
        base = self.public_base_url
        if not base:
            host = self.webhook_host
            port = self.webhook_port
            if port == 443:
                base = f"https://{host}"
            else:
                base = f"https://{host}:{port}"
        parsed = urlparse(base)
        if parsed.scheme != "https" or not parsed.hostname:
            return None
        host = parsed.hostname
        if host.lower() == "localhost":
            return None
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None and (address.is_loopback or address.is_private or address.is_unspecified or address.is_link_local):
            return None
        return base.rstrip("/")

    def _media_url(self, base_url: str, token: str, filename: str) -> str:
        safe_name = _urlquote(filename, safe="")
        return f"{base_url}{DEFAULT_MEDIA_PATH_PREFIX}/{token}/{safe_name}"

    async def _handle_media(self, request) -> Any:
        token = request.match_info["token"]
        entry = self._media_tokens.get(token)
        if not entry:
            return web.Response(status=404, text="not found")

        file_path, expires_at = entry
        if time.time() > expires_at:
            self._media_tokens.pop(token, None)
            if file_path in self._media_temp_paths:
                self._media_temp_paths.discard(file_path)
                try:
                    remove(file_path)
                except OSError:
                    pass
            return web.Response(status=410, text="gone")

        path = Path(file_path)
        if not path.exists() or not path.is_file():
            return web.Response(status=404, text="not found")

        allowed_roots = {
            Path(tempfile.gettempdir()).resolve(),
            Path("/tmp").resolve(),
            Path(get_data_dir()).resolve(),
        }
        resolved = path.resolve()
        if not any(resolved.is_relative_to(root) for root in allowed_roots):
            logger.warning("LINE: refusing to serve outside allowed roots: %s", resolved)
            return web.Response(status=403, text="forbidden")

        content_type, _ = mimetypes.guess_type(str(path))
        return web.FileResponse(
            path,
            headers={"Content-Type": content_type or "application/octet-stream"},
        )

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        path = Path(image_path)
        if not path.exists() or not path.is_file():
            return SendResult(success=False, error=f"image file not found: {image_path}")
        if path.stat().st_size > LINE_IMAGE_MAX_BYTES:
            return SendResult(success=False, error="image exceeds 10 MB LINE limit")
        if not self._client:
            return SendResult(
                success=False,
                error="LINE adapter not connected",
                error_kind="transient",
                retryable=True,
            )
        base = self._public_media_base()
        if not base:
            return SendResult(
                success=False,
                error=("LINE_PUBLIC_URL must be set to a public HTTPS URL to send media (LINE fetches media via HTTPS URLs)"),
            )

        token = self._register_media(str(path.resolve()))
        url = self._media_url(base, token, path.name)
        messages: List[Dict[str, Any]] = [_image_message(url)]
        if caption:
            messages.append(_text_message(caption))
        return await self._send_messages(chat_id, messages)

    async def send_voice(
        self,
        chat_id: str,
        audio_path: str,
        duration_ms: int = 1000,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        path = Path(audio_path)
        if not path.exists() or not path.is_file():
            return SendResult(success=False, error=f"audio file not found: {audio_path}")
        if path.stat().st_size > LINE_AUDIO_MAX_BYTES:
            return SendResult(success=False, error="audio exceeds 200 MB LINE limit")
        if not self._client:
            return SendResult(
                success=False,
                error="LINE adapter not connected",
                error_kind="transient",
                retryable=True,
            )
        base = self._public_media_base()
        if not base:
            return SendResult(
                success=False,
                error="LINE_PUBLIC_URL must be set to a public HTTPS URL to send audio",
            )

        token = self._register_media(str(path.resolve()))
        url = self._media_url(base, token, path.name)
        return await self._send_messages(chat_id, [_audio_message(url, duration_ms)])

    async def send_video(
        self,
        chat_id: str,
        video_path: str,
        preview_path: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        path = Path(video_path)
        if not path.exists() or not path.is_file():
            return SendResult(success=False, error=f"video file not found: {video_path}")
        if path.stat().st_size > LINE_VIDEO_MAX_BYTES:
            return SendResult(success=False, error="video exceeds 200 MB LINE limit")
        if not self._client:
            return SendResult(
                success=False,
                error="LINE adapter not connected",
                error_kind="transient",
                retryable=True,
            )
        base = self._public_media_base()
        if not base:
            return SendResult(
                success=False,
                error="LINE_PUBLIC_URL must be set to a public HTTPS URL to send video",
            )

        if preview_path and Path(preview_path).is_file():
            preview_token = self._register_media(str(Path(preview_path).resolve()))
            preview_filename = Path(preview_path).name
        else:
            tmp = temp_file(suffix=".png")
            try:
                tmp.write(_FALLBACK_PNG_PREVIEW)
                tmp.flush()
                tmp.close()
                preview_token = self._register_media(tmp.name, cleanup=True)
                preview_filename = "preview.png"
            except Exception:
                try:
                    remove(tmp.name)
                except OSError:
                    pass
                raise

        video_token = self._register_media(str(path.resolve()))
        video_url = self._media_url(base, video_token, path.name)
        preview_url = self._media_url(base, preview_token, preview_filename)
        return await self._send_messages(chat_id, [_video_message(video_url, preview_url)])


# ---------------------------------------------------------------------------
# Plugin entry-point hooks
# ---------------------------------------------------------------------------


def check_requirements() -> bool:
    """Return True when the LINE credential environment variables are present."""
    if not os.getenv("LINE_CHANNEL_ACCESS_TOKEN"):
        return False
    if not os.getenv("LINE_CHANNEL_SECRET"):
        return False
    return True


def validate_config(config) -> bool:
    extra = getattr(config, "extra", {}) or {}
    has_token = bool(extra.get("channel_access_token") or os.getenv("LINE_CHANNEL_ACCESS_TOKEN"))
    has_secret = bool(extra.get("channel_secret") or os.getenv("LINE_CHANNEL_SECRET"))
    return has_token and has_secret


def is_connected(config) -> bool:
    return validate_config(config)


def _env_enablement() -> Optional[Dict[str, Any]]:
    if not (os.getenv("LINE_CHANNEL_ACCESS_TOKEN") and os.getenv("LINE_CHANNEL_SECRET")):
        return None
    seeded: Dict[str, Any] = {}
    if os.getenv("LINE_PORT"):
        try:
            seeded["port"] = int(os.environ["LINE_PORT"])
        except ValueError:
            pass
    if os.getenv("LINE_HOST"):
        seeded["host"] = os.environ["LINE_HOST"]
    if os.getenv("LINE_PUBLIC_URL"):
        seeded["public_url"] = os.environ["LINE_PUBLIC_URL"]
    if os.getenv("LINE_HOME_CHANNEL"):
        seeded["home_channel"] = os.environ["LINE_HOME_CHANNEL"]
    return seeded or {}


async def _standalone_send(
    pconfig,
    chat_id: str,
    message: str,
    *,
    thread_id: Optional[str] = None,
    media_files: Optional[List[str]] = None,
    force_document: bool = False,
) -> Dict[str, Any]:
    extra = getattr(pconfig, "extra", {}) or {}
    token = extra.get("channel_access_token") or os.getenv("LINE_CHANNEL_ACCESS_TOKEN") or ""
    if not token or not chat_id:
        return {"error": "LINE standalone send: missing token or chat_id"}

    plain = strip_markdown_preserving_urls(message or "")
    chunks = split_for_line(plain)
    messages = [_text_message(chunk) for chunk in chunks]
    if media_files:
        messages.append(_text_message(f"[{len(media_files)} attachment(s) generated; not deliverable from cron]"))
    if not messages:
        return {"success": True, "message_id": None}

    async with aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=15.0),
        trust_env=True,
    ) as session:
        client = _LineClient(token, session)
        try:
            for index in range(0, len(messages), LINE_MAX_MESSAGES_PER_CALL):
                batch = messages[index : index + LINE_MAX_MESSAGES_PER_CALL]
                await client.push(chat_id, batch)
            return {"success": True, "message_id": None}
        except Exception as exc:
            return {"error": str(exc)}


def interactive_setup() -> None:
    """Minimal stdin wizard for `encre setup line`."""
    print()
    print("LINE Messaging API setup")
    print("------------------------")
    print("Create a Messaging API channel at https://developers.line.biz/console/")
    print("then copy the values below.")
    print()

    def _prompt(var: str, label: str, *, secret: bool = False) -> None:
        existing = get_env_value(var)
        suffix = " [keep current]" if existing else ""
        try:
            if secret:
                value = masked_secret_prompt(f"{label}{suffix}: ")
            else:
                value = input(f"{label}{suffix}: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if value:
            save_env_value(var, value)

    _prompt("LINE_CHANNEL_ACCESS_TOKEN", "Channel access token", secret=True)
    _prompt("LINE_CHANNEL_SECRET", "Channel secret", secret=True)
    _prompt(
        "LINE_PUBLIC_URL",
        "Public HTTPS base URL (optional, e.g. https://my-tunnel.example.com)",
    )
    _prompt("LINE_ALLOWED_USERS", "Allowed user IDs (comma-separated; blank=skip)")
    print("Done. Set the webhook URL in the LINE console to <your-public-url>/line/webhook and enable 'Use webhook'.")


def _build_adapter(config):
    return LineAdapter(config)
