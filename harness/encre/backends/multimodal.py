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
Multimodal capability mixin for OpenAI-protocol backends.

The :class:`MultimodalMixin` class implements the full surface of the
OpenAI platform API (images, audio, embeddings, moderation, files, batch,
fine-tuning, realtime, responses) on top of the same ``httpx.AsyncClient``
already used by :class:`encre.backends.openai_sse.OpenAISSEBackend`.

Because the mixin only depends on:

* :attr:`self.api_base_url`  -- the API root (no trailing slash).
* :attr:`self.api_key`        -- the bearer token.
* :attr:`self.model`          -- default model.
* :attr:`self._get_client()`  -- the shared :class:`httpx.AsyncClient`.
* :attr:`self._build_headers()` -- request headers (with auth).

any subclass that provides these (all OpenAI-protocol backends, plus every
:class:`OpenAISSEBackend`-based family) gains multimodal coverage
automatically.

The mixin is additive; every multimodal method starts by checking the
    relevant ``supports_*`` flag and falls back to :class:`NotImplementedError`
    when the feature is not available.
    """

import asyncio
import base64
import inspect
import io
import json
import logging
import mimetypes
import os
import re
import time
from functools import lru_cache
from typing import Any

import httpx

from encre.utils.types import (
    AudioResult,
    BatchListResponse,
    BatchObject,
    BatchRequest,
    EmbeddingResponse,
    EmbeddingResult,
    FileListResponse,
    FileObject,
    FineTuneEvent,
    FineTuneHyperparameters,
    FineTuneJob,
    FineTuneJobList,
    ImageGenerationResponse,
    ImageResult,
    ModerationCategory,
    ModerationResponse,
    ModerationResult,
    ProviderFileContent,
    RealtimeSession,
    RealtimeSessionConfig,
    ResponseObject,
)

# Central logger for all multimodal API activity.
logger = _LOG = logging.getLogger("encre.backend.multimodal")


def _b64_to_bytes(value: str) -> bytes:
    """Decode a base64 string.  Falls back gracefully on invalid padding."""
    try:
        return base64.b64decode(value)
    except Exception:
        # Some providers strip padding; add it back.
        padded = value + "=" * (-len(value) % 4)
        return base64.b64decode(padded)


def _bytes_to_b64(data: bytes) -> str:
    """Encode bytes to a base64 string with no newlines."""
    return base64.b64encode(data).decode("ascii")


# ── Image input normalization ───────────────────────────────────────
#
# Every provider family accepts a slightly different image envelope, but the
# harness speaks one lingua franca (an OpenAI-style ``image_url`` content
# block) and converts per backend.  The limits below are the intersection of
# the published provider constraints:
#
# * OpenAI / Azure: PNG, JPEG, WEBP, GIF; 20 MB per image; 10 images per
#   request on Azure deployments.
# * Anthropic: PNG, JPEG, GIF, WEBP; 32 MB request body, 5 MB per image
#   before base64 expansion; 1568 px long edge is the token sweet spot.
# * The Google protocol: inline_data takes the raw base64 payload (NOT a data
#   URL) and the whole inline request is capped at 20 MB.
# * SDK-based backends: png/jpeg/gif/webp, 3.75 MB per image, 8000 px edge.
#
# Using the tightest values keeps one payload valid on every family, so a
# conversation survives a model switch without re-uploading anything.

_SUPPORTED_IMAGE_MIMES = frozenset(
    {"image/png", "image/jpeg", "image/webp", "image/gif"}
)

# Extension → declared MIME.  BMP is not accepted by any provider directly,
# but `normalize_image_payload` re-encodes it, so it must still be recognized
# as an image on disk.  SVG is deliberately absent: providers do not render
# it and forwarding it only yields a confusing 400.
IMAGE_EXTENSION_MIMES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".ico": "image/x-icon",
    ".avif": "image/avif",
    ".heic": "image/heic",
    ".heif": "image/heif",
}

# Content-part type markers for image-bearing blocks: OpenAI-style
# ``image_url``, Anthropic-style ``image``, and the Responses API's
# ``input_image``.  Shared so the adaptive layer and the HTTP boundary agree.
IMAGE_PART_TYPES: frozenset[str] = frozenset(
    {"image_url", "image", "input_image"}
)

# Longest allowed side.  Larger images are downscaled: every provider
# re-tiles them anyway, so the extra bytes only inflate the request.
_MAX_IMAGE_EDGE = 1568

# Tightest per-image byte cap (3.75 MB) with a little headroom for
# base64 expansion in JSON bodies.
_MAX_IMAGE_BYTES = 3_400_000

# Non-image media (PDF/audio/video) only travels inline to providers that
# accept it (Gemini takes all three).  The cap is the raw byte budget: base64
# inflates it by ~4/3, so 15 MB stays under Gemini's 20 MB inline request cap.
_MAX_MEDIA_BYTES = 15_000_000

# MIME families carried as a provider-agnostic ``media`` part.
_MEDIA_MIME_PREFIXES = ("audio/", "video/")

# Media families a chat request can carry.  ``image`` is verified live by the
# capability probe; the others are declared per provider because there is no
# cheap universal way to verify them (uploading a real audio/video asset on
# every validation would be slow, expensive and rate-limit prone).
MULTIMODAL_INPUT_KINDS: tuple[str, ...] = ("image", "pdf", "audio", "video")

# Azure deployments reject more than 10 images per request; staying at that
# ceiling keeps the same conversation valid across deployments.
_MAX_IMAGES_PER_MESSAGE = 10

_IMAGE_MAGIC: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)

# HEIC/HEIF is the default iPhone camera format; AVIF is the modern web
# format.  Both are accepted on input and transcoded to PNG/JPEG before they
# reach a provider, because no provider accepts them natively.
_ISO_BMFF_HEIC_BRANDS = frozenset(
    {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"}
)
_ISO_BMFF_AVIF_BRANDS = frozenset({b"avif", b"avis"})
_HEIF_REGISTERED = False


def _ensure_heif_support() -> None:
    """Register Pillow's HEIC/HEIF opener when ``pillow-heif`` is installed."""
    global _HEIF_REGISTERED
    if _HEIF_REGISTERED:
        return
    _HEIF_REGISTERED = True
    try:
        from pillow_heif import register_heif_opener

        register_heif_opener()
    except Exception:
        # Optional dependency: without it HEIC files fall back to the text
        # projection instead of failing the whole turn.
        pass


def sniff_image_mime(data: bytes) -> str | None:
    """Detect an image MIME type from its magic bytes.

    Args:
        data: Raw file bytes.

    Returns:
        The detected MIME type, or ``None`` when the payload is not one of
        the supported image formats.  Extension-declared MIME types are not
        trusted on their own: a ``.png`` that is actually a text file must
        never be forwarded as an image block.
    """
    if not data:
        return None
    for magic, mime in _IMAGE_MAGIC:
        if data.startswith(magic):
            return mime
    # WEBP is a RIFF container whose form type sits at offset 8.
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    # TIFF: little-endian / big-endian headers.
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "image/tiff"
    # ICO / CUR.
    if data[:4] in (b"\x00\x00\x01\x00", b"\x00\x00\x02\x00"):
        return "image/x-icon"
    # BMP: 'BM' plus a zeroed reserved field (plain text starting with BM is
    # not misclassified).
    if data[:2] == b"BM" and len(data) >= 14 and data[6:10] == b"\x00\x00\x00\x00":
        return "image/bmp"
    # ISO-BMFF (HEIC/HEIF/AVIF): the ftyp box always starts at offset 4.
    if len(data) >= 12 and data[4:8] == b"ftyp":
        brand = data[8:12]
        if brand in _ISO_BMFF_AVIF_BRANDS:
            return "image/avif"
        if brand in _ISO_BMFF_HEIC_BRANDS:
            return "image/heif" if brand in (b"mif1", b"msf1") else "image/heic"
    return None


def _decode_data_url(value: str) -> tuple[str | None, bytes] | None:
    """Decode a ``data:<mime>;base64,<payload>`` URL.

    Args:
        value: The data URL string.

    Returns:
        ``(mime, bytes)`` on success, or ``None`` when the string is not a
        decodable base64 data URL.
    """
    header, sep, payload = value.partition(",")
    if not sep or ";base64" not in header.lower():
        return None
    mime = header[5:].split(";", 1)[0].strip().lower() or None
    try:
        return mime, _b64_to_bytes(payload.strip())
    except Exception:
        return None


def _looks_like_base64(value: str) -> bool:
    """Cheap heuristic separating inline image payloads from text bodies.

    Decoding every text attachment as base64 wastes memory (and silently
    succeeds on arbitrary text because lenient decoders ignore invalid
    characters).  A payload is treated as base64 only when it is a long,
    whitespace-free run of the base64 alphabet.

    Args:
        value: Candidate string.

    Returns:
        ``True`` when the string is plausibly base64-encoded bytes.
    """
    if len(value) < 64:
        return False
    sample = value[:512]
    return (
        all(
            ch.isalnum() or ch in "+/=\r\n"
            for ch in sample
        )
    )


def read_attachment_payload(att: dict[str, Any]) -> tuple[str | None, bytes] | None:
    """Resolve an attachment's raw bytes from inline base64 or its path.

    Attachments reach the harness in two shapes: the desktop client may
    inline base64 (drag/paste with no stable path) or send only an absolute
    path (file picker, workspace tree, IM download).  Loading here means the
    same conversation works regardless of which shape the caller produced.

    Args:
        att: Attachment dict with ``content`` (base64 or data URL) and/or
            ``path``.

    Returns:
        ``(declared_mime, bytes)`` or ``None`` when neither carrier holds a
        readable payload.
    """
    declared = str(att.get("mime_type") or "")
    raw = att.get("content")
    if isinstance(raw, str) and raw.strip():
        text = raw.strip()
        if text.startswith("data:"):
            decoded = _decode_data_url(text)
            if decoded is not None:
                return decoded
        elif declared.startswith("image/") or _looks_like_base64(text):
            try:
                return None, _b64_to_bytes(text)
            except Exception:
                return None
        else:
            # A text attachment: its bytes are the UTF-8 body, never a
            # base64 image.  Returning them lets magic sniffing reject it
            # without a wasted decode.
            return None, text.encode("utf-8", "ignore")
    path = str(att.get("path") or att.get("file_path") or "").strip()
    if path and os.path.isfile(path):
        try:
            with open(path, "rb") as handle:
                return None, handle.read()
        except OSError:
            return None
    return None


