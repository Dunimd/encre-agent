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

"""Characterization tests for PluginRegistry (pre-refactor snapshot).

Pin the CURRENT behaviour of the PluginRegistry god class before the planned
split into collaborator classes (discovery / activator / ledger / tool
resolver).  They describe what IS, not what SHOULD be; quirks are pinned
as-is and marked SUSPECT where noted.

The installed ledger (installed.json) lives under the REAL user data dir
(~/.dunimd/encre/plugins/), so every test that touches ledger-backed state
monkeypatches PluginRegistry._installed_ledger_path to a tmp_path file.
"""


from pathlib import Path
from typing import Any

import pytest

from encre.plugins._deps import (
    _dependency_satisfied,
    _engine_satisfied,
    _parse_dependency,
    _tier_to_source,
    _version_tuple,
)
from encre.plugins.activation import _event_matches
from encre.plugins.registry import (
    PluginRegistry,
    _source_priority,
)
from encre.plugins.resources import _validate_plugin_tool
from encre.plugins.types import (
    EncrePlugin,
    PluginManifest,
    PluginSource,
    PluginState,
)


class FakeTool:
    name = "fake_tool"
    description = "a fake tool"
    input_schema: dict[str, Any] = {"type": "object", "properties": {}}  # noqa: RUF012

    def execute(self, **kwargs: Any) -> str:  # noqa: ARG002
        return "ok"


class FakePlugin(EncrePlugin):
    def __init__(
        self,
        name: str = "test-plugin",
        version: str = "1.0.0",
        source: PluginSource = PluginSource.PROJECT,
        **manifest_kwargs: Any,
    ) -> None:
        self.manifest = PluginManifest(
            name=name,
            version=version,
            source=source,
            tier="system-default",
            **manifest_kwargs,
        )

    def get_tools(self) -> list[Any]:
        return [FakeTool()]


@pytest.fixture()
def registry() -> PluginRegistry:
    return PluginRegistry()


