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

"""Tests for goal / spec mode switching -- the single-source-of-truth model.

``loop.goal_mode_active`` is derived from ``config.slash_command_mode``, so
the boolean flag and the mode string cannot disagree. :meth:`EncreLoop.set_mode`
is the only transition entry point and keeps config, the session.metadata
mirror, and the derived flag consistent.
These tests also guard two invariants: exiting a mode clears the persisted
metadata slot so a one-off ``/goal`` cannot replay on later normal messages,
and ``spec`` mode never sets the derived goal-active flag.
"""

from unittest.mock import MagicMock, patch

from encre.config import EncreConfig
from encre.loop import EncreLoop
from encre.session import EncreSession


def _make_loop() -> EncreLoop:
    """Build an EncreLoop with a mocked backend (no real API calls).

    Patches ``encre.loop.create_backend`` so the loop constructor receives a
    MagicMock instead of opening a network connection to any model provider.

    Returns:
        EncreLoop: a loop backed by a mocked model backend.
    """
    config = EncreConfig(
        model="gpt-5.6",
        backend_type="openai",
        permission_mode="default",
        max_turns=10,
        max_tokens=4096,
        log_level="ERROR",
        enable_prompt_caching=False,
    )
    session = EncreSession(config)
    with patch("encre.loop.create_backend") as mock_create_backend:
        mock_backend = MagicMock()
        mock_backend.supports_tool_calling.return_value = True
        mock_backend.supports_prompt_caching.return_value = False
        mock_backend.context_window_size.return_value = 128000
        mock_create_backend.return_value = mock_backend
        return EncreLoop(config=config, session=session)


def _invariant(loop: EncreLoop) -> None:
    """Assert the flag and the mode string never disagree.

    The derived property must be True exactly when the canonical mode
    string is "goal"; any drift indicates a broken transition.

    Args:
        loop: the loop whose invariant to check.
    """
    assert loop.goal_mode_active == (loop.config.slash_command_mode == "goal")


class TestModeSwitchingInvariants:
    """Verify that the goal-mode boolean flag and the slash-command-mode
    string stay in sync across every single transition.

    This test class exercises 6 scenarios: default state, enter goal,
    enter spec, exit to normal, normalize an invalid value, and
    enter/exit goal via the dedicated wrappers. In the single-source-of-truth
    model ``config.slash_command_mode`` is the canonical value and
    ``goal_mode_active`` is a derived property, so any drift between them
    indicates a bug in the transition logic.
    """

    def test_verify_default_state_is_normal_with_no_mode(self):
        """A freshly constructed loop has an empty slash_command_mode and
        goal_mode_active is False.

        The default state must be well-defined so no mode is active until the
        user explicitly requests one.
        """
        loop = _make_loop()
        assert loop.config.slash_command_mode == ""
        assert loop.goal_mode_active is False
        _invariant(loop)

    def test_verify_enter_goal_mode_activates_interception_and_syncs_metadata(self):
        """set_mode('goal') sets the mode string, activates the interception
        flag, and mirrors the state into session.metadata.

        The per-message path reads session.metadata as a fallback, so it must
        stay in sync with config.
        """
        loop = _make_loop()
        loop.set_mode("goal")
        assert loop.config.slash_command_mode == "goal"
        assert loop.goal_mode_active is True
        assert loop.session.metadata.get("slash_command_mode") == "goal"
        assert loop.session.metadata.get("goal_mode_active") is True
        _invariant(loop)

    def test_verify_enter_spec_mode_does_not_activate_write_tool_interception(self):
        """set_mode('spec') sets the mode string but leaves goal_mode_active False.

        Spec mode is a strict-output mode, not a write-gating mode; conflating
        the two would silently allow unchecked edits.
        """
        loop = _make_loop()
        loop.set_mode("spec")
        assert loop.config.slash_command_mode == "spec"
        # spec is a strict-output mode and must NOT gate write tools.
        assert loop.goal_mode_active is False
        assert loop.session.metadata.get("slash_command_mode") == "spec"
        assert loop.session.metadata.get("goal_mode_active") is False
        _invariant(loop)

    def test_verify_exit_mode_clears_persistent_metadata_slot(self):
        """set_mode('') after entering goal clears the persisted metadata slot.

        Clearing the slot prevents the per-message path from sticky-restoring
        the old mode on a later normal message.
        """
        loop = _make_loop()
        loop.set_mode("goal")
        assert "slash_command_mode" in loop.session.metadata
        loop.set_mode("")
        # Emptying the slot stops a stale "goal" value being read back on the
        # next normal turn.
        assert loop.session.metadata.get("slash_command_mode", "") == ""
        assert loop.config.slash_command_mode == ""
        assert loop.goal_mode_active is False
        assert loop.session.metadata.get("goal_mode_active") is False
        _invariant(loop)

    def test_verify_set_mode_normalizes_invalid_values_to_empty(self):
        """set_mode with an unknown mode string falls back to empty (normal).

        Accepting arbitrary strings would let the model receive unexpected
        mode instructions from corrupted session metadata, so the value is
        sanitised to the normal state.
        """
        loop = _make_loop()
        loop.set_mode("goal")
        loop.set_mode("not-a-real-mode")
        assert loop.config.slash_command_mode == ""
        assert loop.goal_mode_active is False
        _invariant(loop)

    def test_verify_enter_exit_goal_mode_wrappers_maintain_invariant(self):
        """The enter_goal_mode and exit_goal_mode wrappers maintain the invariant.

        Entering then exiting must clean up the goal flag and the metadata
        slot, since the wrappers are the user-facing API and must not leave
        residual state.
        """
        loop = _make_loop()
        loop.enter_goal_mode(reason="test")
        assert loop.goal_mode_active is True
        assert loop.config.slash_command_mode == "goal"
        _invariant(loop)
        loop.exit_goal_mode(reason="done")
        assert loop.goal_mode_active is False
        assert loop.config.slash_command_mode == ""
        assert loop.session.metadata.get("slash_command_mode", "") == ""
        _invariant(loop)


