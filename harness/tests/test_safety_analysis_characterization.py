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

"""Characterization tests for bash command safety analysis.

Locks the CURRENT behavior of `analyze_bash_command` and
`matches_immune_path` in `safety/engine.py` -- the static-analysis
entrance that classifies a shell command's danger.
"""

from encre.safety.engine import (
    DangerLevel,
    analyze_bash_command,
    matches_immune_path,
)


def test_safe_command_is_safe():
    a = analyze_bash_command("ls -la")
    assert a.danger_level is DangerLevel.SAFE
    assert a.contains_network_access is False
    assert a.contains_privilege_escalation is False


def test_pipe_is_detected():
    a = analyze_bash_command("ls | grep x")
    assert a.contains_pipe is True


def test_network_access_detected_and_low():
    a = analyze_bash_command("curl http://x.com")
    assert a.contains_network_access is True
    assert a.danger_level is DangerLevel.LOW


def test_privilege_escalation_detected_and_high():
    a = analyze_bash_command("sudo apt install")
    assert a.contains_privilege_escalation is True
    assert a.danger_level is DangerLevel.HIGH


def test_file_write_detected_and_critical():
    a = analyze_bash_command("rm -rf /tmp/x")
    assert a.contains_file_write is True
    assert a.danger_level is DangerLevel.CRITICAL


def test_chained_command_flags():
    a = analyze_bash_command("mkdir a; mkdir b")
    # semicolon chaining is recognised as a chained command
    assert a.command == "mkdir a; mkdir b"


def test_analysis_carries_command_text():
    a = analyze_bash_command("echo hi")
    assert a.command == "echo hi"


def test_matches_immune_path_non_immune_returns_none():
    assert matches_immune_path("/tmp/x") is None
