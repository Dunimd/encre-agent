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
import re
from typing import Any
import httpx
from typing import TYPE_CHECKING

from ._multimodal_common import (
    MULTIMODAL_INPUT_KINDS as MULTIMODAL_INPUT_KINDS,
    _ALL_NODES as _ALL_NODES,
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
    _NODE_MULTIMODAL_INPUT as _NODE_MULTIMODAL_INPUT,
    _NODE_REALTIME as _NODE_REALTIME,
    _NODE_RERANK as _NODE_RERANK,
    _NODE_RESPONSES as _NODE_RESPONSES,
    _NODE_TEXT_TO_SPEECH as _NODE_TEXT_TO_SPEECH,
    _NODE_VIDEO_GENERATION as _NODE_VIDEO_GENERATION,
    _PROBE_NODE_TIMEOUT as _PROBE_NODE_TIMEOUT,
    logger as logger,
)
from ._multimodal_media import declared_multimodal_kinds as declared_multimodal_kinds
from ._multimodal_content import (
    _anthropic_headers as _anthropic_headers,
    _google_answer_text as _google_answer_text,
    _probe_openai_protocol as _probe_openai_protocol,
    _probe_png_b64 as _probe_png_b64,
    _probe_wav_bytes as _probe_wav_bytes,
    _vision_answer_verdict as _vision_answer_verdict,
    _vision_probe_png_b64 as _vision_probe_png_b64,
)

if TYPE_CHECKING:
    from .multimodal import _probe_common_nodes as _probe_common_nodes


async def probe_multimodal_support(backend: Any) -> str:
    """Probe whether a backend endpoint really accepts image input.

    Sends a 128x96 PNG containing the digits ``42`` and asks for the number.
    The answer is checked, so an endpoint that returns 200 while silently
    ignoring the image is not reported as vision-capable.  Returns:

    * ``"supported"``   -- the endpoint accepted the image *and* the model
      read the digits back.
    * ``"unsupported"`` -- a definitive negative: the provider rejected the
      image content in its error body, the endpoint is missing, or the model
      explicitly says it cannot see images.
    * ``"unknown"``     -- an inconclusive probe (429, timeout, auth error,
      5xx, or a 200 whose answer does not confirm the image was read).  The
      caller must not treat this as a permanent negative.

    The live probe is the only authority.  A backend's declared
    ``supports_vision_input()`` flag is *not* used to short-circuit it: those
    flags are per-backend heuristics (and text-only and vision models share
    the same backend class), so trusting them is exactly why validation could
    never tell whether a model was really multimodal.  Relays, gateways and
    official endpoints are all probed the same way; the endpoint itself is
    the source of truth.

    OpenAI-protocol backends are probed with an ``image_url`` content
    block; Anthropic-protocol backends with a native ``image`` block.
    """
    if hasattr(backend, "_post_json_async") and hasattr(backend, "_multimodal_base"):
        # OpenAI / OpenAI-compatible protocol.
        return await _probe_openai_protocol(backend)
    try:
        from encre.backends.anthropic import AnthropicBackend
        if isinstance(backend, AnthropicBackend):
            return await _probe_anthropic_protocol(backend)
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    try:
        from encre.backends.google import GoogleBackend
        if isinstance(backend, GoogleBackend):
            return await _probe_google_protocol(backend)
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    # Final fallback: probe through the backend's own chat() method so
    # method-level backends (SDK-based, local, composite, ...) are still
    # verified for multimodal input.
    return await _probe_common_protocol(backend)


async def _probe_anthropic_protocol(backend: Any) -> str:
    body: dict[str, Any] = {
        "model": backend.model,
        "max_tokens": 16,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": _vision_probe_png_b64(),
                        },
                    },
                    {"type": "text", "text": "Reply with only the number in the image."},
                ],
            }
        ],
    }
    try:
        resp = await backend._client.post("/messages", json=body, headers=_anthropic_headers(backend))
        if resp.status_code < 400:
            try:
                payload = resp.json()
                answer = " ".join(
                    str(block.get("text", ""))
                    for block in payload.get("content", [])
                    if isinstance(block, dict)
                )
            except Exception:
                answer = ""
            return _vision_answer_verdict(answer)
        return _status_verdict(resp.status_code, resp.text)
    except Exception as exc:
        return _probe_error_verdict(exc)


