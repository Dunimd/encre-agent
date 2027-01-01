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

__doc__ = """Prompt cache and recall framing for :class:`ContextBuilder`.

Split out of :mod:`encre.loop.context` (which re-exports every name here).
The single keyed cache behind every context builder, plus the recall framing
header prepended to non-empty recall bodies.
"""


import hashlib
import json
import re
import threading
import time
from typing import Any


class _CacheMiss:
    """Sentinel returned by :meth:`PromptCache.get` on a miss.

    A dedicated object (not ``None``) because several builders legitimately
    cache falsy values such as ``""``.
    """

    __slots__ = ()

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        return "PromptCache.MISS"


class PromptCache:
    """The single prompt cache behind every :class:`ContextBuilder` builder.

    One implementation replaces the former per-builder
    ``(cache_key, built_at, value)`` tuples: entries live in one dict keyed by
    a hashable ``("namespace", ...)`` key, freshness is delegated to the
    ``cache_fresh`` callback wired from the loop (identical TTL semantics --
    the callback carries its own default TTL), and invalidation is per-key,
    per-namespace or whole-cache.

    Memory profile matches the old single-slot idiom: a stale entry is
    evicted on read, and ``set`` sweeps expired entries once the map grows
    past :attr:`_MAX_ENTRIES_BEFORE_SWEEP`, so high-cardinality keys (e.g.
    recall queries) cannot accumulate unboundedly.

    Thread-safety: the builders are normally driven by the loop task, but a
    ``ContextBuilder`` can also be reached from worker threads (tool
    executors, sub-agents); a lock guards the entry map.  It is uncontended
    on the common path, so the cost is negligible.
    """

    MISS: Any = _CacheMiss()
    # Above this many entries a set() sweeps expired ones (bounds memory for
    # high-cardinality keys while keeping the common path O(1)).
    _MAX_ENTRIES_BEFORE_SWEEP = 128

    def __init__(self, cache_fresh: Any) -> None:
        self._cache_fresh = cache_fresh
        self._entries: dict[Any, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: Any) -> Any:
        """Return the cached value for ``key``, or :attr:`MISS`.

        A hit requires an entry stored under exactly ``key`` whose build
        timestamp still passes the ``cache_fresh`` check.  A stale entry is
        evicted on read (the old single-slot tuples were overwritten in
        place; a keyed map needs explicit eviction to stay bounded).
        """
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return self.MISS
            built_at, value = entry
        if not self._cache_fresh(built_at):
            with self._lock:
                self._entries.pop(key, None)
            return self.MISS
        return value

    def set(self, key: Any, value: Any) -> None:
        """Store ``value`` under ``key``, stamped with the current time."""
        with self._lock:
            self._entries[key] = (time.time(), value)
            if len(self._entries) > self._MAX_ENTRIES_BEFORE_SWEEP:
                self._entries = {k: v for k, v in self._entries.items() if self._cache_fresh(v[0])}

    def invalidate(self, key: Any) -> None:
        """Drop the entry stored under ``key`` (no-op when absent)."""
        with self._lock:
            self._entries.pop(key, None)

    def invalidate_namespace(self, namespace: str) -> None:
        """Drop every entry whose key is a tuple starting with ``namespace``.

        Used where the old single-slot caches were cleared without a key
        available (a freshly injected code index invalidates every
        codebase-context entry regardless of its exact key).
        """
        with self._lock:
            stale = [k for k in self._entries if isinstance(k, tuple) and k and k[0] == namespace]
            for key in stale:
                del self._entries[key]

    def invalidate_all(self) -> None:
        """Drop every entry."""
        with self._lock:
            self._entries.clear()


_RECALL_PREAMBLE = (
    "## Memory Context (automatic, partial)\n"
    "Recalled for this message; not exhaustive. If the turn hinges on prior "
    "context missing here, `memory_search` (and `memory_read` for full entries) "
    "before assuming it was never recorded.\n"
)


