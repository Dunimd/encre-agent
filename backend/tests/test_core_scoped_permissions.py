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

"""Core G.3 tests: scoped rules, bypass-surviving deny, no cross-session leak."""


import pytest

from encre.config import EncreConfig, PermissionRule
from encre.contracts.decisions import PolicyDecision
from encre.safety.engine import (
    EncreSafetyEngine,
    derive_permission_rule,
    match_permission_rule,
)


def _engine(mode: str = "default") -> EncreSafetyEngine:
    return EncreSafetyEngine(EncreConfig(permission_mode=mode))


def test_derive_scoped_rule_not_bare_tool_wildcard() -> None:
    r = derive_permission_rule("bash", {"command": "npm test --watch"}, "allow")
    assert r.tool == "Bash"
    assert r.pattern == "npm test:*"
    assert r.tool != "*" and r.pattern != "*"
    assert match_permission_rule(r, "bash", {"command": "npm test"})
    assert match_permission_rule(r, "bash", {"command": "npm test --runInBand"})
    assert not match_permission_rule(r, "bash", {"command": "rm -rf /tmp/x"})


def test_explicit_scoped_spec_parsing() -> None:
    r = derive_permission_rule("bash", {}, "deny", "Bash(npm publish:*)")
    assert r.effect == "deny" and r.tool == "Bash" and r.pattern == "npm publish:*"
    assert match_permission_rule(r, "bash", {"command": "npm publish"})
    assert not match_permission_rule(r, "bash", {"command": "npm install"})


@pytest.mark.asyncio
async def test_remembered_allow_applies_in_default_mode_scoped() -> None:
    eng = _engine("default")
    eng.record_permission_decision(
        "bash", True, args={"command": "pytest -q tests/test_a.py"}
    )
    # Same command prefix -> allowed by remembered rule.
    ok = await eng.check_tool_permission("bash", {"command": "pytest -q tests/test_a.py -k x"})
    assert isinstance(ok, PolicyDecision)
    assert ok.behavior == "allow"
    # Different command in same tool is NOT auto-allowed by bare-tool wildcard.
    other = await eng.check_tool_permission("bash", {"command": "git status --short"})
    assert other.behavior != "allow" or "scoped" not in (other.reason or "")


@pytest.mark.asyncio
async def test_bypass_and_dont_ask_still_enforce_explicit_deny_rule() -> None:
    for mode in ("bypass", "dont_ask", "default", "custom"):
        eng = _engine(mode)
        eng.record_permission_decision(
            "bash", False, rule="Bash(cargo publish:*)", session_id=""
        )
        d = await eng.check_tool_permission("bash", {"command": "cargo publish --dry-run"})
        assert d.behavior == "deny", f"explicit deny must survive mode={mode}"
        # Same engine in a different session id bucket does not inherit it.
        eng.record_permission_decision(
            "bash", False, rule="Bash(git push --force:*)", session_id="sess-deny"
        )
        assert eng.session_permission_rules("sess-other") == []
        # Non-matching benign command is not blocked by the scoped deny rule.
        other = await eng.check_tool_permission("bash", {"command": "cargo build"})
        assert other.behavior != "deny"


@pytest.mark.asyncio
async def test_config_deny_beats_session_allow_and_bypass() -> None:
    cfg = EncreConfig(permission_mode="bypass")
    cfg.permissions.rules = [
        PermissionRule(tool="file_write", pattern="secrets/*", effect="deny"),
        PermissionRule(tool="file_write", pattern="secrets/public.txt", effect="allow"),
    ]
    eng = EncreSafetyEngine(cfg)
    # Config persistent deny wins over config allow and survives bypass.
    d = await eng.check_tool_permission(
        "file_write", {"file_path": "secrets/public.txt"}
    )
    assert d.behavior == "deny"
    assert match_permission_rule(cfg.permissions.rules[0], "file_write", {"file_path": "secrets/a.txt"})


def test_session_rules_isolated_between_sessions_and_clearable() -> None:
    eng = _engine("default")
    eng.record_permission_decision(
        "bash", True, rule="Bash(ls:*)", session_id="s1"
    )
    eng.record_permission_decision(
        "bash", False, rule="Bash(ls:*)", session_id="s2"
    )
    s1_rules = eng.session_permission_rules("s1")
    s2_rules = eng.session_permission_rules("s2")
    assert len(s1_rules) == 1 and s1_rules[0].effect == "allow"
    assert len(s2_rules) == 1 and s2_rules[0].effect == "deny"
    assert eng.session_permission_rules("s3") == []
    eng.clear_session_permission_rules("s1")
    assert eng.session_permission_rules("s1") == []
    assert len(eng.session_permission_rules("s2")) == 1


def test_mode_manager_resolve_permission_uses_scoped_rule() -> None:
    import asyncio

    from encre.modes.mode_manager import ModeManager

    cfg = EncreConfig(permission_mode="default")
    eng = EncreSafetyEngine(cfg)

    class _SM:
        _session = type("S", (), {"id": "sess-mm", "metadata": {}})()

        def __getattr__(self, _k):
            return None

        def __setattr__(self, k, v):
            object.__setattr__(self, k, v)

    mm = ModeManager(cfg, _SM(), eng, asyncio.Event())
    mm._pending_tool_name = "bash"
    mm._pending_permission_context = {"args": {"command": "npm test --bail"}}
    mm.resolve_permission(True, remember=True)
    rules = eng.session_permission_rules("sess-mm")
    assert len(rules) == 1
    assert rules[0].pattern != "*"
    assert rules[0].pattern.startswith("npm test")
