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

import asyncio
import base64
import inspect
import json
from typing import TYPE_CHECKING, Any
import httpx
from encre.utils.types import AudioResult, FileObject, ImageGenerationResponse

from ._multimodal_common import (
    _ALL_NODES as _ALL_NODES,
    _LEVEL_KWARG_KEYS as _LEVEL_KWARG_KEYS,
    _LOG as _LOG,
    _NODE_AUDIO_TRANSCRIPTION as _NODE_AUDIO_TRANSCRIPTION,
    _NODE_AUDIO_TRANSLATION as _NODE_AUDIO_TRANSLATION,
    _NODE_BATCHES as _NODE_BATCHES,
    _NODE_CHAT as _NODE_CHAT,
    _NODE_DECISIONS as _NODE_DECISIONS,
    _NODE_EMBEDDINGS as _NODE_EMBEDDINGS,
    _NODE_FILES as _NODE_FILES,
    _NODE_FINE_TUNING as _NODE_FINE_TUNING,
    _NODE_IMAGES_EDIT as _NODE_IMAGES_EDIT,
    _NODE_IMAGES_GENERATION as _NODE_IMAGES_GENERATION,
    _NODE_IMAGES_VARIATION as _NODE_IMAGES_VARIATION,
    _NODE_MODELS as _NODE_MODELS,
    _NODE_MODERATION as _NODE_MODERATION,
    _NODE_REALTIME as _NODE_REALTIME,
    _NODE_RERANK as _NODE_RERANK,
    _NODE_RESPONSES as _NODE_RESPONSES,
    _NODE_TEXT_TO_SPEECH as _NODE_TEXT_TO_SPEECH,
    _NODE_VIDEO_GENERATION as _NODE_VIDEO_GENERATION,
    _PROBE_CHAT_TIMEOUT as _PROBE_CHAT_TIMEOUT,
    _PROBE_THINKING_BUDGET as _PROBE_THINKING_BUDGET,
    _PROBE_THINKING_MAX_TOKENS as _PROBE_THINKING_MAX_TOKENS,
    _REASONING_LEVEL_CANDIDATES as _REASONING_LEVEL_CANDIDATES,
    logger as logger,
)
from ._multimodal_media import _b64_to_bytes as _b64_to_bytes
from ._multimodal_content import _probe_png_b64 as _probe_png_b64, _probe_wav_bytes as _probe_wav_bytes
from ._multimodal_probe import _consume_chat_with_data as _consume_chat_with_data, _record_multimodal as _record_multimodal

if TYPE_CHECKING:
    from .multimodal import _parse_file_object as _parse_file_object
    from .multimodal import _parse_image_response as _parse_image_response

