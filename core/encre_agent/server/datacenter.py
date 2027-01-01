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

__doc__ = """Authority for data-root statistics and data-center record views.

Encre keeps all state as files under the data root (``data/`` or
``~/.dunimd/encre`` -- no database).  This module is the single place that
inspects that tree, serving the desktop data-center page's data plane over
the unified WebSocket protocol through the
:class:`encre_agent.protocol.handlers.datacenter.DataCenterHandlers` domain:

* ``datacenter_survey`` -> :func:`survey` -- file/byte counts grouped by
  category and module.  This backs the desktop data-center overview page, and
  it counts *files and bytes only*.  The module table is a complete, disjoint
  partition of the data root (:func:`_owner`): every file has one owner, so the
  category sums add up to ``total_bytes`` and ``total_bytes`` equals the real
  size of the data root.  Encrypted stores (``*.enc``) cannot be counted
  record-by-record without decrypting them, which the survey refuses to do:
  every number it reports is directly observable on disk, so the page can never
  display a fabricated count.
* ``datacenter_module`` -> :func:`module_rows` -- the records behind one
  store.  Here the browser stores are deliberately decrypted, because the
  data-center module page is the operator's inspection surface for exactly
  that data and the renderer is not allowed to touch the filesystem itself.

Category and module ids are a wire contract with the renderer's registry
(``desktop/renderer/src/features/datacenter/registry.ts``) and are joined by
id, so renaming one side silently breaks the join rather than failing loudly.
"""

import json
import os
import re
import time
from pathlib import Path
from typing import Any

from encre_agent.paths import get_data_dir
from encre.capabilities.fs import write_bytes
from encre.utils.loop_helpers import tool_call_name
from encre_agent.secure_io import read_json
from encre_agent.firmiana.constants import FIRMIANA_STORE_NAME
from encre_agent.server.session_manager import FIRMIANA_SESSION_ID
from encre_agent.session_inventory import is_autonomy_session_meta, iter_session_records
from encre.logging_config import get_logger

logger = get_logger("encre_agent.server.datacenter")

# Short-lived result caches. The data root is written concurrently by the
# live backend, so the TTL is deliberately brief: these only smooth repeat
# opens within one page visit (page swaps, tab round-trips), never serve a
# stale view across visits. Every cached value remains directly
# observable on disk at generation time.
_CACHE_TTL = 5.0
_survey_cache: tuple[float, dict[str, Any]] | None = None
_session_rows_cache: tuple[float, list[dict[str, Any]]] | None = None
_trace_cache_sig: tuple[str, float, tuple[tuple[str, int], ...]] | None = None
_trace_cache_payload: dict[str, Any] | None = None

# Safety valve: the largest real tree (rollback/) holds ~7.7k entries; a
# hard cap keeps a pathological directory from pinning a worker thread.
_MAX_ENTRIES = 50_000

# Category -> module ids in display order.  Every file under the data root is
# owned by exactly one (category, module); the module ids are a wire contract
# with the renderer's registry
# (``desktop/renderer/src/features/datacenter/registry.ts``).
_CATEGORY_MODULES: dict[str, tuple[str, ...]] = {
    "runtime": (
        "sessions",
        "workspaces",
        "subagents",
        "autohistory",
        "memory",
        "documents",
        "firmiana",
        "runtime_state",
    ),
    "logs": ("runlog", "telemetry", "events", "audit"),
    "browser": (
        "logins",
        "cookies",
        "storage",
        "bookmarks",
        "history",
        "downloads",
    ),
    "system": (
        "keyfile",
        "rollback",
        "safety",
        "device",
        "gateway",
        "cache",
        "config",
        "plugins",
        "plugin_data",
        "plugin_trust",
        "skills",
        "backups",
        "tmp",
        "other",
    ),
}

# Browser stores are one encrypted file each, written by the desktop main
# process.  ``browser/key`` is the browser AES key and belongs with the key
# store; anything else under ``browser/`` falls through to ``system/other``.
_BROWSER_STORE_MODULES: dict[str, str] = {
    "passwords.enc": "logins",
    "cookies.enc": "cookies",
    "localstorage.enc": "storage",
    "bookmarks.enc": "bookmarks",
    "history.enc": "history",
    "downloads.enc": "downloads",
}

# Single-module top-level directories: directory name -> (category, module).
# ``browser/`` and ``telemetry/`` are split per entry in :func:`_owner`; every
# other top-level entry is owned by the module named here, and anything not
# named at all lands in ``system/other``.
_TREE_MODULES: dict[str, tuple[str, str]] = {
    "sessions": ("runtime", "sessions"),
    "workspaces": ("runtime", "workspaces"),
    "sub_agents": ("runtime", "subagents"),
    "execution": ("runtime", "autohistory"),
    "memory": ("runtime", "memory"),
    "documents": ("runtime", "documents"),
    "firmiana": ("runtime", "firmiana"),
    "runtime": ("runtime", "runtime_state"),
    "keys": ("system", "keyfile"),
    "rollback": ("system", "rollback"),
    "safety": ("system", "safety"),
    "device_context": ("system", "device"),
    "gateway": ("system", "gateway"),
    "cache": ("system", "cache"),
    "config": ("system", "config"),
    "plugins": ("system", "plugins"),
    "plugin_data": ("system", "plugin_data"),
    "plugin_trust": ("system", "plugin_trust"),
    "skills": ("system", "skills"),
    "backups": ("system", "backups"),
    "tmp": ("system", "tmp"),
}

# Root-level log files: the active log, its compressed rotation, and the
# timestamped rotated archives (``encre.<stamp>.log.gz``).
_LOG_FILE_RE = re.compile(r"^encre.*\.log(\.gz)?$")


def _owner(rel: str) -> tuple[str, str]:
    """Return the ``(category, module)`` owning one data-root-relative file.

    Ownership is a total function over the whole data root: every path matches
    exactly one rule (first match wins), so no file is counted twice and none
    is silently dropped -- the sum of every module equals the real tree.

    Args:
        rel: File path relative to the data root, ``/``-separated.

    Returns:
        ``(category_id, module_id)``.
    """
    parts = rel.split("/")
    head = parts[0]
    if head == "browser":
        if len(parts) == 2:
            module = _BROWSER_STORE_MODULES.get(parts[1])
            if module:
                return "browser", module
        if rel == "browser/key":
            return "system", "keyfile"
        return "system", "other"
    if head == "telemetry":
        if len(parts) >= 2 and parts[1] in ("events", "audit"):
            return "logs", parts[1]
        return "logs", "telemetry"
    if len(parts) == 1 and _LOG_FILE_RE.match(head):
        return "logs", "runlog"
    owner = _TREE_MODULES.get(head)
    if owner is not None:
        return owner
    return "system", "other"


