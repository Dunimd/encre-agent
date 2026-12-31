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

"""Bundled-plugin hooks, setup wizard and standalone sender for Slack."""

import os

from encre.pluginapi.fs import makedirs, write_text

from encre_agent.gateway.platforms.connector_common import apply_yaml_env_fields
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)


# --------------------------------------------------------------------------
# Bundled-plugin hooks (#41112 / #3823)
#
# Everything below this line is the bundled-plugin surface of the Slack
# adapter: the ``register(ctx)`` entry point plus the hook implementations
# (``_standalone_send``, ``interactive_setup``, ``_apply_yaml_config``,
# ``_is_connected``, ``_build_adapter``) that hold the adapter's per-platform
# touchpoints -- the ``Platform.SLACK`` connected check, the ``slack_cfg``
# YAML-to-env translation, the setup wizard, and the standalone-send dispatch.
# Their shape matches the equivalent Discord hooks.
# --------------------------------------------------------------------------


async def _standalone_send(
    pconfig,
    chat_id,
    message,
    *,
    thread_id=None,
    media_files=None,
    force_document=False,
):
    """Deliver a Slack message out of process via the Web API ``chat.postMessage``.

    Fulfils the ``standalone_sender_fn`` contract so ``deliver=slack`` cron jobs
    work when the cron process is not co-located with the gateway (the
    in-process adapter weakref is ``None`` then). It mirrors the
    standalone-send dispatch in ``tools/send_message_tool.py``.

    mrkdwn formatting is applied the way the gateway path renders Slack text --
    through a throwaway ``SlackAdapter`` instance's ``format_message`` -- so
    cron-delivered messages render identically to gateway-delivered ones.
    """
    token = getattr(pconfig, "token", None) or os.getenv("SLACK_BOT_TOKEN", "")
    if not token:
        return {"error": "Slack send failed: SLACK_BOT_TOKEN not configured"}

    formatted = message
    if message:
        try:
            from .adapter import SlackAdapter

            _fmt_adapter = SlackAdapter.__new__(SlackAdapter)
            formatted = _fmt_adapter.format_message(message)
        except Exception:
            logger.debug(
                "Failed to apply Slack mrkdwn formatting in _standalone_send",
                exc_info=True,
            )

    import aiohttp

    try:
        from encre.pluginapi.gateway import resolve_proxy_url, proxy_kwargs_for_aiohttp

        _proxy = resolve_proxy_url()
        _sess_kw, _req_kw = proxy_kwargs_for_aiohttp(_proxy)
        url = "https://slack.com/api/chat.postMessage"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30), **_sess_kw) as session:
            payload = {"channel": chat_id, "text": formatted, "mrkdwn": True}
            if thread_id:
                payload["thread_ts"] = thread_id
            async with session.post(url, headers=headers, json=payload, **_req_kw) as resp:
                data = await resp.json()
                if data.get("ok"):
                    return {
                        "success": True,
                        "platform": "slack",
                        "chat_id": chat_id,
                        "message_id": data.get("ts"),
                    }
                return {"error": f"Slack API error: {data.get('error', 'unknown')}"}
    except Exception as e:
        return {"error": f"Slack send failed: {e}"}


