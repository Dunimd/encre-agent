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

"""Inbound message handling mixin for ``WeixinAdapter``."""


import base64




from datetime import datetime


from typing import Any, Dict, List, Optional, Tuple


from encre.pluginapi.gateway import (
    MessageEvent,
    MessageType,
    cache_audio_from_bytes,
    cache_document_from_bytes,
    cache_image_from_bytes,
)


from .common import (
    ITEM_IMAGE,
    ITEM_VOICE,
    ITEM_FILE,
    ITEM_VIDEO,
    _safe_id,
    _guess_chat_type,
    _extract_text,
    _message_type_from_media,
)
from encre.pluginapi.system import get_logger
from .api import (
    _media_reference,
    _download_and_decrypt_media,
    _mime_from_filename,
)

logger = get_logger(__name__)


class _WeixinInboundMixin:
    """Inbound message handling mixin for ``WeixinAdapter``."""

    async def _process_message_safe(self, message: Dict[str, Any]) -> None:
        """Isolate one inbound message from poll-loop failure.

        This wrapper exists so that an unexpected exception in
        `_process_message` cannot be attributed to the poll loop's
        failure counter and trigger an unnecessary backoff cycle.

        Args:
            message: One raw iLink message envelope.
        """
        try:
            await self._process_message(message)
        except Exception as exc:
            logger.error('%s unhandled inbound error from=%s: %s', self.name, _safe_id(message.get("from_user_id")), exc, exc_info=True)

    async def _process_message(self, message: Dict[str, Any]) -> None:
        """Authenticate, map and dispatch one inbound iLink message.

        Steps, in order: drop self-sent and duplicate traffic; apply the
        DM/group intake policy; refresh the peer's ``context_token`` and
        request a typing ticket; download every media item, including media
        quoted inside a reply; build a
        `MessageEvent` and hand it to
        `BasePlatformAdapter.handle_message`.

        Plain text is routed through `_enqueue_text_event` for batching,
        while media events dispatch immediately, because a user attaching a
        file is not going to keep typing and delaying them would feel broken.

        Args:
            message: One raw iLink message envelope.
        """
        assert self._poll_session is not None
        sender_id = str(message.get("from_user_id") or "").strip()
        if not sender_id:
            return
        if sender_id == self._account_id:
            return

        message_id = str(message.get("message_id") or "").strip()
        if message_id and self._dedup.is_duplicate(sender_id, message_id):
            return

        # Secondary content-fingerprint dedup for text messages. iLink can
        # re-deliver a message with a new id, so matching on id alone is not
        # enough.
        item_list = message.get("item_list") or []
        text = _extract_text(item_list)
        if text:
            # Include the delivery timestamp/sequence when iLink provides one
            # so two identical texts the user genuinely sends a few seconds
            # apart are not collapsed; redeliveries share the same stamp.
            stamp = message.get("seq") or message.get("create_time_ms") or message.get("timestamp") or message.get("create_time") or ""
            fingerprint = f"{stamp}:{text}" if stamp else text
            if self._content_dedup.is_duplicate(sender_id, None, fingerprint):
                logger.debug('%s Content-dedup: skipping duplicate message from %s', self.name, sender_id)
                return

        chat_type, effective_chat_id = _guess_chat_type(message, self._account_id)
        if chat_type == "group":
            if self._group_policy == "disabled":
                return
            if self._group_policy == "allowlist" and effective_chat_id not in self._group_allow_from:
                return
            if self._group_policy == "pairing":
                return
        elif not self._is_dm_intake_allowed(sender_id):
            return

        context_token = str(message.get("context_token") or "").strip()
        if context_token:
            self._token_store.set(self._account_id, sender_id, context_token)
        # Fetching the ticket is fire-and-forget: typing feedback is cosmetic
        # and must not block the actual message pipeline.
        self._spawn_task(self._maybe_fetch_typing_ticket(sender_id, context_token or None), name="weixin-typing")

        media_paths: List[str] = []
        media_types: List[str] = []

        for item in item_list:
            await self._collect_media(item, media_paths, media_types)
            ref_message = item.get("ref_msg") or {}
            ref_item = ref_message.get("message_item")
            if isinstance(ref_item, dict):
                await self._collect_media(ref_item, media_paths, media_types)

        if not text and not media_paths:
            return

        source = self.build_source(
            chat_id=effective_chat_id,
            chat_type=chat_type,
            user_id=sender_id,
            user_name=sender_id,
        )
        event = MessageEvent(
            text=text,
            message_type=_message_type_from_media(media_types, text),
            source=source,
            raw_message=message,
            message_id=message_id or None,
            media_urls=media_paths,
            media_types=media_types,
            timestamp=datetime.now(),
        )
        logger.info('%s inbound from=%s type=%s media=%d', self.name, _safe_id(sender_id), source.chat_type, len(media_paths))
        if event.message_type == MessageType.TEXT:
            self._enqueue_text_event(event)
        else:
            await self.handle_message(event)

    async def _collect_media(self, item: Dict[str, Any], media_paths: List[str], media_types: List[str]) -> None:
        """Download one media item and append it to the collected lists.

        Dispatches on the item type discriminant. Each download is independent
        and non-fatal: one failed attachment must not discard the rest of the
        message, since the accompanying text may still be meaningful.

        Args:
            item: One message item, possibly a quoted reference item.
            media_paths: Accumulator for cached local file paths.
            media_types: Accumulator for the matching MIME prefixes.
        """
        item_type = item.get("type")
        if item_type == ITEM_IMAGE:
            path = await self._download_image(item)
            if path:
                media_paths.append(path)
                media_types.append("image/jpeg")
        elif item_type == ITEM_VIDEO:
            path = await self._download_video(item)
            if path:
                media_paths.append(path)
                media_types.append("video/mp4")
        elif item_type == ITEM_FILE:
            path, mime = await self._download_file(item)
            if path:
                media_paths.append(path)
                media_types.append(mime)
        elif item_type == ITEM_VOICE:
            voice_path = await self._download_voice(item)
            if voice_path:
                media_paths.append(voice_path)
                media_types.append("audio/silk")

    async def _download_image(self, item: Dict[str, Any]) -> Optional[str]:
        """Download and decrypt one inbound image item.

        Image items place the key in a different shape than every other media
        type: ``image_item.aeskey`` is a hex string rather than a base64 blob,
        so it is hex-decoded and re-base64-encoded to satisfy
        `_parse_aes_key`. ``media.aes_key`` remains the fallback.

        Args:
            item: The ``image`` message item.

        Returns:
            A cached local image path, or ``None`` when the download failed.
        """
        media = _media_reference(item, "image_item")
        try:
            data = await _download_and_decrypt_media(
                self._poll_session,
                cdn_base_url=self._cdn_base_url,
                encrypted_query_param=media.get("encrypt_query_param"),
                aes_key_b64=(item.get("image_item") or {}).get("aeskey")
                and base64.b64encode(bytes.fromhex(str((item.get("image_item") or {}).get("aeskey")))).decode("ascii")
                or media.get("aes_key"),
                full_url=media.get("full_url"),
                timeout_seconds=30.0,
            )
            return cache_image_from_bytes(data, ".jpg")
        except Exception as exc:
            logger.warning('%s image download failed: %s', self.name, exc)
            return None

    async def _download_video(self, item: Dict[str, Any]) -> Optional[str]:
        """Download and decrypt one inbound video item.

        Uses the longest download timeout of any inbound media type because
        videos are the largest payloads and CDN latency dominates.

        Args:
            item: The ``video`` message item.

        Returns:
            A cached local video path, or ``None`` when the download failed.
        """
        media = _media_reference(item, "video_item")
        try:
            data = await _download_and_decrypt_media(
                self._poll_session,
                cdn_base_url=self._cdn_base_url,
                encrypted_query_param=media.get("encrypt_query_param"),
                aes_key_b64=media.get("aes_key"),
                full_url=media.get("full_url"),
                timeout_seconds=120.0,
            )
            return cache_document_from_bytes(data, "video.mp4")
        except Exception as exc:
            logger.warning('%s video download failed: %s', self.name, exc)
            return None

    async def _download_file(self, item: Dict[str, Any]) -> Tuple[Optional[str], str]:
        """Download and decrypt one inbound document item.

        Returns both the path and the MIME type, because unlike images and
        video the document type is not fixed and the caller needs it to set
        ``media_types`` on the event. The filename drives the guessed MIME
        type, so an unknown extension degrades to octet-stream.

        Args:
            item: The ``file`` message item.

        Returns:
            A ``(path, mime_type)`` pair. ``path`` is ``None`` on failure, but
            ``mime_type`` is still returned so the caller can react
            consistently.
        """
        file_item = item.get("file_item") or {}
        media = file_item.get("media") or {}
        filename = str(file_item.get("file_name") or "document.bin")
        mime = _mime_from_filename(filename)
        try:
            data = await _download_and_decrypt_media(
                self._poll_session,
                cdn_base_url=self._cdn_base_url,
                encrypted_query_param=media.get("encrypt_query_param"),
                aes_key_b64=media.get("aes_key"),
                full_url=media.get("full_url"),
                timeout_seconds=60.0,
            )
            return cache_document_from_bytes(data, filename), mime
        except Exception as exc:
            logger.warning('%s file download failed: %s', self.name, exc)
            return None, mime

    async def _download_voice(self, item: Dict[str, Any]) -> Optional[str]:
        """Download and decrypt one inbound voice item.

        When the item already carries a ``text`` transcription there is nothing
        to download: the text is the useful content and the audio bytes would
        only be noise. Those are returned as ``None`` and the caller falls
        back to the transcription extracted by `_extract_text`.

        Args:
            item: The ``voice`` message item.

        Returns:
            A cached local audio path, ``None`` when transcribed or failed.
        """
        voice_item = item.get("voice_item") or {}
        media = voice_item.get("media") or {}
        if voice_item.get("text"):
            return None
        try:
            data = await _download_and_decrypt_media(
                self._poll_session,
                cdn_base_url=self._cdn_base_url,
                encrypted_query_param=media.get("encrypt_query_param"),
                aes_key_b64=media.get("aes_key"),
                full_url=media.get("full_url"),
                timeout_seconds=60.0,
            )
            return cache_audio_from_bytes(data, ".silk")
        except Exception as exc:
            logger.warning('%s voice download failed: %s', self.name, exc)
            return None
