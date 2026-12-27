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

from pathlib import Path

from encre.session_modes import SESSION_MODES
from encre.slash_commands import (
    BUILTIN_SLASH_COMMANDS,
    CommandSource,
    EncreCommandRegistry,
    SlashCommandDef,
)

ROOT = Path(__file__).resolve().parents[2]
TS = ROOT / "desktop" / "renderer" / "src" / "ui" / "slash-commands.ts"
CSS = ROOT / "desktop" / "renderer" / "styles.css"
STYLE_DIR = ROOT / "desktop" / "renderer" / "styles"
PY = ROOT / "harness" / "encre" / "slash_commands.py"
MODES_PY = ROOT / "harness" / "encre" / "session_modes.py"
MODES_TS = ROOT / "desktop" / "renderer" / "src" / "ui" / "session-modes.ts"

EXPECTED = {"goal": "mode-goal", "spec": "mode-plan"}


def test_backend_session_mode_icons_are_separate_from_commands() -> None:
    modes = {m.name: m.icon for m in SESSION_MODES}
    for name, icon in EXPECTED.items():
        assert modes[name] == icon
    command_names = {c.name for c in BUILTIN_SLASH_COMMANDS}
    assert not (set(EXPECTED) & command_names)


def test_frontend_uses_unified_backend_catalogue() -> None:
    """The renderer must not ship a second builtin command table."""
    source = TS.read_text(encoding="utf-8")
    assert "const BUILTIN_SLASH_COMMANDS" not in source
    assert "applyUnifiedCommands" in source
    assert "applyServerCommands" not in source
    assert "applyProjectCommands" not in source
    assert "DESKTOP_UNSUPPORTED" not in source
    assert "sessionMode" not in source
    assert "sessionMode" not in MODES_TS.read_text(encoding="utf-8").replace("ServerSessionMode", "")
    assert "Goal and Spec are persistent session modes, not slash commands" in MODES_TS.read_text(encoding="utf-8")


def test_server_merge_preserves_icons() -> None:
    source = TS.read_text(encoding="utf-8")
    start = source.index("function normalizeServerCommand")
    body = source[start:source.index("\n}", start)]
    assert 'icon: s.icon || "wand-2"' in body


def test_builtin_mode_names_are_reserved() -> None:
    py = PY.read_text(encoding="utf-8")
    assert "_RESERVED_COMMAND_NAMES" in py
    assert "is_builtin_command_name" in py

    registry = EncreCommandRegistry()
    registry.register(SlashCommandDef(
        name="goal",
        title="Hijack",
        description="",
        icon="wand-2",
        source=CommandSource.USER,
    ))
    current = registry.lookup("goal")
    assert current is None


def test_unified_catalogue_holds_core_and_product_commands() -> None:
    from encre_agent.slash_commands import PRODUCT_SLASH_COMMANDS, unified_command_defs

    defs = {c["name"]: c for c in unified_command_defs(EncreCommandRegistry())}
    for name in ("steer", "stop", "compact", "approve", "deny", "init"):
        assert defs[name]["layer"] == "core"
    assert not (set(EXPECTED) & set(defs))
    for command in PRODUCT_SLASH_COMMANDS:
        assert defs[command.name]["layer"] == "product"
    assert set(c.name for c in PRODUCT_SLASH_COMMANDS) == {
        "new", "sessions", "resume", "clear", "model", "status", "help",
    }


def test_styles_key_accents_to_goal_not_plan() -> None:
    css = CSS.read_text(encoding="utf-8")
    css += "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted(STYLE_DIR.glob("*.css"))
    )
    assert 'data-input-mode="plan"' not in css
    assert 'data-mode="plan"' not in css
    assert 'data-input-mode="goal"' in css
    assert 'data-mode="goal"' in css