class TestModeSwitchScenarios:
    """Validate the flow: enter goal, exit, then enter another mode, never stuck.

    This test class exercises 5 scenarios covering the full exit-re-enter
    cycle, direct goal <-> spec switching, the sticky-restore guard,
    idempotent re-entry, and safe exit-from-normal. Every mode transition must
    be stateless at the metadata level so the session can recover to normal
    from any state.
    """

    def test_verify_goal_exit_spec_exit_normal_cycle_completes_without_stuck_state(self):
        """enter-goal -> exit -> enter-spec -> exit leaves a clean normal state.

        The final state is empty mode and False flag, so no sticky metadata
        survives the cycle.
        """
        loop = _make_loop()
        # Enter goal.
        loop.set_mode("goal")
        assert loop.goal_mode_active is True
        _invariant(loop)
        # Exit back to normal.
        loop.set_mode("")
        assert loop.goal_mode_active is False
        assert loop.session.metadata.get("slash_command_mode", "") == ""
        _invariant(loop)
        # Enter spec -- must still work after the goal cycle.
        loop.set_mode("spec")
        assert loop.config.slash_command_mode == "spec"
        assert loop.goal_mode_active is False
        _invariant(loop)
        # Exit to normal again.
        loop.set_mode("")
        assert loop.config.slash_command_mode == ""
        assert loop.goal_mode_active is False
        assert loop.session.metadata.get("slash_command_mode", "") == ""
        _invariant(loop)

    def test_verify_goal_to_spec_direct_switch_flips_interception_correctly(self):
        """goal -> spec -> goal flips the interception flag correctly.

        Direct mode switches must not depend on an explicit exit step; the
        target mode fully replaces the source mode.
        """
        loop = _make_loop()
        loop.set_mode("goal")
        assert loop.goal_mode_active is True
        _invariant(loop)
        # goal -> spec: the derived flag turns off.
        loop.set_mode("spec")
        assert loop.goal_mode_active is False
        assert loop.config.slash_command_mode == "spec"
        _invariant(loop)
        # spec -> goal: the derived flag turns back on.
        loop.set_mode("goal")
        assert loop.goal_mode_active is True
        assert loop.config.slash_command_mode == "goal"
        _invariant(loop)

    def test_verify_no_sticky_restore_after_exit_from_goal(self):
        """After exiting goal the persisted metadata slot is empty.

        A later normal run message reads the persisted mode, so it must find
        an empty value rather than resurrecting the old mode.
        """
        loop = _make_loop()
        loop.set_mode("goal")
        assert loop.session.metadata.get("slash_command_mode") == "goal"
        loop.set_mode("")
        # A later normal run with no explicit mode reads the persisted slot,
        # which is now empty instead of a stale "goal".
        persisted = loop.session.metadata.get("slash_command_mode", "") or ""
        assert persisted == ""
        assert loop.goal_mode_active is False

    def test_verify_repeated_enter_goal_is_idempotent(self):
        """Calling set_mode('goal') repeatedly is a no-op after the first call.

        Idempotency prevents accidental state corruption from duplicate
        slash-command broadcasts.
        """
        loop = _make_loop()
        loop.set_mode("goal")
        loop.set_mode("goal")
        loop.set_mode("goal")
        assert loop.config.slash_command_mode == "goal"
        assert loop.goal_mode_active is True
        _invariant(loop)

    def test_verify_exit_goal_from_normal_state_is_safe(self):
        """Calling exit_goal_mode when not in goal does not raise and stays clean.

        The wrapper is part of the user-facing API and must be safe to call
        idempotently.
        """
        loop = _make_loop()
        # Exiting while already normal must be a safe no-op, not an error.
        loop.exit_goal_mode(reason="no-op")
        assert loop.config.slash_command_mode == ""
        assert loop.goal_mode_active is False
        _invariant(loop)


