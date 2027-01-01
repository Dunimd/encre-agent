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

__doc__ = """HTTP admin surface for the running Encre server process.

This module is the non-WebSocket half of the server.  :func:`handle_admin` is
invoked by the ``process_request`` hook installed in
:func:`encre_agent.server.app.EncreServer.start`, on the same port and interface as
the agent WebSocket, and returns an HTTP response before any upgrade happens.
Everything here is JSON in and JSON out, and everything here is meant to be
consumed by the local Encre Agent Desktop rather than by the network at large.

The routes fall into three groups:

* read-only operational data -- ``/health``, ``/`` , ``/doctor`` , ``/config``,
  ``/sessions``, ``/stats``;
* server-wide control -- ``/sessions/<id>/cancel`` and ``/reload``;
* workspace git operations -- ``/git/status``, ``/git/init``, ``/git/diff``,
  ``/git/commit``, ``/git/push``, ``/git/pull``, ``/git/behind``, ``/git/pr``,
  ``/git/branches``, ``/git/branch/switch``, ``/git/stage``, ``/git/unstage``,
  ``/git/discard``, ``/git/fetch``, ``/git/undo-commit``, ``/git/remotes``,
  ``/git/remote/add``, ``/git/tags``, ``/git/tag/create``, ``/git/stash``,
  ``/git/clone`` and ``/git/worktree/*``.

Two protections are enforced in :func:`handle_admin` itself, before any route
is reached, because the port is bound on ``localhost`` and therefore reachable
by anything else running on the machine:

* :func:`_origin_is_local` rejects cross-site browser requests (drive-by CSRF
  and CORS-based secret reads).  Legitimate callers come from the Node main
  process, which sends no ``Origin`` header.
* :func:`_redact_secrets` masks credential-shaped values before any config
  payload crosses the boundary.

Concurrency: :mod:`encre_agent.server.app` offloads this whole function to a worker
thread via ``asyncio.to_thread`` because the git routes shell out with timeouts
of up to 60 seconds.  Anything here that touches an asyncio primitive must
therefore marshal back onto the loop explicitly -- see the cancel route.

Public API:
    * :func:`handle_admin` -- the single route dispatch entry point.

Also imported for the handshake gate in :mod:`encre_agent.server.app`:
    * :func:`_origin_is_local`
"""


import json
import os
import platform
import sys
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

from encre.capabilities.process import create_subprocess_run

from encre.logging_config import get_logger
from encre_agent.server.session_manager import (
    ZOMBIE_SILENCE_SECONDS,
    SessionManager,
)

logger = get_logger(__name__)

_start_time = time.time()

#: Hosts treated as local.  Requests whose ``Origin`` header names any other
#: host come from a browser page (drive-by CSRF / CORS reading) and are
#: rejected.  The Encre Agent Desktop calls these endpoints from the Node main
#: process, which never sends an ``Origin`` header.
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}

#: Substrings (lowercase) of config keys whose values must never leave the
#: process in plaintext through the admin API.
_SECRET_MARKERS = ("api_key", "token", "secret", "password")


def _doctor_report() -> dict[str, Any]:
    """Build a read-only health report for the running product service.

    Checks the runtime version, data/log directory access, native kernel
    availability, configuration-store readability, and installed plugin
    directory.  Every check has ``id``, ``status`` (``ok``/``warn``/``fail``)
    and a concise human-readable ``detail``; no secret values are included.
    """
    from encre import __version__ as agent_version
    from encre.native_api import native_available
    from encre_agent.paths import get_data_dir, get_log_file

    checks: list[dict[str, Any]] = []

    def add(check_id: str, status: str, detail: str) -> None:
        checks.append({"id": check_id, "status": status, "detail": detail})

    python_ok = sys.version_info >= (3, 11)
    add("python", "ok" if python_ok else "fail", platform.python_version())

    data_root = get_data_dir(ensure=False)
    try:
        if data_root.exists():
            writable = data_root.is_dir() and os.access(data_root, os.W_OK)
            add("data_dir", "ok" if writable else "fail", str(data_root))
        else:
            parent = data_root.parent
            parent_ok = parent.exists() and os.access(parent, os.W_OK)
            add(
                "data_dir",
                "warn" if parent_ok else "fail",
                f"{data_root} (not created yet)",
            )
    except OSError as exc:
        add("data_dir", "fail", f"{data_root}: {type(exc).__name__}")

    log_file = get_log_file()
    try:
        if log_file.exists():
            readable = log_file.is_file() and os.access(log_file, os.R_OK)
            add("logs", "ok" if readable else "fail", str(log_file))
        else:
            add("logs", "warn", f"{log_file} (no log file yet)")
    except OSError as exc:
        add("logs", "fail", f"{log_file}: {type(exc).__name__}")

    native_ok = bool(native_available())
    add("native", "ok" if native_ok else "warn", "available" if native_ok else "not loaded")

    try:
        from encre import config_store

        loaded = config_store.load_config()
        add("config_store", "ok" if isinstance(loaded, dict) else "warn", "loaded")
    except Exception as exc:  # noqa: BLE001 - doctor reports every failure
        add("config_store", "fail", f"{type(exc).__name__}: {exc}")

    plugins_root = get_data_dir("plugins", ensure=False)
    try:
        if plugins_root.is_dir():
            count = sum(1 for entry in plugins_root.iterdir() if entry.is_dir())
            add("plugins", "ok", f"{count} installed")
        else:
            add("plugins", "warn", f"{plugins_root} (not created yet)")
    except OSError as exc:
        add("plugins", "fail", f"{plugins_root}: {type(exc).__name__}")

    if any(c["status"] == "fail" for c in checks):
        overall = "error"
    elif any(c["status"] == "warn" for c in checks):
        overall = "degraded"
    else:
        overall = "ok"
    return {
        "status": overall,
        "version": agent_version,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "checks": checks,
    }