async def _probe_google_protocol(backend: Any) -> str:
    """Probe Gemini multimodal input with a checkable 128x96 PNG inline_data part."""
    model = getattr(backend, "model", "")
    base_url = str(getattr(backend, "base_url", "")).rstrip("/")
    url = f"{base_url}/models/{model}:generateContent"
    body: dict[str, Any] = {
        "contents": [{"parts": [
            {"inline_data": {"mime_type": "image/png", "data": _vision_probe_png_b64()}},
            {"text": "Reply with only the number in the image."},
        ]}],
    }
    try:
        resp = await backend._client.post(
            url, params={"key": getattr(backend, "api_key", "")}, json=body
        )
        if resp.status_code < 400:
            try:
                return _vision_answer_verdict(_google_answer_text(resp.json()))
            except Exception:
                # A 200 whose body cannot be parsed proves only that the
                # request was accepted, not that the image was read.
                return "unknown"
        return _status_verdict(resp.status_code, resp.text)
    except Exception as exc:
        return _probe_error_verdict(exc)


def _status_verdict(status: int, body: str = "") -> str:
    """Map an HTTP status (plus error body) from a probe to a verdict.

    A 400/415/422 alone is *not* proof that media input is unsupported: it
    also covers a bad API key shape, an unknown model, or a temporarily
    disabled endpoint.  Only a status in that range whose body actually talks
    about image/vision/media content is treated as a definitive negative.
    Auth, rate-limit and 5xx responses stay inconclusive.

    Args:
        status: HTTP status code returned by the probe.
        body: Response body (or exception text) used to disambiguate 4xx.

    Returns:
        ``"unsupported"`` or ``"unknown"``.
    """
    if status in (404, 405):
        return "unsupported"
    if status in (400, 415, 422):
        text = (body or "").lower()
        markers = (
            "image",
            "vision",
            "multimodal",
            "content type",
            "content_type",
            "unsupported",
            "not support",
            "does not support",
            "cannot process",
            "invalid content",
            "unknown variant",
            "invalid type",
            "media",
        )
        if any(marker in text for marker in markers):
            return "unsupported"
    return "unknown"


def _probe_error_verdict(exc: BaseException) -> str:
    """Classify a probe failure as ``"unsupported"`` or ``"unknown"``.

    Only definitive negative signals prove an endpoint cannot take media:

    * a backend that raises ``NotImplementedError`` (no such surface);
    * HTTP 404 / 405 (endpoint does not exist / method not allowed);
    * HTTP 400/415/422 whose body explicitly rejects image/vision/media;
    * connection refused / unreachable host.

    Everything else (429 rate limits, timeouts, auth errors, 5xx, provider
    quirks) is inconclusive and reported as ``"unknown"`` so a transient
    outage is never cached as a permanent ``"unsupported"`` capability.
    """
    if isinstance(exc, NotImplementedError):
        return "unsupported"
    status: int | None = None
    body = ""
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        try:
            body = exc.response.text or ""
        except Exception:
            body = ""
    else:
        raw = str(exc)
        match = re.search(r"HTTP (\d{3})", raw)
        if match:
            status = int(match.group(1))
            body = raw
    if status is not None:
        return _status_verdict(status, body)
    if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
        return "unsupported"
    return "unknown"


async def _node_supported(coro: Any) -> str:
    """Await a probe request and return the node verdict.

    Each node is capped at :data:`_PROBE_NODE_TIMEOUT`: a slow or hung
    endpoint must degrade to ``"unknown"`` instead of stalling the whole
    capability probe.  Returns ``"supported"`` when the request succeeded,
    ``"unsupported"`` for a definitive negative (404/405, connection
    refused) and ``"unknown"`` for transient failures (see
    :func:`_probe_error_verdict`).
    """
    try:
        await asyncio.wait_for(coro, timeout=_PROBE_NODE_TIMEOUT)
        return "supported"
    except Exception as exc:
        return _probe_error_verdict(exc)


