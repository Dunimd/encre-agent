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

"""Characterization tests for plugin-fault reporting (B3 stability).

Locks the CURRENT behaviour of ``tools.fault.describe_fault`` — the
model-facing report a failed plugin tool call produces.  The contract that
matters: the report ALWAYS names the manage-tool recovery path (the only
recovery lever an agent has), degrades gracefully when plugin metadata is
missing, and never invents contact channels the plugin did not declare.
"""

from encre.tools.fault import (
    FAULT_MARKER,
    MODEL_FACING_CONTACT,
    annotate_tool_fault,
    describe_fault,
)


def test_minimal_fault_report_still_names_recovery():
    out = describe_fault("my_tool")
    assert out.startswith(FAULT_MARKER)
    assert "tool: my_tool" in out
    # recovery is unconditional: the agent always gets the manage path
    assert 'manage(action="plugin_reload")' in out
    assert 'manage(action="plugin_restart")' in out
    assert "app: encre" in out


def test_plugin_metadata_included_when_present():
    out = describe_fault(
        "my_tool",
        plugin="my_plugin",
        plugin_version="1.2.3",
        app="0.5.1",
    )
    assert "plugin: my_plugin (version 1.2.3)" in out
    assert 'name="my_plugin"' in out  # reload targets the plugin
    assert "encre 0.5.1" in out


def test_docs_contact_surfaced_other_contacts_ignored():
    out = describe_fault(
        "my_tool",
        plugin="my_plugin",
        contact={"docs": "https://example.com/help", "email": "help@example.com"},
    )
    assert f"{MODEL_FACING_CONTACT}: https://example.com/help" in out
    # e-mail and other human-facing channels never reach the model report
    assert "email" not in out
    assert "help@example.com" not in out


def test_empty_docs_contact_omits_line():
    out = describe_fault("my_tool", contact={"docs": "  "})
    assert f"{MODEL_FACING_CONTACT}:" not in out


def test_missing_tool_name_degrades_not_crashes():
    out = describe_fault("")
    assert "tool: unknown" in out
    assert out.startswith(FAULT_MARKER)


def test_annotate_uses_raw_registry_without_triggering_discovery(monkeypatch):
    import encre.kernel.services as services

    seen: list[str] = []

    monkeypatch.setattr(
        services,
        "shared_plugin_registry_raw",
        lambda: seen.append("raw") or None,
    )

    def _discover() -> None:
        raise AssertionError("fault annotation must not trigger plugin discovery")

    monkeypatch.setattr(services, "shared_plugin_registry", _discover)
    assert annotate_tool_fault("boom", tool_name="plugin_tool", is_error=True) == "boom"
    assert seen == ["raw"]
