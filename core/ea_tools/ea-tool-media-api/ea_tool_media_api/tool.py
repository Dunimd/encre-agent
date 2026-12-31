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

"""Media API tools: audio transcription/translation/speech, embeddings,
moderation and rerank.

Every adapter checks the backend's declared capability before calling the
matching backend method, and resolves local files / URLs / data URIs /
base64 into the base64 payload the backend contract expects.
"""

import base64
import json
import mimetypes
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from encre.pluginapi.tools import build_tool
from encre.pluginapi.web import request as http_request


def _get_backend() -> Any:
    from encre.pluginapi.runtime import resolve_loop

    loop = resolve_loop()
    return getattr(loop, "backend", None) if loop is not None else None


_SUPPORT_CHECKERS = {
    "audio_transcription": lambda b: getattr(b, "supports_audio_transcription", None),
    "audio_translation": lambda b: getattr(b, "supports_audio_translation", None),
    "text_to_speech": lambda b: getattr(b, "supports_text_to_speech", None),
    "embeddings": lambda b: getattr(b, "supports_embeddings", None),
    "moderation": lambda b: getattr(b, "supports_moderation", None),
    "rerank": lambda b: getattr(b, "supports_rerank", None),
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


def _header_content_type(headers: dict[str, str], fallback: str) -> str:
    for key, value in headers.items():
        if key.lower() == "content-type" and value:
            return value.split(";", 1)[0].strip() or fallback
    return fallback


async def _resolve_media(value: str) -> tuple[str, str, str]:
    """Resolve path / URL / data URI / raw base64 to ``(b64, filename, mime)``."""
    raw = (value or "").strip()
    if not raw:
        raise ValueError("file is required")
    if raw.startswith("data:"):
        header, _, payload = raw.partition(",")
        mime = header[5:].split(";", 1)[0] or "application/octet-stream"
        return payload.strip(), "audio", mime
    if raw.startswith(("http://", "https://")):
        response = await http_request("GET", raw, timeout=60)
        filename = raw.rsplit("/", 1)[-1] or "audio"
        guess = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        mime = _header_content_type(response.headers, guess)
        return base64.b64encode(response.body).decode("ascii"), filename, mime
    path = Path(raw)
    if path.is_file():
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return base64.b64encode(path.read_bytes()).decode("ascii"), path.name, mime
    return raw, "audio", "application/octet-stream"


def _string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("["):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, list):
                    return [str(item) for item in parsed]
            except json.JSONDecodeError:
                pass
        return [text] if text else []
    if isinstance(value, list):
        return [str(item) for item in value]
    return []


async def _transcribe_audio_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "audio_transcription"):
        return "Error: The active backend does not support audio transcription."
    try:
        audio_b64, filename, mime = await _resolve_media(str(kwargs.get("file", "")))
        result = await backend.transcribe_audio(
            audio_b64=audio_b64,
            filename=filename,
            mime_type=mime,
            model=kwargs.get("model") or None,
            language=kwargs.get("language") or None,
            response_format=str(kwargs.get("response_format", "json")),
            temperature=float(kwargs.get("temperature", 0.0)),
            prompt=kwargs.get("prompt") or None,
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error transcribing audio: {exc}"


async def _translate_audio_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "audio_translation"):
        return "Error: The active backend does not support audio translation."
    try:
        audio_b64, _filename, mime = await _resolve_media(str(kwargs.get("file", "")))
        extra: dict[str, Any] = {"mime_type": mime}
        to_language = kwargs.get("to_language")
        if to_language:
            extra["to_language"] = str(to_language)
        result = await backend.translate_audio(
            audio_b64=audio_b64,
            model=kwargs.get("model") or None,
            response_format=str(kwargs.get("response_format", "json")),
            temperature=float(kwargs.get("temperature", 0.0)),
            prompt=kwargs.get("prompt") or None,
            extra_params=extra,
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error translating audio: {exc}"


async def _create_speech_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "text_to_speech"):
        return "Error: The active backend does not support text-to-speech."
    try:
        result = await backend.create_speech(
            input=str(kwargs.get("input", "")),
            model=kwargs.get("model") or None,
            voice=str(kwargs.get("voice") or ""),
            response_format=str(kwargs.get("response_format", "mp3")),
            speed=float(kwargs.get("speed", 1.0)),
            instructions=kwargs.get("instructions") or None,
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error creating speech: {exc}"


async def _create_embeddings_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "embeddings"):
        return "Error: The active backend does not support embeddings."
    try:
        texts = _string_list(kwargs.get("input", ""))
        result = await backend.create_embeddings(
            input=texts if len(texts) != 1 else texts[0],
            model=kwargs.get("model") or None,
            dimensions=kwargs.get("dimensions"),
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error creating embeddings: {exc}"


async def _create_moderation_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "moderation"):
        return "Error: The active backend does not support moderation."
    try:
        result = await backend.create_moderation(
            input=kwargs.get("input", ""),
            model=kwargs.get("model") or None,
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error creating moderation: {exc}"


async def _rerank_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "rerank"):
        return "Error: The active backend does not support reranking."
    try:
        documents = _string_list(kwargs.get("documents", []))
        result = await backend.rerank(
            query=str(kwargs.get("query", "")),
            documents=documents,
            model=kwargs.get("model") or None,
            top_n=kwargs.get("top_n"),
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error reranking documents: {exc}"


transcribe_audio_tool = build_tool(
    name="transcribe_audio",
    description=(
        "Transcribe speech to text in the source language via the active backend's "
        "audio transcription endpoint (OpenAI Whisper-compatible, Ollama)."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "file": {"type": "string", "description": "Local audio path, URL, data URI or base64."},
            "language": {"type": "string", "description": "Optional ISO language hint."},
            "model": {"type": "string", "description": "Optional transcription model id (e.g. whisper-1 or gpt-4o-transcribe)."},
            "response_format": {"type": "string", "enum": ["json", "text", "srt", "vtt"], "default": "json"},
            "temperature": {"type": "number", "default": 0.0},
            "prompt": {"type": "string", "description": "Optional context prompt."},
        },
        "required": ["file"],
    },
    execute=_transcribe_audio_execute,
    intents=["general", "data"],
    category="media",
    semantic_type="media",
    is_concurrency_safe=True,
)

