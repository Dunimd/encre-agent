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

"""Tests for the standing goal that drives an approved goal/spec to the end.

An approval is the first step, not the last: the reviewed artifacts are
installed as the session's goal (``session.metadata['active_goal']``), the
stop path refuses to end the run while checklist items remain, and the mode
is left only once every item is done, the drive has genuinely stalled, or the
user exits the mode by hand.

Coverage: item extraction from every supported source, progress/push-budget
bookkeeping, activation on review approval for both modes, the three
stop-path outcomes (push / complete / stall), goal lifetime against user
exit and session reload, the re-enabled verification ladder, and the
working-set checklist the model is shown while the goal is live.
"""

import os
import tempfile
from unittest.mock import MagicMock, patch

from encre.config import EncreConfig
from encre.loop import EncreLoop
from encre.loop.tool_execution import handle_goal_complete
from encre.loop.turn_ctx import TurnContext, TurnExit
from encre.recovery import PostStreamAction, PostStreamDecision
from encre.modes.goal import (
    ACTIVE,
    DONE,
    GOAL_META_KEY,
    MAX_ITEMS,
    PENDING,
    ActiveGoal,
    GoalItem,
    build_continue_message,
    build_incomplete_message,
    extract_items,
    normalize_status,
)
from encre.session import EncreSession
from encre.utils.types import Finish

#: The live lookup of the user-configured turn budget (config/ui.json).
#: Pinned to "not configured" wherever a test exercises the automatic policy,
#: so a developer's own UI settings cannot change what the suite asserts.
_TURN_LIMIT_LOOKUP = "encre.modes.goal._configured_turn_limit"

# ── Harness ──────────────────────────────────────────────────────────


def _make_loop(session: EncreSession | None = None) -> EncreLoop:
    """Build an EncreLoop whose backend is a mock, so no provider is contacted."""
    config = EncreConfig(
        model="gpt-5.6",
        backend_type="openai",
        permission_mode="default",
        max_turns=10,
        max_tokens=4096,
        log_level="ERROR",
        enable_prompt_caching=False,
    )
    session = session or EncreSession(config)
    with patch("encre.loop.create_backend") as mock_create_backend:
        mock_backend = MagicMock()
        mock_backend.supports_tool_calling.return_value = True
        mock_backend.supports_prompt_caching.return_value = False
        mock_backend.context_window_size.return_value = 128000
        mock_create_backend.return_value = mock_backend
        return EncreLoop(config=config, session=session)


def _seed_plan_items(loop: EncreLoop, statuses: list[str]) -> None:
    loop.session.plan_items = [
        {"id": f"t{i}", "text": f"Item {i}", "status": status} for i, status in enumerate(statuses)
    ]


def _activate(loop: EncreLoop, statuses: list[str], kind: str = "goal") -> None:
    """Enter *kind* mode and approve a review, installing the standing goal."""
    loop.set_mode(kind)
    _seed_plan_items(loop, statuses)
    loop.session.metadata["reviews"] = [{
        "review_id": "rv1",
        "mode": kind,
        "status": "review",
        "content": f"My {kind}",
        "files": [],
    }]
    loop.resolve_review("rv1", True)


def _make_turn(loop: EncreLoop, text: str = "All set.") -> TurnContext:
    t = TurnContext("do the work", None, "", loop.config.slash_command_mode, None)
    t.text_parts = [text]
    return t


async def _drive_stop(loop: EncreLoop, t: TurnContext) -> list:
    """Run the real post-stream phase and collect what it emitted.

    Only the two inputs that gate the reach of the goal check are stubbed --
    the post-stream classifier (there is no model to classify) and the
    verification ledger (nothing was touched on disk in these tests).  The
    goal gate itself, the mode transitions and the session writes are real.
    """
    loop.recovery_engine.decide_post_stream = (
        lambda **_kwargs: PostStreamDecision(PostStreamAction.FALL_THROUGH)
    )
    events: list = []
    with patch.object(loop._verif_ledger, "unverified_files", return_value=[]):
        try:
            async for event in loop._phase_post_stream(t):
                events.append(event)
        except TurnExit:
            pass
    return events


def _finish_of(events: list) -> Finish | None:
    return next((e for e in events if isinstance(e, Finish)), None)


