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

__doc__ = """Native desktop notification backend."""


import base64
import os
import sys
from typing import Any

from encre.pluginapi.process import create_subprocess_run

from ea_tool_notify.constants import (
    DEFAULT_TITLE,
    DESKTOP_COMMAND_TIMEOUT_SECONDS,
    WINDOWS_COMMAND_TIMEOUT_SECONDS,
)


def _send_windows(title: str, message: str) -> str:
    """Show a Windows notification through a PowerShell MessageBox."""
    # The message and title are single-quoted literals so text cannot break
    # the PowerShell command.
    msg_lit = "'" + message.replace("'", "''") + "'"
    title_lit = "'" + title.replace("'", "''") + "'"
    ps_body = (
        "Add-Type -AssemblyName PresentationFramework;"
        f"[System.Windows.MessageBox]::Show({msg_lit},{title_lit},0,64) | Out-Null"
    )
    encoded = base64.b64encode(ps_body.encode("utf-16-le")).decode("ascii")
    create_subprocess_run(
        ["powershell", "-NoProfile", "-EncodedCommand", encoded],
        capture_output=True,
        timeout=WINDOWS_COMMAND_TIMEOUT_SECONDS,
    )
    return f"Windows notification sent: {title}"


def _send_macos(title: str, message: str) -> str:
    """Show a macOS notification through osascript with argv-safe text."""
    create_subprocess_run(
        [
            "osascript",
            "-e",
            "on run argv",
            "-e",
            "display notification (item 2 of argv) with title (item 1 of argv)",
            "-e",
            "end run",
            title,
            message,
        ],
        capture_output=True,
        timeout=DESKTOP_COMMAND_TIMEOUT_SECONDS,
    )
    return f"macOS notification sent: {title}"


def _send_linux(title: str, message: str) -> str:
    """Show a Linux notification through notify-send."""
    try:
        create_subprocess_run(
            ["notify-send", title, message],
            capture_output=True,
            timeout=DESKTOP_COMMAND_TIMEOUT_SECONDS,
        )
        return f"Linux notification sent: {title}"
    except FileNotFoundError:
        return "notify-send not found. Install libnotify-bin."


def send_desktop(kwargs: dict[str, Any]) -> str:
    """Dispatch a native desktop toast on Windows, macOS, or Linux."""
    message = str(kwargs.get("message", "") or "")
    if not message:
        return "Missing required field: message"
    title = str(kwargs.get("title", DEFAULT_TITLE) or DEFAULT_TITLE)
    try:
        if os.name == "nt":
            return _send_windows(title, message)
        if sys.platform == "darwin":
            return _send_macos(title, message)
        return _send_linux(title, message)
    except Exception as exc:
        return f"Desktop notification failed: {exc}"