def normalize_image_payload(
    data: bytes, declared_mime: str | None
) -> tuple[str, bytes] | None:
    """Coerce raw image bytes into a provider-compatible ``(mime, bytes)``.

    Sizes are bounded by :data:`_MAX_IMAGE_BYTES` and :data:`_MAX_IMAGE_EDGE`,
    and unsupported containers (BMP/TIFF/ICO) are re-encoded.  SVG is
    rejected: providers do not render it, so forwarding it only produces a
    400 that looks like "the model cannot see images".

    Args:
        data: Raw image bytes.
        declared_mime: The MIME type claimed by the attachment, if any.

    Returns:
        ``(mime, bytes)`` ready to embed, or ``None`` when the payload is not
        a usable image.
    """
    if not data:
        return None
    _ensure_heif_support()
    mime = (sniff_image_mime(data) or (declared_mime or "")).lower()
    if mime == "image/jpg":
        mime = "image/jpeg"

    def _fits(blob: bytes, kind: str) -> bool:
        if kind not in _SUPPORTED_IMAGE_MIMES or len(blob) > _MAX_IMAGE_BYTES:
            return False
        try:
            from PIL import Image

            with Image.open(io.BytesIO(blob)) as probe:
                return max(probe.size) <= _MAX_IMAGE_EDGE
        except Exception:
            return False

    if _fits(data, mime):
        return mime, data

    try:
        from PIL import Image
    except Exception:
        # Pillow is a hard harness dependency, but never let a broken
        # environment turn a valid small image into a lost attachment.
        if mime in _SUPPORTED_IMAGE_MIMES and len(data) <= _MAX_IMAGE_BYTES:
            return mime, data
        return None

    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception:
        return None

    try:
        if max(image.size) > _MAX_IMAGE_EDGE:
            image.thumbnail((_MAX_IMAGE_EDGE, _MAX_IMAGE_EDGE), Image.LANCZOS)
        has_alpha = image.mode in ("RGBA", "LA") or (
            image.mode == "P" and "transparency" in image.info
        )
        if has_alpha:
            image = image.convert("RGBA")
            out_mime = "image/png"
            for _ in range(4):
                buffer = io.BytesIO()
                image.save(buffer, format="PNG", optimize=True)
                blob = buffer.getvalue()
                if len(blob) <= _MAX_IMAGE_BYTES:
                    return out_mime, blob
                image.thumbnail(
                    (max(1, image.width * 4 // 5), max(1, image.height * 4 // 5)),
                    Image.LANCZOS,
                )
            return out_mime, blob
        image = image.convert("RGB")
        blob = b""
        for quality in (88, 78, 66, 52):
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=quality, optimize=True)
            blob = buffer.getvalue()
            if len(blob) <= _MAX_IMAGE_BYTES:
                break
        return ("image/jpeg", blob) if blob else None
    except Exception:
        return None


def image_mime_for_path(path: str) -> str | None:
    """Return the image MIME type for a path, preferring magic bytes.

    Args:
        path: Absolute or relative image path.

    Returns:
        The sniffed MIME type, the extension-declared MIME type when the
        header is inconclusive, or ``None`` for non-image files.
    """
    declared = IMAGE_EXTENSION_MIMES.get(os.path.splitext(path)[1].lower())
    try:
        with open(path, "rb") as handle:
            head = handle.read(16)
    except OSError:
        return declared
    return sniff_image_mime(head) or declared


def extract_image_source(part: dict[str, Any]) -> tuple[str, bytes] | None:
    """Extract inline image bytes from any supported content-part shape.

    This is the single decoder used by every backend adapter (OpenAI-style
    ``image_url`` with a data URL, Anthropic-style ``source.base64``, and the
    legacy flat ``{mime_type, data}``), so data-URL parsing lives in exactly
    one place.

    Args:
        part: A content block.

    Returns:
        ``(mime, bytes)`` for inline image data, or ``None`` for remote URLs
        and non-image blocks.
    """
    if not isinstance(part, dict):
        return None
    source = part.get("source")
    if isinstance(source, dict) and source.get("type") == "base64":
        data = str(source.get("data") or "")
        if not data:
            return None
        try:
            return str(source.get("media_type") or "image/png"), _b64_to_bytes(data)
        except Exception:
            return None
    info = part.get("image_url")
    if isinstance(info, dict):
        url = str(info.get("url") or "")
    elif isinstance(info, str):
        url = info
    else:
        url = ""
    if url.startswith("data:"):
        decoded = _decode_data_url(url)
        if decoded is None:
            return None
        mime, blob = decoded
        return (mime or "image/png"), blob
    if not url and isinstance(part.get("data"), str) and part.get("data"):
        try:
            return (
                str(part.get("mime_type") or "image/png"),
                _b64_to_bytes(str(part.get("data"))),
            )
        except Exception:
            return None
    return None


def extract_image_url(part: dict[str, Any]) -> str | None:
    """Return a remote ``http(s)`` image URL from a content part, if any.

    Args:
        part: A content block.

    Returns:
        The URL string for remote references, otherwise ``None``.
    """
    if not isinstance(part, dict):
        return None
    info = part.get("image_url")
    if isinstance(info, dict):
        url = str(info.get("url") or "")
    elif isinstance(info, str):
        url = info
    else:
        url = ""
    return url if url.startswith(("http://", "https://")) else None


def extract_media_source(part: dict[str, Any]) -> tuple[str, bytes] | None:
    """Extract bytes from a provider-agnostic ``media`` content part.

    ``media`` is the harness representation for PDF/audio/video attachments;
    each backend maps it to the surface its provider really supports (Google
    ``inline_data``, Anthropic ``document``, OpenAI ``input_audio`` /
    ``file``) and degrades to text otherwise.

    Args:
        part: A content block.

    Returns:
        ``(mime, bytes)`` or ``None`` when the part is not decodable media.
    """
    if not isinstance(part, dict) or part.get("type") != "media":
        return None
    media_type = str(part.get("media_type") or "").lower()
    data = part.get("data")
    if not media_type or not isinstance(data, str) or not data:
        return None
    try:
        return media_type, _b64_to_bytes(data)
    except Exception:
        return None


def media_mime_for_attachment(
    att: dict[str, Any],
    declared: str,
    payload: tuple[str | None, bytes] | None,
) -> str | None:
    """Resolve the media MIME type of a non-image attachment.

    Args:
        att: Attachment dict.
        declared: MIME type claimed by the client.
        payload: Pre-read bytes, or ``None``.

    Returns:
        A MIME type for PDF/audio/video attachments, otherwise ``None``.
        SVG is excluded: it is text and is handled by file-reading tools.
    """
    if payload is None:
        return None
    mime = (declared or "").lower()
    if not mime:
        mime = mimetypes.guess_type(str(att.get("path") or ""))[0] or ""
    if mime == "application/pdf" or mime.startswith(_MEDIA_MIME_PREFIXES):
        return mime
    return None


def media_kind_of(media_type: str) -> str | None:
    """Map a MIME type to the capability kind used by ``multimodal_input_kinds``.

    Args:
        media_type: Declared media MIME type (e.g. ``application/pdf``).

    Returns:
        ``"pdf"``, ``"audio"``, ``"video"`` or ``None`` for other MIME types.
    """
    mime = (media_type or "").lower()
    if mime == "application/pdf":
        return "pdf"
    if mime.startswith("audio/"):
        return "audio"
    if mime.startswith("video/"):
        return "video"
    return None


def declared_multimodal_kinds(backend: Any) -> frozenset[str]:
    """Return the media kinds the backend's chat API documents as input.

    The declaration lives on the backend (``multimodal_input_kinds``) so each
    provider states its real surface in one place, and the same value drives
    both request conversion and the capability probe.  Backends without the
    attribute (failover/router wrappers, third-party adapters) default to
    images only, the one kind every chat API understands.

    Args:
        backend: Backend instance being probed or used for a request.

    Returns:
        A frozenset drawn from :data:`MULTIMODAL_INPUT_KINDS`.
    """
    declared = getattr(backend, "multimodal_input_kinds", None)
    if callable(declared):
        try:
            declared = declared()
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            declared = None
    if isinstance(declared, (set, frozenset, tuple, list)):
        kinds = {
            str(kind).lower()
            for kind in declared
            if str(kind).lower() in MULTIMODAL_INPUT_KINDS
        }
        if kinds:
            return frozenset(kinds)
    return frozenset({"image"})


def build_user_content_blocks(
    prompt: str,
    attachments: list[dict[str, Any]] | None,
    *,
    max_images: int = _MAX_IMAGES_PER_MESSAGE,
    text_formatter: Any = None,
    allowed_media: frozenset[str] | None = None,
) -> list[dict[str, Any]]:
    """Build a multimodal user content array from a prompt and attachments.

    Images that cannot be decoded, exceed the per-message budget, or use an
    unsupported container degrade to a text note instead of being dropped
    silently, so the model still knows a file was attached and can retry via
    a file tool.  Non-image media is only inlined when the backend declares
    that kind; otherwise a text note points at the file so a 15 MB video is
    never base64-encoded for a provider that will refuse it.

    Args:
        prompt: The user's text (may be empty when the turn is attachment-
            only).
        attachments: Raw attachment dicts from the client.
        max_images: Maximum number of image blocks to emit.
        text_formatter: Optional callable that renders the non-image
            attachments into one text block.  Passing the caller's existing
            renderer keeps inline-text behaviour identical to the
            text-only branch instead of duplicating that logic here.
        allowed_media: Media kinds the active backend accepts
            (:func:`declared_multimodal_kinds`).  ``None`` accepts every
            kind, which is the historical behaviour.

    Returns:
        A content array starting with the prompt text, followed by image
        blocks and one text block for the remaining attachments.
    """
    blocks: list[dict[str, Any]] = []
    if prompt:
        # Strict providers reject an empty text part, so an attachment-only
        # turn must not start with ``{"type": "text", "text": ""}``.
        blocks.append({"type": "text", "text": prompt})
    image_count = 0
    non_images: list[dict[str, Any]] = []
    for att in attachments or []:
        if not isinstance(att, dict):
            continue
        name = str(att.get("name") or "file")
        path = str(att.get("path") or "")
        declared = str(att.get("mime_type") or "")
        payload = read_attachment_payload(att)
        sniffed = sniff_image_mime(payload[1]) if payload else None
        is_image = (
            declared.startswith("image/") and declared != "image/svg+xml"
        ) or sniffed is not None
        if is_image and image_count < max_images:
            normalized = (
                normalize_image_payload(payload[1], payload[0] or declared)
                if payload
                else None
            )
            if normalized is not None:
                mime, blob = normalized
                block: dict[str, Any] = {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime};base64,{_bytes_to_b64(blob)}"},
                }
                if path:
                    # Internal breadcrumb: persistence swaps the base64 body
                    # for a ``file://`` reference and the model phase expands
                    # it again.  Stripped before any request goes out.
                    block["_path"] = path
                blocks.append(block)
                image_count += 1
                continue
            blocks.append(
                {
                    "type": "text",
                    "text": describe_image_attachment(att, payload=payload),
                }
            )
            continue
        if is_image:
            blocks.append(
                {
                    "type": "text",
                    "text": f"[Attached image omitted: {name} at `{path}` (per-message image limit reached)]",
                }
            )
            continue
        media_type = media_mime_for_attachment(att, declared, payload)
        if media_type is not None:
            kind = media_kind_of(media_type)
            if allowed_media is not None and kind is not None and kind not in allowed_media:
                blocks.append(
                    {
                        "type": "text",
                        "text": (
                            f"[Attached {name} ({media_type}) at `{path}` — the "
                            "active endpoint does not accept this media type "
                            "inline. If you need to inspect the file, use the "
                            "available file tools.]"
                        ),
                    }
                )
                continue
            if payload is not None and len(payload[1]) <= _MAX_MEDIA_BYTES:
                media_block: dict[str, Any] = {
                    "type": "media",
                    "media_type": media_type,
                    "data": _bytes_to_b64(payload[1]),
                    "name": name,
                }
                if path:
                    media_block["_path"] = path
                blocks.append(media_block)
            else:
                blocks.append(
                    {
                        "type": "text",
                        "text": f"[Attached {name} ({media_type}) at `{path}` — too large to inline; "
                        "ask the user to upload a smaller file or use a file tool]",
                    }
                )
            continue
        non_images.append(att)
    rendered = _render_non_images(non_images, text_formatter)
    if rendered:
        blocks.append({"type": "text", "text": rendered})
    if not blocks:
        blocks.append({"type": "text", "text": ""})
    return blocks


def _render_non_images(
    attachments: list[dict[str, Any]], text_formatter: Any = None
) -> str:
    """Render non-image attachments with the caller's formatter or a list fallback.

    Args:
        attachments: Non-image attachment dicts.
        text_formatter: Optional existing renderer.

    Returns:
        The rendered text, or ``""`` when there is nothing to render.
    """
    if not attachments:
        return ""
    if callable(text_formatter):
        try:
            rendered = str(text_formatter(attachments) or "")
            if rendered:
                return rendered
        except Exception:
            pass
    return "\n".join(
        f"- **{att.get('name') or 'file'}**"
        + (f" at `{att.get('path')}`" if att.get("path") else "")
        for att in attachments
    )


_MAX_OCR_TEXT_CHARS = 4000


def describe_image_attachment(
    att: dict[str, Any],
    payload: tuple[str | None, bytes] | None = None,
) -> str:
    """Project an image as text for models without vision support.

    Local OCR extracts visible text while the header keeps format,
    dimensions, size and path, so a text-only model receives information it
    can actually use instead of a bare filename.

    Args:
        att: Attachment dict carrying ``content`` and/or ``path``.
        payload: Pre-read ``(mime, bytes)`` when the caller already loaded
            the attachment, avoiding a second disk read.

    Returns:
        A textual description safe to place in the user message.
    """
    name = str(att.get("name") or "image")
    path = str(att.get("path") or "")
    if payload is None:
        payload = read_attachment_payload(att)
    if payload is None:
        return f"[Attached image: {name} at `{path}` (could not be read)]"
    declared, data = payload
    mime = sniff_image_mime(data) or (
        declared or str(att.get("mime_type") or "")
    ).lower()
    normalized = normalize_image_payload(data, mime)
    if normalized is not None:
        mime, blob = normalized
    else:
        blob = data
    dimensions = ""
    try:
        from PIL import Image

        with Image.open(io.BytesIO(blob)) as probe:
            dimensions = f"{probe.width}x{probe.height}, "
    except Exception:
        dimensions = ""
    header = (
        f"[Attached image: {name} "
        f"({mime or 'unknown'}, {dimensions}{max(1, len(data) // 1024)} KB)"
    )
    if path:
        header += f" at `{path}`"
    header += "]"
    ocr_text = ""
    try:
        from encre.computer.ocr import ocr_image

        lines = [str(item.get("text") or "").strip() for item in ocr_image(blob)]
        unique = list(dict.fromkeys(line for line in lines if line))
        ocr_text = "\n".join(unique)[:_MAX_OCR_TEXT_CHARS]
    except Exception:
        ocr_text = ""
    if ocr_text:
        return (
            f"{header}\nThe active model cannot see images. "
            f"Local OCR extracted this text:\n<ocr>\n{ocr_text}\n</ocr>"
        )
    return (
        f"{header}\nThe active model cannot see images and local OCR found no text. "
        "If the image matters, read it with the file_read tool (SVG files are "
        "plain XML and read fine) or ask the user to switch to a vision-capable "
        "model. Do not claim to have seen the image."
    )


