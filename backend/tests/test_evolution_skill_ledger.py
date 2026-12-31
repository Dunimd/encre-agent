#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.

from __future__ import annotations

"""Regression tests for the skill-crystallisation ledger storage key."""

import json

from encre.improve.evolution.port import SkillCrystallisationStrategy
from encre.storage.io import read_text, write_json

_LEDGER_KEY = "memory/evolution/skill_candidates.json"


def test_skill_ledger_uses_logical_store_key():
    strategy = SkillCrystallisationStrategy(lambda: None)
    assert str(strategy._ledger_path).replace("\\", "/") == _LEDGER_KEY

    write_json(_LEDGER_KEY, {"counts": {"abc": 1}})
    reloaded = SkillCrystallisationStrategy(lambda: None)
    assert reloaded._counts == {"abc": 1}

    reloaded._counts["zzz"] = 2
    reloaded._save()
    assert json.loads(read_text(_LEDGER_KEY))["counts"]["zzz"] == 2


def test_skill_ledger_never_writes_into_cwd(tmp_path, monkeypatch):
    """The harness writes through the injected store, never a relative dir."""
    monkeypatch.chdir(tmp_path)
    strategy = SkillCrystallisationStrategy(lambda: None)
    strategy._counts["abc"] = 1
    strategy._save()
    assert not (tmp_path / "memory").exists()
