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

__doc__ = """Session domain handlers: list, new, delete, archive, export, rename.

Owns the client-visible session catalogue and is one of the mixin families
composed into :class:`encre_agent.transport.ws.EncreWSHandler` (mapped into
``_DISPATCH`` under ``ClientListSessions``, ``ClientNewSession``,
``ClientDeleteSession``, ``ClientArchiveSession``, ``ClientUnarchiveSession``,
``ClientListArchivedSessions``, ``ClientExportSession``,
``ClientExportSessionsBatch`` and ``ClientRenameSession``).

Every operation routes through :class:`encre_agent.server.session_manager.
SessionManager`, which owns the in-memory session table, the on-disk
index under ``data/sessions/index.json`` and the workspace tree under
``data/workspaces/<ws_id>/sessions/``. Sessions that live inside the gateway's
:class:`encre_agent.gateway.event_router.EventRouter` session manager (IM
adapters) are merged in by this module, so the desktop sidebar is a single
view over two independent managers.

The unified snapshot builder :meth:`SessionsHandlers._list_all_sessions` is
shared by the list handler, the broadcast path and the full-data push, so a
session is rendered identically wherever it appears.
"""

import asyncio
import base64
import contextlib
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Any

from encre_agent.paths import get_data_dir
from encre_agent.protocol.handlers.workspace_store import (
    _get_workspace_dir,
    _load_workspaces,
    _make_workspace_id,
    _remove_session_from_workspace_indices,
)
from encre.logging_config import get_logger
from encre_agent.server.protocol import (
    ClientArchiveSession,
    ClientClearAllSessions,
    ClientDeleteSession,
    ClientExportSession,
    ClientExportSessionsBatch,
    ClientListAllSessions,
    ClientListArchivedSessions,
    ClientListSessions,
    ClientNewSession,
    ClientRenameSession,
    ClientUnarchiveSession,
)

logger = get_logger(__name__)