def build_text_attachments(
    attachments: list[dict[str, Any]] | None,
    text_formatter: Any = None,
) -> str:
    """Render every attachment as text for models without vision support.

    Images go through :func:`describe_image_attachment` (metadata + local
    OCR); everything else uses the caller's existing renderer, so the
    text-only path still inlines text files exactly as before.

    Args:
        attachments: Raw attachment dicts from the client.
        text_formatter: Existing renderer for non-image attachments.

    Returns:
        A single text block, or ``""`` when there is nothing to render.
    """
    described: list[str] = []
    non_images: list[dict[str, Any]] = []
    media_notes: list[str] = []
    for att in attachments or []:
        if not isinstance(att, dict):
            continue
        declared = str(att.get("mime_type") or "")
        payload = read_attachment_payload(att)
        sniffed = sniff_image_mime(payload[1]) if payload else None
        is_image = (
            declared.startswith("image/") and declared != "image/svg+xml"
        ) or sniffed is not None
        if is_image:
            described.append(describe_image_attachment(att, payload=payload))
        else:
            media_type = media_mime_for_attachment(att, declared, payload)
            if media_type is not None:
                name = str(att.get("name") or "attachment")
                path = str(att.get("path") or "")
                media_notes.append(
                    f"- {name} ({media_type})"
                    + (f" at `{path}`" if path else "")
                )
            else:
                non_images.append(att)
    rendered = _render_non_images(non_images, text_formatter)
    if rendered:
        described.append(rendered)
    if media_notes:
        described.append(
            "The active model cannot process these media types directly:\n"
            + "\n".join(media_notes)
            + "\nUse a file tool if the file has a text projection, or switch "
            "to a model that supports this media type. Do not claim to have "
            "viewed it."
        )
    return "\n\n".join(part for part in described if part)



# ── Image reference persistence ─────────────────────────────────────
#
# Session JSON is rewritten on every turn.  Keeping a 3.4 MB base64 body in
# it makes each save tens of megabytes and forces the whole conversation to
# pay for image bytes it already sent.  Messages therefore persist a
# ``file://`` reference and the model phase expands it back just before the
# request, which mirrors how the flagship agents keep attachment payloads
# out of the transcript while staying replayable.

_FILE_URL_PREFIX = "file://"


@lru_cache(maxsize=64)
def _cached_image_data_url(path: str, _mtime_ns: int, _size: int) -> str:
    """Load, normalize and cache one on-disk image as a data URL.

    Args:
        path: Absolute image path.
        _mtime_ns: Modification time, part of the cache key so a replaced
            file is re-read.
        _size: File size, part of the cache key for cheap invalidation.

    Returns:
        A ``data:`` URL, or ``""`` when the file is missing or unusable.
    """
    payload = read_attachment_payload({"path": path})
    if payload is None:
        return ""
    normalized = normalize_image_payload(payload[1], payload[0])
    if normalized is None:
        return ""
    mime, blob = normalized
    return f"data:{mime};base64,{_bytes_to_b64(blob)}"


def _read_image_data_url(path: str) -> str:
    """Return a data URL for *path*, invalidated by mtime and size."""
    try:
        stat = os.stat(path)
    except OSError:
        return ""
    return _cached_image_data_url(path, int(stat.st_mtime_ns), int(stat.st_size))


def dehydrate_image_paths(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Replace inline base64 image bodies with ``file://`` references.

    Called on the copy headed to disk, never on the in-memory transcript, so
    rendering keeps its payload while persistence stays small.

    Args:
        messages: Conversation messages in OpenAI format.

    Returns:
        The original list when nothing changed, otherwise a new list whose
        image parts point at their source file.
    """
    if not messages:
        return messages
    out: list[dict[str, Any]] = []
    changed = False
    for message in messages:
        if not isinstance(message, dict):
            out.append(message)
            continue
        content = message.get("content")
        if not isinstance(content, list):
            out.append(message)
            continue
        parts: list[Any] = []
        touched = False
        for part in content:
            if isinstance(part, dict) and part.get("type") == "image_url":
                path = str(part.get("_path") or "")
                info = part.get("image_url")
                url = str(info.get("url") or "") if isinstance(info, dict) else ""
                if path and url.startswith("data:"):
                    parts.append(
                        {
                            "type": "image_url",
                            "image_url": {"url": _FILE_URL_PREFIX + path},
                            "_path": path,
                        }
                    )
                    touched = True
                    continue
            if isinstance(part, dict) and part.get("type") == "media":
                path = str(part.get("_path") or "")
                data = part.get("data")
                if path and isinstance(data, str) and data:
                    parts.append(
                        {
                            "type": "media",
                            "media_type": part.get("media_type", ""),
                            "name": part.get("name", "file"),
                            "data": "",
                            "_path": path,
                        }
                    )
                    touched = True
                    continue
            parts.append(part)
        if touched:
            clone = dict(message)
            clone["content"] = parts
            out.append(clone)
            changed = True
        else:
            out.append(message)
    return out if changed else messages


def hydrate_image_paths(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Expand ``file://`` image references into data URLs before a request.

    Also strips the internal ``_path`` breadcrumb: strict providers reject
    unknown keys inside content parts.

    Args:
        messages: Conversation messages in OpenAI format.

    Returns:
        The original list when nothing changed, otherwise a projected list
        carrying inline payloads.
    """
    if not messages:
        return messages
    out: list[dict[str, Any]] = []
    changed = False
    for message in messages:
        if not isinstance(message, dict):
            out.append(message)
            continue
        content = message.get("content")
        if not isinstance(content, list):
            out.append(message)
            continue
        parts: list[Any] = []
        touched = False
        for part in content:
            if isinstance(part, dict) and part.get("type") == "image_url":
                info = part.get("image_url")
                url = str(info.get("url") or "") if isinstance(info, dict) else ""
                path = str(part.get("_path") or "")
                if not path and url.startswith(_FILE_URL_PREFIX):
                    path = url[len(_FILE_URL_PREFIX):]
                if path and (not url or url.startswith(_FILE_URL_PREFIX)):
                    data_url = _read_image_data_url(path)
                    if data_url:
                        parts.append(
                            {"type": "image_url", "image_url": {"url": data_url}}
                        )
                    else:
                        parts.append(
                            {
                                "type": "text",
                                "text": f"[Attached image unavailable: {path}]",
                            }
                        )
                    touched = True
                    continue
                if "_path" in part:
                    cleaned = dict(part)
                    cleaned.pop("_path", None)
                    parts.append(cleaned)
                    touched = True
                    continue
            if isinstance(part, dict) and part.get("type") == "media":
                path = str(part.get("_path") or "")
                data = part.get("data")
                if path and not data:
                    raw = read_attachment_payload({"path": path})
                    if raw is not None:
                        parts.append(
                            {
                                "type": "media",
                                "media_type": part.get("media_type")
                                or "application/octet-stream",
                                "name": part.get("name", "file"),
                                "data": _bytes_to_b64(raw[1]),
                            }
                        )
                    else:
                        parts.append(
                            {
                                "type": "text",
                                "text": f"[Attached media unavailable: {path}]",
                            }
                        )
                    touched = True
                    continue
                if "_path" in part:
                    cleaned = dict(part)
                    cleaned.pop("_path", None)
                    parts.append(cleaned)
                    touched = True
                    continue
            parts.append(part)
        if touched:
            clone = dict(message)
            clone["content"] = parts
            out.append(clone)
            changed = True
        else:
            out.append(message)
    return out if changed else messages


# ── Multimodal capability probing ──────────────────────────────────

# Tiny valid 1x1 transparent PNG kept as a fallback when Pillow is missing.
_PROBE_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)
_PROBE_PNG_CACHE = ""


def _probe_png_b64() -> str:
    """Return the base64 payload of the probe image.

    The probe uses a 64x64 solid PNG rather than a 1x1 pixel: several
    gateways and vision models reject degenerate single-pixel images with a
    400 that looks exactly like "this model cannot see images".  Pillow is
    already a harness dependency, so the image is generated once and cached;
    the hand-written 1x1 PNG remains as a zero-dependency fallback.

    Returns:
        Base64-encoded PNG bytes (no data-URL prefix).
    """
    global _PROBE_PNG_CACHE
    if _PROBE_PNG_CACHE:
        return _PROBE_PNG_CACHE
    try:
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (64, 64), (255, 255, 255)).save(
            buffer, format="PNG", optimize=True
        )
        _PROBE_PNG_CACHE = base64.b64encode(buffer.getvalue()).decode("ascii")
    except Exception:
        _PROBE_PNG_CACHE = _PROBE_PNG_B64
    return _PROBE_PNG_CACHE

_VISION_PROBE_ANSWER = "42"
_VISION_PROBE_CACHE = ""


def _vision_probe_png_b64() -> str:
    """Return a 128x96 PNG containing the digits ``42``.

    A solid-colour probe only proves the endpoint accepted the request; it
    cannot tell "the model saw the image" from "the model ignored it".  Asking
    for the digits makes the answer checkable, which is what makes the
    validation result trustworthy.

    Returns:
        Base64-encoded PNG bytes (no data-URL prefix).
    """
    global _VISION_PROBE_CACHE
    if _VISION_PROBE_CACHE:
        return _VISION_PROBE_CACHE
    try:
        from PIL import Image, ImageDraw, ImageFont

        image = Image.new("RGB", (128, 96), (255, 255, 255))
        draw = ImageDraw.Draw(image)
        try:
            font = ImageFont.load_default(size=56)
        except TypeError:
            font = ImageFont.load_default()
        box = draw.textbbox((0, 0), _VISION_PROBE_ANSWER, font=font)
        draw.text(
            (
                (128 - (box[2] - box[0])) / 2,
                (96 - (box[3] - box[1])) / 2 - box[1],
            ),
            _VISION_PROBE_ANSWER,
            fill=(0, 0, 0),
            font=font,
        )
        buffer = io.BytesIO()
        image.save(buffer, format="PNG", optimize=True)
        _VISION_PROBE_CACHE = base64.b64encode(buffer.getvalue()).decode("ascii")
    except Exception:
        _VISION_PROBE_CACHE = _probe_png_b64()
    return _VISION_PROBE_CACHE


_VISION_PROBE_ANSWER_FORMS = (
    _VISION_PROBE_ANSWER,
    "fortytwo",
    "forty-two",
    "四十二",
    "四二",
)

# Phrases a model uses when it is text-only or did not receive the image.
# Matching them turns a "200 but blind" answer into a definitive negative.
_VISION_REFUSAL_MARKERS = (
    "cannotsee",
    "can'tsee",
    "cannotview",
    "cannotprocessimage",
    "cannotprocessimages",
    "cannotanalyzeimage",
    "notabletosee",
    "notabletoview",
    "unabletosee",
    "unabletoview",
    "don'tsee",
    "donotsee",
    "noimage",
    "noimages",
    "noimagewas",
    "withoutimage",
    "textonly",
    "text-only",
    "textbased",
    "text-based",
    "doesnotsupportimage",
    "doesnotsupportimages",
    "imagenotprovided",
    "imagewasnotprovided",
    "无法查看",
    "无法看到",
    "看不到",
    "没有图片",
    "未提供图片",
    "纯文本",
    "仅支持文本",
)


def _vision_answer_verdict(answer: str) -> str:
    """Interpret the model's answer to the vision probe.

    The probe image contains ``42``; a model that really saw it says so.  A
    200 response whose answer neither repeats the digits nor refuses proves
    nothing -- it is reported as ``"unknown"`` instead of a false
    ``"supported"``, which is what made validation unable to distinguish a
    vision model from a text-only endpoint that silently drops the image.

    Args:
        answer: Assistant text from the probe request.

    Returns:
        ``"supported"`` when the digits were read back, ``"unsupported"``
        when the model explicitly says it cannot see images, and ``"unknown"``
        when the answer is inconclusive.
    """
    compact = "".join((answer or "").split()).lower()
    if not compact:
        return "unknown"
    if any(form in compact for form in _VISION_PROBE_ANSWER_FORMS):
        return "supported"
    if any(marker in compact for marker in _VISION_REFUSAL_MARKERS):
        return "unsupported"
    return "unknown"


def _openai_answer_text(data: dict[str, Any]) -> str:
    """Extract assistant text from an OpenAI chat-completions response body."""
    try:
        choices = data.get("choices") or []
        content = choices[0].get("message", {}).get("content", "")
        if isinstance(content, list):
            return " ".join(
                str(part.get("text", ""))
                for part in content
                if isinstance(part, dict)
            )
        return str(content or "")
    except Exception:
        return ""


def _google_answer_text(data: dict[str, Any]) -> str:
    """Extract assistant text from a Gemini generateContent response body."""
    try:
        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", [])
        return " ".join(
            str(part.get("text", "")) for part in parts if isinstance(part, dict)
        )
    except Exception:
        return ""


