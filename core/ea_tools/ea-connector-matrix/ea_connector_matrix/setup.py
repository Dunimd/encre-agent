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

"""
Matrix plugin glue: standalone delivery, interactive setup and config translation.

"""

import os
import re
import time
from urllib.parse import quote

import aiohttp
import markdown

from encre.pluginapi.system import get_logger
from encre_agent.gateway.platforms.connector_common import (
    apply_yaml_env_fields,
)

logger = get_logger(__name__)


def check_matrix_requirements() -> bool:
    """Return True when the Matrix adapter has credentials configured.

    Returns False with a log message unless ``MATRIX_HOMESERVER`` is set and an
    access token, refresh token, or password is configured. The mautrix stack
    and Markdown are declared plugin dependencies and imported at module load
    time.

    Returns:
        True when the adapter may connect, False when configuration is
        insufficient.
    """

    token = os.getenv("MATRIX_ACCESS_TOKEN", "")

    refresh_token = os.getenv("MATRIX_REFRESH_TOKEN", "")

    password = os.getenv("MATRIX_PASSWORD", "")

    homeserver = os.getenv("MATRIX_HOMESERVER", "")

    if not token and not refresh_token and not password:
        logger.debug("Matrix: no MATRIX_ACCESS_TOKEN, MATRIX_REFRESH_TOKEN, or MATRIX_PASSWORD set")

        return False

    if not homeserver:
        logger.warning("Matrix: MATRIX_HOMESERVER not set")

        return False

    return True


async def _standalone_send(
    pconfig,
    chat_id,
    message,
    *,
    thread_id=None,
    media_files=None,
    force_document=False,
):
    """Out-of-process Matrix delivery via the Client-Server API.

    Implements the standalone_sender_fn contract so deliver=matrix cron jobs
    succeed when cron runs separately from the encre.gateway. Converts markdown
    to HTML for rich rendering.

    Args:
        pconfig: Platform configuration carrying ``token`` and ``extra``.
        chat_id: Room id to deliver into.
        message: Message body.
        thread_id: Optional thread root to reply into.
        media_files: Optional media attachments.
        force_document: Whether to send media as a generic document.

    Returns:
        A dict with ``success`` and ``message_id``, or ``error``.
    """

    extra = getattr(pconfig, "extra", {}) or {}

    token = getattr(pconfig, "token", None)

    try:
        homeserver = (extra.get("homeserver") or os.getenv("MATRIX_HOMESERVER", "")).rstrip("/")

        token = token or os.getenv("MATRIX_ACCESS_TOKEN", "")

        if not homeserver or not token:
            return {"error": "Matrix not configured (MATRIX_HOMESERVER, MATRIX_ACCESS_TOKEN required)"}

        txn_id = f"encre_{int(time.time() * 1000)}_{os.urandom(4).hex()}"

        encoded_room = quote(chat_id, safe="")

        url = f"{homeserver}/_matrix/client/v3/rooms/{encoded_room}/send/m.room.message/{txn_id}"

        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

        payload = {"msgtype": "m.text", "body": message}

        html = markdown.markdown(message, extensions=["fenced_code", "tables"])
        html = re.sub(r"<h[1-6]>(.*?)</h[1-6]>", r"<strong>\1</strong>", html)
        payload["format"] = "org.matrix.custom.html"
        payload["formatted_body"] = html

        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
            async with session.put(url, headers=headers, json=payload) as resp:
                if resp.status not in {200, 201}:
                    body = await resp.text()

                    return {"error": f"Matrix API error ({resp.status}): {body}"}

                data = await resp.json()

        return {"success": True, "platform": "matrix", "chat_id": chat_id, "message_id": data.get("event_id")}

    except Exception as e:
        return {"error": f"Matrix send failed: {e}"}