def interactive_setup() -> None:
    """Walk the user through Slack bot setup.

    Follows the shape of Discord's ``interactive_setup``: it lazy-imports the
    CLI helpers to keep the plugin's import surface small, generates and writes
    the Slack app manifest, prompts for the bot and app tokens, captures an
    allow-list, and offers to set a home channel. This is the plugin-side
    equivalent of ``encre_cli/setup.py::_setup_slack``.
    """
    from pathlib import Path
    from encre.pluginapi.system import get_env_value, save_env_value
    from encre.pluginapi.system import (
        prompt,
        prompt_yes_no,
        print_header,
        print_info,
        print_success,
        print_warning,
    )

    def _write_slack_manifest_and_instruct() -> None:
        """Write the Slack app manifest under the data dir and print
        the paste-into-Slack instructions. Failures are non-fatal.
        """
        try:
            from encre.pluginapi.system import build_full_manifest
            from encre.pluginapi.system import get_data_dir
            import json as _json

            manifest = build_full_manifest(
                bot_name="Encre",
                bot_description="Your Encre agent on Slack",
            )
            target = Path(get_data_dir("gateway", "connectors", "slack")) / "slack-manifest.json"
            makedirs(target.parent)
            write_text(
                target,
                _json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            )
            print_success(f"Slack app manifest written to: {target}")
            print_info(
                "   Paste it into https://api.slack.com/apps →your app →Features "
                "→App Manifest →Edit, then Save.  Slack will prompt to "
                "reinstall if scopes or slash commands changed."
            )
            print_info("   Re-run `encre slack manifest --write` anytime to refresh after Encre adds new commands.")
        except Exception as e:
            print_warning(f"Could not write Slack manifest: {e}")

    print_header("Slack")
    existing = get_env_value("SLACK_BOT_TOKEN")
    if existing:
        print_info("Slack: already configured")
        if not prompt_yes_no("Reconfigure Slack?", False):
            # Skip reconfiguration but still offer a manifest refresh, so
            # newly registered commands (/btw, /stop, ...) appear in Slack.
            if prompt_yes_no(
                "Regenerate the Slack app manifest with the latest command list? (recommended after `encre update`)",
                True,
            ):
                _write_slack_manifest_and_instruct()
            return

    print_info("Steps to create a Slack app:")
    print_info("   1. Go to https://api.slack.com/apps →Create New App")
    print_info("      Pick 'From an app manifest' —we'll generate one for you below.")
    print_info("   2. Enable Socket Mode: Settings →Socket Mode →Enable")
    print_info("      —Create an App-Level Token with 'connections:write' scope")
    print_info("   3. Install to Workspace: Settings →Install App")
    print_info("   4. After installing, invite the bot to channels: /invite @YourBot")
    print()
    print_info("   Full guide: https://encre-agent.example.com/docs/user-guide/messaging/slack/")
    print()

    # Write the manifest up front so the user can paste it into the
    # "Create from manifest" flow instead of adding scopes, events and
    # slash commands one at a time.
    _write_slack_manifest_and_instruct()

    print()
    bot_token = prompt("Slack Bot Token (xoxb-...)", password=True)
    if not bot_token:
        return
    save_env_value("SLACK_BOT_TOKEN", bot_token)
    app_token = prompt("Slack App Token (xapp-...)", password=True)
    if app_token:
        save_env_value("SLACK_APP_TOKEN", app_token)
    print_success("Slack tokens saved")

    print()
    print_info("🔒 Security: Restrict who can use your bot")
    print_info("   To find a Member ID: click a user's name →View full profile →✳→Copy member ID")
    print()
    allowed_users = prompt("Allowed user IDs (comma-separated, leave empty to deny everyone except paired users)")
    if allowed_users:
        save_env_value("SLACK_ALLOWED_USERS", allowed_users.replace(" ", ""))
        print_success("Slack allowlist configured")
    else:
        print_warning("⚠️  No Slack allowlist set - unpaired users will be denied by default.")
        print_info(
            "   Set SLACK_ALLOW_ALL_USERS=true or GATEWAY_ALLOW_ALL_USERS=true only if you intentionally want open workspace access."
        )

    print()
    print_info("📬 Home Channel: where Encre delivers cron job results,")
    print_info("   cross-platform messages, and notifications.")
    print_info("   To get a channel ID: open the channel in Slack, then right-click")
    print_info("   the channel name →Copy link —the ID starts with C (e.g. C01ABC2DE3F).")
    print_info("   You can also set this later by typing /set-home in a Slack channel.")
    home_channel = prompt("Home channel ID (leave empty to set later with /set-home)")
    if home_channel:
        save_env_value("SLACK_HOME_CHANNEL", home_channel.strip())


def _apply_yaml_config(yaml_cfg: dict, slack_cfg: dict) -> dict | None:
    """Translate the ``slack:`` keys of ``config.yaml`` into ``SLACK_*`` env vars.

    Fulfils the ``apply_yaml_config_fn`` contract (#24849). This is the
    plugin-side implementation of the ``slack_cfg`` translation that
    ``gateway/config.py::load_gateway_config()`` performs.

    SlackAdapter reads its runtime configuration through ``os.getenv()`` in the
    connect and handle paths, so instead of reworking those call sites to read
    ``PlatformConfig.extra``, this hook keeps the existing env-driven model and
    owns the YAML-to-env translation here, next to the adapter that consumes it.
    Env vars win over YAML -- every assignment is guarded by ``not os.getenv(...)``
    so an explicit env var survives a config.yaml update. Returns ``None``
    because nothing is seeded into ``PlatformConfig.extra`` directly (every
    setting flows through env).
    """
    apply_yaml_env_fields(
        slack_cfg,
        (
            ("require_mention", "SLACK_REQUIRE_MENTION", "bool"),
            ("strict_mention", "SLACK_STRICT_MENTION", "bool"),
            ("allow_bots", "SLACK_ALLOW_BOTS", "bool"),
            ("free_response_channels", "SLACK_FREE_RESPONSE_CHANNELS", "csv"),
            ("reactions", "SLACK_REACTIONS", "bool"),
            ("allowed_channels", "SLACK_ALLOWED_CHANNELS", "csv"),
        ),
    )
    return None  # every setting flows through env, so nothing merges into extras


def _is_connected(config) -> bool:
    """Report Slack connectivity: it holds when SLACK_BOT_TOKEN is set.

    The lookup goes through ``encre.gateway.get_env_value`` at call time
    rather than through the plugin's own bound import, so tests that patch
    ``gateway_mod.get_env_value`` can suppress an ambient ``SLACK_BOT_TOKEN``
    env var. This reproduces the ``Platform.SLACK`` connected check the core
    gateway performs.
    """
    from encre.pluginapi.system import get_env_value

    return bool((get_env_value("SLACK_BOT_TOKEN") or "").strip())


def _build_adapter(config):
    """Build a SlackAdapter from a PlatformConfig."""
    from .adapter import SlackAdapter

    return SlackAdapter(config)
