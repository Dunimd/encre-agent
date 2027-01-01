# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

"""Proactive governor duty tests: fade hints and self-directed windows.

Locks three behaviours of ``improve/evolution/proactive.py``:
- a memory review plan carries the type-aware retention fade candidates into
  the prompt as hints (the model decides; the store only measured);
- when no owed duty is due, a proven-useful governor plans a rate-limited
  ``self_directed`` window instead of returning ``None``;
- the self-directed timestamp persists across governor instances so a restart
  cannot reset the cooldown.
"""


from encre.improve.evolution import proactive as proactive_mod
from encre.improve.evolution.proactive import ProactiveGovernor

NOON = 1_700_000_000.0

BASE_CFG = {
    "autonomy_enabled": True,
    "autonomy_idle_after": 60.0,
    "autonomy_daily_budget": 6,
    "autonomy_quiet_start": 0,
    "autonomy_quiet_end": 0,
    "autonomy_max_turns": 4,
    "autonomy_self_directed": True,
    "autonomy_self_directed_interval": 3600.0,
}

GROOM = {
    "qualifies": True,
    "reasons": ["fade candidates: 1"],
    "fade_candidates": 2,
    "fade_details": [
        {
            "id": "ep-1",
            "type": "episode",
            "decay_score": 0.02,
            "age_days": 20,
            "half_life_days": 14,
            "importance": 0.4,
            "durable": False,
            "protected": False,
            "content": "chatted about the weather",
        }
    ],
}


def _governor(monkeypatch, tmp_path, cfg: dict | None = None) -> ProactiveGovernor:
    config = dict(BASE_CFG)
    config.update(cfg or {})
    monkeypatch.setattr(proactive_mod, "_hot_config", lambda: dict(config))
    monkeypatch.setattr(
        ProactiveGovernor,
        "_state_path",
        staticmethod(lambda: tmp_path / "proactive_state.json"),
    )
    gov = ProactiveGovernor()
    gov._last_activity = 0.0
    return gov


def test_memory_review_plan_carries_fade_hints(monkeypatch, tmp_path):
    gov = _governor(monkeypatch, tmp_path)
    plan = gov.memory_review_plan(dict(BASE_CFG), GROOM)
    assert plan.kind == "memory_groom"
    assert "fade_candidates=2" in plan.prompt
    assert "ep-1" in plan.prompt
    assert "episode" in plan.prompt


def test_memory_review_outranks_self_directed(monkeypatch, tmp_path):
    gov = _governor(monkeypatch, tmp_path)
    plan = gov.plan([], memory_groom=GROOM, now=NOON)
    assert plan is not None
    assert plan.kind == "memory_groom"
    assert gov._last_self_directed_at == 0.0


def test_self_directed_planned_when_no_duty_is_due(monkeypatch, tmp_path):
    gov = _governor(monkeypatch, tmp_path)
    plan = gov.plan([], now=NOON)
    assert plan is not None
    assert plan.kind == "self_directed"
    assert plan.key == "self-directed"
    assert "this window is yours" in plan.prompt
    assert gov._last_self_directed_at == NOON


def test_self_directed_respects_interval_and_persists(monkeypatch, tmp_path):
    gov = _governor(monkeypatch, tmp_path)
    first = gov.plan([], now=NOON)
    assert first is not None and first.kind == "self_directed"
    gov.finish_run(first)

    # Inside the interval: no second window.
    assert gov.plan([], now=NOON + 600.0) is None

    # A fresh governor restores the timestamp from disk: restart cannot reset
    # the cooldown.
    restarted = _governor(monkeypatch, tmp_path)
    assert restarted._last_self_directed_at == NOON
    assert restarted.plan([], now=NOON + 600.0) is None

    # Past the interval the window opens again.
    again = gov.plan([], now=NOON + 3601.0)
    assert again is not None and again.kind == "self_directed"


def test_self_directed_gated_by_usefulness(monkeypatch, tmp_path):
    gov = _governor(monkeypatch, tmp_path)
    gov._usefulness.restore(0.1)
    assert gov.plan([], now=NOON) is None


def test_self_directed_can_be_switched_off(monkeypatch, tmp_path):
    gov = _governor(monkeypatch, tmp_path, {"autonomy_self_directed": False})
    assert gov.plan([], now=NOON) is None


def test_usefulness_blends_single_verdict_from_prior(monkeypatch, tmp_path):
    gov = _governor(monkeypatch, tmp_path)
    assert gov._usefulness.value == 0.5
    # One ignored verdict pulls the prior down by one alpha step, not to zero.
    assert abs(gov._usefulness.update(0.0) - 0.35) < 1e-9


def test_stale_low_usefulness_recovers_toward_prior(monkeypatch, tmp_path):
    gov = _governor(monkeypatch, tmp_path)
    gov._usefulness.restore(0.05)
    gov._usefulness_at = NOON - 3 * 86400.0
    plan = gov.plan([], now=NOON)
    assert plan is not None and plan.kind == "self_directed"


def test_daily_budget_persists_across_restart(monkeypatch, tmp_path):
    gov = _governor(monkeypatch, tmp_path)
    first = gov.plan([], now=NOON)
    assert first is not None
    restarted = _governor(monkeypatch, tmp_path)
    assert restarted._budget.spent(NOON) == 1


def test_watch_event_sequence_is_urgent_and_persists(monkeypatch, tmp_path):
    gov = _governor(
        monkeypatch,
        tmp_path,
        {"autonomy_self_directed": False, "autonomy_watch_interval": 1800.0},
    )
    due = {
        "due": True,
        "reason": "session event: state:running",
        "firmiana_goals": 0,
        "session_goals": 0,
        "running_sessions": 1,
        "event_seq": 7,
    }
    first = gov.plan([], watch_due=due, now=NOON)
    assert first is not None and first.kind == "goal_watch"
    assert gov._last_watch_at == NOON
    assert gov._last_watch_event_seq == 7
    assert gov.snapshot()["last_watch_event_seq"] == 7
    gov.finish_run(first)

    # Same event inside the 1800s watch interval is not re-run.
    assert gov.plan([], watch_due=due, now=NOON + 5.0) is None

    # A newer session event bypasses the interval immediately.
    due_next = dict(due, event_seq=8, reason="session event: state:awaiting_approval")
    urgent = gov.plan([], watch_due=due_next, now=NOON + 10.0)
    assert urgent is not None and urgent.kind == "goal_watch"
    gov.finish_run(urgent)

    restarted = _governor(
        monkeypatch,
        tmp_path,
        {"autonomy_self_directed": False, "autonomy_watch_interval": 1800.0},
    )
    assert restarted._last_watch_event_seq == 8
    assert restarted.plan([], watch_due=due_next, now=NOON + 20.0) is None


def test_governor_wake_runs_tick_without_waiting_for_interval():
    import asyncio

    from encre.improve.autonomy.governor import AutonomyGovernor

    class _Proactive:
        tick_seconds = 3600.0

    class _Engine:
        proactive = _Proactive()

    async def _run() -> None:
        governor = AutonomyGovernor(_Engine())
        calls: list[int] = []
        done = asyncio.Event()

        async def _fake_tick() -> None:
            calls.append(1)
            done.set()

        governor._tick = _fake_tick  # type: ignore[method-assign]
        governor.ensure_started()
        assert governor.wake() is True
        await asyncio.wait_for(done.wait(), timeout=2.0)
        await asyncio.sleep(0)
        await governor.stop()
        assert calls
        assert governor.wake() is False

    asyncio.run(_run())
