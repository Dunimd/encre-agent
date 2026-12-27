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

"""Import surface for the ``ea-connector-slack`` bundled plugin.

Re-exports the adapter and renderer at package level so consumers import a
single name, ``from ea_connector_slack import SlackAdapter``, instead of
reaching into an internal submodule.

Message flow this package participates in:
    * Inbound: slack-bolt Socket Mode dispatch -> :meth:`SlackAdapter` event
      handlers -> :class:`encre.gateway.platforms.base.MessageEvent` ->
      :class:`encre.gateway.run.GatewayRunner` (authorization, session
      resolution) -> Encre Agent Core agent.
    * Outbound: agent reply ->
      :class:`encre.gateway.stream_consumer.GatewayStreamConsumer` ->
      :meth:`~encre.gateway.platforms.base.BasePlatformAdapter.send` -> Slack
      Web API ``chat.postMessage`` carrying Block Kit blocks and an mrkdwn
      ``text`` fallback.

Re-exported submodules:
    * ``adapter`` -- thin composed :class:`SlackAdapter` plus public hooks.
    * ``common`` -- shared constants, retry helpers and text extraction.
    * ``connection`` / ``setup`` -- Socket Mode lifecycle, YAML config and
      standalone delivery.
    * ``inbound`` / ``gating`` / ``threads`` -- event dispatch, ACL gating and
      thread context.
    * ``outbound`` / ``interactions`` / ``files`` -- Web API sending,
      interactive prompts and file handling.
    * ``block_kit`` -- the markdown -> Block Kit renderer used for opt-in rich
      outbound messages (``slack.extra.rich_blocks``).

Configuration:
    Provide ``SLACK_BOT_TOKEN`` and ``SLACK_APP_TOKEN`` through the environment,
    or place both tokens under the ``slack`` platform section of
    ``config.yaml``.

Public API:
    :class:`SlackAdapter`, :func:`check_slack_requirements`,
    :func:`interactive_setup`, :func:`render_blocks`.

Reference: https://docs.slack.dev/
"""

# Adapter-facing names: the platform class, the dependency checker the
# gateway-adapter spec consumes, and the hook invoked by the ``encre setup``
# wizard.
from .adapter import (  # noqa: F401
    SlackAdapter,
    check_slack_requirements,
    interactive_setup,
)

# Rich-rendering name: a pure markdown -> Block Kit conversion that reports
# ``None`` when the payload cannot fit Slack's limits, letting callers fall back
# to plain mrkdwn.
from .block_kit import render_blocks  # noqa: F401

# Names exported for ``dir()`` and star-import consumers.
__all__ = [
    # adapter-facing names
    "SlackAdapter",
    "check_slack_requirements",
    "interactive_setup",
    # block_kit-facing name
    "render_blocks",
]
