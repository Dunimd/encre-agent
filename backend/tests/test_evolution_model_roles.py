#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

"""Decision vs execution model roles in the shared evolution config."""

import asyncio
from pathlib import Path
from typing import Any

import pytest

from encre.memdir import _consolidation_pass


@pytest.fixture()
def evo_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "evolution.json"
    monkeypatch.setattr(_consolidation_pass, "_config_path", lambda: path)
    return path


def test_legacy_model_migrates_to_both_roles(evo_config: Path) -> None:
    from encre.storage.io import write_json

    write_json(
        evo_config,
        {"evolution_model": "legacy-m", "autonomy_tool_mode": "off"},
    )

    cfg = _consolidation_pass.load_evolution_config()
    assert cfg["decision_model"] == "legacy-m"
    assert cfg["execution_model"] == "legacy-m"
    assert cfg["autonomy_tool_mode"] == "readonly"
    assert "evolution_model" not in cfg

    _consolidation_pass.save_evolution_config(cfg)
    from encre.storage.io import read_json

    stored = read_json(evo_config)
    assert stored["decision_model"] == "legacy-m"
    assert stored["execution_model"] == "legacy-m"
    assert "evolution_model" not in stored


def test_resolve_model_roles_and_fallbacks(evo_config: Path, monkeypatch) -> None:
    import encre.config as config_mod

    _consolidation_pass.save_evolution_config(
        {
            **_consolidation_pass._EVOLUTION_DEFAULTS,
            "decision_model": "judge-m",
            "execution_model": "worker-m",
        }
    )
    assert _consolidation_pass.resolve_evolution_model("decision_model") == "judge-m"
    assert _consolidation_pass.resolve_evolution_model("execution_model") == "worker-m"

    _consolidation_pass.save_evolution_config({**_consolidation_pass._EVOLUTION_DEFAULTS, "execution_model": "worker-m"})
    assert _consolidation_pass.resolve_evolution_model("decision_model") == "worker-m"

    class _Model:
        model_id = "fallback-m"

    class _Cfg:
        def get_enabled_models(self):
            return [_Model()]

    class _EncreConfig:
        @classmethod
        def from_file(cls):
            return _Cfg()

    monkeypatch.setattr(config_mod, "EncreConfig", _EncreConfig)
    assert _consolidation_pass.resolve_evolution_model("execution_model") == "worker-m"
    _consolidation_pass.save_evolution_config(dict(_consolidation_pass._EVOLUTION_DEFAULTS))
    assert _consolidation_pass.resolve_evolution_model("execution_model") == "fallback-m"


def test_task_decomposition_uses_decision_model(monkeypatch) -> None:
    from encre.improve.evolution import plan_do_review
    from encre.utils import backend_clone
    from encre.memdir import consolidation

    captured: dict[str, Any] = {}

    monkeypatch.setattr(
        consolidation,
        "resolve_evolution_model",
        lambda key="execution_model": "judge-m" if key == "decision_model" else "worker-m",
    )

    def fake_clone(backend, model=None):
        captured["model"] = model
        return None

    monkeypatch.setattr(backend_clone, "thinking_off_clone", fake_clone)
    result = asyncio.run(plan_do_review.decompose_task_with_model("do something", object()))
    assert result is None
    assert captured["model"] == "judge-m"