def test_stop_button_does_not_leave_the_mode() -> None:
    """Stopping a turn must not clear the persistent mode.

    If ``cancel()`` deactivated the mode chip, the dock bar would vanish even
    though the user had explicitly selected a mode.
    """
    app = (ROOT / "desktop" / "renderer" / "src" / "app.ts").read_text(encoding="utf-8")
    start = app.index("private cancel(): void {")
    end = app.index("\n  }", start)
    body = chr(10).join(
        ln for ln in app[start:end].splitlines()
        if not ln.strip().startswith("//")
    )
    assert "deactivateModeChip" not in body


def test_state_machine_resume_is_synthetic() -> None:
    """A forced continue is the same user turn, not new user input.

    ``sendModeResumeRun`` must mark the continuation as synthetic so the
    renderer treats it as a resume of the existing turn rather than a fresh
    user message.
    """
    app = (ROOT / "desktop" / "renderer" / "src" / "app.ts").read_text(encoding="utf-8")
    start = app.index("private sendModeResumeRun(")
    end = app.index("private cancel(): void {", start)
    body = app[start:end]
    assert "synthetic: true" in body
    # The continuation must not create a visible user bubble. Check the part
    # before the assistant placeholder is opened.
    assert "addUserMessage(" not in body.split("startAssistantMessage")[0]


def test_slash_commands_are_commands_with_a_draft_chip_not_a_dock_bar() -> None:
    """Session modes live outside the slash-command catalogue and chips.

    Goal/Spec activate through the dedicated mode layer; selecting one before
    sending shows only the composer mode chip and must not persist or create a
    machine entry.
    """
    app = (ROOT / "desktop" / "renderer" / "src" / "app.ts").read_text(encoding="utf-8")
    start = app.index("private insertModeCommandChip(")
    end = app.index("private removeModeCommandChip", start)
    body = app[start:end]
    assert "findSessionMode(mode)" in body
    assert "SLASH_COMMANDS" not in body
    assert "setConfirmedMode" not in body
    assert 'type: "set_mode"' not in body
    assert "_persistentMode = mode" not in body
    assert "refreshDocks()" not in body


def test_sending_the_mode_shows_the_dock_bar() -> None:
    """The bar appears when the mode leaves the composer, not before."""
    app = (ROOT / "desktop" / "renderer" / "src" / "app.ts").read_text(encoding="utf-8")
    start = app.index("const _mode = findSessionMode(sendMode);")
    end = app.index("\n    }", start)
    body = app[start:end]
    assert "setConfirmedMode(sendMode" in body
    assert "refreshDocks()" in body


DOCK = ROOT / "desktop" / "renderer" / "src" / "features" / "pending-dock.ts"
STREAM = ROOT / "desktop" / "renderer" / "src" / "core" / "stream.ts"


def test_mode_dock_has_no_display_fallback_cache() -> None:
    """A bar may only render from the current session's machine entry.

    There is no separate display-fallback cache: a bar must not survive an
    exit or render with no composer chip and no machine entry, which would
    leave its buttons inert.
    """
    dock = DOCK.read_text(encoding="utf-8")
    assert "_lastConfirmed" not in dock
    start = dock.index("export function getActiveDockMode")
    body = dock[start:dock.index("\n}", start)]
    assert "currentModeEntry()" in body
    assert "_lastConfirmed" not in body


def test_confirming_a_mode_always_writes_the_machine_entry() -> None:
    """Every non-empty confirmation must create the machine entry.

    The entry must be written regardless of when the mode sources finish
    registering; otherwise the bar and its buttons diverge (display works but
    clicks no-op).
    """
    dock = DOCK.read_text(encoding="utf-8")
    start = dock.index("export function setConfirmedMode")
    body = dock[start:dock.index("\n}", start)]
    assert "const known" not in body
    assert "modeSessionState.set(sid" in body
    assert "modeSessionState.delete(sid)" in body


