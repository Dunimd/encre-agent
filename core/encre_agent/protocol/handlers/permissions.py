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

__doc__ = """Permission, mode and spec approval handlers.

Owned client-message domain for every interactive consent surface between the
agent and the client: tool permissions, spec documents, slash command modes,
and third-party plugin activation.  :class:`PermissionHandlers` is mixed into
:class:`encre_agent.transport.ws.EncreWSHandler` and backs the
``ClientRespondPermission`` / ``ClientSpec*`` / ``ClientSetMode`` /
``ClientSetCommand`` / ``ClientSetCdpUrl`` / ``ClientPluginConfirm`` /
``ClientEngineInstallResponse`` entries of that handler's ``_DISPATCH`` table.

The unifying idea is that the agent loop parks itself on a pending decision and
these handlers are the wake-up call.  The frame carries a decision; the handler
hands it to the object that is blocked on it -- the loop's permission future,
its spec review, the spec engine, or the plugin registry -- and then reconciles
the server-side state that observed the decision:

- a released consent gate moves the session from ``AWAITING_APPROVAL`` back to
  ``RUNNING``, otherwise the session would report "waiting for consent"
  forever;
- a mode or command change is pushed through the single entry points
  (:meth:`~encre_agent.protocol.handlers.base.HandlerBase._apply_mode` and
  ``_apply_command``) so config, session metadata and the UI broadcast can
  never disagree.

Only :meth:`_h_plugin_confirm` and the spec handlers operate outside a single
session -- plugins are process-wide, so the approval result is broadcast to
every client rather than sent to the requesting socket.

Public API:

- :class:`PermissionHandlers`
"""

from typing import Any

from encre_agent.server.protocol import (
    ClientEngineInstallResponse,
    ClientPluginConfirm,
    ClientRespondPermission,
    ClientSetCdpUrl,
    ClientSetCommand,
    ClientSetMode,
    ClientSetModeRunState,
    ClientSpecApprove,
    ClientSpecReject,
)
from encre_agent.server.session_manager import SessionState
from encre import clear_cdp_url, set_cdp_url
from encre import set_browser_session_id as set_session_id
from encre.plugins.guard import run_plugin_operation
from encre.logging_config import get_logger

logger = get_logger(__name__)


