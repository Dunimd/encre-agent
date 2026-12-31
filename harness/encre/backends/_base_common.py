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

# Standard usage keys copied verbatim when present.  Module-level constant:
# normalize_usage runs at least once per turn per backend, so the key set is
# materialized once at import time instead of being rebuilt on every call.
_USAGE_STANDARD_KEYS = (
    "input_tokens",
    "input_tokens_total",
    "output_tokens",
    "total_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
    "cache_deleted_input_tokens",
)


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


def _append_creation_candidates(
    creation: dict[str, Any], candidates: list[int],
) -> None:
    """Append cache-write counts from a ``cache_creation`` breakdown.

    Anthropic/Kimi/Qwen expose either a scalar ``cache_creation_input_tokens``
    or a TTL breakdown (``ephemeral_5m_input_tokens`` +
    ``ephemeral_1h_input_tokens``).  Prefer the scalar when present; summing
    both would double-count the same write.
    """
    scalar = int(creation.get("cache_creation_input_tokens", 0) or 0)
    if scalar > 0:
        candidates.append(scalar)
        return
    ttl_sum = int(creation.get("ephemeral_5m_input_tokens", 0) or 0) + int(
        creation.get("ephemeral_1h_input_tokens", 0) or 0
    )
    if ttl_sum > 0:
        candidates.append(ttl_sum)


