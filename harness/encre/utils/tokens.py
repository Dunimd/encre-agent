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

__doc__ = """Shared token estimation using native Rust tokenizer, tiktoken, or fallback."""


import importlib.util
import json
import threading
from collections import OrderedDict
from typing import Any

from encre import native_api as _native_bridge
from encre.logging_config import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Native Rust tokenizer (fastest path)
# ---------------------------------------------------------------------------
_native_count_tokens = _native_bridge.count_tokens
_HAS_NATIVE: bool = _native_bridge.native_available()

# ---------------------------------------------------------------------------
# tiktoken availability (checked once)
# ---------------------------------------------------------------------------
_TIKTOKEN_AVAILABLE: bool = False
_ENCODING_CACHE: dict[str, Any] = {}
#: Guards lazy encoding initialisation so concurrent callers never rebuild
#: the same encoding twice or race on ``_ENCODING_CACHE``.
_TIKTOKEN_INIT_LOCK = threading.Lock()
#: Negative cache: set once when a locally-cached encoding fails to load, so
#: offline / broken-cache machines short-circuit to the heuristic instantly.
_TIKTOKEN_BROKEN = False

_TIKTOKEN_AVAILABLE = importlib.util.find_spec("tiktoken") is not None


# ---------------------------------------------------------------------------
# Default tiktoken encoding
# ---------------------------------------------------------------------------
# The base ships no model -> encoding table.  Estimation uses one encoding
# name unless the compiled Rust tokenizer is available (the primary path).
_DEFAULT_ENCODING = "o200k_base"


def _local_bpe_cache_path(encoding_name: str = _DEFAULT_ENCODING) -> str | None:
    """Return tiktoken's on-disk BPE cache file path if known, else ``None``.

    Mirrors ``tiktoken.load.read_file_cached`` cache directory resolution so
    the hot path can check for a local BPE file with one ``stat`` instead of
    calling ``tiktoken.get_encoding`` (which downloads over HTTP with no
    timeout when the cache is cold).
    """
    import hashlib
    import os
    import tempfile

    try:
        cache_dir = os.environ.get("TIKTOKEN_CACHE_DIR")
        if cache_dir is None:
            cache_dir = os.environ.get("DATA_GYM_CACHE_DIR")
        if cache_dir is None:
            cache_dir = os.path.join(tempfile.gettempdir(), "data-gym-cache")
        if not cache_dir:
            # TIKTOKEN_CACHE_DIR="" disables tiktoken's cache -> never offline-safe.
            return None

        import tiktoken_ext.openai_public as public

        fn = getattr(public, encoding_name, None)
        code = getattr(fn, "__code__", None)
        if code is None:
            return None
        urls = [
            c
            for c in code.co_consts
            if isinstance(c, str) and c.startswith(("http://", "https://"))
        ]
        if not urls:
            return None
        blob_url = next((u for u in urls if u.endswith(".tiktoken")), urls[0])
        key = hashlib.sha1(blob_url.encode()).hexdigest()
        return os.path.join(cache_dir, key)
    except Exception:
        return None


def _local_bpe_cached(encoding_name: str = _DEFAULT_ENCODING) -> bool:
    """True when the encoding's BPE vocabulary is already cached on disk."""
    import os

    path = _local_bpe_cache_path(encoding_name)
    if not path:
        return False
    try:
        return os.path.isfile(path) and os.path.getsize(path) > 0
    except OSError:
        return False


