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

"""Package surface of the ea-connector-whatsapp connector plugin.

This module is the public face of the WhatsApp connector plugin. It re-exports
the adapter submodules' public symbols so callers can write
``from ea_connector_whatsapp import WhatsAppAdapter`` without naming a
sub-module.

The adapter talks to the official WhatsApp Cloud API (Meta Graph API webhook
intake + outbound messages/media) and implements
``encre.gateway.platforms.base.BasePlatformAdapter``. It is wired into the
gateway runner through the ``GatewayAdapterSpec`` declared in
``ea_connector_whatsapp.plugin``, which the plugin system bridges into the
platform registry at activation time.

Sub-modules:

* ``whatsapp`` -- the adapter: webhook server lifecycle, Cloud API delivery,
  media download/upload, and inbound message normalisation.
* ``whatsapp_common`` -- WhatsApp-specific formatting, phone-number alias
  matching, and reply chunk budgeting.

Configuration: provide ``WHATSAPP_PHONE_NUMBER_ID``,
``WHATSAPP_ACCESS_TOKEN``, ``WHATSAPP_VERIFY_TOKEN``, ``WHATSAPP_APP_SECRET``
(also accepted as connector fields ``phone_number_id``, ``access_token``,
``verify_token``, ``app_secret``; optional
``WHATSAPP_API_VERSION`` default ``v27.0``, ``WHATSAPP_WEBHOOK_HOST`` /
``WHATSAPP_WEBHOOK_PORT``). Optional policy env vars:
``WHATSAPP_DM_POLICY``, ``WHATSAPP_ALLOWED_USERS``,
``WHATSAPP_ALLOW_ALL_USERS``, ``WHATSAPP_REPLY_PREFIX``.
"""

from .whatsapp import (
    WhatsAppAdapter,
    check_whatsapp_requirements,
    validate_config,
)
from .whatsapp_common import WhatsAppBehaviorMixin

# Explicit public surface for ``dir()`` and star-import consumers.
__all__ = [
    "WhatsAppAdapter",
    "WhatsAppBehaviorMixin",
    "check_whatsapp_requirements",
    "validate_config",
]
