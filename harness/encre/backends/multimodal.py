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

__doc__ = """
Multimodal capability mixin for OpenAI-protocol backends.

The :class:`MultimodalMixin` class implements the full surface of the
OpenAI platform API (images, audio, embeddings, moderation, files, batch,
fine-tuning, realtime, responses) on top of the same ``httpx.AsyncClient``
already used by :class:`encre.backends.openai_sse.OpenAISSEBackend`.

Because the mixin only depends on:

* :attr:`self.api_base_url`  -- the API root (no trailing slash).
* :attr:`self.api_key`        -- the bearer token.
* :attr:`self.model`          -- default model.
* :attr:`self._get_client()`  -- the shared :class:`httpx.AsyncClient`.
* :attr:`self._build_headers()` -- request headers (with auth).

any subclass that provides these (all OpenAI-protocol backends, plus every
:class:`OpenAISSEBackend`-based family) gains multimodal coverage
automatically.

The mixin is additive; every multimodal method starts by checking the
    relevant ``supports_*`` flag and falls back to :class:`NotImplementedError`
    when the feature is not available.
    """

import asyncio
import base64
import inspect
import io
import json
import mimetypes
import os
import re
import time
from functools import lru_cache
from typing import Any
import httpx
from encre.utils.types import (
    AudioResult,
    BatchListResponse,
    BatchObject,
    BatchRequest,
    EmbeddingResponse,
    EmbeddingResult,
    FileListResponse,
    FileObject,
    FineTuneEvent,
    FineTuneHyperparameters,
    FineTuneJob,
    FineTuneJobList,
    ImageGenerationResponse,
    ImageResult,
    ModerationCategory,
    ModerationResponse,
    ModerationResult,
    ProviderFileContent,
    RealtimeSession,
    RealtimeSessionConfig,
    ResponseObject,
)

from ._multimodal_common import (
    IMAGE_EXTENSION_MIMES as IMAGE_EXTENSION_MIMES,
    IMAGE_PART_TYPES as IMAGE_PART_TYPES,
    MULTIMODAL_INPUT_KINDS as MULTIMODAL_INPUT_KINDS,
    PROBE_CHAT_TIMEOUT as PROBE_CHAT_TIMEOUT,
    PROBE_REASONING_TIMEOUT as PROBE_REASONING_TIMEOUT,
    PROBE_TOTAL_TIMEOUT as PROBE_TOTAL_TIMEOUT,
    _ALL_NODES as _ALL_NODES,
    _FILE_URL_PREFIX as _FILE_URL_PREFIX,
    _IMAGE_MAGIC as _IMAGE_MAGIC,
    _ISO_BMFF_AVIF_BRANDS as _ISO_BMFF_AVIF_BRANDS,
    _ISO_BMFF_HEIC_BRANDS as _ISO_BMFF_HEIC_BRANDS,
    _LEVEL_KWARG_KEYS as _LEVEL_KWARG_KEYS,
    _LOG as _LOG,
    _MAX_IMAGES_PER_MESSAGE as _MAX_IMAGES_PER_MESSAGE,
    _MAX_IMAGE_BYTES as _MAX_IMAGE_BYTES,
    _MAX_IMAGE_EDGE as _MAX_IMAGE_EDGE,
    _MAX_MEDIA_BYTES as _MAX_MEDIA_BYTES,
    _MAX_OCR_TEXT_CHARS as _MAX_OCR_TEXT_CHARS,
    _MEDIA_MIME_PREFIXES as _MEDIA_MIME_PREFIXES,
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
    _PROBE_CHAT_TIMEOUT as _PROBE_CHAT_TIMEOUT,
    _PROBE_NODE_TIMEOUT as _PROBE_NODE_TIMEOUT,
    _PROBE_PNG_B64 as _PROBE_PNG_B64,
    _PROBE_REASONING_TIMEOUT as _PROBE_REASONING_TIMEOUT,
    _PROBE_THINKING_BUDGET as _PROBE_THINKING_BUDGET,
    _PROBE_THINKING_MAX_TOKENS as _PROBE_THINKING_MAX_TOKENS,
    _PROBE_TOTAL_TIMEOUT as _PROBE_TOTAL_TIMEOUT,
    _REASONING_LEVEL_CANDIDATES as _REASONING_LEVEL_CANDIDATES,
    _SUPPORTED_IMAGE_MIMES as _SUPPORTED_IMAGE_MIMES,
    _VISION_PROBE_ANSWER as _VISION_PROBE_ANSWER,
    _VISION_PROBE_ANSWER_FORMS as _VISION_PROBE_ANSWER_FORMS,
    _VISION_REFUSAL_MARKERS as _VISION_REFUSAL_MARKERS,
    logger as logger,
)