@pytest.fixture()
def isolated_ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the installed ledger at a throwaway file per test."""
    ledger = tmp_path / "installed.json"

    def _fake_path(_self: PluginRegistry) -> Path:
        return ledger

    monkeypatch.setattr(PluginRegistry, "_installed_ledger_path", _fake_path)
    return ledger


# -- Module-level pure helpers ---------------------------------------------


def test_version_tuple_parses_digits_and_stops_at_letters() -> None:
    assert _version_tuple("0.5.2") == (0, 5, 2)
    # Non-digit suffixes are cut off, not rejected.
    assert _version_tuple("1.0.0a1") == (1, 0, 0)
    # Empty input still yields a comparable tuple.
    assert _version_tuple("") == (0,)


def test_parse_dependency_forms() -> None:
    assert _parse_dependency("foo>=1.2") == ("foo", ">=", "1.2")
    assert _parse_dependency("plain") == ("plain", "", "")
    # A constraint with an empty side is malformed -> None (fail-closed).
    assert _parse_dependency(">=broken") is None


def test_dependency_satisfied_operator_semantics() -> None:
    assert _dependency_satisfied(">=", "1.2", "1.3") is True
    # ~= compatible release: same leading components required.
    assert _dependency_satisfied("~=", "1.2.3", "1.4.0") is False
    # ^ caret: same major, at least wanted.
    assert _dependency_satisfied("^", "1.2", "1.9") is True
    assert _dependency_satisfied("^", "1.2", "2.0") is False


def test_engine_satisfied_including_tuple_compare_and_fail_open() -> None:
    assert _engine_satisfied(">=0.4", "0.5.0") is True
    # Tuple comparison: (0, 5, 0) > (0, 5) because the longer tuple with an
    # equal prefix compares greater -- "0.5.0" satisfies ">0.5".
    assert _engine_satisfied(">0.5", "0.5.0") is True
    # Malformed specs are treated as satisfied (fail-open): a manifest typo
    # cannot brick an otherwise working plugin.
    assert _engine_satisfied("garbage!!", "0.5.0") is True


def test_tier_to_source_mapping() -> None:
    assert _tier_to_source("mandatory") is PluginSource.MANDATORY
    assert _tier_to_source("system-default") is PluginSource.BUNDLED
    assert _tier_to_source("anything-else") is PluginSource.INSTALLED


def test_source_priority_orders_user_over_bundled() -> None:
    assert _source_priority(PluginSource.BUNDLED) < _source_priority(PluginSource.INSTALLED)
    assert _source_priority(PluginSource.INSTALLED) == _source_priority(PluginSource.MANDATORY)
    assert _source_priority(PluginSource.PROJECT) < _source_priority(PluginSource.USER)


def test_event_matches_exact_star_and_prefix_wildcards() -> None:
    assert _event_matches("x", ["*"]) is True
    assert _event_matches("x", ["y"]) is False
    assert _event_matches("onCommand:demo.run", ["onCommand:demo.*"]) is True
    assert _event_matches("cat:run", ["cat:*"]) is True


def test_validate_plugin_tool_requirements() -> None:
    class NoName:
        pass

    class NoExecute:
        name = "x"
        description = "d"
        input_schema = {"type": "object"}  # noqa: RUF012

    assert _validate_plugin_tool(NoName()) == "has no usable 'name'"
    assert "no callable 'execute'" in _validate_plugin_tool(NoExecute())
    assert _validate_plugin_tool(FakeTool()) == ""


# -- Registry lifecycle ----------------------------------------------------


def test_register_counts_and_lists(registry: PluginRegistry) -> None:
    # SUSPECT (API inconsistency): count is a property while plugin_state is
    # a method.  Pinned as-is.
    plugin = FakePlugin()
    registry.register(plugin)
    assert registry.count == 1
    assert registry.get("test-plugin") is plugin
    assert registry.get_manifest("test-plugin") is plugin.manifest
    assert [m.name for m in registry.list_all()] == ["test-plugin"]


def test_register_source_priority_keeps_higher_source(registry: PluginRegistry) -> None:
    registry.register(FakePlugin(source=PluginSource.PROJECT))
    # INSTALLED (1) is NOT higher than PROJECT (2): the re-register is skipped.
    registry.register(FakePlugin(source=PluginSource.INSTALLED))
    assert registry.get("test-plugin").manifest.source is PluginSource.PROJECT
    # USER (3) IS higher: it replaces the registration.
    registry.register(FakePlugin(source=PluginSource.USER))
    assert registry.get("test-plugin").manifest.source is PluginSource.USER


def test_engine_mismatch_is_recorded_as_failed(registry: PluginRegistry) -> None:
    registry.register(FakePlugin(name="incompat", engines={"encre": ">=999.0"}))
    assert registry.plugin_state("incompat") is PluginState.FAILED
    assert "requires harness >=999.0" in registry.list_failed()["incompat"]


def test_activation_events_register_lazy(registry: PluginRegistry) -> None:
    registry.register(FakePlugin(name="lazyprobe", activation_events=["onCommand:demo.run"]))
    assert registry.plugin_state("lazyprobe") is PluginState.LAZY


def test_activate_exposes_tools_and_owner(registry: PluginRegistry) -> None:
    registry.register(
        FakePlugin(
            name="toolprobe",
            source=PluginSource.PROJECT,
            permissions=["tools:register"],
        )
    )
    assert registry.activate("toolprobe") is True
    assert registry.plugin_state("toolprobe") is PluginState.ACTIVATED
    assert registry.list_activated() == ["toolprobe"]
    assert [t.name for t in registry.get_all_tools()] == ["fake_tool"]
    assert registry.tool_owner("fake_tool") == "toolprobe"
    assert registry.tool_owner("no_such_tool") is None


def test_unregister_removes_plugin_and_state(registry: PluginRegistry) -> None:
    registry.register(FakePlugin(name="gone"))
    assert registry.unregister("gone") is True
    assert registry.get("gone") is None
    assert registry.plugin_state("gone") is None
    assert registry.count == 0
    # Unknown name -> False, no exception.
    assert registry.unregister("never-registered") is False


def test_snapshot_states_shape(registry: PluginRegistry, isolated_ledger: Path) -> None:  # noqa: ARG001
    registry.register(FakePlugin(name="snappy", version="2.1.0"))
    registry.activate("snappy")
    (snapshot,) = registry.snapshot_states()
    assert snapshot["name"] == "snappy"
    assert snapshot["version"] == "2.1.0"
    assert snapshot["state"] == "activated"
    assert snapshot["source"] == "project"
    assert snapshot["installed"] is True
    # An absent ledger record means "nobody ever disabled it".
    assert snapshot["enabled"] is True


def test_set_plugin_enabled_deactivates_and_reactivates(
    registry: PluginRegistry, isolated_ledger: Path
) -> None:
    registry.register(
        FakePlugin(
            name="switchy",
            source=PluginSource.PROJECT,
            permissions=["tools:register"],
        )
    )
    assert registry.is_plugin_disabled("switchy") is False
    assert registry.activate("switchy") is True

    # Disabling deactivates the runtime immediately and hides contributions.
    assert registry.set_plugin_enabled("switchy", False) is True
    assert registry.is_plugin_disabled("switchy") is True
    assert registry.plugin_state("switchy") is PluginState.DISCOVERED
    assert registry.get_all_tools() == []

    # The ledger is written through the store seam (the harness persists
    # nothing by default), so assert through the same seam.
    from encre.storage.io import read_json

    persisted = read_json(isolated_ledger, default=None)
    assert isinstance(persisted, dict)
    assert persisted.get("plugins", {}).get("switchy", {}).get("enabled") is False

    # A disabled plugin refuses activation until it is enabled again.
    assert registry.activate("switchy") is False
    assert registry.plugin_state("switchy") is PluginState.DISCOVERED

    # Enabling activates the plugin so its features really become available.
    assert registry.set_plugin_enabled("switchy", True) is True
    assert registry.is_plugin_disabled("switchy") is False
    assert registry.plugin_state("switchy") is PluginState.ACTIVATED
    assert [t.name for t in registry.get_all_tools()] == ["fake_tool"]


def test_global_auto_activate_does_not_activate_disabled_plugins(
    registry: PluginRegistry, isolated_ledger: Path
) -> None:
    registry.register(FakePlugin(name="off", source=PluginSource.PROJECT))
    assert registry.activate("off") is True
    assert registry.set_plugin_enabled("off", False) is True
    # One global switch must never override a plugin's disabled state.
    assert registry.set_plugin_system_auto_activate(False) is True
    assert registry.set_plugin_system_auto_activate(True) is True
    assert registry.plugin_state("off") is PluginState.DISCOVERED
    assert registry.is_plugin_disabled("off") is True
    # Enabling explicitly brings it back.
    assert registry.set_plugin_enabled("off", True) is True
    assert registry.plugin_state("off") is PluginState.ACTIVATED
    assert registry.is_plugin_disabled("off") is False


def test_global_auto_activate_switch_controls_all_plugins(
    registry: PluginRegistry,
) -> None:
    registry.register(FakePlugin(name="lazy", source=PluginSource.PROJECT))
    registry.register(FakePlugin(name="manual", source=PluginSource.PROJECT))
    registry.register(FakePlugin(name="off", source=PluginSource.PROJECT))
    assert registry.plugin_system_auto_activate() is True
    assert registry.plugin_auto_activate_enabled("lazy") is True
    assert registry.plugin_auto_activate_enabled("manual") is True

    assert registry.activate("lazy") is True
    assert registry.set_plugin_enabled("off", False) is True
    assert registry.set_plugin_system_auto_activate(False) is True

    # Global off switches every non-built-in plugin off the runtime while
    # keeping each plugin's enabled flag untouched.
    assert registry.plugin_system_auto_activate() is False
    assert registry.plugin_auto_activate_enabled("lazy") is False
    assert registry.plugin_state("lazy") is PluginState.DISCOVERED
    assert registry.is_plugin_disabled("lazy") is False
    assert registry.plugin_state("manual") is PluginState.DISCOVERED
    assert registry.is_plugin_disabled("off") is True

    # Global on restores automatic activation for enabled plugins only.
    assert registry.set_plugin_system_auto_activate(True) is True
    assert registry.plugin_auto_activate_enabled("lazy") is True
    assert registry.plugin_state("lazy") is PluginState.ACTIVATED
    assert registry.plugin_state("manual") is PluginState.ACTIVATED
    assert registry.plugin_state("off") is PluginState.DISCOVERED


def test_set_plugin_enabled_unknown_name_is_false(
    registry: PluginRegistry, isolated_ledger: Path  # noqa: ARG001
) -> None:
    # No manifest -> nothing to switch.
    assert registry.set_plugin_enabled("ghost", True) is False
