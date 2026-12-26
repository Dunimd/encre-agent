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

"""Disk cache for parsed ``pyproject.toml`` manifests.

Parsing 285+ TOML files on every startup is I/O-bound.  This module
caches the parsed result keyed by file path + mtime, so subsequent
startups skip re-parsing unchanged files entirely.

Cache file location: ``<data_root>/ea_manifest_cache.json`` (resolved through
:func:`encre.paths.get_data_dir`; the harness never hardcodes a host path).

**Performance design**: the on-disk JSON is loaded **once** per process
into an in-memory dict.  All lookups and updates hit the in-memory dict.
The cache is flushed to disk lazily — at most once per process lifetime
or when explicitly requested.  This avoids the O(n²) I/O pattern of
reading+writing the entire JSON file for each of the 285 packages.

Invalidation is per-file mtime-based: if ``pyproject.toml`` was modified
since the cache entry was written, that entry is re-parsed and updated.
"""

from __future__ import annotations

import atexit
import contextlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from encre.capabilities.fs import remove, write_text
from encre.logging_config import get_logger

logger = get_logger("encre.plugins.cache")

_CACHE_FILENAME = "ea_manifest_cache.json"

#: Compact the on-disk mirror once it exceeds this many entries, and keep
#: at most ``_MAX_ENTRIES`` of the freshest surviving entries.
_COMPACT_THRESHOLD = 2000
_MAX_ENTRIES = 4000

#: In-memory cache loaded once per process (lazy init).
_mem_cache: dict[str, Any] | None = None
#: Whether the cache has been modified and needs flushing.
_dirty = False
#: Interpreter exit in progress: skip disk cache flushes entirely.
_SHUTTING_DOWN = False


def _cache_file() -> Path:
    """Resolve the cache file through the single data-root helper."""
    from encre.paths import get_data_dir

    return get_data_dir("cache", _CACHE_FILENAME, ensure=False)


def _ensure_cache_dir() -> None:
    _cache_file().parent.mkdir(parents=True, exist_ok=True)