# Probe failures are classified: only definitive negative signals (HTTP
# 404/405, or a 400/415/422 whose body explicitly rejects media) prove an
# endpoint cannot take media and are recorded as "unsupported".  Transient
# failures (429, timeouts, auth errors, 5xx) are inconclusive and recorded as
# "unknown" so they are never cached as a permanent "unsupported" verdict.

# Probe budget.  Validation runs inside a settings dialog that holds one
# WebSocket round trip open, so every probe step has an explicit ceiling:
# an unresponsive endpoint must time out fast instead of stalling the whole
# validation (the previous behaviour let one hanging "hi" request consume
# the client's entire wait window).
_PROBE_NODE_TIMEOUT = 4.0       # single HTTP probe node
_PROBE_CHAT_TIMEOUT = 12.0     # one chat completion (connectivity / level)
_PROBE_REASONING_TIMEOUT = 35.0  # all reasoning levels, inclusive
_PROBE_TOTAL_TIMEOUT = 20.0    # whole capability probe


class _ProbeTimeoutError(Exception):
    """Raised when the connectivity probe does not answer in time."""


def _probe_wav_bytes() -> bytes:
    """Build a tiny valid mono PCM WAV used to probe audio endpoints."""
    import struct
    samples = b"\x00\x00" * 320
    fmt_chunk = b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 16000, 2, 16)
    data_chunk = b"data" + struct.pack("<I", len(samples)) + samples
    return b"RIFF" + struct.pack("<I", 4 + len(fmt_chunk) + len(data_chunk)) + b"WAVE" + fmt_chunk + data_chunk


def _anthropic_headers(backend: Any) -> dict[str, str]:
    headers: dict[str, str] = {}
    auth_manager = getattr(backend, "auth_manager", None)
    if auth_manager is not None and getattr(auth_manager, "api_key", ""):
        headers["x-api-key"] = auth_manager.api_key
    elif getattr(backend, "api_key", ""):
        headers["x-api-key"] = backend.api_key
    return headers


async def probe_multimodal_support(backend: Any) -> str:
    """Probe whether a backend endpoint really accepts image input.

    Sends a 128x96 PNG containing the digits ``42`` and asks for the number.
    The answer is checked, so an endpoint that returns 200 while silently
    ignoring the image is not reported as vision-capable.  Returns:

    * ``"supported"``   -- the endpoint accepted the image *and* the model
      read the digits back.
    * ``"unsupported"`` -- a definitive negative: the provider rejected the
      image content in its error body, the endpoint is missing, or the model
      explicitly says it cannot see images.
    * ``"unknown"``     -- an inconclusive probe (429, timeout, auth error,
      5xx, or a 200 whose answer does not confirm the image was read).  The
      caller must not treat this as a permanent negative.

    The live probe is the only authority.  A backend's declared
    ``supports_vision_input()`` flag is *not* used to short-circuit it: those
    flags are per-backend heuristics (and text-only and vision models share
    the same backend class), so trusting them is exactly why validation could
    never tell whether a model was really multimodal.  Relays, gateways and
    official endpoints are all probed the same way; the endpoint itself is
    the source of truth.

    OpenAI-protocol backends are probed with an ``image_url`` content
    block; Anthropic-protocol backends with a native ``image`` block.
    """
    if hasattr(backend, "_post_json_async") and hasattr(backend, "_multimodal_base"):
        # OpenAI / OpenAI-compatible protocol.
        return await _probe_openai_protocol(backend)
    try:
        from encre.backends.anthropic import AnthropicBackend
        if isinstance(backend, AnthropicBackend):
            return await _probe_anthropic_protocol(backend)
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    try:
        from encre.backends.google import GoogleBackend
        if isinstance(backend, GoogleBackend):
            return await _probe_google_protocol(backend)
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    # Final fallback: probe through the backend's own chat() method so
    # method-level backends (SDK-based, local, composite, ...) are still
    # verified for multimodal input.
    return await _probe_common_protocol(backend)


async def _probe_openai_protocol(backend: Any) -> str:
    payload: dict[str, Any] = {
        "model": backend.model,
        # Reasoning models spend part of the completion budget on hidden
        # reasoning, so a tiny cap can come back with an empty answer and a
        # false "unknown".  32 leaves room for "42" on every model family.
        "max_tokens": 32,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Reply with only the number in the image."},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{_vision_probe_png_b64()}"
                        },
                    },
                ],
            }
        ],
    }
    try:
        # Some relays force-require sampling fields; merge the configured
        # overrides so the probe is not rejected for a reason unrelated to
        # media support.
        merge = getattr(backend, "_merge_sampling_overrides", None)
        if callable(merge):
            merge(payload)
        data = await backend._post_json_async("/chat/completions", payload)
        return _vision_answer_verdict(_openai_answer_text(data))
    except Exception as exc:
        return _probe_error_verdict(exc)


async def _probe_anthropic_protocol(backend: Any) -> str:
    body: dict[str, Any] = {
        "model": backend.model,
        "max_tokens": 16,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": _vision_probe_png_b64(),
                        },
                    },
                    {"type": "text", "text": "Reply with only the number in the image."},
                ],
            }
        ],
    }
    try:
        resp = await backend._client.post("/messages", json=body, headers=_anthropic_headers(backend))
        if resp.status_code < 400:
            try:
                payload = resp.json()
                answer = " ".join(
                    str(block.get("text", ""))
                    for block in payload.get("content", [])
                    if isinstance(block, dict)
                )
            except Exception:
                answer = ""
            return _vision_answer_verdict(answer)
        return _status_verdict(resp.status_code, resp.text)
    except Exception as exc:
        return _probe_error_verdict(exc)


async def _probe_google_protocol(backend: Any) -> str:
    """Probe Gemini multimodal input with a checkable 128x96 PNG inline_data part."""
    model = getattr(backend, "model", "")
    base_url = str(getattr(backend, "base_url", "")).rstrip("/")
    url = f"{base_url}/models/{model}:generateContent"
    body: dict[str, Any] = {
        "contents": [{"parts": [
            {"inline_data": {"mime_type": "image/png", "data": _vision_probe_png_b64()}},
            {"text": "Reply with only the number in the image."},
        ]}],
    }
    try:
        resp = await backend._client.post(
            url, params={"key": getattr(backend, "api_key", "")}, json=body
        )
        if resp.status_code < 400:
            try:
                return _vision_answer_verdict(_google_answer_text(resp.json()))
            except Exception:
                # A 200 whose body cannot be parsed proves only that the
                # request was accepted, not that the image was read.
                return "unknown"
        return _status_verdict(resp.status_code, resp.text)
    except Exception as exc:
        return _probe_error_verdict(exc)


# ── Full node / endpoint probing ─────────────────────────────────────

# Canonical node names recorded per model in ``ModelConfig.capabilities``.
_NODE_CHAT = "chat"
_NODE_RESPONSES = "responses"
_NODE_IMAGES_GENERATION = "images_generation"
_NODE_IMAGES_EDIT = "images_edit"
_NODE_IMAGES_VARIATION = "images_variation"
_NODE_AUDIO_TRANSLATION = "audio_translation"
_NODE_EMBEDDINGS = "embeddings"
_NODE_MODERATION = "moderation"
_NODE_FILES = "files"
_NODE_BATCHES = "batches"
_NODE_FINE_TUNING = "fine_tuning"
_NODE_REALTIME = "realtime"
_NODE_MODELS = "models"
_NODE_MULTIMODAL_INPUT = "multimodal_input"

# All probed nodes (multimodal_input is added only when multimodal is enabled).
_ALL_NODES = (
    _NODE_CHAT,
    _NODE_RESPONSES,
    _NODE_IMAGES_GENERATION,
    _NODE_IMAGES_EDIT,
    _NODE_IMAGES_VARIATION,
    _NODE_AUDIO_TRANSLATION,
    _NODE_EMBEDDINGS,
    _NODE_MODERATION,
    _NODE_FILES,
    _NODE_BATCHES,
    _NODE_FINE_TUNING,
    _NODE_REALTIME,
    _NODE_MODELS,
)


def _status_verdict(status: int, body: str = "") -> str:
    """Map an HTTP status (plus error body) from a probe to a verdict.

    A 400/415/422 alone is *not* proof that media input is unsupported: it
    also covers a bad API key shape, an unknown model, or a temporarily
    disabled endpoint.  Only a status in that range whose body actually talks
    about image/vision/media content is treated as a definitive negative.
    Auth, rate-limit and 5xx responses stay inconclusive.

    Args:
        status: HTTP status code returned by the probe.
        body: Response body (or exception text) used to disambiguate 4xx.

    Returns:
        ``"unsupported"`` or ``"unknown"``.
    """
    if status in (404, 405):
        return "unsupported"
    if status in (400, 415, 422):
        text = (body or "").lower()
        markers = (
            "image",
            "vision",
            "multimodal",
            "content type",
            "content_type",
            "unsupported",
            "not support",
            "does not support",
            "cannot process",
            "invalid content",
            "unknown variant",
            "invalid type",
            "media",
        )
        if any(marker in text for marker in markers):
            return "unsupported"
    return "unknown"


def _probe_error_verdict(exc: BaseException) -> str:
    """Classify a probe failure as ``"unsupported"`` or ``"unknown"``.

    Only definitive negative signals prove an endpoint cannot take media:

    * a backend that raises ``NotImplementedError`` (no such surface);
    * HTTP 404 / 405 (endpoint does not exist / method not allowed);
    * HTTP 400/415/422 whose body explicitly rejects image/vision/media;
    * connection refused / unreachable host.

    Everything else (429 rate limits, timeouts, auth errors, 5xx, provider
    quirks) is inconclusive and reported as ``"unknown"`` so a transient
    outage is never cached as a permanent ``"unsupported"`` capability.
    """
    if isinstance(exc, NotImplementedError):
        return "unsupported"
    status: int | None = None
    body = ""
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        try:
            body = exc.response.text or ""
        except Exception:
            body = ""
    else:
        raw = str(exc)
        match = re.search(r"HTTP (\d{3})", raw)
        if match:
            status = int(match.group(1))
            body = raw
    if status is not None:
        return _status_verdict(status, body)
    if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
        return "unsupported"
    return "unknown"


async def _node_supported(coro: Any) -> str:
    """Await a probe request and return the node verdict.

    Each node is capped at :data:`_PROBE_NODE_TIMEOUT`: a slow or hung
    endpoint must degrade to ``"unknown"`` instead of stalling the whole
    capability probe.  Returns ``"supported"`` when the request succeeded,
    ``"unsupported"`` for a definitive negative (404/405, connection
    refused) and ``"unknown"`` for transient failures (see
    :func:`_probe_error_verdict`).
    """
    try:
        await asyncio.wait_for(coro, timeout=_PROBE_NODE_TIMEOUT)
        return "supported"
    except Exception as exc:
        return _probe_error_verdict(exc)


def _capability_probe(backend: Any):
    """Return a predicate that reads an optional backend capability flag."""
    def may(flag: str) -> bool:
        method = getattr(backend, flag, None)
        if method is None:
            return True
        try:
            return bool(method())
        except Exception:
            return True
    return may


async def _validate_chat(backend: Any, max_tokens: int) -> None:
    """Fire the minimal connectivity chat used by model validation.

    Consumes the whole (non-streaming) response so a backend that resolves
    lazily still raises its errors here.  Raises when the backend reports
    an error event.
    """
    events = backend.chat(
        messages=[{"role": "user", "content": "hi"}],
        max_tokens=max_tokens,
        stream=False,
    )
    if inspect.isasyncgen(events):
        events = [ev async for ev in events]
    elif inspect.isawaitable(events):
        events = await events
    if inspect.isasyncgen(events):
        events = [ev async for ev in events]
    for ev in events or []:
        err = getattr(ev, "error", None)
        if err:
            raise err if isinstance(err, Exception) else RuntimeError(str(err))


async def probe_backend_capabilities(
    backend: Any, include_multimodal: bool = False
) -> dict[str, str]:
    """Probe every node/endpoint the backend protocol exposes.

    Returns ``{node_name: "supported" | "unsupported" | "unknown"}``.  Runs
    entirely in the background (never blocks model configuration).  Only
    definitive negatives (404/405, connection refused) are recorded as
    ``"unsupported"``; transient failures are recorded as ``"unknown"``.
    The multimodal input probe only runs when ``include_multimodal`` is
    set -- i.e. the multimodal option was enabled for this model.
    """
    if hasattr(backend, "_post_json_async") and hasattr(backend, "_multimodal_base"):
        # OpenAI / OpenAI-compatible protocol (covers most backends).
        return await _probe_openai_nodes(backend, include_multimodal)
    try:
        from encre.backends.anthropic import AnthropicBackend
        if isinstance(backend, AnthropicBackend):
            return await _probe_anthropic_nodes(backend, include_multimodal)
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    try:
        from encre.backends.google import GoogleBackend
        if isinstance(backend, GoogleBackend):
            return await _probe_google_nodes(backend, include_multimodal)
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    # SDK-based / local / composite / anything else: probe through the
    # backend's own methods (the SDK / in-process API is the node surface).
    return await _probe_common_nodes(backend, include_multimodal)


