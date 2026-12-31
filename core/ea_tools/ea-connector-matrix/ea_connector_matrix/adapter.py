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
Matrix gateway adapter.

Connects to any Matrix homeserver (self-hosted or matrix.org) through the
``mautrix`` Python SDK. Optional end-to-end encryption (E2EE) is available when
installed with ``pip install "mautrix[encryption]"``.

Configuration is layered: a YAML ``matrix:`` block wins over the environment
variables listed below, which in turn fall back to plugin registry defaults.

Environment variables:

    MATRIX_HOMESERVER            Homeserver URL (e.g. https://matrix.example.org)
    MATRIX_ACCESS_TOKEN          Access token (preferred auth method)
    MATRIX_REFRESH_TOKEN         Refresh token used to renew an expired access token
    MATRIX_USER_ID               Full user ID (@bot:server); required for password login
    MATRIX_PASSWORD              Password (alternative to access token)
    MATRIX_E2EE_MODE             off | optional | required; default off
    MATRIX_DEVICE_ID             Stable device ID for E2EE persistence across restarts
    MATRIX_PROXY                 HTTP(S) or SOCKS proxy URL for Matrix traffic
    MATRIX_ALLOWED_USERS         Comma-separated Matrix user IDs (@user:server)
    MATRIX_ALLOWED_ROOMS         Comma-separated room IDs; when set the bot only
                                responds in these rooms (whitelist, DMs exempt)
    MATRIX_HOME_ROOM             Room ID used for cron/notification delivery
    MATRIX_REACTIONS             Set "false" to disable lifecycle reactions
                                (eyes/checkmark/cross); default true
    MATRIX_REQUIRE_MENTION       Require an @mention in rooms; default true
    MATRIX_FREE_RESPONSE_ROOMS   Comma-separated room IDs exempt from the mention
                                requirement
    MATRIX_IGNORE_USER_PATTERNS  Comma-separated regular expressions for appservice /
                                bridge ghost user IDs to ignore
    MATRIX_PROCESS_NOTICES       Set "true" to process inbound m.notice events;
                                default false
    MATRIX_ALLOW_ROOM_MENTIONS   Allow outbound @room mentions to notify whole rooms;
                                default false
    MATRIX_TOOLS_ALLOW_REDACTION Allow Matrix redaction tool execution; default false
    MATRIX_TOOLS_ALLOW_INVITES   Allow Matrix invite tool execution; default false
    MATRIX_TOOLS_ALLOW_ROOM_CREATE Allow Matrix room creation tool execution;
                                default false
    MATRIX_AUTO_THREAD           Auto-create threads for room messages; default true
    MATRIX_DM_AUTO_THREAD        Auto-create threads for DM messages; default false
    MATRIX_RECOVERY_KEY          Recovery key used to verify cross-signing after a
                                device key rotation
    MATRIX_DM_MENTION_THREADS    Create a thread when the bot is @mentioned in a DM;
                                default false
    MATRIX_ALLOW_PUBLIC_ROOMS    Allow Matrix tools to create public rooms; default false
    MATRIX_MAX_MESSAGE_LENGTH    Outbound chunk size in characters; default 16000
    MATRIX_APPROVAL_REQUIRE_SENDER Require reaction controls to come from the
                                original requester when requester metadata exists;
                                default true
    MATRIX_APPROVAL_TIMEOUT_SECONDS Timeout in seconds for reaction approval and
                                model-picker prompts; default 300
"""


from encre.pluginapi import Platform, PlatformConfig

from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

from .common import (
    DEFAULT_MAX_MESSAGE_LENGTH,
    MATRIX_MAX_MESSAGE_LENGTH_CEILING,
    MAX_MESSAGE_LENGTH,
    _CRYPTO_DB_PATH,
    _E2EE_INSTALL_HINT,
    _MATRIX_CAPABILITIES,
    _MATRIX_CHOICE_PICKER_REACTIONS,
    _MATRIX_IMAGE_FILENAME_EXTS,
    _MATRIX_MODEL_PICKER_REACTIONS,
    _OUTBOUND_MENTION_RE,
    _STARTUP_GRACE_SECONDS,
    _STORE_DIR,
    _create_matrix_session,
    _get_encre_dir,
    _looks_like_matrix_image_filename,
    _matrix_event_timestamp_seconds,
    _redact_matrix_value,
    _redact_url_for_log,
    _resolve_max_message_length,
    get_matrix_capabilities,
)
from .configuration import _MatrixConfigurationMixin
from .connection import _MatrixConnectionMixin
from .crypto import (
    _CryptoStateStore,
    _MatrixCryptoMixin,
    _get_matrix_recovery_key_output_target,
    _handle_generated_matrix_recovery_key,
    _normalize_e2ee_mode,
    _resolve_e2ee_mode,
    _write_matrix_recovery_key_output_file,
)
from .gating import _MatrixGatingMixin
from .inbound import _MatrixInboundMixin
from .interactions import (
    _MatrixApprovalPrompt,
    _MatrixChoicePickerPrompt,
    _MatrixInteractionMixin,
    _MatrixModelPickerPrompt,
)
from .media import _MatrixMediaMixin
from .outbound import _MatrixOutboundMixin
from .reactions import _MatrixReactionMixin
from .rendering import (
    _MatrixHtmlSanitizer,
    _MatrixRenderingMixin,
    _MATRIX_BANG_COMMAND_RE,
    _normalize_matrix_bang_command,
    _pre_sanitize_matrix_markdown,
    _resolve_matrix_bang_command,
    _sanitize_matrix_html,
)
from .rooms import MatrixRoomIdentity, _MatrixRoomMixin
from .setup import (
    _apply_yaml_config,
    _check_requirements,
    _is_connected,
    _standalone_send,
    check_matrix_requirements,
    interactive_setup,
)

from encre_agent.gateway.platforms.connector_common import BasePlatformConnector
from encre.pluginapi.gateway import BasePlatformAdapter

__all__ = [
    "MatrixAdapter",
    "MatrixRoomIdentity",
    "MAX_MESSAGE_LENGTH",
    "DEFAULT_MAX_MESSAGE_LENGTH",
    "MATRIX_MAX_MESSAGE_LENGTH_CEILING",
    "logger",
    "_MATRIX_BANG_COMMAND_RE",
    "_MATRIX_CAPABILITIES",
    "_MATRIX_CHOICE_PICKER_REACTIONS",
    "_MATRIX_IMAGE_FILENAME_EXTS",
    "_MATRIX_MODEL_PICKER_REACTIONS",
    "_OUTBOUND_MENTION_RE",
    "_STARTUP_GRACE_SECONDS",
    "_STORE_DIR",
    "_CRYPTO_DB_PATH",
    "_E2EE_INSTALL_HINT",
    "_CryptoStateStore",
    "_MatrixApprovalPrompt",
    "_MatrixChoicePickerPrompt",
    "_MatrixHtmlSanitizer",
    "_MatrixModelPickerPrompt",
    "_apply_yaml_config",
    "_build_adapter",
    "_check_requirements",
    "_create_matrix_session",
    "_get_encre_dir",
    "_get_matrix_recovery_key_output_target",
    "_handle_generated_matrix_recovery_key",
    "_is_connected",
    "_looks_like_matrix_image_filename",
    "_matrix_event_timestamp_seconds",
    "_normalize_e2ee_mode",
    "_normalize_matrix_bang_command",
    "_pre_sanitize_matrix_markdown",
    "_redact_matrix_value",
    "_redact_url_for_log",
    "_resolve_e2ee_mode",
    "_resolve_matrix_bang_command",
    "_resolve_max_message_length",
    "_sanitize_matrix_html",
    "_standalone_send",
    "_write_matrix_recovery_key_output_file",
    "check_matrix_requirements",
    "get_matrix_capabilities",
    "interactive_setup",
]


class MatrixAdapter(
    _MatrixConfigurationMixin,
    _MatrixConnectionMixin,
    _MatrixInboundMixin,
    _MatrixOutboundMixin,
    _MatrixMediaMixin,
    _MatrixInteractionMixin,
    _MatrixReactionMixin,
    _MatrixGatingMixin,
    _MatrixRoomMixin,
    _MatrixRenderingMixin,
    _MatrixCryptoMixin,
    BasePlatformConnector,
    BasePlatformAdapter,
):
    """Gateway adapter for Matrix, working against any homeserver."""

    supports_code_blocks = True  # Matrix renders fenced code blocks (HTML/markdown)

    splits_long_messages = True  # send() chunks via truncate_message(max_message_length)

    # Matrix clients reserve a typed "/" for client-local commands, so "!" is
    # advertised as the command prefix: _normalize_matrix_bang_command rewrites
    # "!command" into the "/command" form the gateway dispatcher handles.

    typed_command_prefix = "!"

    # Class-level defaults keep partially-constructed instances usable (tests
    # build adapters with object.__new__ and skip __init__); __init__ overrides
    # both of them from _resolve_max_message_length().

    max_message_length = DEFAULT_MAX_MESSAGE_LENGTH

    _split_threshold = DEFAULT_MAX_MESSAGE_LENGTH - 100

    @property
    def _SPLIT_THRESHOLD(self) -> int:
        """Expose the dynamic chunk threshold to BasePlatformConnector batching."""

        return self._split_threshold

    def __init__(self, config: PlatformConfig):
        """Build the Matrix adapter and resolve every runtime setting from config.

        The platform half of the Encre pipeline: ``GatewayRunner`` instantiates
        this adapter from the ``platform.matrix`` entry, inbound homeserver events
        reach :meth:`_on_room_message` through the sync loop, and whatever
        :meth:`send` returns is relayed back into the room by the gateway stream
        consumer.

        Configuration is layered on purpose -- ``config.extra`` first, then the
        ``MATRIX_*`` environment variables -- so a YAML ``matrix:`` block can
        override a machine-wide env var without either one being authoritative on
        its own. Connection fields are stored here but the ``mautrix`` client is
        not opened until :meth:`connect`, keeping construction synchronous and
        side-effect free for tests.

        Args:
            config: Platform-scoped configuration carrying credentials plus an
                ``extra`` dict of platform-specific overrides.
        """

        super().__init__(config, Platform.MATRIX)

        self._init_matrix_config(config)


def _build_adapter(config):
    """Construct a MatrixAdapter from a PlatformConfig.

    Args:
        config: Platform configuration.

    Returns:
        The new adapter instance.
    """

    return MatrixAdapter(config)