def _load_cache_once() -> dict[str, Any]:
    """Load the on-disk cache into memory once per process.

    A bloated mirror (test runs leave thousands of dead temp paths behind)
    is compacted right away so the write-back shrinks the file for every
    later startup instead of only at this process's exit.
    """
    global _mem_cache, _dirty
    if _mem_cache is not None:
        return _mem_cache
    try:
        cache_file = _cache_file()
        if cache_file.exists():
            with open(cache_file, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and "entries" in data:
                _mem_cache = data
                entries = data.get("entries", {})
                if len(entries) > _COMPACT_THRESHOLD:
                    data["entries"] = {
                        path: value
                        for path, value in entries.items()
                        if os.path.isdir(os.path.dirname(path))
                    }
                    _dirty = True
                    _flush_cache()
                return _mem_cache
    except Exception as exc:
        logger.debug("Manifest cache load failed, starting empty: %s", exc)
    _mem_cache = {"_version": 1, "_built_at": 0.0, "entries": {}}
    return _mem_cache


def _flush_cache() -> None:
    """Write the in-memory cache to disk if dirty.

    The cache is shared by every path that parses a pyproject (tests point
    it at throwaway temp trees), and it used to grow forever: a 16 MB file
    of long-deleted test paths cost ~160 ms of JSON parsing on every real
    startup.  Large caches are compacted on flush -- entries whose package
    directory no longer exists are dropped, and a hard cap keeps a
    pathological tree from growing without bound.
    """
    global _dirty
    guard = sys.modules.get("encre.sandbox.guard")
    policy_var = getattr(guard, "_POLICY_VAR", None) if guard is not None else None
    if _SHUTTING_DOWN or (policy_var is not None and policy_var.get() is not None):
        return
    if not _dirty or _mem_cache is None:
        return
    try:
        _ensure_cache_dir()
        entries = _mem_cache.get("entries", {})
        if len(entries) > _COMPACT_THRESHOLD:
            entries = {
                path: value
                for path, value in entries.items()
                if os.path.isdir(os.path.dirname(path))
            }
            if len(entries) > _MAX_ENTRIES:
                entries = dict(
                    sorted(
                        entries.items(),
                        key=lambda item: float((item[1] or {}).get("mtime") or 0.0),
                        reverse=True,
                    )[:_MAX_ENTRIES]
                )
            _mem_cache["entries"] = entries
        _mem_cache["_built_at"] = time.time()
        write_text(_cache_file(), json.dumps(_mem_cache, ensure_ascii=False))
        _dirty = False
    except Exception as exc:
        logger.debug("Failed to write manifest cache: %s", exc)


def get_cached_pyproject(path: Path) -> dict[str, Any] | None:
    """Return cached pyproject.toml data if fresh, else None.

    Uses mtime + size to detect staleness (size catches a same-tick
    overwrite that mtime alone would miss).  O(1) in-memory lookup after
    the initial load.
    """
    try:
        st = path.stat()
    except OSError:
        return None
    cache = _load_cache_once()
    entries = cache.get("entries", {})
    entry = entries.get(str(path))
    if (
        isinstance(entry, dict)
        and entry.get("mtime") == st.st_mtime
        and entry.get("size") == st.st_size
    ):
        data = entry.get("data")
        if isinstance(data, dict):
            return data
    return None


def put_cached_pyproject(path: Path, data: dict[str, Any]) -> None:
    """Store a parsed pyproject.toml result in the in-memory cache.

    Marks the cache as dirty; the disk write happens lazily on
    :func:`flush` or at process exit.
    """
    global _dirty
    try:
        st = path.stat()
    except OSError:
        return
    cache = _load_cache_once()
    entries = cache.setdefault("entries", {})
    entries[str(path)] = {"mtime": st.st_mtime, "size": st.st_size, "data": data}
    _dirty = True


def parse_pyproject_cached(path: Path) -> dict[str, Any]:
    """Parse a pyproject.toml with in-memory disk-cache fallback.

    Tries the cache first (O(1) dict lookup); on miss, parses the file
    and stores the result in memory.  Never raises.
    """
    cached = get_cached_pyproject(path)
    if cached is not None:
        return cached
    try:
        import tomllib
    except ModuleNotFoundError:
        try:
            import tomli as tomllib  # type: ignore[no-redef]
        except ImportError:
            tomllib = None  # type: ignore[assignment]
    if tomllib is None:
        return {}
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
        put_cached_pyproject(path, data)
        return data
    except Exception as exc:
        logger.debug("Failed to parse %s: %s", path, exc)
        return {}


def flush() -> None:
    """Flush the in-memory cache to disk."""
    _flush_cache()


def prune_cache(valid_paths: set[Path]) -> int:
    """Remove cache entries for paths not in *valid_paths*."""
    global _dirty
    cache = _load_cache_once()
    entries = cache.get("entries", {})
    valid_strs = {str(p) for p in valid_paths}
    before = len(entries)
    entries = {k: v for k, v in entries.items() if k in valid_strs}
    pruned = before - len(entries)
    if pruned:
        cache["entries"] = entries
        _dirty = True
        _flush_cache()
    return pruned


def invalidate_cached_pyproject(path: Path) -> None:
    """Drop the cache entry for *path* so the next parse re-reads the file.

    The correct way to invalidate: storing an empty dict instead would
    poison the cache (the entry stays mtime-valid and parses as ``{}``,
    silently losing tier/factory metadata on subsequent startups).
    """
    global _dirty
    cache = _load_cache_once()
    entries = cache.get("entries", {})
    key = str(path)
    if key in entries:
        entries.pop(key)
        _dirty = True
        _flush_cache()


def clear_cache() -> None:
    """Delete the cache file and reset the in-memory cache."""
    global _mem_cache, _dirty
    _mem_cache = None
    _dirty = False
    with contextlib.suppress(Exception):
        remove(_cache_file())


def _on_atexit() -> None:
    """Best-effort flush of a dirty cache without logging during shutdown."""
    global _SHUTTING_DOWN, _dirty
    guard = sys.modules.get("encre.sandbox.guard")
    policy_var = getattr(guard, "_POLICY_VAR", None) if guard is not None else None
    in_guard = policy_var is not None and policy_var.get() is not None
    try:
        if _dirty and _mem_cache is not None and not in_guard:
            _ensure_cache_dir()
            write_text(_cache_file(), json.dumps(_mem_cache, ensure_ascii=False))
    except Exception:
        # Never invoke logging handlers or emit stderr noise at teardown.
        _dirty = False
    _dirty = False
    _SHUTTING_DOWN = True


atexit.register(_on_atexit)
