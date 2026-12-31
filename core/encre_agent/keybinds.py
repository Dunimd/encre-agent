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

__doc__ = """Keyboard shortcut configuration.

Follows the same pattern as ``settings_manager.py``:

- Hardcoded defaults in :func:`default_keybinds`.
- Encrypted persistence at ``<data_dir>/keybinds.json``.
- First use auto-creates the encrypted file from defaults.
- Users can customise shortcuts by editing the decrypted mapping directly.

The persisted file is reconciled against the defaults on every load: entries
whose ``id`` no longer exists are pruned, and defaults added by newer builds
are merged in, so the shipped set always matches the running product.
Legacy action ids are renamed in place to keep their accelerator customizations.
"""


import json
from pathlib import Path
from typing import Any

from encre.capabilities.fs import write_text
from encre_agent.crypto import decrypt, encrypt
from encre.logging_config import get_logger

logger = get_logger(__name__)

_KEYBINDS_FILE = "keybinds.json"


def _config_path() -> Path:
    from encre_agent.paths import get_data_dir

    return get_data_dir("config") / _KEYBINDS_FILE


def default_keybinds() -> dict[str, Any]:
    """Return the built-in default keybinding set, grouped by category.

    Each entry carries a stable ``id`` (the rebinding anchor), a ``keys`` list
    of accelerator strings, a ``category`` for grouping in the settings panel,
    and a human-readable ``description``.
    """
    return {
        "version": 1,
        "keybinds": [
            # Application: window-level controls (quit, devtools, reload, fullscreen)
            {
                "id": "quit",
                "keys": ["ctrlcmd+q"],
                "category": "application",
                "description": "Quit application",
            },
            {
                "id": "devtools",
                "keys": ["ctrlcmd+shift+i"],
                "category": "application",
                "description": "Toggle developer tools",
            },
            {
                "id": "reload",
                "keys": ["ctrlcmd+r"],
                "category": "application",
                "description": "Refresh sessions / workspace list",
            },
            {
                "id": "fullscreen",
                "keys": ["f11"],
                "category": "application",
                "description": "Toggle fullscreen",
            },
            # Session Management: creating, navigating, and disposing chat sessions
            {
                "id": "new_session",
                "keys": ["ctrlcmd+l"],
                "category": "session",
                "description": "New session",
            },
            {
                "id": "next_session",
                "keys": ["ctrlcmd+tab"],
                "category": "session",
                "description": "Next session",
            },
            {
                "id": "prev_session",
                "keys": ["ctrlcmd+shift+tab"],
                "category": "session",
                "description": "Previous session",
            },
            {
                "id": "delete_session",
                "keys": ["ctrlcmd+shift+d"],
                "category": "session",
                "description": "Delete current session",
            },
            {
                "id": "rename_session",
                "keys": ["ctrlcmd+shift+e"],
                "category": "session",
                "description": "Rename current session",
            },
            {
                "id": "export_session",
                "keys": ["ctrlcmd+shift+x"],
                "category": "session",
                "description": "Export session as Markdown",
            },
            # Message Operations: editing, copying, undoing, and retrying messages
            {
                "id": "edit_last_message",
                "keys": ["ctrlcmd+up"],
                "category": "messages",
                "description": "Edit last message",
            },
            {
                "id": "copy_last_response",
                "keys": ["ctrlcmd+shift+c"],
                "category": "messages",
                "description": "Copy last AI response",
            },
            {
                "id": "undo_message",
                "keys": ["ctrlcmd+z"],
                "category": "messages",
                "description": "Undo / retract last message",
            },
            {
                "id": "delete_message",
                "keys": ["ctrlcmd+shift+backspace"],
                "category": "messages",
                "description": "Delete selected message",
            },
            {
                "id": "retry",
                "keys": ["ctrlcmd+shift+t"],
                "category": "messages",
                "description": "Retry (normal)",
            },
            {
                "id": "retry_detailed",
                "keys": ["ctrlcmd+shift+s"],
                "category": "messages",
                "description": "Retry (detailed)",
            },
            {
                "id": "retry_concise",
                "keys": ["ctrlcmd+shift+o"],
                "category": "messages",
                "description": "Retry (concise)",
            },
            # Input Area: file attachment/upload and prompt-history navigation
            {
                "id": "attach_file",
                "keys": ["ctrlcmd+shift+g"],
                "category": "input",
                "description": "Attach file",
            },
            {
                "id": "upload_file",
                "keys": ["ctrlcmd+u"],
                "category": "input",
                "description": "Upload file",
            },
            {
                "id": "history_prev",
                "keys": ["ctrlcmd+alt+up"],
                "category": "input",
                "description": "Previous input history",
            },
            {
                "id": "history_next",
                "keys": ["ctrlcmd+down"],
                "category": "input",
                "description": "Next input history",
            },
            # Mode Switching: agent mode toggles and generation cancellation
            {
                "id": "toggle_goal_mode",
                "keys": ["ctrlcmd+shift+p"],
                "category": "modes",
                "description": "Toggle Goal mode",
            },
            {
                "id": "toggle_spec_mode",
                "keys": ["ctrlcmd+shift+l"],
                "category": "modes",
                "description": "Toggle Spec mode",
            },
            {
                "id": "cancel",
                "keys": ["escape"],
                "category": "modes",
                "description": "Cancel / stop generation",
            },
            # Sidebar / Navigation: top-level view switching
            {
                "id": "toggle_sidebar",
                "keys": ["ctrlcmd+b"],
                "category": "navigation",
                "description": "Toggle sidebar",
            },
            {
                "id": "view_chat",
                "keys": ["ctrlcmd+1"],
                "category": "navigation",
                "description": "Chat view",
            },
            {
                "id": "view_automation",
                "keys": ["ctrlcmd+4"],
                "category": "navigation",
                "description": "Automation view",
            },
            # Search: global and in-settings search
            {
                "id": "search_global",
                "keys": ["ctrlcmd+k"],
                "category": "search",
                "description": "Global search",
            },
            {
                "id": "search_settings",
                "keys": ["ctrlcmd+f"],
                "category": "search",
                "description": "Search in settings",
            },
            # Settings: shortcuts that jump straight to a settings section
            {
                "id": "open_settings",
                "keys": ["ctrlcmd+,"],
                "category": "settings",
                "description": "Open settings",
            },
            {
                "id": "settings_general",
                "keys": ["ctrlcmd+shift+,"],
                "category": "settings",
                "description": "Settings - General",
            },
            {
                "id": "settings_models",
                "keys": ["ctrlcmd+shift+m"],
                "category": "settings",
                "description": "Settings - Model management",
            },
            {
                "id": "settings_skills",
                "keys": ["ctrlcmd+shift+k"],
                "category": "settings",
                "description": "Settings - Skills & commands",
            },
            {
                "id": "settings_mcp",
                "keys": ["ctrlcmd+shift+h"],
                "category": "settings",
                "description": "Settings - MCP servers",
            },
            {
                "id": "settings_agent",
                "keys": ["ctrlcmd+shift+a"],
                "category": "settings",
                "description": "Settings - Agent config",
            },
            {
                "id": "settings_library",
                "keys": ["ctrlcmd+alt+i"],
                "category": "settings",
                "description": "Settings - Library",
            },
            {
                "id": "settings_assist",
                "keys": ["ctrlcmd+shift+r"],
                "category": "settings",
                "description": "Settings - Assist panels",
            },
            {
                "id": "settings_firmiana",
                "keys": ["ctrlcmd+shift+y"],
                "category": "settings",
                "description": "Settings - Firmiana",
            },
            {
                "id": "settings_usage",
                "keys": ["ctrlcmd+shift+u"],
                "category": "settings",
                "description": "Settings - Usage statistics",
            },
            {
                "id": "settings_about",
                "keys": ["ctrlcmd+shift+q"],
                "category": "settings",
                "description": "Settings - About",
            },
            {
                "id": "settings_gateway",
                "keys": ["ctrlcmd+alt+g"],
                "category": "settings",
                "description": "Settings - Gateway",
            },
            {
                "id": "settings_plugins",
                "keys": ["ctrlcmd+alt+p"],
                "category": "settings",
                "description": "Settings - Plugins",
            },
            {
                "id": "settings_shortcuts",
                "keys": ["ctrlcmd+alt+k"],
                "category": "settings",
                "description": "Settings - Keyboard shortcuts",
            },
            {
                "id": "settings_storage",
                "keys": ["ctrlcmd+alt+u"],
                "category": "settings",
                "description": "Settings - Storage",
            },
            {
                "id": "settings_developer",
                "keys": ["ctrlcmd+alt+d"],
                "category": "settings",
                "description": "Settings - Developer",
            },
            # Session Inner Panels: per-session dockable panels and tab switching
            {
                "id": "toggle_terminal",
                "keys": ["ctrlcmd+`"],
                "category": "panels",
                "description": "Toggle terminal panel",
            },
            {
                "id": "toggle_browser",
                "keys": ["ctrlcmd+shift+b"],
                "category": "panels",
                "description": "Toggle browser panel",
            },
            {
                "id": "toggle_editor",
                "keys": ["ctrlcmd+shift+w"],
                "category": "panels",
                "description": "Toggle editor panel",
            },
            {
                "id": "toggle_review",
                "keys": ["ctrlcmd+shift+v"],
                "category": "panels",
                "description": "Toggle review panel",
            },
            {
                "id": "toggle_info",
                "keys": ["ctrlcmd+shift+j"],
                "category": "panels",
                "description": "Toggle info panel",
            },
            {
                "id": "toggle_files",
                "keys": ["ctrlcmd+shift+f"],
                "category": "panels",
                "description": "Toggle files panel",
            },
            {
                "id": "prev_tab",
                "keys": ["ctrlcmd+["],
                "category": "panels",
                "description": "Previous panel tab",
            },
            {
                "id": "next_tab",
                "keys": ["ctrlcmd+]"],
                "category": "panels",
                "description": "Next panel tab",
            },
            # Automation: scheduling and running automation tasks
            {
                "id": "automation_open",
                "keys": ["ctrlcmd+alt+a"],
                "category": "automation",
                "description": "Open automation panel",
            },
            {
                "id": "automation_new",
                "keys": ["ctrlcmd+alt+n"],
                "category": "automation",
                "description": "New automation task",
            },
            {
                "id": "automation_run",
                "keys": ["ctrlcmd+alt+enter"],
                "category": "automation",
                "description": "Run automation task",
            },
            {
                "id": "automation_toggle",
                "keys": ["ctrlcmd+alt+s"],
                "category": "automation",
                "description": "Toggle pause/resume",
            },
            {
                "id": "automation_history",
                "keys": ["ctrlcmd+alt+h"],
                "category": "automation",
                "description": "View automation history",
            },
            # Browser / ESD sub-app: mirrors the shortcuts the in-app browser fires
            {
                "id": "browser_back",
                "keys": ["alt+arrowleft"],
                "category": "browser",
                "description": "Browser: go back",
            },
            {
                "id": "browser_forward",
                "keys": ["alt+arrowright"],
                "category": "browser",
                "description": "Browser: go forward",
            },
            {
                "id": "browser_reload",
                "keys": ["f5", "ctrlcmd+alt+r"],
                "category": "browser",
                "description": "Browser: reload page",
            },
            {
                "id": "browser_bookmark",
                "keys": ["ctrlcmd+d"],
                "category": "browser",
                "description": "Browser: bookmark this page",
            },
            {
                "id": "browser_bookmarks",
                "keys": ["ctrlcmd+alt+b"],
                "category": "browser",
                "description": "Browser: open bookmarks",
            },
            {
                "id": "browser_settings",
                "keys": ["ctrlcmd+alt+,"],
                "category": "browser",
                "description": "Browser: open browser settings",
            },
            {
                "id": "browser_new_tab",
                "keys": ["ctrlcmd+t"],
                "category": "browser",
                "description": "Browser: new tab",
            },
            # Workspace: open or close a workspace
            {
                "id": "workspace_open",
                "keys": ["ctrlcmd+alt+o"],
                "category": "workspace",
                "description": "Open workspace",
            },
            {
                "id": "workspace_close",
                "keys": ["ctrlcmd+alt+c"],
                "category": "workspace",
                "description": "Close workspace",
            },
            # Notifications: open and clear the notification list
            {
                "id": "notifications_open",
                "keys": ["ctrlcmd+alt+m"],
                "category": "notifications",
                "description": "Open notifications",
            },
            {
                "id": "notifications_clear",
                "keys": ["ctrlcmd+alt+x"],
                "category": "notifications",
                "description": "Clear all notifications",
            },
            # Appearance: theme and UI-language cycling, plus the shortcuts reference
            {
                "id": "toggle_theme",
                "keys": ["ctrlcmd+alt+t"],
                "category": "appearance",
                "description": "Cycle theme (dark/light/system)",
            },
            {
                "id": "toggle_language",
                "keys": ["ctrlcmd+alt+l"],
                "category": "appearance",
                "description": "Cycle UI language",
            },
            {
                "id": "show_shortcuts",
                "keys": ["ctrlcmd+/"],
                "category": "general",
                "description": "Show keyboard shortcuts reference",
            },
        ],
    }