class TestStagePromptNotAMode:
    """Validate that the internal work-phase prompt uses wording that cannot
    be confused with a user-facing mode declaration.

    This test class exercises 1 scenario: building the stage prompt when
    task_stage is 'discover', to confirm the wording uses 'Work Phase' and
    explicitly disclaims being a mode, so the model cannot mistake the
    internal work phase for a real slash-command mode.
    """

    def test_verify_stage_prompt_uses_work_phase_wording_and_disclaims_mode_status(self):
        """_build_stage_prompt contains 'Work Phase' and disclaims mode status.

        The prompt must use 'Work Phase' wording and explicitly disclaim being
        a mode, while excluding the misleading 'Current stage:' phrase. The
        wording is the only defense against the model conflating the internal
        work phase with a user mode.
        """
        loop = _make_loop()
        loop.session.metadata["task_stage"] = "discover"
        prompt = loop._build_stage_prompt()
        # The bare "Current stage: discover" wording reads like a mode
        # declaration. The prompt must instead use "Work Phase" and
        # explicitly disclaim being a mode.
        assert "Work Phase" in prompt
        assert "work phase" in prompt
        assert "not a mode" in prompt.lower() or "not a user mode" in prompt.lower()
        # The ambiguous bare "Current stage:" phrase must not appear.
        assert "Current stage:" not in prompt


class TestSpecDataRouting:
    """Validate that ``__spec_data__:`` SystemMessages are intercepted and
    re-routed as spec_update events instead of leaking as visible bubble
    messages in the conversation.

    This test class exercises 2 scenarios: spec-data reroute and plain
    system message passthrough, to confirm the WebSocket handler's prefix
    detection works correctly. Spec JSON must never render as raw text in the
    chat because it is consumed by the frontend spec-card renderer, not the
    message stream.
    """

    def _make_handler(self):
        """Build a bare EncreWSHandler with a capturing _send.

        Skips __init__ and replaces _send with a recorder so the test can
        inspect exactly which WebSocket event types the dispatcher emitted.

        The dispatcher also heartbeats the session manager
        (mark_session_event) and mirrors agent_state on every frame, so the
        bare instance carries a minimal manager stub; without it the
        heartbeat raises before any frame leaves.

        Returns:
            tuple: the handler and the list of ``(msg_type, kwargs)`` frames
                it sent.
        """
        from encre_agent.transport.ws import EncreWSHandler
        handler = EncreWSHandler.__new__(EncreWSHandler)
        handler._manager = MagicMock()  # type: ignore[assignment]
        sent: list[tuple[str, dict]] = []

        async def _send(ws, msg_type, **kwargs):
            """Record every dispatched event instead of touching a real socket.

            Stores the event type and keyword payload in order so the test
            can assert which WebSocket messages the dispatcher produced.
            """
            sent.append((msg_type, kwargs))
        handler._send = _send  # type: ignore[assignment]
        # The dispatcher heartbeats the owning session manager on every
        # event (zombie-session detection). __init__ is skipped here, so
        # install a minimal stub -- a MagicMock would leak into the JSON
        # payload the test asserts on.
        class _ManagerStub:
            def mark_session_event(self, _sid: str) -> None:
                return None

        handler._manager = _ManagerStub()
        return handler, sent

    def test_verify_spec_data_is_rerouted_as_spec_update_and_not_leaked(self):
        """A '__spec_data__:' SystemMessage is re-routed as spec_update only.

        The handler must emit a single spec_update event carrying the parsed
        payload, and no system_message bubble, so the same data does not
        appear in both channels.
        """
        import asyncio
        import json
        from encre.utils.types import SystemMessage

        handler, sent = self._make_handler()
        spec_payload = {"title": "Demo", "sections": [], "status": "review"}
        event = SystemMessage(
            content="__spec_data__:" + json.dumps(spec_payload),
            kind="spec",
        )
        # Minimal session-info stand-in. A MagicMock would answer every
        # attribute probe with more mocks, which then reach json.dumps.
        class _AgentStub:
            session = None

        class _InfoStub:
            session_id = "s1"
            agent = _AgentStub()
            session = None

        info = _InfoStub()

        asyncio.run(handler._dispatch_event(ws=object(), _info=info, event=event))

        # The spec data is re-routed as a spec_update carrying the parsed spec.
        assert sent and sent[0][0] == "spec_update"
        assert sent[0][1]["spec"] == spec_payload
        assert sent[0][1]["status"] == "review"
        assert sent[0][1]["session_id"] == "s1"
        # It must not also leak as a system_message bubble.
        assert not any(t == "system_message" for t, _ in sent)

    def test_verify_plain_system_message_still_bubbles_as_system_message(self):
        """A SystemMessage without the '__spec_data__:' prefix still bubbles.

        The interception targets only the prefix, so a friendly notice is
        emitted as a system_message with its original content and continues to
        render in the chat stream.
        """
        import asyncio
        from encre.utils.types import create_system_message

        handler, sent = self._make_handler()
        event = create_system_message(
            "Specification generated. Review it.", kind="spec",
        )
        # Minimal session-info stand-in. A MagicMock would answer every
        # attribute probe with more mocks, which then reach json.dumps.
        class _AgentStub:
            session = None

        class _InfoStub:
            session_id = "s1"
            agent = _AgentStub()
            session = None

        info = _InfoStub()

        asyncio.run(handler._dispatch_event(ws=object(), _info=info, event=event))

        # A friendly non-spec notice still renders as a bubble in the stream.
        assert sent and sent[0][0] == "system_message"
        assert sent[0][1]["content"] == "Specification generated. Review it."
        assert sent[0][1]["kind"] == "spec"