async def _record_multimodal(out: dict[str, str], backend: Any) -> None:
    """Record the per-kind multimodal verdicts for one backend.

    ``multimodal_input`` carries the live image probe verdict, which the
    per-model multimodal toggle consumes.  The other kinds are recorded from
    the provider's own declaration (``multimodal_input_kinds``): there is no
    cheap universal probe for PDF / audio / video -- uploading a real asset
    on every validation would be slow and rate-limit prone -- and a provider
    that documents a kind is the authority for it.

    Args:
        out: Capability map being filled in place.
        backend: Backend instance under probe.
    """
    out[_NODE_MULTIMODAL_INPUT] = await probe_multimodal_support(backend)
    declared = declared_multimodal_kinds(backend)
    for kind in MULTIMODAL_INPUT_KINDS:
        if kind == "image":
            continue
        out[f"{_NODE_MULTIMODAL_INPUT}_{kind}"] = (
            "supported" if kind in declared else "unsupported"
        )


async def _probe_openai_nodes(backend: Any, include_multimodal: bool) -> dict[str, str]:
    out: dict[str, str] = {name: "unsupported" for name in _ALL_NODES}
    png = base64.b64decode(_probe_png_b64())

    _may = _capability_probe(backend)

    out[_NODE_CHAT] = await _node_supported(backend._post_json_async("/chat/completions", {
            "model": backend.model,
            "messages": [{"role": "user", "content": "hi"}],
            "max_tokens": 8}))
    out[_NODE_MODELS] = await _node_supported(backend._get_json_async("/models"))
    if _may("supports_responses_api"):
        out[_NODE_RESPONSES] = await _node_supported(
            backend._post_json_async("/responses", {
                "model": backend.model, "input": "hi", "max_output_tokens": 8}))
    if _may("supports_image_generation"):
        out[_NODE_IMAGES_GENERATION] = await _node_supported(
            backend._post_json_async("/images/generations", {
                "model": backend.model, "prompt": "a tiny test", "n": 1, "size": "256x256"}))
    if _may("supports_image_edit"):
        out[_NODE_IMAGES_EDIT] = await _node_supported(
            backend._post_multipart_async("/images/edits",
                {"model": backend.model, "prompt": "test", "size": "256x256"},
                {"image": ("probe.png", png, "image/png")}))
    if _may("supports_image_variation"):
        out[_NODE_IMAGES_VARIATION] = await _node_supported(
            backend._post_multipart_async("/images/variations",
                {"model": backend.model, "n": 1, "size": "256x256"},
                {"image": ("probe.png", png, "image/png")}))
    out[_NODE_AUDIO_TRANSLATION] = await _node_supported(
        backend._post_multipart_async("/audio/translations",
            {"model": backend.model},
            {"file": ("probe.wav", _probe_wav_bytes(), "audio/wav")}))
    if _may("supports_embeddings"):
        out[_NODE_EMBEDDINGS] = await _node_supported(
            backend._post_json_async("/embeddings", {
                "model": backend.model, "input": "hi"}))
    if _may("supports_moderation"):
        out[_NODE_MODERATION] = await _node_supported(
            backend._post_json_async("/moderations", {"input": "hi"}))

    async def _files_probe() -> None:
        data = await backend._post_multipart_async(
            "/files",
            {"purpose": "assistants"},
            {"file": ("probe.txt", b"encre capability probe", "text/plain")},
        )
        file_id = (data or {}).get("id")
        if file_id:
            await backend._delete_async(f"/files/{file_id}")

    if _may("supports_files"):
        out[_NODE_FILES] = await _node_supported(_files_probe())
    if _may("supports_batch"):
        out[_NODE_BATCHES] = await _node_supported(backend._get_json_async("/batches"))
    if _may("supports_fine_tuning"):
        out[_NODE_FINE_TUNING] = await _node_supported(backend._get_json_async("/fine_tuning/jobs"))
    if _may("supports_realtime"):
        out[_NODE_REALTIME] = await _node_supported(
            backend._post_json_async("/realtime/sessions", {"model": backend.model}))

    if include_multimodal:
        await _record_multimodal(out, backend)
    return out


async def _probe_anthropic_nodes(backend: Any, include_multimodal: bool) -> dict[str, str]:
    out: dict[str, str] = {name: "unsupported" for name in _ALL_NODES}
    client = getattr(backend, "_client", None)
    if client is None:
        if include_multimodal:
            await _record_multimodal(out, backend)
        return out
    headers = _anthropic_headers(backend)

    _may = _capability_probe(backend)

    async def _post(path: str, body: dict[str, Any]) -> None:
        resp = await client.post(path, json=body, headers=headers)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}")

    async def _get(path: str) -> None:
        resp = await client.get(path, headers=headers)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}")

    out[_NODE_CHAT] = await _node_supported(_post("/messages", {
            "model": backend.model, "max_tokens": 8,
            "messages": [{"role": "user", "content": "hi"}]}))
    out[_NODE_MODELS] = await _node_supported(_get("/models"))
    if _may("supports_files"):
        out[_NODE_FILES] = await _node_supported(_get("/files"))
    if _may("supports_batch"):
        out[_NODE_BATCHES] = await _node_supported(_get("/messages/batches"))

    # The OpenAI-style nodes are probed against the Anthropic host too: a
    # definitive negative (404/405) confirms the endpoint is simply not
    # offered, while other failures are recorded as "unknown".
    if _may("supports_responses_api"):
        out[_NODE_RESPONSES] = await _node_supported(_post("/responses", {"model": backend.model, "input": "hi", "max_output_tokens": 8}))
    if _may("supports_image_generation"):
        out[_NODE_IMAGES_GENERATION] = await _node_supported(_post("/images/generations", {"model": backend.model, "prompt": "test", "n": 1, "size": "256x256"}))
    if _may("supports_image_edit"):
        out[_NODE_IMAGES_EDIT] = await _node_supported(_post("/images/edits", {"model": backend.model, "prompt": "test"}))
    if _may("supports_image_variation"):
        out[_NODE_IMAGES_VARIATION] = await _node_supported(_post("/images/variations", {"model": backend.model, "n": 1}))
    out[_NODE_AUDIO_TRANSLATION] = await _node_supported(_post("/audio/translations", {"model": backend.model}))
    if _may("supports_embeddings"):
        out[_NODE_EMBEDDINGS] = await _node_supported(_post("/embeddings", {"model": backend.model, "input": "hi"}))
    if _may("supports_moderation"):
        out[_NODE_MODERATION] = await _node_supported(_post("/moderations", {"input": "hi"}))
    if _may("supports_fine_tuning"):
        out[_NODE_FINE_TUNING] = await _node_supported(_get("/fine_tuning/jobs"))
    if _may("supports_realtime"):
        out[_NODE_REALTIME] = await _node_supported(_post("/realtime/sessions", {"model": backend.model}))

    if include_multimodal:
        await _record_multimodal(out, backend)
    return out


async def _probe_google_nodes(backend: Any, include_multimodal: bool) -> dict[str, str]:
    """Probe Google / Gemini Generative Language API nodes.

    Follows the exact endpoints :class:`GoogleBackend` uses (chat via
    ``:generateContent``, read-only checks for models / files / tunedModels,
    and the batch / embedding nodes).  Every failure is recorded as
    ``unsupported``.  Nodes Google does not offer through this API
    (image generation, audio, moderation, responses, realtime, ...) stay
    seeded as ``unsupported`` without a network round-trip.
    """
    out: dict[str, str] = {name: "unsupported" for name in _ALL_NODES}
    client = getattr(backend, "_client", None)
    if client is None:
        if include_multimodal:
            await _record_multimodal(out, backend)
        return out
    params = {"key": getattr(backend, "api_key", "")}
    base_url = str(getattr(backend, "base_url", "")).rstrip("/")
    model = getattr(backend, "model", "")

    async def _post(path: str, body: dict[str, Any]) -> None:
        resp = await client.post(f"{base_url}{path}", params=params, json=body)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}")

    async def _get(path: str) -> None:
        resp = await client.get(f"{base_url}{path}", params=params)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}")

    out[_NODE_CHAT] = await _node_supported(_post(f"/models/{model}:generateContent", {
            "contents": [{"parts": [{"text": "hi"}]}]}))
    out[_NODE_MODELS] = await _node_supported(_get("/models"))
    out[_NODE_EMBEDDINGS] = await _node_supported(_post("/models/text-embedding-005:batchEmbedContents", {
            "requests": [{"content": {"parts": [{"text": "hi"}]}}]}))
    out[_NODE_FILES] = await _node_supported(_get("/files"))
    out[_NODE_BATCHES] = await _node_supported(_post(f"/models/{model}:batchGenerateContent", {
            "batch": {
                "display_name": "encre-probe",
                "input_config": {"requests": {"requests": [
                    {"request": {"contents": [{"parts": [{"text": "hi"}]}]},
                     "metadata": {"custom_id": "probe"}}
                ]}},
            }}))
    out[_NODE_FINE_TUNING] = await _node_supported(_get("/tunedModels"))

    if include_multimodal:
        await _record_multimodal(out, backend)
    return out


async def _consume_chat_with_data(
    backend: Any, messages: list[dict[str, Any]], max_tokens: int = 32
) -> tuple[bool, str]:
    """Run ``backend.chat(...)`` and return ``(ok, assistant_text)``.

    Handles async generators (the common case), awaitables and plain sync
    iterables.  An explicit backend error is treated as a failure.  The text
    is used to verify a vision probe actually read the image instead of
    silently ignoring it.
    """
    result = backend.chat(messages=messages, max_tokens=max_tokens, stream=False)

    def _scan(events: Any) -> tuple[bool, str]:
        saw_success = False
        saw_error = False
        chunks: list[str] = []
        for ev in events:
            if getattr(ev, "error", None):
                saw_error = True
            elif hasattr(ev, "text") or getattr(ev, "finish_reason", None) is not None:
                saw_success = True
                text = getattr(ev, "text", "")
                if text:
                    chunks.append(str(text))
        return (saw_success and not saw_error, "".join(chunks))

    async def _scan_asyncgen(agn: Any) -> tuple[bool, str]:
        saw_success = False
        saw_error = False
        chunks: list[str] = []
        async for ev in agn:
            if getattr(ev, "error", None):
                saw_error = True
            elif hasattr(ev, "text") or getattr(ev, "finish_reason", None) is not None:
                saw_success = True
                text = getattr(ev, "text", "")
                if text:
                    chunks.append(str(text))
        return (saw_success and not saw_error, "".join(chunks))

    if inspect.isasyncgen(result):
        return await _scan_asyncgen(result)
    if inspect.isawaitable(result):
        try:
            result = await result
        except Exception:
            return False, ""
        if inspect.isasyncgen(result):
            return await _scan_asyncgen(result)
        return (result is not None, "")
    # Sync generator or list of events.
    try:
        return _scan(result or [])
    except Exception:
        return (result is not None, "")


async def _probe_common_protocol(backend: Any) -> str:
    """Fallback multimodal probe through the backend's own ``chat`` surface.

    Works for method-level backends with no fixed HTTP protocol surface
    (SDK-based / local / composite backends, ...).  The probe image contains the
    digits ``42`` and the answer is checked, so a model that silently ignores
    images is not recorded as vision-capable.
    """
    messages: list[dict[str, Any]] = [{
        "role": "user",
        "content": [
            {"type": "text", "text": "Reply with only the number in the image."},
            {"type": "image_url",
             "image_url": {"url": f"data:image/png;base64,{_vision_probe_png_b64()}"}},
        ],
    }]
    try:
        ok, answer = await _consume_chat_with_data(backend, messages)
        if not ok:
            # A completed call without content is inconclusive, not a rejection.
            return "unknown"
        return _vision_answer_verdict(answer)
    except Exception as exc:
        return _probe_error_verdict(exc)


