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

"""Tests for the unified, mode-scoped hook store.

The store makes hooks a mode-keyed setting: one list per mode, shared by
every session of that mode, persisted in the encrypted ``hooks`` config
group. The workspace scope is a per-project drill-down bucket layered on top
of the flat mode scopes.

Covered here: entry validation and normalisation, per-scope CRUD, the
``idle`` -> ``general`` alias used by the internal self-run, project hook
file discovery, and registration of the stored entries onto a live
:class:`EncreHookSystem` (which is what makes hot-reload possible via the
``<hooks:scope>`` source marker).
"""

import json
import pathlib

import pytest

from encre.hooks.file_loader import load_project_hooks
from encre.hooks.store import (
    MODE_SCOPES,
    SIMPLE_SCOPES,
    add_workspace,
    apply_hooks_for_mode,
    clear_mode_hooks,
    delete_mode_hook,
    delete_workspace_hook,
    hooks_for_mode,
    hooks_for_workspace,
    list_workspaces,
    load_mode_hooks,
    normalize_entry,
    project_hook_file,
    read_project_hooks,
    remove_workspace,
    set_workspace_enabled,
    upsert_mode_hook,
    upsert_workspace_hook,
)
from encre_agent.protocol.handlers.settings import SettingsHandlers
from encre.hooks.system import EncreHookSystem


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """Redirect ``ENCRE_DATA_DIR`` so the real ``config/hooks.json`` is untouched.

    Returns:
        Path: the isolated data directory created inside ``tmp_path``.
    """
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))
    return tmp_path / "data"


def _entry(**overrides):
    base = {
        "event_type": "pre_tool_exec",
        "matcher": "Bash",
        "hook_type": "command",
        "command": "echo hi",
        "timeout_ms": 1000,
        "name": "demo",
    }
    base.update(overrides)
    return base


class TestNormalizeEntry:
    """Entry validation: unknown events and empty commands are rejected.

    ``normalize_entry`` is the single gate for every save path, so these
    tests pin what the store accepts and what it turns away.
    """

    def test_accepts_valid_entry_and_mints_an_id(self):
        entry = normalize_entry(_entry())
        assert entry is not None
        assert entry["event_type"] == "pre_tool_exec"
        assert entry["command"] == "echo hi"
        assert entry["timeout_ms"] == 1000
        assert entry["enabled"] is True
        assert entry["id"].startswith("h-")

    def test_rejects_unknown_event_type(self):
        assert normalize_entry(_entry(event_type="not_a_real_event")) is None

    def test_rejects_blank_command(self):
        assert normalize_entry(_entry(command="   ")) is None
        assert normalize_entry(_entry(command="")) is None

    def test_rejects_unknown_hook_type(self):
        assert normalize_entry(_entry(hook_type="telnet")) is None

    def test_escapes_invalid_matcher_regex(self):
        entry = normalize_entry(_entry(matcher="([unclosed"))
        assert entry is not None
        # The invalid pattern must not be stored verbatim: it would crash
        # the dispatcher when the hook fires at load time.
        assert entry["matcher"] != "([unclosed"

    def test_coerces_timeout_and_enabled(self):
        entry = normalize_entry(_entry(timeout_ms="2500", enabled="false"))
        assert entry is not None
        assert entry["timeout_ms"] == 2500
        assert entry["enabled"] is False

    def test_normalizes_non_dict_input(self):
        assert normalize_entry("nope") is None
        assert normalize_entry(None) is None


