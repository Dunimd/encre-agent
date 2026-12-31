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

"""Inbound attachment download and outbound native-media mixin."""

import asyncio
import io
import mimetypes
import os
import uuid
from typing import Any, Dict, List, Optional, Tuple

from google.auth.transport import requests as google_requests
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

from encre.pluginapi.gateway import (
    SendResult,
    cache_audio_from_bytes,
    cache_document_from_bytes,
    cache_image_from_bytes,
    cache_video_from_bytes,
)

from .common import (
    _RETRYABLE_HTTP_STATUSES,
    _is_google_owned_host,
    _is_retryable_error,
    _redact_sensitive,
    logger,
)


class _GoogleChatMediaMixin:
    """Attachment download and outbound media delivery for ``GoogleChatAdapter``."""

    async def _download_attachment(self, attachment: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
        """Download an inbound attachment to the local cache; return (path, mime).

        Priority for bot Service Accounts:

          1. ``attachmentDataRef.resourceName`` via ``chat.media.download`` --
             the supported bot path with ``chat.bot`` scope.
          2. Drive-picker shares without a ``resourceName`` are skipped.
          3. Direct HTTP fetch of ``downloadUri`` only as a last resort and
             only for Google-owned hosts.
        """
        mime = attachment.get("contentType") or ""
        source = attachment.get("source") or ""
        name = attachment.get("name") or ""
        attachment_data_ref = attachment.get("attachmentDataRef") or {}
        resource_name = attachment_data_ref.get("resourceName") or ""
        download_uri = attachment.get("downloadUri") or ""

        if source == "DRIVE_FILE" and not resource_name:
            logger.info("Skipping Drive-picker attachment (no resourceName, would need user-OAuth Drive scope)")
            return None, mime

        data: Optional[bytes] = None

        # Path 1: media.download using attachmentDataRef.resourceName (bot path).
        if resource_name:

            def _fetch_media() -> bytes:
                req = self._chat_api.media().download_media(
                    resourceName=resource_name,
                )
                buf = io.BytesIO()
                downloader = MediaIoBaseDownload(buf, req)
                done = False
                while not done:
                    _status, done = downloader.next_chunk()
                return buf.getvalue()

            try:
                data = await asyncio.to_thread(_fetch_media)
            except Exception as exc:
                logger.warning(
                    "media.download_media failed: %s",
                    _redact_sensitive(str(exc)),
                )
                data = None

        # Path 2: downloadUri fallback (rarely succeeds with SA tokens, but try).
        if data is None and download_uri:
            if not _is_google_owned_host(download_uri):
                logger.warning("Rejecting attachment fetch: non-Google host")
                return None, mime

            def _fetch_uri() -> bytes:
                authed_session = google_requests.AuthorizedSession(self._credentials)
                resp = authed_session.get(download_uri, timeout=30)
                resp.raise_for_status()
                return resp.content

            try:
                data = await asyncio.to_thread(_fetch_uri)
            except Exception as exc:
                logger.warning(
                    "downloadUri fetch failed (SA tokens often "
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

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an inline image by URL -- no file upload involved."""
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
            status = getattr(getattr(exc, "resp", None), "status", None)
            return SendResult(
                success=False,
                error=_redact_sensitive(str(exc)),
                retryable=status in _RETRYABLE_HTTP_STATUSES,
            )
        except Exception as exc:
            return SendResult(
                success=False,
                error=_redact_sensitive(str(exc)),
                retryable=_is_retryable_error(exc),
            )

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs: Any,
    ) -> SendResult:
        """Send a local image file as a native Chat attachment."""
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
        """Send a local document as a native Chat attachment."""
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
        """Send a local audio file as a native Chat attachment."""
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
        """Send a local video file as a native Chat attachment."""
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
        """Send a URL-based animation; Google Chat has no native animation type."""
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
    # For publicly distributed Chat apps, Google Chat's media.upload
    # endpoint requires user authentication (app auth is only accepted for
    # private apps), so each user grants the bot the chat.messages.create
    # scope ONCE through ``/setup-files``.
    # ------------------------------------------------------------------
    async def _send_file(
        self,
        chat_id: str,
        path: str,
        caption: Optional[str],
        mime_hint: Optional[str],
        thread_id: Optional[str] = None,
        override_filename: Optional[str] = None,
    ) -> SendResult:
        """Deliver a local file as a native Chat attachment via user-OAuth ``media.upload``."""
        if not os.path.exists(path):
            return SendResult(success=False, error=f"file not found: {path}")

        filename = override_filename or os.path.basename(path) or "upload.bin"
        mime = mime_hint or ""
        if mime.endswith("/*"):
            mime = ""
        if not mime:
            mime = mimetypes.guess_type(filename)[0] or mime_hint or "application/octet-stream"

        sender_email = self._last_sender_by_chat.get(chat_id)
        chat_api, identity = await self._acquire_user_chat_api(sender_email)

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
                "_send_file pre-patch typing-card failed",
                exc_info=True,
            )

        def _upload() -> Dict[str, Any]:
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
            upload_resp = await self._call_with_retry(_upload, op_name="media.upload")
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            if status in {401, 403}:
                logger.warning(
                    "media.upload auth failure for identity=%s "
                    "(token revoked or scope missing); falling back to "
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
        except Exception as exc:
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
        create_kwargs: Dict[str, Any] = {
            "parent": chat_id,
            "body": body,
            "requestId": uuid.uuid4().hex,
        }
        if thread_id:
            create_kwargs["messageReplyOption"] = "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"

        def _create_with_attachment() -> Dict[str, Any]:
            return chat_api.spaces().messages().create(**create_kwargs).execute()

        try:
            resp = await self._call_with_retry(_create_with_attachment, op_name="messages.create(attachment)")
            resp_thread = (resp.get("thread") or {}).get("name") or ""
            if chat_id and resp_thread:
                try:
                    self._thread_count_store.incr(chat_id, resp_thread)
                except Exception:
                    logger.debug(
                        "outbound thread-count incr failed",
                        exc_info=True,
                    )
            return SendResult(
                success=True,
                message_id=resp.get("name"),
            )
        except HttpError as exc:
            return SendResult(success=False, error=_redact_sensitive(str(exc)))
        except Exception as exc:
            return SendResult(success=False, error=_redact_sensitive(str(exc)))

    async def _post_attachment_fallback(
        self,
        chat_id: str,
        path: str,
        filename: str,
        caption: Optional[str],
        thread_id: Optional[str],
    ) -> SendResult:
        """Post a text notice in place of a native attachment when one cannot be sent."""
        lines = []
        if caption:
            lines.append(caption)
        lines.extend(
            [
                f"⚠️ I couldn't attach **{filename}**.",
                "Google Chat only lets the bot send files after you grant it "
                "user OAuth consent. That is a one-time consent flow done "
                "from this chat.",
                "**To enable it:** send `/setup-files` and follow the instructions.",
                f"Meanwhile the file is on the host at: `{path}`",
            ]
        )
        body: Dict[str, Any] = {"text": "\n".join(lines)}
        if thread_id:
            body["thread"] = {"name": thread_id}
        try:
            await self._create_message(chat_id, body)
        except Exception:
            logger.debug(
                "attachment fallback notice send failed",
                exc_info=True,
            )
        return SendResult(
            success=False,
            error="google_chat: native attachment requires user OAuth; run /setup-files in chat",
        )