def _redact_secrets(data: Any) -> Any:
    """Recursively mask secret-shaped values in a config dict.

    The key name decides, not the value: any key whose lowercased name
    contains one of :data:`_SECRET_MARKERS` is treated as a credential.
    Matching on the value would be guessable and would miss an empty-string
    key that still identifies a credential slot.

    Scalar strings are replaced outright.  Lists are walked element-wise so a
    ``tokens: [t1, t2]`` field is fully masked instead of being dropped or
    left as a marker string that breaks a caller expecting a list.  Values
    under a secret key that are not strings or lists (numbers, booleans,
    ``None``) pass through unchanged -- they carry no secret material.

    Args:
        data: Any nested dict/list/scalar structure, typically the decoded
            configuration from :mod:`encre.config_store`.

    Returns:
        A new structure of identical shape with secret values masked.  The
        input is never mutated, which matters because the caller may hold
        the only decoded copy in memory.
    """
    if isinstance(data, dict):
        out = {}
        for k, v in data.items():
            lk = str(k).lower()
            if any(m in lk for m in _SECRET_MARKERS):
                if isinstance(v, str) and v:
                    out[k] = "***"
                elif isinstance(v, list):
                    out[k] = ["***" if isinstance(i, str) and i else i for i in v]
                else:
                    out[k] = v
            else:
                out[k] = _redact_secrets(v)
        return out
    if isinstance(data, list):
        return [_redact_secrets(i) for i in data]
    return data


def _origin_is_local(request_headers: Any) -> bool:
    """Report whether the request is not a cross-site browser request.

    Node (Electron main) requests carry no ``Origin`` header at all; browser
    pages always do.  Any ``Origin`` that is not one of the loopback hosts is
    treated as a drive-by attempt and rejected.

    The function is deliberately permissive in the missing-data case: a
    header mapping that cannot be read, an empty origin, or the literal
    ``"null"`` (opaque origins from ``file://`` and ``data://`` documents,
    which is how the desktop renderer itself connects) all pass.  Only a
    parseable ``http``/``https`` origin naming a foreign host fails.  That
    ordering keeps a header-object type mismatch from locking the machine out
    of its own server.

    Args:
        request_headers: The ASGI-style scope headers, mapping names to
            values, or ``None`` when the caller did not pass any.

    Returns:
        ``True`` when the request may proceed.
    """
    if request_headers is None:
        return True
    try:
        origin = request_headers.get("Origin")
    except Exception:
        return True
    if not origin or origin == "null":
        return True
    parsed = urlparse(origin)
    if parsed.scheme not in ("http", "https"):
        return True  # custom or desktop-app schemes
    return (parsed.hostname or "").lower() in _LOCAL_HOSTS


def _json_response(data: dict[str, Any], status: int = 200) -> tuple[int, str, list[tuple[str, str]]]:
    """Serialize *data* as a JSON HTTP response tuple.

    Every route in this module returns the same ``(status, body, headers)``
    shape so :mod:`encre_agent.server.app` can apply one uniform normalization
    (encoding the body, converting the header list) no matter which route
    produced it.

    Args:
        data: JSON-serializable payload.
        status: HTTP status code.

    Returns:
        The response tuple.

    Note:
        No ``Access-Control-Allow-Origin`` header is emitted: cross-origin
        browser reads are never legitimate for these local admin endpoints
        (and are blocked upstream by the Origin check in handle_admin).
        Without the header the browser enforces the default deny.
    """
    body = json.dumps(data, ensure_ascii=False, indent=2)
    # No Access-Control-Allow-Origin: cross-origin browser reads are never
    # legitimate for these local admin endpoints (and are blocked upstream
    # by the Origin check in handle_admin).
    headers = [("Content-Type", "application/json")]
    return status, body, headers