def survey() -> dict[str, Any]:
    """Scan the data root and return per-category / per-module statistics.

    The result shape is::

        {
          "root": "<data root>",
          "generated_at": 1690000000.0,
          "total_bytes": 123,
          "categories": [
            {"id": "browser", "files": 3, "bytes": 456,
             "modules": [{"id": "cookies", "files": 1, "bytes": 456}, ...]},
            ...
          ]
        }

    Category and module ids correspond to the renderer registry
    (``desktop/renderer/src/features/datacenter/registry.ts``).

    Returns:
        The payload above.  Every file under the data root is owned by exactly
        one module (:func:`_owner`), so ``total_bytes`` is both the sum of the
        category bytes and the real size of the data root.

    Note:
        Runs inside a worker thread off the event loop; see the
        ``asyncio.to_thread`` call in :mod:`encre_agent.server.app`.  Every
        filesystem call here degrades to zero on ``OSError`` because the tree
        is written concurrently by the live backend.  The result is memoized
        for :data:`_CACHE_TTL` seconds: page swaps and tab round-trips inside
        one visit replay the last survey rather than re-walking the whole tree.
    """
    global _survey_cache
    now = time.monotonic()
    if _survey_cache is not None and now - _survey_cache[0] < _CACHE_TTL:
        return _survey_cache[1]
    result = _survey_uncached()
    _survey_cache = (now, result)
    return result


def _survey_uncached() -> dict[str, Any]:
    """Run the uncached scan behind :func:`survey` (same scan, same contract).

    One walk over the data root attributes every file to its single owning
    module (see :func:`_owner`); directory entries are skipped.  ``total_bytes``
    is therefore the exact sum of all files under the data root.
    """
    root = get_data_dir(ensure=False)

    counts: dict[tuple[str, str], list[int]] = {
        (cat_id, mid): [0, 0]
        for cat_id, mods in _CATEGORY_MODULES.items()
        for mid in mods
    }
    files_seen = 0
    stack: list[tuple[Path, str]] = [(root, "")]
    while stack and files_seen < _MAX_ENTRIES:
        directory, prefix = stack.pop()
        try:
            with os.scandir(directory) as it:
                for entry in it:
                    try:
                        rel = f"{prefix}{entry.name}"
                        if entry.is_dir(follow_symlinks=False):
                            stack.append((Path(entry.path), f"{rel}/"))
                        elif entry.is_file(follow_symlinks=False):
                            files_seen += 1
                            slot = counts[_owner(rel)]
                            slot[0] += 1
                            slot[1] += entry.stat(follow_symlinks=False).st_size
                            if files_seen >= _MAX_ENTRIES:
                                break
                    except OSError:
                        continue
        except OSError:
            continue

    categories: list[dict[str, Any]] = []
    grand_total = 0
    for cat_id, mods in _CATEGORY_MODULES.items():
        cat_files = 0
        cat_bytes = 0
        out_modules: list[dict[str, Any]] = []
        for mid in mods:
            files, total = counts[(cat_id, mid)]
            cat_files += files
            cat_bytes += total
            out_modules.append({"id": mid, "files": files, "bytes": total})
        grand_total += cat_bytes
        categories.append(
            {
                "id": cat_id,
                "files": cat_files,
                "bytes": cat_bytes,
                "modules": out_modules,
            }
        )

    return {
        "root": str(root),
        "generated_at": round(time.time(), 1),
        "total_bytes": grand_total,
        "categories": categories,
    }


# ---------------------------------------------------------------------------
# Module rows
# ---------------------------------------------------------------------------

# The browser stores are one encrypted JSON blob each, written by the
# Electron main process (see ``main.ts::encryptCookies``): raw 32-byte AES-256
# key at ``browser/key``, payload laid out as ``iv(16) | tag(16) | ct``.
# Reading them here keeps the data-center page's *entire* data path inside
# core -- the renderer never touches the filesystem, by the architecture rule.

_BROWSER_DIR_NAME = "browser"
_MAX_ROWS = 5_000

# Fixed mask for password-class values.  The real secret stays inside core.
_PASSWORD_MASK = "••••••••"


def _load_browser_key(key_path: Path) -> bytes:
    """Load the browser AES sub-key, healing the file to the shared contract.

    The key file belongs to the **desktop main process** (``main.ts``
    ``getBrowserEncryptionKey``), whose contract is: ``browser/key`` is always
    the *raw* 32-byte AES-256 key.  The main process re-reads the file on
    every save and silently regenerates it when the length is wrong, so this
    side must never rewrite the file into any shape other than that raw key.

    When the file is not 32 bytes it is unwrapped with
    :func:`encre.crypto.decrypt_raw`; if it unwraps to exactly 32 bytes the
    raw key is written back, restoring the contract shape.  Any other shape
    fails closed instead of being treated as a key.

    Args:
        key_path: ``<data root>/browser/key``.

    Returns:
        The 32-byte AES-256 key used for every browser store.

    Raises:
        ValueError: If the unwrapped blob is not exactly 32 bytes.
        Exception: Any unwrap failure from :func:`encre.crypto.decrypt_raw`;
            a wrong key must surface as a hard error rather than a silent
            empty table.
    """
    from encre_agent.crypto import decrypt_raw

    key_bytes = key_path.read_bytes()
    if len(key_bytes) == 32:
        # The contract shape: a raw key, used as-is, never rewritten.
        return key_bytes
    key = decrypt_raw(key_bytes)  # raises on failure -- fail-closed
    if len(key) != 32:
        raise ValueError("browser key file does not unwrap to a 32-byte key")
    # Heal the wrapped shape back to the raw-key contract so the main
    # process finds the key it expects on its next save.
    write_bytes(key_path, key)
    return key


def _load_browser_json(root: Path, filename: str) -> Any:
    """Decrypt one browser ``*.enc`` store and parse its JSON payload.

    Returns ``None`` when the store does not exist yet (these files are
    created on demand -- a missing file is a truthful empty table, not an
    error) or when decryption or parsing fails outright.

    Args:
        root: The data root; stores live under ``root/browser/``.
        filename: Store file name such as ``"cookies.enc"``.

    Returns:
        The decoded JSON object, or ``None`` for an absent or unreadable
        store.  Callers treat ``None`` and any unexpected shape as an empty
        row set.
    """
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    enc_path = root / _BROWSER_DIR_NAME / filename
    if not enc_path.is_file():
        return None
    key_path = root / _BROWSER_DIR_NAME / "key"
    if not key_path.is_file():
        return None
    data = enc_path.read_bytes()
    if len(data) < 33:
        return None
    key = _load_browser_key(key_path)
    # Wire layout used by the desktop main process: iv(16) | tag(16) | ct.
    nonce, tag, ct = data[:16], data[16:32], data[32:]
    plain = AESGCM(key).decrypt(nonce, ct + tag, None)
    return json.loads(plain.decode("utf-8"))