def _last_system_message(loop: EncreLoop) -> str:
    """Last drive-injected message (the goal nudge or completion note).

    The goal gate delivers these as synthetic USER turns -- a mid-conversation
    ``system`` message is hoisted into the provider's system prompt, so it never
    reaches the model as a new turn.  Both carriers are accepted here.
    """
    for message in reversed(loop.session.messages):
        role = message.get("role")
        if role == "system" or (role == "user" and message.get("is_synthetic")):
            return str(message.get("content") or "")
    return ""


# ── Extraction ───────────────────────────────────────────────────────


class TestGoalItemExtraction:
    """Every supported source of checklist items, and their priority order."""

    def test_verify_plan_items_win_over_artifact_checkboxes(self):
        """The live todo list outranks the artifact when both exist.

        The todo list is session-persisted with current statuses, so it
        describes the work as it actually stands; the artifact is the
        original draft.  Reading the newer source keeps the gate honest.
        """
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "plan.md")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("## Checklist\n- [ ] from the file\n")
            items = extract_items(
                files=[path],
                plan_items=[{"id": "t1", "text": "from the tool", "status": "active"}],
            )
        assert [i.text for i in items] == ["from the tool"]
        assert items[0].status == ACTIVE

    def test_verify_checkbox_states_map_to_item_status(self):
        """``[x]`` is done, ``[~]`` is active, and an empty box is pending."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "plan.md")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("- [x] finished thing\n- [~] current thing\n- [ ] later thing\n")
            items = extract_items(files=[path])
        assert [(i.text, i.status) for i in items] == [
            ("finished thing", DONE),
            ("current thing", ACTIVE),
            ("later thing", PENDING),
        ]

    def test_verify_spec_sections_become_pending_items(self):
        """A spec with no checklist still yields its section titles as work."""
        sections = [{"title": "Auth"}, {"title": "Storage"}]
        assert [i.text for i in extract_items(spec_sections=sections)] == ["Auth", "Storage"]

    def test_verify_headings_skip_structural_sections(self):
        """Document furniture is not a deliverable.

        Overview/Checklist/Notes are scaffolding around the work; treating
        them as items would leave the gate permanently unfinished.
        """
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "spec.md")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("## Overview\nprose\n## Checklist\n- [ ] real item\n## Implement parser\n")
            items = extract_items(files=[path])
        assert [i.text for i in items] == ["real item"]

    def test_verify_numbered_list_is_the_last_resort(self):
        """A prose plan with no checkboxes still becomes a checklist."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "plan.md")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("1. Wire the router\n2. Add the handler\n")
            assert [i.text for i in extract_items(files=[path])] == [
                "Wire the router", "Add the handler",
            ]

    def test_verify_duplicate_items_collapse_and_size_is_capped(self):
        """Repeated spellings are one item, and the list is bounded.

        An unbounded checklist would make the stop gate meaningless and the
        prompt block enormous, so extraction caps at ``MAX_ITEMS``.
        """
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "plan.md")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("- [ ] Same item.\n- [ ] same item\n")
                for i in range(MAX_ITEMS + 20):
                    fh.write(f"- [ ] distinct item {i}\n")
            items = extract_items(files=[path])
        assert len(items) == MAX_ITEMS
        assert sum(1 for i in items if i.text.lower().startswith("same")) == 1

    def test_verify_no_source_declares_no_items(self):
        """Nothing on disk and nothing in the todo list means no invention.

        The caller falls back to the single-pass behaviour instead of being
        handed a fabricated objective.
        """
        assert extract_items() == []
        assert extract_items(files=[], plan_items=[], spec_sections=[])[:0] == []

    def test_verify_status_aliases_cover_both_vocabularies(self):
        """The todo tool's spellings and the goal's own map onto three states."""
        assert normalize_status("in_progress") == ACTIVE
        assert normalize_status("completed") == DONE
        assert normalize_status("todo") == PENDING
        assert normalize_status("nonsense") == PENDING


# ── Progress and push budget ─────────────────────────────────────────