def _frame_recall(body: str) -> str:
    """Prepend the recall framing header, but only when there is a body.

    Injected memory reads as authoritative-and-complete unless it says "partial"
    itself -- which is how a model ends up answering from what happened to be on
    screen instead of searching.  An empty recall stays empty: no header, so an
    unpopulated memory system does not advertise itself.
    """
    if not body.strip():
        return body
    return _RECALL_PREAMBLE + body


def _canonical_segment(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


_PROMPT_CACHE_BOUNDARY = "__PROMPT_CACHE_BOUNDARY__"
_HEADING_RE = re.compile(r"(?m)^(#{1,3})\s+(.+?)\s*$")


def _message_content_text(message: Any) -> str:
    """Extract plain text from a canonical message payload."""
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type", "text") == "text":
                text = block.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "\n".join(parts)
    return ""


def _prompt_blocks(text: str) -> list[tuple[str, str, int]]:
    """Split a system prompt into heading/boundary-labelled blocks with offsets."""
    if not text:
        return []
    cuts = sorted(
        {match.start() for match in _HEADING_RE.finditer(text)}
        | {match.start() for match in re.finditer(r"(?m)^__PROMPT_CACHE_BOUNDARY__\s*$", text)}
    )
    if not cuts:
        return [("(body)", text, 0)]
    blocks: list[tuple[str, str, int]] = []
    if cuts[0] > 0:
        preamble = text[: cuts[0]]
        if preamble.strip():
            blocks.append(("(preamble)", preamble, 0))
    for idx, start in enumerate(cuts):
        end = cuts[idx + 1] if idx + 1 < len(cuts) else len(text)
        chunk = text[start:end]
        first_line = chunk.splitlines()[0].strip() if chunk.strip() else ""
        if first_line == _PROMPT_CACHE_BOUNDARY:
            label = _PROMPT_CACHE_BOUNDARY
        elif first_line.startswith("#"):
            label = first_line[:120]
        else:
            label = first_line[:120] or "(body)"
        blocks.append((label, chunk, start))
    return blocks


def _first_changed_system_section(
    previous: str,
    current: str,
) -> tuple[str, int, bool]:
    """Locate the first changed system-prompt block and whether it broke the cache boundary."""
    previous_blocks = _prompt_blocks(previous)
    current_blocks = _prompt_blocks(current)
    boundary = current.find(_PROMPT_CACHE_BOUNDARY)
    for idx in range(max(len(previous_blocks), len(current_blocks))):
        prev_block = previous_blocks[idx] if idx < len(previous_blocks) else None
        cur_block = current_blocks[idx] if idx < len(current_blocks) else None
        if prev_block is None or cur_block is None or prev_block[1] != cur_block[1]:
            label = cur_block[0] if cur_block is not None else (prev_block[0] if prev_block else "")
            offset = cur_block[2] if cur_block is not None else 0
            breached = boundary >= 0 and cur_block is not None and offset < boundary
            return label, idx, breached
    return "", -1, False


def _as_positive_int(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _usage_cache_sources(raw: dict[str, Any]) -> tuple[str, str]:
    """Return the provider field names that supplied cache read/write counts."""
    if not isinstance(raw, dict):
        return "", ""

    read_source = ""
    for key in (
        "cache_read_input_tokens",
        "prompt_cache_hit_tokens",
        "cached_tokens",
        "cache_read_tokens",
        "cacheReadInputTokens",
        "cachedContentTokenCount",
    ):
        if _as_positive_int(raw.get(key)) > 0:
            read_source = key
            break
    if not read_source:
        for detail_key in ("prompt_tokens_details", "input_tokens_details"):
            detail = raw.get(detail_key)
            if isinstance(detail, dict) and _as_positive_int(detail.get("cached_tokens")) > 0:
                read_source = f"{detail_key}.cached_tokens"
                break
    if not read_source:
        timings = raw.get("timings")
        if isinstance(timings, dict) and _as_positive_int(timings.get("cache_n")) > 0:
            read_source = "timings.cache_n"

    write_source = ""
    for key in ("cache_creation_input_tokens", "cache_write_tokens", "cacheWriteInputTokens"):
        if _as_positive_int(raw.get(key)) > 0:
            write_source = key
            break
    if not write_source:
        for detail_key in ("prompt_tokens_details", "input_tokens_details"):
            detail = raw.get(detail_key)
            if not isinstance(detail, dict):
                continue
            for sub_key in ("cache_write_tokens", "cache_creation_input_tokens"):
                if _as_positive_int(detail.get(sub_key)) > 0:
                    write_source = f"{detail_key}.{sub_key}"
                    break
            if write_source:
                break
            creation = detail.get("cache_creation")
            if isinstance(creation, dict) and any(_as_positive_int(v) > 0 for v in creation.values()):
                write_source = f"{detail_key}.cache_creation"
                break
    if not write_source:
        creation = raw.get("cache_creation")
        if isinstance(creation, dict) and any(_as_positive_int(v) > 0 for v in creation.values()):
            write_source = "cache_creation"
    return read_source, write_source


class PromptPrefixDiagnostics:
    """Track byte-level prompt prefixes and provider cache-hit accounting."""

    def __init__(self) -> None:
        self._segments: list[tuple[str, str]] = []
        self._segment_hashes: list[str] = []
        self._system_texts: dict[int, str] = {}
        self._last_diff: dict[str, Any] = {}
        self.requests: int = 0
        self.prompt_tokens_total: int = 0
        self.cache_read_tokens: int = 0
        self.cache_creation_tokens: int = 0

    def _build_segments(
        self,
        messages: list[dict[str, Any]] | None,
        tools: list[dict[str, Any]] | None,
    ) -> tuple[list[tuple[str, str]], list[str]]:
        segments: list[tuple[str, str]] = []
        hashes: list[str] = []
        tool_payload = _canonical_segment(tools or [])
        segments.append(("tools", tool_payload))
        hashes.append(_sha256(tool_payload))
        for idx, message in enumerate(messages or []):
            payload = _canonical_segment(message)
            segments.append((f"message[{idx}]", payload))
            hashes.append(_sha256(payload))
        return segments, hashes

    def before_request(
        self,
        messages: list[dict[str, Any]] | None,
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Fingerprint the outgoing request and locate the first changed segment."""
        segments, hashes = self._build_segments(messages, tools)
        previous = self._segment_hashes
        first_changed = 0
        limit = min(len(previous), len(hashes))
        while first_changed < limit and previous[first_changed] == hashes[first_changed]:
            first_changed += 1
        if not previous:
            changed_kind = "initial"
            stable_hashes = []
        elif first_changed == len(hashes) and first_changed == len(previous):
            changed_kind = "none"
            stable_hashes = hashes
        elif first_changed < len(hashes):
            label = segments[first_changed][0] if first_changed < len(segments) else "unknown"
            if label == "tools":
                changed_kind = "tools"
            elif first_changed >= len(previous):
                changed_kind = "added"
            else:
                changed_kind = "message"
            stable_hashes = hashes[:first_changed]
        else:
            changed_kind = "removed"
            stable_hashes = hashes[:first_changed]

        full_hash = _sha256("\n".join(hashes))
        stable_hash = _sha256("\n".join(stable_hashes)) if stable_hashes else ""
        total_bytes = sum(len(payload.encode("utf-8")) for _, payload in segments)

        current_system_texts = {
            idx: _message_content_text(message)
            for idx, message in enumerate(messages or [])
            if isinstance(message, dict) and message.get("role") == "system"
        }
        first_changed_section = ""
        first_changed_block_index = -1
        cache_boundary_breached = False
        if changed_kind in ("message", "added") and first_changed >= 1:
            message_idx = first_changed - 1
            current_text = current_system_texts.get(message_idx)
            if current_text is not None:
                previous_text = self._system_texts.get(message_idx)
                if previous_text is not None:
                    (
                        first_changed_section,
                        first_changed_block_index,
                        cache_boundary_breached,
                    ) = _first_changed_system_section(previous_text, current_text)
                else:
                    blocks = _prompt_blocks(current_text)
                    if blocks:
                        first_changed_section = blocks[0][0]
                        first_changed_block_index = 0
                        boundary = current_text.find(_PROMPT_CACHE_BOUNDARY)
                        cache_boundary_breached = boundary >= 0 and blocks[0][2] < boundary

        self._segments = segments
        self._segment_hashes = hashes
        self._system_texts = current_system_texts
        diff = {
            "segment_count": len(segments),
            "total_bytes": total_bytes,
            "prefix_hash": full_hash,
            "stable_prefix_hash": stable_hash,
            "stable_segments": len(stable_hashes),
            "first_changed_index": first_changed,
            "changed_kind": changed_kind,
            "tools_changed": changed_kind in ("initial", "tools"),
            "cache_invalidated": changed_kind not in ("none", "initial"),
            "first_changed_label": (
                segments[first_changed][0] if first_changed < len(segments) else ""
            ),
            "first_changed_section": first_changed_section,
            "first_changed_block_index": first_changed_block_index,
            "cache_boundary_breached": cache_boundary_breached,
        }
        self._last_diff = diff
        return dict(diff)

    def record_usage(
        self,
        usage: dict[str, Any] | None,
        *,
        model: str = "",
        turn: int = 0,
    ) -> dict[str, Any]:
        """Account one model response's canonical usage and compute hit rate."""
        raw_usage = usage if isinstance(usage, dict) else {}
        cache_read_source, cache_write_source = _usage_cache_sources(raw_usage)
        canonical: dict[str, Any] = {}
        if isinstance(usage, dict) and usage:
            try:
                from encre.backends.base import normalize_usage

                canonical = normalize_usage(usage)
            except Exception:
                canonical = dict(usage)
        input_total = int(
            canonical.get("input_tokens_total")
            or canonical.get("input_tokens", 0)
            or 0
        )
        cache_read = int(canonical.get("cache_read_input_tokens", 0) or 0)
        cache_creation = int(canonical.get("cache_creation_input_tokens", 0) or 0)
        if not canonical.get("input_tokens_total"):
            input_total = max(
                input_total,
                int(canonical.get("input_tokens", 0) or 0)
                + cache_read
                + cache_creation,
            )
        hit_rate = (cache_read / input_total) if input_total > 0 else 0.0
        if hit_rate > 1.0:
            hit_rate = 1.0
        source_fields = tuple(
            sorted(
                key
                for key in canonical
                if key
                in {
                    "input_tokens",
                    "input_tokens_total",
                    "output_tokens",
                    "total_tokens",
                    "cache_read_input_tokens",
                    "cache_creation_input_tokens",
                }
            )
        )
        self.requests += 1
        self.prompt_tokens_total += max(0, input_total)
        self.cache_read_tokens += max(0, cache_read)
        self.cache_creation_tokens += max(0, cache_creation)
        cumulative_rate = (
            self.cache_read_tokens / self.prompt_tokens_total
            if self.prompt_tokens_total > 0
            else 0.0
        )
        return {
            "turn": int(turn or 0),
            "model": model,
            "prompt_tokens_total": max(0, input_total),
            "cache_read_tokens": max(0, cache_read),
            "cache_creation_tokens": max(0, cache_creation),
            "hit_rate": round(hit_rate, 6),
            "source_fields": source_fields,
            "cache_read_source": cache_read_source,
            "cache_write_source": cache_write_source,
            "prefix": dict(self._last_diff),
            "cumulative": {
                "requests": self.requests,
                "prompt_tokens_total": self.prompt_tokens_total,
                "cache_read_tokens": self.cache_read_tokens,
                "cache_creation_tokens": self.cache_creation_tokens,
                "hit_rate": round(cumulative_rate, 6),
            },
        }

    def reset(self) -> None:
        """Clear prefix history and accumulated usage totals."""
        self._segments = []
        self._segment_hashes = []
        self._system_texts = {}
        self._last_diff = {}
        self.requests = 0
        self.prompt_tokens_total = 0
        self.cache_read_tokens = 0
        self.cache_creation_tokens = 0