class PermissionHandlers:
    """Consent and mode approval handlers for the agent loop.

    Mixed into :class:`encre_agent.transport.ws.EncreWSHandler`; holds no state of
    its own and uses ``_manager``, ``_default_config``, ``_current_session_id``,
    ``_spec_engines`` and ``_send`` from the composed handler.

    Lifecycle: stateless, constructed once per server.

    Invariant: a handler that releases a consent gate must also reconcile the
    session's :class:`SessionState`.  The gate and the state machine are two
    representations of the same fact, and letting them disagree is what makes
    the UI report a session as waiting for consent while it is already running.

    Args:
        None.  Inherits ``__init__`` from
        :class:`~encre_agent.protocol.handlers.base.HandlerBase` through the composed
        handler.
    """

    async def _h_respond_permission(self, ws: Any, msg: ClientRespondPermission) -> None:
        """Deliver the user's permission decision and release the consent gate.

        Args:
            ws: The connection to answer; unused beyond the dispatch contract.
            msg: ``ClientRespondPermission`` with ``decision`` and ``remember``
                (whether to grant the same permission again silently).

        Returns:
            None.

        Note:
            Releasing the gate must flip the session out of ``AWAITING_APPROVAL``
            on the same tick.  The decision is a one-shot wakeup: the loop is
            blocked inside the consent check and resumes as soon as
            ``respond_permission`` runs, so any later session listing or resume
            would otherwise keep reporting "waiting for consent" while the
            agent is already working.
        """
        session = self._manager.get_live_session(self._current_session_id) if self._current_session_id else None
        if session is None:
            session = self._get_or_create_session()
        self._manager.touch(session.session_id)
        session.agent.respond_permission(msg.decision, msg.remember)
        # Releasing the gate is not enough on its own: the session state
        # machine still says awaiting approval, so a session listing or resume
        # issued immediately afterwards would report a consent wait that no
        # longer exists.  Bring the two in step.
        if session.state == SessionState.AWAITING_APPROVAL:
            self._manager.set_session_state(session.session_id, SessionState.RUNNING)

    async def _h_plugin_confirm(self, ws: Any, msg: ClientPluginConfirm) -> None:
        """Apply the user's decision for a pending third-party plugin.

        Plugin activation is the one approval that is process-wide rather than
        session-scoped: once approved, every session in this server can call
        the plugin, so the result is broadcast to every client instead of
        answered on the requesting socket.

        Approving imports the plugin's code for the first time and registers it
        into the server's plugin host.  Denying drops the inert shell without
        ever importing the code, which is the whole point of the gate: a
        rejected plugin is never executed.

        Args:
            ws: The connection that decided.
            msg: ``ClientPluginConfirm`` with the plugin name and the
                ``approved`` flag.

        Returns:
            None.  Broadcasts the refreshed plugin lifecycle snapshot and the
            plugin UI sync so every renderer converges on the same view.

        Note:
            The registry is fetched lazily from
            :func:`encre.agent.shared_plugin_registry_raw` so this mixin
            does not import the agent package at module load time.
        """
        from encre import shared_plugin_registry_raw

        registry = shared_plugin_registry_raw()
        if msg.approved:
            ok = await run_plugin_operation(
                "plugin activation",
                registry.confirm_activation,
                msg.name,
                host=registry.default_host_dict(),
            )
        else:
            ok = registry.deny_activation(msg.name)
        logger.info("plugin=%s approved=%s applied=%s", msg.name, msg.approved, ok)
        await self.broadcast_plugin_changed(registry.snapshot_states())
        await self.broadcast_plugin_ui_sync()

    async def _h_set_mode(self, ws: Any, msg: ClientSetMode) -> None:
        """Change the session's slash-command mode.

        Args:
            ws: The connection to broadcast the mode change on.
            msg: ``ClientSetMode`` with the target ``mode`` string and an
                optional ``session_id``.

        Returns:
            None.

        Note:
            Every persistent-mode change goes through
            :meth:`~encre_agent.protocol.handlers.base.HandlerBase._apply_mode`, which
            normalises the value (anything outside ``""``/``goal``/``spec`` is
            treated as clearing), updates config plus the session metadata
            mirror and the derived goal-active flag, and broadcasts
            ``mode_changed``.  Keeping the entry point single means the toolbar
            chip and the mode dock cannot drift apart.
        """
        sid = msg.session_id or self._current_session_id
        session = self._manager.get_live_session(sid) if sid else None
        if session is None and sid:
            # The target session may sit in a parked per-directory pool or
            # only on disk (workspace switch, idle eviction).  Resolve it
            # through the manager so the clear lands on the session the client
            # actually closed the mode on, instead of silently creating a fresh
            # one and leaving the stale mode behind.
            session = self._manager.load_or_create_session(sid)
        if session is None:
            session = self._get_or_create_session()
        self._manager.touch(session.session_id)
        logger.info("received mode='%s' session=%s", msg.mode, session.session_id[:8])
        # Normalise, persist and broadcast through the single entry point so
        # the desktop chip and mode dock always reflect the applied mode.  The
        # drive is fixed by the mode (goal: one-sentence auto, spec: file); an
        # explicit prompt updates the goal drive sentence (mode editor).
        _mode = await self._apply_mode(
            ws,
            session,
            msg.mode,
            prompt=getattr(msg, "prompt", None),
        )
        if not _mode:
            logger.info("mode cleared for session=%s", session.session_id[:8])

    async def _h_set_mode_run_state(self, ws: Any, msg: ClientSetModeRunState) -> None:
        """Pause or resume the goal/spec drive state machine for one session.

        The mode state machine (MSM) is subordinate to the session state
        machine (SSM).  Pausing the MSM only stops the automatic drive; it
        NEVER cancels a running turn -- the SSM is higher and keeps running
        until it ends on its own.  When that run ends, the run tail stops the
        MSM unconditionally.

        Starting the MSM while the SSM is idle is followed by the desktop's
        normal ``run`` frame, which is what starts the SSM: file drive asks the
        agent to finish the checklist, auto drive sends the user's drive
        sentence verbatim.  Starting it while the SSM is already running only
        re-arms the drive; no second run is launched.
        """
        sid = msg.session_id or self._current_session_id
        session = self._manager.get_live_session(sid) if sid else None
        if session is None and sid:
            session = self._manager.load_or_create_session(sid)
        if session is None:
            session = self._get_or_create_session()
        self._manager.touch(session.session_id)
        _pm = getattr(session.agent.loop, "mode_manager", None)
        if _pm is None:
            return
        _es = getattr(session.agent, "session", None)
        _meta = getattr(_es, "metadata", None) or {}
        mode = str(_meta.get("slash_command_mode") or "")
        if not mode:
            # No active mode -- never persist a stray paused flag that would
            # halt the next mode before it starts.
            _pm.set_run_state(False)
            return
        paused = _pm.set_run_state(msg.paused)
        # Mirror the run state into the persisted metadata and SAVE it to the
        # session file right away: the record must survive reload/restart
        # instead of living only in memory until the next unrelated save.
        _meta["slash_command_mode_paused"] = bool(paused)
        # Freeze (True) or resume (False) the persisted backend clock value.
        elapsed_ms = self._mode_elapsed_sync(_meta, bool(paused))
        try:
            await self._manager._save_session_async(session)
        except Exception:
            logger.debug("failed to persist run state", exc_info=True)
        logger.info("mode=%s paused=%s elapsed=%dms session=%s", mode, paused, elapsed_ms, session.session_id[:8])
        await self._send(
            ws,
            "mode_changed",
            mode=mode,
            session_id=session.session_id,
            drive=_pm.drive,
            paused=paused,
            elapsed_ms=elapsed_ms,
        )
        # The MSM never reaches the queue: queued prompts are SSM starts and
        # the superior machine keeps them moving.  Only the automatic rounds
        # inside the live run read the paused flag (no second run is launched).

    async def _h_set_cdp_url(self, ws: Any, msg: ClientSetCdpUrl) -> None:
        """Point the browser tool at a remote CDP endpoint.

        The URL is stored process-wide in the tools runtime, alongside the
        session id that will use it, so a later browser tool call connects to
        the same endpoint instead of launching its own browser.

        Args:
            ws: The connection; unused -- nothing is echoed back.
            msg: ``ClientSetCdpUrl`` with the endpoint URL and an optional
                ``session_id``.

        Returns:
            None.

        Note:
            An empty URL is an explicit clear: the frontend sends it when the
            browser webview is closed or destroyed, so the stale endpoint is
            dropped instead of being retried by the browser tool.  The session
            id is registered first so the URL and its owner are never
            half-updated if the connection drops between the two calls.
        """
        sid = msg.session_id or self._current_session_id or ""
        if sid:
            set_session_id(sid)
        if msg.url:
            set_cdp_url(msg.url)
            logger.info("CDP URL set to %s for session %s", msg.url, sid or "?")
        else:
            clear_cdp_url()
            logger.info("CDP URL cleared for session %s", sid or "?")

    async def _h_set_command(self, ws: Any, msg: ClientSetCommand) -> None:
        """Set or clear the sticky slash command for a session.

        Args:
            ws: The connection to broadcast the change on.
            msg: ``ClientSetCommand`` with the command ``name`` plus the
                ``prompt``, ``icon`` and ``title`` that render its chip.

        Returns:
            None.

        Note:
            A sticky command survives across turns and restarts, so it is
            stored in both config and session metadata and re-injected as a
            ``command_instructions`` block on every model call.
            :meth:`~encre_agent.protocol.handlers.base.HandlerBase._apply_command` is
            the single writer for all of that and broadcasts
            ``command_changed`` so the command chip in the toolbar stays in
            sync.  An empty name clears the command through the same path.
        """
        sid = msg.session_id or self._current_session_id
        session = self._manager.get_live_session(sid) if sid else None
        if session is None:
            session = self._get_or_create_session()
        self._manager.touch(session.session_id)
        # Empty name means clear; either way the single entry point writes
        # config, session metadata and the broadcast together.
        await self._apply_command(
            ws,
            session,
            msg.name,
            msg.prompt,
            msg.icon,
            msg.title,
        )

    async def _h_engine_install_response(self, ws: Any, msg: ClientEngineInstallResponse) -> None:
        """Answer a pending native engine install prompt.

        Some tools need a runtime installed before they can run; the agent
        blocks on that prompt and resolves it here with the user's choice.

        Args:
            ws: The connection to ack on.
            msg: ``ClientEngineInstallResponse`` with the ``request_id`` that
                ties the answer to the outstanding prompt, and the ``choice``.

        Returns:
            None.  Always sends ``engine_install_response_ack`` so the client
            can dismiss its own prompt, even if the session has already gone
            away.

        Note:
            The agent capability is probed with ``hasattr`` because engine
            install is optional plumbing; a build without it should still ack
            the frame rather than error.
        """
        session = self._manager.get_live_session(self._current_session_id) if self._current_session_id else None
        agent = getattr(session, "agent", None) if session is not None else None
        if agent is not None and hasattr(agent, "resolve_engine_install"):
            agent.resolve_engine_install(msg.request_id, msg.choice)
        await self._send(ws, "engine_install_response_ack", request_id=msg.request_id, choice=msg.choice)

    async def _h_spec_approve(self, ws: Any, msg: ClientSpecApprove) -> None:
        """Approve the current spec and tell the client it may proceed.

        Args:
            ws: The connection to answer.
            msg: ``ClientSpecApprove`` with an optional ``session_id``.

        Returns:
            None.  Sends ``spec_update`` with status ``approved`` when a spec
            is present.

        Note:
            The engine is resolved per session so one conversation's approval
            state cannot leak into another's.  Approval is sent to the client
            rather than broadcast because the spec gate is per-session and the
            other windows do not need to change their rendering.
        """
        _spec_eng = self._resolve_spec_engine(msg.session_id)
        _spec_eng.approve()
        spec = _spec_eng.current_spec
        if spec:
            logger.info("approved by user")
            await self._send(
                ws,
                "spec_update",
                spec=spec.to_dict() if spec else None,
                status="approved",
                session_id=msg.session_id or self._current_session_id or "",
            )
        # Approval is the single gate for spec mode: it both approves the spec
        # package AND wakes a blocked submit_review call so the same run can
        # proceed into implementation.  A stale card (no one waiting) is left
        # alone -- there is no decision that can reach a model.
        _sid = msg.session_id or self._current_session_id or ""
        _loop = self._resolve_loop(msg.session_id)
        _live = _loop.live_pending_review() if _loop is not None else None
        if _live is not None:
            _rev = self._review_record(_loop, str(_live.get("review_id", "")))
            try:
                _loop.resolve_review(str(_live.get("review_id", "")), approved=True)
            except Exception:
                logger.warning("resolve_review failed", exc_info=True)
            await self._send(ws, "review", review=_rev or {"review_id": _live.get("review_id", "")}, status="approved", session_id=_sid)

    async def _h_spec_reject(self, ws: Any, msg: ClientSpecReject) -> None:
        """Reject the current spec and hand the feedback back to the loop.

        Args:
            ws: The connection to answer.
            msg: ``ClientSpecReject`` with optional ``session_id`` and the
                ``feedback`` explaining why the spec was refused.

        Returns:
            None.  Sends ``spec_update`` with status ``rejected`` and the
            feedback when a spec is present.

        Note:
            Rejection carries the feedback through to the engine so the agent
            can revise the spec instead of stalling.  An empty feedback string
            is a legitimate rejection and is passed through unchanged.
        """
        _spec_eng = self._resolve_spec_engine(msg.session_id)
        _spec_eng.reject(feedback=msg.feedback or "")
        spec = _spec_eng.current_spec
        if spec:
            logger.info("rejected by user: %s", msg.feedback[:80] if msg.feedback else "(no feedback)")
            await self._send(
                ws,
                "spec_update",
                spec=spec.to_dict() if spec else None,
                status="rejected",
                feedback=msg.feedback or "",
                session_id=msg.session_id or self._current_session_id or "",
            )
        # Rejection wakes the blocked submit_review with the feedback so the
        # agent can revise the package and resubmit instead of stalling on it.
        _sid = msg.session_id or self._current_session_id or ""
        _loop = self._resolve_loop(msg.session_id)
        _live = _loop.live_pending_review() if _loop is not None else None
        if _live is not None:
            _rev = self._review_record(_loop, str(_live.get("review_id", "")))
            try:
                _loop.resolve_review(str(_live.get("review_id", "")), approved=False, feedback=msg.feedback or "")
            except Exception:
                logger.warning("resolve_review failed", exc_info=True)
            if _rev:
                _rev = dict(_rev)
                _rev["status"] = "rejected"
                _rev["feedback"] = msg.feedback or ""
            await self._send(
                ws,
                "review",
                review=_rev or {"review_id": _live.get("review_id", "")},
                status="rejected",
                feedback=msg.feedback or "",
                session_id=_sid,
            )

    # Spec mode is the single approval surface: both ``_h_spec_approve`` and
    # ``_h_spec_reject`` approve or reject the spec package AND wake a blocked
    # ``submit_review`` call, so one decision covers the whole gate.

    @staticmethod
    def _review_record(loop: Any, review_id: str) -> dict[str, Any] | None:
        """Return the latest stored review record matching *review_id*.

        Args:
            loop: The agent loop whose session metadata holds the review
                records.
            review_id: The id of the review to look up.

        Returns:
            The matching review record as a dict, or ``None`` when absent.
        """
        if loop is None:
            return None
        session = getattr(loop, "session", None)
        metadata = getattr(session, "metadata", None) or {}
        for entry in reversed(metadata.get("reviews") or []):
            if isinstance(entry, dict) and entry.get("review_id") == review_id:
                return entry
        return None