class TestModeScopedCrud:
    """Each managed scope keeps its own independent list, persisted across reads.

    CRUD on one scope must not bleed into another, and every mutation must be
    visible to a subsequent ``load_mode_hooks`` call.
    """

    def test_every_scope_starts_empty(self, data_dir):
        for scope in MODE_SCOPES:
            assert load_mode_hooks(scope) == []

    def test_upsert_persists_and_lists(self, data_dir):
        saved = upsert_mode_hook("general", _entry(command="echo general"))
        assert saved is not None
        listed = load_mode_hooks("general")
        assert len(listed) == 1
        assert listed[0]["command"] == "echo general"
        assert listed[0]["id"] == saved["id"]

    def test_upsert_replaces_existing_id(self, data_dir):
        saved = upsert_mode_hook("general", _entry(command="one"))
        upsert_mode_hook("general", dict(saved, command="two"))
        listed = load_mode_hooks("general")
        assert len(listed) == 1
        assert listed[0]["command"] == "two"

    def test_scopes_are_isolated(self, data_dir):
        upsert_mode_hook("general", _entry(command="g"))
        upsert_mode_hook("automation", _entry(command="a"))
        assert [h["command"] for h in load_mode_hooks("general")] == ["g"]
        assert [h["command"] for h in load_mode_hooks("automation")] == ["a"]

    def test_delete_removes_only_that_entry(self, data_dir):
        first = upsert_mode_hook("general", _entry(command="keep"))
        second = upsert_mode_hook("general", _entry(command="drop"))
        assert delete_mode_hook("general", second["id"]) is True
        remaining = load_mode_hooks("general")
        assert [h["id"] for h in remaining] == [first["id"]]
        # Deleting an already-removed id is a no-op, not an error.
        assert delete_mode_hook("general", second["id"]) is False

    def test_clear_empties_a_scope_only(self, data_dir):
        upsert_mode_hook("general", _entry())
        upsert_mode_hook("automation", _entry())
        clear_mode_hooks("general")
        assert load_mode_hooks("general") == []
        assert len(load_mode_hooks("automation")) == 1

    def test_upsert_rejects_invalid_entry(self, data_dir):
        assert upsert_mode_hook("general", _entry(event_type="bogus")) is None
        assert load_mode_hooks("general") == []


class TestModeAliasing:
    """``idle`` is internal-only and reads the same list as ``general``.

    The internal self-run has no user-facing hook scope of its own, so its
    lookups must resolve to the ``general`` bucket rather than a separate
    (and empty) list.
    """

    def test_idle_reads_the_general_list(self, data_dir):
        upsert_mode_hook("general", _entry(command="shared"))
        assert [h["command"] for h in hooks_for_mode("idle")] == ["shared"]

    def test_workspace_is_keyed_by_project(self, data_dir):
        upsert_mode_hook("general", _entry(command="general-hook"))
        project_a = str(data_dir / "proj-a")
        project_b = str(data_dir / "proj-b")
        assert hooks_for_mode("workspace", project_a) == []
        # Each workspace owns its hooks; the general list stays untouched.
        assert upsert_workspace_hook(project_a, _entry(command="hook-a")) is not None
        assert upsert_workspace_hook(project_b, _entry(command="hook-b")) is not None
        assert [h["command"] for h in hooks_for_mode("workspace", project_a)] == ["hook-a"]
        assert [h["command"] for h in hooks_for_mode("workspace", project_b)] == ["hook-b"]
        assert [h["command"] for h in hooks_for_mode("general")] == ["general-hook"]
        # Workspace mode always needs a project: without one there are no hooks.
        assert hooks_for_mode("workspace") == []

    def test_workspace_buckets_support_the_full_row_lifecycle(self, data_dir):
        project = str(data_dir / "proj")
        assert add_workspace(project) is True
        assert add_workspace(project) is False
        assert [w["path"] for w in list_workspaces()] == [project]
        upsert_workspace_hook(project, _entry(command="one"))
        upsert_workspace_hook(project, _entry(command="two"))
        assert len(hooks_for_workspace(project)) == 2
        assert set_workspace_enabled(project, False) is True
        # A disabled bucket contributes no hooks to the agent.
        assert hooks_for_mode("workspace", project) == []
        assert set_workspace_enabled(project, True) is True
        assert len(hooks_for_mode("workspace", project)) == 2
        first = hooks_for_workspace(project)[0]
        assert delete_workspace_hook(project, first["id"]) is True
        assert delete_workspace_hook(project, first["id"]) is False
        assert len(hooks_for_workspace(project)) == 1
        assert remove_workspace(project) is True
        assert remove_workspace(project) is False
        assert list_workspaces() == []

    def test_every_mode_scope_is_a_real_bucket(self, data_dir):
        project = str(data_dir / "proj")
        # Flat scopes each own a single list keyed by scope name.
        for scope in SIMPLE_SCOPES:
            assert upsert_mode_hook(scope, _entry(command=scope)) is not None
        for scope in SIMPLE_SCOPES:
            assert [h["command"] for h in hooks_for_mode(scope)] == [scope]
        assert set(MODE_SCOPES) == {"general", "workspace", "automation"}
        # Workspace is the drill-down scope: entries live per project path.
        upsert_workspace_hook(project, _entry(command="workspace"))
        assert [h["command"] for h in hooks_for_mode("workspace", project)] == ["workspace"]

    def test_disabled_entries_are_not_returned_to_the_agent(self, data_dir):
        upsert_mode_hook("general", _entry(command="off", enabled=False))
        assert load_mode_hooks("general") != []
        assert hooks_for_mode("general") == []


