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

"""Module: builtin/image.py

Image implementation for the Encre tool system.
"""
import io
import json
import os
from typing import Any

from encre.pluginapi.fs import file_size, is_file, read_bytes, write_bytes
from encre.pluginapi.tools import build_tool


async def _image_execute(**kwargs: Any) -> str:
    """Image execute.

    Args:
        kwargs: Description of the kwargs parameter.
    """
    action = kwargs.get("action", "info")
    file_path = kwargs.get("file_path", "")
    options = kwargs.get("options", {}) or {}

    if not is_file(file_path):
        return f"Error: File not found: {file_path}"

    try:
        from PIL import ExifTags, Image

        with Image.open(io.BytesIO(read_bytes(file_path))) as img:
            if action == "info":
                info = {
                    "file": file_path,
                    "format": img.format,
                    "mode": img.mode,
                    "size": {"width": img.width, "height": img.height},
                    "file_size_bytes": file_size(file_path),
                }
                exif_data = img.getexif()
                if exif_data:
                    exif = {}
                    for tag_id, value in exif_data.items():
                        tag_name = ExifTags.TAGS.get(tag_id, str(tag_id))
                        exif[tag_name] = str(value)
                    info["exif"] = exif
                return json.dumps(info, indent=2, default=str)

            elif action == "ocr":
                import pytesseract

                text = pytesseract.image_to_string(img)
                return text if text.strip() else "(no text detected)"

            elif action == "convert":
                target_format = options.get("format", "PNG")
                output_path = options.get("output", "")
                if not output_path:
                    base = os.path.splitext(file_path)[0]
                    ext = target_format.lower()
                    output_path = f"{base}_converted.{ext}"
                converted = img.convert("RGB")
                buf = io.BytesIO()
                converted.save(buf, format=target_format)
                write_bytes(output_path, buf.getvalue())
                return f"Converted {file_path} to {output_path} (format: {target_format})"

            else:
                return f"Error: unknown action {action!r}; supported: info, ocr, convert"

    except Exception as e:
        return f"Error processing image: {e}"


image_tool = build_tool(
    name="image",
    description=(
        "Inspect, OCR, or convert image files using Pillow (and pytesseract for OCR). "
        "Use this for `info` (format/dimensions/EXIF as JSON), `ocr` (extract printed "
        "text from an image), or `convert` (re-encode to a different format). "
        "Do NOT use this to generate images from prompts (use generate_image), edit "
        "pixels/apply filters, or handle PDF pages (use pdf). "
        "Tips: for `convert`, set `options.format` (e.g. 'PNG', 'JPEG') and optionally "
        "`options.output` for a custom output path. "
        "Pitfalls: OCR requires the bundled pytesseract package plus a system-installed "
        "Tesseract binary; otherwise it returns an install hint."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["info", "ocr", "convert"],
                "description": "Image operation: info (format/size/EXIF JSON), ocr (text extraction via pytesseract), or convert (re-encode the image).",
            },
            "file_path": {
                "type": "string",
                "description": "Path to the source image file (e.g. PNG, JPEG, WEBP).",
            },
            "options": {
                "type": "object",
                "description": "Options for the convert action. Keys: 'format' (target format string, e.g. 'PNG'; defaults to 'PNG'), 'output' (output path; defaults to '<base>_converted.<ext>').",
            },
        },
        "required": ["action", "file_path"],
    },
    execute=_image_execute,
    intents=["data", "research"],
    category="media",
    semantic_type="media",
    is_destructive=lambda args: args.get("action", "") == "convert",
    is_concurrency_safe=lambda _: True,
)