async def _probe_common_nodes(
    backend: Any, include_multimodal: bool, selected_nodes: set[str] | None = None
) -> dict[str, str]:
    """Generic method-level prober for backends without a probeable HTTP
    protocol (SDK-based / local / composite / unknown).  Each selected node is
    verified by calling the backend's own public method with a minimal
    payload; any failure (NotImplementedError, auth, timeout) is recorded as
    ``unsupported``.  Write-heavy endpoints (files / batches / fine-tuning /
    realtime / responses) are judged from the declared ``supports_*`` flags,
    which are the authoritative capability signal for SDK-style backends.
    """
    out: dict[str, str] = {name: "unsupported" for name in _ALL_NODES}
    want = lambda node: selected_nodes is None or node in selected_nodes

    def _flag(name: str) -> bool:
        method = getattr(backend, f"supports_{name}", None)
        if method is None:
            return False
        try:
            return bool(method())
        except Exception:
            return False

    async def _call(name: str, args: tuple[Any, ...], kwargs: dict[str, Any], node: str) -> None:
        if not want(node):
            return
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
    if want(_NODE_CHAT):
        chat_ok, _chat_text = await _consume_chat_with_data(backend, [{
                "role": "user", "content": "hi"}])
        if chat_ok:
            out[_NODE_CHAT] = "supported"

    if want(_NODE_MODELS) and hasattr(backend, "list_models"):
        try:
            if (await backend.list_models()) is not None:
                out[_NODE_MODELS] = "supported"
        except Exception:
            logger.debug("exception suppressed", exc_info=True)

    wav_b64 = base64.b64encode(_probe_wav_bytes()).decode("ascii")
    png_b64 = base64.b64encode(base64.b64decode(_probe_png_b64())).decode("ascii")

    # Generation / analysis nodes -- stable signatures, small safe payloads.
    await _call("generate_image", ("tiny test",), {"n": 1, "size": "256x256"}, _NODE_IMAGES_GENERATION)
    await _call("edit_image", ("tiny test", png_b64), {"size": "256x256"}, _NODE_IMAGES_EDIT)
    await _call("create_image_variation", (png_b64,), {"size": "256x256"}, _NODE_IMAGES_VARIATION)
    await _call("transcribe_audio", (wav_b64,), {"filename": "probe.wav", "mime_type": "audio/wav"}, _NODE_AUDIO_TRANSCRIPTION)
    await _call("translate_audio", (wav_b64,), {"extra_params": {"mime_type": "audio/wav"}}, _NODE_AUDIO_TRANSLATION)
    await _call("create_speech", ("hi",), {"response_format": "wav"}, _NODE_TEXT_TO_SPEECH)
    await _call("generate_video", ("tiny test",), {}, _NODE_VIDEO_GENERATION)
    await _call("create_embeddings", ("hi",), {}, _NODE_EMBEDDINGS)
    await _call("create_moderation", ("hi",), {}, _NODE_MODERATION)
    await _call("rerank", ("hi", ["a", "b"]), {}, _NODE_RERANK)
    await _call("create_decision", ("probe", [{"name": "probe", "type": "predicate", "instructions": "Is this a test?"}]), {}, _NODE_DECISIONS)

    # Write-heavy nodes -- judged by the declared capability flags.
    if want(_NODE_FILES) and _flag("files"):
        out[_NODE_FILES] = "supported"
    if want(_NODE_BATCHES) and _flag("batch"):
        out[_NODE_BATCHES] = "supported"
    if want(_NODE_FINE_TUNING) and _flag("fine_tuning"):
        out[_NODE_FINE_TUNING] = "supported"
    if want(_NODE_REALTIME) and _flag("realtime"):
        out[_NODE_REALTIME] = "supported"
    if want(_NODE_RESPONSES) and _flag("responses_api"):
        out[_NODE_RESPONSES] = "supported"

    if include_multimodal:
        await _record_multimodal(out, backend)
    return out


def _thinking_protocol_family(backend_type: str, protocol: str = "") -> str:
    """Resolve the thinking-envelope family for an adapter/backend id."""
    proto = (protocol or "").strip().lower()
    if proto:
        if proto.startswith("openai"):
            return "openai"
        if proto in {"anthropic", "google"}:
            return proto
    bt = (backend_type or "").strip().lower()
    if bt in {"anthropic", "anthropic_compatible"}:
        return "anthropic"
    if bt in {"google", "google_compatible"}:
        return "google"
    if bt in {"openai", "openai_compatible"}:
        return "openai"
    return bt