translate_audio_tool = build_tool(
    name="translate_audio",
    description=(
        "Translate non-English speech in an audio file into English text via the "
        "active backend's audio translation endpoint."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "file": {"type": "string", "description": "Local audio path, URL, data URI or base64."},
            "model": {"type": "string", "description": "Optional translation model id."},
            "to_language": {"type": "string", "description": "Optional target ISO 639-1 language (Ollama extension only)."},
            "response_format": {"type": "string", "enum": ["json", "text", "srt", "vtt"], "default": "json"},
            "temperature": {"type": "number", "default": 0.0},
            "prompt": {"type": "string", "description": "Optional context prompt."},
        },
        "required": ["file"],
    },
    execute=_translate_audio_execute,
    intents=["general", "data"],
    category="media",
    semantic_type="media",
    is_concurrency_safe=True,
)

create_speech_tool = build_tool(
    name="create_speech",
    description=(
        "Synthesise speech audio from text using the active backend's TTS endpoint "
        "(OpenAI /audio/speech, Google Gemini TTS, Ollama audio speech). Returns "
        "base64 audio plus its format."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "input": {"type": "string", "description": "Text to read aloud."},
            "model": {"type": "string", "description": "Optional TTS model id (e.g. gpt-4o-mini-tts or a Gemini TTS model)."},
            "voice": {"type": "string", "description": "Voice name; provider-specific (OpenAI alloy, Google Kore when omitted)."},
            "response_format": {"type": "string", "description": "Audio format such as mp3, wav, opus, pcm.", "default": "mp3"},
            "speed": {"type": "number", "description": "Speech speed (1.0 = normal).", "default": 1.0},
            "instructions": {"type": "string", "description": "Optional voice/style instructions."},
        },
        "required": ["input"],
    },
    execute=_create_speech_execute,
    intents=["general", "creative"],
    category="media",
    semantic_type="media",
    is_concurrency_safe=True,
)

create_embeddings_tool = build_tool(
    name="create_embeddings",
    description="Generate embedding vectors for one or more text inputs.",
    input_schema={
        "type": "object",
        "properties": {
            "input": {
                "type": "string",
                "description": "Text, or a JSON array of strings for batch embedding.",
            },
            "model": {"type": "string", "description": "Optional embedding model id."},
            "dimensions": {"type": "integer", "description": "Optional output dimensions."},
        },
        "required": ["input"],
    },
    execute=_create_embeddings_execute,
    intents=["general", "data"],
    category="data",
    is_concurrency_safe=True,
)

create_moderation_tool = build_tool(
    name="create_moderation",
    description="Classify text against the backend moderation policy.",
    input_schema={
        "type": "object",
        "properties": {
            "input": {"type": "string", "description": "Text to classify."},
            "model": {"type": "string", "description": "Optional moderation model id."},
        },
        "required": ["input"],
    },
    execute=_create_moderation_execute,
    intents=["general", "safety"],
    category="data",
    is_concurrency_safe=True,
)

rerank_tool = build_tool(
    name="rerank",
    description=(
        "Rerank candidate documents by relevance to a query using the active "
        "backend's rerank endpoint (llama.cpp /v1/rerank)."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search query."},
            "documents": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Candidate documents to rerank.",
            },
            "model": {"type": "string", "description": "Optional rerank model id."},
            "top_n": {"type": "integer", "description": "Return only the top N results."},
        },
        "required": ["query", "documents"],
    },
    execute=_rerank_execute,
    intents=["general", "data"],
    category="data",
    is_concurrency_safe=True,
)

__all__ = [
    "transcribe_audio_tool",
    "translate_audio_tool",
    "create_speech_tool",
    "create_embeddings_tool",
    "create_moderation_tool",
    "rerank_tool",
]