def warmup() -> bool:
    """Explicitly pre-load and cache the tiktoken encoding (non-hot-path API).

    May read from the local BPE cache or, on a connected host, download the
    BPE vocabulary.  Never called implicitly from ``estimate_tokens`` and
    never spawns background threads.  Returns ``True`` when an encoding is
    available afterwards, ``False`` otherwise.
    """
    if not _TIKTOKEN_AVAILABLE:
        return False
    global _TIKTOKEN_BROKEN
    encoding_name = _DEFAULT_ENCODING
    with _TIKTOKEN_INIT_LOCK:
        cached = _ENCODING_CACHE.get(encoding_name)
        if cached is not None:
            return True
        if _TIKTOKEN_BROKEN:
            return False
        try:
            import tiktoken

            enc = tiktoken.get_encoding(encoding_name)
            if enc is None:
                _TIKTOKEN_BROKEN = True
                return False
            _ENCODING_CACHE[encoding_name] = enc
            return True
        except Exception:
            logger.debug("tiktoken warmup failed; char/4 fallback stays active", exc_info=True)
            _TIKTOKEN_BROKEN = True
            return False


def _get_encoding(model: str = "") -> Any:
    """Return the cached tiktoken encoding, or ``None`` for instant fallback.

    Hot-path contract:
      * Never starts threads and never blocks on network downloads.
      * When the BPE file is not already present in tiktoken's local cache,
        returns ``None`` immediately so ``estimate_tokens`` uses ``char/4``.
      * When the local BPE file is cached, initialises the encoding once under
        ``_TIKTOKEN_INIT_LOCK`` (double-checked locking, no duplicate init).
    """
    global _TIKTOKEN_BROKEN
    if not _TIKTOKEN_AVAILABLE or _TIKTOKEN_BROKEN:
        return None

    encoding_name = _DEFAULT_ENCODING
    cached = _ENCODING_CACHE.get(encoding_name)
    if cached is not None:
        return cached

    if not _local_bpe_cached(encoding_name):
        return None

    with _TIKTOKEN_INIT_LOCK:
        if encoding_name in _ENCODING_CACHE:
            return _ENCODING_CACHE[encoding_name]
        if _TIKTOKEN_BROKEN:
            return None
        try:
            import tiktoken

            enc = tiktoken.get_encoding(encoding_name)
            _ENCODING_CACHE[encoding_name] = enc
            if enc is None:
                _TIKTOKEN_BROKEN = True
            return enc
        except Exception:
            _TIKTOKEN_BROKEN = True
            return None


def estimate_tokens(text: str, model: str = "") -> int:
    """Estimate the number of tokens in *text* for the given *model*.

    Priority order: native Rust tokenizer -> tiktoken -> char/4 heuristic.
    *model* is accepted for call-surface symmetry; the base performs no
    model-specific encoding lookup.
    """
    if not text:
        return 0

    if _HAS_NATIVE:
        try:
            # Fastest path: the compiled Rust extension counts tokens natively.
            return _native_count_tokens(text)
        except Exception:
            logger.debug("exception suppressed", exc_info=True)

    if _TIKTOKEN_AVAILABLE:
        enc = _get_encoding(model)
        if enc is not None:
            try:
                return len(enc.encode(text))
            except Exception:
                logger.debug("exception suppressed", exc_info=True)

    # Final fallback: ~4 characters per token is a reasonable English heuristic.
    return len(text) // 4


def _sample_hash(text: str) -> int:
    """Hash of a text's length plus its head and tail.

    Token counts only need a cheap change detector, not a cryptographic one:
    the head/tail sample catches the append/rewrite shapes chat messages take,
    and ``len`` covers everything the sample can misread.
    """
    return hash((len(text), text[:256], text[-256:]))


