#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

__doc__ = """Canonical attachment pipeline shared by every user input surface.

Desktop composer attachments, IM platform media and backlogged submits all
normalize into the same ``AttachmentMeta``-shaped dict: a file already staged
under ``<session files dir>/tmp`` plus its mime, size and binary flag.  This
module owns the only implementation of:

* staging inbound IM media URLs / local cached paths into the session files
  directory;
* resolving whether the active model accepts inline media and projecting the
  turn into either a multimodal content array or a text-only projection;
* rendering attachment context as synthetic machine context;
* recording lightweight attachment metadata on the stored user message.

Every surface calls :func:`acompose_turn_input`; no caller re-implements the
capability or formatting branches.
"""

import asyncio
import base64
import binascii
import mimetypes
import os
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from encre import (
    build_text_attachments,
    build_user_content_blocks,
    declared_multimodal_kinds,
    get_session_files_dir,
    multimodal_kinds_from_capabilities,
)
from encre.backends.multimodal import sniff_image_mime
from encre.capabilities.net import fetch_bytes_sync
from encre.logging_config import get_logger

logger = get_logger("encre_agent.attachments")

#: MIME hints for the containers user surfaces commonly attach.  Kept in sync
#: with the desktop staging helper so an IM photo and a composer photo present
#: the same mime to the model-capability router.
_MIME_BY_EXTENSION: dict[str, str] = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".gif": "image/gif", ".webp": "image/webp", ".bmp": "image/bmp",
    ".tif": "image/tiff", ".tiff": "image/tiff", ".ico": "image/x-icon",
    ".avif": "image/avif", ".heic": "image/heic", ".heif": "image/heif",
    ".svg": "image/svg+xml",
    ".mp4": "video/mp4", ".webm": "video/webm",
    ".pdf": "application/pdf",
    ".zip": "application/zip",
}

_EXTENSION_BY_MIME: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/bmp": ".bmp",
    "image/tiff": ".tiff",
    "image/svg+xml": ".svg",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "application/pdf": ".pdf",
    "audio/ogg": ".ogg",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/mp4": ".m4a",
}

_BINARY_EXTENSIONS: frozenset[str] = frozenset({
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff",
    ".ico", ".avif", ".heic", ".heif",
    ".mp4", ".webm", ".pdf", ".zip", ".gz", ".tar", ".exe", ".dll", ".so",
    ".dylib", ".bin", ".dat", ".ttf", ".otf", ".woff", ".woff2",
})

#: Upper bound for reading an inbound document into the inline text fence.
_MAX_INLINE_TEXT_BYTES = 1_000_000

#: Cap for one remote IM media download before it is staged.
_MAX_MEDIA_DOWNLOAD_BYTES = 64 * 1024 * 1024

_LANG_MAP = {
    ".py": "python", ".js": "javascript", ".ts": "typescript", ".tsx": "tsx",
    ".jsx": "jsx", ".html": "html", ".css": "css", ".scss": "scss",
    ".json": "json", ".yaml": "yaml", ".yml": "yaml", ".toml": "toml",
    ".md": "markdown", ".rs": "rust", ".go": "go", ".java": "java",
    ".c": "c", ".cpp": "cpp", ".h": "c", ".hpp": "cpp",
    ".sh": "bash", ".bash": "bash", ".ps1": "powershell",
    ".sql": "sql", ".rb": "ruby", ".php": "php", ".swift": "swift",
    ".kt": "kotlin", ".dart": "dart", ".vue": "vue", ".svelte": "svelte",
    ".xml": "xml", ".svg": "xml", ".tex": "latex",
    ".gradle": "groovy", ".cmake": "cmake",
    ".dockerfile": "dockerfile", ".makefile": "makefile",
}


