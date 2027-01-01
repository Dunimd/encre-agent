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


import base64
import io
import mimetypes
import os
from typing import Any
from typing import TYPE_CHECKING

from ._multimodal_common import (
    IMAGE_EXTENSION_MIMES as IMAGE_EXTENSION_MIMES,
    MULTIMODAL_INPUT_KINDS as MULTIMODAL_INPUT_KINDS,
    _IMAGE_MAGIC as _IMAGE_MAGIC,
    _ISO_BMFF_AVIF_BRANDS as _ISO_BMFF_AVIF_BRANDS,
    _ISO_BMFF_HEIC_BRANDS as _ISO_BMFF_HEIC_BRANDS,
    _MAX_IMAGE_BYTES as _MAX_IMAGE_BYTES,
    _MAX_IMAGE_EDGE as _MAX_IMAGE_EDGE,
    _MAX_OCR_TEXT_CHARS as _MAX_OCR_TEXT_CHARS,
    _MEDIA_MIME_PREFIXES as _MEDIA_MIME_PREFIXES,
    _SUPPORTED_IMAGE_MIMES as _SUPPORTED_IMAGE_MIMES,
    logger as logger,
)

if TYPE_CHECKING:
    from .multimodal import _cached_image_data_url as _cached_image_data_url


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
    except Exception as exc:
        # Optional dependency: without it HEIC files fall back to the text
        # projection instead of failing the whole turn.
        logger.debug("pillow_heif opener unavailable, using text projection: %s", exc)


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
        return frozenset(
            str(kind).lower()
            for kind in declared
            if str(kind).lower() in MULTIMODAL_INPUT_KINDS
        )
    return frozenset({"image"})


_MULTIMODAL_CAPABILITY_NODES: dict[str, str] = {
    "image": "multimodal_input",
    "pdf": "multimodal_input_pdf",
    "audio": "multimodal_input_audio",
    "video": "multimodal_input_video",
}


def multimodal_kinds_from_capabilities(capabilities: Any) -> frozenset[str] | None:
    """Resolve one model's declared input media kinds from its capability map.

    The map is authoritative whenever any multimodal input node is present:
    only nodes marked ``"supported"`` contribute a kind, so a scanned image- or
    video-capable model is gated by its own declaration instead of the
    provider-wide surface.  A mapping without any multimodal input node
    declares no media input.

    Args:
        capabilities: Per-model capability map, or ``None`` for a legacy row
            with no explicit selection.

    Returns:
        The declared kinds, or ``None`` when *capabilities* is not a mapping.
    """
    if not isinstance(capabilities, dict):
        return None
    return frozenset(
        kind
        for kind, node in _MULTIMODAL_CAPABILITY_NODES.items()
        if str(capabilities.get(node, "") or "").lower() == "supported"
    )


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
        except Exception as exc:
            logger.debug("multimodal render attempt skipped: %s", exc)
    return "\n".join(
        f"- **{att.get('name') or 'file'}**"
        + (f" at `{att.get('path')}`" if att.get("path") else "")
        for att in attachments
    )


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


def _read_image_data_url(path: str) -> str:
    """Return a data URL for *path*, invalidated by mtime and size."""
    try:
        stat = os.stat(path)
    except OSError:
        return ""
    return _cached_image_data_url(path, int(stat.st_mtime_ns), int(stat.st_size))


class _ProbeTimeoutError(Exception):
    """Raised when the connectivity probe does not answer in time."""


ProbeTimeoutError = _ProbeTimeoutError