def _capability_probe(backend: Any):
    """Return a predicate that reads an optional backend capability flag."""
    def may(flag: str) -> bool:
        method = getattr(backend, flag, None)
        if method is None:
            return True
        try:
            return bool(method())
        except Exception:
            return True
    return may


async def _validate_chat(backend: Any, max_tokens: int) -> None:
    """Fire the minimal connectivity chat used by model validation.

    Consumes the whole (non-streaming) response so a backend that resolves
    lazily still raises its errors here.  Raises when the backend reports
    an error event.
    """
    events = backend.chat(
        messages=[{"role": "user", "content": "hi"}],
        max_tokens=max_tokens,
        stream=False,
    )
    if inspect.isasyncgen(events):
        events = [ev async for ev in events]
    elif inspect.isawaitable(events):
        events = await events
    if inspect.isasyncgen(events):
        events = [ev async for ev in events]
    for ev in events or []:
        err = getattr(ev, "error", None)
        if err:
            raise err if isinstance(err, Exception) else RuntimeError(str(err))


async def probe_backend_capabilities(
    backend: Any,
    include_multimodal: bool = False,
    selected_nodes: Any = None,
) -> dict[str, str]:
    """Probe the requested capability nodes exposed by a backend protocol.

    Returns ``{node_name: "supported" | "unsupported" | "unknown"}``.  When
    ``selected_nodes`` is provided only those nodes are probed and returned;
    an empty collection therefore performs no capability requests at all.
    ``None`` preserves the legacy full-surface probe for callers that do not
    participate in selective capability configuration.
    """
    selected = (
        None
        if selected_nodes is None
        else {str(node) for node in selected_nodes if str(node)}
    )
    if selected is not None:
        include_multimodal = any(
            node == _NODE_MULTIMODAL_INPUT or node.startswith(f"{_NODE_MULTIMODAL_INPUT}_")
            for node in selected
        )
    if hasattr(backend, "_post_json_async") and hasattr(backend, "_multimodal_base"):
        # OpenAI / OpenAI-compatible protocol (covers most backends).
        result = await _probe_openai_nodes(backend, include_multimodal, selected)
    else:
        result = None
        try:
            from encre.backends.anthropic import AnthropicBackend
            if isinstance(backend, AnthropicBackend):
                result = await _probe_anthropic_nodes(backend, include_multimodal, selected)
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
        if result is None:
            try:
                from encre.backends.google import GoogleBackend
                if isinstance(backend, GoogleBackend):
                    result = await _probe_google_nodes(backend, include_multimodal, selected)
            except Exception:
                logger.debug("exception suppressed", exc_info=True)
        if result is None:
            # SDK-based / local / composite / anything else: probe through the
            # backend's own methods (the SDK / in-process API is the node surface).
            result = await _probe_common_nodes(backend, include_multimodal, selected)
    if selected is not None:
        allowed_nodes = _multimodal_output_nodes(selected) or set()
        result = {node: verdict for node, verdict in result.items() if node in allowed_nodes}
    return result


async def _record_multimodal(out: dict[str, str], backend: Any) -> None:
    """Record the per-kind multimodal verdicts for one backend.

    ``multimodal_input`` carries the live image probe verdict, which the
    per-model multimodal toggle consumes.  The other kinds are derived from
    the provider's own declaration (``multimodal_input_kinds``) only when the
    model actually accepted the image probe; a text-only model never inherits
    its provider's PDF/audio/video surface.  A provider that documents a kind
    is the authority for it -- there is no cheap universal probe for PDF /
    audio / video, and uploading a real asset on every validation would be
    slow and rate-limit prone.

    Args:
        out: Capability map being filled in place.
        backend: Backend instance under probe.
    """
    image_verdict = await probe_multimodal_support(backend)
    out[_NODE_MULTIMODAL_INPUT] = image_verdict
    declared = declared_multimodal_kinds(backend)
    for kind in MULTIMODAL_INPUT_KINDS:
        if kind == "image":
            continue
        node = f"{_NODE_MULTIMODAL_INPUT}_{kind}"
        if kind not in declared:
            out[node] = "unsupported"
        else:
            out[node] = image_verdict


