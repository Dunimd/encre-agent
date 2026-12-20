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


"""Prompt cache and recall framing for :class:`ContextBuilder`.

Split out of :mod:`encre.loop.context` (which re-exports every name here).
The single keyed cache behind every context builder, plus the recall framing
header prepended to non-empty recall bodies.
"""

from __future__ import annotations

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
    "## Memory Context (automatic and partial)\n"
    "\n"
    "What follows was recalled for the current message -- it is not everything "
    "you have stored about it, and an empty or thin recall is not proof that "
    "nothing was recorded. When this turn hinges on prior context that is not "
    "shown here, run `memory_search` (and `memory_read` for a full entry) "
    "before concluding it never got written.\n"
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

