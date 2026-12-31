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

"""_WeComMediaMixin extracted from outbound.py."""

import asyncio

import base64

import hashlib


import mimetypes

import re

import uuid

from pathlib import Path

from typing import Any, Dict, Optional, Tuple

from urllib.parse import unquote, urlparse

import httpx

from encre.pluginapi.fs import read_bytes

from encre.pluginapi.gateway import (
    SendResult,
)


from encre.pluginapi.system import get_logger
from .common import (
    APP_CMD_SEND,
    APP_CMD_UPLOAD_MEDIA_INIT,
    APP_CMD_UPLOAD_MEDIA_CHUNK,
    APP_CMD_UPLOAD_MEDIA_FINISH,
    IMAGE_MAX_BYTES,
    VIDEO_MAX_BYTES,
    VOICE_MAX_BYTES,
    ABSOLUTE_MAX_BYTES,
    UPLOAD_CHUNK_SIZE,
    MAX_UPLOAD_CHUNKS,
    VOICE_SUPPORTED_MIMES,
)


logger = get_logger(__name__)


class _WeComMediaMixin:
    """Outbound delivery and media mixin for ``WeComAdapter``."""

    @staticmethod
    def _guess_mime_type(filename: str) -> str:
        """Infer a MIME type from a file name.

        ``audio/amr`` is handled explicitly because the platform audio
        container is not always present in the system MIME database, and it
        is the only voice format the platform will accept.

        Args:
            filename: The file name to inspect.

        Returns:
            str: The inferred MIME type, or ``application/octet-stream`` when
            neither the extension database nor the AMR rule applies.
        """
        mime_type = mimetypes.guess_type(filename)[0]
        if mime_type:
            return mime_type
        if Path(filename).suffix.lower() == ".amr":
            return "audio/amr"
        return "application/octet-stream"

    @staticmethod
    def _normalize_content_type(content_type: str, filename: str) -> str:
        """Normalise a response content type into a usable MIME type.

        Strips parameters such as ``; charset=utf-8`` and canonicalises the
        ambiguous ``application/octet-stream`` and ``text/plain`` values back
        to a type inferred from the file name, since many download servers
        return exactly those two regardless of the actual payload.

        Args:
            content_type: The response content type, possibly with params.
            filename: The resolved file name, used for the fallback.

        Returns:
            str: The normalised MIME type.
        """
        normalized = str(content_type or "").split(";", 1)[0].strip().lower()
        guessed = _WeComMediaMixin._guess_mime_type(filename)
        if not normalized:
            return guessed
        if normalized in {"application/octet-stream", "text/plain"}:
            return guessed
        return normalized

    @staticmethod
    def _detect_wecom_media_type(content_type: str) -> str:
        """Map a MIME type onto the platform's attachment kinds.

        The platform distinguishes image, video, voice and generic file, each
        of which carries its own size limit and its own message payload shape.
        Any audio type maps to voice, with ``application/ogg`` accepted as
        well because some clients label OGG audio that way.

        Args:
            content_type: The MIME type to classify.

        Returns:
            str: ``"image"``, ``"video"``, ``"voice"`` or ``"file"``.
        """
        mime_type = str(content_type or "").strip().lower()
        if mime_type.startswith("image/"):
            return "image"
        if mime_type.startswith("video/"):
            return "video"
        if mime_type.startswith("audio/") or mime_type == "application/ogg":
            return "voice"
        return "file"

    @staticmethod
    def _apply_file_size_limits(file_size: int, detected_type: str, content_type: Optional[str] = None) -> Dict[str, Any]:
        """Enforce the platform's per-kind attachment size limits.

        Anything past the absolute 20 MB ceiling is rejected outright. Below
        it, a type that exceeds its own limit (image or video 10 MB, voice
        2 MB) is downgraded to a plain file rather than rejected, because the
        bytes still arrive safely that way. Voice is additionally downgraded
        when its container is not one of ``VOICE_SUPPORTED_MIMES``, since the
        platform only plays AMR audio natively.

        Args:
            file_size: Payload size in bytes.
            detected_type: The classified attachment kind.
            content_type: The MIME type, used for the voice format check.

        Returns:
            Dict[str, Any]: ``final_type``, ``rejected``, ``reject_reason``,
            ``downgraded`` and ``downgrade_note``.
        """
        file_size_mb = file_size / (1024 * 1024)
        normalized_type = str(detected_type or "file").lower()
        normalized_content_type = str(content_type or "").strip().lower()

        if file_size > ABSOLUTE_MAX_BYTES:
            return {
                "final_type": normalized_type,
                "rejected": True,
                "reject_reason": (
                    f"File size {file_size_mb:.2f}MB exceeds WeCom's 20MB maximum limit and cannot be sent."
                    "Please try compressing the file or reducing its size."
                ),
                "downgraded": False,
                "downgrade_note": None,
            }

        if normalized_type == "image" and file_size > IMAGE_MAX_BYTES:
            return {
                "final_type": "file",
                "rejected": False,
                "reject_reason": None,
                "downgraded": True,
                "downgrade_note": f"Image size {file_size_mb:.2f}MB exceeds 10MB limit, sent as file instead",
            }

        if normalized_type == "video" and file_size > VIDEO_MAX_BYTES:
            return {
                "final_type": "file",
                "rejected": False,
                "reject_reason": None,
                "downgraded": True,
                "downgrade_note": f"Video size {file_size_mb:.2f}MB exceeds 10MB limit, sent as file instead",
            }

        if normalized_type == "voice":
            if normalized_content_type and normalized_content_type not in VOICE_SUPPORTED_MIMES:
                return {
                    "final_type": "file",
                    "rejected": False,
                    "reject_reason": None,
                    "downgraded": True,
                    "downgrade_note": (
                        f"Voice format {normalized_content_type} is not supported; WeCom only supports AMR, sent as file instead"
                    ),
                }
            if file_size > VOICE_MAX_BYTES:
                return {
                    "final_type": "file",
                    "rejected": False,
                    "reject_reason": None,
                    "downgraded": True,
                    "downgrade_note": f"Voice size {file_size_mb:.2f}MB exceeds 2MB limit, sent as file instead",
                }

        return {
            "final_type": normalized_type,
            "rejected": False,
            "reject_reason": None,
            "downgraded": False,
            "downgrade_note": None,
        }

    @staticmethod
    def _decrypt_file_bytes(encrypted_data: bytes, aes_key: str) -> bytes:
        """Decrypt an attachment with its per-file AES-256-CBC key.

        The key arrives base64 encoded and unpadded. The IV is the first 16
        bytes of the decoded key, the same convention used by the
        ``wecom_crypto`` callback codec. PKCS#7 padding is validated after
        decryption rather than trusted blindly.

        Args:
            encrypted_data: The ciphertext.
            aes_key: The base64-encoded 256-bit key.

        Returns:
            bytes: The decrypted, unpadded bytes.

        Raises:
            ValueError: The inputs are empty, the key decodes to the wrong
            length, or the padding is invalid.
        """
        if not encrypted_data:
            raise ValueError("encrypted_data is empty")
        if not aes_key:
            raise ValueError("aes_key is required")

        # WeCom delivers the key without base64 padding, so realign it before
        # decoding.
        aes_key = aes_key + "=" * ((4 - len(aes_key) % 4) % 4)
        key = base64.b64decode(aes_key)
        if len(key) != 32:
            raise ValueError(f"Invalid WeCom AES key length: expected 32 bytes, got {len(key)}")

        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

        cipher = Cipher(algorithms.AES(key), modes.CBC(key[:16]))
        decryptor = cipher.decryptor()
        decrypted = decryptor.update(encrypted_data) + decryptor.finalize()

        pad_len = decrypted[-1]
        if pad_len < 1 or pad_len > 32 or pad_len > len(decrypted):
            raise ValueError(f"Invalid PKCS#7 padding value: {pad_len}")
        if any(byte != pad_len for byte in decrypted[-pad_len:]):
            raise ValueError("Invalid PKCS#7 padding: padding bytes mismatch")

        return decrypted[:-pad_len]

    async def _download_remote_bytes(
        self,
        url: str,
        max_bytes: int,
    ) -> Tuple[bytes, Dict[str, str]]:
        """Stream a remote media URL into memory with size and SSRF checks.

        The URL is validated against the SSRF guard before any request leaves
        the process. The size limit is enforced twice: against the declared
        ``Content-Length`` header, and, because that header is optional and
        untrusted, against the accumulated byte count while streaming.

        A temporary client is created and closed when the adapter has no
        shared one, so this stays safe to call outside a connected adapter.

        Args:
            url: The URL to download.
            max_bytes: Maximum number of bytes to accept.

        Returns:
            Tuple[bytes, Dict[str, str]]: The downloaded bytes and the
            lower-cased response headers.

        Raises:
            ValueError: The URL fails the SSRF check, or the payload exceeds
                ``max_bytes``.
        """
        from encre.pluginapi.web import EncreSSRFGuard

        if not EncreSSRFGuard().validate_url(url):
            raise ValueError(f"Blocked unsafe URL (SSRF protection): {url[:80]}")

        client = self._http_client or httpx.AsyncClient(timeout=30.0, follow_redirects=True)
        created_client = client is not self._http_client
        try:
            async with client.stream(
                "GET",
                url,
                headers={
                    "User-Agent": "EncreAgent/1.0",
                    "Accept": "*/*",
                },
            ) as response:
                response.raise_for_status()
                headers = {key.lower(): value for key, value in response.headers.items()}
                content_length = headers.get("content-length")
                if content_length and content_length.isdigit() and int(content_length) > max_bytes:
                    raise ValueError(f"Remote media exceeds WeCom limit: {int(content_length)} bytes > {max_bytes} bytes")

                data = bytearray()
                async for chunk in response.aiter_bytes():
                    data.extend(chunk)
                    if len(data) > max_bytes:
                        raise ValueError(f"Remote media exceeds WeCom limit while downloading: {len(data)} bytes > {max_bytes} bytes")

                return bytes(data), headers
        finally:
            if created_client:
                await client.aclose()

    @staticmethod
    def _looks_like_url(media_source: str) -> bool:
        """Report whether a media source value is an http(s) URL.

        Args:
            media_source: A URL or a local path.

        Returns:
            bool: ``True`` for http or https schemes.
        """
        parsed = urlparse(str(media_source or ""))
        return parsed.scheme in {"http", "https"}

    async def _load_outbound_media(
        self,
        media_source: str,
        file_name: Optional[str] = None,
    ) -> Tuple[bytes, str, str]:
        """Load an outbound media source into memory.

        Accepts an http(s) URL, a ``file:`` URL, or a bare local path; relative
        paths are resolved against the current working directory. An
        unreplaced markdown-style placeholder, still wrapped in angle brackets,
        is rejected explicitly so a templating bug surfaces as a clear error
        rather than as a missing-file failure.

        Args:
            media_source: The URL or path to load.
            file_name: A preferred file name, overriding any inferred one.

        Returns:
            Tuple[bytes, str, str]: The bytes, the content type, and the
            resolved file name.

        Raises:
            ValueError: The source is empty or is an unreplaced placeholder.
            FileNotFoundError: The local file does not exist.
        """
        source = str(media_source or "").strip()
        if not source:
            raise ValueError("media source is required")
        if re.fullmatch(r"<[^>\n]+>", source):
            raise ValueError(f"Media placeholder was not replaced with a real file path: {source}")

        parsed = urlparse(source)
        if parsed.scheme in {"http", "https"}:
            data, headers = await self._download_remote_bytes(source, max_bytes=ABSOLUTE_MAX_BYTES)
            content_disposition = headers.get("content-disposition")
            resolved_name = file_name or self._guess_filename(source, content_disposition, headers.get("content-type", ""))
            content_type = self._normalize_content_type(headers.get("content-type", ""), resolved_name)
            return data, content_type, resolved_name

        if parsed.scheme == "file":
            local_path = Path(unquote(parsed.path)).expanduser()
        else:
            local_path = Path(source).expanduser()

        if not local_path.is_absolute():
            local_path = (Path.cwd() / local_path).resolve()

        if not local_path.exists() or not local_path.is_file():
            raise FileNotFoundError(f"Media file not found: {local_path}")

        data = read_bytes(local_path)
        resolved_name = file_name or local_path.name
        content_type = self._normalize_content_type("", resolved_name)
        return data, content_type, resolved_name

    async def _prepare_outbound_media(
        self,
        media_source: str,
        file_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Load and validate an outbound media source before uploading.

        Loads the bytes, classifies them into a platform attachment kind, and
        applies the size limits. The returned mapping drives the upload path:
        ``rejected`` means the file cannot be sent at all, while ``downgraded``
        means it is sent as a plain file and a notice should be shown.

        Args:
            media_source: The URL or path to load.
            file_name: A preferred file name.

        Returns:
            Dict[str, Any]: ``data``, ``content_type``, ``file_name``,
            ``detected_type``, plus the ``_apply_file_size_limits`` keys.
        """
        data, content_type, resolved_name = await self._load_outbound_media(media_source, file_name=file_name)
        detected_type = self._detect_wecom_media_type(content_type)
        size_check = self._apply_file_size_limits(len(data), detected_type, content_type)
        return {
            "data": data,
            "content_type": content_type,
            "file_name": resolved_name,
            "detected_type": detected_type,
            **size_check,
        }

    async def _upload_media_bytes(self, data: bytes, media_type: str, filename: str) -> Dict[str, Any]:
        """Upload bytes through the three-step chunked media upload flow.

        ``aibot_upload_media_init`` declares the payload and yields an
        ``upload_id``; the data then goes out in ``UPLOAD_CHUNK_SIZE`` pieces,
        base64 encoded; ``aibot_upload_media_finish`` finalises the upload and
        returns the ``media_id`` to attach to a message. Chunk indexes are
        0-based to match the official SDK.

        Args:
            data: The payload bytes.
            media_type: The classified attachment kind.
            filename: The file name to report.

        Returns:
            Dict[str, Any]: ``type``, ``media_id`` and ``created_at``.

        Raises:
            ValueError: The payload is empty, or the chunk count exceeds
                ``MAX_UPLOAD_CHUNKS``.
            RuntimeError: A step reported an error or omitted its id.
        """
        if not data:
            raise ValueError("Cannot upload empty media")

        total_size = len(data)
        total_chunks = (total_size + UPLOAD_CHUNK_SIZE - 1) // UPLOAD_CHUNK_SIZE
        if total_chunks > MAX_UPLOAD_CHUNKS:
            raise ValueError(f"File too large: {total_chunks} chunks exceeds maximum of {MAX_UPLOAD_CHUNKS} chunks")

        init_response = await self._send_request(
            APP_CMD_UPLOAD_MEDIA_INIT,
            {
                "type": media_type,
                "filename": filename,
                "total_size": total_size,
                "total_chunks": total_chunks,
                "md5": hashlib.md5(data).hexdigest(),
            },
        )
        self._raise_for_wecom_error(init_response, "media upload init")

        init_body = init_response.get("body") if isinstance(init_response.get("body"), dict) else {}
        upload_id = str(init_body.get("upload_id") or "").strip()
        if not upload_id:
            raise RuntimeError(f"media upload init failed: missing upload_id in response {init_response}")

        for chunk_index, start in enumerate(range(0, total_size, UPLOAD_CHUNK_SIZE)):
            chunk = data[start : start + UPLOAD_CHUNK_SIZE]
            chunk_response = await self._send_request(
                APP_CMD_UPLOAD_MEDIA_CHUNK,
                {
                    "upload_id": upload_id,
                    # Zero-based chunk indexes, as expected by the official SDK.
                    "chunk_index": chunk_index,
                    "base64_data": base64.b64encode(chunk).decode("ascii"),
                },
            )
            self._raise_for_wecom_error(chunk_response, f"media upload chunk {chunk_index}")

        finish_response = await self._send_request(
            APP_CMD_UPLOAD_MEDIA_FINISH,
            {"upload_id": upload_id},
        )
        self._raise_for_wecom_error(finish_response, "media upload finish")

        finish_body = finish_response.get("body") if isinstance(finish_response.get("body"), dict) else {}
        media_id = str(finish_body.get("media_id") or "").strip()
        if not media_id:
            raise RuntimeError(f"media upload finish failed: missing media_id in response {finish_response}")

        return {
            "type": str(finish_body.get("type") or media_type),
            "media_id": media_id,
            "created_at": finish_body.get("created_at"),
        }

    async def _send_media_message(self, chat_id: str, media_type: str, media_id: str) -> Dict[str, Any]:
        """Send an uploaded attachment proactively into a chat.

        The payload nests the attachment under a key equal to its kind, which
        is how the platform distinguishes image, video, voice and file bodies.
        Note that this proactive path is unavailable in group chats.

        Args:
            chat_id: The destination chat.
            media_type: The attachment kind.
            media_id: The id returned by the upload flow.

        Returns:
            Dict[str, Any]: The platform response.

        Raises:
            RuntimeError: The platform reported an error.
        """
        response = await self._send_request(
            APP_CMD_SEND,
            {
                "chatid": chat_id,
                "msgtype": media_type,
                media_type: {"media_id": media_id},
            },
        )
        self._raise_for_wecom_error(response, "send media message")
        return response

    async def _send_reply_media_message(
        self,
        reply_req_id: str,
        media_type: str,
        media_id: str,
    ) -> Dict[str, Any]:
        """Reply with an uploaded attachment, bound to an inbound request id.

        Mirrors ``_send_media_message`` on the reply path, which is the only
        route that can post an attachment into a group chat.

        Args:
            reply_req_id: The inbound request id the reply is bound to.
            media_type: The attachment kind.
            media_id: The id returned by the upload flow.

        Returns:
            Dict[str, Any]: The platform response.

        Raises:
            RuntimeError: The platform reported an error.
        """
        response = await self._send_reply_request(
            reply_req_id,
            {
                "msgtype": media_type,
                media_type: {"media_id": media_id},
            },
        )
        self._raise_for_wecom_error(response, "send reply media message")
        return response

    async def _send_media_source(
        self,
        chat_id: str,
        media_source: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
        reply_to: Optional[str] = None,
    ) -> SendResult:
        """Send an attachment from a source path or URL, with an optional caption.

        Loads and validates the source, uploads it, then sends the attachment
        through the reply path when an inbound ``req_id`` is available and
        through the proactive path otherwise. The caption and any downgrade
        notice go out as separate follow-up messages, since the platform has
        no caption field on an attachment body.

        Args:
            chat_id: The destination chat.
            media_source: A URL or local path.
            caption: Optional text sent after the attachment.
            file_name: Optional preferred file name.
            reply_to: Optional message id to reply to.

        Returns:
            SendResult: Success with the full response chain in
            ``raw_response``, or a failure carrying the reason.
        """
        if not chat_id:
            return SendResult(success=False, error="chat_id is required")

        try:
            prepared = await self._prepare_outbound_media(media_source, file_name=file_name)
        except FileNotFoundError as exc:
            return SendResult(success=False, error=str(exc))
        except Exception as exc:
            logger.error('%s Failed to prepare outbound media %s: %s', self.name, media_source, exc)
            return SendResult(success=False, error=str(exc))

        if prepared["rejected"]:
            await self._send_followup_markdown(
                chat_id,
                f"⚠️ {prepared['reject_reason']}",
                reply_to=reply_to,
            )
            return SendResult(success=False, error=prepared["reject_reason"])

        reply_req_id = self._reply_req_id_for_message(reply_to)
        if not reply_req_id and chat_id in self._last_chat_req_ids:
            reply_req_id = self._last_chat_req_ids[chat_id]

        try:
            upload_result = await self._upload_media_bytes(
                prepared["data"],
                prepared["final_type"],
                prepared["file_name"],
            )
            if reply_req_id:
                media_response = await self._send_reply_media_message(
                    reply_req_id,
                    prepared["final_type"],
                    upload_result["media_id"],
                )
            else:
                media_response = await self._send_media_message(
                    chat_id,
                    prepared["final_type"],
                    upload_result["media_id"],
                )
        except asyncio.TimeoutError:
            return SendResult(success=False, error="Timeout sending media to WeCom")
        except Exception as exc:
            logger.error('%s Failed to send media %s: %s', self.name, media_source, exc)
            return SendResult(success=False, error=str(exc))

        caption_result = None
        downgrade_result = None
        if caption:
            caption_result = await self._send_followup_markdown(
                chat_id,
                caption,
                reply_to=reply_to,
            )
        if prepared["downgraded"] and prepared["downgrade_note"]:
            downgrade_result = await self._send_followup_markdown(
                chat_id,
                f"ℹ️ {prepared['downgrade_note']}",
                reply_to=reply_to,
            )

        return SendResult(
            success=True,
            message_id=self._payload_req_id(media_response) or uuid.uuid4().hex[:12],
            raw={
                "upload": upload_result,
                "media": media_response,
                "caption": caption_result.raw_response if caption_result else None,
                "caption_error": caption_result.error if caption_result and not caption_result.success else None,
                "downgrade": downgrade_result.raw_response if downgrade_result else None,
                "downgrade_error": downgrade_result.error if downgrade_result and not downgrade_result.success else None,
            },
        )