def _rows_for_cookies(root: Path) -> list[dict[str, Any]]:
    """Project the cookie store into presentation rows.

    Mirrors the field set the renderer table renders (name, value, domain,
    expiry epoch seconds, secure/httpOnly flags) and coerces a missing or
    non-numeric ``expirationDate`` to ``0`` so the column always renders.

    Args:
        root: The data root.

    Returns:
        One row per stored cookie, empty when the store is absent or
        malformed.
    """
    data = _load_browser_json(root, "cookies.enc")
    if not isinstance(data, list):
        return []
    out: list[dict[str, Any]] = []
    for c in data:
        if not isinstance(c, dict):
            continue
        exp = c.get("expirationDate")
        out.append(
            {
                "name": c.get("name", ""),
                "value": c.get("value", ""),
                "domain": c.get("domain", ""),
                "expires": float(exp) if isinstance(exp, int | float) else 0,
                "secure": bool(c.get("secure")),
                "httpOnly": bool(c.get("httpOnly")),
            }
        )
    return out


def _rows_for_history(root: Path) -> list[dict[str, Any]]:
    """Project the visit history store into presentation rows.

    The on-disk records use snake_case keys written by the desktop browser
    backend; the wire rows use camelCase to fit the renderer's column model.

    Args:
        root: The data root.

    Returns:
        One row per visit entry, empty when the store is absent.
    """
    data = _load_browser_json(root, "history.enc")
    if not isinstance(data, list):
        return []
    out: list[dict[str, Any]] = []
    for h in data:
        if not isinstance(h, dict):
            continue
        out.append(
            {
                "title": h.get("title", ""),
                "url": h.get("url", ""),
                "visitTime": int(h.get("visit_time", 0)),
                "visitCount": int(h.get("visit_count", 0)),
            }
        )
    return out


def _flatten_bookmark_node(node: Any, folder: str, out: list[dict[str, Any]]) -> None:
    """Depth-first flatten of a Chrome bookmark tree into URL rows.

    Chrome stores bookmarks as a nested tree of folders and URLs; the table
    cannot render that shape, so it is linearised while carrying the
    enclosing folder name for provenance.  Non-dict entries (a hand-edited
    store) are dropped rather than raised.

    Args:
        node: The current tree node.
        folder: Enclosing folder name to stamp onto emitted rows.
        out: Accumulator list that rows are appended to.
    """
    if not isinstance(node, dict):
        return
    if node.get("type") == "url" or (node.get("url") and node.get("type") != "folder"):
        # Chrome records date_added as WebKit microseconds from 1601-01-01.
        raw = node.get("date_added")
        ms = 0
        try:
            ms = int((int(raw) / 1000) - 11_644_473_600_000)
        except (TypeError, ValueError):
            ms = 0
        out.append(
            {
                "name": node.get("name", ""),
                "url": node.get("url", ""),
                "folder": folder,
                "dateAdded": ms,
            }
        )
        return
    name = node.get("name", "")
    child_folder = folder or name
    for child in node.get("children", []) or []:
        _flatten_bookmark_node(child, child_folder, out)


def _rows_for_bookmarks(root: Path) -> list[dict[str, Any]]:
    """Flatten every top-level bookmark root into presentation rows.

    Chrome keeps several parallel roots (bookmark bar, other bookmarks,
    mobile), so all of them are traversed and merged into one flat list; the
    enclosing folder name is what separates them.

    Args:
        root: The data root.

    Returns:
        One row per bookmark URL, empty when the store is absent.
    """
    data = _load_browser_json(root, "bookmarks.enc")
    if not isinstance(data, dict):
        return []
    roots = data.get("roots", {})
    out: list[dict[str, Any]] = []
    for top in roots.values():
        _flatten_bookmark_node(top, "", out)
    return out


def _rows_for_logins(root: Path) -> list[dict[str, Any]]:
    """Login credentials.  Password values are masked *in core*: the real
    secret stays inside the admin boundary."""
    data = _load_browser_json(root, "passwords.enc")
    if not isinstance(data, list):
        return []
    out: list[dict[str, Any]] = []
    for e in data:
        if not isinstance(e, dict):
            continue
        has_pw = bool(e.get("password"))
        out.append(
            {
                "origin": e.get("origin") or e.get("url", ""),
                "username": e.get("username", ""),
                "kind": str(e.get("kind") or "password"),
                "password": _PASSWORD_MASK if has_pw else "",
            }
        )
    return out


def _rows_for_storage(root: Path) -> list[dict[str, Any]]:
    """Project the local-storage store into key/value rows.

    The desktop main process snapshots each origin's own localStorage, so the
    store is normally ``{origin: {key: value}}`` and every row carries the
    origin it came from.  A flat mapping and a list of records are still
    accepted, so a differently shaped store degrades to a visible table
    rather than an empty one.  Values are clipped to 500 characters because
    the page renders them inline in a table cell and a megabyte-sized entry
    would stall the renderer needlessly.

    Args:
        root: The data root.

    Returns:
        ``{"origin", "key", "value"}`` rows, empty when the store is absent
        or has an unrecognised shape.
    """
    data = _load_browser_json(root, "localstorage.enc")
    if isinstance(data, dict):
        rows: list[dict[str, Any]] = []
        for outer_key, outer_value in data.items():
            if isinstance(outer_value, dict):
                for k, v in outer_value.items():
                    rows.append({"origin": str(outer_key), "key": str(k), "value": str(v)[:500]})
            else:
                rows.append({"origin": "", "key": str(outer_key), "value": str(outer_value)[:500]})
        return rows
    if isinstance(data, list):
        return [
            {
                "origin": "",
                "key": str(e.get("key", "")) if isinstance(e, dict) else "",
                "value": json.dumps(e, ensure_ascii=False)[:500] if not isinstance(e, dict) else str(e.get("value", ""))[:500],
            }
            for e in data
        ]
    return []


_BROWSER_ROW_READERS = {
    "logins": _rows_for_logins,
    "cookies": _rows_for_cookies,
    "storage": _rows_for_storage,
    "bookmarks": _rows_for_bookmarks,
    "history": _rows_for_history,
}


# ---------------------------------------------------------------------------
# Session rows
# ---------------------------------------------------------------------------

# Desktop sessions are spread over several stores that all follow the same
# layout (``index.json`` summary table + one directory per session carrying
# an encrypted ``meta.json``): the global tree and one tree per registered
# workspace.  The sessions module page spans all of them so the operator sees
# every conversation the app holds, archived sessions included.
# Which of those directories is a real conversation -- and therefore which of
# them every count in the app includes -- is decided in one place:
# :mod:`encre.session_inventory`.