def _multimodal_output_nodes(selected: set[str] | None) -> set[str] | None:
    """Return selected nodes plus derived media verdicts kept for one model."""
    if selected is None:
        return None
    nodes = set(selected)
    if _NODE_MULTIMODAL_INPUT in selected:
        nodes.update(
            f"{_NODE_MULTIMODAL_INPUT}_{kind}"
            for kind in MULTIMODAL_INPUT_KINDS
            if kind != "image"
        )
    return nodes


async def _probe_openai_nodes(
    backend: Any,
    include_multimodal: bool,
    selected_nodes: set[str] | None = None,
) -> dict[str, str]:
    out: dict[str, str] = {name: "unsupported" for name in _ALL_NODES}
    want = lambda node: selected_nodes is None or node in selected_nodes
    png = base64.b64decode(_probe_png_b64())
    wav_bytes = _probe_wav_bytes()
    wav_b64 = base64.b64encode(wav_bytes).decode("ascii")

    # An explicit user selection is probed live regardless of the profile's
    # declarative defaults: defaults only describe the legacy full probe and
    # the unconfigured runtime surface.  This lets gateways and native vendors
    # whose capabilities depend on the routed model be verified on demand
    # without hardcoding model or provider names.
    if selected_nodes is not None:
        def _may(_flag: str) -> bool:
            return True
    else:
        _may = _capability_probe(backend)

    if want(_NODE_CHAT):
        out[_NODE_CHAT] = await _node_supported(backend._post_json_async("/chat/completions", {
            "model": backend.model,
            "messages": [{"role": "user", "content": "hi"}],
            "max_tokens": 8}))
    if want(_NODE_MODELS):
        out[_NODE_MODELS] = await _node_supported(backend._get_json_async("/models"))
    if want(_NODE_RESPONSES) and _may("supports_responses_api"):
        out[_NODE_RESPONSES] = await _node_supported(
            backend._post_json_async("/responses", {
                "model": backend.model, "input": "hi", "max_output_tokens": 8}))
    if want(_NODE_IMAGES_GENERATION) and _may("supports_image_generation") and callable(getattr(backend, "generate_image", None)):
        # Use the operation's official default size/model: GPT Image models
        # reject legacy 256x256 sizes, so passing one here false-negatives a
        # working endpoint.
        out[_NODE_IMAGES_GENERATION] = await _node_supported(
            backend.generate_image("a tiny test"))
    if want(_NODE_IMAGES_EDIT) and _may("supports_image_edit") and callable(getattr(backend, "edit_image", None)):
        out[_NODE_IMAGES_EDIT] = await _node_supported(
            backend.edit_image("test", base64.b64encode(png).decode("ascii")))
    if want(_NODE_IMAGES_VARIATION) and _may("supports_image_variation"):
        variation_path = getattr(backend, "_endpoint_path", lambda _k, d: d)(
            "image_variation", "/images/variations"
        )
        out[_NODE_IMAGES_VARIATION] = await _node_supported(
            backend._post_multipart_async(
                variation_path,
                {"model": "dall-e-2", "n": 1, "size": "256x256"},
                {"image": ("probe.png", png, "image/png")},
            )
        )
    if want(_NODE_AUDIO_TRANSCRIPTION) and _may("supports_audio_transcription") and callable(getattr(backend, "transcribe_audio", None)):
        out[_NODE_AUDIO_TRANSCRIPTION] = await _node_supported(
            backend.transcribe_audio(
                wav_b64, filename="probe.wav", mime_type="audio/wav"))
    if want(_NODE_AUDIO_TRANSLATION) and _may("supports_audio_translation") and callable(getattr(backend, "translate_audio", None)):
        out[_NODE_AUDIO_TRANSLATION] = await _node_supported(
            backend.translate_audio(wav_b64, extra_params={"mime_type": "audio/wav"}))
    if want(_NODE_TEXT_TO_SPEECH) and _may("supports_text_to_speech") and callable(getattr(backend, "create_speech", None)):
        out[_NODE_TEXT_TO_SPEECH] = await _node_supported(
            backend.create_speech("hi"))
    if want(_NODE_VIDEO_GENERATION) and _may("supports_video_generation"):
        out[_NODE_VIDEO_GENERATION] = await _node_supported(
            backend._get_json_async("/videos"))
    if want(_NODE_EMBEDDINGS) and _may("supports_embeddings") and callable(getattr(backend, "create_embeddings", None)):
        out[_NODE_EMBEDDINGS] = await _node_supported(
            backend.create_embeddings("hi"))
    if want(_NODE_MODERATION) and _may("supports_moderation") and callable(getattr(backend, "create_moderation", None)):
        out[_NODE_MODERATION] = await _node_supported(
            backend.create_moderation("hi"))
    if want(_NODE_RERANK) and _may("supports_rerank") and callable(getattr(backend, "rerank", None)):
        out[_NODE_RERANK] = await _node_supported(
            backend.rerank("hi", ["a", "b"]))
    if want(_NODE_DECISIONS) and _may("supports_decisions") and callable(getattr(backend, "create_decision", None)):
        out[_NODE_DECISIONS] = await _node_supported(
            backend.create_decision(
                "probe",
                [{"name": "probe", "type": "predicate", "instructions": "Is this a test?"}],
            ))

    async def _files_probe() -> None:
        data = await backend._post_multipart_async(
            "/files",
            {"purpose": "assistants"},
            {"file": ("probe.txt", b"encre capability probe", "text/plain")},
        )
        file_id = (data or {}).get("id")
        if file_id:
            await backend._delete_async(f"/files/{file_id}")

    if want(_NODE_FILES) and _may("supports_files"):
        out[_NODE_FILES] = await _node_supported(_files_probe())
    if want(_NODE_BATCHES) and _may("supports_batch"):
        out[_NODE_BATCHES] = await _node_supported(backend._get_json_async("/batches"))
    if want(_NODE_FINE_TUNING) and _may("supports_fine_tuning"):
        out[_NODE_FINE_TUNING] = await _node_supported(backend._get_json_async("/fine_tuning/jobs"))
    if want(_NODE_REALTIME) and _may("supports_realtime"):
        out[_NODE_REALTIME] = await _node_supported(
            backend._post_json_async("/realtime/sessions", {"model": backend.model}))

    if include_multimodal:
        await _record_multimodal(out, backend)
    return out