def handle_admin(path: str, manager: SessionManager, request_headers: Any = None) -> tuple[int, str, list[tuple[str, str]]] | None:
    """Route one admin HTTP path to its handler.

    This is the entire routing table: a flat chain of ``base_path ==``
    comparisons, each returning a complete response.  A flat chain keeps the
    protocol readable end to end -- every route's exact path, query contract
    and error status is visible in one place -- and short-circuits so a
    request never runs more work than the first matching route.

    The function may execute in a worker thread (see the module docstring),
    so it never awaits and never touches an asyncio primitive directly.

    Args:
        path: The raw request target, including its query string.
        manager: The server's session manager, the source of truth for
            session state, counts and cancellation.
        request_headers: Request headers, used only for the origin check.

    Returns:
        ``(status, body, headers)`` for a matched route, or ``None`` for an
        unknown path.  ``None`` is meaningful: the caller is responsible for
        turning it into a 404, which lets it also try the plugin route
        fallback before giving up.

    Raises:
        Exception: ``json.dumps`` failures or a broken session manager would
            propagate; the caller in :mod:`encre_agent.server.app` is expected to
            treat any raise as a 500-class failure.
    """
    if not _origin_is_local(request_headers):
        return (403, json.dumps({"error": "cross-origin requests are not allowed"}), [("Content-Type", "application/json")])

    parsed = urlparse(path)
    base_path = parsed.path
    # Evolution model overrides must name an explicit model; blank values are
    # still parsed so the config route can normalize them consistently.
    query = parse_qs(parsed.query, keep_blank_values=base_path == "/evolution/config")

    if base_path == "/health" or base_path == "/":
        # Liveness probe.  ``active_sessions`` is a snapshot, not a count of
        # in-flight turns; the desktop main process polls this to decide
        # whether the backend it launched is worth talking to.
        uptime = time.time() - _start_time
        return _json_response(
            {
                "status": "ok",
                "uptime_seconds": round(uptime, 1),
                "active_sessions": manager.active_count,
            }
        )

    if base_path == "/doctor":
        return _json_response(_doctor_report())

    if base_path == "/config":
        # The configuration is split across encrypted JSON files under
        # <data_dir>/config/ -- read it through the store.  Loading the
        # monolithic encrypted blob directly always raised and returned "{}"
        # no matter what was configured, so the store is the only path.
        from encre import config_store

        return _json_response(_redact_secrets(config_store.load_config()))

    if base_path == "/reload":
        # Write-side counterpart of ``/config``: re-read the configuration from
        # the store and put it into force on the live sessions, without a
        # restart.  The store is what the settings UI writes, so this is the
        # "apply the settings I just saved" action.
        #
        # A turn in flight streams through its session's backend and
        # collaborators, so reloading that session would tear the stream down:
        # those sessions are skipped and reported as skipped rather than
        # silently ignored, so the caller can retry once the turn ends.
        from encre import EncreConfig

        try:
            fresh = EncreConfig.from_file()
        except Exception as exc:
            return _json_response(
                {"error": f"could not load configuration: {exc}"},
                500,
            )

        reloaded: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        for info in manager.iter_sessions():
            # The reload entry point lives on the session's agent loop, not on
            # the agent itself, because the loop owns the live backend and
            # collaborator set being replaced.
            reload_fn = getattr(getattr(info.agent, "loop", None), "reload", None)
            if not callable(reload_fn):
                skipped.append(
                    {
                        "session_id": info.session_id,
                        "reason": "no reloadable loop",
                    }
                )
                continue
            if manager.is_execution_live(info.session_id):
                skipped.append(
                    {
                        "session_id": info.session_id,
                        "reason": "turn in flight",
                    }
                )
                continue
            try:
                report = reload_fn(fresh)
            except Exception as exc:
                skipped.append(
                    {
                        "session_id": info.session_id,
                        "reason": f"{type(exc).__name__}: {exc}",
                    }
                )
                continue
            reloaded.append({"session_id": info.session_id, **report.to_payload()})

        return _json_response(
            {
                "ok": True,
                "reloaded": len(reloaded),
                "skipped": skipped,
                "sessions": reloaded,
            }
        )

    if base_path == "/sessions":
        return _json_response(
            {
                "sessions": manager.list_sessions(),
                "total": manager.active_count,
            }
        )

    if base_path == "/stats":
        # "Running" means anything whose persisted state is not idle, which
        # deliberately includes a session paused mid-turn rather than only
        # one actively streaming to a model.
        sessions = manager.list_sessions()
        running = sum(1 for s in sessions if s.get("state", "idle") != "idle")
        uptime = time.time() - _start_time
        return _json_response(
            {
                "uptime_seconds": round(uptime, 1),
                "total_sessions": len(sessions),
                "running_sessions": running,
                "idle_sessions": len(sessions) - running,
            }
        )

    if base_path == "/sessions/search":
        from encre_agent.session_inventory import search_sessions

        q = (query.get("q") or [""])[0]
        try:
            limit = max(1, min(100, int((query.get("limit") or ["20"])[0])))
        except (TypeError, ValueError):
            limit = 20
        if not q.strip():
            return _json_response({"query": q, "results": [], "total": 0})
        rows: list[dict[str, Any]] = []
        for dir_path in manager._all_sessions_dirs():
            for row in search_sessions(dir_path, q, limit=limit):
                row["store"] = dir_path
                rows.append(row)
        rows.sort(key=lambda row: row.get("updated") or 0, reverse=True)
        rows = rows[:limit]
        return _json_response({"query": q, "results": rows, "total": len(rows)})

    if base_path.startswith("/sessions/") and base_path.endswith("/cancel"):
        session_id = base_path.split("/")[2]
        # Unified strong-kill entry: a thread-safe cancel marshalled onto the
        # task's own loop, bounded unwind wait, canceled-turn history
        # finalization and a forced IDLE reset -- all in one place on the
        # session manager (see :meth:`SessionManager.force_kill_session`).
        if not manager.force_kill_session(session_id):
            return _json_response({"error": "Session not found"}, 404)
        return _json_response({"ok": True, "session_id": session_id})

    if base_path == "/sessions/zombies":
        # Sweep-and-report: flags newly stale RUNNING sessions (running, task
        # alive, no agent event for ZOMBIE_SILENCE_SECONDS) and returns every
        # unresolved stale id.  Advisory only -- killing a zombie needs an
        # explicit POST to /sessions/<id>/cancel.
        zombies = manager.sweep_zombie_sessions()
        return _json_response(
            {
                "ok": True,
                "zombies": zombies,
                "threshold_seconds": ZOMBIE_SILENCE_SECONDS,
            }
        )

    if base_path == "/evolution/config":
        # Self-evolution panel config (consolidation consolidation + environment
        # scanning).  GET reads the whole config; any recognized key present
        # in the query merge-writes first and the updated config is returned
        # either way -- a single round trip for both the load and each toggle.
        # The store lives in the harness layer (memdir), imported defensively:
        # a build without it degrades to 503 instead of a 500-class raise.
        try:
            from encre import load_evolution_config, save_evolution_config
        except Exception as exc:
            logger.error("evolution config unavailable: %s", exc)
            return _json_response({"error": "evolution config store unavailable"}, 503)

        cfg = load_evolution_config()
        config_keys = set(cfg)
        touched = False
        bool_keys = {
            "env_app_scan",
            "env_file_scan",
            "autonomy_enabled",
        }
        hour_keys = {
            "autonomy_quiet_start",
            "autonomy_quiet_end",
        }
        int_ranges = {
            "autonomy_daily_budget": (0, 48),
            "autonomy_max_turns": (1, 32),
            "autonomy_tool_budget": (0, 200),
        }
        float_ranges = {
            "autonomy_idle_after": (60.0, 24 * 3600.0),
            "autonomy_tick": (30.0, 3600.0),
            "autonomy_watch_interval": (300.0, 24 * 3600.0),
            "consolidation_interval_hours": (0.5, 168.0),
        }
        str_keys = {"decision_model", "execution_model"}
        enum_keys = {"autonomy_tool_mode": {"readonly", "write"}}
        list_keys = {"env_file_exclude_paths"}
        for key in config_keys:
            raw = query.get(key, [None])[0]
            if raw is None:
                continue
            try:
                if key in bool_keys:
                    value = str(raw).strip().lower() in ("1", "true", "on", "yes")
                elif key in hour_keys:
                    value = max(0, min(23, int(str(raw).strip())))
                elif key in int_ranges:
                    low, high = int_ranges[key]
                    value = max(low, min(high, int(str(raw).strip())))
                elif key in float_ranges:
                    low, high = float_ranges[key]
                    value = max(low, min(high, float(str(raw).strip())))
                elif key in enum_keys:
                    value = str(raw).strip().lower()
                    if value not in enum_keys[key]:
                        return _json_response({"error": f"{key} has a bad value"}, 400)
                elif key in str_keys:
                    # A designated explicit model id; never a session fallback.
                    value = str(raw).strip()[:200]
                elif key in list_keys:
                    text = str(raw).strip()
                    if text.startswith("["):
                        parsed = json.loads(text)
                        if not isinstance(parsed, list):
                            raise ValueError("list expected")
                        items = parsed
                    else:
                        items = [part for part in text.replace("\r", "\n").split("\n")]
                    cleaned: list[str] = []
                    for part in items:
                        for piece in str(part).split(","):
                            entry = piece.strip()[:500]
                            if entry and entry not in cleaned:
                                cleaned.append(entry)
                    if len(cleaned) > 64:
                        raise ValueError("too many paths")
                    value = cleaned
                else:
                    continue
            except (TypeError, ValueError):
                return _json_response({"error": f"{key} has a bad value"}, 400)
            cfg[key] = value
            touched = True
        if touched:
            save_evolution_config(cfg)
        return _json_response(cfg)

    if base_path in ("/evolution/snapshot", "/evolution/tree"):
        # Resolve the *live* substrate: the process-wide engine owns the one
        # memory graph and arbitration queue.  Passing them through is what
        # makes the graph-shape section real instead of empty, and it keeps
        # the tree in sync with unflushed in-memory state.  A build without
        # the harness still degrades to an empty section rather than failing.
        _live_store = None
        _live_queue = None
        try:
            from encre.improve.evolution.engine import get_shared_evolution_engine

            _live_engine = get_shared_evolution_engine()
            _live_store = getattr(_live_engine, "memory_layers", None)
            _live_queue = getattr(_live_engine, "arbitration_queue", None)
        except Exception as exc:
            logger.debug("evolution live substrate unavailable: %s", exc)

    if base_path == "/evolution/snapshot":
        # The evolution graph data endpoint: one read-only aggregation over
        # the evolution state directory (competence curves, style/environment
        # profiles, the latest consolidation report, arbitration funnel tally) plus
        # the live graph-shape section when the substrate is available.
        try:
            from encre import evolution_snapshot
        except Exception as exc:
            logger.error("evolution snapshot unavailable: %s", exc)
            return _json_response({"error": "evolution snapshot store unavailable"}, 503)
        try:
            return _json_response(evolution_snapshot(store=_live_store, queue=_live_queue, persist=False))
        except Exception as exc:  # surface the failure plainly
            logger.error("evolution snapshot failed: %s", exc)
            return _json_response({"error": str(exc)}, 500)

    if base_path == "/evolution/tree":
        # The unified evolution graph payload: memory evolution nodes/edges,
        # Firmiana's persisted work-log runs (each pointing at its session
        # transcript) and the belief-flow growth buckets in one response.
        try:
            from encre import evolution_snapshot, evolution_tree
        except Exception as exc:
            logger.error("evolution tree unavailable: %s", exc)
            return _json_response({"error": "evolution tree store unavailable"}, 503)
        try:
            payload = evolution_tree(store=_live_store)
            try:
                from encre_agent.paths import get_data_dir
                from encre_agent.firmiana.constants import FIRMIANA_STORE_NAME
                from encre.improve.evolution.engine import get_shared_evolution_engine

                engine = get_shared_evolution_engine()
                governor = getattr(engine, "governor", None)
                if governor is not None:
                    status = governor.status()
                    root = get_data_dir(ensure=False)
                    runs: list[dict[str, Any]] = []
                    for raw in reversed(list(status.get("runs", []) or [])):
                        if not isinstance(raw, dict):
                            continue
                        item = dict(raw)
                        sid = str(item.get("session_id") or "")
                        if sid:
                            item["has_session"] = (
                                (root / FIRMIANA_STORE_NAME / sid).is_dir()
                                or (root / "sub_agents" / sid).is_dir()
                                or (root / "sessions" / sid).is_dir()
                            )
                        runs.append(item)
                    try:
                        from encre_agent.server.datacenter import _find_session_dir

                        main_dir = _find_session_dir(root, "firmiana-main")
                        if main_dir is not None:
                            turn_files = sorted(f for f in main_dir.glob("turn_*.json") if f.stem[5:].isdigit())
                            if turn_files:
                                latest = max(f.stat().st_mtime for f in turn_files)
                                runs.append(
                                    {
                                        "at": latest,
                                        "kind": "conversation",
                                        "reason": "",
                                        "status": "completed",
                                        "session_id": "firmiana-main",
                                        "has_session": True,
                                        "turns": len(turn_files),
                                    }
                                )
                    except Exception as exc:
                        logger.debug("firmiana conversation record unavailable: %s", exc)
                    runs.sort(key=lambda item: float(item.get("at") or 0), reverse=True)
                    payload["runs"] = runs
                    payload["today"] = status.get("today")
                    payload["autonomy_runs_today"] = status.get("autonomy_runs_today")
            except Exception as exc:
                logger.debug("evolution runs enrichment failed: %s", exc)
                payload.setdefault("runs", [])
            try:
                snap = evolution_snapshot(store=_live_store, queue=_live_queue, persist=False)
                payload["growth"] = snap.get("belief_flow")
            except Exception as exc:
                logger.debug("evolution growth enrichment failed: %s", exc)
                payload.setdefault("growth", None)
            return _json_response(payload)
        except Exception as exc:  # surface the failure plainly
            logger.error("evolution tree failed: %s", exc)
            return _json_response({"error": str(exc)}, 500)

    if base_path == "/git/status":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        try:
            from encre import EncreGitRepo

            repo = EncreGitRepo(workspace=workspace)
            output = repo.get_porcelain_status()
            # ``in_repo`` lets the review panel tell "not a Git repository"
            # apart from "repository with an empty status" so it can offer
            # the VS Code-style "Initialize Repository" action.
            return _json_response({"output": output, "in_repo": repo.is_in_repo()})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/init":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        try:
            from encre import EncreGitRepo

            repo = EncreGitRepo(workspace=workspace)
            output = repo.init()
            return _json_response({"output": output, "branch": repo.get_branch()})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/branches":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        try:
            from encre import EncreGitRepo

            repo = EncreGitRepo(workspace=workspace)
            return _json_response(
                {
                    "current": repo.get_branch(),
                    "base": repo.resolve_base_branch(),
                    "branches": repo.list_branches(),
                }
            )
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/branch/switch":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        name = query.get("name", [""])[0].strip()
        create = query.get("create", [""])[0].lower() in ("1", "true", "yes")
        if not name:
            return _json_response({"error": "branch name required"}, 400)
        try:
            from encre import EncreGitRepo

            repo = EncreGitRepo(workspace=workspace)
            output = repo.switch_branch(name, create=create)
            return _json_response({"output": output})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path in ("/git/stage", "/git/unstage", "/git/discard"):
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        # ``paths`` is a JSON array of repo-relative paths; omitted/empty means
        # every change in the working tree (VS Code's "* All Changes" actions).
        paths: list[str] | None = None
        raw_paths = query.get("paths", [""])[0]
        if raw_paths:
            try:
                parsed = json.loads(raw_paths)
                if isinstance(parsed, list):
                    paths = [str(p) for p in parsed if isinstance(p, str) and p] or None
            except Exception:
                return _json_response({"error": "paths must be a JSON array"}, 400)
        try:
            from encre import EncreGitRepo

            repo = EncreGitRepo(workspace=workspace)
            if base_path == "/git/stage":
                output = repo.stage(paths)
            elif base_path == "/git/unstage":
                output = repo.unstage(paths)
            else:
                output = repo.discard(paths)
            return _json_response({"output": output})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/fetch":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        try:
            from encre import EncreGitRepo

            repo = EncreGitRepo(workspace=workspace)
            return _json_response({"output": repo.fetch()})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/undo-commit":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        try:
            from encre import EncreGitRepo

            repo = EncreGitRepo(workspace=workspace)
            return _json_response({"output": repo.undo_last_commit()})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/remotes":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        try:
            from encre import EncreGitRepo

            repo = EncreGitRepo(workspace=workspace)
            return _json_response({"remotes": repo.list_remotes()})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/remote/add":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        name = query.get("name", [""])[0].strip()
        url = query.get("url", [""])[0].strip()
        try:
            from encre import EncreGitRepo

            repo = EncreGitRepo(workspace=workspace)
            return _json_response({"output": repo.add_remote(name, url)})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/tags":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        try:
            from encre import EncreGitRepo

            repo = EncreGitRepo(workspace=workspace)
            return _json_response({"tags": repo.list_tags()})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/tag/create":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        name = query.get("name", [""])[0].strip()
        message = query.get("message", [""])[0]
        try:
            from encre import EncreGitRepo

            repo = EncreGitRepo(workspace=workspace)
            return _json_response({"output": repo.create_tag(name, message)})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/stash":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        action = query.get("action", ["list"])[0]
        message = query.get("message", [""])[0]
        include_untracked = query.get("include_untracked", [""])[0].lower() in ("1", "true", "yes")
        try:
            index = int(query.get("index", ["0"])[0] or "0")
        except ValueError:
            index = 0
        try:
            from encre import EncreGitRepo

            repo = EncreGitRepo(workspace=workspace)
            if action == "push":
                return _json_response({"output": repo.stash_push(message, include_untracked)})
            if action == "pop":
                return _json_response({"output": repo.stash_pop()})
            if action == "drop":
                return _json_response({"output": repo.stash_drop(index)})
            return _json_response({"stashes": repo.stash_list()})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/clone":
        url = query.get("url", [""])[0].strip()
        dest = query.get("dest", [""])[0].strip()
        if not url or not dest:
            return _json_response({"error": "repository URL and destination are required"}, 400)
        try:
            from encre import EncreGitRepo

            return _json_response({"output": EncreGitRepo.clone(url, dest)})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/diff":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        # ``filter`` selects staged/unstaged/all; ``file`` narrows to a single
        # path.  ``old_file`` is the HEAD-side path of a rename/copy entry:
        # sending both sides lets git pair them into a rename diff.
        filter_type = query.get("filter", ["all"])[0]
        file_path = query.get("file", [None])[0]
        old_path = query.get("old_file", [None])[0]
        try:
            from encre import EncreGitRepo

            repo = EncreGitRepo(workspace=workspace)
            output = repo.get_diff(file_path=file_path, old_path=old_path, filter_type=filter_type)
            return _json_response({"output": output})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/commit":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        # The message arrives through a query string, so an empty value means
        # the caller forgot it: refuse rather than let git fail with an
        # unhelpful error.
        message = query.get("message", [""])[0]
        if not message:
            return _json_response({"error": "message required"}, 400)
        amend = query.get("amend", [""])[0].lower() in ("1", "true", "yes")
        try:
            commit_args = ["git", "commit"]
            if amend:
                commit_args.append("--amend")
            commit_args += ["-m", message]
            result = create_subprocess_run(
                commit_args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=15,
            )
            if result.returncode != 0:
                return _json_response({"error": result.stderr.strip()})
            return _json_response({"output": result.stdout})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/push":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        try:
            # When no upstream tracking is set, auto-configure origin/HEAD.
            check = create_subprocess_run(
                ["git", "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=15,
            )
            if check.returncode != 0:
                branch = create_subprocess_run(
                    ["git", "branch", "--show-current"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    cwd=workspace,
                    timeout=10,
                ).stdout.strip()
                if branch:
                    create_subprocess_run(
                        ["git", "push", "--set-upstream", "origin", branch],
                        capture_output=True,
                        cwd=workspace,
                        timeout=60,
                    )
            result = create_subprocess_run(
                ["git", "push"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=60,
            )
            if result.returncode != 0:
                return _json_response({"error": result.stderr.strip()})
            return _json_response({"output": result.stdout or "Pushed."})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/pull":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        try:
            # When no upstream tracking is set, auto-configure origin/HEAD.
            check = create_subprocess_run(
                ["git", "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=15,
            )
            if check.returncode != 0:
                # No upstream: wire the branch to origin/HEAD explicitly.
                branch = create_subprocess_run(
                    ["git", "branch", "--show-current"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    cwd=workspace,
                    timeout=10,
                ).stdout.strip()
                if branch:
                    create_subprocess_run(
                        ["git", "branch", "--set-upstream-to", f"origin/{branch}", branch],
                        capture_output=True,
                        cwd=workspace,
                        timeout=15,
                    )
            result = create_subprocess_run(
                ["git", "pull"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=60,
            )
            if result.returncode != 0:
                return _json_response({"error": result.stderr.strip()})
            return _json_response({"output": result.stdout or "Pulled."})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/behind":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        try:
            branch_res = create_subprocess_run(
                ["git", "branch", "--show-current"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=10,
            )
            branch = branch_res.stdout.strip() if branch_res.returncode == 0 else ""
            if not branch:
                return _json_response({"behind": -1, "error": "no branch"})
            # Run ls-remote before fetch so a branch that never existed
            # remotely fails fast, instead of spending the fetch timeout on
            # nothing.
            remote_res = create_subprocess_run(
                ["git", "ls-remote", "--heads", "origin", branch],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=30,
            )
            if remote_res.returncode != 0 or not remote_res.stdout.strip():
                return _json_response({"behind": -1, "error": "no remote"})
            create_subprocess_run(
                ["git", "fetch", "origin", branch],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=30,
            )
            behind_res = create_subprocess_run(
                ["git", "rev-list", "--count", f"HEAD..origin/{branch}"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=15,
            )
            behind = int(behind_res.stdout.strip()) if behind_res.returncode == 0 else 0
            return _json_response({"behind": behind})
        except Exception as e:
            return _json_response({"behind": -1, "error": str(e)})

    if base_path == "/git/pr":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        try:
            # Push first so the remote branch is created.
            push_res = create_subprocess_run(
                ["git", "push"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=60,
            )
            # Resolve the origin URL and the current branch to build a compare link.
            url_res = create_subprocess_run(
                ["git", "remote", "get-url", "origin"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=10,
            )
            branch_res = create_subprocess_run(
                ["git", "branch", "--show-current"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=10,
            )
            origin = url_res.stdout.strip() if url_res.returncode == 0 else ""
            branch = branch_res.stdout.strip() if branch_res.returncode == 0 else ""
            # Turn an SSH/SCP-style origin into a browsable compare URL.
            compare_url = _build_compare_url(origin, branch)
            # The push can fail even while the compare link stays valid and
            # useful (branch already pushed, message already up to date), so
            # the URL is returned in the error response as well.
            if push_res.returncode != 0 and "Everything up-to-date" not in (push_res.stderr or ""):
                return _json_response(
                    {
                        "error": push_res.stderr.strip(),
                        "compare_url": compare_url,
                    }
                )
            return _json_response(
                {
                    "output": push_res.stdout or "Pushed.",
                    "compare_url": compare_url,
                }
            )
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/worktree/list":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        try:
            # ``--porcelain`` gives a stable, machine-readable listing: a
            # ``worktree <path>`` line followed by optional ``HEAD <sha>`` /
            # ``branch <ref>`` / ``detached`` / ``bare`` lines, blank-line
            # separated.  We parse it into dicts so the UI can render each
            # worktree as a row without re-parsing git's human format.
            result = create_subprocess_run(
                ["git", "worktree", "list", "--porcelain"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=15,
            )
            if result.returncode != 0:
                return _json_response({"error": result.stderr.strip()})
            worktrees: list[dict[str, object]] = []
            entry: dict[str, object] = {}
            for line in result.stdout.splitlines():
                if not line.strip():
                    # Blank line terminates the current worktree record.
                    if entry:
                        worktrees.append(entry)
                    entry = {}
                    continue
                if line.startswith("worktree "):
                    entry = {"path": line[len("worktree ") :].strip()}
                elif line.startswith("HEAD "):
                    entry["head"] = line[len("HEAD ") :].strip()
                elif line.startswith("branch "):
                    # Strip the leading ``refs/heads/`` for display.
                    ref = line[len("branch ") :].strip()
                    entry["branch"] = ref.removeprefix("refs/heads/")
                elif line.strip() == "detached":
                    entry["detached"] = True
                elif line.strip() == "bare":
                    entry["bare"] = True
            if entry:
                worktrees.append(entry)
            return _json_response({"worktrees": worktrees})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/worktree/add":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        # ``path`` is where the new worktree is created; ``branch`` optionally
        # names a NEW branch to create and check out there (``-b``).  Either
        # may be empty for a detached worktree, but a path is mandatory.
        wt_path = query.get("path", [""])[0]
        branch = query.get("branch", [""])[0]
        if not wt_path or not wt_path.strip():
            return _json_response({"error": "path required"}, 400)
        try:
            cmd = ["git", "worktree", "add"]
            if branch and branch.strip():
                cmd += ["-b", branch.strip()]
            cmd.append(wt_path.strip())
            result = create_subprocess_run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=60,
            )
            if result.returncode != 0:
                return _json_response({"error": result.stderr.strip()})
            return _json_response({"output": result.stdout or "Worktree added."})
        except Exception as e:
            return _json_response({"error": str(e)})

    if base_path == "/git/worktree/remove":
        workspace = query.get("workspace", [""])[0]
        _ws_err = _workspace_error(workspace)
        if _ws_err:
            return _json_response({"error": _ws_err}, 400)
        wt_path = query.get("path", [""])[0]
        if not wt_path or not wt_path.strip():
            return _json_response({"error": "path required"}, 400)
        # ``force=1`` discards uncommitted changes in the target worktree.
        # Off by default so a dirty worktree is refused rather than silently
        # wiped — the UI must opt in explicitly.
        force = query.get("force", [""])[0] in ("1", "true", "True")
        try:
            cmd = ["git", "worktree", "remove"]
            if force:
                cmd.append("--force")
            cmd.append(wt_path.strip())
            result = create_subprocess_run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=workspace,
                timeout=30,
            )
            if result.returncode != 0:
                return _json_response({"error": result.stderr.strip()})
            return _json_response({"output": result.stdout or "Worktree removed."})
        except Exception as e:
            return _json_response({"error": str(e)})

    return None


def _workspace_error(workspace: str | None) -> str | None:
    """Minimal sanity checks for the user-supplied workspace path.

    Every git route takes its working directory from a query string, i.e. it
    is caller-controlled and goes straight into ``create_subprocess_run(cwd=...)``.
    The checks here are deliberately minimal but non-negotiable: an empty
    value would make git run in the server's own directory, and a NUL byte
    would fail with a cryptic encoding error rather than a clear one.

    Args:
        workspace: The ``workspace`` query parameter.

    Returns:
        A human-readable error message to send back, or ``None`` if the path
        is acceptable.
    """
    if not workspace or not workspace.strip():
        return "workspace required"
    if "\x00" in workspace:
        return "invalid workspace"
    return None


def _build_compare_url(origin: str, branch: str) -> str:
    """Build a web compare/pull-request URL from a git origin URL + branch.

    ``/git/pr`` only pushes; opening the PR must happen in the user's
    browser.  The URL is synthesized rather than read from git config so it
    works for a fresh clone with no remote metadata beyond ``origin``.

    Args:
        origin: The ``git remote get-url origin`` result.
        branch: The current branch name.

    Returns:
        A browsable ``compare/<branch>?expand=1`` URL, or ``""`` when the
        origin cannot be mapped -- SCP-style forms that are not host:path, or
        URLs that are not http(s).  An empty string is the renderer's signal
        to hide the button.
    """
    if not origin or not branch:
        return ""
    url = origin.strip()
    # git@github.com:owner/repo.git -> https://github.com/owner/repo
    if url.startswith("git@"):
        url = url.replace(":", "/").replace("git@", "https://")
    if url.endswith(".git"):
        url = url[:-4]
    if not url.startswith("http"):
        return ""
    sep = "" if url.endswith("/") else "/"
    return f"{url}{sep}compare/{branch}?expand=1"