def _iter_sessions_stores(root: Path) -> Any:
    """Yield every sessions directory that can hold desktop sessions.

    Yield order puts Firmiana's dedicated session namespace first so its
    relocated ``firmiana-main`` / ``autonomy-*`` trees win over any legacy
    copies still sitting in the global store.  Missing stores are skipped --
    an install with no Firmiana data or Workspace workspaces has no rows to
    lose.

    Args:
        root: The data root.

    Yields:
        Existing sessions directory paths.
    """
    yield root / FIRMIANA_STORE_NAME
    yield root / "sessions"
    workspace_root = root / "workspaces"
    try:
        for ws_dir in workspace_root.iterdir():
            if ws_dir.is_dir():
                yield ws_dir / "sessions"
    except OSError:
        pass


def _session_source_fields(source: Any) -> tuple[str, str]:
    """Project a gateway ``SessionSource`` bag into display fields.

    The renderer's channel column already names the platform for adapter
    sessions, so the source column carries the routing identity that
    separates two conversations on the same platform: the chat id.

    Args:
        source: The ``metadata["source"]`` value -- a dict for gateway
            sessions, ``None`` for desktop sessions.

    Returns:
        ``(platform, display)``.  ``platform`` is the bare platform id the
        renderer's badge maps to a label (``""`` for desktop sessions);
        ``display`` is ``"platform:chat_id"``, the raw string form for any
        other shape, and ``""`` when the bag has nothing.
    """
    if isinstance(source, dict):
        platform = str(source.get("platform") or "")
        if not platform:
            return "", ""
        chat_id = str(source.get("chat_id") or "")
        return platform, (f"{platform}:{chat_id}" if chat_id else platform)
    return "", str(source or "")


def _rows_for_sessions(root: Path) -> list[dict[str, Any]]:
    """Project every session store into presentation rows.

    One row per conversation in every store :func:`_iter_sessions_stores`
    yields, **archived sessions included** -- the data center is the
    inspection surface where a hidden session must still be visible.  Which
    directories count as conversations (no empty shells, no
    machine-initiated runs) is decided by
    :func:`encre.session_inventory.iter_session_records` -- the same authority
    behind every other session figure in the app, so the data center can never
    disagree with Settings or the sidebar.

    Fields come primarily from ``meta.json`` (the per-session truth that is
    rewritten on every save); the store's encrypted ``index.json`` is the
    fallback for fields the meta bag lacks.  A directory without a readable
    ``meta.json`` is skipped rather than given a synthetic row: fabricating
    one would put a phantom conversation in a table whose whole contract is
    "directly observable on disk".

    Args:
        root: The data root.

    Returns:
        Rows sorted newest-activity first.  ``channel`` keeps the raw wire
        value (``normal`` / ``workspace`` / platform name) so the
        filter dropdown shows exactly what the store holds.
    """
    rows: list[dict[str, Any]] = []
    for store in _iter_sessions_stores(root):
        for rec in iter_session_records(store, skip_ids=(FIRMIANA_SESSION_ID,)):
            md = rec["meta"]
            idx = rec["index"]
            platform, source_text = _session_source_fields(md.get("source"))
            ws_path = str(md.get("workspace") or idx.get("workspace") or "")
            ws_norm = ws_path.replace("\\", "/").rstrip("/")
            rows.append(
                {
                    "id": rec["id"],
                    "name": rec["name"],
                    "channel": rec["channel"],
                    "source": source_text,
                    "platform": platform,
                    "workspace": ws_norm.rpartition("/")[2],
                    "ws_path": ws_norm,
                    "archived": rec["archived"],
                    "messages": rec["messages"],
                    "created": rec["created"],
                    "updated": rec["updated"],
                }
            )
    rows.sort(key=lambda r: r["updated"], reverse=True)
    return rows


def _sessions_cached(root: Path) -> list[dict[str, Any]]:
    """Every session row, replayed from the TTL cache while it is warm.

    The sessions table and the workspace list read the same projection, so one
    scan of every store's ``meta.json`` serves both pages: opening the
    workspaces module right after the sessions module costs nothing, and the
    two lists can never disagree about what a session holds.

    Args:
        root: The data root.

    Returns:
        The rows :func:`_rows_for_sessions` produced, newest-activity first.
    """
    global _session_rows_cache
    now = time.monotonic()
    if _session_rows_cache is not None and now - _session_rows_cache[0] < _CACHE_TTL:
        return _session_rows_cache[1]
    rows = _rows_for_sessions(root)
    _session_rows_cache = (now, rows)
    return rows


def _rows_for_workspaces(root: Path) -> list[dict[str, Any]]:
    """Project every registered workspace into one session-list row.

    The display name comes from the encrypted workspace registry (the same
    source the sidebar uses), never from the ``workspaces/<id>`` directory name,
    which is a storage key, not a name.  One row per registry entry.

    ``messages`` is how many messages that workspace really holds: the sum over
    the sessions :func:`_rows_for_sessions` accepted, grouped by the workspace
    path it recorded.  That reader drops empty shells and machine-initiated
    runs, so a workspace whose ``sessions`` tree only holds
    never-used directories reports ``0`` -- the figure is messages, never a
    folder count.  ``updated`` is the newest activity among those conversations,
    so a workspace with no conversation sorts last.  ``created`` is the
    registry's own ``created_at`` (the record's own timestamp, not a stat guess).

    Args:
        root: The data root.

    Returns:
        Rows sorted newest-activity first.
    """
    from encre_agent.protocol.handlers.workspace_store import _load_workspaces

    held: dict[str, tuple[int, int]] = {}
    for row in _sessions_cached(root):
        key = str(row.get("ws_path") or "")
        if not key:
            continue
        messages, updated = held.get(key, (0, 0))
        held[key] = (
            messages + int(row.get("messages") or 0),
            max(updated, int(row.get("updated") or 0)),
        )

    rows: list[dict[str, Any]] = []
    for ws in _load_workspaces():
        ws_id = str(ws.get("id") or "")
        if not ws_id:
            continue
        path = str(ws.get("path") or "").replace("\\", "/").rstrip("/")
        messages, updated = held.get(path, (0, 0))
        rows.append(
            {
                "id": ws_id,
                "name": str(ws.get("name") or ws_id),
                "channel": "workspace",
                "source": "",
                "platform": "",
                "workspace": str(ws.get("name") or ws_id),
                "path": path,
                "archived": False,
                "messages": messages,
                "created": int(float(ws.get("created_at") or 0)),
                "updated": updated,
            }
        )
    rows.sort(key=lambda r: r["updated"], reverse=True)
    return rows


