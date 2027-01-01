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
from encre.utils.types import (
    AudioResult,
    DecisionResponse,
    EmbeddingResponse,
    FileListResponse,
    FileObject,
    ImageGenerationResponse,
    ModerationResponse,
    RerankResponse,
    VideoGenerationResponse,
)


class _BaseCapabilitiesMixin:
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

    async def probe_context_window(self) -> int:
        """Resolve the model's real context window, querying provider metadata.

        The default returns :meth:`context_window_size`; protocol backends
        override it to read the live model metadata endpoint first and fall
        back to ``context_window_size()`` when the provider exposes no window.
        """
        return self.context_window_size()

    @staticmethod
    def _extract_context_window(meta: Any) -> int:
        """Extract a positive context-window value from a provider model entry.

        One parser serves every protocol: OpenRouter/OpenAI-compatible/Google
        and Anthropic metadata all use one of the known field spellings.
        """
        if not isinstance(meta, dict):
            return 0
        for container in (
            meta,
            meta.get("top_provider"),
            meta.get("meta"),
            meta.get("architecture"),
        ):
            if not isinstance(container, dict):
                continue
            for key in (
                "context_window",
                "context_length",
                "max_context_length",
                "max_model_len",
                "max_input_tokens",
                "max_input_token_count",
                "input_token_limit",
                "inputTokenLimit",
                "context_size",
                "n_ctx",
                "n_ctx_train",
            ):
                raw = container.get(key)
                try:
                    value = int(raw) if raw is not None else 0
                except (TypeError, ValueError):
                    value = 0
                if value > 0:
                    return value
        return 0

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

    def supports_audio_translation(self) -> bool:
        """Return True if the backend exposes audio translation (English)."""
        return False

    def supports_audio_transcription(self) -> bool:
        """Return True if the backend exposes speech-to-text transcription."""
        return False

    def supports_text_to_speech(self) -> bool:
        """Return True if the backend exposes text-to-speech synthesis."""
        return False

    def supports_video_generation(self) -> bool:
        """Return True if the backend exposes video generation endpoints."""
        return False

    def supports_rerank(self) -> bool:
        """Return True if the backend exposes a rerank endpoint."""
        return False

    def supports_decisions(self) -> bool:
        """Return True if the backend exposes a decision-model endpoint."""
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

    async def transcribe_audio(
        self,
        _audio_b64: str,
        _filename: str = "audio.wav",
        _mime_type: str = "audio/wav",
        _model: str | None = None,
        _language: str | None = None,
        _response_format: str = "json",
        _temperature: float = 0.0,
        _prompt: str | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> AudioResult:
        """Transcribe speech to text in the audio's source language."""
        if not self.supports_audio_transcription():
            raise NotImplementedError(
                f"{type(self).__name__} does not support audio transcription"
            )
        raise NotImplementedError

    async def create_speech(
        self,
        _input: str,
        _model: str | None = None,
        _voice: str = "alloy",
        _response_format: str = "mp3",
        _speed: float = 1.0,
        _instructions: str | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> AudioResult:
        """Synthesise speech from text."""
        if not self.supports_text_to_speech():
            raise NotImplementedError(
                f"{type(self).__name__} does not support text-to-speech"
            )
        raise NotImplementedError

    async def generate_video(
        self,
        _prompt: str,
        _model: str | None = None,
        _image_b64: str | None = None,
        _image_mime_type: str = "image/png",
        _size: str | None = None,
        _seconds: int | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> VideoGenerationResponse:
        """Start a video generation job and return its job descriptor."""
        if not self.supports_video_generation():
            raise NotImplementedError(
                f"{type(self).__name__} does not support video generation"
            )
        raise NotImplementedError

    async def retrieve_video(
        self,
        _video_id: str,
        _model: str | None = None,
        _download: bool = True,
        _extra_params: dict[str, Any] | None = None,
    ) -> VideoGenerationResponse:
        """Poll a video job/operation and optionally download finished videos."""
        if not self.supports_video_generation():
            raise NotImplementedError(
                f"{type(self).__name__} does not support video generation"
            )
        raise NotImplementedError

    async def rerank(
        self,
        _query: str,
        _documents: list[str],
        _model: str | None = None,
        _top_n: int | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> RerankResponse:
        """Rerank documents by relevance to a query."""
        if not self.supports_rerank():
            raise NotImplementedError(
                f"{type(self).__name__} does not support reranking"
            )
        raise NotImplementedError

    async def create_decision(
        self,
        _state: str,
        _questions: list[dict[str, Any]],
        _model: str | None = None,
        _images: list[str] | None = None,
        _keep_alive: Any = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> DecisionResponse:
        """Evaluate typed questions against state (decision models)."""
        if not self.supports_decisions():
            raise NotImplementedError(
                f"{type(self).__name__} does not support decision models"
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