def load_keybinds() -> dict[str, Any]:
    """Load keybinds from the encrypted config file.

    On first use (file does not exist), the hardcoded defaults are
    written to disk and returned.

    A readable file is reconciled with :func:`default_keybinds` before it is
    returned: entries whose ``id`` is no longer shipped are dropped, and any
    default ``id`` missing from the file is appended, so a persisted file
    written by any other build converges on the current shortcut set.
    """
    path = _config_path()
    if path.is_file():
        try:
            raw = path.read_text(encoding="utf-8")
            binds = json.loads(decrypt(raw))
            # Prune entries whose id is no longer in the default set: the
            # persisted file outlives feature removal, so stale ids would
            # otherwise keep appearing in the settings panel forever.  Since
            # ids are the rebinding anchor, every user customisation of a
            # still-live id survives this filter.
            entries = binds.get("keybinds", [])
            # Rename the settings destination without discarding the user's
            # accelerator: Firmiana replaced the old memory-panel action id.
            renamed = 0
            for entry in entries:
                if isinstance(entry, dict) and entry.get("id") == "settings_memory":
                    entry["id"] = "settings_firmiana"
                    entry["description"] = "Settings - Firmiana"
                    renamed += 1
            default_ids = {b["id"] for b in default_keybinds()["keybinds"]}
            kept = [e for e in entries if isinstance(e, dict) and e.get("id") in default_ids]
            # Forward-merge defaults that this build ships but the file lacks
            # (for example the browser/ESD shortcuts): without this step the
            # settings panel would never list shortcuts added by a newer build.
            # Merged entries always take the DEFAULT keys; user rebinds of live
            # ids are untouched either way.
            have_ids = {e.get("id") for e in kept}
            added = [b for b in default_keybinds()["keybinds"] if b["id"] not in have_ids]
            if added or renamed or len(kept) != len(entries):
                logger.info(
                    "pruning %d stale entries (feature removed), merging %d new defaults, renamed %d legacy entries",
                    len(entries) - len(kept),
                    len(added),
                    renamed,
                )
                kept = kept + [
                    {
                        "id": b["id"],
                        "keys": list(b["keys"]),
                        "category": b["category"],
                        "description": b["description"],
                    }
                    for b in added
                ]
                binds["keybinds"] = kept
                save_keybinds(binds)
            logger.info("loaded %d entries from %s", len(binds.get("keybinds", [])), path)
            return binds
        except Exception as exc:
            logger.warning("failed to load from %s: %s — falling back to defaults", path, exc)

    binds = default_keybinds()
    save_keybinds(binds)
    logger.info("created default keybinds at %s", path)
    return binds


def save_keybinds(binds: dict[str, Any]) -> None:
    """Encrypt and persist keybinds to ``<data_dir>/keybinds.json``.

    Verifies the written data by reading it back immediately; a mismatch is
    logged and, if the readback cannot be decrypted, the write is retried once.
    """
    path = _config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(binds, ensure_ascii=False, indent=2)
    encrypted = encrypt(raw)
    write_text(path, encrypted, encoding="utf-8")

    # Readback verification — detect corruption early
    try:
        stored = path.read_text(encoding="utf-8")
        decrypted = decrypt(stored)
        verified = json.loads(decrypted)
        if verified.get("version") != binds.get("version"):
            logger.warning("save verification: version mismatch")
    except Exception as exc:
        logger.error("save verification FAILED: %s — re-saving", exc)
        # Retry once
        write_text(path, encrypted, encoding="utf-8")
        try:
            stored = path.read_text(encoding="utf-8")
            decrypt(stored)
        except Exception as exc2:
            logger.error("retry also failed: %s", exc2)


__all__ = ["default_keybinds", "load_keybinds", "save_keybinds"]