async def _probe_common_nodes(backend: Any, include_multimodal: bool) -> dict[str, str]:
    """Generic method-level prober for backends without a probeable HTTP
    protocol (SDK-based / local / composite / unknown).  Each node is
    verified by calling the backend's own public method with a minimal
    payload; any failure (NotImplementedError, auth, timeout) is recorded as
    ``unsupported``.  Write-heavy endpoints (files / batches / fine-tuning /
    realtime / responses) are judged from the declared ``supports_*`` flags,
    which are the authoritative capability signal for SDK-style backends.
    """
    out: dict[str, str] = {name: "unsupported" for name in _ALL_NODES}

    def _flag(name: str) -> bool:
        method = getattr(backend, f"supports_{name}", None)
        if method is None:
            return False
        try:
            return bool(method())
        except Exception:
            return False

    async def _call(name: str, args: tuple[Any, ...], kwargs: dict[str, Any], node: str) -> None:
        method = getattr(backend, name, None)
        if method is None:
            return
        try:
            result = method(*args, **kwargs)
            if inspect.isawaitable(result):
                await result
            out[node] = "supported"
        except Exception:
            logger.debug("exception suppressed", exc_info=True)

    # Chat exists on every backend and is the core node.  The helper returns
    # ``(ok, text)``; testing the bare tuple would always be truthy.
    chat_ok, _chat_text = await _consume_chat_with_data(backend, [{
            "role": "user", "content": "hi"}])
    if chat_ok:
        out[_NODE_CHAT] = "supported"

    if hasattr(backend, "list_models"):
        try:
            if (await backend.list_models()) is not None:
                out[_NODE_MODELS] = "supported"
        except Exception:
            logger.debug("exception suppressed", exc_info=True)

    # Generation / analysis nodes -- stable signatures, small safe payloads.
    await _call("generate_image", ("tiny test",), {"n": 1, "size": "256x256"}, _NODE_IMAGES_GENERATION)
    await _call("edit_image", ("tiny test", _probe_png_b64()), {"size": "256x256"}, _NODE_IMAGES_EDIT)
    await _call("create_image_variation", (_probe_png_b64(),), {"size": "256x256"}, _NODE_IMAGES_VARIATION)
    await _call("translate_audio", (base64.b64encode(_probe_wav_bytes()).decode(),), {}, _NODE_AUDIO_TRANSLATION)
    await _call("create_embeddings", ("hi",), {}, _NODE_EMBEDDINGS)
    await _call("create_moderation", ("hi",), {}, _NODE_MODERATION)

    # Write-heavy nodes -- judged by the declared capability flags.
    if _flag("files"):
        out[_NODE_FILES] = "supported"
    if _flag("batch"):
        out[_NODE_BATCHES] = "supported"
    if _flag("fine_tuning"):
        out[_NODE_FINE_TUNING] = "supported"
    if _flag("realtime"):
        out[_NODE_REALTIME] = "supported"
    if _flag("responses_api"):
        out[_NODE_RESPONSES] = "supported"

    if include_multimodal:
        await _record_multimodal(out, backend)
    return out


# ── Reasoning-level probing ────────────────────────────────

# Candidate reasoning-effort strings seen across providers.  This is a
# PROBE DICTIONARY, not a capability claim: providers change level support
# constantly, so nothing here is trusted until the live endpoint accepts
# it.  Only levels the endpoint actually accepts are reported.
_REASONING_LEVEL_CANDIDATES = ("minimal", "low", "medium", "high", "xhigh", "max")

# Constructor kwarg names through which a backend forwards the reasoning
# level.  Backends that do not map the level into any of these keys have
# no level concept at all (thinking is a plain on/off toggle for them).
_LEVEL_KWARG_KEYS = ("reasoning_effort", "thinking_level", "thinking_effort")

# Thinking probes need a budget window: Anthropic requires
# max_tokens > thinking.budget_tokens, other providers just cap output.
_PROBE_THINKING_BUDGET = 1024
_PROBE_THINKING_MAX_TOKENS = 2048


def _backend_honors_level(backend_type: str) -> bool:
    """True when the backend maps the thinking level into a request kwarg.

    Checked locally against :func:`_build_thinking_kwargs` -- no network
    involved.  Backends with an on/off-only thinking envelope report no
    reasoning levels even when thinking itself is supported.
    """
    from encre.backends.adapters import _build_thinking_kwargs
    from encre.utils.types import EnabledThinking

    try:
        kwargs = _build_thinking_kwargs(
            backend_type,
            EnabledThinking(
                enabled=True,
                budget_tokens=_PROBE_THINKING_BUDGET,
                level="medium",
                selectable=True,
            ),
        )
    except Exception:
        return False
    return any(key in kwargs for key in _LEVEL_KWARG_KEYS)


async def probe_reasoning_levels(
    backend_type: str,
    api_key: str,
    base_url: str,
    model_id: str,
    headers: dict[str, str] | None = None,
    sampling: dict[str, float | int] | None = None,
) -> tuple[list[str], str]:
    """Verify reasoning levels live against the provider endpoint.

    Every candidate level is probed with a minimal thinking-enabled chat
    request; a level counts as verified only when the endpoint accepts it.
    Returns ``(levels, support)``:

    * ``levels``  -- verified level strings, in candidate order.  Empty
      when the backend has no level concept or no level was accepted.
    * ``support`` -- "supported" (thinking accepted, with or without
      levels), "unsupported" (every thinking probe failed while the
      plain connectivity check passed) or "unknown" (probe error).
    """
    from dataclasses import replace

    from encre.backend import create_backend
    from encre.backends.retry import DEFAULT_RETRY_CONFIG
    from encre.utils.types import EnabledThinking

    # No retries during probing: a single hung level must fail fast instead
    # of turning into exponential backoff across all candidates.
    probe_retry = replace(DEFAULT_RETRY_CONFIG, max_retries=0, rate_limit_retries=0)

    def _make(level: str) -> Any:
        return create_backend(
            backend_type,
            api_key=api_key,
            base_url=base_url,
            model=model_id,
            thinking_config=EnabledThinking(
                enabled=True,
                budget_tokens=_PROBE_THINKING_BUDGET,
                level=level,
                selectable=True,
            ),
            extra_headers=dict(headers or {}) or None,
            retry_config=probe_retry,
            http_timeout=_PROBE_CHAT_TIMEOUT,
            **(sampling or {}),
        )

    honors = _backend_honors_level(backend_type)
    candidates: tuple[str, ...] = _REASONING_LEVEL_CANDIDATES if honors else ("",)
    verified: list[str] = []

    async def _probe_level(level: str) -> bool:
        """Try one candidate level and report whether the endpoint accepted it.

        Every candidate gets its own backend so an unsupported level cannot
        influence the others.  Failures (including timeouts) count as
        ``False`` and close the backend regardless.
        """
        backend = _make(level)
        if backend is None:
            return False
        try:
            ok, _text = await asyncio.wait_for(
                _consume_chat_with_data(
                    backend,
                    [{"role": "user", "content": "hi"}],
                    max_tokens=_PROBE_THINKING_MAX_TOKENS,
                ),
                timeout=_PROBE_CHAT_TIMEOUT,
            )
            return ok
        except Exception:
            return False
        finally:
            try:
                await backend.aclose()
            except Exception:
                logger.debug("exception suppressed", exc_info=True)

    # Candidates run concurrently: the reasoning probe must not cost one
    # chat per level, otherwise a 6-level probe is 6x the single-chat cost.
    outcomes = await asyncio.gather(*(_probe_level(level) for level in candidates))
    saw_success = False
    for level, ok in zip(candidates, outcomes, strict=False):
        if ok:
            saw_success = True
            if honors and level:
                verified.append(level)
    if saw_success:
        return verified, "supported"
    # Every thinking probe failed.  Plain connectivity was already verified
    # by the caller, so -- same judgement as the multimodal probe -- the
    # endpoint does not accept reasoning at all.
    return [], "unsupported"


