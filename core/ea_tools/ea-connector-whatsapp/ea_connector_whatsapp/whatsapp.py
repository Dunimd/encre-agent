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

"""WhatsApp platform adapter backed by the official WhatsApp Cloud API.

Inbound events arrive on a local webhook endpoint configured in the Meta app
(``GET /webhook`` verification + ``POST /webhook`` signed notifications).
Outbound messages, media uploads, and media downloads use the Graph API
(``https://graph.facebook.com/<version>/<phone-number-id>/messages``).

Configuration (config.extra or environment variables):
    WHATSAPP_PHONE_NUMBER_ID / phone_number_id
    WHATSAPP_ACCESS_TOKEN    / access_token
    WHATSAPP_VERIFY_TOKEN    / verify_token
    WHATSAPP_APP_SECRET      / app_secret (webhook signature verification)
    WHATSAPP_API_VERSION     / api_version (default: v27.0)
    WHATSAPP_WEBHOOK_HOST    / webhook_host (default: 0.0.0.0)
    WHATSAPP_WEBHOOK_PORT    / webhook_port (default: 8090)
    WHATSAPP_DM_POLICY, WHATSAPP_ALLOW_ALL_USERS, WHATSAPP_ALLOWED_USERS, ...

Reference: https://developers.facebook.com/docs/whatsapp/cloud-api/
"""

import asyncio
import hashlib
import hmac
import logging
import mimetypes
import os
from typing import Any, Dict, Optional
from urllib.parse import urlparse

import httpx
from aiohttp import web

from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageDeduplicator,
    MessageEvent,
    MessageType,
    SendResult,
    cache_media_bytes,
)
from encre_agent.gateway.platforms.connector_common import BasePlatformConnector, apply_yaml_env_fields

from .whatsapp_common import WhatsAppBehaviorMixin

logger = logging.getLogger(__name__)

DEFAULT_API_VERSION = "v27.0"
WEBHOOK_PATH = "/webhook"
MAX_WEBHOOK_BODY_BYTES = 2 * 1024 * 1024


def check_whatsapp_requirements() -> bool:
    """Report whether the WhatsApp Cloud API dependencies are importable.

    ``httpx`` and ``aiohttp`` are imported at module scope and declared in the
    plugin dependencies, so reaching this function means they loaded.

    Returns:
        ``True`` unconditionally; credentials are validated in ``connect``.
    """
    return True


def _resolve_setting(extra: Dict[str, Any], extra_key: str, env_key: str, default: str = "") -> str:
    """Resolve a WhatsApp setting from ``config.extra`` then the environment.

    Args:
        extra: The adapter's ``config.extra`` mapping.
        extra_key: Connector UI / config.yaml field name.
        env_key: Vendor environment variable fallback.
        default: Value returned when neither source is set.

    Returns:
        The trimmed setting value, or ``default``.
    """
    value = extra.get(extra_key)
    if value is None or str(value).strip() == "":
        value = os.getenv(env_key, default)
    return str(value or default).strip()


def validate_config(config: PlatformConfig) -> bool:
    """Report whether the WhatsApp Cloud API credentials are complete.

    The webhook needs the verify token for Meta's GET challenge and the app
    secret for ``X-Hub-Signature-256`` validation, so all four credentials are
    required before the adapter is started.

    Args:
        config: Platform configuration whose ``extra`` carries UI fields.

    Returns:
        ``True`` when phone number id, access token, verify token, and app
        secret all resolve from ``config.extra`` or the environment.
    """
    extra = getattr(config, "extra", {}) or {}
    return bool(
        _resolve_setting(extra, "phone_number_id", "WHATSAPP_PHONE_NUMBER_ID")
        and _resolve_setting(extra, "access_token", "WHATSAPP_ACCESS_TOKEN")
        and _resolve_setting(extra, "verify_token", "WHATSAPP_VERIFY_TOKEN")
        and _resolve_setting(extra, "app_secret", "WHATSAPP_APP_SECRET")
    )


def _apply_yaml_config(yaml_cfg: dict, whatsapp_cfg: dict) -> dict | None:
    """Translate ``config.yaml`` ``whatsapp:`` keys into ``WHATSAPP_*`` env vars.

    Environment variables always take precedence over YAML.
    """
    apply_yaml_env_fields(
        whatsapp_cfg,
        (
            ("dm_policy", "WHATSAPP_DM_POLICY", "strip"),
            ("allow_from", "WHATSAPP_ALLOWED_USERS", "csv"),
            ("reply_prefix", "WHATSAPP_REPLY_PREFIX", "strip"),
        ),
    )
    return None