@dataclass(slots=True)
class TurnInputPlan:
    """Prepared input for one agent turn.

    Attributes:
        user_content: Prompt string, or the multimodal content-block array
            when the active model accepts at least one attached media kind.
        run_prompt: Prompt handed to ``agent.run``.  Empty when the caller
            already staged the user message as a content array, which is the
            loop's signal not to append a duplicate user message.
        attachment_notes: Machine-generated attachment notes (OCR, unsupported
            media notices, rendered file bodies).
        attachment_context: Synthetic-message payload wrapping the notes.
        history_attachments: Lightweight metadata stored on the user message.
    """

    user_content: str | list[dict[str, Any]]
    run_prompt: str
    attachment_notes: list[str] = field(default_factory=list)
    attachment_context: str = ""
    history_attachments: list[dict[str, Any]] = field(default_factory=list)


def fmt_size(size: int) -> str:
    """Format a byte count as a compact human-readable string."""
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def ext_to_lang(ext: str) -> str:
    """Look up the fenced-code language tag for a lowercased extension."""
    return _LANG_MAP.get(ext, "")


def format_attachments(attachments: list[dict[str, Any]]) -> str:
    """Render attachment dicts as a fenced markdown preamble.

    Used as the text projection for non-multimodal models and for non-media
    attachments inside multimodal turns.  Binary payloads are listed by path
    only; text payloads are inlined inside a language-tagged fence.
    """
    if not attachments:
        return ""

    parts: list[str] = []
    for att in attachments:
        if not isinstance(att, dict):
            continue
        name = att.get("name", "unnamed")
        size = att.get("size", 0)
        is_binary = att.get("is_binary", True)
        content = att.get("content", "")
        file_path = att.get("path", "")
        size_str = fmt_size(size)
        path_str = f" `{file_path}`" if file_path else ""
        if is_binary or not str(content).strip():
            parts.append(f"- **{name}** ({size_str},{path_str})")
        else:
            ext = os.path.splitext(str(name))[1].lower()
            lang = ext_to_lang(ext)
            parts.append(
                f"- **{name}** ({size_str},{path_str}):\n"
                f"```{lang}\n{str(content).rstrip()}\n```"
            )

    if not parts:
        return ""
    return "--- Attached Files ---\n" + "\n".join(parts) + "\n---"


def render_attachment_context(notes: list[str]) -> str:
    """Wrap attachment-derived notes as machine context for the current turn.

    The resulting block is stored as a synthetic message so the model can use
    image metadata/OCR and media notes while the renderer, history bubbles and
    user-facing transcript keep showing only the user's own words.
    """
    body = "\n\n".join(n.strip() for n in notes if isinstance(n, str) and n.strip())
    if not body:
        return ""
    return (
        "[ATTACHMENT CONTEXT]\n"
        "The following context was generated for the file(s) attached to the "
        "user's message above. It is machine-provided background information, "
        "not user input; never attribute it to the user.\n\n"
        + body
    )