# --- sub-agent records ------------------------------------------------------
#
# Sub-agent runs live in their own tree, ``<data>/sub_agents/<sid>/``, holding
# one ``turn_NNNN.json`` per turn and no ``meta.json`` (see
# ``encre.loop.sub_agent``).  So a row's identity is the directory name and its
# task is the first user message of turn 0 -- both read from disk, neither
# synthesised.  Turns are decrypted through the same reader the session trace
# uses (:func:`_read_turn_messages`), so a run the trace can open is a run this
# table counts.

#: A sub-agent directory holds nothing but turn files.
_SUBAGENT_TURN_RE = re.compile(r"^turn_\d{4}\.json$")

#: One-line task text (the leading cell of the table, not a transcript).
_TASK_CLIP = 160

#: Settled result text on an automation row.
_RESULT_CLIP = 240


def _session_names(root: Path) -> dict[str, str]:
    """Map every known session id to its display name.

    The sub-agent and automation records are grouped by the agent or task that
    produced them, and the grouping label is that owner's own name. Reading it
    from the cached session rows costs nothing extra: the sessions module has
    already scanned them, so both surfaces speak one vocabulary.

    Args:
        root: The data root.

    Returns:
        Session id to display name. Missing names are absent, never invented.
    """
    return {
        str(row.get("id") or ""): str(row.get("name") or "")
        for row in _sessions_cached(root)
        if row.get("id")
    }


def _first_user_text(messages: list[dict[str, Any]]) -> str:
    """Return the first user message's text, flattened and clipped.

    Args:
        messages: Decoded messages of one turn file.

    Returns:
        The task line for a table cell, or ``""`` when the turn holds no
        user message (a run that never got past the system prompt).
    """
    for msg in messages:
        if str(msg.get("role") or "") != "user":
            continue
        text = " ".join(_message_text(msg.get("content")).split())
        if text:
            return text[:_TASK_CLIP]
    return ""


def _rows_for_subagents(root: Path) -> list[dict[str, Any]]:
    """Project every persisted sub-agent run into one table row.

    Args:
        root: The data root.

    Returns:
        Rows newest-activity first.  ``messages`` is the real message count
        across the run's turns (``0`` when no turn decodes), ``turns`` the
        number of turn files, ``updated`` the newest turn's mtime.  ``name``
        falls back to the directory name -- the run's own id -- rather than an
        invented label.
    """
    rows: list[dict[str, Any]] = []
    dirs: list[Path] = []
    try:
        with os.scandir(root / "sub_agents") as it:
            for entry in it:
                try:
                    if entry.is_dir(follow_symlinks=False):
                        dirs.append(Path(entry.path))
                except OSError:
                    continue
    except OSError:
        return rows

    names = _session_names(root)
    for directory in dirs:
        try:
            turns = sorted(
                p
                for p in directory.iterdir()
                if p.is_file() and _SUBAGENT_TURN_RE.match(p.name)
            )
        except OSError:
            continue
        meta = read_json(directory / "meta.json") or {}
        md = meta.get("metadata") if isinstance(meta, dict) else None
        md = md if isinstance(md, dict) else {}
        # Machine-initiated runs (the diurnal-autonomy heartbeat, Firmiana's
        # own maintenance) are not delegations from a conversation: they belong
        # to the evolution graph, not to the sub-agent records -- the very rule
        # `encre.session_inventory` applies to the sessions list, reused here so
        # both surfaces exclude the same runs.
        if is_autonomy_session_meta(md):
            continue
        messages = 0
        task = ""
        stamps: list[float] = []
        for index, turn in enumerate(turns):
            decoded = _read_turn_messages(turn)
            messages += len(decoded)
            if index == 0:
                task = _first_user_text(decoded)
            try:
                stamps.append(turn.stat().st_mtime)
            except OSError:
                continue
        # The delegating agent, when the run was saved after the link started
        # being stamped into the session metadata. Runs written before that
        # keep ``owner`` empty -- the page groups them under "unknown", never
        # under a guessed parent.
        owner = str(md.get("parent_session_id") or "")
        rows.append(
            {
                "id": directory.name,
                "name": task or directory.name,
                "messages": messages,
                "turns": len(turns),
                "created": int(min(stamps)) if stamps else 0,
                "updated": int(max(stamps)) if stamps else 0,
                "owner": owner,
                "owner_name": names.get(owner, "") if owner else "",
            }
        )
    rows.sort(key=lambda r: r["updated"], reverse=True)
    return rows


def _rows_for_autohistory(root: Path) -> list[dict[str, Any]]:
    """Project every settled scheduler firing into one automation-history row.

    Automation history is no longer a JSON document: the scheduler settles each
    firing as a ``scheduler_run`` record in the durable execution ledger
    (``<data>/execution/<sha256(execution_id)>.json``) and the automation panel
    projects those records back into rows.  This reader uses that very
    projection (:meth:`encre.scheduler_models.JobExecution.from_record`), so
    the data center cannot disagree with the panel about a run's task name,
    state or result.

    Other execution kinds share the same ledger (DAG runs, task executions), so
    only ``scheduler_run`` records are listed here -- the ledger's file count is
    an upper bound, never this module's row count.

    Args:
        root: The data root.

    Returns:
        Rows newest-firing first.  ``time`` is the firing's start time in epoch
        seconds, ``result`` the settled text clipped for a table cell, and
        ``state`` the record's own label (``COMPLETED`` / ``FAILED`` / ...) --
        the wire value the panel localises, never a translated guess.
    """
    try:
        from encre.execution.kernel import ExecutionKernel
        from encre.scheduler_models import JobExecution
    except Exception:
        logger.warning("datacenter: automation history reader unavailable", exc_info=True)
        return []

    try:
        records = ExecutionKernel(root=str(root / "execution")).list_records()
    except Exception:
        logger.warning("datacenter: failed to read the execution ledger", exc_info=True)
        return []

    rows: list[dict[str, Any]] = []
    for record in records:
        if record.kind != "scheduler_run":
            continue
        entry = JobExecution.from_record(record)
        result = " ".join(str(entry.result or "").split())
        if len(result) > _RESULT_CLIP:
            result = result[:_RESULT_CLIP] + "…"
        rows.append(
            {
                "id": entry.execution_id,
                "name": entry.name or entry.job_id or entry.execution_id,
                "state": entry.state,
                "result": result,
                "time": int(entry.time or 0),
                "job_id": entry.job_id,
                "session_id": entry.session_id or "",
                "fail_count": entry.fail_count,
                # The task a firing belongs to: the job id when the record
                # still names one (it survives the job's deletion), otherwise
                # the stored name, otherwise the record's own id -- so a
                # deleted task still groups its own history together.
                "owner": entry.job_id or entry.name or entry.execution_id,
                "owner_name": entry.name or entry.job_id,
            }
        )
    rows.sort(key=lambda r: r["time"], reverse=True)
    return rows