def interactive_setup() -> None:
    """Configure Matrix credentials interactively.

    Lazy-imports the CLI helpers so the adapter module stays importable without
    them.
    """

    from encre.pluginapi.system import get_env_value, save_env_value

    from encre.pluginapi.system import (
        prompt,
        prompt_yes_no,
        print_header,
        print_info,
        print_success,
    )

    print_header("Matrix")

    existing = get_env_value("MATRIX_ACCESS_TOKEN") or get_env_value("MATRIX_PASSWORD")

    if existing:
        print_info("Matrix: already configured")

        if not prompt_yes_no("Reconfigure Matrix?", False):
            return

    print_info("Works with any Matrix homeserver (Synapse, Conduit, Dendrite, or matrix.org).")

    print_info("   1. Create a bot user on your homeserver, or use your own account")

    print_info("   2. Get an access token from Element, or provide user ID + password")

    homeserver = prompt("Homeserver URL (e.g. https://matrix.example.org)")

    if homeserver:
        save_env_value("MATRIX_HOMESERVER", homeserver.rstrip("/"))

    print_info("Auth: provide an access token (recommended), or user ID + password.")

    token = prompt("Access token (leave empty for password login)", password=True)

    if token:
        save_env_value("MATRIX_ACCESS_TOKEN", token)

        user_id = prompt("User ID (@bot:server —optional, will be auto-detected)")

        if user_id:
            save_env_value("MATRIX_USER_ID", user_id)

        print_success("Matrix access token saved")

    else:
        user_id = prompt("User ID (@bot:server)")

        if user_id:
            save_env_value("MATRIX_USER_ID", user_id)

        password = prompt("Password", password=True)

        if password:
            save_env_value("MATRIX_PASSWORD", password)

            print_success("Matrix credentials saved")

    if token or get_env_value("MATRIX_PASSWORD"):
        want_e2ee = prompt_yes_no("Enable end-to-end encryption (E2EE)?", False)

        if want_e2ee:
            save_env_value("MATRIX_E2EE_MODE", "required")

            print_success("E2EE enabled")

        print_info("🔒 Security: Restrict who can use your bot")

        print_info("   Matrix user IDs look like @username:server")

        allowed_users = prompt("Allowed user IDs (comma-separated, leave empty for open access)")

        if allowed_users:
            save_env_value("MATRIX_ALLOWED_USERS", allowed_users.replace(" ", ""))

            print_success("Matrix allowlist configured")

        else:
            print_info("⚠️ No allowlist set - anyone who can message the bot can use it!")

        print_info("📬 Home Room: where Encre delivers cron job results and notifications.")

        print_info("   Room IDs look like !abc123:server (shown in Element room settings)")

        print_info("   You can also set this later by typing /set-home in a Matrix room.")

        home_room = prompt("Home room ID (leave empty to set later with /set-home)")

        if home_room:
            save_env_value("MATRIX_HOME_ROOM", home_room)


def _apply_yaml_config(yaml_cfg: dict, matrix_cfg: dict) -> dict | None:
    """Translate config.yaml matrix: keys into MATRIX_* env vars.

    Implements the apply_yaml_config_fn contract (#24849). Environment
    variables take precedence over YAML values, and the function returns None
    because everything flows through env.

    Args:
        yaml_cfg: Top-level parsed YAML configuration.
        matrix_cfg: The ``matrix:`` sub-mapping.

    Returns:
        Always ``None``.
    """

    apply_yaml_env_fields(
        matrix_cfg,
        (
            ("require_mention", "MATRIX_REQUIRE_MENTION", "bool"),
            ("allowed_users", "MATRIX_ALLOWED_USERS", "csv"),
            ("free_response_rooms", "MATRIX_FREE_RESPONSE_ROOMS", "csv"),
            ("allowed_rooms", "MATRIX_ALLOWED_ROOMS", "csv"),
            ("ignore_user_patterns", "MATRIX_IGNORE_USER_PATTERNS", "csv"),
            ("process_notices", "MATRIX_PROCESS_NOTICES", "bool"),
            ("session_scope", "MATRIX_SESSION_SCOPE", "bool"),
            ("auto_thread", "MATRIX_AUTO_THREAD", "bool"),
            ("dm_mention_threads", "MATRIX_DM_MENTION_THREADS", "bool"),
            ("max_message_length", "MATRIX_MAX_MESSAGE_LENGTH", "str"),
        ),
    )
    return None


def _is_connected(config) -> bool:
    """Matrix is connected when a homeserver plus a credential is configured.

    The credential may be an access token, a refresh token, or a password.
    Values are read via encre.gateway.get_env_value so setup status callers
    that patch it observe the same value, and PlatformConfig extras
    (homeserver) are honoured too. As a plugin, Matrix needs an explicit
    is_connected so _platform_status and get_connected_platforms reflect real
    configuration rather than mere SDK presence. #41112.

    Args:
        config: Platform configuration.

    Returns:
        True when a homeserver and a credential are both present.
    """

    extra = getattr(config, "extra", {}) or {}

    from encre.pluginapi.system import get_env_value

    homeserver = extra.get("homeserver") or get_env_value("MATRIX_HOMESERVER") or ""

    token = (
        getattr(config, "token", None)
        or get_env_value("MATRIX_ACCESS_TOKEN")
        or get_env_value("MATRIX_REFRESH_TOKEN")
        or get_env_value("MATRIX_PASSWORD")
        or ""
    )

    return bool(str(homeserver).strip() and str(token).strip())


def _check_requirements():
    """Report whether the Matrix adapter can be enabled at all.

    Wired as the ``check_fn`` on the Matrix
    :class:`encre.gateway.platform_registry.GatewayAdapterSpec` in
    ``ea_connector_matrix.plugin``, so the registry, the adapter list, and
    the CLI probe can cheaply test availability before building anything.

    Returns:
        ``True``.  Every heavy dependency (``mautrix``, ``markdown``,
        ``aiohttp_socks``) is imported at module top, so a successful import
        of this module already proves the SDK is present; the probe is kept
        for interface compatibility with the registry's ``check_fn``
        contract.

    Note:
        This is only the static availability gate. Whether credentials, E2EE
        mode, and proxy settings are actually valid is decided later by
        :func:`check_matrix_requirements`. Keeping this function free of I/O,
        logging, and environment reads matters because ``check_fn`` is invoked
        on every registry scan.
    """
    return True