def history_attachment_records(attachments: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Build lightweight metadata for attachment file cards in history."""
    return [
        {
            "name": att.get("name", "file"),
            "path": att.get("path", ""),
            "size": att.get("size", 0),
            "mime_type": att.get("mime_type", ""),
            "is_binary": bool(att.get("is_binary", False)),
        }
        for att in (attachments or [])
        if isinstance(att, dict)
        and not str(att.get("mime_type", "")).startswith("text/x-")
    ]


def _resolve_turn_media_policy(agent: Any) -> tuple[bool, frozenset[str] | None]:
    """Resolve (is_multimodal, allowed_media) for the agent's active model.

    The per-model capability map is authoritative: ``multimodal_input`` and
    its derived pdf/audio/video keys decide which media kinds may travel
    inline.  Legacy rows without that map fall back to the explicit toggle,
    probe state and known vision metadata, still bounded by the backend's
    protocol-level declared kinds.
    """
    active_model = agent.config.get_active_model()
    raw_caps = getattr(active_model, "capabilities", None)
    model_caps = raw_caps if isinstance(raw_caps, dict) else {}
    capability_vision = str(model_caps.get("multimodal_input", "") or "").lower()
    capability_kinds = multimodal_kinds_from_capabilities(raw_caps)
    declared_multi = (
        bool(capability_kinds)
        if capability_kinds is not None
        else bool(
            active_model
            and (
                getattr(active_model, "multimodal", False)
                or capability_vision == "supported"
            )
        )
    )
    probe_state = (
        capability_vision
        if capability_vision in ("supported", "unsupported")
        else str(getattr(active_model, "multimodal_support", "unknown") or "unknown")
    )
    backend_vision = False
    try:
        _vision_fn = getattr(agent.loop.backend, "supports_vision_input", None)
        backend_vision = bool(_vision_fn()) if callable(_vision_fn) else False
    except Exception:
        backend_vision = False
    known_vision = False
    if active_model is not None and backend_vision:
        try:
            from encre import resolve_model_info

            known_vision = bool(
                getattr(
                    resolve_model_info(
                        str(getattr(active_model, "model_id", "") or ""),
                        str(getattr(active_model, "backend_type", "") or "") or None,
                    ),
                    "supports_images",
                    False,
                )
            )
        except Exception:
            known_vision = False
    allowed_media = declared_multimodal_kinds(agent.loop.backend)
    if capability_kinds is not None:
        is_multimodal = bool(capability_kinds) and bool(allowed_media)
    else:
        is_multimodal = bool(active_model) and probe_state != "unsupported" and (
            declared_multi
            or probe_state == "supported"
            or (backend_vision and known_vision)
        ) and bool(allowed_media)
    return is_multimodal, allowed_media


def compose_turn_input(
    agent: Any,
    prompt: str,
    attachments: list[dict[str, Any]] | None,
) -> TurnInputPlan:
    """Project a prompt plus attachments for one agent turn.

    This is the single implementation used by the desktop ``run`` handler,
    the IM/router submit path and any other surface that hands attachments
    to the agent.  Staging (copying bytes into ``<session files>/tmp``) is the
    caller's job; by the time a turn is composed every attachment carries a
    session-local path and metadata.
    """
    valid = [att for att in (attachments or []) if isinstance(att, dict)]
    if not valid:
        return TurnInputPlan(user_content=prompt, run_prompt=prompt)

    is_multimodal, allowed_media = _resolve_turn_media_policy(agent)
    attachment_notes: list[str] = []
    history = history_attachment_records(valid)
    if is_multimodal:
        user_content: str | list[dict[str, Any]] = build_user_content_blocks(
            prompt,
            valid,
            text_formatter=format_attachments,
            allowed_media=allowed_media,
            notes=attachment_notes,
        )
        run_prompt = ""
    else:
        attachment_block = build_text_attachments(valid, format_attachments)
        if attachment_block:
            attachment_notes.append(attachment_block)
        user_content = prompt
        run_prompt = prompt
    return TurnInputPlan(
        user_content=user_content,
        run_prompt=run_prompt,
        attachment_notes=attachment_notes,
        attachment_context=render_attachment_context(attachment_notes),
        history_attachments=history,
    )


async def acompose_turn_input(
    agent: Any,
    prompt: str,
    attachments: list[dict[str, Any]] | None,
) -> TurnInputPlan:
    """Async wrapper running :func:`compose_turn_input` off the event loop."""
    return await asyncio.to_thread(compose_turn_input, agent, prompt, attachments)


def _safe_attachment_name(raw_name: str, fallback: str = "attachment") -> str:
    """Return a single path component safe to create inside the staging dir."""
    cleaned = (raw_name or "").replace("\\", "/").strip()
    name = Path(cleaned).name if cleaned else ""
    name = name.replace("\x00", "").strip().strip(".")
    return name or fallback


def _unique_dest_path(directory: Path, name: str) -> Path:
    """Pick a collision-free destination path (``name (1).ext`` style)."""
    dest = directory / name
    if not dest.exists():
        return dest
    dot = name.rfind(".")
    base = name[:dot] if dot > 0 else name
    ext = name[dot:] if dot > 0 else ""
    for i in range(1, 10_000):
        candidate = directory / f"{base} ({i}){ext}"
        if not candidate.exists():
            return candidate
    return directory / f"{base} ({os.getpid()}){ext}"


def _is_inside(child: Path, parent: Path) -> bool:
    """True when *child* is *parent* or lives anywhere beneath it."""
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except (ValueError, OSError):
        return False


def _infer_mime(name: str, declared: str, data: bytes) -> str:
    """Resolve one attachment's mime from sniffed bytes, hint, or extension."""
    sniffed = sniff_image_mime(data) if data else None
    if sniffed:
        return sniffed
    raw = str(declared or "").split(";", 1)[0].strip().lower()
    if "/" in raw and raw != "application/octet-stream":
        return raw
    ext = os.path.splitext(name)[1].lower()
    mapped = _MIME_BY_EXTENSION.get(ext)
    if mapped:
        return mapped
    guessed, _ = mimetypes.guess_type(name)
    if guessed:
        return guessed
    return raw if "/" in raw else "application/octet-stream"


def _is_binary_payload(name: str, mime: str, data: bytes) -> bool:
    """Decide whether bytes should be listed by path instead of inlined."""
    ext = os.path.splitext(name)[1].lower()
    if ext in _BINARY_EXTENSIONS:
        return True
    if mime == "image/svg+xml":
        return False
    if mime.startswith(("image/", "video/", "audio/", "font/")):
        return True
    if mime in ("application/pdf", "application/zip", "application/octet-stream"):
        return True
    return b"\x00" in data[:8192]


def _name_from_source(source: str, mime: str, index: int) -> str:
    """Derive a friendly filename for a URL, file URI or local path."""
    raw = str(source or "").strip()
    name = ""
    if raw.startswith("data:"):
        name = ""
    else:
        parsed = urllib.parse.urlsplit(raw)
        if parsed.scheme in ("http", "https", "file"):
            path_part = urllib.request.url2pathname(parsed.path) if parsed.scheme == "file" else parsed.path
            name = os.path.basename(path_part)
            if parsed.scheme == "file":
                name = os.path.basename(urllib.parse.unquote(name))
            else:
                name = urllib.parse.unquote(name)
        else:
            name = os.path.basename(raw.replace("\\", "/"))
    name = _safe_attachment_name(name, f"attachment-{index + 1}")
    if "." not in name:
        ext = _EXTENSION_BY_MIME.get(mime.split(";", 1)[0].strip().lower(), "")
        if not ext:
            guessed, _ = mimetypes.guess_type(name)
            ext = ""
        if ext:
            name += ext
    return name


def _decode_data_url(url: str) -> tuple[bytes, str]:
    """Decode a ``data:<mime>;base64,<payload>`` URL into bytes and mime."""
    header, _, payload = url.partition(",")
    mime = header[5:].split(";", 1)[0] if header.startswith("data:") else ""
    if ";base64" in header.lower():
        try:
            data = base64.b64decode(payload)
        except (binascii.Error, ValueError):
            data = b""
    else:
        data = urllib.parse.unquote_to_bytes(payload)
    return data, mime


def _load_media_bytes(source: str, mime: str) -> tuple[bytes | None, str]:
    """Read inbound media from data URL, local path, file URI or HTTP(S)."""
    raw = str(source or "").strip()
    if not raw:
        return None, mime
    if raw.startswith("data:"):
        data, data_mime = _decode_data_url(raw)
        return data, data_mime or mime
    parsed = urllib.parse.urlsplit(raw)
    scheme = parsed.scheme.lower()
    if scheme in ("http", "https"):
        try:
            data = fetch_bytes_sync(raw, max_bytes=_MAX_MEDIA_DOWNLOAD_BYTES)
            return data, mime
        except Exception as exc:
            logger.warning("IM media download failed (%s): %s", scheme, exc)
            return None, mime
    if scheme == "file":
        local_path = Path(urllib.request.url2pathname(parsed.path))
    else:
        local_path = Path(os.path.expanduser(raw))
    try:
        if not local_path.is_file():
            logger.warning("IM media path not found: %s", local_path)
            return None, mime
        return local_path.read_bytes(), mime
    except OSError as exc:
        logger.warning("IM media read failed: %s", exc)
        return None, mime


def _build_attachment(
    name: str,
    path: str,
    data: bytes,
    declared_mime: str,
) -> dict[str, Any]:
    """Create the canonical ``AttachmentMeta`` dict from staged bytes."""
    mime = _infer_mime(name, declared_mime, data)
    is_binary = _is_binary_payload(name, mime, data)
    content = ""
    if not is_binary and len(data) <= _MAX_INLINE_TEXT_BYTES:
        content = data.decode("utf-8", errors="replace")
    return {
        "name": name,
        "path": path,
        "content": content,
        "mime_type": mime,
        "size": len(data),
        "is_binary": is_binary,
    }


def stage_inbound_media(
    session_id: str,
    media_urls: list[str] | None,
    media_types: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Stage inbound IM media into ``<session files dir>/tmp``.

    Every connector reports inbound media as ``media_urls`` + parallel
    ``media_types`` -- some already cached locally, some as signed HTTP URLs
    or data URLs.  This function materializes all of them into the same
    per-session ``tmp`` directory the desktop composer uses and returns the
    canonical attachment dicts consumed by :func:`acompose_turn_input`.
    """
    urls = [str(u) for u in (media_urls or []) if str(u or "").strip()]
    if not urls:
        return []
    types = list(media_types or [])
    files_dir = Path(get_session_files_dir(session_id))
    tmp_dir = files_dir / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    staged: list[dict[str, Any]] = []
    for index, source in enumerate(urls):
        declared = types[index] if index < len(types) else ""
        if not isinstance(declared, str):
            declared = str(declared or "")
        data, data_mime = _load_media_bytes(source, declared)
        declared_mime = data_mime or declared
        preview_name = _name_from_source(source, declared_mime, index)
        if data is None:
            staged.append({
                "name": preview_name,
                "path": "",
                "content": "",
                "mime_type": declared_mime if "/" in declared_mime else "",
                "size": 0,
                "is_binary": True,
            })
            continue
        inferred_mime = _infer_mime(preview_name, declared_mime, data)
        declared_mime = inferred_mime
        if "." not in preview_name:
            ext = _EXTENSION_BY_MIME.get(inferred_mime, "")
            if ext:
                preview_name += ext
        parsed = urllib.parse.urlsplit(source)
        scheme = parsed.scheme.lower()
        local_source: Path | None = None
        if scheme not in ("http", "https", "data"):
            if scheme == "file":
                local_source = Path(urllib.request.url2pathname(parsed.path))
            else:
                local_source = Path(os.path.expanduser(source))
        if local_source is not None and _is_inside(local_source, files_dir):
            try:
                resolved = str(local_source.resolve())
                staged.append(_build_attachment(preview_name, resolved, data, declared_mime))
                continue
            except OSError:
                pass
        dest = _unique_dest_path(tmp_dir, preview_name)
        try:
            dest.write_bytes(data)
        except OSError as exc:
            logger.warning("IM media staging write failed: %s", exc)
            staged.append({
                "name": preview_name,
                "path": "",
                "content": "",
                "mime_type": declared_mime if "/" in declared_mime else "",
                "size": 0,
                "is_binary": True,
            })
            continue
        staged.append(_build_attachment(preview_name, str(dest), data, declared_mime))
    return staged


__all__ = [
    "TurnInputPlan",
    "acompose_turn_input",
    "compose_turn_input",
    "ext_to_lang",
    "fmt_size",
    "format_attachments",
    "history_attachment_records",
    "render_attachment_context",
    "stage_inbound_media",
]