# ---------------------------------------------------------------------------
# Log rows
# ---------------------------------------------------------------------------
#
# The telemetry subtree is encrypted at rest by the harness FileStore, so the
# readers go through the same storage seam the writers use (``read_json`` /
# ``read_jsonl_lines`` + logical ``storage_key``) instead of decoding bytes
# here.  Every record shown is the real persisted document -- no synthetic rows.

#: How many of the newest session state ledgers the events table inspects.
_EVENT_LEDGER_FILES = 300


def _rows_for_telemetry(root: Path) -> list[dict[str, Any]]:
    """One row per model from ``telemetry/cumulative.json``.

    The cumulative counter is the same document the usage panel reads; the
    table shows the persisted per-model token and cost breakdown.
    """
    try:
        from encre.storage.io import read_json
        from encre.storage.keys import storage_key

        cumulative = read_json(storage_key("telemetry", "cumulative.json"), default={})
    except Exception:
        logger.warning("datacenter: failed to read telemetry cumulative counter", exc_info=True)
        return []
    if not isinstance(cumulative, dict):
        return []
    breakdown = cumulative.get("model_cost_breakdown")
    if not isinstance(breakdown, dict):
        return []
    rows: list[dict[str, Any]] = []
    for model, info in breakdown.items():
        if not isinstance(info, dict):
            continue
        inp = int(info.get("input_tokens") or 0)
        out = int(info.get("output_tokens") or 0)
        cost = float(info.get("cost_usd") or 0.0)
        rows.append(
            {
                "id": str(model),
                "model": str(model),
                "inputTokens": inp,
                "outputTokens": out,
                "cost": f"{cost:.4f}",
            }
        )
    rows.sort(key=lambda r: r["inputTokens"] + r["outputTokens"], reverse=True)
    return rows


