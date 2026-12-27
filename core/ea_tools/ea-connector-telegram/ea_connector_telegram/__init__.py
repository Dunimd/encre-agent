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
Telegram platform adapter package for Encre's gateway layer.

This package implements the complete Telegram Bot API adapter used by
:class:`encre.gateway.run.GatewayRunner` to bridge Encre's agent core to
Telegram DMs, groups, supergroups, channels, and forum topics.  The adapter
satisfies the :class:`encre.gateway.platforms.base.BasePlatformAdapter`
interface, translating between Telegram's wire protocol and Encre's shared
:class:`~encre.gateway.platforms.base.MessageEvent` and
:class:`~encre.gateway.platforms.base.SendResult` model.

Public API (re-exported for the platform registry):
    - :func:`check_telegram_requirements` -- reports that the declared
      ``python-telegram-bot`` dependency is loaded at module import time.
    - ``_build_adapter`` -- factory wrapper that constructs
      :class:`TelegramAdapter` and applies post-construction notification mode
      resolution from ``config.yaml`` display settings and env vars.

Implementation modules:
    - ``adapter.py`` -- thin composed :class:`TelegramAdapter` class plus
      re-exported helpers.
    - ``core.py`` / ``auth_gating.py`` -- connection lifecycle, polling setup,
      authorization and group/DM gating.
    - ``polling.py`` -- long-poll loop, recovery and progress verification.
    - ``inbound.py`` -- update handlers for messages, commands, media and
      callbacks.
    - ``messaging.py`` / ``rich_messages.py`` -- Bot API text delivery,
      MarkdownV2 formatting, chunking and Bot API 10.1 rich-message rendering.
    - ``keyboards_callbacks.py`` -- inline keyboards, approval prompts and
      callback query handling.
    - ``media.py`` -- media upload/download.
    - ``dm_topics.py`` -- private DM topic routing.
    - ``common.py`` -- shared constants, redaction and formatting helpers.
    - ``telegram_ids.py`` -- chat-id parsing helpers that distinguish numeric
      bot IDs (private DMs, channels, supergroups) from ``@username`` forms and
      provide stable string keys for persisted state dictionaries.
    - ``telegram_network.py`` -- proxy and DNS-over-HTTPS fallback transport for
      restricted-network environments where ``api.telegram.org`` DNS may be
      blocked, poisoned, or routed to an unreachable IP.

Data flow: incoming Telegram updates arrive via long-polling (or webhook in
cloud deployments), are mapped to :class:`MessageEvent` instances by the
adapter's ``_handle_*`` callbacks, dispatched through
:func:`encre.gateway.platforms.base.BasePlatformAdapter.handle_message` into the
gateway runner, and agent output is relayed back through
:func:`TelegramAdapter.send` or :func:`TelegramAdapter.edit_message` to the
originating chat.  Outbound :class:`~encre.gateway.platforms.base.SendResult`
values are consumed by
:class:`encre.gateway.stream_consumer.GatewayStreamConsumer`.
"""

from .adapter import check_telegram_requirements, _build_adapter

__all__ = ["check_telegram_requirements", "_build_adapter"]
