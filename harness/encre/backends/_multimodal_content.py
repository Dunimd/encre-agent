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
from functools import lru_cache
from typing import Any
from typing import TYPE_CHECKING

from ._multimodal_common import (
    _FILE_URL_PREFIX as _FILE_URL_PREFIX,
    _MAX_IMAGES_PER_MESSAGE as _MAX_IMAGES_PER_MESSAGE,
    _MAX_MEDIA_BYTES as _MAX_MEDIA_BYTES,
    _PROBE_PNG_B64 as _PROBE_PNG_B64,
    _VISION_PROBE_ANSWER as _VISION_PROBE_ANSWER,
    _VISION_PROBE_ANSWER_FORMS as _VISION_PROBE_ANSWER_FORMS,
    _VISION_REFUSAL_MARKERS as _VISION_REFUSAL_MARKERS,
)
from ._multimodal_media import (
    _bytes_to_b64 as _bytes_to_b64,
    _read_image_data_url as _read_image_data_url,
    _render_non_images as _render_non_images,
    describe_image_attachment as describe_image_attachment,
    media_kind_of as media_kind_of,
    media_mime_for_attachment as media_mime_for_attachment,
    normalize_image_payload as normalize_image_payload,
    read_attachment_payload as read_attachment_payload,
    sniff_image_mime as sniff_image_mime,
)

if TYPE_CHECKING:
    from .multimodal import _probe_error_verdict as _probe_error_verdict