class TestGoalProgress:
    """Completion arithmetic and the no-progress budget that stops a stall."""

    def test_verify_progress_tracks_done_items(self):
        """``drives`` is only true while the goal is approved and non-empty."""
        goal = ActiveGoal(kind="goal", items=[
            GoalItem("a", "one", DONE), GoalItem("b", "two", PENDING),
        ])
        assert goal.total == 2 and goal.done_count() == 1
        assert goal.next_pending().text == "two"
        assert goal.is_complete() is False
        assert goal.drives is True
        goal.items[1].status = DONE
        assert goal.is_complete() is True

    def test_verify_empty_goal_never_drives(self):
        """An approved-but-itemless goal is stored but gates nothing."""
        assert ActiveGoal(kind="spec").drives is False
        assert ActiveGoal(kind="spec", approved=False, items=[GoalItem("a", "x")]).drives is False

    def test_verify_sync_follows_statuses_without_dropping_items(self):
        """Checking an item off in the todo tool advances the goal, and a
        trimmed todo list cannot silently shorten the approved objective."""
        goal = ActiveGoal(kind="goal", items=[
            GoalItem("t1", "one", PENDING), GoalItem("t2", "two", PENDING),
        ])
        assert goal.sync_items([{"id": "t1", "text": "one", "status": "done"}]) is True
        assert goal.done_count() == 1
        assert goal.total == 2, "a dropped todo entry must not drop the goal item"

    def test_verify_sync_adopts_new_work_as_pending(self):
        """Work added to the todo list joins the objective and must be done."""
        goal = ActiveGoal(kind="goal", items=[GoalItem("t1", "one", DONE)])
        assert goal.sync_items([{"id": "t9", "text": "new work", "status": "pending"}]) is True
        assert goal.is_complete() is False

    def test_verify_push_budget_resets_on_progress(self):
        """Pushes are bounded only while nothing gets done.

        A long objective keeps being driven for as long as it advances; only
        a model that made no progress over a full budget is treated as stalled.
        """
        goal = ActiveGoal(kind="goal", items=[GoalItem("a", "one", PENDING)])
        # Pin the automatic policy: the live UI store may carry an explicit
        # turn budget (0, -1 or a cap) that would otherwise override it.
        with patch(_TURN_LIMIT_LOOKUP, return_value=None):
            assert goal.nudge_budget == 8
            for _ in range(goal.nudge_budget):
                assert goal.note_push() is True
            assert goal.note_push() is False, "budget spent with no progress"
            goal.items[0].status = DONE
            assert goal.note_push() is True, "progress must refill the budget"
            assert goal.nudges == 1

    def test_verify_messages_name_the_next_item_and_the_stall(self):
        """The continue nudge is actionable; the stall report is explicit."""
        goal = ActiveGoal(kind="goal", items=[
            GoalItem("a", "one", DONE), GoalItem("b", "two", PENDING),
        ])
        message = build_continue_message(goal)
        assert "1/2" in message and "two" in message
        assert "do not ask whether to continue" in message
        stalled = build_incomplete_message(goal)
        assert stalled.startswith("goal_incomplete:") and "1 of 2" in stalled


# ── Activation on approval ───────────────────────────────────────────


class TestApprovalInstallsGoal:
    """Approving a review turns the artifacts into the session's objective."""

    def test_verify_review_approval_keeps_mode_and_releases_the_gate(self):
        """Approval releases writes for the implementation pass without
        dropping the mode -- a half-finished objective must stay visible."""
        loop = _make_loop()
        _activate(loop, [PENDING, PENDING], kind="goal")
        assert loop.config.slash_command_mode == "goal"
        assert loop.goal_mode_active is True
        assert loop.mode_gate_released is True
        assert loop._mode_mgr.goal_implementing is True
        goal = loop._mode_mgr.active_goal
        assert goal is not None and goal.kind == "goal" and goal.total == 2

    def test_verify_spec_approval_installs_goal_and_opens_the_write_gate(self):
        """The spec engine's approval is in-memory and dies with a reload, so
        an approved spec goal must count as approval on its own."""
        loop = _make_loop()
        _activate(loop, [PENDING], kind="spec")
        assert loop._mode_mgr.spec_write_allowed(None) is True
        assert loop._mode_mgr.active_goal.kind == "spec"

    def test_verify_goal_is_persisted_on_the_session(self):
        """The objective lives on ``session.metadata``, not in a run local."""
        loop = _make_loop()
        _activate(loop, [PENDING], kind="goal")
        raw = loop.session.metadata.get(GOAL_META_KEY)
        assert isinstance(raw, dict) and raw["kind"] == "goal"
        assert ActiveGoal.from_dict(raw).total == 1

    def test_verify_itemless_approval_keeps_the_single_pass(self):
        """An artifact declaring no checklist still approves for one pass,
        but there is nothing for the gate to drive."""
        loop = _make_loop()
        loop.set_mode("goal")
        loop.session.metadata["reviews"] = [{
            "review_id": "rv1", "mode": "goal", "status": "review",
            "content": "An objective with no checklist", "files": [],
        }]
        loop.resolve_review("rv1", True)
        assert loop.mode_gate_released is True
        assert loop._mode_mgr.goal_implementing is False

    def test_verify_rejection_installs_no_goal(self):
        """A rejected review leaves the objective unset."""
        loop = _make_loop()
        loop.set_mode("goal")
        _seed_plan_items(loop, [PENDING])
        loop.session.metadata["reviews"] = [{
            "review_id": "rv1", "mode": "goal", "status": "review",
            "content": "My objective", "files": [],
        }]
        loop.resolve_review("rv1", False)
        assert loop._mode_mgr.active_goal is None
        assert loop._mode_mgr.goal_implementing is False