def normalize_usage(
    raw: dict[str, Any] | None,
    *,
    input_excludes_cache: bool = False,
) -> dict[str, Any]:
    """Normalize provider-specific usage fields to the standard key set.

    This is the single canonical usage normalizer for ALL backends.  It maps
    both naming conventions to the standard keys and unifies prompt-cache hit
    reporting under ``cache_read_input_tokens`` so the router's cost tracker
    and telemetry can compute cache hit ratios without provider-specific
    branches:

    * The OpenAI protocol reports ``prompt_tokens`` / ``completion_tokens``
      and cache hits under ``prompt_tokens_details.cached_tokens`` or
      ``input_tokens_details.cached_tokens`` (both are subsets of the prompt
      token count); GPT-5.6+ / Azure / Kimi / Qwen / DeepInfra / OpenRouter
      also report cache writes as ``cache_write_tokens`` or
      ``cache_creation_input_tokens`` inside the same details object.
    * Other OpenAI-compatible providers report cache hits under
      ``prompt_cache_hit_tokens`` (DeepSeek), flat ``cached_tokens``
      (Together / Bedrock OpenAI), ``cache_read_tokens`` (Tencent TokenHub),
      or ``timings.cache_n`` (llama.cpp); writes may be flat
      ``cache_write_tokens``.  Providers such as DeepSeek include several
      alias fields for the *same* hit count in one payload; aliases are
      de-duplicated with ``max`` (never summed), otherwise the hit count
      is double-counted and the derived rate collapses to ~2/3.
    * The Google protocol reports ``promptTokenCount`` /
      ``candidatesTokenCount`` and implicit/explicit-cache hits under
      ``cachedContentTokenCount`` (a subset of ``promptTokenCount``).
    * The Anthropic protocol and Anthropic-compatible relays report
      ``input_tokens`` as the *uncached* input only and report
      ``cache_read_input_tokens`` / ``cache_creation_input_tokens``
      separately; the backend passes ``input_excludes_cache=True`` and
      raw Anthropic payloads are also detected automatically.
    * AWS Bedrock Converse reports ``inputTokens`` / ``outputTokens`` /
      ``totalTokens`` with ``cacheReadInputTokens`` /
      ``cacheWriteInputTokens``; ``inputTokens`` explicitly excludes cache
      reads and writes, so the canonical prompt total adds both.

    Canonical invariants every consumer relies on:

    * ``input_tokens_total`` is the full prompt token count of the request
      (uncached + cache read + cache creation).  It is the only valid
      denominator for a prompt-cache hit rate, so
      ``cache_read_input_tokens / input_tokens_total`` is always within
      ``[0, 1]`` no matter which provider produced the usage.
    * ``input_tokens`` keeps the provider's own input figure.
    * ``total_tokens`` falls back to ``input_tokens_total + output_tokens``
      when the provider does not report one.
    * Normalizing an already-normalized dict is idempotent: the persisted
      ``input_tokens_total`` is copied verbatim and never re-derived.

    Args:
        raw: The provider usage payload (or None).
        input_excludes_cache: ``True`` when the raw ``input_tokens`` figure
            excludes ``cache_read_input_tokens`` and
            ``cache_creation_input_tokens`` (Anthropic Messages protocol).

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
    # AWS Bedrock Converse wire naming -> standard triplet.
    if "inputTokens" in raw:
        out.setdefault("input_tokens", raw["inputTokens"])
    if "outputTokens" in raw:
        out.setdefault("output_tokens", raw["outputTokens"])
    if "totalTokens" in raw:
        out.setdefault("total_tokens", raw["totalTokens"])
    # Every field below is an alias for the SAME cached-prompt count (a
    # DeepSeek payload carries both ``prompt_cache_hit_tokens`` and
    # ``prompt_tokens_details.cached_tokens``), so collect the maximum
    # instead of summing; summing double-counts hits and caps the rate at
    # roughly 2/3 of the real value.
    cached_candidates: list[int] = []
    write_candidates: list[int] = []
    # OpenAI Chat / Responses detail objects.  Providers that charge for
    # cache writes (OpenAI GPT-5.6+, Kimi, Qwen/DashScope, DeepInfra,
    # OpenRouter, Bedrock OpenAI endpoints) report them alongside reads as
    # ``cache_write_tokens`` or ``cache_creation_input_tokens``; Qwen also
    # nests a TTL breakdown under ``cache_creation``.  The scalar and the
    # breakdown describe the same write event, so keep the maximum rather
    # than summing.
    for details_key in ("prompt_tokens_details", "input_tokens_details"):
        details = raw.get(details_key)
        if not isinstance(details, dict):
            continue
        cached_candidates.append(int(details.get("cached_tokens", 0) or 0))
        write_candidates.append(int(details.get("cache_write_tokens", 0) or 0))
        write_candidates.append(
            int(details.get("cache_creation_input_tokens", 0) or 0)
        )
        creation = details.get("cache_creation")
        if isinstance(creation, dict):
            _append_creation_candidates(creation, write_candidates)
    top_creation = raw.get("cache_creation")
    if isinstance(top_creation, dict):
        _append_creation_candidates(top_creation, write_candidates)
    # OpenAI-compatible cache-hit fields:
    # - DeepSeek ``prompt_cache_hit_tokens``
    # - Together AI flat ``cached_tokens``
    # - Tencent TokenHub ``cache_read_tokens``
    # - AWS Bedrock Converse ``cacheReadInputTokens``
    # - Google Gemini ``cachedContentTokenCount`` (subset of promptTokenCount)
    # - llama.cpp timings.cache_n (tokens reused from KV cache)
    cached_candidates.append(int(raw.get("prompt_cache_hit_tokens", 0) or 0))
    cached_candidates.append(int(raw.get("cached_tokens", 0) or 0))
    cached_candidates.append(int(raw.get("cache_read_tokens", 0) or 0))
    cached_candidates.append(int(raw.get("cacheReadInputTokens", 0) or 0))
    cached_candidates.append(int(raw.get("cachedContentTokenCount", 0) or 0))
    timings = raw.get("timings")
    if isinstance(timings, dict):
        cached_candidates.append(int(timings.get("cache_n", 0) or 0))
    cached = max(cached_candidates) if cached_candidates else 0
    if cached > 0:
        out["cache_read_input_tokens"] = max(
            cached, int(out.get("cache_read_input_tokens", 0) or 0)
        )

    # Top-level write aliases: Bedrock OpenAI ``cache_write_tokens``,
    # Tencent TokenHub ``cache_write_tokens``, Bedrock Converse
    # ``cacheWriteInputTokens``, Anthropic ``cache_creation_input_tokens``.
    write_candidates.append(int(raw.get("cache_write_tokens", 0) or 0))
    write_candidates.append(int(raw.get("cacheWriteInputTokens", 0) or 0))
    write_candidates.append(int(out.get("cache_creation_input_tokens", 0) or 0))
    cache_creation = max(write_candidates) if write_candidates else 0
    if cache_creation > 0:
        out["cache_creation_input_tokens"] = cache_creation
    else:
        cache_creation = int(out.get("cache_creation_input_tokens", 0) or 0)

    input_tokens = int(out.get("input_tokens", 0) or 0)
    output_tokens = int(out.get("output_tokens", 0) or 0)
    cache_read = int(out.get("cache_read_input_tokens", 0) or 0)
    raw_openai_inclusive = (
        "prompt_tokens" in raw
        or isinstance(raw.get("prompt_tokens_details"), dict)
        or isinstance(raw.get("input_tokens_details"), dict)
        or "prompt_cache_hit_tokens" in raw
        or "cached_tokens" in raw
        or "cachedContentTokenCount" in raw
    )
    # AWS Bedrock Converse documents inputTokens as excluding both cache
    # reads and cache writes: total input = inputTokens + cacheRead +
    # cacheWrite.  A raw Anthropic Messages payload (native backend or an
    # OpenAI-compatible relay forwarding it verbatim) uses the same
    # uncached-only input_tokens semantics.
    bedrock_exclusive = any(
        key in raw
        for key in ("cacheReadInputTokens", "cacheWriteInputTokens", "cacheDetails")
    )
    anthropic_exclusive = (
        not raw_openai_inclusive
        and "input_tokens" in raw
        and any(
            key in raw
            for key in (
                "cache_read_input_tokens",
                "cache_creation_input_tokens",
                "cache_creation",
            )
        )
    )
    if "input_tokens_total" in out:
        total_input = int(out.get("input_tokens_total", 0) or 0)
    elif (
        input_excludes_cache
        or bedrock_exclusive
        or anthropic_exclusive
        or cache_read > input_tokens
    ):
        total_input = input_tokens + cache_read + cache_creation
    else:
        total_input = input_tokens
    # Degenerate provider payloads that only report cache hits still need a
    # denominator wide enough to hold the hits.
    total_input = max(total_input, cache_read)
    out["input_tokens_total"] = total_input
    if "total_tokens" not in out and (total_input or output_tokens):
        out["total_tokens"] = total_input + output_tokens
    return out
