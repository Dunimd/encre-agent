"""Proactive governor duty tests: fade hints and self-directed windows.

Locks three behaviours of ``improve/evolution/proactive.py``:
- a memory review plan carries the type-aware retention fade candidates into
  the prompt as hints (the model decides; the store only measured);
- when no owed duty is due, a proven-useful governor plans a rate-limited
  ``self_directed`` window instead of returning ``None``;
- the self-directed timestamp persists across governor instances so a restart
  cannot reset the cooldown.
"""

from __future__ import annotations

import pytest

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