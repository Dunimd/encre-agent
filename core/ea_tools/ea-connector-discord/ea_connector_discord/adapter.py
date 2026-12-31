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

__doc__ = """
Discord platform adapter for the Encre gateway layer.

Composes :class:`DiscordAdapter` from per-responsibility mixins living in this
package:

* :mod:`._gateway` -- bot lifecycle, liveness probing, teardown;
* :mod:`._gating` -- admission policy, allowlists, mention gates, slash auth;
* :mod:`._slash` -- native slash-command registration and sync;
* :mod:`._backfill` -- durable missed-message recovery and response ledger;
* :mod:`._reactions` -- processing-state reactions;
* :mod:`._outbound` -- send, edit, media upload, and typing;
* :mod:`._voice` -- voice connections, playback, listening, and :class:`VoiceReceiver`;
* :mod:`._inbound` -- message handling, threads, attachments, channel context;
* :mod:`._interactions` -- approval and picker prompts backed by :mod:`._views`.

Shared helpers, constants, and the eager ``discord.py`` imports live in
:mod:`._common`; the standalone REST sender lives in :mod:`._standalone`.

Public API: :class:`DiscordAdapter`, :class:`VoiceReceiver`, and the plugin
hooks ``interactive_setup``, ``_apply_yaml_config``, ``_is_connected`` and
``_build_adapter``. Adapter registration is performed by the
ea-connector-discord connector plugin, whose ``GatewayAdapterSpec``
(``plugin.py``) bridges this module's factory and dependency checker into
:data:`encre.gateway.platform_registry.platform_registry` at activation time.
"""


import os

from encre_agent.gateway.platforms.connector_common import (
    BasePlatformConnector,
    apply_yaml_env_fields,
    set_env_value_if_absent,
)
from encre.pluginapi.gateway import BasePlatformAdapter

from ._backfill import DiscordBackfillMixin
from ._gating import DiscordGatingMixin
from ._gateway import DiscordGatewayMixin
from ._inbound import DiscordInboundMixin
from ._interactions import DiscordInteractionMixin
from ._outbound import DiscordOutboundMixin
from ._reactions import DiscordReactionMixin
from ._slash import DiscordSlashMixin
from ._standalone import _standalone_send
from ._voice import DiscordVoiceMixin, VoiceReceiver

__all__ = [
    "DiscordAdapter",
    "VoiceReceiver",
    "check_discord_requirements",
    "interactive_setup",
    "_apply_yaml_config",
    "_is_connected",
    "_build_adapter",
    "_standalone_send",
]


class DiscordAdapter(
    DiscordGatewayMixin,
    DiscordGatingMixin,
    DiscordSlashMixin,
    DiscordBackfillMixin,
    DiscordReactionMixin,
    DiscordOutboundMixin,
    DiscordVoiceMixin,
    DiscordInboundMixin,
    DiscordInteractionMixin,
    BasePlatformConnector,
    BasePlatformAdapter,
):
    """
    Discord bot adapter.

    Owns the Discord-facing surface of the gateway:
    - Receiving messages from servers and DMs
    - Sending responses with Discord markdown
    - Thread support
    - Native slash commands (/ask, /reset, /status, /stop)
    - Button-based exec approvals
    - Auto-threading for long conversations
    - Reaction-based feedback
    """

    # Discord message limits
    MAX_MESSAGE_LENGTH = 2000
    _SPLIT_THRESHOLD = 1900  # near the 2000-char split point
    supports_code_blocks = True  # Discord markdown renders fenced code blocks natively
    splits_long_messages = True  # send() chunks via truncate_message(MAX_MESSAGE_LENGTH)

    # Auto-disconnect from voice channel after this many seconds of inactivity
    VOICE_TIMEOUT = 300


def check_discord_requirements() -> bool:
    """Return whether the declared ``discord.py`` dependency is available.

    ``discord`` is imported eagerly at package import time, so reaching this
    call already proves the dependency is installed.
    """
    return True


def _clean_discord_user_ids(raw: str) -> list:
    """Strip common Discord mention prefixes from a comma-separated ID string."""
    cleaned = []
    for uid in raw.replace(" ", "").split(","):
        uid = uid.strip()
        if uid.startswith("<@") and uid.endswith(">"):
            uid = uid.lstrip("<@!").rstrip(">")
        if uid.lower().startswith("user:"):
            uid = uid[5:]
        if uid:
            cleaned.append(uid)
    return cleaned


