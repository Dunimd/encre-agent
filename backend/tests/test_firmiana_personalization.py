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

"""Firmiana personalization: explicit profile updates from conversation."""

import json
from pathlib import Path

import pytest

import encre_agent.firmiana.actions as actions_mod
import encre_agent.firmiana.profile as profile_mod
from encre_agent.firmiana import persona


@pytest.fixture()
def temp_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[profile_mod.FirmianaProfileStore, list[tuple[tuple, dict]]]:
    store = profile_mod.FirmianaProfileStore(root=tmp_path)
    audits: list[tuple[tuple, dict]] = []
    monkeypatch.setattr(profile_mod, "_shared_profile", store)
    monkeypatch.setattr(
        actions_mod,
        "get_firmiana_authority",
        lambda: type(
            "Auth",
            (),
            {"audit": lambda self, *args, **kwargs: audits.append((args, kwargs))},
        )(),
    )
    return store, audits


def test_profile_action_updates_persisted_defaults_and_prompt(temp_profile) -> None:
    store, audits = temp_profile

    viewed = json.loads(actions_mod.firmiana_profile(None, {}))
    assert viewed["ok"] is True
    assert viewed["profile"]["style"] == "balanced"

    updated = json.loads(
        actions_mod.firmiana_profile(
            None,
            {
                "profile_style": "concise",
                "profile_proactivity": "quiet",
                "reason": "user asked in chat",
            },
        )
    )
    assert updated["ok"] is True
    assert updated["profile"]["name"] == "Firmiana"
    assert updated["profile"]["style"] == "concise"
    assert updated["profile"]["proactivity"] == "quiet"
    assert store.get()["style"] == "concise"
    assert audits and audits[-1][0][0] == "profile"
    assert audits[-1][1]["fields"] == ["proactivity", "style"]

    brief = persona.session_brief("firmiana-main")
    assert "Firmiana" in brief
    assert "short and high-signal" in brief
    assert "genuinely important" in brief
    assert "firmiana_profile" in brief
    assert "memory_profile" in brief
    assert "Capture as you go" in brief


def test_profile_action_rejects_invalid_values_without_writing(temp_profile) -> None:
    store, audits = temp_profile
    before = store.get()

    rejected = json.loads(actions_mod.firmiana_profile(None, {"profile_style": "shouty"}))
    assert rejected["ok"] is False
    assert "style must be one of" in rejected["error"]
    assert store.get() == before
    assert not audits

    name_rejected = json.loads(actions_mod.firmiana_profile(None, {"profile_name": "小梧"}))
    assert name_rejected["ok"] is False
    assert "display name is fixed" in name_rejected["error"]
    assert store.get() == before
    assert not audits


def test_profile_action_declared_on_manage_host_action(temp_profile) -> None:
    actions = actions_mod.manage_host_actions()
    spec = actions["firmiana_profile"]
    assert spec["handler"] is actions_mod.firmiana_profile
    assert spec["params"]["profile_style"]["enum"] == [
        "balanced",
        "concise",
        "warm",
        "direct",
    ]
    assert spec["params"]["profile_proactivity"]["enum"] == [
        "quiet",
        "balanced",
        "active",
    ]