class TestFrontendEventList:
    """The settings UI's event dropdown must match what the loader accepts.

    ``hooks-panel.ts`` duplicates the event list for the ``<select>``. If the
    two lists drift, users are offered an event that the backend then rejects,
    so this regression test pins them together.
    """

    def test_frontend_hook_events_match_loader(self):
        import re
        from pathlib import Path

        from encre.hooks.file_loader import _KNOWN_EVENTS

        panel = Path(__file__).resolve().parents[2] / "desktop" / "renderer" / "src" / "settings" / "hooks-panel.ts"
        if not panel.exists():
            pytest.skip("desktop renderer sources are not present")

        text = panel.read_text(encoding="utf-8")
        block = text[text.index("const HOOK_EVENTS") : text.index("const SCOPES")]
        offered = set(re.findall(r'"([a-z_]+)"', block))
        assert offered == set(_KNOWN_EVENTS)


class TestApplyToHookSystem:
    """Stored entries are registered onto the live system with a scope marker.

    ``apply_hooks_for_mode`` translates a persisted store bucket into handlers
    on the running :class:`EncreHookSystem`, and the scope marker is what a
    later reload uses to unregister that scope's handlers first.
    """

    def test_registers_enabled_entries_with_scope_source(self, data_dir):
        upsert_mode_hook("general", _entry(command="echo hi"))
        system = EncreHookSystem()
        assert apply_hooks_for_mode(system, "general") == 1
        handlers = system.list_handlers()
        assert len(handlers) == 1
        # The scope marker is what ``_reload_mode_hooks_now`` matches on to
        # unregister this scope's handlers before re-applying them.
        assert handlers[0]["source_path"] == "<hooks:general>"
        assert handlers[0]["event_type"] == "pre_tool_exec"
        assert handlers[0]["command"] == "echo hi"

    def test_skips_disabled_entries(self, data_dir):
        upsert_mode_hook("general", _entry(command="off", enabled=False))
        system = EncreHookSystem()
        assert apply_hooks_for_mode(system, "general") == 0
        assert system.list_handlers() == []

    def test_empty_store_registers_nothing(self, data_dir):
        system = EncreHookSystem()
        assert apply_hooks_for_mode(system, "automation") == 0
        assert system.list_handlers() == []

    def test_stored_entry_really_runs_when_the_event_fires(self, data_dir, tmp_path):
        """End-to-end: the stored entry really runs when its event fires.

        This goes beyond registration and asserts the configured command
        actually executes with a side effect we can observe.
        """
        import asyncio

        marker = tmp_path / "fired.txt"
        code = f"open({str(marker)!r}, 'a', encoding='utf-8').write('fired')"
        upsert_mode_hook(
            "general",
            _entry(event_type="pre_tool_exec", hook_type="python", command=code, matcher=""),
        )
        system = EncreHookSystem()
        assert apply_hooks_for_mode(system, "general") == 1
        asyncio.run(system.emit_pre_tool("Bash", {"command": "echo hi"}))
        assert marker.read_text(encoding="utf-8") == "fired"