async def _probe_anthropic_nodes(
    backend: Any,
    include_multimodal: bool,
    selected_nodes: set[str] | None = None,
) -> dict[str, str]:
    """Probe the official Claude API surface implemented by this backend.

    Anthropic exposes Messages, Models, Files and Message Batches.  Media,
    embedding, rerank, moderation, fine-tuning and decision endpoints do not
    exist on this protocol, so they stay ``unsupported`` without issuing
    speculative OpenAI-shaped requests that would only return 404.
    """
    out: dict[str, str] = {name: "unsupported" for name in _ALL_NODES}
    want = lambda node: selected_nodes is None or node in selected_nodes
    client = getattr(backend, "_client", None)
    if client is None:
        if include_multimodal:
            await _record_multimodal(out, backend)
        return out
    headers = _anthropic_headers(backend)

    _may = _capability_probe(backend)

    async def _post(path: str, body: dict[str, Any]) -> None:
        resp = await client.post(path, json=body, headers=headers)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}")

    async def _get(path: str) -> None:
        resp = await client.get(path, headers=headers)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}")

    if want(_NODE_CHAT):
        out[_NODE_CHAT] = await _node_supported(_post("/messages", {
            "model": backend.model, "max_tokens": 8,
            "messages": [{"role": "user", "content": "hi"}]}))
    if want(_NODE_MODELS):
        out[_NODE_MODELS] = await _node_supported(_get("/models"))
    if want(_NODE_FILES) and _may("supports_files") and callable(getattr(backend, "list_files", None)):
        out[_NODE_FILES] = await _node_supported(backend.list_files(limit=1))
    if want(_NODE_BATCHES) and _may("supports_batch") and callable(getattr(backend, "list_batches", None)):
        out[_NODE_BATCHES] = await _node_supported(backend.list_batches(limit=1))

    if include_multimodal:
        await _record_multimodal(out, backend)
    return out