class WhatsAppAdapter(WhatsAppBehaviorMixin, BasePlatformConnector, BasePlatformAdapter):
    """WhatsApp Cloud API adapter with webhook intake and Graph API delivery."""

    splits_long_messages = True
    SUPPORTS_MESSAGE_EDITING = False
    MAX_MESSAGE_LENGTH = 4096
    _SPLIT_THRESHOLD = 3000

    def __init__(self, config: PlatformConfig):
        """Initialise Cloud API credentials, webhook settings and policy state.

        Args:
            config: Per-platform config; ``config.extra`` takes precedence over
                the ``WHATSAPP_*`` environment variables.
        """
        super().__init__(config, Platform.WHATSAPP)
        extra = config.extra or {}

        self._phone_number_id = _resolve_setting(extra, "phone_number_id", "WHATSAPP_PHONE_NUMBER_ID")
        self._access_token = _resolve_setting(extra, "access_token", "WHATSAPP_ACCESS_TOKEN")
        self._verify_token = _resolve_setting(extra, "verify_token", "WHATSAPP_VERIFY_TOKEN")
        self._app_secret = _resolve_setting(extra, "app_secret", "WHATSAPP_APP_SECRET")
        self._api_version = _resolve_setting(extra, "api_version", "WHATSAPP_API_VERSION", DEFAULT_API_VERSION)
        self._webhook_host = _resolve_setting(extra, "webhook_host", "WHATSAPP_WEBHOOK_HOST", "0.0.0.0")
        try:
            self._webhook_port = int(_resolve_setting(extra, "webhook_port", "WHATSAPP_WEBHOOK_PORT", "8090"))
        except ValueError:
            self._webhook_port = 8090

        self._reply_prefix: Optional[str] = config.extra.get("reply_prefix")
        self._dm_policy = str(config.extra.get("dm_policy") or os.getenv("WHATSAPP_DM_POLICY", "pairing")).strip().lower()
        self._allow_from = self._coerce_list(extra.get("allow_from") or os.getenv("WHATSAPP_ALLOWED_USERS", ""))

        self._dedup = MessageDeduplicator(max_size=2000)
        self._http: Optional[httpx.AsyncClient] = None
        self._runner: Optional[web.AppRunner] = None
        self._site: Optional[web.TCPSite] = None
        self._pending_text_batches: Dict[str, MessageEvent] = {}
        self._pending_text_batch_tasks: Dict[str, asyncio.Task] = {}
        self._text_batch_delay_seconds = self._coerce_float_extra("text_batch_delay_seconds", 2.0)
        self._text_batch_split_delay_seconds = self._coerce_float_extra("text_batch_split_delay_seconds", 5.0)

    # ------------------------------------------------------------------ lifecycle
    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Start the webhook server and verify Cloud API credentials.

        Args:
            is_reconnect: Whether this call is part of a reconnect attempt.

        Returns:
            ``True`` when the webhook server is listening.
        """
        if not all((self._phone_number_id, self._access_token, self._verify_token, self._app_secret)):
            logger.warning(
                "[%s] Missing WhatsApp Cloud API credentials (phone_number_id / access_token / verify_token / app_secret)",
                self.name,
            )
            self._set_fatal_error(
                "whatsapp_cloud_missing_credentials",
                "WhatsApp Cloud API requires phone_number_id, access_token, verify_token, and app_secret.",
                retryable=False,
            )
            return False

        self._http = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0, connect=10.0),
            follow_redirects=False,
        )

        app = web.Application(client_max_size=MAX_WEBHOOK_BODY_BYTES)
        app.router.add_get(WEBHOOK_PATH, self._handle_verify)
        app.router.add_post(WEBHOOK_PATH, self._handle_webhook)
        self._runner = web.AppRunner(app, access_log=None)
        await self._runner.setup()
        self._site = web.TCPSite(self._runner, self._webhook_host, self._webhook_port)
        await self._site.start()
        self._mark_connected()
        logger.info(
            "[%s] WhatsApp Cloud API webhook listening on %s:%s%s",
            self.name,
            self._webhook_host,
            self._webhook_port,
            WEBHOOK_PATH,
        )
        return True

    async def disconnect(self) -> None:
        """Stop the webhook server and close the HTTP client."""
        await self._cancel_background_tasks()
        for task in self._pending_text_batch_tasks.values():
            if not task.done():
                task.cancel()
        self._pending_text_batches.clear()
        self._pending_text_batch_tasks.clear()

        if self._site is not None:
            await self._site.stop()
            self._site = None
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None
        if self._http is not None:
            await self._http.aclose()
            self._http = None
        self._mark_disconnected()
        logger.info("[%s] WhatsApp adapter disconnected", self.name)

    # ------------------------------------------------------------------ webhook
    async def _handle_verify(self, request: web.Request) -> web.Response:
        """Answer Meta's webhook verification challenge."""
        query = request.rel_url.query
        mode = query.get("hub.mode", "")
        token = query.get("hub.verify_token", "")
        challenge = query.get("hub.challenge", "")
        if mode == "subscribe" and self._verify_token and hmac.compare_digest(token, self._verify_token):
            return web.Response(text=challenge)
        logger.warning("[%s] Webhook verification rejected (mode=%s)", self.name, mode)
        return web.Response(status=403, text="Verification failed")

    async def _handle_webhook(self, request: web.Request) -> web.Response:
        """Validate a signed webhook call and dispatch inbound messages."""
        raw_body = await request.read()
        signature = request.headers.get("X-Hub-Signature-256", "")
        if self._app_secret:
            expected = "sha256=" + hmac.new(self._app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(signature, expected):
                logger.warning("[%s] Rejected webhook with invalid signature", self.name)
                return web.Response(status=403, text="Invalid signature")
        else:
            logger.warning("[%s] WHATSAPP_APP_SECRET is unset; webhook signature not verified", self.name)

        try:
            payload = await request.json()
        except Exception:
            return web.Response(status=400, text="Invalid JSON")

        # Acknowledge immediately: Meta retries non-2xx webhooks aggressively.
        self._spawn_task(self._process_webhook(payload), name="whatsapp-webhook")
        return web.Response(status=200, text="EVENT_RECEIVED")

    async def _process_webhook(self, payload: Dict[str, Any]) -> None:
        """Parse one Cloud API webhook payload into gateway events."""
        if str(payload.get("object") or "") != "whatsapp_business_account":
            return
        for entry in payload.get("entry") or []:
            for change in entry.get("changes") or []:
                if change.get("field") != "messages":
                    continue
                value = change.get("value") or {}
                contacts = {
                    str(c.get("wa_id") or ""): str((c.get("profile") or {}).get("name") or "")
                    for c in value.get("contacts") or []
                    if isinstance(c, dict)
                }
                for message in value.get("messages") or []:
                    if isinstance(message, dict):
                        await self._on_message(message, contacts)

    async def _on_message(self, message: Dict[str, Any], contacts: Dict[str, str]) -> None:
        """Normalise one inbound WhatsApp message and hand it to the gateway."""
        msg_id = str(message.get("id") or "")
        sender_id = str(message.get("from") or "")
        if not sender_id:
            return
        if msg_id and self._dedup.is_duplicate(msg_id):
            return

        msg_type = str(message.get("type") or "text")
        text, media_specs = self._extract_message_content(message, msg_type)
        if not text and not media_specs:
            return

        if not self._is_dm_intake_allowed(sender_id):
            return

        media_urls: list[str] = []
        media_types: list[str] = []
        media_kinds: list[str] = []
        for spec in media_specs:
            try:
                data = await self._download_media(str(spec.get("id") or ""))
                if not data:
                    continue
                filename = str(spec.get("filename") or f"{spec.get('kind', 'media')}")
                mime = str(spec.get("mime_type") or "")
                cached = cache_media_bytes(data, filename=filename, mime_type=mime)
                if cached:
                    media_urls.append(cached.path)
                    media_types.append(cached.media_type)
                    media_kinds.append(cached.kind)
            except Exception as exc:
                logger.warning("[%s] Failed to download WhatsApp media: %s", self.name, exc)

        if "document" in media_kinds:
            event_type = MessageType.DOCUMENT
        elif "image" in media_kinds:
            event_type = MessageType.PHOTO
        elif "video" in media_kinds:
            event_type = MessageType.VIDEO
        elif "audio" in media_kinds:
            event_type = MessageType.AUDIO
        else:
            event_type = MessageType.TEXT

        user_name = contacts.get(sender_id, "")
        source = self.build_source(
            chat_id=sender_id,
            chat_name=user_name or sender_id,
            chat_type="dm",
            user_id=sender_id,
            user_name=user_name,
        )
        event = MessageEvent(
            text=text,
            source=source,
            message_type=event_type,
            media_urls=media_urls,
            media_types=media_types,
            message_id=msg_id,
        )
        if event_type == MessageType.TEXT and self._text_batch_delay_seconds > 0:
            self._enqueue_text_event(event)
        else:
            await self.handle_message(event)

    @staticmethod
    def _extract_message_content(message: Dict[str, Any], msg_type: str) -> tuple[str, list[dict]]:
        """Return ``(text, media_specs)`` for a Cloud API message object."""
        media_specs: list[dict] = []
        text = ""
        if msg_type == "text":
            text = str((message.get("text") or {}).get("body") or "")
        elif msg_type == "button":
            text = str((message.get("button") or {}).get("text") or "")
        elif msg_type == "interactive":
            interactive = message.get("interactive") or {}
            reply = interactive.get("button_reply") or interactive.get("list_reply") or {}
            text = str(reply.get("title") or reply.get("id") or "")
        elif msg_type == "location":
            loc = message.get("location") or {}
            name = str(loc.get("name") or "").strip()
            address = str(loc.get("address") or "").strip()
            lat = loc.get("latitude")
            lon = loc.get("longitude")
            label = " — ".join(part for part in (name, address) if part)
            text = f"[Location] {label} ({lat}, {lon})" if label else f"[Location] ({lat}, {lon})"
        elif msg_type == "contacts":
            names = []
            for contact in message.get("contacts") or []:
                formatted = str(((contact.get("name") or {}).get("formatted_name")) or "").strip()
                if formatted:
                    names.append(formatted)
            text = "[Contacts] " + ", ".join(names) if names else ""
        elif msg_type in {"image", "video", "audio", "voice", "document", "sticker"}:
            container_key = "audio" if msg_type == "voice" else msg_type
            container = message.get(container_key) or message.get(msg_type) or {}
            kind = {
                "image": "image",
                "sticker": "image",
                "video": "video",
                "audio": "audio",
                "voice": "audio",
                "document": "document",
            }.get(msg_type, "document")
            if container.get("id"):
                media_specs.append(
                    {
                        "id": container.get("id"),
                        "kind": kind,
                        "mime_type": container.get("mime_type") or "",
                        "filename": container.get("filename") or "",
                    }
                )
            text = str(container.get("caption") or "")
        return text.strip(), media_specs

    async def _download_media(self, media_id: str) -> Optional[bytes]:
        """Resolve a Cloud API media id and download its bytes."""
        if not media_id or self._http is None:
            return None
        base = f"https://graph.facebook.com/{self._api_version}"
        headers = {"Authorization": f"Bearer {self._access_token}"}
        info_resp = await self._http.get(f"{base}/{media_id}", headers=headers)
        if info_resp.status_code >= 400:
            logger.warning(
                "[%s] Media lookup failed [%s]: %s",
                self.name,
                info_resp.status_code,
                info_resp.text[:200],
            )
            return None
        info = info_resp.json()
        url = str(info.get("url") or "")
        if not url:
            return None
        data_resp = await self._http.get(url, headers=headers)
        if data_resp.status_code >= 400:
            logger.warning("[%s] Media download failed [%s]", self.name, data_resp.status_code)
            return None
        return data_resp.content

    # ------------------------------------------------------------------ outbound
    async def _post_message(self, payload: Dict[str, Any]) -> SendResult:
        """POST one message payload to the Cloud API messages endpoint."""
        if not self._running or self._http is None:
            return SendResult(success=False, error="Not connected", retryable=True)
        url = f"https://graph.facebook.com/{self._api_version}/{self._phone_number_id}/messages"
        headers = {"Authorization": f"Bearer {self._access_token}"}
        last_error = ""
        for attempt in range(2):
            try:
                response = await self._http.post(url, json=payload, headers=headers)
            except httpx.TimeoutException as exc:
                last_error = f"WhatsApp API timeout: {exc}"
                if attempt == 0:
                    await asyncio.sleep(1.0)
                    continue
                return SendResult(success=False, error=last_error, retryable=True)
            except httpx.HTTPError as exc:
                return SendResult(success=False, error=f"WhatsApp API request failed: {exc}", retryable=True)

            try:
                body = response.json()
            except Exception:
                body = {}
            if response.status_code == 429 or response.status_code >= 500:
                last_error = f"WhatsApp API error [{response.status_code}]: {body or response.text[:200]}"
                if attempt == 0:
                    await asyncio.sleep(1.5)
                    continue
                return SendResult(success=False, error=last_error, retryable=True)
            if response.status_code >= 400:
                detail = body.get("error", body) if isinstance(body, dict) else body
                return SendResult(success=False, error=f"WhatsApp API error [{response.status_code}]: {detail}")
            messages = body.get("messages") if isinstance(body, dict) else None
            message_id = str(messages[0].get("id") or "") if messages else ""
            return SendResult(success=True, message_id=message_id, raw=body)
        return SendResult(success=False, error=last_error or "WhatsApp API send failed")

    async def _upload_media(self, file_path: str, mime_type: str) -> tuple[Optional[str], str]:
        """Upload a local file to the Cloud API media endpoint."""
        if self._http is None:
            return None, "Not connected"
        if not os.path.isfile(file_path):
            return None, f"File not found: {file_path}"
        url = f"https://graph.facebook.com/{self._api_version}/{self._phone_number_id}/media"
        headers = {"Authorization": f"Bearer {self._access_token}"}
        filename = os.path.basename(file_path)
        try:
            with open(file_path, "rb") as handle:
                files = {"file": (filename, handle, mime_type or "application/octet-stream")}
                response = await self._http.post(
                    url,
                    headers=headers,
                    data={"messaging_product": "whatsapp", "type": mime_type or "application/octet-stream"},
                    files=files,
                )
        except OSError as exc:
            return None, f"Failed to read file: {exc}"
        except httpx.HTTPError as exc:
            return None, f"Media upload failed: {exc}"
        if response.status_code >= 400:
            return None, f"Media upload error [{response.status_code}]: {response.text[:200]}"
        media_id = str((response.json() or {}).get("id") or "")
        return (media_id or None), ("" if media_id else "Media upload returned no id")

    async def _send_media(
        self,
        chat_id: str,
        kind: str,
        *,
        media_id: Optional[str] = None,
        link: Optional[str] = None,
        caption: Optional[str] = None,
        filename: Optional[str] = None,
        reply_to: Optional[str] = None,
    ) -> SendResult:
        """Send an image/video/audio/document message by id or link."""
        if not media_id and not link:
            return SendResult(success=False, error="No media source available")
        media_obj: Dict[str, Any] = {}
        if media_id:
            media_obj["id"] = media_id
        else:
            media_obj["link"] = link
        if caption and kind != "audio":
            media_obj["caption"] = self._sanitize_outbound_text(caption)
        if filename and kind == "document":
            media_obj["filename"] = filename
        payload: Dict[str, Any] = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": chat_id,
            "type": kind,
            kind: media_obj,
        }
        if reply_to:
            payload["context"] = {"message_id": reply_to}
        return await self._post_message(payload)

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send markdown text via WhatsApp Cloud API, splitting long messages."""
        del metadata
        if not content:
            return SendResult(success=True, message_id="")
        prefix = self._effective_reply_prefix()
        formatted = self.format_message(self._sanitize_outbound_text(content))
        if prefix:
            formatted = f"{prefix}{formatted}"
        chunks = self.truncate_message(formatted, self._outgoing_chunk_limit())
        last_result = SendResult(success=True, message_id="")
        for index, chunk in enumerate(chunks):
            payload: Dict[str, Any] = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": chat_id,
                "type": "text",
                "text": {"body": chunk, "preview_url": True},
            }
            if reply_to and index == 0:
                payload["context"] = {"message_id": reply_to}
            last_result = await self._post_message(payload)
            if not last_result.success:
                return last_result
        return last_result

    async def edit_message(
        self,
        chat_id: str,
        message_id: str,
        content: str,
        *,
        finalize: bool = False,
    ) -> SendResult:
        """Cloud API has no message editing; buffering is handled by gateway."""
        del chat_id, message_id, content, finalize
        return SendResult(success=False, error="WhatsApp Cloud API does not support editing")

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an image from a public URL or a local file path."""
        del metadata
        parsed = urlparse(image_url or "")
        if parsed.scheme in {"http", "https"}:
            return await self._send_media(chat_id, "image", link=image_url, caption=caption, reply_to=reply_to)
        return await self.send_image_file(chat_id, image_url, caption, reply_to)

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Upload and send a local image file."""
        del kwargs
        mime = mimetypes.guess_type(image_path)[0] or "image/jpeg"
        media_id, error = await self._upload_media(image_path, mime)
        if not media_id:
            return SendResult(success=False, error=error)
        return await self._send_media(chat_id, "image", media_id=media_id, caption=caption, reply_to=reply_to)

    async def send_video(
        self,
        chat_id: str,
        video_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Upload and send a local video file."""
        del kwargs
        mime = mimetypes.guess_type(video_path)[0] or "video/mp4"
        media_id, error = await self._upload_media(video_path, mime)
        if not media_id:
            return SendResult(success=False, error=error)
        return await self._send_media(chat_id, "video", media_id=media_id, caption=caption, reply_to=reply_to)

    async def send_voice(
        self,
        chat_id: str,
        audio_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Upload and send a local audio file as a WhatsApp audio message."""
        del kwargs, caption
        mime = mimetypes.guess_type(audio_path)[0] or "audio/ogg"
        media_id, error = await self._upload_media(audio_path, mime)
        if not media_id:
            return SendResult(success=False, error=error)
        return await self._send_media(chat_id, "audio", media_id=media_id, reply_to=reply_to)

    async def send_document(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Upload and send a local document with optional caption and filename."""
        del kwargs
        mime = mimetypes.guess_type(file_path)[0] or "application/octet-stream"
        media_id, error = await self._upload_media(file_path, mime)
        if not media_id:
            return SendResult(success=False, error=error)
        return await self._send_media(
            chat_id,
            "document",
            media_id=media_id,
            caption=caption,
            filename=file_name or os.path.basename(file_path),
            reply_to=reply_to,
        )

    async def send_poll(
        self,
        chat_id: str,
        question: str,
        options: list[str],
        *,
        selectable_count: int = 1,
    ) -> SendResult:
        """Send a multiple-choice question as a WhatsApp interactive list.

        Cloud API has no native poll message; interactive list messages carry
        up to 10 rows and return the selected title as inbound text, which the
        gateway clarify intercept already understands.
        """
        clean = [str(option).strip() for option in (options or []) if str(option).strip()]
        if selectable_count != 1 or not (2 <= len(clean) <= 10):
            return SendResult(
                success=False,
                error="WhatsApp interactive lists support 2-10 single-choice options",
            )
        rows = [
            {
                "id": f"opt_{index}",
                "title": option[:24],
                "description": option[:72] if len(option) > 24 else "",
            }
            for index, option in enumerate(clean)
        ]
        payload: Dict[str, Any] = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": chat_id,
            "type": "interactive",
            "interactive": {
                "type": "list",
                "header": {"type": "text", "text": "选择"},
                "body": {"text": self._sanitize_outbound_text(question)[:1024]},
                "action": {
                    "button": "选择",
                    "sections": [{"title": "选项", "rows": rows}],
                },
            },
        }
        return await self._post_message(payload)

    async def send_clarify(
        self,
        chat_id: str,
        question: str,
        choices: Optional[list],
        clarify_id: str,
        session_key: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Render a clarify question as an interactive list, else text fallback."""
        clean = [str(choice).strip() for choice in (choices or []) if str(choice).strip()]
        if 2 <= len(clean) <= 10:
            result = await self.send_poll(chat_id, str(question or "").strip(), clean)
            if result.success:
                return result
            logger.warning(
                "[%s] Interactive clarify failed (%s); falling back to text",
                self.name,
                result.error,
            )
        return await super().send_clarify(
            chat_id=chat_id,
            question=question,
            choices=choices,
            clarify_id=clarify_id,
            session_key=session_key,
            metadata=metadata,
        )

    async def send_location(
        self,
        chat_id: str,
        latitude: float,
        longitude: float,
        *,
        name: Optional[str] = None,
        address: Optional[str] = None,
        reply_to: Optional[str] = None,
    ) -> SendResult:
        """Send a WhatsApp location message."""
        location: Dict[str, Any] = {"latitude": latitude, "longitude": longitude}
        if name:
            location["name"] = name
        if address:
            location["address"] = address
        payload: Dict[str, Any] = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": chat_id,
            "type": "location",
            "location": location,
        }
        if reply_to:
            payload["context"] = {"message_id": reply_to}
        return await self._post_message(payload)

    async def send_typing(self, chat_id: str, metadata=None) -> None:
        """Cloud API exposes no typing indicator; no-op."""
        del chat_id, metadata

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Return minimal chat metadata for a WhatsApp wa_id."""
        return {"name": chat_id, "type": "dm", "participants": [chat_id]}
