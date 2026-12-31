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
Matrix media delivery: local/external images, files, voice and video.

"""

import asyncio
import mimetypes
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urljoin
from uuid import uuid4

from mautrix.crypto.attachments import encrypt_attachment
from mautrix.types import (
    EventType,
    RoomID,
)

from encre.pluginapi.fs import (
    read_bytes,
)
from encre.pluginapi.gateway import (
    SendResult,
    proxy_kwargs_for_aiohttp,
)


from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

from .common import _redact_url_for_log


class _MatrixMediaMixin:
    """Image, file, voice and video upload/download helpers."""

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Download an image URL, upload it to Matrix, and send it as m.image.

        Unsafe URLs are refused and handed to the base implementation instead of
        being downloaded. A download failure falls back to sending the caption
        with an explanation, never echoing the source URL because it may carry
        private tokens.

        Args:
            chat_id: Destination room.
            image_url: HTTP(S) URL of the image.
            caption: Optional caption text.
            reply_to: Optional event id to reply to.
            metadata: Optional extra event metadata.

        Returns:
            A :class:`SendResult` for the uploaded message.
        """

        from encre.pluginapi.web import is_safe_url

        if not is_safe_url(image_url):
            logger.warning("Matrix: blocked unsafe image URL (SSRF protection)")

            fallback = "I couldn't download and upload the image to Matrix because the source URL is not allowed."

            if caption:
                fallback = f"{caption}\n{fallback}"

            return await self.send(chat_id, fallback, reply_to, metadata=metadata)

        try:
            data, ct, fname = await self._download_external_media_with_cap(image_url)

        except Exception as exc:
            logger.warning(
                "Matrix: failed to download image %s: %s",
                _redact_url_for_log(image_url),
                exc,
            )

            fallback = (
                "I couldn't download and upload the image to Matrix. The source URL was not shown because it may contain private tokens."
            )

            if caption:
                fallback = f"{caption}\n{fallback}"

            return await self.send(
                chat_id,
                fallback,
                reply_to,
            )

        return await self._upload_and_send(chat_id, data, fname, ct, "m.image", caption, reply_to, metadata)

    async def _download_external_media_with_cap(self, url: str) -> tuple[bytes, str, str]:
        """Download external media with redirect and size protections.

        Every redirect hop is re-validated against the SSRF policy, because a
        public URL can bounce the connection at a loopback or metadata endpoint,
        and the body is capped both by the advertised ``Content-Length`` and by
        the bytes actually received.

        Args:
            url: Media URL to download.

        Returns:
            A ``(bytes, mime_type, filename)`` tuple.

        Raises:
            ValueError: When the URL or a redirect is unsafe, the payload is not
                an image, or it exceeds the size cap.
        """

        from encre.pluginapi.web import is_safe_url

        if not is_safe_url(url):
            raise ValueError("blocked unsafe media URL")

        def _check_content_length(headers: Any) -> None:
            """Reject a media response that declares more bytes than the cap allows.

            Checking ``Content-Length`` before downloading stops a huge attachment
            from being streamed into memory first. A missing or unparsable length
            is skipped rather than raised, because the streaming accumulator
            (:func:`_append_chunk`) enforces the same cap byte by byte regardless.

            Args:
                headers: Mapping-like response headers.

            Raises:
                ValueError: When the declared size exceeds ``_max_media_bytes``.
            """

            raw = None

            try:
                raw = headers.get("Content-Length") or headers.get("content-length")

            except Exception:
                raw = None

            if raw is None:
                return

            try:
                size = int(raw)

            except (TypeError, ValueError):
                return

            if size > self._max_media_bytes:
                raise ValueError(f"media exceeds Matrix limit ({size} > {self._max_media_bytes} bytes)")

        def _check_image_content_type(content_type: str) -> str:
            """Validate and normalise the media MIME type.

            Matrix image events must carry an ``image/*`` MIME type, so a payload
            claiming a different type is refused here rather than uploaded and
            rejected by the homeserver with an opaque 400. Parameters such as
            ``; charset=utf-8`` are stripped so the stored type stays canonical.

            Args:
                content_type: Raw ``Content-Type`` header value.

            Returns:
                The bare, lowercased MIME type.

            Raises:
                ValueError: When the type is not an image type.
            """

            content_type = str(content_type or "").split(";", 1)[0].strip().lower()

            if not content_type.startswith("image/"):
                raise ValueError("external media is not an image")

            return content_type

        def _append_chunk(parts: list[bytes], total: int, chunk: bytes) -> int:
            """Append one streamed chunk while enforcing the media size cap.

            :func:`_check_content_length` only guards responses that advertise a
            length, so this is the authoritative bound: it counts bytes as they
            arrive and raises the instant the total crosses the cap, which keeps
            a lying or chunked-length response from exhausting memory.

            Args:
                parts: Accumulator list this chunk is appended to.
                total: Byte count accumulated so far.
                chunk: Newly received bytes.

            Returns:
                The updated byte total.

            Raises:
                ValueError: When appending *chunk* would exceed the cap.
            """

            total += len(chunk)

            if total > self._max_media_bytes:
                raise ValueError(f"media exceeds Matrix limit (> {self._max_media_bytes} bytes)")

            parts.append(chunk)

            return total

        fname = url.rsplit("/", 1)[-1].split("?")[0] or "image.png"

        def _safe_redirect_target(current_url: str, location: str) -> str:
            """Resolve a redirect Location and re-validate it against SSRF policy.

            A public-looking URL can redirect the gateway toward loopback,
            private-network, or cloud-metadata endpoints. Validating only the
            final URL is insufficient because the connection to the unsafe hop
            has already been made, so every hop is checked before it is followed.

            Args:
                current_url: URL that produced the redirect.
                location: Raw ``Location`` header value.

            Returns:
                The absolute redirect target.

            Raises:
                ValueError: When the resolved target is not a safe URL.
            """

            next_url = urljoin(current_url, location)

            if not is_safe_url(next_url):
                raise ValueError("blocked unsafe redirect URL")

            return next_url

        import aiohttp as _aiohttp

        _sess_kw, _req_kw = proxy_kwargs_for_aiohttp(self._proxy_url)

        async with _aiohttp.ClientSession(**_sess_kw) as http:
            fetch_url = url

            for _ in range(20):
                async with http.get(
                    fetch_url,
                    timeout=_aiohttp.ClientTimeout(total=30),
                    allow_redirects=False,
                    **_req_kw,
                ) as resp:
                    if resp.status in {301, 302, 303, 307, 308}:
                        location = resp.headers.get("Location")

                        if not location:
                            raise ValueError("redirect missing Location")

                        fetch_url = _safe_redirect_target(fetch_url, location)

                        continue

                    resp.raise_for_status()

                    _check_content_length(resp.headers)

                    parts: list[bytes] = []

                    total = 0

                    async for chunk in resp.content.iter_chunked(65536):
                        total = _append_chunk(parts, total, bytes(chunk))

                    ct = _check_image_content_type(
                        getattr(resp, "content_type", None) or resp.headers.get("content-type", "application/octet-stream")
                    )

                    return b"".join(parts), ct, fname

            raise ValueError("too many redirects")

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload a local image file to Matrix.

        Args:
            chat_id: Destination room.
            image_path: Host-local path of the image.
            caption: Optional caption text.
            reply_to: Optional event id to reply to.
            metadata: Optional extra event metadata.

        Returns:
            A :class:`SendResult` for the uploaded message.
        """

        return await self._send_local_file(chat_id, image_path, "m.image", caption, reply_to, metadata=metadata)

    async def send_multiple_images(
        self,
        chat_id: str,
        images: list[tuple[str, str]],
        metadata: Optional[Dict[str, Any]] = None,
        human_delay: float = 0.0,
    ) -> None:
        """Send several images as one ordered logical batch.

        Each image is uploaded independently, so one failure is logged and the
        remaining uploads still proceed. When more than one image is sent the
        caption is suffixed with ``(idx/total)`` to make the order visible in
        the room.

        Args:
            chat_id: Destination room.
            images: ``(url_or_file_path, alt_text)`` pairs in display order.
            metadata: Optional extra event metadata shared by all uploads.
            human_delay: Seconds to sleep between uploads; zero disables pacing.
        """

        if not images:
            return

        from urllib.parse import unquote as _unquote

        total = len(images)

        for idx, (image_url, alt_text) in enumerate(images, start=1):
            if human_delay > 0 and idx > 1:
                await asyncio.sleep(human_delay)

            caption = alt_text or None

            if total > 1 and caption:
                caption = f"{caption} ({idx}/{total})"

            if image_url.startswith("file://"):
                result = await self.send_image_file(
                    chat_id=chat_id,
                    image_path=_unquote(image_url[7:]),
                    caption=caption,
                    metadata=metadata,
                )

            else:
                result = await self.send_image(
                    chat_id=chat_id,
                    image_url=image_url,
                    caption=caption,
                    metadata=metadata,
                )

            if not result.success:
                logger.warning("Matrix: failed to send image %d/%d: %s", idx, total, result.error)

    async def send_document(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload a local file as a Matrix document.

        Args:
            chat_id: Destination room.
            file_path: Host-local path of the file.
            caption: Optional caption text.
            file_name: Optional display name; defaults to the file's basename.
            reply_to: Optional event id to reply to.
            metadata: Optional extra event metadata.

        Returns:
            A :class:`SendResult` for the uploaded message.
        """

        return await self._send_local_file(chat_id, file_path, "m.file", caption, reply_to, file_name, metadata)

    async def send_voice(
        self,
        chat_id: str,
        audio_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload an audio file as a voice message (MSC3245 native voice).

        The MSC3245 flag makes Matrix clients offer a native voice player
        instead of a generic audio attachment.

        Args:
            chat_id: Destination room.
            audio_path: Host-local path of the audio file.
            caption: Optional caption text.
            reply_to: Optional event id to reply to.
            metadata: Optional extra event metadata.

        Returns:
            A :class:`SendResult` for the uploaded message.
        """

        return await self._send_local_file(
            chat_id,
            audio_path,
            "m.audio",
            caption,
            reply_to,
            metadata=metadata,
            is_voice=True,
        )

    async def send_video(
        self,
        chat_id: str,
        video_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload a local video file as an m.video message.

        Args:
            chat_id: Destination room.
            video_path: Host-local path of the video file.
            caption: Optional caption text.
            reply_to: Optional event id to reply to.
            metadata: Optional extra event metadata.

        Returns:
            A :class:`SendResult` for the uploaded message.
        """

        return await self._send_local_file(chat_id, video_path, "m.video", caption, reply_to, metadata=metadata)

    async def _upload_and_send(
        self,
        room_id: str,
        data: bytes,
        filename: str,
        content_type: str,
        msgtype: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        is_voice: bool = False,
    ) -> SendResult:
        """Upload bytes to the homeserver and send them as a media message.

        When E2EE is on and the destination room is encrypted, the payload is
        encrypted with the room's group session before upload and sent inside a
        ``file`` block rather than as a plain ``url``. Voice messages get the
        MSC3245 native-voice flag.

        Args:
            room_id: Room to upload into.
            data: Raw payload bytes.
            filename: Name shown in the room.
            content_type: MIME type of the payload.
            msgtype: Matrix message type (``m.image``, ``m.file``, ...).
            caption: Optional caption; the body falls back to *filename*.
            reply_to: Optional event id to reply to.
            metadata: Optional extra event metadata.
            is_voice: Whether to mark the message as MSC3245 native voice.

        Returns:
            A :class:`SendResult` for the media event.
        """

        if not self._client:
            return SendResult(success=False, error="Matrix client is not connected")

        if len(data) > self._max_media_bytes:
            return SendResult(
                success=False,
                error=f"Media file exceeds Matrix limit ({len(data)} > {self._max_media_bytes} bytes)",
            )

        upload_data = data

        encrypted_file = None

        if self._encryption and getattr(self._client, "crypto", None):
            state_store = getattr(self._client, "state_store", None)

            if state_store:
                try:
                    room_encrypted = bool(await state_store.is_encrypted(RoomID(room_id)))

                except Exception:
                    room_encrypted = False

                if room_encrypted:
                    try:
                        upload_data, encrypted_file = encrypt_attachment(data)

                    except Exception as exc:
                        logger.error("Matrix: attachment encryption failed: %s", exc)

                        return SendResult(success=False, error=str(exc))

        # Upload the (possibly encrypted) payload to the homeserver.

        try:
            mxc_url = await asyncio.wait_for(
                self._client.upload_media(
                    upload_data,
                    mime_type=content_type,
                    filename=filename,
                    size=len(upload_data),
                ),
                timeout=120,
            )

        except Exception as exc:
            logger.error("Matrix: upload failed: %s", exc)

            return SendResult(success=False, error=str(exc))

        # Assemble the media event content.

        msg_content: Dict[str, Any] = {
            "msgtype": msgtype,
            "body": caption or filename,
            "info": {
                "mimetype": content_type,
                "size": len(data),
            },
        }

        if encrypted_file is not None:
            file_payload = encrypted_file.serialize()

            file_payload["url"] = str(mxc_url)

            msg_content["file"] = file_payload

        else:
            msg_content["url"] = str(mxc_url)

        # Native voice flag so clients offer a voice player (MSC3245).

        if is_voice:
            msg_content["org.matrix.msc3245.voice"] = {}

        self._apply_relation_metadata(msg_content, reply_to=reply_to, metadata=metadata)

        try:
            event_id = await asyncio.wait_for(
                self._client.send_message_event(
                    RoomID(room_id),
                    EventType.ROOM_MESSAGE,
                    msg_content,
                    txn_id=f"encre-{uuid4().hex}",
                ),
                timeout=45,
            )

            return SendResult(success=True, message_id=str(event_id))

        except Exception as exc:
            return SendResult(success=False, error=str(exc))

    async def _send_local_file(
        self,
        room_id: str,
        file_path: str,
        msgtype: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        file_name: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        is_voice: bool = False,
    ) -> SendResult:
        """Read a local file and upload it to Matrix.

        Args:
            room_id: Room to upload into.
            file_path: Host-local path of the file.
            msgtype: Matrix message type for the upload.
            caption: Optional caption text.
            reply_to: Optional event id to reply to.
            file_name: Optional display name; defaults to the basename.
            metadata: Optional extra event metadata.
            is_voice: Whether to mark the message as MSC3245 native voice.

        Returns:
            A :class:`SendResult`, or a fallback text message result when the
            file is missing (the local path is never echoed into the room).

        Raises:
            Nothing; oversized files return a failed :class:`SendResult`.
        """

        p = Path(file_path).expanduser()

        if not await asyncio.to_thread(p.exists):
            # A host-local path is never echoed into the room, only logged.

            logger.warning(
                '%s upload fallback: media file not found for %s',
                self.name,
                file_path,
            )

            text = f"{caption}\n⚠️Couldn't deliver the attachment." if caption else "⚠️Couldn't deliver the attachment."

            return await self.send(room_id, text, reply_to)

        try:
            file_size = (await asyncio.to_thread(p.stat)).st_size

        except OSError:
            file_size = 0

        if file_size > self._max_media_bytes:
            return SendResult(
                success=False,
                error=f"Media file exceeds Matrix limit ({file_size} > {self._max_media_bytes} bytes)",
            )

        fname = file_name or p.name

        ct = mimetypes.guess_type(fname)[0] or "application/octet-stream"

        data = await asyncio.to_thread(read_bytes, p)

        return await self._upload_and_send(room_id, data, fname, ct, msgtype, caption, reply_to, metadata, is_voice)

    def _mxc_to_http(self, mxc_url: str) -> str:
        """Convert an mxc:// URI to an HTTP download URL.

        Args:
            mxc_url: Media URI, for example ``mxc://server/media_id``.

        Returns:
            The homeserver download endpoint, or the input unchanged when it is
            not an mxc URI.
        """

        if not mxc_url.startswith("mxc://"):
            return mxc_url

        parts = mxc_url[6:]  # strip mxc://

        return f"{self._homeserver}/_matrix/client/v1/media/download/{parts}"