# ── The stop gate ────────────────────────────────────────────────────


class TestStopGateDrivesTheGoal:
    """A clean text-only finish is not an ending while items remain."""

    async def test_verify_stop_with_items_left_pushes_the_next_turn(self):
        """The turn is continued instead of ended, with the next item named."""
        loop = _make_loop()
        _activate(loop, [PENDING, PENDING], kind="goal")
        t = _make_turn(loop)
        await _drive_stop(loop, t)
        assert t.do_continue is True
        message = _last_system_message(loop)
        assert "GOAL GOAL" in message and "Item 0" in message
        assert loop.config.slash_command_mode == "goal"
        assert loop._mode_mgr.goal_implementing is True

    async def test_verify_stop_with_every_item_done_closes_the_goal(self):
        """Completion ends the run, clears the goal and PAUSES the mode.

        The mode bar is user-owned: finishing the checklist must not make it
        disappear mid-conversation; it stays visible in the paused state.
        """
        loop = _make_loop()
        _activate(loop, [DONE, DONE], kind="goal")
        t = _make_turn(loop)
        events = await _drive_stop(loop, t)
        assert t.do_continue is False
        finish = _finish_of(events)
        assert finish is not None and finish.reason == "stop" and not finish.error
        assert loop.config.slash_command_mode == "goal"
        assert loop._mode_mgr.mode_paused is True
        assert loop._mode_mgr.active_goal is None
        assert loop._mode_mgr.goal_completed is True

    async def test_verify_completed_item_is_not_pushed_again(self):
        """One outstanding item keeps the drive alive after the first is done."""
        loop = _make_loop()
        _activate(loop, [DONE, PENDING, DONE], kind="goal")
        t = _make_turn(loop)
        await _drive_stop(loop, t)
        assert t.do_continue is True
        assert "2/3" in _last_system_message(loop)

    async def test_verify_stalled_drive_blocks_the_finish_and_keeps_the_mode(self):
        """No progress over a full budget is reported, not hidden.

        Ending cleanly here would hand back a partial result as if it were
        the delivered objective; instead the finish carries ``goal_incomplete``
        and the mode stays on so the user can still see what is in flight.
        """
        with patch(_TURN_LIMIT_LOOKUP, return_value=None):
            loop = _make_loop()
            _activate(loop, [PENDING, PENDING], kind="goal")
            budget = loop._mode_mgr.active_goal.nudge_budget
            for _ in range(budget):
                assert _finish_of(await _drive_stop(loop, _make_turn(loop))) is None
            events = await _drive_stop(loop, _make_turn(loop))
        finish = _finish_of(events)
        assert finish is not None
        assert finish.error_code == "goal_incomplete"
        assert finish.error_category == "goal"
        assert finish.error.startswith("goal_incomplete:")
        assert loop.config.slash_command_mode == "goal"
        assert loop._mode_mgr.goal_implementing is True

    async def test_verify_drafting_without_approval_is_not_driven(self):
        """With no approved goal, the mode still ends on the text-only turn.

        Drafting is not the objective; treating a text-only turn as an
        unfinished objective would loop forever.
        """
        loop = _make_loop()
        loop.set_mode("goal")
        t = _make_turn(loop, "Here is the plan I propose.")
        events = await _drive_stop(loop, t)
        assert t.do_continue is False
        finish = _finish_of(events)
        assert finish is not None and finish.reason == "stop" and not finish.error

    async def test_verify_spec_mode_is_driven_too(self):
        """Spec mode is driven too: an approved spec is an objective."""
        loop = _make_loop()
        _activate(loop, [PENDING], kind="spec")
        t = _make_turn(loop)
        await _drive_stop(loop, t)
        assert t.do_continue is True
        assert "GOAL SPEC" in _last_system_message(loop)