def _backend_honors_level(backend_type: str, protocol: str = "") -> bool:
    """True when the backend maps the thinking level into a request kwarg.

    Checked locally against :func:`_build_thinking_kwargs` -- no network
    involved.  Backends with an on/off-only thinking envelope report no
    reasoning levels even when thinking itself is supported.
    """
    from encre.backends.adapters import _build_thinking_kwargs
    from encre.utils.types import EnabledThinking

    try:
        kwargs = _build_thinking_kwargs(
            _thinking_protocol_family(backend_type, protocol),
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
    protocol: str = "",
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
        kwargs: dict[str, Any] = {
            "api_key": api_key,
            "base_url": base_url,
            "model": model_id,
            "thinking_config": EnabledThinking(
                enabled=True,
                budget_tokens=_PROBE_THINKING_BUDGET,
                level=level,
                selectable=True,
            ),
            "extra_headers": dict(headers or {}) or None,
            "retry_config": probe_retry,
            "http_timeout": _PROBE_CHAT_TIMEOUT,
            **(sampling or {}),
        }
        if protocol:
            kwargs["protocol"] = protocol
        return create_backend(backend_type, **kwargs)

    honors = _backend_honors_level(backend_type, protocol)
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
            thinking_flag = getattr(backend, "supports_thinking", None)
            if callable(thinking_flag) and not thinking_flag():
                return False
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


class _MultimodalGenerationMixin:
    def _resolve_media_model(
        self,
        model: str | None,
        keywords: tuple[str, ...],
        openai_fallback: str,
    ) -> str:
        """Resolve an operation model, using an official OpenAI default when needed."""
        if model:
            return model
        current = self.model
        if current and any(keyword in current.lower() for keyword in keywords):
            return current
        if self.provider_name() == "openai":
            return openai_fallback
        return current

    # Capability flags deliberately default to False: an OpenAI-compatible
    # profile must opt in to the endpoints it actually implements instead of
    # inheriting every optional API from the base class.
    def supports_image_generation(self) -> bool:
        return False

    def supports_image_edit(self) -> bool:
        return False

    def supports_image_variation(self) -> bool:
        return False

    def supports_embeddings(self) -> bool:
        return False

    def supports_moderation(self) -> bool:
        return False

    def supports_files(self) -> bool:
        return False

    def supports_batch(self) -> bool:
        return False

    def supports_fine_tuning(self) -> bool:
        return False

    def supports_responses_api(self) -> bool:
        return False

    def supports_realtime(self) -> bool:
        return False

    def supports_audio_transcription(self) -> bool:
        return False

    def supports_audio_translation(self) -> bool:
        return False

    def supports_text_to_speech(self) -> bool:
        return False

    def supports_video_generation(self) -> bool:
        return False

    def supports_rerank(self) -> bool:
        return False

    def supports_decisions(self) -> bool:
        return False

    def _endpoint_path(self, _key: str, default: str) -> str:
        """Resolve an optional provider path override (default: OpenAI path)."""
        return default

    def _video_request_transport(self) -> str:
        """Return the video creation request encoding for this backend."""
        return "multipart"

    def _request_url(self, path: str) -> str:
        """Join an endpoint path to the multimodal base, preserving absolute URLs."""
        if path.startswith(("http://", "https://")):
            return path
        return f"{self._multimodal_base()}{path}"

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
        request_headers = self._build_headers()
        url = self._request_url(path)
        response = await client.post(
            url,
            headers=request_headers,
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
        url = self._request_url(path)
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
        url = self._request_url(path)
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
        url = self._request_url(path)
        if not files:
            import uuid

            boundary = f"----encre{uuid.uuid4().hex}"
            chunks: list[bytes] = []
            for key, value in data.items():
                if value is None:
                    continue
                chunk = (
                    f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; name="{key}"\r\n\r\n'
                    f"{value}\r\n"
                )
                chunks.append(chunk.encode("utf-8"))
            chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
            headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
            response = await client.post(url, headers=headers, content=b"".join(chunks))
        else:
            response = await client.post(
                url,
                headers=headers,
                data=data,
                files=files,
            )
        response.raise_for_status()
        if not response.content:
            return {}
        try:
            return response.json()
        except json.JSONDecodeError:
            return {"_raw": response.text}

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
        resolved_model = self._resolve_media_model(
            model, ("image", "dall-e"), "gpt-image-2.5-sunburst"
        )
        if not resolved_model:
            raise ValueError("image generation requires an explicit model id")
        gpt_image = resolved_model.lower().startswith(("gpt-image", "chatgpt-image"))
        payload: dict[str, Any] = {
            "prompt": prompt,
            "n": n,
            "size": size,
            "model": resolved_model,
        }
        if gpt_image:
            # GPT Image models always return base64 data and reject the legacy
            # response_format/style fields as well as DALL-E-only quality values.
            if quality and quality not in {"standard", "hd"}:
                payload["quality"] = quality
        else:
            payload["response_format"] = response_format
            if quality:
                payload["quality"] = quality
            if style:
                payload["style"] = style
        if user:
            payload["user"] = user
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async(
            self._endpoint_path("image_generation", "/images/generations"),
            payload,
        )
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
        resolved_model = self._resolve_media_model(
            model, ("image", "dall-e"), "gpt-image-2.5-sunburst"
        )
        if not resolved_model:
            raise ValueError("image editing requires an explicit model id")
        gpt_image = resolved_model.lower().startswith(("gpt-image", "chatgpt-image"))
        form: dict[str, Any] = {
            "prompt": prompt,
            "n": str(n),
            "size": size,
            "model": resolved_model,
        }
        if not gpt_image:
            form["response_format"] = response_format
        if extra_params:
            for k, v in extra_params.items():
                form[k] = str(v)

        files: dict[str, Any] = {
            "image": ("image.png", _b64_to_bytes(image_b64), "image/png"),
        }
        if mask_b64:
            files["mask"] = ("mask.png", _b64_to_bytes(mask_b64), "image/png")

        data = await self._post_multipart_async(
            self._endpoint_path("image_edit", "/images/edits"), form, files
        )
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
        resolved_model = model or self.model
        if not resolved_model:
            raise ValueError("image variation requires an explicit DALL-E 2 model id")
        if resolved_model.lower().startswith(("gpt-image", "chatgpt-image")):
            raise ValueError(
                "OpenAI image variations require a DALL-E 2 model; "
                "GPT Image models only support generations and edits"
            )
        form: dict[str, Any] = {
            "n": str(n),
            "size": size,
            "response_format": response_format,
            "model": resolved_model,
        }
        if extra_params:
            for k, v in extra_params.items():
                form[k] = str(v)

        files: dict[str, Any] = {
            "image": ("image.png", _b64_to_bytes(image_b64), "image/png"),
        }
        data = await self._post_multipart_async(
            self._endpoint_path("image_variation", "/images/variations"),
            form,
            files,
        )
        return _parse_image_response(data, provider=self.provider_name())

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
        fallback = "whisper-1" if path.endswith("/translations") else "gpt-transcribe"
        resolved_model = self._resolve_media_model(
            model, ("transcribe", "whisper"), fallback
        )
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
                if k == "mime_type":
                    continue
                if k == "to_language" and self.provider_name() != "ollama":
                    continue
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

    async def transcribe_audio(
        self,
        audio_b64: str,
        filename: str = "audio.wav",
        mime_type: str = "audio/wav",
        model: str | None = None,
        language: str | None = None,
        response_format: str = "json",
        temperature: float = 0.0,
        prompt: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> AudioResult:
        """Transcribe audio in its source language via ``/audio/transcriptions``."""
        extra = dict(extra_params or {})
        if language:
            extra["language"] = language
        return await self._transcribe_or_translate(
            self._endpoint_path("audio_transcription", "/audio/transcriptions"),
            audio_b64,
            filename,
            mime_type,
            model,
            response_format,
            temperature,
            prompt,
            extra,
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
        filename = {
            "audio/wav": "audio.wav",
            "audio/x-wav": "audio.wav",
            "audio/ogg": "audio.ogg",
            "audio/webm": "audio.webm",
            "audio/flac": "audio.flac",
        }.get(mime_type, "audio.mp3")
        return await self._transcribe_or_translate(
            self._endpoint_path("audio_translation", "/audio/translations"),
            audio_b64,
            filename,
            mime_type,
            model,
            response_format,
            temperature,
            prompt,
            extra_params,
        )

    async def create_speech(
        self,
        input: str,
        model: str | None = None,
        voice: str = "alloy",
        response_format: str = "mp3",
        speed: float = 1.0,
        instructions: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> AudioResult:
        """Synthesise speech via the OpenAI-compatible ``/audio/speech`` endpoint."""
        resolved_model = self._resolve_media_model(model, ("tts",), "gpt-4o-mini-tts")
        if not resolved_model:
            raise ValueError("text-to-speech requires an explicit model id")
        is_ollama = self.provider_name() == "ollama"
        resolved_voice = voice or ("" if is_ollama else "alloy")
        if is_ollama and abs(float(speed) - 1.0) > 1e-6:
            raise ValueError("Ollama text-to-speech only supports speed=1.0")
        payload: dict[str, Any] = {
            "model": resolved_model,
            "input": input,
            "response_format": response_format,
            "speed": speed,
        }
        if resolved_voice:
            payload["voice"] = resolved_voice
        if instructions:
            payload["instructions"] = instructions
        if extra_params:
            payload.update(extra_params)

        client = self._get_client()
        headers = self._build_headers()
        url = (
            f"{self._multimodal_base()}"
            f"{self._endpoint_path('text_to_speech', '/audio/speech')}"
        )
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        audio_b64 = base64.b64encode(response.content).decode("ascii")
        mime = response.headers.get("content-type", "").split(";")[0].strip()
        return AudioResult(
            audio_b64=audio_b64, audio_format=response_format, model=resolved_model,
            metadata={"mime_type": mime or f"audio/{response_format}"},
        )

    async def retrieve_file(
        self,
        file_id: str,
    ) -> FileObject:
        """Fetch a file's metadata by id."""
        data = await self._get_json_async(f"/files/{file_id}")
        return _parse_file_object(data, provider=self.provider_name())
