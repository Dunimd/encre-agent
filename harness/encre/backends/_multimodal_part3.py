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
    _NODE_MULTIMODAL_INPUT as _NODE_MULTIMODAL_INPUT,
    _NODE_REALTIME as _NODE_REALTIME,
    _NODE_RESPONSES as _NODE_RESPONSES,
    _PROBE_NODE_TIMEOUT as _PROBE_NODE_TIMEOUT,
    logger as logger,
)
from ._multimodal_part1 import declared_multimodal_kinds as declared_multimodal_kinds
from ._multimodal_part2 import (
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
    backend: Any, include_multimodal: bool = False
) -> dict[str, str]:
    """Probe every node/endpoint the backend protocol exposes.

    Returns ``{node_name: "supported" | "unsupported" | "unknown"}``.  Runs
    entirely in the background (never blocks model configuration).  Only
    definitive negatives (404/405, connection refused) are recorded as
    ``"unsupported"``; transient failures are recorded as ``"unknown"``.
    The multimodal input probe only runs when ``include_multimodal`` is
    set -- i.e. the multimodal option was enabled for this model.
    """
    if hasattr(backend, "_post_json_async") and hasattr(backend, "_multimodal_base"):
        # OpenAI / OpenAI-compatible protocol (covers most backends).
        return await _probe_openai_nodes(backend, include_multimodal)
    try:
        from encre.backends.anthropic import AnthropicBackend
        if isinstance(backend, AnthropicBackend):
            return await _probe_anthropic_nodes(backend, include_multimodal)
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    try:
        from encre.backends.google import GoogleBackend
        if isinstance(backend, GoogleBackend):
            return await _probe_google_nodes(backend, include_multimodal)
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    # SDK-based / local / composite / anything else: probe through the
    # backend's own methods (the SDK / in-process API is the node surface).
    return await _probe_common_nodes(backend, include_multimodal)


async def _record_multimodal(out: dict[str, str], backend: Any) -> None:
    """Record the per-kind multimodal verdicts for one backend.

    ``multimodal_input`` carries the live image probe verdict, which the
    per-model multimodal toggle consumes.  The other kinds are recorded from
    the provider's own declaration (``multimodal_input_kinds``): there is no
    cheap universal probe for PDF / audio / video -- uploading a real asset
    on every validation would be slow and rate-limit prone -- and a provider
    that documents a kind is the authority for it.

    Args:
        out: Capability map being filled in place.
        backend: Backend instance under probe.
    """
    out[_NODE_MULTIMODAL_INPUT] = await probe_multimodal_support(backend)
    declared = declared_multimodal_kinds(backend)
    for kind in MULTIMODAL_INPUT_KINDS:
        if kind == "image":
            continue
        out[f"{_NODE_MULTIMODAL_INPUT}_{kind}"] = (
            "supported" if kind in declared else "unsupported"
        )


async def _probe_openai_nodes(backend: Any, include_multimodal: bool) -> dict[str, str]:
    out: dict[str, str] = {name: "unsupported" for name in _ALL_NODES}
    png = base64.b64decode(_probe_png_b64())

    _may = _capability_probe(backend)

    out[_NODE_CHAT] = await _node_supported(backend._post_json_async("/chat/completions", {
            "model": backend.model,
            "messages": [{"role": "user", "content": "hi"}],
            "max_tokens": 8}))
    out[_NODE_MODELS] = await _node_supported(backend._get_json_async("/models"))
    if _may("supports_responses_api"):
        out[_NODE_RESPONSES] = await _node_supported(
            backend._post_json_async("/responses", {
                "model": backend.model, "input": "hi", "max_output_tokens": 8}))
    if _may("supports_image_generation"):
        out[_NODE_IMAGES_GENERATION] = await _node_supported(
            backend._post_json_async("/images/generations", {
                "model": backend.model, "prompt": "a tiny test", "n": 1, "size": "256x256"}))
    if _may("supports_image_edit"):
        out[_NODE_IMAGES_EDIT] = await _node_supported(
            backend._post_multipart_async("/images/edits",
                {"model": backend.model, "prompt": "test", "size": "256x256"},
                {"image": ("probe.png", png, "image/png")}))
    if _may("supports_image_variation"):
        out[_NODE_IMAGES_VARIATION] = await _node_supported(
            backend._post_multipart_async("/images/variations",
                {"model": backend.model, "n": 1, "size": "256x256"},
                {"image": ("probe.png", png, "image/png")}))
    out[_NODE_AUDIO_TRANSLATION] = await _node_supported(
        backend._post_multipart_async("/audio/translations",
            {"model": backend.model},
            {"file": ("probe.wav", _probe_wav_bytes(), "audio/wav")}))
    if _may("supports_embeddings"):
        out[_NODE_EMBEDDINGS] = await _node_supported(
            backend._post_json_async("/embeddings", {
                "model": backend.model, "input": "hi"}))
    if _may("supports_moderation"):
        out[_NODE_MODERATION] = await _node_supported(
            backend._post_json_async("/moderations", {"input": "hi"}))

    async def _files_probe() -> None:
        data = await backend._post_multipart_async(
            "/files",
            {"purpose": "assistants"},
            {"file": ("probe.txt", b"encre capability probe", "text/plain")},
        )
        file_id = (data or {}).get("id")
        if file_id:
            await backend._delete_async(f"/files/{file_id}")

    if _may("supports_files"):
        out[_NODE_FILES] = await _node_supported(_files_probe())
    if _may("supports_batch"):
        out[_NODE_BATCHES] = await _node_supported(backend._get_json_async("/batches"))
    if _may("supports_fine_tuning"):
        out[_NODE_FINE_TUNING] = await _node_supported(backend._get_json_async("/fine_tuning/jobs"))
    if _may("supports_realtime"):
        out[_NODE_REALTIME] = await _node_supported(
            backend._post_json_async("/realtime/sessions", {"model": backend.model}))

    if include_multimodal:
        await _record_multimodal(out, backend)
    return out


