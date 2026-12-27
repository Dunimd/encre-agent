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

"""Google Chat connector plugin package: flat re-export surface.

Package surface of the `ea-connector-google_chat` connector plugin. It
promotes the public symbols of the Google Chat adapter to a single import
level, so callers can write
`from ea_connector_google_chat import GoogleChatAdapter` without naming a
sub-module.

The package owns one adapter: Google Chat (Chat API v1), implemented by
`GoogleChatAdapter`, plus the per-user OAuth helper `.oauth` that backs
native attachment delivery (Google Chat's `media.upload` endpoint rejects
service-account authentication outright, so files are uploaded as the
requesting user).

Ownership and data flow:

* `GoogleChatAdapter` implements
  `BasePlatformAdapter` and is instantiated, started, and torn down by
  `GatewayRunner`.
* Inbound path: Cloud Pub/Sub stream (or an HTTP callback carrying a
  verified Google ID token) -> `_on_pubsub_message` /
  `dispatch_http_event` -> dedup -> asyncio loop -> `MessageEvent` ->
  `GatewayRunner` -> Encre Agent Core agent.
* Outbound path: agent reply -> `GatewayStreamConsumer` -> adapter
  `send()` / `edit_message()` / `send_card()` / media variants ->
  Google Chat REST calls executed through `asyncio.to_thread`.

Importing `.adapter` eagerly resolves the dynamic
`Platform("google_chat")` pseudo-member, so `Platform.GOOGLE_CHAT`
works before any adapter instance exists.

Sub-modules re-exported here:

* `adapter` -- thin composition of the responsibility mixins
  (`auth`, `connection`, `inbound`, `commands`, `outbound`, `cards`,
  `media`) that implement Pub/Sub + HTTP-callback ingest, retry with
  bounded backoff, typing-marker lifecycle, cardsV2 rendering, attachment
  download/upload, and the SDK-free standalone send hook.
* `oauth` -- intentionally NOT re-exported: it is consumed directly as
  `from .oauth import ...` inside the adapter mixin modules, and its
  `main()` CLI entrypoint is reachable through the module path.

Configuration: set `GOOGLE_CHAT_*` environment variables or place the
service-account JSON under the `google_chat` platform section of
`config.yaml`.

Public API:
    `GoogleChatAdapter`, `check_google_chat_requirements`,
    `card_spec_to_cards_v2`.

Reference: https://developers.google.com/chat
"""

# Adapter surface: the platform class, the optional-dependency probe, and
# the card-spec converter consumed by the plugin gateway-adapter spec.
from .adapter import (
    GoogleChatAdapter,
    card_spec_to_cards_v2,
    check_google_chat_requirements,
)

# Explicit public surface for ``dir()`` and star-import consumers.
__all__ = [
    "GoogleChatAdapter",
    "card_spec_to_cards_v2",
    "check_google_chat_requirements",
]