class TestModeRunState:
    """The pause/resume flag is a real, persisted part of the mode session.

    Pausing must survive a reload or session switch; a genuine mode transition
    (or an exit) must re-arm the drive; and a same-mode echo (drive update,
    session reopen) must never silently resume a user-paused mode.
    """

    def test_pause_is_persisted_in_session_metadata(self):
        loop = _make_loop()
        pm = loop._mode_mgr
        loop.set_mode("goal")
        assert pm.mode_paused is False
        assert pm.set_run_state(True) is True
        assert pm.mode_paused is True
        assert loop.session.metadata.get("slash_command_mode_paused") is True
        assert pm.set_run_state(False) is False
        assert pm.mode_paused is False

    def test_mode_transition_rearms_the_drive(self):
        loop = _make_loop()
        pm = loop._mode_mgr
        loop.set_mode("spec")
        pm.set_run_state(True)
        assert pm.mode_paused is True
        # A genuine switch to a different mode clears the pause and runs.
        loop.set_mode("goal")
        assert pm.mode_paused is False
        # Exiting must not leave a stale pause behind for the next mode.
        pm.set_run_state(True)
        loop.set_mode("")
        assert pm.mode_paused is False

    def test_same_mode_echo_keeps_the_pause(self):
        loop = _make_loop()
        pm = loop._mode_mgr
        loop.set_mode("goal")
        pm.set_run_state(True)
        # A session reopen / drive update re-applies the same mode, which must
        # not silently clear the user's pause.
        loop.set_mode("goal")
        assert pm.mode_paused is True


class TestFixedModeDrives:
    """Drives are fixed by the mode, never chosen by the user.

    Goal installs an auto drive with a one-sentence prompt; spec installs a
    file drive; and the goal round cap is mapped from the settings budget.
    """

    @staticmethod
    def _ensure(loop, mode: str, prompt: str = "") -> dict | None:
        from types import SimpleNamespace

        from encre_agent.protocol.handlers.base import HandlerBase

        handler = object.__new__(HandlerBase)
        session = SimpleNamespace(agent=SimpleNamespace(loop=loop, config=loop.config))
        handler._ensure_fixed_drive(session, mode, goal_prompt=prompt)
        return loop._mode_mgr.drive

    def test_goal_mode_installs_one_sentence_auto_drive(self):
        loop = _make_loop()
        loop.config.goal_mode_max_turns = 25
        loop.set_mode("goal")
        drive = self._ensure(loop, "goal", "Ship the release")
        assert drive is not None
        assert drive["kind"] == "auto"
        assert drive["prompt"] == "Ship the release"
        assert drive["max_rounds"] == 25
        # A later re-arm must not overwrite the original goal sentence.
        assert self._ensure(loop, "goal")["prompt"] == "Ship the release"

    def test_spec_mode_installs_file_drive(self):
        loop = _make_loop()
        loop.set_mode("spec")
        drive = self._ensure(loop, "spec")
        assert drive is not None
        assert drive["kind"] == "file"

    def test_goal_round_cap_maps_settings_budgets(self):
        loop = _make_loop()
        loop.set_mode("goal")
        loop.config.goal_mode_max_turns = -1
        assert self._ensure(loop, "goal", "x")["max_rounds"] == 1000
        loop.set_mode("")  # Re-arm so the previous drive is dropped.
        loop.set_mode("goal")
        loop.config.goal_mode_max_turns = 0
        assert self._ensure(loop, "goal", "x")["max_rounds"] == 10


