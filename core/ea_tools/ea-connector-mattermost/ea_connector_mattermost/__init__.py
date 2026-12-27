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
Mattermost platform package for Encre Agent's IM gateway layer.

This package is the surface of the ``ea-connector-mattermost`` connector
plugin. Its single adapter module, :mod:`ea_connector_mattermost.adapter`,
implements :class:`encre.pluginapi.gateway.BasePlatformAdapter` against the
Mattermost REST API v4 and WebSocket API (``/api/v4/websocket``). Inbound
events arrive over the authenticated WebSocket ``posted`` stream, are
deduplicated and gated by user/channel allowlists and mention rules, and are
converted into :class:`~encre.pluginapi.gateway.MessageEvent` objects with
attachments cached locally. Outbound traffic is posted through
``POST /api/v4/posts`` (with ``POST /api/v4/files`` uploads for media), and
message edits use ``PUT /api/v4/posts/{post_id}/patch``. The adapter relies on
``aiohttp``, declared as a runtime dependency and imported at module load.

Registration is declarative: ``ea_connector_mattermost.plugin`` bridges a
``GatewayAdapterSpec`` into the platform registry at plugin activation, which
makes the ``mattermost`` platform discoverable to the gateway runner and to
the cron / send-message standalone-send paths.

Credentials are read from ``MATTERMOST_URL`` and ``MATTERMOST_TOKEN`` (plus
``MATTERMOST_ALLOWED_USERS``, ``MATTERMOST_ALLOW_ALL_USERS``,
``MATTERMOST_HOME_CHANNEL``, ``MATTERMOST_REPLY_MODE``,
``MATTERMOST_REQUIRE_MENTION``, ``MATTERMOST_FREE_RESPONSE_CHANNELS`` and
``MATTERMOST_ALLOWED_CHANNELS``) or from ``config.yaml`` under the
``mattermost`` platform section, where ``config.extra`` takes precedence.
Channel membership is enforced with the ``allowed_channels`` list, and replies
are threaded when ``MATTERMOST_REPLY_MODE=thread`` and a thread root is known.

Public API (re-exported for the platform registry):
    - :class:`MattermostAdapter` -- the adapter class registered for platform
      ``mattermost``.
    - :func:`check_mattermost_requirements` -- dependency probe (aiohttp is
      imported at module load).
    - :func:`validate_mattermost_config` -- config-shape probe.
    - ``_build_adapter`` -- registry factory constructing
      :class:`MattermostAdapter`.
"""

from .adapter import (
    MattermostAdapter,
    _build_adapter,
    check_mattermost_requirements,
    validate_mattermost_config,
)

__all__ = [
    "MattermostAdapter",
    "_build_adapter",
    "check_mattermost_requirements",
    "validate_mattermost_config",
]