async def _probe_google_nodes(
    backend: Any,
    include_multimodal: bool,
    selected_nodes: set[str] | None = None,
) -> dict[str, str]:
    """Probe Google's Gemini API surface using the backend's real methods.

    Covers GenerateContent, Models, Embeddings, Files, Batches and the
    Interactions-backed image / speech / video operations.  Read-only
    endpoints are preferred where the API offers one; generation probes call
    the same methods the agent executes at runtime.
    """
    from urllib.parse import quote

    out: dict[str, str] = {name: "unsupported" for name in _ALL_NODES}
    want = lambda node: selected_nodes is None or node in selected_nodes
    client = getattr(backend, "_client", None)
    if client is None:
        if include_multimodal:
            await _record_multimodal(out, backend)
        return out
    params = {"key": getattr(backend, "api_key", "")}
    base_url = str(getattr(backend, "base_url", "")).rstrip("/")
    model = str(getattr(backend, "model", "") or "").removeprefix("models/")
    _may = _capability_probe(backend)

    async def _post(path: str, body: dict[str, Any]) -> None:
        resp = await client.post(f"{base_url}{path}", params=params, json=body)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}")

    async def _get(path: str) -> None:
        resp = await client.get(f"{base_url}{path}", params=params)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}")

    if want(_NODE_CHAT):
        out[_NODE_CHAT] = await _node_supported(_post(
            f"/models/{quote(model, safe='')}:generateContent",
            {"contents": [{"parts": [{"text": "hi"}]}],
             "generationConfig": {"maxOutputTokens": 8}},
        ))
    if want(_NODE_MODELS):
        out[_NODE_MODELS] = await _node_supported(_get("/models"))
    if want(_NODE_EMBEDDINGS) and _may("supports_embeddings") and callable(getattr(backend, "create_embeddings", None)):
        async def _google_embeddings_probe() -> None:
            candidates = [model] if "embedding" in model.lower() else []
            for candidate in ("gemini-embedding-2", "gemini-embedding-001"):
                if candidate not in candidates:
                    candidates.append(candidate)
            last_error: BaseException | None = None
            for candidate in candidates:
                try:
                    await backend.create_embeddings("hi", model=candidate)
                    return
                except httpx.HTTPStatusError as exc:
                    last_error = exc
                    if exc.response.status_code == 404:
                        continue
                    raise
            if last_error is not None:
                raise last_error
            raise RuntimeError("HTTP 404")
        out[_NODE_EMBEDDINGS] = await _node_supported(_google_embeddings_probe())
    if want(_NODE_FILES) and _may("supports_files") and callable(getattr(backend, "list_files", None)):
        out[_NODE_FILES] = await _node_supported(backend.list_files(limit=1))
    if want(_NODE_BATCHES) and _may("supports_batch") and callable(getattr(backend, "list_batches", None)):
        out[_NODE_BATCHES] = await _node_supported(backend.list_batches(limit=1))
    if want(_NODE_FINE_TUNING):
        out[_NODE_FINE_TUNING] = await _node_supported(_get("/tunedModels"))

    png_b64 = base64.b64encode(base64.b64decode(_probe_png_b64())).decode("ascii")
    if want(_NODE_IMAGES_GENERATION) and _may("supports_image_generation") and callable(getattr(backend, "generate_image", None)):
        out[_NODE_IMAGES_GENERATION] = await _node_supported(
            backend.generate_image("a tiny test", n=1))
    if want(_NODE_IMAGES_EDIT) and _may("supports_image_edit") and callable(getattr(backend, "edit_image", None)):
        out[_NODE_IMAGES_EDIT] = await _node_supported(
            backend.edit_image("a tiny test", png_b64, n=1))
    if want(_NODE_TEXT_TO_SPEECH) and _may("supports_text_to_speech") and callable(getattr(backend, "create_speech", None)):
        out[_NODE_TEXT_TO_SPEECH] = await _node_supported(
            backend.create_speech("hi", response_format="wav"))
    if want(_NODE_VIDEO_GENERATION) and _may("supports_video_generation"):
        video_model = backend._google_default_media_model(
            None, model, ("omni",), "gemini-omni-1.1-flash")
        out[_NODE_VIDEO_GENERATION] = await _node_supported(
            _get(f"/models/{quote(video_model, safe='')}"))

    if include_multimodal:
        await _record_multimodal(out, backend)
    return out