class TestSessionReadyModeBinding:
    """Every open frame carries the session's own persisted mode.

    The ready payload replays the mode, its drive, and the pause state from
    the session metadata, and must never leak one session's mode into another.
    """

    @staticmethod
    def _payload(loop, metadata: dict) -> dict:
        from types import SimpleNamespace

        from encre_agent.protocol.handlers.base import HandlerBase

        handler = object.__new__(HandlerBase)
        loop.session.metadata.update(metadata)
        session = SimpleNamespace(
            agent=SimpleNamespace(loop=loop, config=loop.config, session=loop.session),
        )
        return handler._session_mode_payload(session)

    def test_goal_session_replays_goal_with_auto_drive(self):
        loop = _make_loop()
        payload = self._payload(loop, {
            "slash_command_mode": "goal",
            "slash_command_drive": {
                "kind": "auto", "prompt": "sleep 60", "max_rounds": 10,
            },
        })
        assert payload["mode"] == "goal"
        assert payload["drive"]["kind"] == "auto"
        assert payload["drive"]["prompt"] == "sleep 60"

    def test_mode_payload_never_leaks_across_sessions(self):
        loop = _make_loop()
        with_mode = self._payload(loop, {"slash_command_mode": "spec"})
        loop.session.metadata.clear()
        without = self._payload(loop, {})
        assert with_mode["mode"] == "spec"
        assert with_mode["drive"] == {"kind": "file"}
        assert without["mode"] == ""
        assert without["drive"] is None

    def test_paused_state_is_replayed(self):
        loop = _make_loop()
        payload = self._payload(loop, {
            "slash_command_mode": "goal",
            "slash_command_mode_paused": True,
        })
        assert payload["paused"] is True


class TestPauseDoesNotStopTheSession:
    """The MSM is subordinate: pausing it never kills the running SSM.

    Pausing the mode drive must stop the drive while leaving the mode itself
    and the live turn intact.
    """

    def test_pause_handler_does_not_cancel_the_live_turn(self):
        from pathlib import Path

        src = (
            Path(__file__).resolve().parents[2]
            / "core" / "encre_agent" / "protocol" / "handlers" / "permissions.py"
        ).read_text(encoding="utf-8")
        start = src.index("async def _h_set_mode_run_state")
        end = src.index("async def _h_set_cdp_url", start)
        body = "\n".join(
            ln for ln in src[start:end].splitlines() if not ln.strip().startswith("#")
        )
        assert "_cancel_local_session" not in body
        assert "_pm.set_run_state(msg.paused)" in body

    def test_paused_flag_stops_the_drive_but_keeps_the_mode(self):
        loop = _make_loop()
        loop.set_mode("goal")
        loop._mode_mgr.set_drive({
            "kind": "auto", "prompt": "ship", "max_rounds": 10,
        })
        loop._mode_mgr.set_run_state(True)
        # The drive is stopped, but the mode and its configuration remain.
        assert loop.config.slash_command_mode == "goal"
        assert loop._mode_mgr.drive is not None
        assert loop._mode_mgr.mode_paused is True


def test_unsent_mode_is_discarded_until_a_run_starts():
    """Pre-send activation must not leave an 'active' mode on an empty chat.

    Until a run actually starts, the unsent mode is discarded so an empty
    conversation does not keep a mode it never sent.
    """
    from types import SimpleNamespace

    from encre_agent.protocol.handlers.base import HandlerBase

    loop = _make_loop()
    loop.set_mode("goal")
    info = SimpleNamespace(
        session_id="s1",
        agent=SimpleNamespace(session=loop.session, loop=loop),
    )
    assert HandlerBase._discard_unsent_mode(None, info) is True
    assert loop.config.slash_command_mode == ""

    loop.set_mode("goal")
    loop.session.metadata["slash_command_mode_started"] = True
    assert HandlerBase._discard_unsent_mode(None, info) is False
    assert loop.config.slash_command_mode == "goal"
