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


from typing import Any
from encre.utils.types import AudioResult, EmbeddingResponse, FileListResponse, FileObject, ImageGenerationResponse, ModerationResponse

from ._base_common import _USAGE_STANDARD_KEYS as _USAGE_STANDARD_KEYS


def format_backend_error(exc: BaseException, prefix: str = "") -> str:
    """Render a backend/HTTP exception into a human-readable message.

    The default ``str()`` of :class:`httpx.HTTPStatusError` is
    ``"Client error '400 Bad Request' for url '...'"`` -- the actual response
    body (which usually contains the provider's diagnostic, e.g.
    ``{"error": {"message": "Incorrect API key provided", "type": "..."}}``)
    is dropped.  This helper pulls the body out so the frontend can show the
    real reason to the user, and falls back gracefully for non-HTTP errors.

    Args:
        exc: The exception raised by a backend call.
        prefix: Optional prefix prepended to the message (e.g. ``"Validation
            failed: "``).  A single space is added if the prefix does not
            already end with whitespace or punctuation.

    Returns:
        A single-line string suitable for surfacing to the user.  Long bodies
        are truncated to keep the UI readable.
    """
    body_text = ""
    # HTTP-style exceptions carry the server response under ``.response``.
    response = getattr(exc, "response", None)
    if response is not None:
        try:
            raw = response.text
        except Exception:  # pragma: no cover - defensive
            raw = ""
        if raw:
            # Try to lift the provider's structured error message out of the
            # JSON body.  Providers put the user-facing text under one of
            # these keys.
            try:
                import json
                payload = json.loads(raw)
            except Exception:
                payload = None
            if isinstance(payload, dict):
                # Providers nest the message under an "error" object or key.
                err = payload.get("error")
                msg: Any = None
                if isinstance(err, dict):
                    msg = err.get("message") or err.get("msg") or err.get("detail")
                elif isinstance(err, str):
                    msg = err
                if msg is None:
                    msg = (
                        payload.get("message")
                        or payload.get("detail")
                        or payload.get("error_description")
                    )
                if isinstance(msg, list):
                    msg = "; ".join(str(x) for x in msg)
                if msg is None and isinstance(err, dict):
                    # Last resort: stringify the whole error object.
                    msg = str(err)
                body_text = str(msg) if msg else raw
            else:
                body_text = raw
            # Keep the message bounded so the chat UI does not explode.
            if len(body_text) > 1500:
                body_text = body_text[:1500] + "...(truncated)"

    if body_text:
        status_code = getattr(response, "status_code", None) if response is not None else None
        url = getattr(request, "url", None) if (request := getattr(exc, "request", None)) is not None else None
        if status_code and url:
            rendered = f"HTTP {status_code}: {body_text} (url={url})"
        elif status_code:
            rendered = f"HTTP {status_code}: {body_text}"
        else:
            rendered = body_text
    elif response is not None:
        status_code = getattr(response, "status_code", None)
        request = getattr(exc, "request", None)
        url = getattr(request, "url", None) if request is not None else None
        suffix = f" (url={url})" if url else ""
        # Fallback to str(exc) when response.text is unavailable (e.g. after
        # streaming aclose).  Avoid duplicating "HTTP {status}:" if the
        # exception message already begins with it.
        exc_str = str(exc) or ""
        if status_code:
            prefix_str = f"HTTP {status_code}: "
            if exc_str:
                if exc_str.startswith(prefix_str):
                    rendered = f"{exc_str}{suffix}"
                else:
                    rendered = f"{prefix_str}{exc_str}{suffix}"
            else:
                rendered = f"{prefix_str}<no response body>{suffix}"
        else:
            rendered = exc_str or f"<no response body>{suffix}"
    else:
        rendered = str(exc) or type(exc).__name__

    if prefix:
        return f"{prefix} {rendered}"
    return rendered