def interactive_setup() -> None:
    """Guide the user through Discord bot setup.

    Mirrors Teams' ``interactive_setup`` shape: lazy-imports CLI helpers so
    the plugin's import surface stays small, prompts for the bot token,
    captures an allowlist, and offers to set a home channel.
    """
    get_env_value = lambda k: os.environ.get(k, "")
    save_env_value = lambda k, v: None

    def prompt(message: str = "", **_kwargs) -> str:
        return input(message)

    def prompt_yes_no(message: str, default: bool = False) -> bool:
        answer = input(message).strip().lower()
        if not answer:
            return default
        return answer in ("y", "yes")

    print_header = print
    print_info = print
    print_success = print

    print_header("Discord")
    existing = get_env_value("DISCORD_BOT_TOKEN")
    if existing:
        print_info("Discord: already configured")
        if not prompt_yes_no("Reconfigure Discord?", False):
            if not get_env_value("DISCORD_ALLOWED_USERS"):
                print_info(
                    "⚠️  Discord has no user allowlist. With the fail-closed default, "
                    "messages are denied unless you configure allowed users, roles, "
                    "or channels, or set DISCORD_ALLOW_ALL_USERS=true."
                )
                if prompt_yes_no("Add allowed users now?", True):
                    print_info("   To find Discord ID: Enable Developer Mode, right-click name → Copy ID")
                    allowed_users = prompt("Allowed user IDs (comma-separated)")
                    if allowed_users:
                        cleaned_ids = _clean_discord_user_ids(allowed_users)
                        save_env_value("DISCORD_ALLOWED_USERS", ",".join(cleaned_ids))
                        print_success("Discord allowlist configured")
            return

    print_info("Create a bot at https://discord.com/developers/applications")
    token = prompt("Discord bot token", password=True)
    if not token:
        return
    save_env_value("DISCORD_BOT_TOKEN", token)
    print_success("Discord token saved")

    print()
    print_info("🔒 Security: Restrict who can use your bot")
    print_info("   To find your Discord user ID:")
    print_info("   1. Enable Developer Mode in Discord settings")
    print_info("   2. Right-click your name → Copy ID")
    print()
    print_info("   You can also use Discord usernames (resolved on gateway start).")
    print()
    allowed_users = prompt("Allowed user IDs or usernames (comma-separated, leave empty for open access)")
    if allowed_users:
        cleaned_ids = _clean_discord_user_ids(allowed_users)
        save_env_value("DISCORD_ALLOWED_USERS", ",".join(cleaned_ids))
        print_success("Discord allowlist configured")
    else:
        print_info(
            "⚠️  No allowlist set. Discord will deny messages until you set "
            "DISCORD_ALLOWED_USERS, DISCORD_ALLOWED_ROLES, DISCORD_ALLOWED_CHANNELS, "
            "or DISCORD_ALLOW_ALL_USERS=true for open access."
        )

    print()
    print_info("📬 Home Channel: where Encre delivers cron job results,")
    print_info("   cross-platform messages, and notifications.")
    print_info("   To get a channel ID: right-click a channel → Copy Channel ID")
    print_info("   (requires Developer Mode in Discord settings)")
    print_info("   You can also set this later by typing /set-home in a Discord channel.")
    home_channel = prompt("Home channel ID (leave empty to set later with /set-home)")
    if home_channel:
        save_env_value("DISCORD_HOME_CHANNEL", home_channel)