from ._multimodal_media import (
    ProbeTimeoutError as ProbeTimeoutError,
    _HEIF_REGISTERED as _HEIF_REGISTERED,
    _ProbeTimeoutError as _ProbeTimeoutError,
    _b64_to_bytes as _b64_to_bytes,
    _bytes_to_b64 as _bytes_to_b64,
    _decode_data_url as _decode_data_url,
    _ensure_heif_support as _ensure_heif_support,
    _looks_like_base64 as _looks_like_base64,
    _read_image_data_url as _read_image_data_url,
    _render_non_images as _render_non_images,
    declared_multimodal_kinds as declared_multimodal_kinds,
    describe_image_attachment as describe_image_attachment,
    extract_image_source as extract_image_source,
    extract_image_url as extract_image_url,
    extract_media_source as extract_media_source,
    image_mime_for_path as image_mime_for_path,
    media_kind_of as media_kind_of,
    media_mime_for_attachment as media_mime_for_attachment,
    multimodal_kinds_from_capabilities as multimodal_kinds_from_capabilities,
    normalize_image_payload as normalize_image_payload,
    read_attachment_payload as read_attachment_payload,
    sniff_image_mime as sniff_image_mime,
)

from . import _multimodal_media as _multimodal_media

from ._multimodal_content import (
    _PROBE_PNG_CACHE as _PROBE_PNG_CACHE,
    _VISION_PROBE_CACHE as _VISION_PROBE_CACHE,
    _anthropic_headers as _anthropic_headers,
    _cached_image_data_url as _cached_image_data_url,
    _google_answer_text as _google_answer_text,
    _openai_answer_text as _openai_answer_text,
    _probe_openai_protocol as _probe_openai_protocol,
    _probe_png_b64 as _probe_png_b64,
    _probe_wav_bytes as _probe_wav_bytes,
    _vision_answer_verdict as _vision_answer_verdict,
    _vision_probe_png_b64 as _vision_probe_png_b64,
    build_text_attachments as build_text_attachments,
    build_user_content_blocks as build_user_content_blocks,
    dehydrate_image_paths as dehydrate_image_paths,
    hydrate_image_paths as hydrate_image_paths,
)

from . import _multimodal_content as _multimodal_content

from ._multimodal_probe import (
    _capability_probe as _capability_probe,
    _consume_chat_with_data as _consume_chat_with_data,
    _node_supported as _node_supported,
    _probe_anthropic_nodes as _probe_anthropic_nodes,
    _probe_anthropic_protocol as _probe_anthropic_protocol,
    _probe_common_protocol as _probe_common_protocol,
    _probe_error_verdict as _probe_error_verdict,
    _probe_google_nodes as _probe_google_nodes,
    _probe_google_protocol as _probe_google_protocol,
    _probe_openai_nodes as _probe_openai_nodes,
    _record_multimodal as _record_multimodal,
    _status_verdict as _status_verdict,
    _validate_chat as _validate_chat,
    probe_backend_capabilities as probe_backend_capabilities,
    probe_multimodal_support as probe_multimodal_support,
)

from . import _multimodal_probe as _multimodal_probe

from ._multimodal_generation import (
    _MultimodalGenerationMixin as _MultimodalGenerationMixin,
    _backend_honors_level as _backend_honors_level,
    _probe_common_nodes as _probe_common_nodes,
    probe_reasoning_levels as probe_reasoning_levels,
)

from . import _multimodal_generation as _multimodal_generation

from ._multimodal_services import _MultimodalServicesMixin as _MultimodalServicesMixin, validate_chat as validate_chat

from . import _multimodal_services as _multimodal_services

from ._multimodal_parsers import (
    _MultimodalParsersMixin as _MultimodalParsersMixin,
    _parse_batch_object as _parse_batch_object,
    _parse_file_object as _parse_file_object,
    _parse_fine_tune_job as _parse_fine_tune_job,
    _parse_image_response as _parse_image_response,
    _parse_response_object as _parse_response_object,
)