def normalize_usage(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize provider-specific usage fields to the standard key set.

    This is the single canonical usage normalizer for ALL backends.  It maps
    both naming conventions to the standard ``input_tokens`` /
    ``output_tokens`` / ``total_tokens`` triplet and unifies prompt-cache hit
    reporting under ``cache_read_input_tokens`` so the router's cost tracker
    and telemetry can compute cache hit ratios without provider-specific
    branches:

    * The OpenAI protocol reports ``prompt_tokens`` / ``completion_tokens``
      and cache hits under ``prompt_tokens_details.cached_tokens`` (a subset
      of ``prompt_tokens``).
    * Some OpenAI-compatible providers report cache hits under
      ``prompt_cache_hit_tokens``.
    * The Google protocol reports ``promptTokenCount`` /
      ``candidatesTokenCount`` and implicit-cache hits under
      ``cachedContentTokenCount``.
    * The Anthropic protocol uses ``input_tokens`` / ``output_tokens`` and reports
      ``cache_read_input_tokens`` / ``cache_creation_input_tokens``
      separately; ``cache_deleted_input_tokens`` is passed through when
      present.

    Args:
        raw: The provider usage payload (or None).

    Returns:
        A dict with standardized keys; empty when ``raw`` is not a dict.
    """
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {key: raw[key] for key in _USAGE_STANDARD_KEYS if key in raw}
    # OpenAI-style naming -> standard triplet.
    if "prompt_tokens" in raw:
        out.setdefault("input_tokens", raw["prompt_tokens"])
    if "completion_tokens" in raw:
        out.setdefault("output_tokens", raw["completion_tokens"])
    if "total_tokens" in raw:
        out.setdefault("total_tokens", raw["total_tokens"])
    cached = 0
    # OpenAI: prompt_tokens_details.cached_tokens
    details = raw.get("prompt_tokens_details")
    if isinstance(details, dict):
        cached += details.get("cached_tokens", 0) or 0
    # OpenAI-compatible cache-hit field.
    cached += raw.get("prompt_cache_hit_tokens", 0) or 0
    # Together AI reports cache hits flat at the top level of ``usage`` on
    # some non-reasoning models (verified 2026-12-06, together.ai docs).
    cached += raw.get("cached_tokens", 0) or 0
    # Google-protocol cache-hit field (subset of promptTokenCount).
    cached += raw.get("cachedContentTokenCount", 0) or 0
    if cached > 0:
        out["cache_read_input_tokens"] = cached + (out.get("cache_read_input_tokens", 0) or 0)
    return out


class _BaseBackend_Part1:
    def _merge_sampling_overrides(
        self, data: dict[str, Any], mapping: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Overlay user-configured sampling params onto a request body.

        Args:
            data: The request body (mutated in place).
            mapping: Optional provider-specific key renames, e.g.
                ``{"top_p": "topP"}`` for Gemini-style bodies.  Keys absent
                from the mapping are copied verbatim.

        Returns:
            The same *data* dict for call-site convenience.
        """
        for key, value in (self.sampling_overrides or {}).items():
            data[(mapping or {}).get(key, key)] = value
        return data

    def supports_thinking(self) -> bool:
        """Return True if the backend can extract reasoning/thinking tokens.

        All 2026 backends support extracting ``reasoning_content`` from
        response deltas.  Whether the model actually emits thinking tokens
        is the model's decision -- the backend simply passes them through
        when present.
        """
        return True

    def supports_prompt_caching(self) -> bool:
        """Return True if the backend can request prompt caching.

        Most 2026 providers support some form of prompt caching.  The
        backend may inject cache-control headers or prefixes, but the
        provider decides whether to honor them.
        """
        return True

    def count_tokens(self, _text: str) -> int:
        """Estimate the token count for a given text string.

        Returns -1 when the backend cannot provide an accurate count (the
        default).  Subclasses that have access to a tokenizer should override
        this to return a precise count.
        """
        return -1

    async def list_models(self) -> list[str]:
        """Return the list of available model IDs from this provider.

        Default implementation returns an empty list. Subclasses that support
        OpenAI-compatible APIs override this to call ``GET /models``.
        """
        return []

    async def aclose(self) -> None:  # noqa: B027
        """Release any resources held by this backend.

        This includes closing HTTP client sessions (httpx.AsyncClient),
        shutting down thread pools, and releasing GPU memory.  Called by the
        agent loop when the backend is no longer needed.
        """
        pass

    def supports_image_generation(self) -> bool:
        """Return True if the backend can generate or edit images."""
        return False

    def supports_image_edit(self) -> bool:
        """Return True if the backend can edit (inpaint) images."""
        return False

    def supports_image_variation(self) -> bool:
        """Return True if the backend can produce image variations."""
        return False

    def supports_embeddings(self) -> bool:
        """Return True if the backend can produce embedding vectors."""
        return False

    def supports_moderation(self) -> bool:
        """Return True if the backend exposes a moderation endpoint."""
        return False

    def supports_files(self) -> bool:
        """Return True if the backend exposes a file management endpoint."""
        return False

    def supports_batch(self) -> bool:
        """Return True if the backend exposes batch processing endpoints."""
        return False

    def supports_fine_tuning(self) -> bool:
        """Return True if the backend exposes fine-tuning endpoints."""
        return False

    def supports_realtime(self) -> bool:
        """Return True if the backend exposes a Realtime / WebSocket endpoint."""
        return False

    def supports_responses_api(self) -> bool:
        """Return True if the backend implements the OpenAI Responses API."""
        return False

    def supports_vision_input(self) -> bool:
        """Return True if the chat() method can accept image inputs."""
        return True

    async def generate_image(
        self,
        _prompt: str,
        _model: str | None = None,
        _n: int = 1,
        _size: str = "1024x1024",
        _quality: str = "standard",
        _response_format: str = "b64_json",
        _style: str | None = None,
        _user: str | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> ImageGenerationResponse:
        """Generate one or more images from a text prompt.

        Args:
            prompt: The text prompt describing the desired image.
            model: Optional provider-specific model override.  Defaults to the
                backend's primary image model.
            n: Number of images to produce (1-10 depending on provider).
            size: Image dimensions as ``"WxH"`` (e.g. ``"1024x1024"``).
            quality: Image quality hint (``"standard"`` or ``"hd"`` /
                ``"high"`` / ``"medium"`` / ``"low"`` depending on model).
            response_format: ``"b64_json"`` or ``"url"``.
            style: Optional style hint (OpenAI ``"vivid"`` / ``"natural"``).
            user: Optional end-user identifier for abuse tracking.
            extra_params: Additional provider-specific parameters.

        Returns:
            An :class:`ImageGenerationResponse` containing one
            :class:`ImageResult` per generated image.

        Raises:
            NotImplementedError: If the backend does not advertise
                ``supports_image_generation()``.
        """
        if not self.supports_image_generation():
            raise NotImplementedError(
                f"{type(self).__name__} does not support image generation"
            )
        raise NotImplementedError

    async def edit_image(
        self,
        _prompt: str,
        _image_b64: str,
        _mask_b64: str | None = None,
        _model: str | None = None,
        _n: int = 1,
        _size: str = "1024x1024",
        _response_format: str = "b64_json",
        _extra_params: dict[str, Any] | None = None,
    ) -> ImageGenerationResponse:
        """Edit an image (inpaint) using a prompt and optional mask.

        Args:
            prompt: Description of the desired edit.
            image_b64: Base64-encoded source image (PNG, must be square).
            mask_b64: Optional base64-encoded mask (transparent areas are
                edited; opaque areas preserved).
            model: Optional provider-specific model override.
            n: Number of edited variants to produce.
            size: Output image dimensions as ``"WxH"``.
            response_format: ``"b64_json"`` or ``"url"``.
            extra_params: Additional provider-specific parameters.

        Returns:
            An :class:`ImageGenerationResponse` containing the edited images.
        """
        if not self.supports_image_edit():
            raise NotImplementedError(
                f"{type(self).__name__} does not support image editing"
            )
        raise NotImplementedError

    async def create_image_variation(
        self,
        _image_b64: str,
        _model: str | None = None,
        _n: int = 1,
        _size: str = "1024x1024",
        _response_format: str = "b64_json",
        _extra_params: dict[str, Any] | None = None,
    ) -> ImageGenerationResponse:
        """Produce variations of a source image.

        Args:
            image_b64: Base64-encoded source image (PNG, square).
            model: Optional provider-specific model override.
            n: Number of variations to produce.
            size: Output image dimensions as ``"WxH"``.
            response_format: ``"b64_json"`` or ``"url"``.
            extra_params: Additional provider-specific parameters.

        Returns:
            An :class:`ImageGenerationResponse` containing the variations.
        """
        if not self.supports_image_variation():
            raise NotImplementedError(
                f"{type(self).__name__} does not support image variations"
            )
        raise NotImplementedError

    async def translate_audio(
        self,
        _audio_b64: str,
        _model: str | None = None,
        _response_format: str = "json",
        _temperature: float = 0.0,
        _prompt: str | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> AudioResult:
        """Translate non-English audio into English text.

        Args:
            audio_b64: Base64-encoded audio bytes.
            model: Optional provider-specific translation model override.
            response_format: ``"json"``, ``"text"``, ``"srt"`` or ``"vtt"``.
            temperature: Sampling temperature.
            prompt: Optional prompt to steer translation style.
            extra_params: Additional provider-specific parameters.

        Returns:
            An :class:`AudioResult` with the English ``text``.
        """
        if not self.supports_audio_translation():
            raise NotImplementedError(
                f"{type(self).__name__} does not support audio translation"
            )
        raise NotImplementedError

    async def create_embeddings(
        self,
        _input: str | list[str],
        _model: str | None = None,
        _encoding_format: str = "float",
        _dimensions: int | None = None,
        _user: str | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> EmbeddingResponse:
        """Generate embedding vectors for the given text input(s).

        Args:
            input: A single string or a list of strings to embed.
            model: Optional provider-specific embedding model override.
            encoding_format: ``"float"`` or ``"base64"``.
            dimensions: Optional output dimensionality override
                (text-embedding-3-* models support this).
            user: Optional end-user identifier.
            extra_params: Additional provider-specific parameters.

        Returns:
            An :class:`EmbeddingResponse` with one :class:`EmbeddingResult`
            per input string.
        """
        if not self.supports_embeddings():
            raise NotImplementedError(
                f"{type(self).__name__} does not support embeddings"
            )
        raise NotImplementedError

    async def create_moderation(
        self,
        _input: str | list[str],
        _model: str | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> ModerationResponse:
        """Classify whether text violates the provider's content policy.

        Args:
            input: A single string or a list of strings to classify.
            model: Optional provider-specific moderation model override.
            extra_params: Additional provider-specific parameters.

        Returns:
            A :class:`ModerationResponse` containing per-input classification.
        """
        if not self.supports_moderation():
            raise NotImplementedError(
                f"{type(self).__name__} does not support moderation"
            )
        raise NotImplementedError

    async def upload_file(
        self,
        _filename: str,
        _content_b64: str,
        _purpose: str = "assistants",
        _mime_type: str = "application/octet-stream",
        _extra_params: dict[str, Any] | None = None,
    ) -> FileObject:
        """Upload a file to the provider's storage.

        Args:
            filename: Display filename.
            content_b64: Base64-encoded file content.
            purpose: Intended purpose (e.g. ``"assistants"``,
                ``"fine-tune"``, ``"vision"``, ``"batch"``,
                ``"user_data"``, ``"evals"``).
            mime_type: MIME type of the content.
            extra_params: Additional provider-specific parameters.

        Returns:
            A :class:`FileObject` with the provider-assigned id.
        """
        if not self.supports_files():
            raise NotImplementedError(
                f"{type(self).__name__} does not support file uploads"
            )
        raise NotImplementedError

    async def list_files(
        self,
        _purpose: str | None = None,
        _limit: int = 100,
        _after: str | None = None,
        _order: str = "desc",
        _extra_params: dict[str, Any] | None = None,
    ) -> FileListResponse:
        """List files previously uploaded to the provider.

        Args:
            purpose: Optional purpose filter.
            limit: Maximum number of files to return (1-10000).
            after: Cursor for pagination (``file_id`` after which to list).
            order: Sort order (``"asc"`` or ``"desc"``).
            extra_params: Additional provider-specific parameters.

        Returns:
            A :class:`FileListResponse` containing matching files.
        """
        if not self.supports_files():
            raise NotImplementedError(
                f"{type(self).__name__} does not support file listing"
            )
        raise NotImplementedError

    async def retrieve_file(self, _file_id: str) -> FileObject:
        """Fetch metadata for a single uploaded file.

        Args:
            file_id: Provider-assigned file id.

        Returns:
            The matching :class:`FileObject`.
        """
        if not self.supports_files():
            raise NotImplementedError(
                f"{type(self).__name__} does not support file retrieval"
            )
        raise NotImplementedError

    async def delete_file(self, _file_id: str) -> bool:
        """Delete an uploaded file.

        Args:
            file_id: Provider-assigned file id.

        Returns:
            ``True`` if the deletion succeeded.
        """
        if not self.supports_files():
            raise NotImplementedError(
                f"{type(self).__name__} does not support file deletion"
            )
        raise NotImplementedError
