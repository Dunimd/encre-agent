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
from typing import Any
import httpx
from encre.utils.types import AudioResult, FileObject, ImageGenerationResponse
from typing import TYPE_CHECKING

from ._multimodal_common import (
    _ALL_NODES as _ALL_NODES,
    _LEVEL_KWARG_KEYS as _LEVEL_KWARG_KEYS,
    _LOG as _LOG,
    _NODE_AUDIO_TRANSLATION as _NODE_AUDIO_TRANSLATION,
    _NODE_BATCHES as _NODE_BATCHES,
    _NODE_CHAT as _NODE_CHAT,
    _NODE_EMBEDDINGS as _NODE_EMBEDDINGS,
    _NODE_FILES as _NODE_FILES,
    _NODE_FINE_TUNING as _NODE_FINE_TUNING,
    _NODE_IMAGES_EDIT as _NODE_IMAGES_EDIT,
    _NODE_IMAGES_GENERATION as _NODE_IMAGES_GENERATION,
    _NODE_IMAGES_VARIATION as _NODE_IMAGES_VARIATION,
    _NODE_MODELS as _NODE_MODELS,
    _NODE_MODERATION as _NODE_MODERATION,
    _NODE_REALTIME as _NODE_REALTIME,
    _NODE_RESPONSES as _NODE_RESPONSES,
    _PROBE_CHAT_TIMEOUT as _PROBE_CHAT_TIMEOUT,
    _PROBE_THINKING_BUDGET as _PROBE_THINKING_BUDGET,
    _PROBE_THINKING_MAX_TOKENS as _PROBE_THINKING_MAX_TOKENS,
    _REASONING_LEVEL_CANDIDATES as _REASONING_LEVEL_CANDIDATES,
    logger as logger,
)
from ._multimodal_part1 import _b64_to_bytes as _b64_to_bytes
from ._multimodal_part2 import _probe_png_b64 as _probe_png_b64, _probe_wav_bytes as _probe_wav_bytes
from ._multimodal_part3 import _consume_chat_with_data as _consume_chat_with_data, _record_multimodal as _record_multimodal

if TYPE_CHECKING:
    from .multimodal import _parse_file_object as _parse_file_object
    from .multimodal import _parse_image_response as _parse_image_response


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


class _MultimodalMixin_Part4:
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

    async def retrieve_file(
        self,
        file_id: str,
    ) -> FileObject:
        """Fetch a file's metadata by id."""
        data = await self._get_json_async(f"/files/{file_id}")
        return _parse_file_object(data, provider=self.provider_name())
