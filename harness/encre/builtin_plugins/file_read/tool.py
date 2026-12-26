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

"""EA File Read Tool - mandatory builtin package."""

import base64
import os
from typing import Any

from encre.pluginapi.fs import read_bytes
from encre.pluginapi.media import image_mime_for_path
from encre.pluginapi.native_glob import read_file as _native_read
from encre.pluginapi.tools import build_tool, guard_tool_path
from encre.pluginapi.ui import ui_dict


def _is_pdf(path: str) -> bool:
    if os.path.splitext(path)[1].lower() == ".pdf":
        return True
    try:
        return read_bytes(path)[:5] == b"%PDF-"
    except OSError:
        return False


def _read_pdf_text(path: str, max_pages: int | None) -> str:
    try:
        import pypdf
    except ImportError:
        try:
            import PyPDF2 as pypdf
        except ImportError as exc:
            raise RuntimeError("PDF reading requires 'pypdf' or 'PyPDF2'. pip install pypdf") from exc
    reader = pypdf.PdfReader(path)
    out: list[str] = []
    total = len(reader.pages)
    limit = total if not max_pages else min(total, max_pages)
    for i in range(limit):
        try:
            txt = reader.pages[i].extract_text() or ""
        except Exception:
            txt = ""
        out.append(f"--- page {i + 1} ---\n{txt}")
    if limit < total:
        out.append(f"\n... ({total - limit} more page(s) not shown)")
    return "\n\n".join(out)


async def _file_read_execute(**kwargs: Any) -> str:
    file_path = kwargs.get("file_path", "")
    if not file_path:
        return "Error: file_path is required"
    guard = guard_tool_path(file_path, tool="file_read", for_write=False)
    if not guard.allowed:
        return f"Error: {guard.reason}"
    file_path = guard.resolved
    if not os.path.exists(file_path):
        return f"Error: File not found: {file_path}"
    if os.path.isdir(file_path):
        return f"Error: Path is a directory, not a file: {file_path}"

    mime = image_mime_for_path(file_path)
    if mime is not None:
        try:
            data = read_bytes(file_path)
        except PermissionError:
            return f"Error: Permission denied: {file_path}"
        except Exception as e:
            return f"Error reading image: {e}"
        import json

        # Project the image into the model context as a real image block when
        # the runtime exposes a tool-call slot; text-only models get a
        # description through the adaptive layer instead of a useless base64
        # dump.  The legacy envelope stays as a fallback (no slot, or an
        # image the normalizer rejects).
        try:
            from encre.pluginapi.media import normalize_image_payload
            from encre.pluginapi.runtime import (
                get_current_tool_call_id,
                get_session_id,
                set_pending_tool_images,
            )

            normalized = normalize_image_payload(data, mime)
            session_id = get_session_id()
            tool_call_id = get_current_tool_call_id()
            if normalized is not None and session_id and tool_call_id:
                media_type, blob = normalized
                set_pending_tool_images(
                    session_id,
                    tool_call_id,
                    [
                        {
                            "media_type": media_type,
                            "data": base64.b64encode(blob).decode("ascii"),
                        }
                    ],
                )
                return json.dumps(
                    {
                        "type": "image",
                        "path": file_path,
                        "mime": media_type,
                        "size_bytes": len(blob),
                        "note": "Attached as a visual input for this turn.",
                    },
                    ensure_ascii=False,
                )
        except Exception:
            return json.dumps({"type": "image", "path": file_path, "mime": mime,
            "size_bytes": len(data), "base64": base64.b64encode(data).decode("ascii")},
            ensure_ascii=False)
        return json.dumps({"type": "image", "path": file_path, "mime": mime,
                           "size_bytes": len(data), "base64": base64.b64encode(data).decode("ascii")},
                          ensure_ascii=False)

    if _is_pdf(file_path):
        try:
            text = _read_pdf_text(file_path, kwargs.get("max_pages"))
        except RuntimeError as exc:
            return f"Error: {exc}"
        except Exception as exc:
            return f"Error reading PDF: {exc}"
        return text

    limit = int(kwargs.get("limit", 0) or 0)
    offset = int(kwargs.get("offset", 1) or 1)
    try:
        content = _native_read(file_path, offset, limit)
    except FileNotFoundError:
        return f"Error: File not found: {file_path}"
    except PermissionError:
        return f"Error: Permission denied: {file_path}"
    except UnicodeDecodeError:
        size = os.path.getsize(file_path) if os.path.exists(file_path) else -1
        return f"Error: binary file ({size} bytes). Only images and PDFs have a text projection."
    except Exception as e:
        return f"Error reading file: {e}"
    if not content:
        return f"(empty file, {os.path.getsize(file_path)} bytes)"
    return content


file_read_tool = build_tool(
    name="file_read",
    description=(
        "Read a file from the local filesystem. Text files return numbered lines; "
        "images are attached as visual input for vision models (base64 envelope otherwise); "
        "PDFs return extracted text. "
        "Use instead of cat/head/tail in bash. Supports offset/limit pagination "
        "and max_pages for PDF caps."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "file_path": {"type": "string", "description": "Path to the file to read (required)."},
            "limit": {"type": "integer", "description": "Max lines to read (optional). Omit for full file."},
            "offset": {"type": "integer", "description": "1-indexed line to start from (optional, default 1)."},
            "max_pages": {"type": "integer", "description": "PDF page cap (optional)."},
        },
        "required": ["file_path"],
    },
    execute=_file_read_execute,
    ui=ui_dict(icon="eye", label="Read File", card="item", result="file").as_dict(),
    intents=["general", "coding", "data"],
    category="filesystem",
    triggers=["read file", "cat", "view file", "open file"],
    semantic_type="read", cost_level="low", retryability="auto",
    is_concurrency_safe=lambda _: True, is_readonly=lambda _: True,
)
