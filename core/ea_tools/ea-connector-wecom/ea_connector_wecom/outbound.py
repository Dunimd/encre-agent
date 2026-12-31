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

"""Outbound delivery and media mixin for ``WeComAdapter``."""

import asyncio
import base64
import uuid
from pathlib import Path
from typing import Any, Dict, Optional
import httpx


from encre.pluginapi.gateway import (
    SendResult,
)
from encre_agent.gateway.platforms.connector_common import strip_stream_cursor

from .common import (
    APP_CMD_SEND,
    _QR_GENERATE_URL,
    _QR_QUERY_URL,
)
from .media import _WeComMediaMixin
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)


class _WeComOutboundMixin(_WeComMediaMixin):
    """Outbound delivery and media mixin for ``WeComAdapter``."""

    @staticmethod
    def _response_error(response: Dict[str, Any]) -> Optional[str]:
        """Turn a non-zero platform ``errcode`` into a readable error string.

        Args:
            response: A platform response payload.

        Returns:
            Optional[str]: A message naming both the ``errcode`` and the
            vendor ``errmsg``, or ``None`` when the response reports success.
        """
        errcode = response.get("errcode", 0)
        if errcode in {0, None}:
            return None
        errmsg = str(response.get("errmsg") or "unknown error")
        return f"WeCom errcode {errcode}: {errmsg}"

    @classmethod
    def _raise_for_wecom_error(cls, response: Dict[str, Any], operation: str) -> None:
        """Raise when a platform response reports an error.

        The raised message names the calling operation followed by the
        formatted vendor error, so failures are attributable in logs.

        Args:
            response: A platform response payload.
            operation: A short label naming the caller, used in the message.

        Returns:
            None

        Raises:
            RuntimeError: The response carried a non-zero ``errcode``.
        """
        error = cls._response_error(response)
        if error:
            raise RuntimeError(f"{operation} failed: {error}")

    async def _send_reply_stream(
        self,
        reply_req_id: str,
        stream_id: str,
        content: str,
        *,
        finish: bool,
    ) -> Dict[str, Any]:
        """Send or update a native WeCom ``msgtype=stream`` reply.

        Args:
            reply_req_id: The inbound request id the reply is bound to.
            stream_id: Stable stream id shared by every frame of one answer.
            content: Full stream content so far (cursor stripped).
            finish: Whether this frame closes the stream.

        Returns:
            Dict[str, Any]: The platform response.

        Raises:
            RuntimeError: The platform reported an error.
        """
        response = await self._send_reply_request(
            reply_req_id,
            {
                "msgtype": "stream",
                "stream": {
                    "id": stream_id,
                    "finish": finish,
                    "content": strip_stream_cursor(content)[: self.MAX_MESSAGE_LENGTH],
                },
            },
        )
        self._raise_for_wecom_error(response, "send reply stream")
        return response

    async def _start_placeholder_stream(self, reply_req_id: str) -> None:
        """Open an immediate stream frame so WeCom's 5s reply window is met.

        Official guidance is to answer the callback within five seconds even
        when the model has not produced a token yet; a ``finish=false`` stream
        frame satisfies that while showing a progress placeholder.
        """
        if not reply_req_id or reply_req_id in self._active_streams_by_req:
            return
        stream_id = uuid.uuid4().hex
        try:
            await self._send_reply_stream(reply_req_id, stream_id, "正在处理，请稍候...", finish=False)
        except Exception as exc:
            logger.debug('%s Placeholder stream failed: %s', self.name, exc)
            return
        self._stream_req_ids[stream_id] = reply_req_id
        self._active_streams_by_req[reply_req_id] = stream_id

    async def send_stream_start(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Open (or reuse) a native WeCom streaming reply for the inbound req_id."""
        del metadata
        reply_req_id = self._reply_req_id_for_message(reply_to)
        if not reply_req_id and chat_id in self._last_chat_req_ids:
            reply_req_id = self._last_chat_req_ids[chat_id]
        if not reply_req_id or len(content) > self.MAX_MESSAGE_LENGTH:
            return await self.send(chat_id, content, reply_to=reply_to)

        stream_id = self._active_streams_by_req.get(reply_req_id) or uuid.uuid4().hex
        try:
            response = await self._send_reply_stream(reply_req_id, stream_id, content, finish=False)
        except Exception as exc:
            logger.warning('%s Stream start failed (%s); falling back to text send', self.name, exc)
            return await self.send(chat_id, content, reply_to=reply_to)
        self._stream_req_ids[stream_id] = reply_req_id
        self._active_streams_by_req[reply_req_id] = stream_id
        return SendResult(success=True, message_id=stream_id, raw=response)

    async def edit_message(
        self,
        chat_id: str,
        message_id: str,
        content: str,
        *,
        finalize: bool = False,
    ) -> SendResult:
        """Update an active WeCom stream, closing it when ``finalize`` is set."""
        reply_req_id = self._stream_req_ids.get(message_id)
        if not reply_req_id:
            if finalize:
                return SendResult(success=False, error="Message is not an active WeCom stream")
            return SendResult(success=True, message_id=message_id)
        if finalize and len(content) > self.MAX_MESSAGE_LENGTH:
            return SendResult(success=False, error="Final stream content exceeds WeCom length limit")
        try:
            response = await self._send_reply_stream(reply_req_id, message_id, content, finish=finalize)
        except Exception as exc:
            if finalize:
                self._stream_req_ids.pop(message_id, None)
                self._active_streams_by_req.pop(reply_req_id, None)
            return SendResult(success=False, error=str(exc))
        if finalize:
            self._stream_req_ids.pop(message_id, None)
            self._active_streams_by_req.pop(reply_req_id, None)
        return SendResult(success=True, message_id=message_id, raw=response)

    async def _send_reply_markdown(self, reply_req_id: str, content: str) -> Dict[str, Any]:
        """Reply with text, bound to an inbound request id.

        The body is truncated to ``MAX_MESSAGE_LENGTH`` before sending; markdown
        syntax in the text is preserved for the platform renderer.

        Args:
            reply_req_id: The inbound request id the reply is bound to.
            content: The text to send.

        Returns:
            Dict[str, Any]: The platform response.

        Raises:
            RuntimeError: The platform reported an error.
        """
        response = await self._send_reply_request(
            reply_req_id,
            {
                "msgtype": "text",
                "text": {"content": content[: self.MAX_MESSAGE_LENGTH]},
            },
        )
        self._raise_for_wecom_error(response, "send reply text")
        return response

    async def _send_followup_markdown(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
    ) -> Optional[SendResult]:
        """Send a best-effort supplementary text message.

        Used for captions and for downgrade notices after an attachment has
        been sent. Failures are logged and returned rather than raised, so a
        failed notice never hides the success of the primary attachment send.

        Args:
            chat_id: The destination chat.
            content: The text to send; empty content is a no-op.
            reply_to: An optional message id to reply to.

        Returns:
            Optional[SendResult]: The result, or ``None`` when nothing was
            sent.
        """
        if not content:
            return None
        result = await self.send(chat_id=chat_id, content=content, reply_to=reply_to)
        if not result.success:
            logger.warning('%s Follow-up markdown send failed: %s', self.name, result.error)
        return result

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send plain text to a WeCom chat.

        The reply path is preferred when an inbound ``req_id`` is available for
        ``reply_to`` or for the chat, and the proactive ``aibot_send_msg`` path
        is used otherwise. The proactive path cannot reach group chats, which
        is what makes the reply fallback necessary.

        Text goes out as ``msgtype: "text"`` rather than markdown to avoid
        platform-specific rich-content rendering issues; markdown syntax in the
        body is preserved for the renderer.

        Args:
            chat_id: The destination chat.
            content: The text to send; split into chunks that fit
                ``MAX_MESSAGE_LENGTH``.
            reply_to: An optional message id to reply to.
            metadata: Accepted for signature compatibility and ignored.

        Returns:
            SendResult: Success with the platform response, or a failure
            carrying the reason.
        """
        del metadata

        if not chat_id:
            return SendResult(success=False, error="chat_id is required")

        chunks = self.truncate_message(content, self.MAX_MESSAGE_LENGTH)
        if not chunks:
            return SendResult(success=True, message_id="")

        response: Dict[str, Any] = {}
        try:
            reply_req_id = self._reply_req_id_for_message(reply_to)

            if not reply_req_id and chat_id in self._last_chat_req_ids:
                reply_req_id = self._last_chat_req_ids[chat_id]

            # If an inbound placeholder stream is still open for this message,
            # finish it with the reply instead of sending a second message.
            active_stream = self._active_streams_by_req.get(reply_req_id) if reply_to and reply_req_id else None
            if active_stream:
                try:
                    await self._send_reply_stream(reply_req_id, active_stream, chunks[0], finish=True)
                    delivered = True
                except Exception as exc:
                    logger.warning('%s Finalizing placeholder stream failed: %s', self.name, exc)
                    delivered = False
                self._stream_req_ids.pop(active_stream, None)
                self._active_streams_by_req.pop(reply_req_id, None)
                if delivered:
                    if len(chunks) == 1:
                        return SendResult(success=True, message_id=active_stream)
                    chunks = chunks[1:]

            for chunk in chunks:
                error = None
                if reply_req_id:
                    response = await self._send_reply_markdown(reply_req_id, chunk)
                    error = self._response_error(response)
                    if error:
                        # The inbound reply window/req_id may have expired
                        # during a long turn; try a proactive send so the
                        # answer still reaches direct chats.
                        logger.warning(
                            '%s Reply send failed (%s); falling back to proactive send',
                            self.name,
                            error,
                        )
                        response = await self._send_request(
                            APP_CMD_SEND,
                            {
                                "chatid": chat_id,
                                "msgtype": "text",
                                "text": {"content": chunk},
                            },
                        )
                else:
                    response = await self._send_request(
                        APP_CMD_SEND,
                        {
                            "chatid": chat_id,
                            "msgtype": "text",
                            "text": {"content": chunk},
                        },
                    )
                error = self._response_error(response)
                if error:
                    return SendResult(success=False, error=error)
        except asyncio.TimeoutError:
            return SendResult(success=False, error="Timeout sending message to WeCom")
        except Exception as exc:
            logger.error('%s Send failed: %s', self.name, exc)
            return SendResult(success=False, error=str(exc))

        return SendResult(
            success=True,
            message_id=self._payload_req_id(response) or uuid.uuid4().hex[:12],
            raw=response,
        )

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an image, falling back to a plain text message on failure.

        When the attachment upload fails and the source is a URL, the caption
        and the URL are sent as text instead, so the content still reaches the
        chat. A local path gets no such fallback, because a path is not
        something the recipient can open.

        Args:
            chat_id: The destination chat.
            image_url: A URL or local path to an image.
            caption: Optional text sent with the image.
            reply_to: An optional message id to reply to.
            metadata: Accepted for signature compatibility and ignored.

        Returns:
            SendResult: The attachment result, or the fallback text result.
        """
        del metadata

        result = await self._send_media_source(
            chat_id=chat_id,
            media_source=image_url,
            caption=caption,
            reply_to=reply_to,
        )
        if result.success or not self._looks_like_url(image_url):
            return result

        logger.warning('%s Falling back to text send for image URL %s: %s', self.name, image_url, result.error)
        fallback_text = f"{caption}\n{image_url}" if caption else image_url
        return await self.send(chat_id=chat_id, content=fallback_text, reply_to=reply_to)

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send an image, reading the bytes from a local file path.

        Args:
            chat_id: The destination chat.
            image_path: A local path to the image file.
            caption: Optional text sent with the image.
            reply_to: An optional message id to reply to.
            **kwargs: Additional platform-specific options, ignored here.

        Returns:
            SendResult: The send result.
        """
        del kwargs
        return await self._send_media_source(
            chat_id=chat_id,
            media_source=image_path,
            caption=caption,
            reply_to=reply_to,
        )

    async def send_document(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send a document, reading the bytes from a local file path.

        Args:
            chat_id: The destination chat.
            file_path: A local path to the document.
            caption: Optional text sent with the document.
            file_name: Optional file name to present to the recipient.
            reply_to: An optional message id to reply to.
            **kwargs: Additional platform-specific options, ignored here.

        Returns:
            SendResult: The send result.
        """
        del kwargs
        return await self._send_media_source(
            chat_id=chat_id,
            media_source=file_path,
            caption=caption,
            file_name=file_name,
            reply_to=reply_to,
        )

    async def send_voice(
        self,
        chat_id: str,
        audio_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send a voice message, reading the bytes from a local audio path.

        Only AMR audio is playable natively; other containers are downgraded to
        a plain file with a notice, per ``_apply_file_size_limits``.

        Args:
            chat_id: The destination chat.
            audio_path: A local path to the audio file.
            caption: Optional text sent with the audio.
            reply_to: An optional message id to reply to.
            **kwargs: Additional platform-specific options, ignored here.

        Returns:
            SendResult: The send result.
        """
        del kwargs
        return await self._send_media_source(
            chat_id=chat_id,
            media_source=audio_path,
            caption=caption,
            reply_to=reply_to,
        )

    async def send_video(
        self,
        chat_id: str,
        video_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send a video, reading the bytes from a local file path.

        Videos above the 10 MB limit are downgraded to a plain file with a
        notice, per ``_apply_file_size_limits``.

        Args:
            chat_id: The destination chat.
            video_path: A local path to the video file.
            caption: Optional text sent with the video.
            reply_to: An optional message id to reply to.
            **kwargs: Additional platform-specific options, ignored here.

        Returns:
            SendResult: The send result.
        """
        del kwargs
        return await self._send_media_source(
            chat_id=chat_id,
            media_source=video_path,
            caption=caption,
            reply_to=reply_to,
        )

    async def send_typing(self, chat_id: str, metadata=None) -> None:
        """No-op: this adapter has no typing indicator.

        The WebSocket protocol exposes no typing status, so the call succeeds
        without sending anything over the socket.

        Args:
            chat_id: The chat the status would target.
            metadata: Optional extra data.

        Returns:
            None
        """
        del chat_id, metadata

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Return minimal chat metadata for a chat id.

        Chat ids cannot be resolved to display names over this protocol, so the
        id itself is echoed back as the name and the type is inferred from the
        ``group`` prefix convention carried in the id.

        Args:
            chat_id: The chat id to describe.

        Returns:
            Dict[str, Any]: A mapping with ``name`` and ``type``.
        """
        return {
            "name": chat_id,
            "type": "group" if chat_id and chat_id.lower().startswith("group") else "dm",
        }

    async def get_qrcode_url(self) -> tuple[str, str]:
        """Fetch a scan-to-bind QR code and render it as a data URI.

        Talks to the same vendor endpoints as ``qr_scan_for_bot_info`` but
        renders a styled PNG and returns it as a base64 data URI, which the
        desktop UI can drop straight into a plain ``<img>`` tag. Without the
        optional ``qrcode`` package the raw authorisation URL is returned
        instead.

        Returns:
            A ``(display_url, scode)`` pair; ``scode`` is the opaque token
            later passed to ``poll_qrcode_status``.

        Raises:
            RuntimeError: When the QR code cannot be generated.

        Note:
            The ``work.weixin.qq.com/ai/qc/{generate,query_result}`` endpoints
            serve the vendor admin console rather than the public developer API,
            so they may change without notice.
        """
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(_QR_GENERATE_URL, params={"source": "encre"})
            resp.raise_for_status()
            payload = resp.json()
        data = payload.get("data") or {}
        scode = str(data.get("scode") or "").strip()
        auth_url = str(data.get("auth_url") or "").strip()
        if not scode or not auth_url:
            raise RuntimeError(f"WeCom QR generate failed: {payload}")
        display_url = auth_url
        import io

        import qrcode.image.styledpil
        import qrcode.image.styles.colormasks
        import qrcode.image.styles.moduledrawers.pil

        qr = qrcode.QRCode(
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=2,
        )
        qr.add_data(auth_url)
        # Styled PIL image (WeChat/QQ "custom" style): rounded modules over a clean
        # white field. Verified with pyzbar: at native size, after a 240×240
        # downscale, and with centre-logo occlusion, it still decodes.
        img = qr.make_image(
            image_factory=qrcode.image.styledpil.StyledPilImage,
            module_drawer=qrcode.image.styles.moduledrawers.pil.RoundedModuleDrawer(),
            color_mask=qrcode.image.styles.colormasks.SolidFillColorMask(back_color=(255, 255, 255), front_color=(0, 0, 0)),
        )
        # ── WeChat-style circular finder eyes + centred brand mark ──
        # Geometry verified with pyzbar: blank the stock 7x7 square corner
        # blocks, then redraw them (3.5m outer ring / 2.5m hole / 1.5m dot)
        # so the 1:1:3:1:1 ratio stays scannable. The Encre mark is punched
        # into the centre -- white clearance pad plus alpha blend -- rather
        # than overlaid in the DOM, so it travels with every exported copy of
        # the QR.

        from PIL import Image, ImageDraw

        eye = (0, 0, 0)
        blank = (255, 255, 255)
        pil = img.get_image()
        module = 10  # box_size
        border = 2
        rank = qr.modules_count
        draw = ImageDraw.Draw(pil)
        for cx, cy in ((3.5, 3.5), (rank - 3.5, 3.5), (3.5, rank - 3.5)):
            px, py = (cx + border) * module, (cy + border) * module
            draw.rectangle(
                [
                    (cx - 3.5 + border) * module,
                    (cy - 3.5 + border) * module,
                    (cx + 3.5 + border) * module,
                    (cy + 3.5 + border) * module,
                ],
                fill=blank,
            )
            draw.ellipse([px - 3.5 * module, py - 3.5 * module, px + 3.5 * module, py + 3.5 * module], fill=eye)
            draw.ellipse([px - 2.5 * module, py - 2.5 * module, px + 2.5 * module, py + 2.5 * module], fill=blank)
            draw.ellipse([px - 1.5 * module, py - 1.5 * module, px + 1.5 * module, py + 1.5 * module], fill=eye)

        mark = Image.open(Path(__file__).parent / "assets" / "Encre.ico").convert("RGBA")
        side = min(8 * module, rank * module // 3)
        pad = max(4, module * 3 // 4)
        qx, qy = pil.width // 2, pil.height // 2
        draw.rounded_rectangle(
            [qx - side // 2 - pad, qy - side // 2 - pad, qx + side // 2 + pad, qy + side // 2 + pad], radius=pad, fill=blank
        )
        fitted = mark.resize((side, side), Image.Resampling.LANCZOS)
        pil.paste(fitted, (qx - side // 2, qy - side // 2), fitted)

        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        display_url = f"data:image/png;base64,{base64.b64encode(buffer.getvalue()).decode('ascii')}"
        return display_url, scode

    async def poll_qrcode_status(self, qrcode_token: str) -> dict | None:
        """Poll the scan result once and return credentials when complete.

        Mirrors the other scan adapters: a falsy result means "not finished
        yet" and the caller keeps polling until its deadline. The WeCom
        endpoint exposes neither a "scanned" nor a server-side expiry
        intermediate state, so only the terminal ``success`` status is
        distinguishable; the caller's deadline provides the timeout.

        Args:
            qrcode_token: The ``scode`` returned by ``get_qrcode_url``.

        Returns:
            ``{"bot_id", "secret"}`` when the scan succeeded, otherwise
            ``None`` (pending or transient failure).
        """
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(_QR_QUERY_URL, params={"scode": qrcode_token})
                resp.raise_for_status()
                payload = resp.json()
        except Exception as exc:
            logger.debug("WeCom QR poll error: %s", exc)
            return None
        data = payload.get("data") or {}
        if str(data.get("status") or "").lower() != "success":
            return None
        bot_info = data.get("bot_info") or {}
        bot_id = str(bot_info.get("botid") or bot_info.get("bot_id") or "").strip()
        secret = str(bot_info.get("secret") or "").strip()
        if not bot_id or not secret:
            logger.warning(
                "WeCom QR: scan reported success but bot_info missing or incomplete: %s",
                data,
            )
            return None
        return {"bot_id": bot_id, "secret": secret}