class TestProjectHookFiles:
    """Project hook files are READ-ONLY for the settings page.

    Work mode hooks live in a store bucket, so the editor never writes a
    project's own files; these helpers only report what a workspace already
    declares.
    """

    def test_reads_flat_wrapper_yaml(self, tmp_path):
        path = pathlib.Path(tmp_path) / ".encre" / "hooks.yaml"
        path.parent.mkdir(parents=True)
        path.write_text(
            "hooks:\n  PostToolUse:\n    - matcher: Edit\n      hooks:\n        - type: command\n          command: prettier --write .\n",
            encoding="utf-8",
        )
        rows = read_project_hooks(str(tmp_path))
        assert [row["command"] for row in rows] == ["prettier --write ."]
        assert rows[0]["event_type"] == "post_tool_exec"

    def test_reads_claude_groups_and_unescapes_matcher(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        (claude_dir / "settings.json").write_text(
            json.dumps(
                {
                    "hooks": {
                        "PreToolUse": [
                            {
                                "matcher": "*",
                                "hooks": [{"type": "command", "command": "guard.sh", "timeout": 2}],
                            }
                        ]
                    }
                }
            ),
            encoding="utf-8",
        )
        row = read_project_hooks(str(tmp_path))[0]
        assert row["event_type"] == "pre_tool_exec"
        # A wildcard ``*`` matcher must survive unescaped.
        assert row["matcher"] == "*"
        # Claude Code stores seconds, but the editor works in milliseconds.
        assert row["timeout_ms"] == 2000
        assert row["source"]["file"] == ".claude/settings.json"

    def test_project_file_prefers_an_existing_file(self, tmp_path):
        assert pathlib.Path(project_hook_file(str(tmp_path))) == tmp_path / ".encre" / "hooks.yaml"
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        target = claude_dir / "settings.json"
        target.write_text("{}", encoding="utf-8")
        assert pathlib.Path(project_hook_file(str(tmp_path))) == target

    def test_project_file_is_readable_by_the_loader(self, tmp_path):
        path = pathlib.Path(tmp_path) / ".encre" / "hooks.yaml"
        path.parent.mkdir(parents=True)
        path.write_text(
            "hooks:\n  PostToolUse:\n    - matcher: Edit\n      hooks:\n        - type: command\n          command: echo hi\n",
            encoding="utf-8",
        )
        system = EncreHookSystem()
        loaded = load_project_hooks(system, str(tmp_path), trusted=True)
        assert loaded == 1
        assert system.list_handlers()[0]["command"] == "echo hi"


class TestWorkspaceRowsUseTheAppRegistry:
    """The work-mode list shows the workspaces the app already configured.

    A freshly opened project has no hook bucket in the store yet. Deriving the
    list from the hook store alone leaves the settings page empty even though
    work mode lists every configured workspace, so the rows come from the
    app's encrypted workspace registry and the store buckets are merged on
    top.
    """

    class _Fake(SettingsHandlers):
        def __init__(self) -> None:
            self.frames: list[dict] = []
            self._info = None

        async def _send(self, ws, type_, **fields):  # noqa: A002
            self.frames.append({"type": type_, **fields})

        def _hooks_workspace(self) -> str:
            return ""

    def _list_rows(self) -> list[dict]:
        import asyncio

        from encre_agent.server.protocol import ClientListModeHooks

        fake = self._Fake()
        asyncio.run(fake._h_list_mode_hooks(None, ClientListModeHooks()))
        return fake.frames[-1]["workspaces"]

    def test_every_registered_workspace_is_listed_without_a_bucket(self, data_dir):
        from encre_agent.protocol.handlers.workspace_store import _save_workspaces

        alpha = str(data_dir / "alpha")
        beta = str(data_dir / "beta")
        _save_workspaces(
            [
                {"id": "wa", "path": alpha, "name": "Alpha App", "opened_at": 1.0},
                {"id": "wb", "path": beta, "name": "Beta App", "opened_at": 2.0},
            ]
        )
        rows = self._list_rows()
        assert [r["name"] for r in rows] == ["Alpha App", "Beta App"]
        assert all(r["exists"] is False and r["hooks"] == [] for r in rows)

    def test_registry_rows_merge_their_store_bucket(self, data_dir):
        from encre_agent.protocol.handlers.workspace_store import _save_workspaces

        alpha = str(data_dir / "alpha")
        _save_workspaces([{"id": "wa", "path": alpha, "name": "Alpha App", "opened_at": 1.0}])
        upsert_workspace_hook(alpha, _entry(command="from-store"))
        row = self._list_rows()[0]
        assert row["name"] == "Alpha App" and row["exists"] is True
        assert [h["command"] for h in row["hooks"]] == ["from-store"]

    def test_bucket_without_a_registry_record_stays_visible(self, data_dir):
        orphan = str(data_dir / "orphan")
        upsert_workspace_hook(orphan, _entry(command="kept"))
        rows = self._list_rows()
        assert [r["path"] for r in rows] == [orphan]
        assert rows[0]["exists"] is True


class TestHotReloadHonoursTheLiveMode:
    """A save only hot-reloads the session whose mode it belongs to.

    Hooks are scoped by mode, not by session: editing the general list while a
    workspace-mode session is open must not inject general hooks into that
    session, whose own handlers would then double up on the next reload. The
    store still receives the entry; the general agent picks it up when it is
    built.
    """

    def _handler(self, mode, workspace, system):
        from types import SimpleNamespace

        agent = SimpleNamespace(
            mode=mode,
            config=SimpleNamespace(workspace=workspace),
            hook_system=system,
        )
        handler = SettingsHandlers.__new__(SettingsHandlers)
        handler._info = SimpleNamespace(agent=agent)
        handler.frames = []

        async def _send(_ws, type_, **fields):  # noqa: A002
            handler.frames.append({"type": type_, **fields})

        handler._send = _send
        return handler

    def test_editing_another_modes_list_does_not_touch_the_live_agent(self, data_dir):
        import asyncio

        from encre_agent.server.protocol import ClientSaveModeHook

        project = str(data_dir / "proj")
        upsert_workspace_hook(project, _entry(command="ws-live"))
        system = EncreHookSystem()
        apply_hooks_for_mode(system, "workspace", project)

        handler = self._handler("workspace", project, system)
        asyncio.run(
            handler._h_save_mode_hook(
                None,
                ClientSaveModeHook(scope="general", hook=_entry(command="general-new")),
            )
        )
        assert [h["command"] for h in system.list_handlers()] == ["ws-live"]
        assert load_mode_hooks("general")[0]["command"] == "general-new"

    def test_editing_the_live_modes_list_hot_reloads_it(self, data_dir):
        import asyncio

        from encre_agent.server.protocol import ClientSaveModeHook

        system = EncreHookSystem()
        handler = self._handler("general", "", system)
        asyncio.run(
            handler._h_save_mode_hook(
                None,
                ClientSaveModeHook(scope="general", hook=_entry(command="general-new")),
            )
        )
        assert [h["command"] for h in system.list_handlers()] == ["general-new"]
        assert handler.frames[-1]["type"] == "mode_hooks_list"

    def test_editing_a_non_live_workspace_leaves_the_open_project_alone(self, data_dir):
        import asyncio

        from encre_agent.server.protocol import ClientSaveWorkspaceHook

        live = str(data_dir / "live")
        other = str(data_dir / "other")
        upsert_workspace_hook(live, _entry(command="live-hook"))
        system = EncreHookSystem()
        apply_hooks_for_mode(system, "workspace", live)

        handler = self._handler("workspace", live, system)
        asyncio.run(
            handler._h_save_workspace_hook(
                None,
                ClientSaveWorkspaceHook(workspace=other, hook=_entry(command="other-hook")),
            )
        )
        assert [h["command"] for h in system.list_handlers()] == ["live-hook"]

    def test_editing_the_live_workspace_hot_reloads_it(self, data_dir):
        import asyncio

        from encre_agent.server.protocol import ClientSaveWorkspaceHook

        live = str(data_dir / "live")
        system = EncreHookSystem()
        handler = self._handler("workspace", live, system)
        asyncio.run(
            handler._h_save_workspace_hook(
                None,
                ClientSaveWorkspaceHook(workspace=live, hook=_entry(command="live-hook")),
            )
        )
        assert [h["command"] for h in system.list_handlers()] == ["live-hook"]


class TestNameIsRequiredWhenSaving:
    """Every hook carries a name; unnamed entries are still accepted on load.

    The name is required only on the save path; entries that lack a name are
    still normalized so an existing store can be read and re-saved.
    """

    def test_normalization_requires_a_name_only_on_save(self):
        assert normalize_entry(_entry(name="")) is not None
        assert normalize_entry(_entry(name="   "), for_save=True) is None

    def test_a_command_hook_must_be_one_line(self):
        script = "import json, sys\nprint('{}')"
        assert normalize_entry(_entry(command=script)) is not None
        assert normalize_entry(_entry(command=script), for_save=True) is None
        assert normalize_entry(_entry(command=script, hook_type="python"), for_save=True) is not None

    def test_mode_save_rejects_a_hook_without_a_name(self, data_dir):
        assert upsert_mode_hook("general", _entry(name="")) is None
        assert load_mode_hooks("general") == []

    def test_workspace_save_rejects_a_hook_without_a_name(self, data_dir):
        workspace = str(data_dir / "proj")
        assert upsert_workspace_hook(workspace, _entry(name="  ")) is None
        assert hooks_for_workspace(workspace) == []