async def _probe_anthropic_nodes(backend: Any, include_multimodal: bool) -> dict[str, str]:
    out: dict[str, str] = {name: "unsupported" for name in _ALL_NODES}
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

    out[_NODE_CHAT] = await _node_supported(_post("/messages", {
            "model": backend.model, "max_tokens": 8,
            "messages": [{"role": "user", "content": "hi"}]}))
    out[_NODE_MODELS] = await _node_supported(_get("/models"))
    if _may("supports_files"):
        out[_NODE_FILES] = await _node_supported(_get("/files"))
    if _may("supports_batch"):
        out[_NODE_BATCHES] = await _node_supported(_get("/messages/batches"))

    # The OpenAI-style nodes are probed against the Anthropic host too: a
    # definitive negative (404/405) confirms the endpoint is simply not
    # offered, while other failures are recorded as "unknown".
    if _may("supports_responses_api"):
        out[_NODE_RESPONSES] = await _node_supported(_post("/responses", {"model": backend.model, "input": "hi", "max_output_tokens": 8}))
    if _may("supports_image_generation"):
        out[_NODE_IMAGES_GENERATION] = await _node_supported(_post("/images/generations", {"model": backend.model, "prompt": "test", "n": 1, "size": "256x256"}))
    if _may("supports_image_edit"):
        out[_NODE_IMAGES_EDIT] = await _node_supported(_post("/images/edits", {"model": backend.model, "prompt": "test"}))
    if _may("supports_image_variation"):
        out[_NODE_IMAGES_VARIATION] = await _node_supported(_post("/images/variations", {"model": backend.model, "n": 1}))
    out[_NODE_AUDIO_TRANSLATION] = await _node_supported(_post("/audio/translations", {"model": backend.model}))
    if _may("supports_embeddings"):
        out[_NODE_EMBEDDINGS] = await _node_supported(_post("/embeddings", {"model": backend.model, "input": "hi"}))
    if _may("supports_moderation"):
        out[_NODE_MODERATION] = await _node_supported(_post("/moderations", {"input": "hi"}))
    if _may("supports_fine_tuning"):
        out[_NODE_FINE_TUNING] = await _node_supported(_get("/fine_tuning/jobs"))
    if _may("supports_realtime"):
        out[_NODE_REALTIME] = await _node_supported(_post("/realtime/sessions", {"model": backend.model}))

    if include_multimodal:
        await _record_multimodal(out, backend)
    return out


async def _probe_google_nodes(backend: Any, include_multimodal: bool) -> dict[str, str]:
    """Probe Google / Gemini Generative Language API nodes.

    Follows the exact endpoints :class:`GoogleBackend` uses (chat via
    ``:generateContent``, read-only checks for models / files / tunedModels,
    and the batch / embedding nodes).  Every failure is recorded as
    ``unsupported``.  Nodes Google does not offer through this API
    (image generation, audio, moderation, responses, realtime, ...) stay
    seeded as ``unsupported`` without a network round-trip.
    """
    out: dict[str, str] = {name: "unsupported" for name in _ALL_NODES}
    client = getattr(backend, "_client", None)
    if client is None:
        if include_multimodal:
            await _record_multimodal(out, backend)
        return out
    params = {"key": getattr(backend, "api_key", "")}
    base_url = str(getattr(backend, "base_url", "")).rstrip("/")
    model = getattr(backend, "model", "")

    async def _post(path: str, body: dict[str, Any]) -> None:
        resp = await client.post(f"{base_url}{path}", params=params, json=body)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}")

    async def _get(path: str) -> None:
        resp = await client.get(f"{base_url}{path}", params=params)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}")

    out[_NODE_CHAT] = await _node_supported(_post(f"/models/{model}:generateContent", {
            "contents": [{"parts": [{"text": "hi"}]}]}))
    out[_NODE_MODELS] = await _node_supported(_get("/models"))
    out[_NODE_EMBEDDINGS] = await _node_supported(_post("/models/text-embedding-005:batchEmbedContents", {
            "requests": [{"content": {"parts": [{"text": "hi"}]}}]}))
    out[_NODE_FILES] = await _node_supported(_get("/files"))
    out[_NODE_BATCHES] = await _node_supported(_post(f"/models/{model}:batchGenerateContent", {
            "batch": {
                "display_name": "encre-probe",
                "input_config": {"requests": {"requests": [
                    {"request": {"contents": [{"parts": [{"text": "hi"}]}]},
                     "metadata": {"custom_id": "probe"}}
                ]}},
            }}))
    out[_NODE_FINE_TUNING] = await _node_supported(_get("/tunedModels"))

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
