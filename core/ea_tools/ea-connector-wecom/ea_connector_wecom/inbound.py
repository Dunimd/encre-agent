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

"""Inbound message parsing mixin for ``WeComAdapter``."""


import base64


import logging

import mimetypes


import re


import uuid

from datetime import datetime, timezone

from pathlib import Path

from typing import Any, Dict, List, Optional, Tuple

from urllib.parse import urlparse


from encre.pluginapi.gateway import (
    MessageEvent,
    MessageType,
    cache_document_from_bytes,
    cache_image_from_bytes,
)

from .common import (
    DEDUP_MAX_SIZE,
    ABSOLUTE_MAX_BYTES,
)

logger = logging.getLogger(__name__)


class _WeComInboundMixin:
    """Inbound message parsing mixin for ``WeComAdapter``."""

    async def _on_message(self, payload: Dict[str, Any]) -> None:
        """Process one inbound WeCom message callback event.

        Deduplicates, applies the access policy, extracts text and media,
        normalises the result into a ``MessageEvent``, and either batches it
        for aggregation or dispatches it to ``handle_message`` right away.

        Args:
            payload: The parsed callback frame.

        Returns:
            None
        """
        body = payload.get("body")
        if not isinstance(body, dict):
            return

        req_id = self._payload_req_id(payload)
        msg_id = str(body.get("msgid") or req_id or uuid.uuid4().hex)
        if self._dedup.is_duplicate(msg_id):
            logger.debug("[%s] Duplicate message %s ignored", self.name, msg_id)
            return
        self._remember_reply_req_id(msg_id, req_id)

        sender = body.get("from") if isinstance(body.get("from"), dict) else {}
        sender_id = str(sender.get("userid") or "").strip()
        chat_id = str(body.get("chatid") or sender_id).strip()
        if not chat_id:
            logger.debug("[%s] Missing chat id, skipping message", self.name)
            return

        is_group = str(body.get("chattype") or "").lower() == "group"
        if is_group:
            if not self._is_group_allowed(chat_id, sender_id):
                logger.debug("[%s] Group %s / sender %s blocked by policy", self.name, chat_id, sender_id)
                return
        elif not self._is_dm_intake_allowed(sender_id):
            logger.debug("[%s] DM sender %s blocked by policy", self.name, sender_id)
            return

        # Record the inbound req_id only after the policy checks, so proactive
        # sends to this chat can fall back to APP_CMD_RESPONSE. That fallback
        # is mandatory for groups: AI Bots cannot initiate APP_CMD_SEND in a
        # group chat, so every group reply must be bound to a prior inbound
        # req_id.
        self._remember_chat_req_id(chat_id, req_id)

        text, reply_text = self._extract_text(body)
        # A group message normally begins with an @mention of the bot, which
        # would mask slash commands such as "@BotName /approve". Stripping it
        # lets those commands parse correctly.
        if is_group and text:
            text = re.sub(r"^@\S+\s*", "", text).strip()
        # Answer the callback window immediately (before media downloads) so
        # WeCom does not time out while the agent or downloads are still busy.
        if req_id and (text or str(body.get("msgtype") or "").lower() != "text"):
            await self._start_placeholder_stream(req_id)
        media_urls, media_types = await self._extract_media(body)
        message_type = self._derive_message_type(body, text, media_types)
        has_reply_context = bool(reply_text and (text or media_urls))

        if not text and reply_text and not media_urls:
            text = reply_text

        if not text and not media_urls:
            logger.debug("[%s] Empty WeCom message skipped", self.name)
            return

        source = self.build_source(
            chat_id=chat_id,
            chat_type="group" if is_group else "dm",
            user_id=sender_id or None,
            user_name=sender_id or None,
        )

        event = MessageEvent(
            text=text,
            message_type=message_type,
            source=source,
            raw_message=payload,
            message_id=msg_id,
            media_urls=media_urls,
            media_types=media_types,
            reply_to_message_id=f"quote:{msg_id}" if has_reply_context else None,
            reply_to_text=reply_text if has_reply_context else None,
            timestamp=datetime.now(tz=timezone.utc),
        )

        # Only plain text is batched. Commands and media arrive as single
        # callbacks and the WeCom client never splits them, so they dispatch
        # immediately to keep latency low.
        if message_type == MessageType.TEXT and self._text_batch_delay_seconds > 0:
            self._enqueue_text_event(event)
        else:
            await self.handle_message(event)

    @staticmethod
    def _extract_text(body: Dict[str, Any]) -> Tuple[str, Optional[str]]:
        """Extract plain text and quoted text from a callback payload.

        Covers every shape WeCom sends for text: a plain ``text`` block, a
        ``mixed`` container holding several ``msg_item`` entries, a ``voice``
        block whose transcription arrives in ``content``, and an ``appmsg``
        attachment whose ``title`` carries the file name. Quoted text is read
        from the ``quote`` block for both text and voice quotes.

        Args:
            body: The callback body.

        Returns:
            Tuple[str, Optional[str]]: The joined text body, and the quoted
            text when the message quotes another message.
        """
        text_parts: List[str] = []
        reply_text: Optional[str] = None
        msgtype = str(body.get("msgtype") or "").lower()

        if msgtype == "mixed":
            _raw_mixed = body.get("mixed")
            mixed = _raw_mixed if isinstance(_raw_mixed, dict) else {}
            _raw_items = mixed.get("msg_item")
            items = _raw_items if isinstance(_raw_items, list) else []
            for item in items:
                if not isinstance(item, dict):
                    continue
                if str(item.get("msgtype") or "").lower() == "text":
                    _raw_text = item.get("text")
                    text_block = _raw_text if isinstance(_raw_text, dict) else {}
                    content = str(text_block.get("content") or "").strip()
                    if content:
                        text_parts.append(content)
        else:
            text_block = body.get("text") if isinstance(body.get("text"), dict) else {}
            content = str(text_block.get("content") or "").strip()
            if content:
                text_parts.append(content)

            if msgtype == "voice":
                voice_block = body.get("voice") if isinstance(body.get("voice"), dict) else {}
                voice_text = str(voice_block.get("content") or "").strip()
                if voice_text:
                    text_parts.append(voice_text)

            # An appmsg attachment carries the file name in title, so the
            # agent gets at least some indication of what was sent.
            if msgtype == "appmsg":
                appmsg = body.get("appmsg") if isinstance(body.get("appmsg"), dict) else {}
                title = str(appmsg.get("title") or "").strip()
                if title:
                    text_parts.append(title)

        quote = body.get("quote") if isinstance(body.get("quote"), dict) else {}
        quote_type = str(quote.get("msgtype") or "").lower()
        if quote_type == "text":
            quote_text = quote.get("text") if isinstance(quote.get("text"), dict) else {}
            reply_text = str(quote_text.get("content") or "").strip() or None
        elif quote_type == "voice":
            quote_voice = quote.get("voice") if isinstance(quote.get("voice"), dict) else {}
            reply_text = str(quote_voice.get("content") or "").strip() or None

        return "\n".join(part for part in text_parts if part).strip(), reply_text

    async def _extract_media(self, body: Dict[str, Any]) -> Tuple[List[str], List[str]]:
        """Download inbound media and return cached local paths.

        Gathers every media reference a message can carry -- a top-level
        ``image`` or ``file`` block, an ``image`` entry inside a ``mixed``
        container, an ``appmsg`` attachment, and an image or file quote -- and
        caches each one locally. Failures are swallowed per item, so one bad
        attachment does not discard the rest of the message.

        Args:
            body: The callback body.

        Returns:
            Tuple[List[str], List[str]]: Cached paths and their matching MIME
            types, in parallel order.
        """
        media_paths: List[str] = []
        media_types: List[str] = []
        refs: List[Tuple[str, Dict[str, Any]]] = []
        msgtype = str(body.get("msgtype") or "").lower()

        if msgtype == "mixed":
            _raw_mixed = body.get("mixed")
            mixed = _raw_mixed if isinstance(_raw_mixed, dict) else {}
            _raw_items = mixed.get("msg_item")
            items = _raw_items if isinstance(_raw_items, list) else []
            for item in items:
                if not isinstance(item, dict):
                    continue
                item_type = str(item.get("msgtype") or "").lower()
                if item_type == "image" and isinstance(item.get("image"), dict):
                    refs.append(("image", item["image"]))
        else:
            if isinstance(body.get("image"), dict):
                refs.append(("image", body["image"]))
            if msgtype == "file" and isinstance(body.get("file"), dict):
                refs.append(("file", body["file"]))
            # An appmsg attachment wraps documents such as PDF, Word and Excel.
            if msgtype == "appmsg" and isinstance(body.get("appmsg"), dict):
                appmsg = body["appmsg"]
                if isinstance(appmsg.get("file"), dict):
                    refs.append(("file", appmsg["file"]))
                elif isinstance(appmsg.get("image"), dict):
                    refs.append(("image", appmsg["image"]))

        quote = body.get("quote") if isinstance(body.get("quote"), dict) else {}
        quote_type = str(quote.get("msgtype") or "").lower()
        if quote_type == "image" and isinstance(quote.get("image"), dict):
            refs.append(("image", quote["image"]))
        elif quote_type == "file" and isinstance(quote.get("file"), dict):
            refs.append(("file", quote["file"]))

        for kind, ref in refs:
            cached = await self._cache_media(kind, ref)
            if cached:
                path, content_type = cached
                media_paths.append(path)
                media_types.append(content_type)

        return media_paths, media_types

    async def _cache_media(self, kind: str, media: Dict[str, Any]) -> Optional[Tuple[str, str]]:
        """Cache one inbound media reference to local storage.

        Handles both transport shapes: an inline ``base64`` payload and a
        remote ``url``, the latter optionally protected by a per-file
        ``aeskey`` under which the downloaded bytes must be AES-256-CBC
        decrypted before they can be used.

        Args:
            kind: ``"image"`` or ``"file"``, deciding which cache helper to
                use and how to derive the extension.
            media: The media block, carrying ``base64`` or ``url`` plus
                optional ``filename``, ``name`` and ``aeskey``.

        Returns:
            Optional[Tuple[str, str]]: The cached path and MIME type, or
            ``None`` when the media cannot be decoded, downloaded or
            recognised as the expected kind.
        """
        if "base64" in media and media.get("base64"):
            try:
                raw = self._decode_base64(media["base64"])
            except Exception as exc:
                logger.debug("[%s] Failed to decode %s base64 media: %s", self.name, kind, exc)
                return None

            if kind == "image":
                ext = self._detect_image_ext(raw)
                try:
                    return cache_image_from_bytes(raw, ext), self._mime_for_ext(ext, fallback="image/jpeg")
                except ValueError as exc:
                    logger.warning("[%s] Rejected non-image bytes: %s", self.name, exc)
                    return None

            filename = str(media.get("filename") or media.get("name") or "wecom_file")
            return cache_document_from_bytes(raw, filename), mimetypes.guess_type(filename)[0] or "application/octet-stream"

        url = str(media.get("url") or "").strip()
        if not url:
            return None

        try:
            raw, headers = await self._download_remote_bytes(url, max_bytes=ABSOLUTE_MAX_BYTES)
        except Exception as exc:
            logger.debug("[%s] Failed to download %s from %s: %s", self.name, kind, url, exc)
            return None

        aes_key = str(media.get("aeskey") or "").strip()
        if aes_key:
            try:
                raw = self._decrypt_file_bytes(raw, aes_key)
            except Exception as exc:
                logger.debug("[%s] Failed to decrypt %s from %s: %s", self.name, kind, url, exc)
                return None

        content_type = str(headers.get("content-type") or "").split(";", 1)[0].strip() or "application/octet-stream"
        if kind == "image":
            ext = self._guess_extension(url, content_type, fallback=self._detect_image_ext(raw))
            try:
                return cache_image_from_bytes(raw, ext), content_type or self._mime_for_ext(ext, fallback="image/jpeg")
            except ValueError as exc:
                logger.warning("[%s] Rejected non-image bytes from %s: %s", self.name, url, exc)
                return None

        filename = self._guess_filename(url, headers.get("content-disposition"), content_type)
        return cache_document_from_bytes(raw, filename), content_type

    @staticmethod
    def _decode_base64(data: str) -> bytes:
        """Decode an inline base64 payload, tolerating a data: URI prefix.

        The comma split drops a ``data:...;base64,`` header when present, so
        both a bare payload and a full data URI are accepted.

        Args:
            data: A raw base64 string, or a ``data:`` URI prefixing one.

        Returns:
            bytes: The decoded bytes.
        """
        payload = data.split(",", 1)[-1].strip()
        return base64.b64decode(payload)

    @staticmethod
    def _detect_image_ext(data: bytes) -> str:
        """Sniff an image container extension from magic bytes.

        Magic bytes are authoritative here because the resulting extension is
        what downstream tools use to decide how to open the file. Returns
        ``.jpg`` when the container is not recognised.

        Args:
            data: The decoded image bytes.

        Returns:
            str: A dotted extension, including the leading dot.
        """
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            return ".png"
        if data.startswith(b"\xff\xd8\xff"):
            return ".jpg"
        if data.startswith((b"GIF87a", b"GIF89a")):
            return ".gif"
        if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
            return ".webp"
        return ".jpg"

    @staticmethod
    def _mime_for_ext(ext: str, fallback: str = "application/octet-stream") -> str:
        """Look up the MIME type registered for an extension.

        Case-insensitive: the extension is lower-cased before the lookup, so
        ``.PNG`` and ``.png`` resolve the same way.

        Args:
            ext: A dotted extension.
            fallback: Returned when the extension is not registered.

        Returns:
            str: The MIME type.
        """
        return mimetypes.types_map.get(ext.lower(), fallback)

    @staticmethod
    def _guess_extension(url: str, content_type: str, fallback: str) -> str:
        """Derive a file extension from the response and the source URL.

        Preference order: the response content type, then the URL path suffix,
        then the caller-supplied fallback, which usually came from byte
        sniffing.

        Args:
            url: The source URL.
            content_type: The response content type.
            fallback: Used when neither of the above yields an extension.

        Returns:
            str: A dotted extension.
        """
        ext = mimetypes.guess_extension(content_type) if content_type else None
        if ext:
            return ext
        path_ext = Path(urlparse(url).path).suffix
        if path_ext:
            return path_ext
        return fallback

    @staticmethod
    def _guess_filename(url: str, content_disposition: Optional[str], content_type: str) -> str:
        """Derive a sensible file name for a downloaded document.

        Prefers the server-provided ``Content-Disposition`` file name, then the
        last URL path segment, adding an extension guessed from the content
        type when the resulting name has no extension at all.

        Args:
            url: The source URL.
            content_disposition: The response header value, if any.
            content_type: The response content type.

        Returns:
            str: A file name.
        """
        if content_disposition:
            match = re.search(r'filename="?([^";]+)"?', content_disposition)
            if match:
                return match.group(1)

        name = Path(urlparse(url).path).name or "document"
        if "." not in name:
            ext = mimetypes.guess_extension(content_type) or ".bin"
            name = f"{name}{ext}"
        return name

    @staticmethod
    def _derive_message_type(body: Dict[str, Any], text: str, media_types: List[str]) -> MessageType:
        """Choose the normalised inbound message type.

        Document MIME types win, then images, then voice. A captioned image is
        reported as TEXT rather than PHOTO because the caption is the
        actionable content, and the downstream pipeline already receives the
        image path separately.

        Args:
            body: The callback body.
            text: The extracted text.
            media_types: The extracted MIME types.

        Returns:
            MessageType: The best matching type.
        """
        if any(mtype.startswith(("application/", "text/")) for mtype in media_types):
            return MessageType.DOCUMENT
        if any(mtype.startswith("image/") for mtype in media_types):
            return MessageType.TEXT if text else MessageType.PHOTO
        if str(body.get("msgtype") or "").lower() == "voice":
            return MessageType.VOICE
        return MessageType.TEXT

    def _resolve_group_cfg(self, chat_id: str) -> Dict[str, Any]:
        """Resolve the per-group configuration for a group id.

        Resolves the exact id first, then a case-insensitive match, then a
        ``"*"`` wildcard entry. A miss returns an empty mapping, which callers
        read as "no extra rules configured".

        Args:
            chat_id: The group id.

        Returns:
            Dict[str, Any]: The matching configuration.
        """
        if not isinstance(self._groups, dict):
            return {}
        if chat_id in self._groups and isinstance(self._groups[chat_id], dict):
            return self._groups[chat_id]
        lowered = chat_id.lower()
        for key, value in self._groups.items():
            if isinstance(key, str) and key.lower() == lowered and isinstance(value, dict):
                return value
        wildcard = self._groups.get("*")
        return wildcard if isinstance(wildcard, dict) else {}

    def _remember_reply_req_id(self, message_id: str, req_id: str) -> None:
        """Remember the inbound ``req_id`` for a message.

        Stores the callback's ``req_id`` under the message id so a later reply
        can be correlated to it. The map is bounded by ``DEDUP_MAX_SIZE`` and
        evicts its oldest entry to keep a long-running gateway from leaking
        memory.

        Args:
            message_id: The inbound message id.
            req_id: The inbound request id to remember.

        Returns:
            None
        """
        normalized_message_id = str(message_id or "").strip()
        normalized_req_id = str(req_id or "").strip()
        if not normalized_message_id or not normalized_req_id:
            return
        self._reply_req_ids[normalized_message_id] = normalized_req_id
        while len(self._reply_req_ids) > DEDUP_MAX_SIZE:
            self._reply_req_ids.pop(next(iter(self._reply_req_ids)))

    def _remember_chat_req_id(self, chat_id: str, req_id: str) -> None:
        """Cache the most recent inbound ``req_id`` per chat.

        Serves as a fallback reply target when a proactive send into a group
        has no explicit ``reply_to``: AI Bots cannot initiate ``APP_CMD_SEND``
        in a group, so the send must be issued as ``APP_CMD_RESPONSE`` bound
        to some prior inbound ``req_id``. The map is bounded like
        ``_reply_req_ids`` so a long-running gateway does not leak memory
        across many chats.

        Args:
            chat_id: The chat the request id is associated with.
            req_id: The inbound request id to remember.

        Returns:
            None
        """
        normalized_chat_id = str(chat_id or "").strip()
        normalized_req_id = str(req_id or "").strip()
        if not normalized_chat_id or not normalized_req_id:
            return
        self._last_chat_req_ids[normalized_chat_id] = normalized_req_id
        while len(self._last_chat_req_ids) > DEDUP_MAX_SIZE:
            self._last_chat_req_ids.pop(next(iter(self._last_chat_req_ids)))

    def _reply_req_id_for_message(self, reply_to: Optional[str]) -> Optional[str]:
        """Resolve the reply ``req_id`` for a message id.

        Ids prefixed with ``"quote:"`` are local markers used to flag quoted
        context rather than real inbound message ids, so they never resolve.

        Args:
            reply_to: The message id to reply to.

        Returns:
            Optional[str]: The stored inbound request id, or ``None``.
        """
        normalized = str(reply_to or "").strip()
        if not normalized or normalized.startswith("quote:"):
            return None
        return self._reply_req_ids.get(normalized)