# ── Lifetime: user exit, mode switch, reload ─────────────────────────


class TestGoalCompleteTool:
    """goal_complete is the shared explicit completion signal for goal/spec."""

    async def test_goal_complete_finishes_approved_spec_drive(self):
        loop = _make_loop()
        _activate(loop, [PENDING], kind="spec")
        t = _make_turn(loop)
        p = {"name": "goal_complete", "client_id": "call-1", "id": "call-1"}

        events = [ev async for ev in handle_goal_complete(loop, t, p)]

        assert events
        assert p.get("skip") is True and not p.get("error")
        assert loop._mode_mgr.mode_paused is True
        assert loop._mode_mgr.goal_completed is True
        assert loop._mode_mgr.active_goal is None
        assert loop.config.slash_command_mode == "spec"

    async def test_goal_complete_rejected_during_spec_review(self):
        loop = _make_loop()
        loop.set_mode("spec")
        t = _make_turn(loop)
        p = {"name": "goal_complete", "client_id": "call-1", "id": "call-1"}

        events = [ev async for ev in handle_goal_complete(loop, t, p)]

        assert events
        assert p.get("skip") is True
        assert "submit_review" in str(p.get("error") or "")
        assert loop._mode_mgr.mode_paused is False

    async def test_goal_complete_rejected_in_normal_mode(self):
        loop = _make_loop()
        t = _make_turn(loop)
        p = {"name": "goal_complete", "client_id": "call-1", "id": "call-1"}

        events = [ev async for ev in handle_goal_complete(loop, t, p)]

        assert events
        assert p.get("skip") is True
        assert "goal or spec" in str(p.get("error") or "")
        assert loop._mode_mgr.mode_paused is False


class TestGoalLifetime:
    """The goal ends when the work ends or the user leaves the mode."""

    def test_verify_user_exit_abandons_the_goal(self):
        """Leaving the mode by hand is the user's override of the drive."""
        loop = _make_loop()
        _activate(loop, [PENDING, PENDING], kind="goal")
        assert loop._mode_mgr.goal_implementing is True
        loop.set_mode("")
        assert loop._mode_mgr.active_goal is None
        assert loop._mode_mgr.goal_implementing is False

    def test_verify_switching_between_modes_abandons_the_previous_goal(self):
        """Goal and spec are separate objectives; switching ends the old one."""
        loop = _make_loop()
        _activate(loop, [PENDING], kind="goal")
        loop.set_mode("spec")
        assert loop._mode_mgr.active_goal is None

    def test_verify_goal_survives_a_session_reload(self):
        """The objective outlives the process that approved it.

        A reloaded session must still be driven: the mode is restored and the
        goal is read back from metadata, so an interrupted implementation
        continues instead of silently becoming a normal session.
        """
        loop = _make_loop()
        _activate(loop, [DONE, PENDING], kind="goal")
        data = loop.session.to_dict()

        config = EncreConfig()
        restored = EncreSession.from_dict(data, config)
        with patch("encre.loop.create_backend") as mock_create_backend:
            mock_create_backend.return_value = MagicMock()
            revived = EncreLoop(config=config, session=restored)
        revived.set_mode("goal")
        assert revived._mode_mgr.goal_implementing is True
        assert revived._mode_mgr.active_goal.done_count() == 1

    def test_verify_resuming_the_same_mode_does_not_drop_the_goal(self):
        """Restoring a persisted mode is not a mode change: the goal stays."""
        loop = _make_loop()
        _activate(loop, [PENDING], kind="goal")
        loop.set_mode("goal")
        assert loop._mode_mgr.goal_implementing is True

    async def test_verify_reloaded_goal_still_drives_the_stop_path(self):
        """A resumed goal is enforced exactly like a freshly approved one."""
        loop = _make_loop()
        _activate(loop, [PENDING], kind="goal")
        data = loop.session.to_dict()

        config = EncreConfig()
        restored = EncreSession.from_dict(data, config)
        with patch("encre.loop.create_backend") as mock_create_backend:
            mock_create_backend.return_value = MagicMock()
            revived = EncreLoop(config=config, session=restored)
        revived.set_mode("goal")
        t = _make_turn(revived)
        await _drive_stop(revived, t)
        assert t.do_continue is True