def _apply_yaml_config(yaml_cfg: dict, discord_cfg: dict) -> dict | None:
    """Translate ``config.yaml`` ``discord:`` keys into env vars.

    Implements the ``apply_yaml_config_fn`` contract (#24836).  Translates the
    ``discord_cfg`` block that ``gateway/config.py::load_gateway_config()``
    hands over into the environment variables the adapter reads.

    The DiscordAdapter reads its runtime configuration via ``os.getenv()``
    throughout the connect / handle code paths (``DISCORD_ALLOWED_USERS``,
    ``DISCORD_REQUIRE_MENTION``, ``DISCORD_FREE_RESPONSE_CHANNELS``,
    ``DISCORD_AUTO_THREAD``, ``DISCORD_REACTIONS``,
    ``DISCORD_IGNORED_CHANNELS``, ``DISCORD_ALLOWED_CHANNELS``,
    ``DISCORD_NO_THREAD_CHANNELS``, ``DISCORD_HISTORY_BACKFILL``,
    ``DISCORD_HISTORY_BACKFILL_LIMIT``, ``DISCORD_ALLOW_MENTION_*``,
    ``DISCORD_REPLY_TO_MODE``, ``DISCORD_THREAD_REQUIRE_MENTION``,
    ``DISCORD_BOTS_REQUIRE_INLINE_MENTION``).
    Rather than rewrite ~50 call sites inside the adapter to read from
    ``PlatformConfig.extra`` instead, this hook keeps the existing
    env-driven model and merely owns the YAML→env translation here, next to
    the adapter that consumes it.

    ``PlatformConfig.extra`` is the per-adapter source of truth for liveness
    settings, which keeps multiplexed profiles isolated. The environment
    fallback remains for callers that build an adapter without config extras.
    Returns canonical WebSocket liveness settings to seed that extra.
    """
    apply_yaml_env_fields(
        discord_cfg,
        (
            ("require_mention", "DISCORD_REQUIRE_MENTION", "bool"),
            ("thread_require_mention", "DISCORD_THREAD_REQUIRE_MENTION", "bool"),
            ("bots_require_inline_mention", "DISCORD_BOTS_REQUIRE_INLINE_MENTION", "bool"),
        ),
    )
    platforms_cfg = yaml_cfg.get("platforms")
    platform_extra_cfg = {}
    if isinstance(platforms_cfg, dict):
        discord_platform_cfg = platforms_cfg.get("discord")
        if isinstance(discord_platform_cfg, dict):
            candidate_extra = discord_platform_cfg.get("extra")
            if isinstance(candidate_extra, dict):
                platform_extra_cfg = candidate_extra
    apply_yaml_env_fields(
        {**platform_extra_cfg, **discord_cfg},
        (
            ("allow_from", "DISCORD_ALLOWED_USERS", "csv"),
            ("approval_mentions", "DISCORD_APPROVAL_MENTIONS", "bool_not_none"),
        ),
    )
    apply_yaml_env_fields(
        discord_cfg,
        (
            ("free_response_channels", "DISCORD_FREE_RESPONSE_CHANNELS", "csv"),
            ("auto_thread", "DISCORD_AUTO_THREAD", "bool"),
            ("reactions", "DISCORD_REACTIONS", "bool"),
            ("ignored_channels", "DISCORD_IGNORED_CHANNELS", "csv"),
            ("allowed_channels", "DISCORD_ALLOWED_CHANNELS", "csv"),
            ("no_thread_channels", "DISCORD_NO_THREAD_CHANNELS", "csv"),
            ("history_backfill", "DISCORD_HISTORY_BACKFILL", "bool"),
            ("history_backfill_limit", "DISCORD_HISTORY_BACKFILL_LIMIT", "value"),
        ),
    )
    seeded_extra = {}
    backfill_cfg = discord_cfg.get("missed_message_backfill")
    if isinstance(backfill_cfg, dict):
        seeded_extra["missed_message_backfill"] = dict(backfill_cfg)
    allow_mentions_cfg = discord_cfg.get("allow_mentions")
    if isinstance(allow_mentions_cfg, dict):
        apply_yaml_env_fields(
            allow_mentions_cfg,
            (
                ("everyone", "DISCORD_ALLOW_MENTION_EVERYONE", "bool"),
                ("roles", "DISCORD_ALLOW_MENTION_ROLES", "bool"),
                ("users", "DISCORD_ALLOW_MENTION_USERS", "bool"),
                ("replied_user", "DISCORD_ALLOW_MENTION_REPLIED_USER", "bool"),
            ),
        )
    apply_yaml_env_fields(
        discord_cfg,
        (("reply_to_mode", "DISCORD_REPLY_TO_MODE", "rtm"),),
    )
    _websocket_extra_cfg = discord_cfg.get("extra")
    if not isinstance(_websocket_extra_cfg, dict):
        _websocket_extra_cfg = {}
    # Public config keys win over the generic ``extra`` form used by nested
    # platform configuration.
    _websocket_liveness_cfg = {
        **_websocket_extra_cfg,
        **discord_cfg,
    }
    # WebSocket health knobs: REST 200 is deliberately not used as Gateway
    # health.
    _websocket_liveness_keys = (
        ("websocket_liveness_interval_seconds", "ENCRE_DISCORD_LIVENESS_INTERVAL_SECONDS"),
        ("websocket_liveness_failure_threshold", "ENCRE_DISCORD_LIVENESS_FAILURE_THRESHOLD"),
        ("websocket_heartbeat_ack_max_age_seconds", None),
        ("websocket_max_latency_seconds", None),
    )
    for primary_key, env_key in _websocket_liveness_keys:
        value = _websocket_liveness_cfg.get(primary_key)
        if value is not None:
            seeded_extra[primary_key] = value
            if env_key:
                set_env_value_if_absent(env_key, value)
    return seeded_extra or None


def _is_connected(config) -> bool:
    """Discord is considered connected when DISCORD_BOT_TOKEN is set."""
    return bool(os.environ.get("DISCORD_BOT_TOKEN", "").strip())


def _build_adapter(config):
    """Factory wrapper that constructs DiscordAdapter from a PlatformConfig."""
    return DiscordAdapter(config)