def test_session_switch_renders_the_mode_dock_for_the_incoming_session() -> None:
    """The outgoing session's bar must not linger over the incoming one.

    On session switch the dock re-renders for the incoming session id, so any
    mode dock from the previous session is dropped.
    """
    dock = DOCK.read_text(encoding="utf-8")
    start = dock.index("}, [\"sessionId\"]);")
    body = dock[max(0, start - 600):start]
    assert "renderDock(dock.id)" in body


def test_session_ready_never_trusts_cached_paused_state() -> None:
    """Paused is authoritative only when the frame carries it.

    The ready frame must not fall back to a cached paused value, which could
    flip a paused mode back to running and leave the bar on its pause glyph
    while the drive was actually stopped.
    """
    stream = STREAM.read_text(encoding="utf-8")
    start = stream.index("const readyModeField")
    body = stream[start:stream.index("const cachedDrive", start)]
    assert "?? dockMode?.paused" not in body
    assert 'typeof (event as any).paused === "boolean"' in body
    assert "setConfirmedMode(" in body
    assert "readyMode || null" in body


def test_pause_glyph_is_a_projection_of_both_state_machines() -> None:
    dock = DOCK.read_text(encoding="utf-8")
    assert 'const showStart = runState === "paused";' in dock
    assert 'setGlyph(pauseBtn, showStart ? "play" : "pause")' in dock


def test_mode_control_acts_on_the_effective_state() -> None:
    """An armed-but-idle mode has no round to pause, so its control starts one.

    The pause/play toggle must act on the effective state machine: only a
    running entry with an active round can be paused; otherwise the control
    starts a round.
    """
    dock = DOCK.read_text(encoding="utf-8")
    assert 'const next: ModeRunState = entry.state === "running" ? "paused" : "running";' in dock


def test_stopping_the_session_also_stops_the_mode_drive() -> None:
    chat = (ROOT / "core" / "encre_agent" / "protocol" / "handlers" / "chat.py").read_text(
        encoding="utf-8"
    )
    start = chat.index("async def _cancel_local_session")
    body = chat[start:chat.index("self._manager.touch(session.session_id)", start)]
    assert "_pause_mode_for_cancel" in body
    # A session with no real user message cannot own a mode, so unsent mode
    # state must be discarded rather than leaked into the drive.
    base = (ROOT / "core" / "encre_agent" / "protocol" / "handlers" / "base.py").read_text(
        encoding="utf-8"
    )
    assert "def _discard_unsent_mode" in base
    run = (ROOT / "core" / "encre_agent" / "protocol" / "handlers" / "run.py").read_text(
        encoding="utf-8"
    )
    assert "self._discard_unsent_mode(session)" in run


def test_ending_the_session_stops_the_mode_drive() -> None:
    """SSM end is the superior edge: the MSM may never outlive the run.

    When the session ends the mode state machine must be torn down too, so a
    closed run cannot leave a mode drive behind.
    """
    run = (ROOT / "core" / "encre_agent" / "protocol" / "handlers" / "run.py").read_text(
        encoding="utf-8"
    )
    assert "SSM -> MSM" in run
    start = run.index("SSM -> MSM")
    body = run[start:start + 6000]
    assert "_pm.set_run_state(True)" in body
    assert "_send_session_mode" in body


def test_mode_and_queue_are_two_branches_of_one_dock_system() -> None:
    """Same system, two branches: the mode renders its bar, the queue renders
    its square and panel. The mode must not be merged into the list container."""
    dock = DOCK.read_text(encoding="utf-8")
    start = dock.index("if (spec.modeDock) {")
    end = dock.index("const panel = document.createElement(\"div\");", start)
    mode_branch = dock[start:end]
    assert "dock-mode-bar" in mode_branch
    assert "dock-mode-icon" in mode_branch
    assert "dock-panel" not in mode_branch
    # The queue branch builds its square and panel after the mode branch.
    rest = dock[end:]
    assert "dock-sw" in rest
    assert "dock-panel" in rest