# ── Verification ladder and context ──────────────────────────────────


class TestVerifyLadderAndContext:
    """Approval re-arms verification, and the model is shown the checklist."""

    def test_verify_ladder_reopens_for_the_implementation_pass(self):
        """Drafting suspends verification (there is no code yet); the
        implementation pass is exactly where the ladder matters."""
        loop = _make_loop()
        pm = loop._mode_mgr
        assert pm.verify_ladder_allowed("goal") is False
        assert pm.verify_ladder_allowed("spec") is False
        _activate(loop, [PENDING], kind="goal")
        assert pm.verify_ladder_allowed("goal") is True
        assert pm.verify_ladder_allowed("") is True

    def test_verify_working_set_shows_the_approved_checklist(self):
        """The live goal wins in the working set: it is the contract the stop
        gate enforces, so the model sees it with current statuses."""
        loop = _make_loop()
        _activate(loop, [DONE, PENDING], kind="goal")
        ws = loop._working_set.build_working_set()
        assert [p["description"] for p in ws["plans"]] == ["[x] Item 0", "[ ] Item 1"]
        prompt = loop._build_working_set_prompt()
        assert "Checklist:" in prompt and "[x] Item 0" in prompt
        assert "1/2" in prompt

    def test_verify_working_set_falls_back_to_the_todo_list(self):
        """Without a goal the session's own task list is still shown."""
        loop = _make_loop()
        _seed_plan_items(loop, [PENDING, ACTIVE])
        ws = loop._working_set.build_working_set()
        assert [p["description"] for p in ws["plans"]] == ["[ ] Item 0", "[~] Item 1"]


class TestGoalModeCompletion:
    """Completion stops the drive but keeps the mode (the bar is persistent)."""

    def test_complete_goal_mode_pauses_drive_and_keeps_mode(self):
        loop = _make_loop()
        loop.set_mode("goal")
        loop._mode_mgr.set_drive({
            "kind": "auto", "prompt": "ship it", "max_rounds": 10,
        })
        loop._mode_mgr.complete_goal_mode()
        assert loop.config.slash_command_mode == "goal"
        assert loop.goal_mode_active is True
        assert loop._mode_mgr.mode_paused is True
        assert loop._mode_mgr.goal_completed is True
        assert loop._mode_mgr.drive is not None

    def test_auto_drive_signature_detects_identical_rounds(self):
        from encre.loop.stability import drive_signature as _auto_drive_signature

        def msgs(cmd: str):
            return [
                {"role": "user", "content": "goal"},
                {"role": "assistant", "content": "", "tool_calls": [
                    {"function": {"name": "bash", "arguments": cmd}},
                ]},
                {"role": "tool", "content": "done"},
            ]

        same_a = _auto_drive_signature(msgs('{"command": "sleep 60"}'))
        same_b = _auto_drive_signature(msgs('{"command": "sleep 60"}'))
        other = _auto_drive_signature(msgs('{"command": "ls"}'))
        assert same_a is not None and same_a == same_b
        assert same_a != other

    async def test_identical_auto_round_stops_the_goal(self):
        """The same tool call twice means the drive is spinning, not working."""
        loop = _make_loop()
        loop.set_mode("goal")
        loop._mode_mgr.set_drive({
            "kind": "auto", "prompt": "sleep 60", "max_rounds": 1000,
        })

        def _round():
            loop.session.messages.extend([
                {"role": "user", "content": "sleep 60"},
                {"role": "assistant", "content": "", "tool_calls": [
                    {"id": "t1", "function": {
                        "name": "bash", "arguments": '{"command": "sleep 60"}',
                    }},
                ]},
                {"role": "tool", "content": "done"},
            ])

        _round()
        first = await _drive_stop(loop, _make_turn(loop, "slept"))
        assert not any(getattr(e, "reason", "") == "stop" for e in first)
        assert loop.config.slash_command_mode == "goal"
        _pushed = [
            m for m in loop.session.messages
            if m.get("role") == "user" and m.get("is_synthetic")
        ]
        assert _pushed and "goal_complete" in _pushed[-1]["content"]

        _round()
        second = await _drive_stop(loop, _make_turn(loop, "slept again"))
        finish = _finish_of(second)
        assert finish is not None and finish.reason == "stop"
        assert loop.config.slash_command_mode == "goal"
        assert loop._mode_mgr.mode_paused is True
        assert loop._mode_mgr.goal_completed is True