def _message_token_key(msg: dict[str, Any]) -> tuple[Any, ...]:
    """Cheap fingerprint of every part of ``msg`` the native counter reads.

    The native kernel charges text, content blocks, tool names/arguments and a
    flat per-message overhead — nothing else. So this key is exact: a message
    whose key is unchanged yields the same count, and the list total is simply
    the sum of the per-message counts.
    """
    content = msg.get("content")
    if isinstance(content, str):
        content_key: tuple[Any, ...] = (0, len(content), _sample_hash(content))
    elif isinstance(content, list):
        blocks: list[tuple[Any, ...]] = []
        for block in content:
            if isinstance(block, dict):
                text = block.get("text")
                if isinstance(text, str):
                    blocks.append((1, len(text), _sample_hash(text)))
                else:
                    blocks.append((
                        2,
                        bool(block.get("image_url")),
                        bool(block.get("source")),
                        str(block.get("type", "")),
                    ))
            else:
                blocks.append((3,))
        content_key = (1, tuple(blocks))
    else:
        content_key = (2,)
    calls = msg.get("tool_calls")
    call_key: tuple[Any, ...] = ()
    if isinstance(calls, list) and calls:
        parts: list[tuple[Any, ...]] = []
        for call in calls:
            if not isinstance(call, dict):
                parts.append(("", 0, 0))
                continue
            args = call.get("arguments")
            if isinstance(args, str) and args:
                parts.append((str(call.get("name", "")), len(args), _sample_hash(args)))
            else:
                parts.append((str(call.get("name", "")), 0, 0))
        call_key = tuple(parts)
    return (content_key, call_key)


# Per-message token counts, keyed by the fingerprint above. A turn re-counts
# the SAME history several times (prompt build, usage gauge, compaction
# thresholds); json.dumps over the whole list plus a native walk of every
# message each time was pure repetition once a message has stopped changing.
_MESSAGE_TOKEN_CACHE: OrderedDict[tuple[Any, ...], int] = OrderedDict()
_MESSAGE_TOKEN_CACHE_MAX = 4096


def count_message_tokens(
    messages: list[dict[str, Any]] | None,
    model: str = "",
) -> int:
    """Estimate the total token count for a list of chat messages.

    Delegated to the compiled Encre Agent Core batch kernel, which walks
    content strings, content blocks, and tool calls natively (including
    binary-payload stripping and the flat image-tile charge).  *model* is
    kept for signature compatibility; the native tokenizer is
    model-agnostic.  Returns 0 when *messages* is ``None`` or empty.

    Counts are memoised per message (the kernel's total is exactly the sum of
    its per-message counts), so an unchanged history costs a fingerprint per
    message instead of a full serialisation plus tokenisation.
    """
    if not messages:
        return 0
    native = getattr(_native_bridge, "count_message_tokens", None)
    if native is None:
        # The compiled kernel is optional (source checkouts, stale builds).
        # Degrade to the same estimator chain the rest of the module uses so
        # compaction triggers and the usage gauge keep working instead of
        # raising on every turn.
        return sum(_fallback_message_tokens(m, model) for m in messages)
    if not all(isinstance(m, dict) for m in messages):
        try:
            return int(native(json.dumps(messages)))
        except Exception:
            logger.debug("native batch tokenizer unavailable; falling back", exc_info=True)
            return sum(_fallback_message_tokens(m, model) for m in messages)

    total = 0
    misses: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    for msg in messages:
        key = _message_token_key(msg)
        cached = _MESSAGE_TOKEN_CACHE.get(key)
        if cached is None:
            misses.append((key, msg))
        else:
            _MESSAGE_TOKEN_CACHE.move_to_end(key)
            total += cached
    if not misses:
        return total
    try:
        for key, msg in misses:
            count = int(native(json.dumps([msg])))
            total += count
            _MESSAGE_TOKEN_CACHE[key] = count
    except Exception:
        logger.debug("native batch tokenizer unavailable; falling back", exc_info=True)
        return sum(_fallback_message_tokens(m, model) for m in messages)
    while len(_MESSAGE_TOKEN_CACHE) > _MESSAGE_TOKEN_CACHE_MAX:
        _MESSAGE_TOKEN_CACHE.popitem(last=False)
    return total


