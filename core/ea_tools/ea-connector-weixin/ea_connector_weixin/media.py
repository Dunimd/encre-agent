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

"""_WeixinMediaMixin extracted from outbound.py."""

import asyncio

import base64

import hashlib


import mimetypes

import os

import secrets


import uuid

from pathlib import Path

from typing import Any, Dict, Optional

from encre.pluginapi.fs import read_bytes, remove, temp_file

from encre.pluginapi.gateway import (
    SendResult,
)

from .common import (
    EP_SEND_MESSAGE,
    API_TIMEOUT_MS,
    MEDIA_IMAGE,
    MEDIA_VIDEO,
    MEDIA_FILE,
    MEDIA_VOICE,
    ITEM_IMAGE,
    ITEM_VOICE,
    ITEM_FILE,
    ITEM_VIDEO,
    MSG_TYPE_BOT,
    MSG_STATE_FINISH,
    _safe_id,
)

from .crypto import (
    _aes128_ecb_encrypt,
    _aes_padded_size,
)

from encre.pluginapi.system import get_logger
from .api import (
    _cdn_upload_url,
    _api_post,
    _send_message,
    _get_upload_url,
    _upload_ciphertext,
)


logger = get_logger(__name__)


class _WeixinMediaMixin:
    """Outbound delivery and media mixin for ``WeixinAdapter``."""

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an image from either a URL or a local path.

        Remote URLs are fetched to a temporary file first, because the upload
        pipeline reads from disk. That temp file is unlinked in a ``finally``
        block so a failed upload cannot leak scratch files. Local paths are
        used directly and never deleted.

        Args:
            chat_id: Destination peer.
            image_url: http(s) URL or local path, with an optional
                ``file://`` prefix.
            caption: Caption to send with the image.
            reply_to: Unused, accepted for interface compatibility.
            metadata: Forwarded to the underlying document send.

        Returns:
            The `SendResult` from the
            underlying send.
        """
        if image_url.startswith(("http://", "https://")):
            file_path = await self._download_remote_media(image_url)
            cleanup = True
        else:
            file_path = image_url.replace("file://", "")
            if not os.path.isabs(file_path):
                file_path = os.path.abspath(file_path)
            cleanup = False
        try:
            return await self.send_document(chat_id, file_path, caption=caption, metadata=metadata)
        finally:
            if cleanup and file_path and os.path.exists(file_path):
                try:
                    remove(file_path)
                except OSError:
                    pass

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> SendResult:
        """Send a local image file.

        WeChat treats an image and a document with the same wire path here, so
        this delegates straight to `send_document` and discards the
        parameters iLink does not accept.

        Args:
            chat_id: Destination peer.
            image_path: Local image path.
            caption: Optional caption.
            reply_to: Accepted and discarded.
            metadata: Forwarded to the document send.
            **kwargs: Accepted and discarded.

        Returns:
            The `SendResult`.
        """
        del reply_to, kwargs
        return await self.send_document(
            chat_id=chat_id,
            file_path=image_path,
            caption=caption,
            metadata=metadata,
        )

    async def send_document(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> SendResult:
        """Send a document attachment via the CDN upload flow.

        Args:
            chat_id: Destination peer.
            file_path: Local file to upload.
            caption: Caption text sent ahead of the attachment.
            file_name: Unused; iLink derives the name from the path.
            reply_to: Unused.
            metadata: Unused.
            **kwargs: Accepted for interface compatibility.

        Returns:
            A successful result with the message id, or a failed result naming
            the error.
        """
        del file_name, reply_to, metadata, kwargs
        if not self._send_session or not self._token:
            return SendResult(success=False, error="Not connected")
        try:
            message_id = await self._send_file(chat_id, file_path, caption or "")
            return SendResult(success=True, message_id=message_id)
        except Exception as exc:
            logger.error('%s send_document failed to=%s: %s', self.name, _safe_id(chat_id), exc)
            return SendResult(success=False, error=str(exc))

    async def send_video(
        self,
        chat_id: str,
        video_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a video attachment via the CDN upload flow.

        Args:
            chat_id: Destination peer.
            video_path: Local video path.
            caption: Optional caption.
            reply_to: Unused.
            metadata: Unused.

        Returns:
            A successful result with the message id, or a failed result.
        """
        if not self._send_session or not self._token:
            return SendResult(success=False, error="Not connected")
        try:
            message_id = await self._send_file(chat_id, video_path, caption or "")
            return SendResult(success=True, message_id=message_id)
        except Exception as exc:
            logger.error('%s send_video failed to=%s: %s', self.name, _safe_id(chat_id), exc)
            return SendResult(success=False, error=str(exc))

    async def send_voice(
        self,
        chat_id: str,
        audio_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send audio, always as a file attachment.

        Native outbound Weixin voice bubbles are not proven-working in the
        upstream reference implementation. Prefer a reliable file attachment
        fallback so users at least receive playable audio, even for .silk.

        Args:
            chat_id: Destination peer.
            audio_path: Local audio path.
            caption: Caption used as the fallback attachment label.
            reply_to: Unused.
            metadata: Unused.

        Returns:
            A successful result with the message id, or a failed result.
        """
        if not self._send_session or not self._token:
            return SendResult(success=False, error="Not connected")

        fallback_caption = caption or "[voice message as attachment]"
        try:
            message_id = await self._send_file(
                chat_id,
                audio_path,
                fallback_caption,
                force_file_attachment=True,
            )
            return SendResult(success=True, message_id=message_id)
        except Exception as exc:
            logger.error('%s send_voice failed to=%s: %s', self.name, _safe_id(chat_id), exc)
            return SendResult(success=False, error=str(exc))

    async def _download_remote_media(self, url: str) -> str:
        """Fetch a remote media URL to a temp file for upload.

        The URL is validated through the project's SSRF guard before any
        network access, since ``send_image`` may be called with content the
        agent produced rather than content the platform server handed us.

        Args:
            url: http(s) URL to fetch.

        Returns:
            The local temp file path, which the caller owns and must unlink.

        Raises:
            ValueError: When the URL fails SSRF validation.
        """
        from encre.pluginapi.web import EncreSSRFGuard

        if not EncreSSRFGuard().validate_url(url):
            raise ValueError(f"Blocked unsafe URL (SSRF protection): {url}")

        assert self._send_session is not None

        # Use asyncio.wait_for() instead of aiohttp ClientTimeout to avoid
        # "Timeout context manager should be used inside a task" errors.
        async def _do_fetch():
            """Fetch the remote media body, raising on a non-2xx status."""
            async with self._send_session.get(url) as response:
                response.raise_for_status()
                return await response.read()

        data = await asyncio.wait_for(_do_fetch(), timeout=30)
        # The suffix is derived from the path component only, so a query string
        # cannot inject a misleading extension into the temp file.
        suffix = Path(url.split("?", 1)[0]).suffix or ".bin"
        with temp_file(suffix=suffix) as handle:
            handle.write(data)
            return handle.name

    async def _send_file(
        self,
        chat_id: str,
        path: str,
        caption: str,
        force_file_attachment: bool = False,
    ) -> str:
        """Upload one local file to WeChat through the CDN pipeline.

        The pipeline: read plaintext -> derive the media shape and item
        builder -> mint a random ``filekey`` and a fresh AES key -> request an
        upload slot declaring the post-padding size -> encrypt and POST the
        ciphertext -> send the caption as a separate text message -> send the
        media item as its own message.

        The caption and the attachment are two distinct messages because iLink
        does not support a combined caption-plus-media item on this path.

        Args:
            chat_id: Destination peer.
            path: Local file path.
            caption: Caption text, sent before the attachment.
            force_file_attachment: Downgrade a ``.silk`` file to a plain
                attachment instead of a native voice bubble.

        Returns:
            The client id of the media message.
        """
        assert self._send_session is not None and self._token is not None
        plaintext = read_bytes(path)
        media_type, item_builder = self._outbound_media_builder(path, force_file_attachment=force_file_attachment)
        filekey = secrets.token_hex(16)
        aes_key = secrets.token_bytes(16)
        rawsize = len(plaintext)
        rawfilemd5 = hashlib.md5(plaintext).hexdigest()
        upload_response = await _get_upload_url(
            self._send_session,
            base_url=self._base_url,
            token=self._token,
            to_user_id=chat_id,
            media_type=media_type,
            filekey=filekey,
            rawsize=rawsize,
            rawfilemd5=rawfilemd5,
            filesize=_aes_padded_size(rawsize),
            aeskey_hex=aes_key.hex(),
        )
        upload_param = str(upload_response.get("upload_param") or "")
        upload_full_url = str(upload_response.get("upload_full_url") or "")
        ciphertext = _aes128_ecb_encrypt(plaintext, aes_key)

        # Prefer upload_full_url (direct CDN), falling back to the URL
        # constructed from upload_param. Both paths POST the ciphertext.
        if upload_full_url:
            upload_url = upload_full_url
        elif upload_param:
            upload_url = _cdn_upload_url(self._cdn_base_url, upload_param, filekey)
        else:
            raise RuntimeError(f"getUploadUrl returned neither upload_param nor upload_full_url: {upload_response}")

        encrypted_query_param = await _upload_ciphertext(
            self._send_session,
            ciphertext=ciphertext,
            upload_url=upload_url,
        )
        context_token = self._token_store.get(self._account_id, chat_id)
        # The iLink API expects aes_key as base64(hex_string), not
        # base64(raw_bytes). Sending base64(raw_bytes) causes images to render
        # as grey boxes on the receiver side because the decryption key does
        # not match what the client derives.
        aes_key_for_api = base64.b64encode(aes_key.hex().encode("ascii")).decode("ascii")
        item_kwargs = {
            "encrypt_query_param": encrypted_query_param,
            "aes_key_for_api": aes_key_for_api,
            "ciphertext_size": len(ciphertext),
            "plaintext_size": rawsize,
            "filename": Path(path).name,
            "rawfilemd5": rawfilemd5,
        }
        # Silk codec parameters are only meaningful on the native voice shape;
        # they are omitted when the file was downgraded to a plain attachment.
        if media_type == MEDIA_VOICE and path.endswith(".silk"):
            item_kwargs["encode_type"] = 6
            item_kwargs["sample_rate"] = 24000
            item_kwargs["bits_per_sample"] = 16
        media_item = item_builder(**item_kwargs)

        last_message_id = None
        if caption:
            last_message_id = f"encre-weixin-{uuid.uuid4().hex}"
            await _send_message(
                self._send_session,
                base_url=self._base_url,
                token=self._token,
                to=chat_id,
                text=self.format_message(caption),
                context_token=context_token,
                client_id=last_message_id,
            )

        last_message_id = f"encre-weixin-{uuid.uuid4().hex}"
        await _api_post(
            self._send_session,
            base_url=self._base_url,
            endpoint=EP_SEND_MESSAGE,
            payload={
                "msg": {
                    "from_user_id": "",
                    "to_user_id": chat_id,
                    "client_id": last_message_id,
                    "message_type": MSG_TYPE_BOT,
                    "message_state": MSG_STATE_FINISH,
                    "item_list": [media_item],
                    **({"context_token": context_token} if context_token else {}),
                }
            },
            token=self._token,
            timeout_ms=API_TIMEOUT_MS,
        )
        return last_message_id

    def _outbound_media_builder(self, path: str, force_file_attachment: bool = False):
        """Choose the iLink media shape and build its message item.

        Returns a pair of the ``media_type`` discriminant for
        ``getuploadurl`` and a callable that assembles the ``item_list``
        element. Returning a builder rather than a dict keeps the shared
        ``encrypt_query_param``/``aes_key`` wiring in one place, so the four
        shapes cannot drift apart.

        Shape selection: MIME type wins for image and video, ``.silk`` maps to
        a native voice bubble unless downgraded, and everything else becomes a
        generic file.

        Args:
            path: Local file path.
            force_file_attachment: Downgrade ``.silk`` to a file attachment.

        Returns:
            A ``(media_type, item_builder)`` pair.
        """
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        if mime.startswith("image/"):
            return MEDIA_IMAGE, lambda **kw: {
                "type": ITEM_IMAGE,
                "image_item": {
                    "media": {
                        "encrypt_query_param": kw["encrypt_query_param"],
                        "aes_key": kw["aes_key_for_api"],
                        "encrypt_type": 1,
                    },
                    "mid_size": kw["ciphertext_size"],
                },
            }
        if mime.startswith("video/"):
            return MEDIA_VIDEO, lambda **kw: {
                "type": ITEM_VIDEO,
                "video_item": {
                    "media": {
                        "encrypt_query_param": kw["encrypt_query_param"],
                        "aes_key": kw["aes_key_for_api"],
                        "encrypt_type": 1,
                    },
                    "video_size": kw["ciphertext_size"],
                    "play_length": kw.get("play_length", 0),
                    "video_md5": kw.get("rawfilemd5", ""),
                },
            }
        if path.endswith(".silk") and not force_file_attachment:
            return MEDIA_VOICE, lambda **kw: {
                "type": ITEM_VOICE,
                "voice_item": {
                    "media": {
                        "encrypt_query_param": kw["encrypt_query_param"],
                        "aes_key": kw["aes_key_for_api"],
                        "encrypt_type": 1,
                    },
                    "encode_type": kw.get("encode_type"),
                    "bits_per_sample": kw.get("bits_per_sample"),
                    "sample_rate": kw.get("sample_rate"),
                    "playtime": kw.get("playtime", 0),
                },
            }
        if mime.startswith("audio/"):
            return MEDIA_FILE, lambda **kw: {
                "type": ITEM_FILE,
                "file_item": {
                    "media": {
                        "encrypt_query_param": kw["encrypt_query_param"],
                        "aes_key": kw["aes_key_for_api"],
                        "encrypt_type": 1,
                    },
                    "file_name": kw["filename"],
                    "len": str(kw["plaintext_size"]),
                },
            }
        return MEDIA_FILE, lambda **kw: {
            "type": ITEM_FILE,
            "file_item": {
                "media": {
                    "encrypt_query_param": kw["encrypt_query_param"],
                    "aes_key": kw["aes_key_for_api"],
                    "encrypt_type": 1,
                },
                "file_name": kw["filename"],
                "len": str(kw["plaintext_size"]),
            },
        }