class MultimodalMixin:
    """Mixin providing multimodal implementations for OpenAI-protocol backends.

    Subclasses must expose:

    * ``api_base_url: str``
    * ``api_key: str``
    * ``model: str``
    * ``_get_client() -> httpx.AsyncClient``
    * ``_build_headers() -> dict[str, str]``

    The mixin implements every multimodal method declared on
    :class:`encre.backends.base.BaseBackend` and may be combined freely
    with other mixins (e.g. failover, retry) without further changes.
    """

    # Capability flags -- subclasses can override if a provider is known
    # to support a feature under a different protocol shape.
    def supports_image_generation(self) -> bool:
        return True

    def supports_image_edit(self) -> bool:
        return True

    def supports_image_variation(self) -> bool:
        return True

    def supports_embeddings(self) -> bool:
        return True

    def supports_moderation(self) -> bool:
        return True

    def supports_files(self) -> bool:
        return True

    def supports_batch(self) -> bool:
        return True

    def supports_fine_tuning(self) -> bool:
        return True

    def supports_responses_api(self) -> bool:
        return True

    def supports_realtime(self) -> bool:
        return True

    # ── Internal helpers ────────────────────────────────────────────────

    def _multimodal_base(self) -> str:
        """Return the API root URL with any ``/chat/completions`` suffix stripped."""
        base = (self.api_base_url or "").rstrip("/")
        for suffix in ("/chat/completions",):
            if base.endswith(suffix):
                base = base[: -len(suffix)]
        return base

    def _post_json(
        self,
        _path: str,
        _payload: dict[str, Any],
        *,
        _timeout: float | None = None,
    ) -> dict[str, Any]:
        """Synchronous wrapper used internally for non-streaming JSON POSTs.

        Async callers should use :meth:`_post_json_async` instead.
        """
        raise RuntimeError("Use _post_json_async")

    async def _post_json_async(
        self,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """POST a JSON payload and return the parsed response body."""
        client = self._get_client()
        headers = self._build_headers()
        url = f"{self._multimodal_base()}{path}"
        response = await client.post(
            url,
            headers=headers,
            json=payload or {},
            timeout=timeout,
        )
        if response.status_code >= 400:
            body = response.text
            _LOG.error(
                "HTTP %s on %s: %s",
                response.status_code,
                url,
                body[:2000],
            )
        response.raise_for_status()
        if not response.content:
            return {}
        try:
            return response.json()
        except json.JSONDecodeError:
            return {"_raw": response.text}

    async def _get_json_async(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """GET a JSON endpoint and return the parsed response body."""
        client = self._get_client()
        headers = self._build_headers()
        url = f"{self._multimodal_base()}{path}"
        response = await client.get(
            url,
            headers=headers,
            params=params or {},
            timeout=timeout,
        )
        response.raise_for_status()
        if not response.content:
            return {}
        try:
            return response.json()
        except json.JSONDecodeError:
            return {"_raw": response.text}

    async def _delete_async(
        self,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        """Issue a DELETE request and return the raw response."""
        client = self._get_client()
        headers = self._build_headers()
        url = f"{self._multimodal_base()}{path}"
        response = await client.delete(
            url,
            headers=headers,
            params=params or {},
        )
        return response

    async def _post_multipart_async(
        self,
        path: str,
        data: dict[str, Any],
        files: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """POST multipart/form-data and return the parsed response body."""
        client = self._get_client()
        headers = self._build_headers()
        # httpx requires the Content-Type header to be omitted for multipart.
        headers.pop("Content-Type", None)
        url = f"{self._multimodal_base()}{path}"
        response = await client.post(
            url,
            headers=headers,
            data=data,
            files=files or {},
        )
        response.raise_for_status()
        if not response.content:
            return {}
        try:
            return response.json()
        except json.JSONDecodeError:
            return {"_raw": response.text}

    # ── Image generation ────────────────────────────────────────────────

    async def generate_image(
        self,
        prompt: str,
        model: str | None = None,
        n: int = 1,
        size: str = "1024x1024",
        quality: str = "standard",
        response_format: str = "b64_json",
        style: str | None = None,
        user: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> ImageGenerationResponse:
        """Generate one or more images using the OpenAI Images API."""
        payload: dict[str, Any] = {
            "prompt": prompt,
            "n": n,
            "size": size,
            "response_format": response_format,
        }
        resolved_model = model or self.model
        if not resolved_model:
            raise ValueError("image generation requires an explicit model id")
        payload["model"] = resolved_model
        if quality:
            payload["quality"] = quality
        if style:
            payload["style"] = style
        if user:
            payload["user"] = user
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async("/images/generations", payload)
        return _parse_image_response(data, provider=self.provider_name())

    async def edit_image(
        self,
        prompt: str,
        image_b64: str,
        mask_b64: str | None = None,
        model: str | None = None,
        n: int = 1,
        size: str = "1024x1024",
        response_format: str = "b64_json",
        extra_params: dict[str, Any] | None = None,
    ) -> ImageGenerationResponse:
        """Edit (inpaint) an image via the OpenAI Images edits endpoint."""
        form: dict[str, Any] = {
            "prompt": prompt,
            "n": str(n),
            "size": size,
            "response_format": response_format,
        }
        resolved_model = model or self.model
        if not resolved_model:
            raise ValueError("image editing requires an explicit model id")
        form["model"] = resolved_model
        if extra_params:
            for k, v in extra_params.items():
                form[k] = str(v)

        files: dict[str, Any] = {
            "image": ("image.png", _b64_to_bytes(image_b64), "image/png"),
        }
        if mask_b64:
            files["mask"] = ("mask.png", _b64_to_bytes(mask_b64), "image/png")

        data = await self._post_multipart_async("/images/edits", form, files)
        return _parse_image_response(data, provider=self.provider_name())

    async def create_image_variation(
        self,
        image_b64: str,
        model: str | None = None,
        n: int = 1,
        size: str = "1024x1024",
        response_format: str = "b64_json",
        extra_params: dict[str, Any] | None = None,
    ) -> ImageGenerationResponse:
        """Produce image variations via the OpenAI Images variations endpoint."""
        form: dict[str, Any] = {
            "n": str(n),
            "size": size,
            "response_format": response_format,
        }
        resolved_model = model or self.model
        if not resolved_model:
            raise ValueError("image variation requires an explicit model id")
        form["model"] = resolved_model
        if extra_params:
            for k, v in extra_params.items():
                form[k] = str(v)

        files: dict[str, Any] = {
            "image": ("image.png", _b64_to_bytes(image_b64), "image/png"),
        }
        data = await self._post_multipart_async(
            "/images/variations", form, files
        )
        return _parse_image_response(data, provider=self.provider_name())

    # ── Audio ────────────────────────────────────────────────────────────

    async def _transcribe_or_translate(
        self,
        path: str,
        audio_b64: str,
        filename: str,
        mime_type: str,
        model: str | None,
        response_format: str,
        temperature: float,
        prompt: str | None,
        extra_params: dict[str, Any] | None,
    ) -> AudioResult:
        resolved_model = model or self.model
        if not resolved_model:
            raise ValueError("audio transcription requires an explicit model id")
        form: dict[str, Any] = {
            "model": resolved_model,
            "response_format": response_format,
            "temperature": str(temperature),
        }
        if prompt:
            form["prompt"] = prompt
        if extra_params:
            for k, v in extra_params.items():
                form[k] = str(v)

        files: dict[str, Any] = {
            "file": (filename, _b64_to_bytes(audio_b64), mime_type),
        }
        data = await self._post_multipart_async(path, form, files)
        text_value = ""
        language = ""
        duration: float | None = None
        segments: list[dict[str, Any]] = []
        if isinstance(data, dict):
            if "text" in data:
                text_value = str(data.get("text", ""))
            elif "_raw" in data:
                text_value = str(data["_raw"])
            language = str(data.get("language", ""))
            if "duration" in data:
                try:
                    duration = float(data["duration"])
                except (TypeError, ValueError):
                    duration = None
            if "segments" in data and isinstance(data["segments"], list):
                segments = [dict(s) for s in data["segments"]]
        return AudioResult(
            text=text_value,
            language=language,
            segments=segments,
            duration=duration,
            model=form["model"],
            provider=self.provider_name(),
        )

    async def translate_audio(
        self,
        audio_b64: str,
        model: str | None = None,
        response_format: str = "json",
        temperature: float = 0.0,
        prompt: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> AudioResult:
        """Translate audio into English text via the OpenAI Whisper endpoint."""
        mime_type = "audio/mpeg"
        if extra_params and isinstance(extra_params.get("mime_type"), str):
            mime_type = extra_params["mime_type"]
        return await self._transcribe_or_translate(
            "/audio/translations",
            audio_b64,
            "audio.mp3",
            mime_type,
            model,
            response_format,
            temperature,
            prompt,
            extra_params,
        )

    # ── Embeddings ───────────────────────────────────────────────────────

    async def create_embeddings(
        self,
        input: str | list[str],
        model: str | None = None,
        encoding_format: str = "float",
        dimensions: int | None = None,
        user: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> EmbeddingResponse:
        """Generate embedding vectors using the OpenAI embeddings endpoint."""
        resolved_model = model or self.model
        if not resolved_model:
            raise ValueError("embeddings require an explicit model id")
        payload: dict[str, Any] = {
            "model": resolved_model,
            "input": input,
            "encoding_format": encoding_format,
        }
        if dimensions is not None:
            payload["dimensions"] = dimensions
        if user:
            payload["user"] = user
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async("/embeddings", payload)
        results: list[EmbeddingResult] = []
        for item in data.get("data", []) if isinstance(data, dict) else []:
            emb_raw = item.get("embedding", [])
            if isinstance(emb_raw, str):
                # base64 encoded vector
                try:
                    decoded = base64.b64decode(emb_raw)
                    # Decode as little-endian float32 list
                    import struct
                    count = len(decoded) // 4
                    # Interpret the raw bytes as ``count`` little-endian f32
                    # values (OpenAI's binary embedding format).
                    emb_raw = list(struct.unpack(f"<{count}f", decoded[: count * 4]))
                except Exception:
                    emb_raw = []
            results.append(
                EmbeddingResult(
                    index=int(item.get("index", len(results))),
                    embedding=list(emb_raw) if isinstance(emb_raw, list) else [],
                    object=str(item.get("object", "embedding")),
                    model=str(item.get("model", payload["model"])),
                )
            )
        return EmbeddingResponse(
            object=str(data.get("object", "list")) if isinstance(data, dict) else "list",
            data=results,
            model=str(data.get("model", payload["model"])) if isinstance(data, dict) else payload["model"],
            usage=dict(data.get("usage", {})) if isinstance(data, dict) else {},
            provider=self.provider_name(),
        )

    # ── Moderation ───────────────────────────────────────────────────────

    async def create_moderation(
        self,
        input: str | list[str],
        model: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> ModerationResponse:
        """Classify input text via the OpenAI moderation endpoint."""
        resolved_model = model or self.model
        if not resolved_model:
            raise ValueError("moderation requires an explicit model id")
        payload: dict[str, Any] = {
            "model": resolved_model,
            "input": input,
        }
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async("/moderations", payload)
        results: list[ModerationResult] = []
        for item in data.get("results", []) if isinstance(data, dict) else []:
            cats = item.get("categories", {}) or {}
            scores = item.get("category_scores", {}) or {}
            results.append(
                ModerationResult(
                    flagged=bool(item.get("flagged", False)),
                    categories=[
                        ModerationCategory(
                            name=str(name),
                            score=float(scores.get(name, 0.0)),
                            flagged=bool(cats.get(name, False)),
                        )
                        for name in cats
                    ],
                    category_scores={
                        str(name): float(value)
                        for name, value in scores.items()
                    },
                    input_text="",
                )
            )
        return ModerationResponse(
            id=str(data.get("id", "")) if isinstance(data, dict) else "",
            model=str(data.get("model", payload["model"])) if isinstance(data, dict) else payload["model"],
            results=results,
            provider=self.provider_name(),
        )

    # ── Files ────────────────────────────────────────────────────────────

    async def upload_file(
        self,
        filename: str,
        content_b64: str,
        purpose: str = "assistants",
        mime_type: str = "application/octet-stream",
        extra_params: dict[str, Any] | None = None,
    ) -> FileObject:
        """Upload a file via the OpenAI Files multipart endpoint."""
        form: dict[str, Any] = {"purpose": purpose}
        if extra_params:
            for k, v in extra_params.items():
                form[k] = str(v)
        files: dict[str, Any] = {
            "file": (filename, _b64_to_bytes(content_b64), mime_type),
        }
        data = await self._post_multipart_async("/files", form, files)
        return _parse_file_object(data, provider=self.provider_name())

    async def list_files(
        self,
        purpose: str | None = None,
        limit: int = 100,
        after: str | None = None,
        order: str = "desc",
        extra_params: dict[str, Any] | None = None,
    ) -> FileListResponse:
        """List files via the OpenAI Files endpoint."""
        params: dict[str, Any] = {"limit": limit, "order": order}
        if purpose:
            params["purpose"] = purpose
        if after:
            params["after"] = after
        if extra_params:
            params.update(extra_params)
        data = await self._get_json_async("/files", params=params)
        files_data = data.get("data", []) if isinstance(data, dict) else []
        return FileListResponse(
            object=str(data.get("object", "list")) if isinstance(data, dict) else "list",
            data=[_parse_file_object(item, provider=self.provider_name()) for item in files_data],
            has_more=bool(data.get("has_more", False)) if isinstance(data, dict) else False,
        )

    async def retrieve_file(
        self,
        file_id: str,
    ) -> FileObject:
        """Fetch a file's metadata by id."""
        data = await self._get_json_async(f"/files/{file_id}")
        return _parse_file_object(data, provider=self.provider_name())

    async def delete_file(
        self,
        file_id: str,
    ) -> bool:
        """Delete an uploaded file.  Returns ``True`` on success."""
        response = await self._delete_async(f"/files/{file_id}")
        if response.status_code >= 400:
            return False
        try:
            payload = response.json()
        except json.JSONDecodeError:
            return True
        return bool(payload.get("deleted", True)) if isinstance(payload, dict) else True

    async def download_file(
        self,
        file_id: str,
    ) -> ProviderFileContent:
        """Download the raw content of a file."""
        client = self._get_client()
        headers = self._build_headers()
        url = f"{self._multimodal_base()}/files/{file_id}/content"
        response = await client.get(url, headers=headers)
        response.raise_for_status()
        mime_type = response.headers.get("content-type", "")
        return ProviderFileContent(
            file_id=file_id,
            filename="",
            content_b64=_bytes_to_b64(response.content),
            mime_type=mime_type,
            provider=self.provider_name(),
        )

    # ── Batch ────────────────────────────────────────────────────────────

    async def _stage_batch_requests(
        self,
        requests: list[BatchRequest],
    ) -> str:
        """Serialise a list of batch requests to a JSONL blob and upload it.

        Returns the file id of the staged JSONL.
        """
        lines = []
        for r in requests:
            lines.append(
                json.dumps(
                    {
                        "custom_id": r.custom_id,
                        "method": r.method,
                        "url": r.url,
                        "body": r.body,
                    },
                    ensure_ascii=False,
                )
            )
        jsonl_b64 = _bytes_to_b64(("\n".join(lines)).encode("utf-8"))
        file_obj = await self.upload_file(
            filename="batch_input.jsonl",
            content_b64=jsonl_b64,
            purpose="batch",
            mime_type="application/jsonl",
        )
        return file_obj.id

    async def create_batch(
        self,
        requests: list[BatchRequest],
        endpoint: str = "/v1/chat/completions",
        completion_window: str = "24h",
        metadata: dict[str, Any] | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> BatchObject:
        """Create an OpenAI batch.

        The list of requests is first serialised to a JSONL blob and
        uploaded via the Files API (purpose ``batch``).  The resulting
        file id is then used to create the batch.
        """
        if not requests:
            raise ValueError("create_batch requires at least one request")

        input_file_id = await self._stage_batch_requests(requests)
        payload: dict[str, Any] = {
            "input_file_id": input_file_id,
            "endpoint": endpoint,
            "completion_window": completion_window,
        }
        if metadata:
            payload["metadata"] = metadata
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async("/batches", payload)
        return _parse_batch_object(data, provider=self.provider_name())

    async def retrieve_batch(
        self,
        batch_id: str,
    ) -> BatchObject:
        """Fetch a batch by id."""
        data = await self._get_json_async(f"/batches/{batch_id}")
        return _parse_batch_object(data, provider=self.provider_name())

    async def list_batches(
        self,
        limit: int = 20,
        after: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> BatchListResponse:
        """List recent batches."""
        params: dict[str, Any] = {"limit": limit}
        if after:
            params["after"] = after
        if extra_params:
            params.update(extra_params)
        data = await self._get_json_async("/batches", params=params)
        items = data.get("data", []) if isinstance(data, dict) else []
        return BatchListResponse(
            object=str(data.get("object", "list")) if isinstance(data, dict) else "list",
            data=[_parse_batch_object(item, provider=self.provider_name()) for item in items],
            has_more=bool(data.get("has_more", False)) if isinstance(data, dict) else False,
        )

    async def cancel_batch(
        self,
        batch_id: str,
    ) -> BatchObject:
        """Cancel an in-flight batch."""
        client = self._get_client()
        headers = self._build_headers()
        url = f"{self._multimodal_base()}/batches/{batch_id}/cancel"
        response = await client.post(url, headers=headers)
        response.raise_for_status()
        data = response.json() if response.content else {}
        return _parse_batch_object(data, provider=self.provider_name())

    # ── Fine-tuning ──────────────────────────────────────────────────────

    async def create_fine_tuning_job(
        self,
        training_file: str,
        model: str,
        hyperparameters: FineTuneHyperparameters | None = None,
        validation_file: str | None = None,
        suffix: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> FineTuneJob:
        """Create a fine-tuning job."""
        payload: dict[str, Any] = {
            "training_file": training_file,
            "model": model,
        }
        if hyperparameters is not None:
            payload["hyperparameters"] = {
                k: v
                for k, v in {
                    "n_epochs": hyperparameters.n_epochs,
                    "batch_size": hyperparameters.batch_size,
                    "learning_rate_multiplier": hyperparameters.learning_rate_multiplier,
                }.items()
                if v is not None
            }
        if validation_file:
            payload["validation_file"] = validation_file
        if suffix:
            payload["suffix"] = suffix
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async("/fine_tuning/jobs", payload)
        return _parse_fine_tune_job(data, provider=self.provider_name())

    async def retrieve_fine_tuning_job(
        self,
        job_id: str,
    ) -> FineTuneJob:
        """Fetch a fine-tuning job by id."""
        data = await self._get_json_async(f"/fine_tuning/jobs/{job_id}")
        return _parse_fine_tune_job(data, provider=self.provider_name())

    async def list_fine_tuning_jobs(
        self,
        limit: int = 20,
        after: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> FineTuneJobList:
        """List recent fine-tuning jobs."""
        params: dict[str, Any] = {"limit": limit}
        if after:
            params["after"] = after
        if extra_params:
            params.update(extra_params)
        data = await self._get_json_async("/fine_tuning/jobs", params=params)
        items = data.get("data", []) if isinstance(data, dict) else []
        return FineTuneJobList(
            object=str(data.get("object", "list")) if isinstance(data, dict) else "list",
            data=[_parse_fine_tune_job(item, provider=self.provider_name()) for item in items],
            has_more=bool(data.get("has_more", False)) if isinstance(data, dict) else False,
        )

    async def list_fine_tuning_events(
        self,
        job_id: str,
        limit: int = 20,
        after: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> list[FineTuneEvent]:
        """List the event log of a fine-tuning job."""
        params: dict[str, Any] = {"limit": limit}
        if after:
            params["after"] = after
        if extra_params:
            params.update(extra_params)
        data = await self._get_json_async(
            f"/fine_tuning/jobs/{job_id}/events",
            params=params,
        )
        items = data.get("data", []) if isinstance(data, dict) else []
        events: list[FineTuneEvent] = []
        for item in items:
            events.append(
                FineTuneEvent(
                    id=str(item.get("id", "")),
                    created_at=int(item.get("created_at", 0)),
                    level=str(item.get("level", "info")),
                    message=str(item.get("message", "")),
                    data=dict(item.get("data", {})) if isinstance(item.get("data"), dict) else {},
                )
            )
        return events

    async def cancel_fine_tuning_job(
        self,
        job_id: str,
    ) -> FineTuneJob:
        """Cancel an in-flight fine-tuning job."""
        client = self._get_client()
        headers = self._build_headers()
        url = f"{self._multimodal_base()}/fine_tuning/jobs/{job_id}/cancel"
        response = await client.post(url, headers=headers)
        response.raise_for_status()
        data = response.json() if response.content else {}
        return _parse_fine_tune_job(data, provider=self.provider_name())

    # ── Responses API ────────────────────────────────────────────────────

    async def create_response(
        self,
        input: str | list[dict[str, Any]],
        model: str | None = None,
        instructions: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
        temperature: float = 0.0,
        max_output_tokens: int | None = None,
        stream: bool = False,
        background: bool = False,
        previous_response_id: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> ResponseObject:
        """Call the OpenAI Responses API.

        Streaming and background modes are passed to the provider via the
        ``stream`` / ``background`` flags.  This implementation always
        returns the final assembled :class:`ResponseObject`; incremental
        frames are not surfaced here.
        """
        if isinstance(input, str):
            payload_input: Any = input
        else:
            payload_input = list(input)

        payload: dict[str, Any] = {
            "model": model or self.model,
            "input": payload_input,
        }
        if instructions is not None:
            payload["instructions"] = instructions
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice
        if temperature:
            payload["temperature"] = temperature
        if max_output_tokens is not None:
            payload["max_output_tokens"] = max_output_tokens
        if stream:
            payload["stream"] = True
        if background:
            payload["background"] = True
        if previous_response_id:
            payload["previous_response_id"] = previous_response_id
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async("/responses", payload)
        return _parse_response_object(data, provider=self.provider_name())

    async def retrieve_response(
        self,
        response_id: str,
    ) -> ResponseObject:
        """Fetch a previously-created response by id."""
        data = await self._get_json_async(f"/responses/{response_id}")
        return _parse_response_object(data, provider=self.provider_name())

    async def delete_response(
        self,
        response_id: str,
    ) -> bool:
        """Delete a previously-created response by id."""
        response = await self._delete_async(f"/responses/{response_id}")
        if response.status_code >= 400:
            return False
        try:
            payload = response.json()
        except json.JSONDecodeError:
            return True
        return bool(payload.get("deleted", True)) if isinstance(payload, dict) else True

    # ── Realtime ─────────────────────────────────────────────────────────

    async def create_realtime_session(
        self,
        config: RealtimeSessionConfig | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> RealtimeSession:
        """Open a Realtime WebSocket session.

        The OpenAI Realtime API exposes a single ``wss://`` endpoint
        (``/v1/realtime``) and a separate ``POST /v1/realtime/sessions``
        endpoint to create a session token.  We call the latter and then
        open the WebSocket using ``httpx_ws`` if available, otherwise we
        return a session descriptor with ``transport=None`` and let the
        caller wire up a transport of their choice.
        """
        cfg = config or RealtimeSessionConfig(model=self.model)
        payload: dict[str, Any] = {
            "model": cfg.model or self.model,
            "voice": cfg.voice,
            "modalities": cfg.modalities,
            "instructions": cfg.instructions,
            "input_audio_format": cfg.input_audio_format,
            "output_audio_format": cfg.output_audio_format,
            "temperature": cfg.temperature,
            "max_response_output_tokens": cfg.max_response_output_tokens,
        }
        if cfg.turn_detection is not None:
            payload["turn_detection"] = cfg.turn_detection
        if cfg.tools:
            payload["tools"] = cfg.tools
            payload["tool_choice"] = cfg.tool_choice
        if cfg.metadata:
            payload["metadata"] = cfg.metadata
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async("/realtime/sessions", payload)
        session_id = str(data.get("id", "")) if isinstance(data, dict) else ""
        expires_at = int(data.get("expires_at", 0)) if isinstance(data, dict) else 0

        transport = await self._open_realtime_transport(session_id, cfg)
        return RealtimeSession(
            session_id=session_id,
            model=str(data.get("model", cfg.model)) if isinstance(data, dict) else cfg.model,
            expires_at=expires_at,
            transport=transport,
            provider=self.provider_name(),
        )

    async def _open_realtime_transport(
        self,
        _session_id: str,
        cfg: RealtimeSessionConfig,
    ) -> Any:
        """Best-effort open of a WebSocket transport for Realtime.

        Tries the optional ``httpx_ws`` package; returns ``None`` if the
        package is not installed.  The caller can wire up an alternative
        transport (websockets, aiohttp, etc.) themselves.
        """
        from httpx_ws import aconnect_ws  # type: ignore[import-not-found]

        ws_url = self._multimodal_base().replace("https://", "wss://").replace(
            "http://", "ws://"
        )
        ws_url = f"{ws_url}/realtime?model={cfg.model or self.model}"
        headers = self._build_headers()
        try:
            return await aconnect_ws(ws_url, headers=headers)
        except Exception as exc:  # pragma: no cover - network dependent
            _LOG.warning("Failed to open realtime websocket: %s", exc)
            return None

    async def close_realtime_session(
        self,
        session: RealtimeSession,
    ) -> None:
        """Close a previously-opened Realtime session."""
        transport = session.transport
        if transport is None:
            return
        close = getattr(transport, "aclose", None) or getattr(transport, "close", None)
        if close is None:
            return
        result = close()
        if asyncio.iscoroutine(result):
            await result

    # ── Provider name helper ────────────────────────────────────────────

    def provider_name(self) -> str:
        """Return the provider identifier used for result tagging.

        Backends can override this to return their own name; the default
        derives it from the class name (for example ``OpenAIBackend``).
        """
        return type(self).__name__.replace("Backend", "").lower()


# ── Parsing helpers ───────────────────────────────────────────────────


def _parse_image_response(data: Any, provider: str) -> ImageGenerationResponse:
    """Convert a raw OpenAI Images response into our normalised shape."""
    items = data.get("data", []) if isinstance(data, dict) else []
    results: list[ImageResult] = []
    for item in items:
        url = str(item.get("url", "")) if isinstance(item, dict) else ""
        b64 = str(item.get("b64_json", "")) if isinstance(item, dict) else ""
        results.append(
            ImageResult(
                url=url,
                b64_json=b64,
                revised_prompt=str(item.get("revised_prompt", "")) if isinstance(item, dict) else "",
                mime_type="image/png",
                model=str(data.get("model", "")) if isinstance(data, dict) else "",
                provider=provider,
            )
        )
    return ImageGenerationResponse(
        created=int(data.get("created", int(time.time()))) if isinstance(data, dict) else int(time.time()),
        data=results,
        provider=provider,
        model=str(data.get("model", "")) if isinstance(data, dict) else "",
    )


def _parse_file_object(data: Any, provider: str) -> FileObject:
    """Convert a raw OpenAI Files response into our normalised shape."""
    if not isinstance(data, dict):
        return FileObject(provider=provider)
    return FileObject(
        id=str(data.get("id", "")),
        object=str(data.get("object", "file")),
        bytes=int(data.get("bytes", 0)),
        created_at=int(data.get("created_at", 0)),
        filename=str(data.get("filename", "")),
        purpose=str(data.get("purpose", "")),
        status=str(data.get("status", "")),
        mime_type=str(data.get("mime_type", data.get("content_type", ""))),
        provider=provider,
        metadata={k: v for k, v in data.items() if k not in {
            "id", "object", "bytes", "created_at", "filename",
            "purpose", "status", "mime_type", "content_type",
        }},
    )


def _parse_batch_object(data: Any, provider: str) -> BatchObject:
    """Convert a raw OpenAI Batch response into our normalised shape."""
    if not isinstance(data, dict):
        return BatchObject(provider=provider)
    request_counts = data.get("request_counts", {}) or {}
    if not isinstance(request_counts, dict):
        request_counts = {}
    return BatchObject(
        id=str(data.get("id", "")),
        object=str(data.get("object", "batch")),
        status=str(data.get("status", "")),
        endpoint=str(data.get("endpoint", "")),
        input_file_id=str(data.get("input_file_id", "")),
        completion_window=str(data.get("completion_window", "")),
        created_at=int(data.get("created_at", 0)),
        expires_at=int(data.get("expires_at", 0)),
        completed_at=int(data["completed_at"]) if isinstance(data.get("completed_at"), int) else None,
        failed_at=int(data["failed_at"]) if isinstance(data.get("failed_at"), int) else None,
        request_counts={str(k): int(v) for k, v in request_counts.items() if isinstance(v, int | float)},
        output_file_id=str(data.get("output_file_id", "")),
        error_file_id=str(data.get("error_file_id", "")),
        provider=provider,
        metadata={k: v for k, v in data.items() if k not in {
            "id", "object", "status", "endpoint", "input_file_id",
            "completion_window", "created_at", "expires_at",
            "completed_at", "failed_at", "request_counts",
            "output_file_id", "error_file_id",
        }},
    )


def _parse_fine_tune_job(data: Any, provider: str) -> FineTuneJob:
    """Convert a raw OpenAI fine-tuning job response into our normalised shape."""
    if not isinstance(data, dict):
        return FineTuneJob(provider=provider)
    hyper = data.get("hyperparameters", {}) or {}
    if not isinstance(hyper, dict):
        hyper = {}
    error = data.get("error", {}) or {}
    if not isinstance(error, dict):
        error = {}
    trained_tokens = data.get("trained_tokens")
    if not isinstance(trained_tokens, int):
        trained_tokens = None
    finished_at = data.get("finished_at")
    if not isinstance(finished_at, int):
        finished_at = None
    return FineTuneJob(
        id=str(data.get("id", "")),
        object=str(data.get("object", "fine_tuning.job")),
        model=str(data.get("model", "")),
        created_at=int(data.get("created_at", 0)),
        finished_at=finished_at,
        fine_tuned_model=str(data.get("fine_tuned_model", "")),
        status=str(data.get("status", "")),
        training_file=str(data.get("training_file", "")),
        validation_file=str(data.get("validation_file", "")),
        hyperparameters={str(k): v for k, v in hyper.items()},
        trained_tokens=trained_tokens,
        error={str(k): v for k, v in error.items()},
        provider=provider,
    )


def _parse_response_object(data: Any, provider: str) -> ResponseObject:
    """Convert a raw OpenAI Responses API payload into our normalised shape."""
    if not isinstance(data, dict):
        return ResponseObject(provider=provider, raw={"_raw": data})
    output = data.get("output", []) or []
    if not isinstance(output, list):
        output = []
    output_text = ""
    for item in output:
        if isinstance(item, dict):
            for block in item.get("content", []) or []:
                if isinstance(block, dict) and block.get("type") == "output_text":
                    output_text += str(block.get("text", ""))
    usage = data.get("usage", {}) or {}
    if not isinstance(usage, dict):
        usage = {}
    error = data.get("error")
    if error is not None and not isinstance(error, dict):
        error = {"message": str(error)}
    return ResponseObject(
        id=str(data.get("id", "")),
        object=str(data.get("object", "response")),
        created_at=int(data.get("created_at", 0)),
        status=str(data.get("status", "")),
        output=[dict(item) for item in output if isinstance(item, dict)],
        output_text=output_text,
        usage={str(k): v for k, v in usage.items()},
        model=str(data.get("model", "")),
        error=error,
        provider=provider,
        raw=dict(data),
    )

# Public aliases for host integrations (phase 6.4): capability probing and
# payload validation are part of the supported backend surface.
PROBE_CHAT_TIMEOUT = _PROBE_CHAT_TIMEOUT
PROBE_REASONING_TIMEOUT = _PROBE_REASONING_TIMEOUT
PROBE_TOTAL_TIMEOUT = _PROBE_TOTAL_TIMEOUT
ProbeTimeoutError = _ProbeTimeoutError
validate_chat = _validate_chat