_b64_to_bytes.__module__ = 'encre.backends.multimodal'
_bytes_to_b64.__module__ = 'encre.backends.multimodal'
_ensure_heif_support.__module__ = 'encre.backends.multimodal'
sniff_image_mime.__module__ = 'encre.backends.multimodal'
_decode_data_url.__module__ = 'encre.backends.multimodal'
_looks_like_base64.__module__ = 'encre.backends.multimodal'
read_attachment_payload.__module__ = 'encre.backends.multimodal'
normalize_image_payload.__module__ = 'encre.backends.multimodal'
image_mime_for_path.__module__ = 'encre.backends.multimodal'
extract_image_source.__module__ = 'encre.backends.multimodal'
extract_image_url.__module__ = 'encre.backends.multimodal'
extract_media_source.__module__ = 'encre.backends.multimodal'
media_mime_for_attachment.__module__ = 'encre.backends.multimodal'
media_kind_of.__module__ = 'encre.backends.multimodal'
declared_multimodal_kinds.__module__ = 'encre.backends.multimodal'
build_user_content_blocks.__module__ = 'encre.backends.multimodal'
_render_non_images.__module__ = 'encre.backends.multimodal'
describe_image_attachment.__module__ = 'encre.backends.multimodal'
build_text_attachments.__module__ = 'encre.backends.multimodal'
_cached_image_data_url.__module__ = 'encre.backends.multimodal'
_read_image_data_url.__module__ = 'encre.backends.multimodal'
dehydrate_image_paths.__module__ = 'encre.backends.multimodal'
hydrate_image_paths.__module__ = 'encre.backends.multimodal'
_probe_png_b64.__module__ = 'encre.backends.multimodal'
_vision_probe_png_b64.__module__ = 'encre.backends.multimodal'
_vision_answer_verdict.__module__ = 'encre.backends.multimodal'
_openai_answer_text.__module__ = 'encre.backends.multimodal'
_google_answer_text.__module__ = 'encre.backends.multimodal'
_ProbeTimeoutError.__module__ = 'encre.backends.multimodal'
_probe_wav_bytes.__module__ = 'encre.backends.multimodal'
_anthropic_headers.__module__ = 'encre.backends.multimodal'
probe_multimodal_support.__module__ = 'encre.backends.multimodal'
_probe_openai_protocol.__module__ = 'encre.backends.multimodal'
_probe_anthropic_protocol.__module__ = 'encre.backends.multimodal'
_probe_google_protocol.__module__ = 'encre.backends.multimodal'
_status_verdict.__module__ = 'encre.backends.multimodal'
_probe_error_verdict.__module__ = 'encre.backends.multimodal'
_node_supported.__module__ = 'encre.backends.multimodal'
_capability_probe.__module__ = 'encre.backends.multimodal'
_validate_chat.__module__ = 'encre.backends.multimodal'
probe_backend_capabilities.__module__ = 'encre.backends.multimodal'
_record_multimodal.__module__ = 'encre.backends.multimodal'
_probe_openai_nodes.__module__ = 'encre.backends.multimodal'
_probe_anthropic_nodes.__module__ = 'encre.backends.multimodal'
_probe_google_nodes.__module__ = 'encre.backends.multimodal'
_consume_chat_with_data.__module__ = 'encre.backends.multimodal'
_probe_common_protocol.__module__ = 'encre.backends.multimodal'
_probe_common_nodes.__module__ = 'encre.backends.multimodal'
_backend_honors_level.__module__ = 'encre.backends.multimodal'
probe_reasoning_levels.__module__ = 'encre.backends.multimodal'
_parse_image_response.__module__ = 'encre.backends.multimodal'
_parse_file_object.__module__ = 'encre.backends.multimodal'
_parse_batch_object.__module__ = 'encre.backends.multimodal'
_parse_fine_tune_job.__module__ = 'encre.backends.multimodal'
_parse_response_object.__module__ = 'encre.backends.multimodal'

class MultimodalMixin(_MultimodalGenerationMixin, _MultimodalServicesMixin, _MultimodalParsersMixin):
    """Mixin providing multimodal implementations for OpenAI-protocol backends.

    Subclasses must expose:

    * ``api_base_url: str``
    * ``api_key: str``
    * ``model: str``
    * ``_get_client() -> httpx.AsyncClient``
    * ``_build_headers() -> dict[str, str]``

    The mixin implements every multimodal method declared on
    :class:`encre.backends.base.BaseBackend` and may be combined freely
    with other mixins (e.g. failover, retry) without further changes.
    """

_multimodal_media._cached_image_data_url = _cached_image_data_url
_multimodal_content._probe_error_verdict = _probe_error_verdict
_multimodal_probe._probe_common_nodes = _probe_common_nodes
_multimodal_generation._parse_file_object = _parse_file_object
_multimodal_generation._parse_image_response = _parse_image_response
_multimodal_services._parse_batch_object = _parse_batch_object
_multimodal_services._parse_file_object = _parse_file_object
_multimodal_services._parse_fine_tune_job = _parse_fine_tune_job
_multimodal_services._parse_response_object = _parse_response_object


_REEXPORTED_IMPORTS = (
    Any,
    AudioResult,
    BatchListResponse,
    BatchObject,
    BatchRequest,
    EmbeddingResponse,
    EmbeddingResult,
    FileListResponse,
    FileObject,
    FineTuneEvent,
    FineTuneHyperparameters,
    FineTuneJob,
    FineTuneJobList,
    ImageGenerationResponse,
    ImageResult,
    ModerationCategory,
    ModerationResponse,
    ModerationResult,
    ProviderFileContent,
    RealtimeSession,
    RealtimeSessionConfig,
    ResponseObject,
    asyncio,
    base64,
    httpx,
    inspect,
    io,
    json,
    lru_cache,
    mimetypes,
    os,
    re,
    time,
)
