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

"""Package surface of the ea-connector-weixin plugin.

Attribution: inspired by the Hermes Agent project
(https://github.com/NousResearch/hermes-agent.git).

This `__init__` re-exports the adapter's public symbols one level up so that
callers can write ``from ea_connector_weixin import WeixinAdapter`` without
naming the ``weixin`` sub-module.

Ownership and data flow:

* `WeixinAdapter` implements `BasePlatformAdapter` and is constructed, started
  and torn down by `GatewayRunner`.
* Inbound path: iLink ``ilink/bot/getupdates`` long poll -> adapter event
  handler -> `MessageEvent` -> `GatewayRunner` (authorization, session
  resolution) -> Encre Agent Core agent.
* Outbound path: agent reply -> `GatewayStreamConsumer` -> the adapter's
  `BasePlatformAdapter.send` -> ``ilink/bot/sendmessage``, with media going
  through ``ilink/bot/getuploadurl`` plus an AES-128-ECB encrypted POST to the
  WeChat CDN.

Re-exported sub-module:

* ``weixin`` -- the adapter itself: iLink long-poll transport, message mapping
  and deduplication, context-token persistence, typing tickets, media
  encryption/transfer, and the QR-code pairing flow.

Configuration: set ``WEIXIN_ACCOUNT_ID`` and ``WEIXIN_TOKEN`` in the
environment, or fill in the ``weixin`` platform section of ``config.yaml``.
Personal-account credentials are persisted under the data directory resolved
by `get_data_dir`.

Public API:
    `WeixinAdapter`, `ContextTokenStore`, `TypingTicketCache`,
    `check_weixin_requirements`, `save_weixin_account`, `load_weixin_account`,
    `atomic_json_write`, `_check_requirements`.

Reference: https://www.wechatbot.dev/zh/protocol
"""

# Adapter surface: the platform class, its supporting stores, the dependency
# checkers, and the account persistence helpers.
from .weixin import (
    ContextTokenStore,
    TypingTicketCache,
    WeixinAdapter,
    _check_requirements,
    atomic_json_write,
    check_weixin_requirements,
    load_weixin_account,
    save_weixin_account,
)

# Explicit public surface for ``dir()`` and star-import consumers.
__all__ = [
    "ContextTokenStore",
    "TypingTicketCache",
    "WeixinAdapter",
    "_check_requirements",
    "atomic_json_write",
    "check_weixin_requirements",
    "load_weixin_account",
    "save_weixin_account",
]
