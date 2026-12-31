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

__doc__ = """Construct the Slack app manifest JSON the gateway uploads to Slack.

Slack declares an app with a single JSON document: bot scopes, subscribed
events, slash commands, and the assistant view are all fields in that one
file an operator pastes into, or uploads to, the app dashboard. This
module builds that document from the same registry the gateway uses to
dispatch commands, so the manifest cannot drift from the live bot: each slash
command the adapter handles shows up in the manifest and every scope the
adapter requires is listed.

The generated manifest assumes Socket Mode (no public request URL), matching
how the gateway connects. A request-URL deployment can still be produced by
passing the relevant keyword arguments.
"""

from typing import Any, Iterable

__all__ = ["build_slack_manifest"]

# Bot scopes the adapter requires, grouped by feature so a missing scope is
# easy to trace back to the handler that needs it.
_DEFAULT_BOT_SCOPES = [
    # Required to react to mentions and drive assistant threads.
    "app_mentions:read",
    "assistant:write",
    # Read and post across public channels, groups and DMs.
    "channels:history",
    "channels:read",
    "groups:history",
    "groups:read",
    "im:history",
    "im:read",
    "im:write",
    # Multi-person IMs, needed for mpim events and history.
    "mpim:history",
    "mpim:read",
    "mpim:write",
    # Send messages and react to them.
    "chat:write",
    "chat:write.public",
    "commands",
    "reactions:read",
    "reactions:write",
    # Read files shared with the bot.
    "files:read",
    # Look up the user directory, email addresses included.
    "users:read",
    "users:read.email",
]

# Events the gateway subscribes to, matching the ``@app.event(...)``
# registrations in the Slack adapter.
_DEFAULT_BOT_EVENTS = [
    "app_mention",
    "message.channels",
    "message.groups",
    "message.im",
    "message.mpim",
    "app_home_opened",
    "app_context_changed",
    "file_shared",
    "file_created",
    "file_change",
    "reaction_added",
    "reaction_removed",
    "assistant_thread_started",
    "assistant_thread_context_changed",
]

_SUGGESTED_PROMPTS = [
    {"title": "Plan a task", "message": "Plan how to tackle the following task: "},
    {"title": "Summarise a thread", "message": "Summarise the key points of this thread."},
]

# Length limits enforced by Slack's manifest validation.
_MAX_COMMAND_NAME = 32
_MAX_TEXT = 2000


def _slash_commands() -> list[dict[str, str]]:
    """Build the manifest ``slash_commands`` list from the command registry.

    The ``/encre`` entry is always appended so the bot stays reachable even
    if the registry import fails or a name is filtered out.
    """
    entries: list[dict[str, str]] = []
    seen: set[str] = set()

    def _add(raw_name: str, description: str) -> None:
        name = (raw_name or "").lstrip("/").strip().lower()
        name = name[:_MAX_COMMAND_NAME]
        if not name or name in seen:
            return
        seen.add(name)
        entries.append(
            {
                "command": f"/{name}",
                "description": (description or f"/{name}")[:_MAX_TEXT],
                "usage_hint": "[args]",
                "should_escape": False,
            }
        )

    try:
        from encre_agent.commands import slack_native_slashes

        for name, description, _extra in slack_native_slashes():
            _add(name, description)
    except Exception:
        # ``encre.commands`` pulls in the skill registry; when that import is
        # unavailable, or the helper is absent, the slash registry provides the
        # fallback so the manifest still lists every builtin command.
        try:
            from encre.slash_commands import all_builtin_commands

            for command in all_builtin_commands():
                _add(getattr(command, "name", ""), getattr(command, "description", ""))
        except Exception:
            pass

    # Ensure the primary entry point exists regardless of registry output.
    _add("encre", "Talk to Encre Agent")
    return entries


def build_slack_manifest(
    bot_name: str = "Encre",
    bot_description: str = "Your Encre agent on Slack",
    *,
    request_url: str = "",
    interactivity_url: str = "",
    socket_mode_enabled: bool = True,
    extra_bot_scopes: Iterable[str] = (),
    extra_events: Iterable[str] = (),
    extra_slash_commands: Iterable[tuple[str, str]] = (),
) -> dict[str, Any]:
    """Build the Slack app manifest dict.

    Merges the default scopes and events with any extras, deduplicates them in
    insertion order, then assembles the manifest sections (bot user, app home,
    assistant view, slash commands, OAuth scopes, and event settings).

    Args:
        bot_name: Display name of the bot user.
        bot_description: Short description shown in Slack surfaces.
        request_url: Event-subscription request URL (empty for Socket Mode).
        interactivity_url: Interactivity request URL (empty for Socket Mode).
        socket_mode_enabled: Whether the app uses Socket Mode.
        extra_bot_scopes: Additional bot scopes to merge in.
        extra_events: Additional bot events to merge in.
        extra_slash_commands: Additional ``(name, description)`` slash commands.

    Returns:
        A JSON-serialisable manifest dict for ``slack-manifest.json``.
    """
    scopes = list(dict.fromkeys([*_DEFAULT_BOT_SCOPES, *extra_bot_scopes]))
    events = list(dict.fromkeys([*_DEFAULT_BOT_EVENTS, *extra_events]))

    commands = _slash_commands()
    if extra_slash_commands:
        seen = {entry["command"] for entry in commands}
        for name, description in extra_slash_commands:
            normalized = f"/{(name or '').lstrip('/').strip().lower()}"[:_MAX_COMMAND_NAME]
            if normalized != "/" and normalized not in seen:
                seen.add(normalized)
                commands.append(
                    {
                        "command": normalized,
                        "description": (description or normalized)[:_MAX_TEXT],
                        "usage_hint": "[args]",
                        "should_escape": False,
                    }
                )

    features: dict[str, Any] = {
        "bot_user": {
            "display_name": bot_name,
            "always_online": True,
        },
        "app_home": {
            "home_tab_enabled": True,
            "messages_tab_enabled": True,
            "messages_tab_read_only_enabled": False,
        },
        "assistant_view": {
            "assistant_description": bot_description,
            "suggested_prompts": list(_SUGGESTED_PROMPTS),
        },
        "slash_commands": commands,
    }

    interactivity: dict[str, Any] = {"is_enabled": True}
    if interactivity_url:
        interactivity["request_url"] = interactivity_url

    return {
        "display_information": {
            "name": bot_name,
            "description": bot_description,
            "background_color": "#1a1a2e",
        },
        "features": features,
        "oauth_config": {
            "scopes": {
                "bot": scopes,
            }
        },
        "settings": {
            "event_subscriptions": {
                "bot_events": events,
                **({"request_url": request_url} if request_url else {}),
            },
            "interactivity": interactivity,
            "org_deploy_enabled": False,
            "socket_mode_enabled": socket_mode_enabled,
            "token_rotation_enabled": False,
        },
    }