def build_user_content_blocks(
    prompt: str,
    attachments: list[dict[str, Any]] | None,
    *,
    max_images: int = _MAX_IMAGES_PER_MESSAGE,
    text_formatter: Any = None,
    allowed_media: frozenset[str] | None = None,
    notes: list[str] | None = None,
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
        allowed_media: Media kinds the active model accepts
            (:func:`declared_multimodal_kinds`); kinds outside it degrade to
            a text note.  ``None`` accepts every kind, which is the historical
            behaviour.
        notes: Optional sink for attachment-derived text notes (unreadable /
            omitted / unsupported images and media, plus the rendered
            non-image attachment body).  When provided, those notes are
            appended there instead of to the returned blocks, so the caller
            can inject them as machine context rather than user content.

    Returns:
        A content array starting with the prompt text, followed by image
        blocks and one text block for the remaining attachments (or the
        notes sink when supplied).
    """
    def _add_note(text: str) -> None:
        if notes is not None:
            notes.append(text)
        else:
            blocks.append({"type": "text", "text": text})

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
        if is_image and allowed_media is not None and "image" not in allowed_media:
            _add_note(
                f"[Attached image {name}"
                + (f" at `{path}`" if path else "")
                + " — the active model does not accept image input inline. "
                "If you need to inspect the file, use the available file tools.]"
            )
            continue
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
            _add_note(describe_image_attachment(att, payload=payload))
            continue
        if is_image:
            _add_note(
                f"[Attached image omitted: {name} at `{path}` (per-message image limit reached)]"
            )
            continue
        media_type = media_mime_for_attachment(att, declared, payload)
        if media_type is not None:
            kind = media_kind_of(media_type)
            if allowed_media is not None and kind is not None and kind not in allowed_media:
                _add_note(
                    f"[Attached {name} ({media_type}) at `{path}` — the "
                    "active endpoint does not accept this media type "
                    "inline. If you need to inspect the file, use the "
                    "available file tools.]"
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
                _add_note(
                    f"[Attached {name} ({media_type}) at `{path}` — too large to inline; "
                    "ask the user to upload a smaller file or use a file tool]"
                )
            continue
        non_images.append(att)
    rendered = _render_non_images(non_images, text_formatter)
    if rendered:
        _add_note(rendered)
    if not blocks:
        blocks.append({"type": "text", "text": ""})
    return blocks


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


def _message_text(message: Any) -> str:
    """Extract visible text from one OpenAI-style assistant message."""
    if not isinstance(message, dict):
        return ""
    content = message.get("content", "")
    if isinstance(content, list):
        text = " ".join(
            str(part.get("text", ""))
            for part in content
            if isinstance(part, dict)
        )
    else:
        text = str(content or "")
    # Reasoning models that default to thinking can exhaust a small budget
    # before emitting ``content``; the reasoning trace still proves the model
    # saw the probe image when it names the digits.
    if not text.strip():
        reasoning = message.get("reasoning_content") or message.get("reasoning")
        if isinstance(reasoning, list):
            text = " ".join(
                str(part.get("text", ""))
                for part in reasoning
                if isinstance(part, dict)
            )
        elif isinstance(reasoning, str):
            text = reasoning
    return text


def _openai_answer_text(data: dict[str, Any]) -> str:
    """Extract assistant text from an OpenAI chat-completions response body."""
    try:
        choices = data.get("choices") or []
        return _message_text(choices[0].get("message", {}))
    except Exception:
        return ""


def _openai_responses_answer_text(data: dict[str, Any]) -> str:
    """Extract assistant text from an OpenAI Responses API response body."""
    try:
        direct = data.get("output_text")
        if isinstance(direct, str) and direct.strip():
            return direct
        parts: list[str] = []
        for item in data.get("output") or []:
            if not isinstance(item, dict):
                continue
            content = item.get("content")
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and str(part.get("type", "")) in (
                        "output_text",
                        "text",
                        "summary_text",
                    ):
                        parts.append(str(part.get("text", "")))
            # Reasoning summaries are a fallback for models whose final text
            # was empty or truncated; a hit still proves image comprehension.
            if item.get("type") == "reasoning":
                for part in item.get("summary") or []:
                    if isinstance(part, dict):
                        parts.append(str(part.get("text", "")))
        return " ".join(part for part in parts if part)
    except Exception:
        return ""


def _is_deepseek_backend(backend: Any) -> bool:
    """Whether *backend* targets DeepSeek's OpenAI-compatible endpoint."""
    base_url = (
        str(getattr(backend, "api_base_url", "") or "")
        or str(getattr(backend, "base_url", "") or "")
    ).lower()
    model = str(getattr(backend, "model", "") or "").lower()
    return "deepseek" in base_url or model.startswith("deepseek")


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


_VISION_PROBE_MAX_TOKENS = 512


def _apply_probe_sampling(backend: Any, payload: dict[str, Any]) -> None:
    """Merge configured sampling overrides into a probe body when available."""
    merge = getattr(backend, "_merge_sampling_overrides", None)
    if callable(merge):
        merge(payload)


async def _probe_openai_chat_protocol(backend: Any) -> str:
    """Probe vision through ``POST /chat/completions``."""
    payload: dict[str, Any] = {
        "model": backend.model,
        # DeepSeek defaults thinking mode to enabled; a tiny cap spends the
        # whole budget on reasoning and returns empty content.  Leave enough
        # room for reasoning models and explicitly disable thinking when the
        # provider supports that switch.
        "max_tokens": _VISION_PROBE_MAX_TOKENS,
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
    if _is_deepseek_backend(backend):
        payload["thinking"] = {"type": "disabled"}
    _apply_probe_sampling(backend, payload)
    data = await backend._post_json_async("/chat/completions", payload)
    return _vision_answer_verdict(_openai_answer_text(data))


async def _probe_openai_responses_protocol(backend: Any) -> str:
    """Probe vision through ``POST /responses`` for Responses-API providers."""
    payload: dict[str, Any] = {
        "model": backend.model,
        "max_output_tokens": _VISION_PROBE_MAX_TOKENS,
        "input": [
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": "Reply with only the number in the image."},
                    {
                        "type": "input_image",
                        "image_url": f"data:image/png;base64,{_vision_probe_png_b64()}",
                    },
                ],
            }
        ],
    }
    if _is_deepseek_backend(backend):
        payload["reasoning"] = {"effort": "none"}
    _apply_probe_sampling(backend, payload)
    data = await backend._post_json_async("/responses", payload)
    return _vision_answer_verdict(_openai_responses_answer_text(data))


async def _probe_openai_protocol(backend: Any) -> str:
    """Probe whether an OpenAI-protocol backend accepts and reads an image.

    Uses the provider's selected wire protocol (Chat Completions or
    Responses) so the probe exercises the same endpoint runtime will use.
    """
    protocol = str(getattr(backend, "protocol", "") or "").lower()
    try:
        if protocol == "openai-responses":
            return await _probe_openai_responses_protocol(backend)
        return await _probe_openai_chat_protocol(backend)
    except Exception as exc:
        return _probe_error_verdict(exc)