class TestAutoRoundsShareOneUserTurn:
    """A state-machine run is ONE user turn in the session file."""

    def test_auto_round_messages_carry_the_same_user_turn(self):
        loop = _make_loop()
        # The synthetic prompt must be stamped BEFORE the next round's message:
        # compute the turn from the live list, exactly like add_message does.
        loop.session.add_message("user", "sleep 60")
        first_turn = loop.session.messages[-1]["user_turn"]
        loop.session.add_message(
            "user", "Continue the goal: sleep 60", is_synthetic=True,
        )
        # A synthetic round does not advance the real-user turn counter.
        assert loop.session._current_user_turn() == first_turn
        loop.session.add_message("assistant", "done again")
        # Auto round messages belong to the SAME real user turn.
        assert loop.session.messages[-2]["user_turn"] == first_turn
        assert loop.session.messages[-1]["user_turn"] == first_turn
        # A REAL new user message opens a new turn.
        loop.session.add_message("user", "a different task")
        assert loop.session.messages[-1]["user_turn"] == first_turn + 1


class TestAutoDriveRoundIsPersisted:
    """The answer that was streamed must be in the session file, not skipped."""

    async def test_round_answer_is_materialized_before_the_next_prompt(self):
        loop = _make_loop()
        loop.set_mode("goal")
        loop._mode_mgr.set_drive({
            "kind": "auto", "prompt": "ship it", "max_rounds": 10,
        })
        loop.session.add_message("user", "ship it")
        loop.session.add_message("assistant", "first answer")

        await _drive_stop(loop, _make_turn(loop, "round two answer"))

        msgs = loop.session.messages
        syn_idx = max(
            i for i, m in enumerate(msgs)
            if m.get("role") == "user" and m.get("is_synthetic")
        )
        assert syn_idx > 0
        assert msgs[syn_idx - 1]["role"] == "assistant"
        assert "round two answer" in (msgs[syn_idx - 1].get("content") or "")
        assert sum(1 for m in msgs if m.get("role") == "assistant") == 2


class TestFinishingRoundsPersistTheAnswer:
    """A round that ENDS the drive must still be written to the session."""

    @staticmethod
    def _assistant_texts(loop: EncreLoop) -> list[str]:
        return [
            str(m.get("content") or "")
            for m in loop.session.messages
            if m.get("role") == "assistant"
        ]

    async def test_paused_finish_keeps_the_streamed_answer(self):
        # The user pauses while the round runs; the round ends normally and
        # its answer must survive in the transcript.
        loop = _make_loop()
        loop.set_mode("goal")
        loop._mode_mgr.set_drive({
            "kind": "auto", "prompt": "ship it", "max_rounds": 10,
        })
        loop._mode_mgr.set_run_state(True)

        events = await _drive_stop(loop, _make_turn(loop, "paused answer"))

        assert _finish_of(events) is not None
        assert self._assistant_texts(loop) == ["paused answer"]

    async def test_goal_text_only_finish_is_persisted(self):
        # No drive, no standing goal: the plain answer is the deliverable.
        loop = _make_loop()
        loop.set_mode("goal")

        events = await _drive_stop(loop, _make_turn(loop, "final answer"))

        assert _finish_of(events) is not None
        assert self._assistant_texts(loop) == ["final answer"]

    async def test_spec_completion_keeps_the_final_report(self):
        # Spec is file-driven, so no auto drive sits above the checklist gate.
        loop = _make_loop()
        _activate(loop, ["done"], kind="spec")

        events = await _drive_stop(loop, _make_turn(loop, "all done report"))

        assert _finish_of(events) is not None
        assert self._assistant_texts(loop)[-1] == "all done report"
        assert _last_system_message(loop)