def count_conversation_tokens(
    messages: list[dict[str, Any]] | None,
    model: str = "",
) -> int:
    """Count the conversation tokens of a context list, excluding the system prompt.

    The frozen system prompt is persisted as a ``role="system"`` entry inside
    the session message list, but it is accounted for separately everywhere the
    request size is computed: over the wire (OpenAI Responses ``instructions``,
    Anthropic top-level ``system``) and in the usage breakdown
    (``system_prompt_tokens``).  Counting the raw message list therefore
    included the whole system prompt twice.  Every "messages" figure (usage
    gauge, compaction trigger, context budget) must go through this function
    when the system prompt is added alongside it.

    Args:
        messages: Session/model message dicts (may include the system message).
        model: Model name for the shared token estimator.

    Returns:
        Token count of every non-system message; 0 when none remain.
    """
    return count_message_tokens(
        [
            m
            for m in (messages or [])
            if isinstance(m, dict) and str(m.get("role", "")) != "system"
        ],
        model,
    )


def _fallback_message_tokens(msg: dict[str, Any], model: str) -> int:
    """Walk one message with the estimator chain (native -> tiktoken -> chars)."""
    content = msg.get("content", "")
    total = 0
    if isinstance(content, str):
        total += estimate_tokens(content, model)
    elif isinstance(content, list):
        for block in content:
            if isinstance(block, dict):
                total += estimate_tokens(
                    str(block.get("text", block.get("input", ""))), model,
                )
    tool_calls = msg.get("tool_calls")
    if tool_calls:
        try:
            total += estimate_tokens(json.dumps(tool_calls, default=str), model)
        except (TypeError, ValueError):
            total += estimate_tokens(str(tool_calls), model)
    return total + 4  # role/framing overhead


def estimate_message_tokens(msg: dict[str, Any]) -> int:
    """Estimate the token count of a single chat message.

    The strongest estimator that never raises: the native batch kernel
    (multimodal-aware: content blocks, tool calls, image tiles) when the
    compiled extension is present, degrading to the block-walking estimate
    (text blocks, input payloads) otherwise.  Plain string content short-
    circuits through :func:`estimate_tokens`, which already has its own
    native -> tiktoken -> char/4 fallback chain.

    Args:
        msg: One chat message dict (``role``/``content``/``tool_calls``).

    Returns:
        The estimated token count; 0 for empty or exotic content.
    """
    content = msg.get("content", "")
    if isinstance(content, str):
        return estimate_tokens(content)
    if isinstance(content, list):
        if _HAS_NATIVE:
            try:
                return count_message_tokens([msg])
            except Exception:
                logger.debug("native message estimate failed; walking blocks", exc_info=True)
        total = 0
        for block in content:
            if isinstance(block, dict):
                total += estimate_tokens(str(block.get("text", block.get("input", ""))))
        return total
    return 0


def estimate_tokens_simple(text: str) -> int:
    """Estimate tokens with the naive char/4 heuristic (same as old behavior).

    Kept for compatibility with callers that don't care about model-specific
    tokenization but want a single consistent import point.
    """
    return estimate_tokens(text, model="")


def estimate_request_overhead(
    system_prompt: str | None = None,
    tools: list[dict[str, Any]] | None = None,
    model: str = "",
) -> int:
    """Estimate tokens consumed by the fixed parts of an API request.

    Compaction triggers were previously computed from the message list alone,
    ignoring the system prompt and tool schemas that are sent with every
    request.  For memory-heavy agents the system prompt alone can reach tens
    of thousands of tokens, so the compaction threshold fired far too late
    (or never) and the model degraded on an overfull context.  Callers add
    this overhead to their message-token estimate before comparing it
    against the context window.
    """
    total = 0
    if system_prompt:
        total += estimate_tokens(system_prompt, model) + 8
    if tools:
        try:
            total += estimate_tokens(
                json.dumps(tools, ensure_ascii=False, default=str), model
            )
        except Exception:
            total += sum(estimate_tokens(str(tool), model) for tool in tools)
    return total


def is_tiktoken_available() -> bool:
    """Return True if tiktoken is installed and usable."""
    return _TIKTOKEN_AVAILABLE