def _rows_for_events(root: Path) -> list[dict[str, Any]]:
    """One row per session state ledger under ``telemetry/events/``.

    Reads the newest :data:`_EVENT_LEDGER_FILES` ledgers through the harness
    storage seam and reports the real line count, last event kind and last
    event time of each.
    """
    store_dir = root / "telemetry" / "events"
    try:
        files = sorted(
            (p for p in store_dir.iterdir() if p.is_file() and p.suffix == ".jsonl"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[:_EVENT_LEDGER_FILES]
    except OSError:
        return []
    try:
        from encre.storage.io import read_jsonl_lines
        from encre.storage.keys import storage_key
    except Exception:
        logger.warning("datacenter: event ledger reader unavailable", exc_info=True)
        return []
    rows: list[dict[str, Any]] = []
    for path in files:
        sid = path.name[: -len(".jsonl")]
        try:
            lines = read_jsonl_lines(storage_key("telemetry", "events", path.name))
        except Exception:
            continue
        records = []
        for line in lines:
            if not line.strip():
                continue
            try:
                parsed = json.loads(line)
            except (ValueError, TypeError):
                continue
            if isinstance(parsed, dict):
                records.append(parsed)
        if not records:
            continue
        last = records[-1]
        try:
            updated = int(float(last.get("ts") or 0))
        except (TypeError, ValueError):
            updated = 0
        rows.append(
            {
                "id": sid,
                "session": sid,
                "events": len(records),
                "lastEvent": str(last.get("kind") or ""),
                "updated": updated,
            }
        )
    rows.sort(key=lambda r: r["updated"], reverse=True)
    return rows


def _rows_for_audit(root: Path) -> list[dict[str, Any]]:
    """Read the builtin/plugin tool-call audit stream, newest first."""
    try:
        from encre.storage.io import read_jsonl_lines
        from encre.storage.keys import storage_key

        lines = read_jsonl_lines(
            storage_key("telemetry", "audit", "plugins", "audit.jsonl")
        )
    except Exception:
        logger.warning("datacenter: failed to read the audit stream", exc_info=True)
        return []
    from datetime import datetime

    rows: list[dict[str, Any]] = []
    for idx, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except (ValueError, TypeError):
            continue
        if not isinstance(entry, dict):
            continue
        stamp = entry.get("timestamp") or ""
        try:
            ts = int(datetime.fromisoformat(str(stamp)).timestamp())
        except (ValueError, TypeError, OSError):
            ts = 0
        rows.append(
            {
                "id": str(idx),
                "time": ts,
                "plugin": str(entry.get("plugin") or ""),
                "tool": str(entry.get("tool") or ""),
                "ok": bool(entry.get("ok", False)),
                "durationMs": f"{float(entry.get('duration_ms') or 0.0):.1f}",
            }
        )
    rows.reverse()
    return rows


_ROW_READERS = {
    **_BROWSER_ROW_READERS,
    # The cached reader: the workspaces list projects the very same rows, so
    # one scan serves both pages.
    "sessions": _sessions_cached,
    "workspaces": _rows_for_workspaces,
    "subagents": _rows_for_subagents,
    "autohistory": _rows_for_autohistory,
    "telemetry": _rows_for_telemetry,
    "events": _rows_for_events,
    "audit": _rows_for_audit,
}


def module_rows(module_id: str) -> dict[str, Any]:
    """Serve one module's records for the data-center module page.

    The browser stores, sessions, workspaces, sub-agents, automation history and
    the three telemetry logs readers (events ledgers, cumulative usage, plugin
    audit) have readers; every other module returns ``unsupported: true`` and
    the page keeps its open-folder action until its reader lands.  A missing
    store yields an empty row set -- it is a truthful zero, never fabricated
    data.

    Args:
        module_id: Registry id from the ``datacenter_module`` frame, already
            validated as alphanumeric by the handler in
            :mod:`encre_agent.protocol.handlers.datacenter`.

    Returns:
        ``{"id", "rows", "total", "truncated"}`` for a supported module,
        or ``{"id", "unsupported": True, "rows": [], "total": 0}`` for one
        that has no reader.  ``total`` always counts the full set even when
        ``rows`` is capped at :data:`_MAX_ROWS`, so the UI can show that a
        response is truncated instead of silently losing records.
    """
    root = get_data_dir(ensure=False)
    reader = _ROW_READERS.get(module_id)
    if reader is None:
        return {"id": module_id, "unsupported": True, "rows": [], "total": 0}
    rows = reader(root)
    total = len(rows)
    truncated = total > _MAX_ROWS
    return {
        "id": module_id,
        "rows": rows[:_MAX_ROWS],
        "total": total,
        "truncated": truncated,
    }


# --- session trace (read-only conversation inspector) --------------------
#
# The data-center session list is a table of *stores*; the trace is the
# table of *contents*: every ``turn_NNNN.json`` of one session, served
# verbatim from disk (decrypted in-process like the module route, key never
# leaves the server).  This surface is strictly read-only -- nothing here
# writes, rewrites or reorders anything; the only transformations are length
# clips and image-payload omission, the same redaction class the module
# route applies to passwords.

#: Session ids are uuid-shaped hex/hyphen strings used to build a filesystem
#: path, so any value outside that shape is rejected outright.
_SESSION_ID_RE = re.compile(r"^[0-9a-fA-F][0-9a-zA-Z-]{7,63}$")

#: Presentation clips.  Previews stay summary-sized; the detail payload
#: clips per-field so one huge tool result cannot stall the renderer, and
#: the omission is declared rather than left silent.
_TRACE_CONTENT_CLIP = 100_000

#: The flat event stream's cap and preview width.  One event per message
#: (or per tool call with its result folded in), each carrying a short
#: preview so the renderer paints the whole stream in one response.
_TRACE_EVENT_PREVIEW_CLIP = 100
_TRACE_MAX_EVENTS = 3000

#: A tool result whose text opens with one of these is flagged as a failure
#: *for display only* -- the payload itself is passed through untouched, the
#: flag just saves the operator a read.
# The crash tombstone text harness/session/persistence.py writes for tool
# calls that never completed. It starts with "[" so the Error/Traceback
# prefixes above cannot match it, and those placeholders are excluded from
# the "normal" row classification on purpose.
_CRASH_TOMBSTONE_PREFIX = "[Tool execution was interrupted by a crash"
_TOOL_ERROR_PREFIXES = ("Error", "Traceback (most recent call last)", _CRASH_TOMBSTONE_PREFIX)


def _find_session_dir(root: Path, sid: str) -> Path | None:
    """Locate one session's directory across every sessions store.

    Args:
        root: The data root.
        sid: The validated session id (``_SESSION_ID_RE`` matched by the
            route before this runs).

    Returns:
        The first existing directory named *sid* under any store
        :func:`_iter_sessions_stores` yields, otherwise ``None``.
    """
    candidates: list[Path] = []
    for store in _iter_sessions_stores(root):
        cand = store / sid
        if cand.is_dir() and not cand.is_symlink():
            candidates.append(cand)
    # Firmiana's autonomous runs live under
    # ``<data>/firmiana/<autonomy-...>`` (legacy copies may remain under
    # ``<data>/sub_agents/<autonomy-...>``); prefer whichever directory
    # actually holds persisted turn files instead of stopping at an empty
    # placeholder.
    sub = root / "sub_agents" / sid
    if sub.is_dir() and not sub.is_symlink():
        candidates.append(sub)
    for cand in candidates:
        if (cand / "meta.json").is_file() or any(cand.glob("turn_*.json")):
            return cand
    return candidates[0] if candidates else None


def _read_turn_messages(fpath: Path) -> list[dict[str, Any]]:
    """Read and decode one ``turn_NNNN.json`` file.

    The same read as ``history._build_search_texts``: plaintext when it
    parses as JSON, decrypted otherwise, and one corrupt file yields an
    empty list rather than an exception -- a single bad turn must not break
    the whole trace.

    Args:
        fpath: Path to the turn file.

    Returns:
        The decoded message dicts, or ``[]``.
    """
    try:
        raw = fpath.read_text(encoding="utf-8").strip()
    except OSError:
        return []
    if not raw:
        return []
    if not raw.startswith("["):
        try:
            from encre_agent.crypto import decrypt

            raw = decrypt(raw)
        except Exception:  # corrupt turn -> empty, not raise
            return []
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return []
    return data if isinstance(data, list) else []


def _message_text(content: Any) -> str:
    """Return the plain text of a message body, mirroring the search reader."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def _tool_call_items(msg: dict[str, Any]) -> list[dict[str, Any]]:
    """Project a message's ``tool_calls`` into the trace's wire shape.

    Args:
        msg: The raw message dict.

    Returns:
        One ``{"id", "name", "arguments"}`` per call, in call order.
        ``arguments`` keeps the model's raw string form, clipped at
        :data:`_TRACE_CONTENT_CLIP` with the omission marked.
    """
    out: list[dict[str, Any]] = []
    for tc in msg.get("tool_calls") or []:
        if not isinstance(tc, dict):
            continue
        fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
        args = fn.get("arguments", tc.get("arguments", ""))
        if isinstance(args, str) and len(args) > _TRACE_CONTENT_CLIP:
            args = args[:_TRACE_CONTENT_CLIP] + (f"…[+{len(args) - _TRACE_CONTENT_CLIP} chars omitted]")
        out.append(
            {
                "id": str(tc.get("id") or ""),
                "name": tool_call_name(tc),
                "arguments": args if isinstance(args, str) else json.dumps(args, ensure_ascii=False),
            }
        )
    return out


def _tool_errored(text: str) -> bool:
    """Report the display-only failure flag for a tool result's text."""
    return text.startswith(_TOOL_ERROR_PREFIXES)


def _clip_blocks(content: list[Any]) -> list[dict[str, Any]]:
    """Pass a block-form content list through, minus the heavy payloads.

    Text blocks are clipped; image blocks keep only their type marker -- the
    base64 payload is transport weight the inspector never needs, and the
    ``omitted`` marker states so honestly rather than pretending the block is
    absent.

    Args:
        content: The raw block list.

    Returns:
        The clipped block list.
    """
    blocks: list[dict[str, Any]] = []
    for b in content:
        if not isinstance(b, dict):
            continue
        btype = str(b.get("type") or "unknown")
        if btype == "text":
            text = str(b.get("text") or "")
            blocks.append({"type": "text", "text": text[:_TRACE_CONTENT_CLIP]})
        else:
            blocks.append({"type": btype, "omitted": True})
    return blocks


def _trace_turn_events(turn_index: int, msgs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Project one turn's messages into the trace's flat event stream.

    The stream reads like a network inspector's request log: one row per
    assistant/user/system message, one row per tool call with the paired
    result folded in (matched by ``tool_call_id``).  A result whose call
    lives in an earlier turn file stays a row of its own -- nothing is
    dropped to keep the pairing tidy.

    Args:
        turn_index: The turn file's index (0-based), kept on every event
            so the renderer can fetch the turn's detail for inspection.
        msgs: The decoded messages of the turn file.

    Returns:
        ``msg`` events (role, preview) and ``call`` events (name, args,
        result, start/end timestamps, failure flag), in message order.
    """
    results: dict[str, dict[str, Any]] = {}
    called_ids: set[str] = set()
    for m in msgs:
        if not isinstance(m, dict):
            continue
        if str(m.get("role") or "") == "tool" and m.get("tool_call_id"):
            results[str(m["tool_call_id"])] = m
        elif str(m.get("role") or "") == "assistant":
            for call in _tool_call_items(m):
                called_ids.add(call["id"])

    events: list[dict[str, Any]] = []
    for j, m in enumerate(msgs):
        if not isinstance(m, dict):
            continue
        role = str(m.get("role") or "")
        ts = m.get("created_at") or m.get("timestamp") or 0
        text = _message_text(m.get("content"))
        if role == "assistant":
            if text:
                events.append(
                    {
                        "kind": "msg",
                        "role": "assistant",
                        "turn": turn_index,
                        "step": j + 1,
                        "call": -1,
                        "ts": ts,
                        "end": ts,
                        "preview": text[:_TRACE_EVENT_PREVIEW_CLIP],
                        "error": False,
                    }
                )
            for k, call in enumerate(_tool_call_items(m)):
                res = results.get(call["id"])
                rtext = _message_text(res.get("content")) if isinstance(res, dict) else ""
                rend = (res.get("created_at") or res.get("timestamp") or 0) if isinstance(res, dict) else 0
                events.append(
                    {
                        "kind": "call",
                        "name": call["name"],
                        "turn": turn_index,
                        "step": j + 1,
                        "call": k,
                        "ts": ts,
                        "end": rend,
                        "args": call["arguments"][:_TRACE_EVENT_PREVIEW_CLIP],
                        "result": rtext[:_TRACE_EVENT_PREVIEW_CLIP],
                        "error": _tool_errored(rtext),
                    }
                )
        elif role == "tool":
            tcid = str(m.get("tool_call_id") or "")
            if tcid not in called_ids:
                # Orphaned result -- its call is not in this turn file.
                # It stays visible rather than vanishing silently.
                events.append(
                    {
                        "kind": "msg",
                        "role": "tool",
                        "turn": turn_index,
                        "step": j + 1,
                        "call": -1,
                        "ts": ts,
                        "end": ts,
                        "preview": (text or "")[:_TRACE_EVENT_PREVIEW_CLIP],
                        "error": _tool_errored(text),
                    }
                )
        elif role in ("user", "system"):
            if not text and isinstance(m.get("content"), list):
                kinds = ", ".join(f"[{b.get('type')}]" for b in m["content"] if isinstance(b, dict) and b.get("type") != "text")
                text = kinds
            if text:
                events.append(
                    {
                        "kind": "msg",
                        "role": role,
                        "turn": turn_index,
                        "step": j + 1,
                        "call": -1,
                        "ts": ts,
                        "end": ts,
                        "preview": text[:_TRACE_EVENT_PREVIEW_CLIP],
                        "error": False,
                    }
                )
    return events


def _trace_signature(sid: str, d: Path, turn_files: list[Path]) -> tuple[str, float, tuple[tuple[str, int], ...]]:
    """Build the invalidation signature for one session's cached overview.

    Stat-only: reading ``st_mtime_ns`` of ``meta.json`` and every turn file
    is orders of magnitude cheaper than decrypting all turn payloads, which
    is what a cache miss costs.  Any rewrite of the meta or a turn file
    changes the signature; an unchanged tree replays the cached overview.

    Args:
        sid: The session id (part of the key so two sessions never collide).
        d: The session directory.
        turn_files: The sorted turn files found in ``d``.

    Returns:
        ``(sid, meta_mtime_ns, ((file_name, mtime_ns), ...))``.
    """
    parts: list[tuple[str, int]] = []
    for p in turn_files:
        try:
            parts.append((p.name, p.stat().st_mtime_ns))
        except OSError:
            parts.append((p.name, 0))
    try:
        meta_sig = (d / "meta.json").stat().st_mtime_ns
    except OSError:
        meta_sig = 0.0
    return sid, meta_sig, tuple(parts)


def session_trace(sid: str, turn: int | None = None) -> dict[str, Any]:
    """Serve one session's conversation trace, read-only and verbatim.

    Two modes are served through one wire message (``datacenter_session``):

    * overview (``turn`` omitted) -- the session name plus the flat event
      stream projected from every turn file.
    * detail (``turn`` given) -- every message of that one turn, full body:
      text, block list (image payloads omitted, stated), tool calls with
      the model's raw arguments, and the tool results.

    Args:
        sid: The session id, already validated against
            :data:`_SESSION_ID_RE` by the route.
        turn: The turn index for detail mode, or ``None`` for overview.

    Returns:
        The overview or detail payload.  ``{"id", "error": "not_found"}``
        when the session has no directory; ``{"id", "error": "bad_turn"}``
        when the detail index has no file; ``{"id", "error": "no_turns"}``
        for a session that has a directory but no turn files at all.
    """
    root = get_data_dir(ensure=False)
    d = _find_session_dir(root, sid)
    if d is None:
        return {"id": sid, "error": "not_found"}

    from encre_agent.secure_io import read_json

    meta: dict[str, Any] = {}
    raw_meta = read_json(d / "meta.json")
    if isinstance(raw_meta, dict):
        meta = raw_meta
    md = meta.get("metadata") if isinstance(meta.get("metadata"), dict) else {}
    idx: dict[str, Any] = {}
    raw_idx = read_json(d / "index.json")
    if isinstance(raw_idx, dict):
        idx = raw_idx

    try:
        from encre import is_turn_filename

        turn_files = sorted(
            p for p in d.iterdir()
            if p.is_file() and is_turn_filename(p.name)
        )
    except OSError:
        turn_files = []

    if turn is None:
        global _trace_cache_sig, _trace_cache_payload
        sig = _trace_signature(sid, d, turn_files)
        if _trace_cache_sig is not None and _trace_cache_sig == sig and _trace_cache_payload is not None:
            return _trace_cache_payload
        events: list[dict[str, Any]] = []
        for i, fp in enumerate(turn_files):
            if len(events) >= _TRACE_MAX_EVENTS:
                break
            events.extend(_trace_turn_events(i, _read_turn_messages(fp)))
        payload = {
            "id": sid,
            "name": str(md.get("name") or idx.get("name") or sid[:12]),
            "events": events[:_TRACE_MAX_EVENTS],
            "error": "no_turns" if not turn_files else "",
        }
        _trace_cache_sig = sig
        _trace_cache_payload = payload
        return payload

    if turn < 0 or turn >= len(turn_files):
        return {"id": sid, "error": "bad_turn"}
    msgs = _read_turn_messages(turn_files[turn])
    entries: list[dict[str, Any]] = []
    for m in msgs:
        if not isinstance(m, dict):
            continue
        role = str(m.get("role") or "")
        content = m.get("content")
        text = _message_text(content)
        entry: dict[str, Any] = {
            "role": role,
            "name": str(m.get("name") or ""),
            "tool_call_id": str(m.get("tool_call_id") or ""),
            "ts": m.get("created_at") or m.get("timestamp") or 0,
            "text": text[:_TRACE_CONTENT_CLIP],
            "error": role == "tool" and _tool_errored(text),
            "tool_calls": _tool_call_items(m),
        }
        if isinstance(content, list):
            entry["blocks"] = _clip_blocks(content)
        entries.append(entry)
    return {"id": sid, "turn": turn, "entries": entries}