async def _consume_chat_with_data(
    backend: Any, messages: list[dict[str, Any]], max_tokens: int = 32
) -> tuple[bool, str]:
    """Run ``backend.chat(...)`` and return ``(ok, assistant_text)``.

    Handles async generators (the common case), awaitables and plain sync
    iterables.  An explicit backend error is treated as a failure.  The text
    is used to verify a vision probe actually read the image instead of
    silently ignoring it.
    """
    result = backend.chat(messages=messages, max_tokens=max_tokens, stream=False)

    def _scan(events: Any) -> tuple[bool, str]:
        saw_success = False
        saw_error = False
        chunks: list[str] = []
        for ev in events:
            if getattr(ev, "error", None):
                saw_error = True
            elif hasattr(ev, "text") or getattr(ev, "finish_reason", None) is not None:
                saw_success = True
                text = getattr(ev, "text", "")
                if text:
                    chunks.append(str(text))
        return (saw_success and not saw_error, "".join(chunks))

    async def _scan_asyncgen(agn: Any) -> tuple[bool, str]:
        saw_success = False
        saw_error = False
        chunks: list[str] = []
        async for ev in agn:
            if getattr(ev, "error", None):
                saw_error = True
            elif hasattr(ev, "text") or getattr(ev, "finish_reason", None) is not None:
                saw_success = True
                text = getattr(ev, "text", "")
                if text:
                    chunks.append(str(text))
        return (saw_success and not saw_error, "".join(chunks))

    if inspect.isasyncgen(result):
        return await _scan_asyncgen(result)
    if inspect.isawaitable(result):
        try:
            result = await result
        except Exception:
            return False, ""
        if inspect.isasyncgen(result):
            return await _scan_asyncgen(result)
        return (result is not None, "")
    # Sync generator or list of events.
    try:
        return _scan(result or [])
    except Exception:
        return (result is not None, "")


async def _probe_common_protocol(backend: Any) -> str:
    """Fallback multimodal probe through the backend's own ``chat`` surface.

    Works for method-level backends with no fixed HTTP protocol surface
    (SDK-based / local / composite backends, ...).  The probe image contains the
    digits ``42`` and the answer is checked, so a model that silently ignores
    images is not recorded as vision-capable.
    """
    messages: list[dict[str, Any]] = [{
        "role": "user",
        "content": [
            {"type": "text", "text": "Reply with only the number in the image."},
            {"type": "image_url",
             "image_url": {"url": f"data:image/png;base64,{_vision_probe_png_b64()}"}},
        ],
    }]
    try:
        ok, answer = await _consume_chat_with_data(backend, messages)
        if not ok:
            # A completed call without content is inconclusive, not a rejection.
            return "unknown"
        return _vision_answer_verdict(answer)
    except Exception as exc:
        return _probe_error_verdict(exc)
