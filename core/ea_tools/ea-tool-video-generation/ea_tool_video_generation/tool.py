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

"""Video generation tools backed by the active provider backend.

Replaces the old skill-only shell script that called vendor APIs with
hard-coded environment keys.  ``generate_video`` starts a job through the
backend (OpenAI Videos API or Google Gemini Omni Interactions API) and
``retrieve_video`` polls the job and optionally downloads/saves the finished
video.
"""

import base64
import json
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from encre.pluginapi.tools import build_tool
from encre.pluginapi.web import fetch_bytes


def _get_backend() -> Any:
    from encre.pluginapi.runtime import resolve_loop

    loop = resolve_loop()
    return getattr(loop, "backend", None) if loop is not None else None


_SUPPORT_CHECKERS = {
    "video_generation": lambda b: getattr(b, "supports_video_generation", None),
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


async def _read_image_b64(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        raise ValueError("image is empty")
    if raw.startswith("data:"):
        return raw.partition(",")[2].strip()
    if raw.startswith(("http://", "https://")):
        return base64.b64encode(await fetch_bytes(raw, timeout=60)).decode("ascii")
    path = Path(raw)
    if path.is_file():
        return base64.b64encode(path.read_bytes()).decode("ascii")
    return raw


async def _generate_video_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "video_generation"):
        return "Error: The active backend does not support video generation."
    try:
        image_raw = kwargs.get("image")
        image_b64 = await _read_image_b64(str(image_raw)) if image_raw else None
        result = await backend.generate_video(
            prompt=str(kwargs.get("prompt", "")),
            model=kwargs.get("model") or None,
            image_b64=image_b64,
            size=kwargs.get("size") or None,
            seconds=int(kwargs["seconds"]) if kwargs.get("seconds") is not None else None,
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error generating video: {exc}"


async def _retrieve_video_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "video_generation"):
        return "Error: The active backend does not support video generation."
    try:
        result = await backend.retrieve_video(
            video_id=str(kwargs.get("video_id", "")),
            model=kwargs.get("model") or None,
            download=bool(kwargs.get("download", True)),
        )
        save_path = kwargs.get("save_path")
        saved: list[str] = []
        if save_path and result.data:
            target = Path(str(save_path)).expanduser()
            for idx, item in enumerate(result.data):
                if not item.b64_data:
                    continue
                path = target
                if len(result.data) > 1 or target.is_dir():
                    path = target / f"video_{idx + 1}.mp4"
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(base64.b64decode(item.b64_data))
                saved.append(str(path))
                item.b64_data = ""
        payload: dict[str, Any] = asdict(result)
        if saved:
            payload["saved_to"] = saved
        return json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    except Exception as exc:
        return f"Error retrieving video: {exc}"


generate_video_tool = build_tool(
    name="generate_video",
    description=(
        "Start a video generation job from a prompt (and optional first-frame image). "
        "Returns a job/operation id; call retrieve_video to poll status and get the "
        "finished video. Supported by OpenAI Videos and Google Gemini Omni backends."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "Text description of the video."},
            "model": {"type": "string", "description": "Video model id (e.g. sora-2 or gemini-omni-1.1-flash)."},
            "image": {"type": "string", "description": "Optional first-frame image: local path, URL, data URI or base64."},
            "size": {"type": "string", "description": "Output size 'WxH' or aspect ratio '16:9' / '9:16'."},
            "seconds": {"type": "integer", "description": "Clip duration in seconds."},
        },
        "required": ["prompt"],
    },
    execute=_generate_video_execute,
    intents=["general", "creative"],
    category="media",
    semantic_type="media",
    is_concurrency_safe=True,
)

retrieve_video_tool = build_tool(
    name="retrieve_video",
    description=(
        "Poll a video generation job/operation and, when completed, return the video "
        "(downloaded as base64 by default or saved to save_path)."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "video_id": {"type": "string", "description": "Job or operation id returned by generate_video."},
            "model": {"type": "string", "description": "Optional video model id for providers that require it."},
            "download": {"type": "boolean", "default": True, "description": "Download finished video bytes."},
            "save_path": {"type": "string", "description": "Optional local file/directory path to save the completed video."},
        },
        "required": ["video_id"],
    },
    execute=_retrieve_video_execute,
    intents=["general", "creative"],
    category="media",
    semantic_type="media",
    is_concurrency_safe=True,
)

__all__ = ["generate_video_tool", "retrieve_video_tool"]