class SessionsHandlers:
    """Session lifecycle and snapshot mixin.

    Composed into :class:`encre_agent.transport.ws.EncreWSHandler`; every method
    assumes the host provides ``_manager``, ``_info``, ``_current_session_id``,
    ``_workspace_path``, ``_adapter_manager``, ``_connections``, ``_tasks``,
    ``_client_encrypted``, ``_spec_engines``, ``_scheduler`` and the shared
    ``_send`` / ``_get_or_create_session`` / ``_broadcast_sessions`` helpers.
    The class itself is stateless.

    Two views are maintained in parallel:

    - **Active** -- un-archived sessions in the current channel, fed by
      :meth:`_list_all_sessions` and pushed over ``sessions_list``.
    - **Archived** -- sessions removed from the sidebar but still on disk,
      fed by :meth:`_list_archived_sessions` and pushed over
      ``archived_sessions_list``.

    Disk-heavy paths run inside :func:`asyncio.to_thread` because this module
    and the WS dispatch loop share one event loop; blocking here would stall
    every other request on the same socket.
    """

    # ==== Unified session-list snapshot =====================================

    def _list_all_sessions(self, channel_filter: str | None = None) -> list[dict[str, Any]]:
        """Build the unified session snapshot for one channel view.

        Every sessions directory (global, each workspace, and the IM router's
        store) is read through ``SessionManager.query_index_for_dir`` -- the
        same reconciliation and projection pipeline parameterized only by
        directory.  This handler only merges live resident rows, deduplicates
        after channel filtering, and applies workspace attribution.
        """
        channel = channel_filter
        if channel is None:
            channel = "workspace" if self._workspace_path else "normal"

        def _matches(s: dict[str, Any]) -> bool:
            """One visibility gate shared by resident and on-disk rows."""
            sch = s.get("channel", "normal") or "normal"
            if sch != channel or sch in ("automation", "sub_agent"):
                return False
            if s.get("archived"):
                return False
            return True

        result: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        def _take(rows: list[dict[str, Any]]) -> None:
            for row in rows:
                sid = row.get("session_id")
                if not sid or sid in seen_ids or not _matches(row):
                    continue
                seen_ids.add(sid)
                result.append(row)

        # 1. Live resident rows (already carry state and workspace metadata).
        _take([dict(s) for s in self._manager.list_all_resident_sessions()])

        # 2. Gateway IM router sessions (its own manager, same query API).
        if self._adapter_manager and self._adapter_manager.router:
            rsm = self._adapter_manager.router.session_manager
            _take([dict(s) for s in rsm.list_sessions()])
            disk_router: list[dict[str, Any]] = []
            for entry in rsm.query_index():
                if (entry.get("message_count") or 0) <= 0:
                    continue
                row = dict(entry)
                row.setdefault("state", self._manager.get_session_state(row["session_id"]))
                row.setdefault("metadata", {})
                disk_router.append(row)
            _take(disk_router)

        # 3. Directory-scoped canonical index queries: only the target
        #    sessions_dir differs between general and workspace views.
        targets: list[tuple[str, str, str]] = []
        if channel == "workspace":
            for ws in _load_workspaces():
                ws_id = ws.get("id") or _make_workspace_id(ws["path"])
                targets.append((os.path.join(_get_workspace_dir(ws_id), "sessions"), ws.get("path", ""), "workspace"))
        else:
            targets.append((str(get_data_dir("sessions", ensure=False)), "", "normal"))

        def _read_target(target: tuple[str, str, str]) -> tuple[str, str, list[dict[str, Any]]]:
            sess_dir, workspace_path, default_ch = target
            rows = self._manager.query_index_for_dir(sess_dir, default_channel=default_ch)
            return sess_dir, workspace_path, rows

        if len(targets) > 1:
            with ThreadPoolExecutor(max_workers=min(8, len(targets))) as pool:
                fetched = list(pool.map(_read_target, targets))
        else:
            fetched = [_read_target(t) for t in targets]

        disk_rows: list[dict[str, Any]] = []
        for _sess_dir, workspace_path, rows in fetched:
            for entry in rows:
                if (entry.get("message_count") or 0) <= 0:
                    continue
                row = dict(entry)
                meta = dict(row.get("metadata") or {}) if isinstance(row.get("metadata"), dict) else {}
                if workspace_path:
                    meta["workspace"] = workspace_path
                    meta["workspace_path"] = workspace_path
                row["metadata"] = meta
                row["state"] = self._manager.get_session_state(row["session_id"])
                disk_rows.append(row)
        _take(disk_rows)

        # Workspace attribution fallback (icon stability) for legacy rows whose
        # metadata never recorded the workspace path.
        ws_id_to_path: dict[str, str] = {}
        try:
            for _w in _load_workspaces():
                _wid = _w.get("id") or _make_workspace_id(_w["path"])
                ws_id_to_path[_wid] = _w["path"]
        except Exception:
            pass
        for _s in result:
            if _s.get("channel") != "workspace":
                continue
            _meta = _s.get("metadata") or {}
            if _meta.get("workspace_path") or _meta.get("workspace"):
                continue
            _p = None
            try:
                _d = self._manager._session_dir_path(_s["session_id"])
                _p = ws_id_to_path.get(_d.parent.parent.name)
            except Exception:
                _p = None
            if _p:
                _s["metadata"] = {**_meta, "workspace": _p, "workspace_path": _p}

        result.sort(key=lambda s: s.get("last_active", s.get("created_at", 0)), reverse=True)
        return result

    def _list_archived_sessions(self) -> list[dict[str, Any]]:
        """List every archived session across both managers.

        Archived rows are excluded from :meth:`_list_all_sessions`, so this
        method is the sole source for the archive manager view in the
        workspace management dialog. Both the local
        :class:`encre_agent.server.session_manager.SessionManager` and the gateway
        EventRouter's manager are consulted, deduplicated by id, enriched with
        workspace attribution and sorted by last activity.

        Returns:
            Archived session dicts, newest first.
        """
        result = self._manager.list_archived_sessions()
        seen = {s["session_id"] for s in result}
        if self._adapter_manager and self._adapter_manager.router:
            router = self._adapter_manager.router
            for s in router.session_manager.list_archived_sessions():
                if s["session_id"] not in seen:
                    result.append(s)
                    seen.add(s["session_id"])
        # Reuse the physical-directory workspace attribution from
        # _list_all_sessions so archived rows render the owning workspace's
        # real icon as well.
        ws_id_to_path: dict[str, str] = {}
        try:
            for _w in _load_workspaces():
                _wid = _w.get("id") or _make_workspace_id(_w["path"])
                ws_id_to_path[_wid] = _w["path"]
        except Exception:
            pass
        for _s in result:
            _meta = _s.get("metadata") or {}
            if _meta.get("workspace_path") or _meta.get("workspace"):
                continue
            _p = None
            try:
                _d = self._manager._session_dir_path(_s["session_id"])
                _p = ws_id_to_path.get(_d.parent.parent.name)
            except Exception:
                _p = None
            if _p:
                _s["metadata"] = {**_meta, "workspace": _p, "workspace_path": _p}
        result.sort(key=lambda s: s.get("last_active", s.get("created_at", 0)), reverse=True)
        return result

    async def _broadcast_archived_sessions(self) -> None:
        """Broadcast the current archived session list to every client.

        Fired after archive, unarchive or delete so the archive manager view
        stays current in real time; it mirrors :meth:`_broadcast_sessions` for
        the active view.

        The snapshot is built off the event loop because it performs per-session
        disk reads, then sent once per connection. A connection that fails to
        accept the frame is dropped from the registry so dead sockets do not
        accumulate across many broadcasts.
        """
        states = [s for s in self._connections_state.states() if s.ws is not None]
        if not states:
            return
        sessions = await asyncio.to_thread(self._list_archived_sessions)
        for state in states:
            try:
                _t = asyncio.ensure_future(
                    self._send_plane(
                        state.ws, "archived_sessions_list", "sessions", sessions)
                )
            except Exception as exc:
                logger.warning("archived schedule send failed: %s", exc)
                continue
            self._track_task(_t, state.tasks)

    def _broadcast_sessions(self) -> None:
        """Broadcast the updated session snapshot to every connected client.

        Registered as a callback on
        :class:`encre_agent.server.session_manager.SessionManager`, so it fires
        whenever any session is created, updated or deleted -- including from
        gateway adapters (QQ/Telegram) that never touch this
        handler directly.

        The snapshot is scoped to each connection's *own* workspace: a client
        that has opened a workspace sees the workspace channel, a client in
        normal mode sees the global channel, and neither is ever handed the
        other's list. Reading the ambient ``self._workspace_path`` here would
        read whichever connection happened to be bound, which is exactly the
        cross-client mix-up this scoping avoids.

        Connections in the same scope share one build (and therefore one disk
        scan), and the build runs off the event loop so a large session tree
        cannot stall the server.
        """
        groups = self._collect_session_broadcast_groups()
        if not groups:
            logger.info("skipping -- no connections")
            return
        # Coalesce bursts: a session-change callback fires several times during
        # boot/warmup and each build scans the whole session tree. One deferred
        # flush publishes the latest state instead.
        timer = getattr(self, "_sessions_broadcast_timer", None)
        if timer is not None:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            # Called from a worker thread (session manager persistence/delete
            # dispatched through asyncio.to_thread).  Hop onto the main loop
            # thread before touching the timer or scheduling the fan-out;
            # asyncio.ensure_future from a foreign thread cannot see the loop
            # and silently loses the broadcast.
            loop = getattr(self, "_sessions_broadcast_loop", None)
            if loop is None or loop.is_closed():
                return

            def _schedule_from_thread() -> None:
                if getattr(self, "_sessions_broadcast_timer", None) is not None:
                    return
                self._sessions_broadcast_timer = loop.call_later(
                    0.12, self._flush_sessions_broadcast,
                )

            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(_schedule_from_thread)
            return
        self._sessions_broadcast_loop = loop
        self._sessions_broadcast_timer = loop.call_later(
            0.12, self._flush_sessions_broadcast,
        )

    def _flush_sessions_broadcast(self) -> None:
        """Emit the coalesced session broadcast with the latest state."""
        self._sessions_broadcast_timer = None
        groups = self._collect_session_broadcast_groups()
        if groups:
            self._schedule_sessions_broadcast(groups)

    def _collect_session_broadcast_groups(self) -> dict[str, list[Any]]:
        """Group live connections by workspace scope for a single snapshot build."""
        groups: dict[str, list[Any]] = {}
        for state in self._connections_state.states():
            if state.ws is None:
                continue
            # A connection running its initial full-data push already receives
            # the fresh session planes inside that push; the create_session
            # callback firing mid-push would deliver the same sessions_list
            # twice (once from the callback, once from the push), so it is
            # skipped for the push window only.
            if getattr(state, "suppress_session_broadcast", False):
                continue
            channel = "workspace" if state.workspace_path else "normal"
            groups.setdefault(channel, []).append(state.ws)
        return groups

    def _schedule_sessions_broadcast(self, groups: dict[str, list[Any]]) -> None:
        """Build per-scope session snapshots off-loop and fan them out.

        Args:
            groups: ``channel -> sockets`` as assembled by
                :meth:`_broadcast_sessions`.

        Returns:
            None.
        """

        async def _run() -> None:
            """Build one snapshot per distinct channel concurrently, then send it.

            Returns:
                None.
            """
            def _fingerprint(sessions: list[dict[str, Any]], sockets: list[Any]) -> tuple:
                """Sidebar-visible identity of a channel's snapshot plus recipients."""
                rows = tuple(
                    (
                        s.get("session_id", ""),
                        s.get("name", ""),
                        (s.get("preview", "") or "")[:60],
                        s.get("state", ""),
                        s.get("channel", ""),
                        ((s.get("metadata") or {}).get("workspace_path", "")
                         or (s.get("metadata") or {}).get("workspace", "")),
                        s.get("last_active", 0),
                        s.get("message_count", s.get("msg_count", 0)),
                        (s.get("source") or {}).get("platform", ""),
                    )
                    for s in sessions
                )
                return (rows, tuple(sorted(id(ws) for ws in sockets)))

            for channel, sockets in groups.items():
                snapshot = await asyncio.to_thread(self._list_all_sessions, channel)
                fp = _fingerprint(snapshot, sockets)
                if self._sessions_broadcast_fp.get(channel) == fp:
                    # The snapshot matches what every recipient already has.
                    continue
                self._sessions_broadcast_fp[channel] = fp
                await asyncio.gather(
                    *(self._send_session_snapshot(ws, channel, snapshot) for ws in sockets),
                    return_exceptions=True,
                )

        _t = asyncio.ensure_future(_run())
        # Pinned to the first live connection purely so the fan-out is
        # cancelled when every client disconnects mid-build.
        for state in self._connections_state.states():
            self._track_task(_t, state.tasks)
            break

    async def _send_session_snapshot(
        self, ws: Any, channel: str, sessions: list[dict[str, Any]],
    ) -> None:
        """Send one connection its scoped ``sessions_list`` snapshot in shards.

        A large history is thousands of rows; one mega-frame made the renderer
        JSON-parse multiple megabytes in a single long task. The generic
        sharded topic channel keeps every frame in the milliseconds.

        Args:
            ws: Target socket.
            channel: Channel the snapshot belongs to.
            sessions: Prebuilt snapshot for that channel.
        """
        try:
            await self._send_topic_shards(
                ws, f"sessions:list:{channel}", {"channel": channel}, sessions,
            )
        except Exception as exc:
            logger.warning("sessions send failed: %s", exc)
            self._drop_connection(ws)

    async def _send_sessions_all_sharded(
        self, ws: Any, normal: list[dict[str, Any]], workspace: list[dict[str, Any]],
    ) -> None:
        """Push the dual-channel snapshot as a sharded ``sessions:all`` topic.

        Args:
            ws: Target socket.
            normal: Sessions in the normal channel.
            workspace: Sessions in the workspace channel.
        """
        tagged = []
        for s in normal:
            tagged.append({**s, "channel": "normal"})
        for s in workspace:
            tagged.append({**s, "channel": "workspace"})
        await self._send_topic_shards(ws, "sessions:all", {}, tagged)

    # ==== Client message handlers =======================================

    async def _h_list_sessions(self, ws: Any, msg: ClientListSessions) -> None:
        """Return the session list for the current channel view.

        The snapshot is assembled on a worker thread because it performs
        per-session meta reads and workspace index parsing; running it inline
        would stall the shared dispatch loop and any background resume work on
        the same socket.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientListSessions` request.

        Returns:
            Nothing; the list is pushed as a ``sessions_list`` frame carrying
            the channel the rows belong to.
        """
        # Disk I/O (per-session meta reads + workspace indexes) must not block
        # the dispatch loop -- other requests and the background resume share
        # this loop.
        sessions = await asyncio.to_thread(self._list_all_sessions)
        channel = "workspace" if self._workspace_path else "normal"
        await self._send_session_snapshot(ws, channel, sessions)

    async def _h_list_all_sessions(self, ws: Any, msg: ClientListAllSessions) -> None:
        """Return both the normal and workspace session lists at once.

        The tray popup needs both views in a single round trip, so both
        snapshots are built inside one worker thread call; the second pass is
        cheap because the on-disk index results are memoised by the session
        manager.

        Returns:
            Nothing; both lists are pushed as a single ``sessions_all`` frame
            keyed by channel.
        """
        # Tray popup needs both modes' sessions at once. Build both lists in
        # one worker thread (query_index results are memoised, so the second
        # pass is cheap).
        def _build_both():
            """Build the normal and workspace session lists in one worker thread.

            ``query_index`` results are memoised, so the second pass is cheap
            -- this keeps both scans off the event loop in a single thread hop
            instead of two.

            Returns:
                A ``(normal, workspace)`` tuple of session lists.
            """
            return (
                self._list_all_sessions(channel_filter="normal"),
                self._list_all_sessions(channel_filter="workspace"),
            )
        normal, workspace = await asyncio.to_thread(_build_both)
        await self._send_sessions_all_sharded(ws, normal, workspace)

    async def _h_new_session(self, ws: Any, msg: ClientNewSession) -> None:
        """Create a fresh session in the current channel context.

        An existing handler session that contains no real user message (system
        and synthetic/plumbing user turns do not count) is discarded first, so
        repeatedly clicking "new chat" does not accumulate empty rows in the
        on-disk index.

        The new session is created with the workspace-scoped config when in
        workspace mode, tagged with its channel immediately, and its mode/command
        state is authoritatively cleared so no stale chip from a previous
        conversation can leak in through a late event.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientNewSession` request; ``request_id`` is
                echoed back so the client can correlate the reply.
        """
        from encre.utils.msg_shape import is_synthetic_user_message
        from encre_agent.protocol.handlers.workspace_store import _apply_workspace_config
        if self._info:
            has_real_user = any(
                m.get("role") == "user" and not is_synthetic_user_message(m)
                for m in self._info.agent.session.messages
            )
            if not has_real_user:
                old_sid = self._info.session_id
                self._spec_engines.pop(old_sid, None)
                # Evicting an empty placeholder must not persist it: the
                # manager's save path skips zero-message sessions and removes
                # any legacy empty row/shell for this id.
                await self._manager.remove_session(old_sid)
        # Use workspace config if currently in workspace mode, so the new
        # session inherits the project's overrides from the start.
        if self._workspace_path and os.path.isdir(self._workspace_path):
            ws_config = replace(self._default_config, workspace=self._workspace_path)
            _apply_workspace_config(ws_config, self._workspace_path)
        else:
            ws_config = replace(self._default_config, workspace="")
        self._info = self._manager.create_session(config=ws_config)
        self._current_session_id = self._info.session_id
        # Tag the session with its channel immediately so the unified snapshot
        # filters it into the correct sidebar view instead of falling back to
        # the default "normal".
        self._info.agent.session.metadata["channel"] = "workspace" if self._workspace_path else "normal"
        from encre import get_session_files_dir

        await self._send(ws, "session_ready", session_id=self._info.session_id, plan_items=[],
                         request_id=msg.request_id,
                         active_model_index=getattr(
                             self._info.agent.config, "active_model_index", 0),
                         context_usage=self.context_usage_payload(self._info),
                         session_files_dir=str(get_session_files_dir(self._info.session_id)),
                         **self._session_mode_payload(self._info))
        # Authoritatively clear chip state for the brand-new session. The
        # frontend clears its chips optimistically on session_ready, but this
        # mode_changed("") is the backend's source of truth: without it, an
        # in-flight or stale event could re-introduce the previous session's
        # mode into the new conversation.
        await self._send_session_mode(ws, self._info)
        await self._send_session_command(ws, self._info)

    async def _h_delete_session(self, ws: Any, msg: ClientDeleteSession) -> None:
        """Delete a session from disk and every related store.

        Deletion has to reach all four places a session can be recorded,
        otherwise the row reappears after a reload:

        1. The local :class:`SessionManager` (directory + index).
        2. The gateway EventRouter's manager, for IM adapter sessions.
        3. The per-workspace session index files in
           :mod:`encre_agent.protocol.handlers.workspace_store`.
        4. The ``data/sub_agents/<sid>`` tree plus any scheduler entry, for
           automation history rows.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientDeleteSession` request.

        Returns:
            Nothing; the outcome is reported as ``session_deleted`` or an
            ``error`` frame, and the archive view is always refreshed.
        """
        if not msg.session_id:
            await self._send(ws, "error", message="No session_id provided", code="invalid_request")
            return
        if self._current_session_id == msg.session_id:
            self._current_session_id = None
            self._info = None
        # Drop the deleted session's spec engine so its approval state cannot
        # be resurrected if a future session ever reuses the id.
        self._spec_engines.pop(msg.session_id, None)
        ok, had_sub_agent = await self._delete_session_now(msg.session_id)
        # Always broadcast an automation update when a sub-agent session was
        # deleted, so the history list refreshes immediately regardless of
        # whether the scheduler had a matching entry.
        if self._scheduler and had_sub_agent:
            self.broadcast_automation_update()
        if ok:
            await self._send(ws, "session_deleted", session_id=msg.session_id)
        else:
            await self._send(ws, "error", message="Session not found", code="not_found")
        # The deleted session may have been archived; refresh the archive view
        # so it disappears from there too.
        await self._broadcast_archived_sessions()

    async def _delete_session_now(self, session_id: str) -> tuple[bool, bool]:
        """Remove a session from every store, off the event loop.

        Deletion walks the session folder, derived stores and every workspace
        index; running that synchronously in the handler blocked the event
        loop (and every desktop client sharing it) for the duration.

        Args:
            session_id: Session to delete.

        Returns:
            ``(removed, had_sub_agent)``. ``had_sub_agent`` tells the caller
            whether the automation history needs a refresh.
        """
        # Stop/close/purge all through the manager's canonical async delete
        # entry: the live loop is closed and all storage I/O stays off-loop.
        ok = await self._manager.delete_session(session_id)
        # Reflect the deletion in the EventRouter's manager so adapter
        # sessions cannot resurface in a subsequent list_sessions call.
        adapter_manager = self._adapter_session_manager()
        if adapter_manager is not None and adapter_manager is not self._manager:
            adapter_ok = await adapter_manager.delete_session(session_id)
            ok = ok or adapter_ok
        # Also clean up the workspace session indices so the session does not
        # reappear when the sidebar reloads from workspace dirs.
        await asyncio.to_thread(_remove_session_from_workspace_indices, session_id)
        # Also clean up the sub-agent session directory, which backs the
        # automation history entries rather than the sidebar.
        from encre.kernel.services import get_store
        from encre.storage.keys import storage_key

        sub_agent_key = storage_key("sub_agents", session_id)
        had_sub_agent = await asyncio.to_thread(get_store().is_dir, sub_agent_key)
        if had_sub_agent:
            await asyncio.to_thread(get_store().delete_tree, sub_agent_key)
            ok = True
        # The deleted conversation also owns at most one persistent team record.
        try:
            from encre.team.runtime import delete_team

            await asyncio.to_thread(delete_team, session_id)
        except Exception:
            pass
        # Also clean up the scheduler's automation history entry if one was
        # recorded for this session.
        if self._scheduler:
            with contextlib.suppress(Exception):
                await asyncio.to_thread(
                    self._scheduler.delete_job_execution_by_session_id, session_id
                )
        return ok, had_sub_agent

    async def _h_clear_all_sessions(self, ws: Any, msg: ClientClearAllSessions) -> None:
        """Delete every session in every store (storage → danger zone).

        The client already confirmed; this is irreversible. The sidebar is
        refreshed by one sessions-list broadcast at the end, and the client is
        moved onto a fresh empty conversation so it never keeps showing a
        session id that no longer exists.
        """
        ids: set[str] = set()
        for row in self._manager.list_all_resident_sessions():
            ids.add(row.get("session_id", ""))
        if self._adapter_manager and self._adapter_manager.router:
            for row in self._adapter_manager.router.session_manager.list_all_resident_sessions():
                ids.add(row.get("session_id", ""))
        archived = await asyncio.to_thread(self._list_archived_sessions)
        ids.update(row.get("session_id", "") for row in archived if isinstance(row, dict))
        for channel in ("normal", "workspace"):
            listing = await asyncio.to_thread(self._list_all_sessions, channel)
            ids.update(row.get("session_id", "") for row in listing if isinstance(row, dict))
        ids.discard("")

        removed = 0
        had_any_sub_agent = False
        for session_id in list(ids):
            self._spec_engines.pop(session_id, None)
            try:
                ok, had_sub_agent = await self._delete_session_now(session_id)
            except Exception:
                logger.exception("failed to delete %s", session_id)
                continue
            removed += 1 if ok else 0
            had_any_sub_agent = had_any_sub_agent or had_sub_agent

        if self._current_session_id in ids:
            self._current_session_id = None
            self._info = None
        if self._scheduler and had_any_sub_agent:
            self.broadcast_automation_update()
        self._broadcast_sessions()
        await self._broadcast_archived_sessions()
        await self._send(ws, "sessions_cleared", count=removed)
        # Move the client onto a clean conversation instead of a deleted id.
        await self._h_new_session(
            ws,
            ClientNewSession(type="new_session", request_id=msg.request_id),
        )

    def _adapter_session_manager(self) -> Any | None:
        """Return the EventRouter session manager, or ``None`` when unbound."""
        if self._adapter_manager and self._adapter_manager.router:
            return self._adapter_manager.router.session_manager
        return None

    def _distinct_session_managers(self, adapter_manager: Any = None) -> list[Any]:
        """Return local + adapter session managers without duplicates."""
        if adapter_manager is None:
            adapter_manager = self._adapter_session_manager()
        managers = [self._manager]
        if adapter_manager is not None and adapter_manager is not self._manager:
            managers.append(adapter_manager)
        return managers

    async def _h_archive_session(self, ws: Any, msg: ClientArchiveSession) -> None:
        """Archive a session so it disappears from the sidebar but stays on disk.

        Archiving is a metadata flag, not a delete: the session remains
        resumable and exportable from the archive manager. Both the local
        manager and the EventRouter's manager are updated so the row cannot
        resurface through either listing path, and both the sidebar and archive
        broadcasts are fired.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientArchiveSession` request.
        """
        if not msg.session_id:
            await self._send(ws, "error", message="No session_id provided", code="invalid_request")
            return
        managers = self._distinct_session_managers()
        # Drop any queued debounced save before rewriting the archive flag so
        # the older snapshot cannot race the index/meta update.
        for manager in managers:
            cancel_pending = getattr(manager, "_cancel_pending_save", None)
            if callable(cancel_pending):
                await cancel_pending(msg.session_id)
            await asyncio.to_thread(manager.force_kill_session, msg.session_id, 3.0)
        ok = False
        for manager in managers:
            if await asyncio.to_thread(manager.archive_session, msg.session_id):
                ok = True
        # Refresh both views: the archived session drops out of the sidebar
        # list and into the archive list.
        self._broadcast_sessions()
        await self._broadcast_archived_sessions()
        if not ok:
            await self._send(ws, "error", message="Session not found", code="not_found")

    async def _h_unarchive_session(self, ws: Any, msg: ClientUnarchiveSession) -> None:
        """Unarchive a session so it returns to the sidebar.

        The inverse of :meth:`_h_archive_session`; the same two managers and
        both broadcasts are touched so the row moves back across the two views
        atomically from the client's point of view.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientUnarchiveSession` request.
        """
        if not msg.session_id:
            await self._send(ws, "error", message="No session_id provided", code="invalid_request")
            return
        managers = self._distinct_session_managers()
        ok = False
        for manager in managers:
            if await asyncio.to_thread(manager.unarchive_session, msg.session_id):
                ok = True
        # The session re-enters the sidebar and leaves the archive view, so
        # both broadcasts are required.
        self._broadcast_sessions()
        await self._broadcast_archived_sessions()
        if not ok:
            await self._send(ws, "error", message="Session not found", code="not_found")

    async def _h_list_archived_sessions(self, ws: Any, msg: ClientListArchivedSessions) -> None:
        """Return the full archived session list.

        Built on a worker thread for the same reason as the active list: the
        snapshot performs disk reads per row and this handler shares the
        dispatch loop with unrelated requests.

        Returns:
            Nothing; rows are pushed as an ``archived_sessions_list`` frame.
        """
        sessions = await asyncio.to_thread(self._list_archived_sessions)
        await self._send_plane(ws, "archived_sessions_list", "sessions", sessions)

    async def _h_export_session(self, ws: Any, msg: ClientExportSession) -> None:
        """Export one session as a Markdown document.

        The session is resolved through the manager's directory lookup rather
        than by loading it into memory, so an unresumed session can still be
        exported. The row is streamed back in a single ``session_exported``
        frame together with a suggested filename derived from the indexed name.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientExportSession` request.
        """
        if not msg.session_id:
            await self._send(ws, "error", message="No session_id provided", code="invalid_request")
            return
        from encre import EncreSession
        dir_path = self._manager._session_dir_path(msg.session_id)
        if not dir_path.is_dir():
            await self._send(ws, "error", message="Session not found", code="not_found")
            return
        try:
            name = self._manager._index.get(msg.session_id, {}).get("name", "") or msg.session_id[:8]
            filename = f"{name}.md"
            # Rendering a long transcript to Markdown is unbounded synchronous
            # work; keep the dispatch loop free while it runs.
            md = await asyncio.to_thread(EncreSession.export_to_markdown, str(dir_path), name)
            await self._send(ws, "session_exported", session_id=msg.session_id, markdown=md, filename=filename)
        except Exception as e:
            logger.warning("export session failed: %s", e)
            await self._send(ws, "error", message=str(e), code="export_error")

    async def _h_export_sessions_batch(self, ws: Any, msg: ClientExportSessionsBatch) -> None:
        """Export several sessions into one base64-encoded zip archive.

        Each session is rendered to Markdown independently and missing or
        unreadable rows are skipped rather than failing the batch, so a
        partially valid selection still produces a usable archive. Sessions
        that belong to a workspace are nested under that workspace's folder
        name to keep the archive browsable.

        The payload is returned base64-encoded inside a
        ``sessions_exported_zip`` frame because the client protocol is
        text-only; the receiver decodes it and writes the file.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientExportSessionsBatch` request.
        """
        if not msg.session_ids:
            await self._send(ws, "error", message="No session_ids provided", code="invalid_request")
            return
        import io

        # base64 must NOT be re-imported here: a function-level import would
        # shadow the module-level name across the entire enclosing scope and
        # raise UnboundLocalError in earlier branches such as the icon upload
        # handler.
        import zipfile

        from encre import EncreSession

        # Rendering every selected transcript, deflating the archive and
        # base64-encoding it is one long synchronous block.  Build it on a
        # worker thread so a batch export cannot freeze streaming or input.
        def _build_archive() -> bytes:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for sid in msg.session_ids:
                    dir_path = self._manager._session_dir_path(sid)
                    if not dir_path or not dir_path.is_dir():
                        continue
                    try:
                        name = self._manager._index.get(sid, {}).get("name", "") or sid[:8]
                        md = EncreSession.export_to_markdown(str(dir_path), name)
                        # Nest the entry under the owning workspace's folder name so
                        # multi-workspace exports stay organised instead of
                        # flattening into one bag.
                        ws_path = self._manager._index.get(sid, {}).get("workspace", "") or ""
                        if ws_path:
                            ws_dir = os.path.basename(ws_path.rstrip("/\\"))
                            arcname = f"{ws_dir}/{name}.md"
                        else:
                            arcname = f"{name}.md"
                        zf.writestr(arcname, md)
                    except Exception:
                        continue
            return buf.getvalue()

        archive = await asyncio.to_thread(_build_archive)
        zip_b64 = await asyncio.to_thread(
            lambda: base64.b64encode(archive).decode("ascii")
        )
        fname = f"encre-export-{len(msg.session_ids)}-sessions.zip"
        await self._send(ws, "sessions_exported_zip", zip_base64=zip_b64, filename=fname)

    async def _h_rename_session(self, ws: Any, msg: ClientRenameSession) -> None:
        """Rename a session and broadcast the refreshed snapshot.

        Both the workspace sidebar and the tray popup read their names from
        the unified session list, so a rename must re-broadcast that snapshot;
        the point-to-point ``session_renamed`` frame only covers the row the
        client renamed.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientRenameSession` request; the name is stripped
                before use so invisible whitespace cannot create a distinct
                duplicate entry.
        """
        if not msg.session_id or not msg.new_name.strip():
            await self._send(ws, "error", message="Missing session_id or new_name", code="invalid_request")
            return
        new_name = msg.new_name.strip()
        ok = self._manager.rename_session(msg.session_id, new_name)
        if ok:
            await self._send(ws, "session_renamed", session_id=msg.session_id, new_name=new_name)
            # Sidebar and tray names come from the unified session list, so
            # broadcast the refreshed snapshot.
            self._broadcast_sessions()
        else:
            await self._send(ws, "error", message="Session not found", code="not_found")

