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

"""Image generation, editing, and variation tools for the Encre tool system.

Each tool is a thin adapter over the active backend's media methods and
checks the backend's declared capability before invoking it.  Source
images may be passed as a local path, an ``http(s)`` URL, a data URI or
raw base64; the adapter resolves all forms to base64 before calling the
backend.
"""

import base64
import json
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from encre.pluginapi.fs import is_file, read_bytes
from encre.pluginapi.tools import build_tool
from encre.pluginapi.web import fetch_bytes


def _get_backend() -> Any:
    """Return the active backend from the running agent loop."""
    from encre.pluginapi.runtime import resolve_loop

    loop = resolve_loop()
    return getattr(loop, "backend", None) if loop is not None else None


_SUPPORT_CHECKERS = {
    "image_generation": lambda b: getattr(b, "supports_image_generation", None),
    "image_edit": lambda b: getattr(b, "supports_image_edit", None),
    "image_variation": lambda b: getattr(b, "supports_image_variation", None),
}


def _supports(backend: Any, flag: str) -> bool:
    resolve = _SUPPORT_CHECKERS.get(flag)
    checker = resolve(backend) if resolve is not None else None
    if callable(checker):
        try:
            return bool(checker())
        except Exception:
            return False
    return False


def _serialize(result: Any) -> str:
    if is_dataclass(result):
        return json.dumps(asdict(result), indent=2, ensure_ascii=False, default=str)
    if hasattr(result, "to_dict"):
        return json.dumps(result.to_dict(), indent=2, ensure_ascii=False, default=str)
    if isinstance(result, str):
        return result
    return json.dumps(result, indent=2, ensure_ascii=False, default=str)


async def _read_image_b64(image: str) -> str:
    """Resolve a path / URL / data URI / raw base64 string to base64."""
    value = (image or "").strip()
    if not value:
        raise ValueError("image is required")
    if value.startswith("data:"):
        header, _, payload = value.partition(",")
        if ";base64" not in header:
            raise ValueError("data URI must be base64 encoded")
        return payload.strip()
    if value.startswith(("http://", "https://")):
        return base64.b64encode(await fetch_bytes(value, timeout=30)).decode("ascii")
    path = Path(value)
    if is_file(path):
        return base64.b64encode(read_bytes(path)).decode("ascii")
    return value


async def _generate_image_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "image_generation"):
        return "Error: The active backend does not support image generation."
    try:
        result = await backend.generate_image(
            prompt=str(kwargs.get("prompt", "")),
            model=kwargs.get("model") or None,
            n=int(kwargs.get("n", 1)),
            size=str(kwargs.get("size", "1024x1024")),
            quality=str(kwargs.get("quality", "standard")),
            response_format=str(kwargs.get("response_format", "b64_json")),
            style=kwargs.get("style") or None,
            user=kwargs.get("user") or None,
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error generating image: {exc}"


async def _edit_image_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "image_edit"):
        return "Error: The active backend does not support image editing."
    try:
        image_b64 = await _read_image_b64(str(kwargs.get("image", "")))
        mask_raw = kwargs.get("mask")
        mask_b64 = await _read_image_b64(str(mask_raw)) if mask_raw else None
        result = await backend.edit_image(
            prompt=str(kwargs.get("prompt", "")),
            image_b64=image_b64,
            mask_b64=mask_b64,
            model=kwargs.get("model") or None,
            n=int(kwargs.get("n", 1)),
            size=str(kwargs.get("size", "1024x1024")),
            response_format=str(kwargs.get("response_format", "b64_json")),
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error editing image: {exc}"


async def _image_variation_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "image_variation"):
        return "Error: The active backend does not support image variations."
    try:
        image_b64 = await _read_image_b64(str(kwargs.get("image", "")))
        result = await backend.create_image_variation(
            image_b64=image_b64,
            model=kwargs.get("model") or None,
            n=int(kwargs.get("n", 1)),
            size=str(kwargs.get("size", "1024x1024")),
            response_format=str(kwargs.get("response_format", "b64_json")),
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error creating image variation: {exc}"


_MODEL_PROP = {
    "type": "string",
    "description": "Optional image model id (for example gpt-image-1 or dall-e-3 on OpenAI, gemini image model on Google). Omit to use the active model when it is an image model.",
}

generate_image_tool = build_tool(
    name="generate_image",
    description=(
        "Generate one or more images from a text prompt using the active backend's "
        "image-generation API. The backend must declare image generation support "
        "(OpenAI native, Google Gemini image models)."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "Image prompt."},
            "model": _MODEL_PROP,
            "n": {"type": "integer", "description": "Number of images.", "default": 1},
            "size": {"type": "string", "description": "Dimensions 'WxH' or '16:9' on Google.", "default": "1024x1024"},
            "quality": {"type": "string", "description": "Quality hint (standard/hd/high/medium/low).", "default": "standard"},
            "response_format": {"type": "string", "enum": ["b64_json", "url"], "default": "b64_json"},
            "style": {"type": "string", "description": "Optional style hint (vivid/natural)."},
            "user": {"type": "string", "description": "Optional end-user identifier."},
        },
        "required": ["prompt"],
    },
    execute=_generate_image_execute,
    intents=["general", "creative"],
    category="media",
    semantic_type="media",
    is_destructive=False,
    is_concurrency_safe=True,
)

edit_image_tool = build_tool(
    name="edit_image",
    description=(
        "Edit an existing image with a text prompt, optionally constrained by a mask. "
        "The image and mask accept a local path, URL, data URI or raw base64."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "image": {"type": "string", "description": "Source image path, URL, data URI or base64."},
            "prompt": {"type": "string", "description": "Description of the edit."},
            "mask": {"type": "string", "description": "Optional mask path, URL, data URI or base64; transparent pixels are editable."},
            "model": _MODEL_PROP,
            "n": {"type": "integer", "default": 1},
            "size": {"type": "string", "default": "1024x1024"},
            "response_format": {"type": "string", "enum": ["b64_json", "url"], "default": "b64_json"},
        },
        "required": ["image", "prompt"],
    },
    execute=_edit_image_execute,
    intents=["general", "creative"],
    category="media",
    semantic_type="media",
    is_destructive=False,
    is_concurrency_safe=True,
)

image_variation_tool = build_tool(
    name="image_variation",
    description=(
        "Generate alternative variations of a source image. Supported by backends "
        "that expose an image variations endpoint (for example OpenAI)."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "image": {"type": "string", "description": "Source image path, URL, data URI or base64."},
            "model": _MODEL_PROP,
            "n": {"type": "integer", "default": 1},
            "size": {"type": "string", "default": "1024x1024"},
            "response_format": {"type": "string", "enum": ["b64_json", "url"], "default": "b64_json"},
        },
        "required": ["image"],
    },
    execute=_image_variation_execute,
    intents=["general", "creative"],
    category="media",
    semantic_type="media",
    is_destructive=False,
    is_concurrency_safe=True,
)

__all__ = ["generate_image_tool", "edit_image_tool", "image_variation_tool"]
