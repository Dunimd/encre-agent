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
from encre.logging_config import get_logger

# Central logger for all multimodal API activity.
logger = _LOG = get_logger("encre.backend.multimodal")


_SUPPORTED_IMAGE_MIMES = frozenset(
    {"image/png", "image/jpeg", "image/webp", "image/gif"}
)


# Extension → declared MIME.  BMP is not accepted by any provider directly,
# but `normalize_image_payload` re-encodes it, so it must still be recognized
# as an image on disk.  SVG is deliberately absent: providers do not render
# it and forwarding it only yields a confusing 400.
IMAGE_EXTENSION_MIMES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".ico": "image/x-icon",
    ".avif": "image/avif",
    ".heic": "image/heic",
    ".heif": "image/heif",
}


# Content-part type markers for image-bearing blocks: OpenAI-style
# ``image_url``, Anthropic-style ``image``, and the Responses API's
# ``input_image``.  Shared so the adaptive layer and the HTTP boundary agree.
IMAGE_PART_TYPES: frozenset[str] = frozenset(
    {"image_url", "image", "input_image"}
)


# Longest allowed side.  Larger images are downscaled: every provider
# re-tiles them anyway, so the extra bytes only inflate the request.
_MAX_IMAGE_EDGE = 1568


# Tightest per-image byte cap (3.75 MB) with a little headroom for
# base64 expansion in JSON bodies.
_MAX_IMAGE_BYTES = 3_400_000


# Non-image media (PDF/audio/video) only travels inline to providers that
# accept it (Gemini takes all three).  The cap is the raw byte budget: base64
# inflates it by ~4/3, so 15 MB stays under Gemini's 20 MB inline request cap.
_MAX_MEDIA_BYTES = 15_000_000


# MIME families carried as a provider-agnostic ``media`` part.
_MEDIA_MIME_PREFIXES = ("audio/", "video/")


# Media families a chat request can carry.  ``image`` is verified live by the
# capability probe; the others are declared per provider because there is no
# cheap universal way to verify them (uploading a real audio/video asset on
# every validation would be slow, expensive and rate-limit prone).
MULTIMODAL_INPUT_KINDS: tuple[str, ...] = ("image", "pdf", "audio", "video")


# Azure deployments reject more than 10 images per request; staying at that
# ceiling keeps the same conversation valid across deployments.
_MAX_IMAGES_PER_MESSAGE = 10


_IMAGE_MAGIC: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)


# HEIC/HEIF is the default iPhone camera format; AVIF is the modern web
# format.  Both are accepted on input and transcoded to PNG/JPEG before they
# reach a provider, because no provider accepts them natively.
_ISO_BMFF_HEIC_BRANDS = frozenset(
    {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"}
)


_ISO_BMFF_AVIF_BRANDS = frozenset({b"avif", b"avis"})


_MAX_OCR_TEXT_CHARS = 4000


_FILE_URL_PREFIX = "file://"


# Tiny valid 1x1 transparent PNG kept as a fallback when Pillow is missing.
_PROBE_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)


_VISION_PROBE_ANSWER = "42"


_VISION_PROBE_ANSWER_FORMS = (
    _VISION_PROBE_ANSWER,
    "fortytwo",
    "forty-two",
    "四十二",
    "四二",
)


# Phrases a model uses when it is text-only or did not receive the image.
# Matching them turns a "200 but blind" answer into a definitive negative.
_VISION_REFUSAL_MARKERS = (
    "cannotsee",
    "can'tsee",
    "cannotview",
    "cannotprocessimage",
    "cannotprocessimages",
    "cannotanalyzeimage",
    "notabletosee",
    "notabletoview",
    "unabletosee",
    "unabletoview",
    "don'tsee",
    "donotsee",
    "noimage",
    "noimages",
    "noimagewas",
    "withoutimage",
    "textonly",
    "text-only",
    "textbased",
    "text-based",
    "doesnotsupportimage",
    "doesnotsupportimages",
    "imagenotprovided",
    "imagewasnotprovided",
    "无法查看",
    "无法看到",
    "看不到",
    "没有图片",
    "未提供图片",
    "纯文本",
    "仅支持文本",
)


