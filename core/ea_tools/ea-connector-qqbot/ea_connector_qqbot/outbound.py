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

"""Outbound text and media delivery mixin for ``QQAdapter``."""

import asyncio




import time

import uuid


from pathlib import Path

from typing import Any, Dict, Optional

from urllib.parse import urlparse


from encre_agent.gateway.platforms.connector_common import (
    exponential_backoff,
    strip_stream_cursor,
)

from encre.pluginapi.gateway import (
    SendResult,
)


from .chunked_upload import (
    UploadDailyLimitExceededError,
    UploadFileTooLargeError,
)

from .constants import (
    MEDIA_TYPE_FILE,
    MEDIA_TYPE_IMAGE,
    MEDIA_TYPE_VIDEO,
    MEDIA_TYPE_VOICE,
    MSG_TYPE_INPUT_NOTIFY,
    MSG_TYPE_MEDIA,
)

from encre.pluginapi.system import get_logger
from .keyboards import (
    InlineKeyboard,
)


logger = get_logger(__name__)


class _QQOutboundMixin:
    """Outbound text and media delivery mixin for ``QQAdapter``."""

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a text or markdown message to a QQ user or group.

        Processing pipeline:
            1. Check connection status -- wait up to 15s for reconnection.
            2. Format content via ``format_message()`` (plain text with markdown syntax).
            3. Truncate to ``MAX_MESSAGE_LENGTH`` and split into chunks.
            4. Send each chunk sequentially via ``_send_chunk()`` with retry.
            5. Only the first chunk uses ``reply_to``; subsequent chunks are standalone.

        Args:
            chat_id: Target chat ID (openid for C2C, group_openid for groups).
            content: Message text content (may contain markdown formatting).
            reply_to: Message ID to reply to (only applied to first chunk).
            metadata: Unused by QQ adapter (kept for interface compatibility).

        Returns:
            SendResult with success status and assigned message ID.
        """
        del metadata

        # Wait for reconnection if WebSocket is down (up to 15 seconds).
        if not self.is_connected:
            if not await self._wait_for_reconnection():
                return SendResult(success=False, error="Not connected", retryable=True)

        # Skip empty messages -- treat as success (no-op).
        if not content or not content.strip():
            return SendResult(success=True)

        formatted = self.format_message(content)
        chunks = self.truncate_message(formatted, self.MAX_MESSAGE_LENGTH)

        last_result = SendResult(success=False, error="No chunks")
        for chunk in chunks:
            last_result = await self._send_chunk(chat_id, chunk, reply_to)
            if not last_result.success:
                return last_result
            # Only reply_to the first chunk
            reply_to = None
        return last_result

    async def _send_chunk(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
    ) -> SendResult:
        """Send a single chunk with retry + exponential backoff.

        Guesses the chat type from ``_chat_type_map``, then dispatches to the
        appropriate send method (C2C / group / guild). Retries transient errors
        up to 3 times with exponential backoff (1s, 2s, 4s). Permanent errors
        (invalid, forbidden, not found) are not retried.

        Args:
            chat_id: Target chat ID.
            content: Message text (single chunk, already truncated).
            reply_to: Message ID to reply to.

        Returns:
            SendResult with success status and assigned message ID.
        """
        last_exc: Optional[Exception] = None
        chat_type = self._guess_chat_type(chat_id)

        for attempt in range(3):
            try:
                if chat_type == "c2c":
                    return await self._send_c2c_text(chat_id, content, reply_to)
                elif chat_type == "group":
                    return await self._send_group_text(chat_id, content, reply_to)
                elif chat_type == "guild":
                    return await self._send_guild_text(chat_id, content, reply_to)
                else:
                    return SendResult(success=False, error=f"Unknown chat type for {chat_id}")
            except Exception as exc:
                last_exc = exc
                err = str(exc).lower()
                # Permanent errors -- don't retry (invalid, forbidden, not found, bad request).
                if any(k in err for k in ("invalid", "forbidden", "not found", "bad request")):
                    break
                # Transient -- back off and retry with exponential delay.
                if attempt < 2:
                    delay = exponential_backoff(attempt, base=1.0)
                    logger.warning(
                        '%s send retry %d/3 after %.1fs: %s',
                        self._log_tag,
                        attempt + 1,
                        delay,
                        exc,
                    )
                    await asyncio.sleep(delay)

        error_msg = str(last_exc) if last_exc else "Unknown error"
        logger.error('%s Send failed: %s', self._log_tag, error_msg)
        retryable = not any(k in error_msg.lower() for k in ("invalid", "forbidden", "not found"))
        return SendResult(success=False, error=error_msg, retryable=retryable)

    async def send_stream_start(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Open a native QQ C2C stream via the official ``stream_messages`` API.

        Falls back to a regular send for group/guild chats, missing passive
        reply ids, or any API failure.
        """
        del metadata
        if self._guess_chat_type(chat_id) != "c2c" or not reply_to:
            return await self.send(chat_id, content, reply_to=reply_to)
        if not self.is_connected and not await self._wait_for_reconnection():
            return SendResult(success=False, error="Not connected", retryable=True)
        if len(content) > self.MAX_MESSAGE_LENGTH:
            return await self.send(chat_id, content, reply_to=reply_to)

        msg_seq = self._next_msg_seq(reply_to)
        body = {
            "input_mode": "replace",
            "input_state": 1,
            "index": 0,
            "content_type": "markdown",
            "content_raw": strip_stream_cursor(content),
            "msg_id": reply_to,
            "msg_seq": msg_seq,
        }
        try:
            data = await self._api_request("POST", f"/v2/users/{chat_id}/stream_messages", body)
        except Exception as exc:
            logger.warning('%s Stream start failed (%s); falling back to text send', self._log_tag, exc)
            return await self.send(chat_id, content, reply_to=reply_to)
        stream_id = str(data.get("id", "")) or uuid.uuid4().hex
        self._streams[stream_id] = {
            "chat_id": chat_id,
            "msg_id": reply_to,
            "msg_seq": msg_seq,
            "index": 0,
        }
        return SendResult(success=True, message_id=stream_id, raw=data)

    async def edit_message(
        self,
        chat_id: str,
        message_id: str,
        content: str,
        *,
        finalize: bool = False,
    ) -> SendResult:
        """Append the next QQ C2C stream frame, closing it on ``finalize``."""
        state = self._streams.get(message_id)
        if not state:
            if finalize:
                return SendResult(success=False, error="Message is not an active QQ stream")
            return SendResult(success=True, message_id=message_id)
        if state["chat_id"] != chat_id:
            return SendResult(success=False, error="QQ stream chat mismatch")
        if len(content) > self.MAX_MESSAGE_LENGTH:
            return SendResult(success=False, error="Final stream content exceeds QQ length limit")

        state["index"] += 1
        body = {
            "input_mode": "replace",
            "input_state": 10 if finalize else 1,
            "index": state["index"],
            "content_type": "markdown",
            "content_raw": strip_stream_cursor(content),
            "msg_id": state["msg_id"],
            "stream_msg_id": message_id,
            "msg_seq": state["msg_seq"],
        }
        try:
            data = await self._api_request("POST", f"/v2/users/{chat_id}/stream_messages", body)
        except Exception as exc:
            if finalize:
                self._streams.pop(message_id, None)
            return SendResult(success=False, error=str(exc))
        if finalize:
            self._streams.pop(message_id, None)
        return SendResult(success=True, message_id=message_id, raw=data)

    async def _send_c2c_text(
        self,
        openid: str,
        content: str,
        reply_to: Optional[str] = None,
        keyboard: Optional[InlineKeyboard] = None,
    ) -> SendResult:
        """Send text to a C2C user via REST API.

        :param keyboard: Optional inline keyboard attached to the message.
        """
        body = self._build_text_body(content, reply_to)
        if reply_to:
            body["msg_id"] = reply_to
        if keyboard is not None:
            body["keyboard"] = keyboard.to_dict()

        data = await self._api_request("POST", f"/v2/users/{openid}/messages", body)
        msg_id = str(data.get("id", uuid.uuid4().hex[:12]))
        return SendResult(success=True, message_id=msg_id, raw=data)

    async def _send_group_text(
        self,
        group_openid: str,
        content: str,
        reply_to: Optional[str] = None,
        keyboard: Optional[InlineKeyboard] = None,
    ) -> SendResult:
        """Send text to a group via REST API.

        :param keyboard: Optional inline keyboard attached to the message.
        """
        body = self._build_text_body(content, reply_to)
        if reply_to:
            body["msg_id"] = reply_to
        if keyboard is not None:
            body["keyboard"] = keyboard.to_dict()

        data = await self._api_request("POST", f"/v2/groups/{group_openid}/messages", body)
        msg_id = str(data.get("id", uuid.uuid4().hex[:12]))
        return SendResult(success=True, message_id=msg_id, raw=data)

    async def _send_guild_text(self, channel_id: str, content: str, reply_to: Optional[str] = None) -> SendResult:
        """Send text to a guild channel via REST API."""
        body: Dict[str, Any] = {"content": content[: self.MAX_MESSAGE_LENGTH]}
        if reply_to:
            body["msg_id"] = reply_to

        data = await self._api_request("POST", f"/channels/{channel_id}/messages", body)
        msg_id = str(data.get("id", uuid.uuid4().hex[:12]))
        return SendResult(success=True, message_id=msg_id, raw=data)

    async def _send_media(
        self,
        chat_id: str,
        media_source: str,
        file_type: int,
        kind: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        file_name: Optional[str] = None,
    ) -> SendResult:
        """Upload media and send as a native message.

        Upload strategy depends on the source type:

        - **HTTP(S) URLs** -> single ``POST /v2/{users|groups}/{id}/files``
          with ``url=...``. The QQ platform fetches the URL directly; fastest
          path when the source is already hosted.
        - **Local files** -> three-step chunked upload (prepare / PUT parts /
          complete). Handles files up to the platform's ~100 MB per-file limit
          without the ~10 MB inline-base64 cap.

        Args:
            chat_id: Target chat ID (openid or group_openid).
            media_source: Local file path or HTTP(S) URL.
            file_type: Media type constant (MEDIA_TYPE_IMAGE, VIDEO, VOICE, FILE).
            kind: Human-readable media kind label ("image", "video", etc.).
            caption: Optional text caption accompanying the media.
            reply_to: Message ID to reply to.
            file_name: Optional display name for documents.

        Returns:
            SendResult with success status, message ID, and raw API response.

        Special exceptions:
            UploadDailyLimitExceededError -- daily quota hit (non-retryable).
            UploadFileTooLargeError -- file exceeds platform per-file limit.
        """
        # Wait for reconnection if WebSocket is down.
        if not self.is_connected:
            if not await self._wait_for_reconnection():
                return SendResult(success=False, error="Not connected", retryable=True)

        # Guild channels don't support native media upload via this path.
        chat_type = self._guess_chat_type(chat_id)
        if chat_type == "guild":
            return SendResult(
                success=False,
                error="Guild media send not supported via this path",
            )

        try:
            if self._is_url(media_source):
                # URL upload -- let the platform fetch it directly.
                resolved_name = file_name or Path(urlparse(media_source).path).name or "media"
                upload = await self._upload_media(
                    chat_type,
                    chat_id,
                    file_type,
                    url=media_source,
                    srv_send_msg=False,
                    file_name=resolved_name if file_type == MEDIA_TYPE_FILE else None,
                )
            else:
                # Local file -- chunked upload (prepare / PUT parts / complete).
                resolved_name, upload = await self._upload_local_file(
                    chat_type,
                    chat_id,
                    media_source,
                    file_type,
                    file_name,
                )

            file_info = upload.get("file_info") or (upload.get("data", {}) or {}).get("file_info")
            if not file_info:
                return SendResult(
                    success=False,
                    error=f"Upload returned no file_info: {upload}",
                )

            # Build and send the RichMedia message with the uploaded file.
            msg_seq = self._next_msg_seq(reply_to or chat_id)
            body: Dict[str, Any] = {
                "msg_type": MSG_TYPE_MEDIA,
                "media": {"file_info": file_info},
                "msg_seq": msg_seq,
            }
            if caption:
                body["content"] = caption[: self.MAX_MESSAGE_LENGTH]
            if reply_to:
                body["msg_id"] = reply_to

            send_data = await self._api_request(
                "POST",
                (f"/v2/users/{chat_id}/messages" if chat_type == "c2c" else f"/v2/groups/{chat_id}/messages"),
                body,
            )
            return SendResult(
                success=True,
                message_id=str(send_data.get("id", uuid.uuid4().hex[:12])),
                raw=send_data,
            )
        except UploadDailyLimitExceededError as exc:
            # Non-retryable: daily quota hit. Give the caller actionable text
            # so the model can compose a helpful reply.
            logger.warning(
                '%s Daily upload limit exceeded for %s (%s)',
                self._log_tag,
                exc.file_name,
                exc.file_size_human,
            )
            return SendResult(
                success=False,
                error=(f"QQ daily upload limit exceeded for {exc.file_name!r} ({exc.file_size_human}). Retry tomorrow."),
                retryable=False,
            )
        except UploadFileTooLargeError as exc:
            logger.warning(
                '%s File too large: %s (%s, platform limit %s)',
                self._log_tag,
                exc.file_name,
                exc.file_size_human,
                exc.limit_human,
            )
            return SendResult(
                success=False,
                error=(f"{exc.file_name!r} ({exc.file_size_human}) exceeds the QQ per-file upload limit ({exc.limit_human})."),
                retryable=False,
            )
        except Exception as exc:
            logger.error('%s Media send failed: %s', self._log_tag, exc)
            return SendResult(success=False, error=str(exc))

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an image natively via QQ Bot API upload.

        Attempts native media upload first; if that fails and the source is a
        URL, falls back to sending the URL as plain text.

        Args:
            chat_id: Target chat ID.
            image_url: Local file path or HTTP(S) URL of the image.
            caption: Optional caption text.
            reply_to: Message ID to reply to.
            metadata: Unused (kept for interface compatibility).

        Returns:
            SendResult -- success if native upload works, or fallback text sent.
        """
        del metadata

        result = await self._send_media(chat_id, image_url, MEDIA_TYPE_IMAGE, "image", caption, reply_to)
        # If native upload succeeded or source is not a URL, return result directly.
        if result.success or not self._is_url(image_url):
            return result

        # Fallback to text URL when native upload fails.
        logger.warning(
            '%s Image send failed, falling back to text: %s',
            self._log_tag,
            result.error,
        )
        fallback = f"{caption}\n{image_url}" if caption else image_url
        return await self.send(chat_id=chat_id, content=fallback, reply_to=reply_to)

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send a local image file natively via QQ Bot API.

        Args:
            chat_id: Target chat ID.
            image_path: Local filesystem path to the image file.
            caption: Optional caption text.
            reply_to: Message ID to reply to.
            **kwargs: Unused (kept for interface compatibility).

        Returns:
            SendResult with success status and assigned message ID.
        """
        del kwargs
        return await self._send_media(chat_id, image_path, MEDIA_TYPE_IMAGE, "image", caption, reply_to)

    async def send_voice(
        self,
        chat_id: str,
        audio_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send a voice message natively via QQ Bot API.

        Args:
            chat_id: Target chat ID.
            audio_path: Local filesystem path to the audio file (.silk, .amr, etc.).
            caption: Optional caption text.
            reply_to: Message ID to reply to.
            **kwargs: Unused (kept for interface compatibility).

        Returns:
            SendResult with success status and assigned message ID.
        """
        del kwargs
        return await self._send_media(chat_id, audio_path, MEDIA_TYPE_VOICE, "voice", caption, reply_to)

    async def send_video(
        self,
        chat_id: str,
        video_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send a video natively via QQ Bot API.

        Args:
            chat_id: Target chat ID.
            video_path: Local filesystem path to the video file.
            caption: Optional caption text.
            reply_to: Message ID to reply to.
            **kwargs: Unused (kept for interface compatibility).

        Returns:
            SendResult with success status and assigned message ID.
        """
        del kwargs
        return await self._send_media(chat_id, video_path, MEDIA_TYPE_VIDEO, "video", caption, reply_to)

    async def send_document(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send a file/document natively via QQ Bot API.

        Args:
            chat_id: Target chat ID.
            file_path: Local filesystem path to the file.
            caption: Optional caption text.
            file_name: Optional display name for the file.
            reply_to: Message ID to reply to.
            **kwargs: Unused (kept for interface compatibility).

        Returns:
            SendResult with success status and assigned message ID.
        """
        del kwargs
        return await self._send_media(
            chat_id,
            file_path,
            MEDIA_TYPE_FILE,
            "file",
            caption,
            reply_to,
            file_name=file_name,
        )

    async def send_typing(self, chat_id: str, metadata=None) -> None:
        """Send an input notify to a C2C user (only supported for C2C).

        Debounced to one request per ~50s (the API sets a 60s indicator). The
        QQ API requires the originating message ID -- retrieved from
        ``_last_msg_id`` which is populated by ``_on_message``.
        """
        if not self.is_connected:
            return

        chat_type = self._guess_chat_type(chat_id)
        if chat_type != "c2c":
            return

        msg_id = self._last_msg_id.get(chat_id)
        if not msg_id:
            return

        # Debounce -- skip if we sent recently
        now = time.time()
        last_sent = self._typing_sent_at.get(chat_id, 0.0)
        if now - last_sent < self._TYPING_DEBOUNCE_SECONDS:
            return

        try:
            msg_seq = self._next_msg_seq(msg_id)
            body = {
                "msg_type": MSG_TYPE_INPUT_NOTIFY,
                "msg_id": msg_id,
                "input_notify": {
                    "input_type": 1,
                    "input_second": self._TYPING_INPUT_SECONDS,
                },
                "msg_seq": msg_seq,
            }
            await self._api_request("POST", f"/v2/users/{chat_id}/messages", body)
            self._typing_sent_at[chat_id] = now
        except Exception as exc:
            logger.debug('%s send_typing failed: %s', self._log_tag, exc)

    def format_message(self, content: str) -> str:
        """Format message for QQ.

        Always returns content as-is with markdown formatting preserved in the
        text body. The message is sent as plain text (MSG_TYPE_TEXT), not QQ's
        rich markdown (MSG_TYPE_MARKDOWN), to avoid platform rendering issues on
        watches or when QQ Bot markdown is broken.
        """
        return content

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Return chat info based on chat type heuristics."""
        chat_type = self._guess_chat_type(chat_id)
        return {
            "name": chat_id,
            "type": "group" if chat_type in {"group", "guild"} else "dm",
        }