# Probe budget.  Validation runs inside a settings dialog that holds one
# WebSocket round trip open, so every probe step has an explicit ceiling:
# an unresponsive endpoint must time out fast instead of stalling the whole
# validation (the previous behaviour let one hanging "hi" request consume
# the client's entire wait window).
_PROBE_NODE_TIMEOUT = 4.0       # single HTTP probe node


_PROBE_CHAT_TIMEOUT = 12.0     # one chat completion (connectivity / level)


_PROBE_REASONING_TIMEOUT = 35.0  # all reasoning levels, inclusive


_PROBE_TOTAL_TIMEOUT = 20.0    # whole capability probe


# Canonical node names recorded per model in ``ModelConfig.capabilities``.
_NODE_CHAT = "chat"


_NODE_RESPONSES = "responses"


_NODE_IMAGES_GENERATION = "images_generation"


_NODE_IMAGES_EDIT = "images_edit"


_NODE_IMAGES_VARIATION = "images_variation"


_NODE_AUDIO_TRANSCRIPTION = "audio_transcription"


_NODE_AUDIO_TRANSLATION = "audio_translation"


_NODE_TEXT_TO_SPEECH = "text_to_speech"


_NODE_VIDEO_GENERATION = "video_generation"


_NODE_DECISIONS = "decisions"


_NODE_RERANK = "rerank"


_NODE_EMBEDDINGS = "embeddings"


_NODE_MODERATION = "moderation"


_NODE_FILES = "files"


_NODE_BATCHES = "batches"


_NODE_FINE_TUNING = "fine_tuning"


_NODE_REALTIME = "realtime"


_NODE_MODELS = "models"


_NODE_MULTIMODAL_INPUT = "multimodal_input"


# All probed nodes (multimodal_input is added only when multimodal is enabled).
_ALL_NODES = (
    _NODE_CHAT,
    _NODE_RESPONSES,
    _NODE_IMAGES_GENERATION,
    _NODE_IMAGES_EDIT,
    _NODE_IMAGES_VARIATION,
    _NODE_AUDIO_TRANSCRIPTION,
    _NODE_AUDIO_TRANSLATION,
    _NODE_TEXT_TO_SPEECH,
    _NODE_VIDEO_GENERATION,
    _NODE_EMBEDDINGS,
    _NODE_MODERATION,
    _NODE_RERANK,
    _NODE_FILES,
    _NODE_BATCHES,
    _NODE_FINE_TUNING,
    _NODE_REALTIME,
    _NODE_DECISIONS,
    _NODE_MODELS,
)


# Candidate reasoning-effort strings seen across providers.  This is a
# PROBE DICTIONARY, not a capability claim: providers change level support
# constantly, so nothing here is trusted until the live endpoint accepts
# it.  Only levels the endpoint actually accepts are reported.
_REASONING_LEVEL_CANDIDATES = ("minimal", "low", "medium", "high", "xhigh", "max")


# Constructor kwarg names through which a backend forwards the reasoning
# level.  Backends that do not map the level into any of these keys have
# no level concept at all (thinking is a plain on/off toggle for them).
_LEVEL_KWARG_KEYS = ("reasoning_effort", "thinking_level", "thinking_effort")


# Thinking probes need a budget window: Anthropic requires
# max_tokens > thinking.budget_tokens, other providers just cap output.
_PROBE_THINKING_BUDGET = 1024


_PROBE_THINKING_MAX_TOKENS = 2048


# Public aliases for host integrations (phase 6.4): capability probing and
# payload validation are part of the supported backend surface.
PROBE_CHAT_TIMEOUT = _PROBE_CHAT_TIMEOUT


PROBE_REASONING_TIMEOUT = _PROBE_REASONING_TIMEOUT


PROBE_TOTAL_TIMEOUT = _PROBE_TOTAL_TIMEOUT
