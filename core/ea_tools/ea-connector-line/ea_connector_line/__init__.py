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

"""Package entry point for the ea-connector-line LINE connector plugin.

The package purpose is to make the LINE platform discoverable and usable by
the gateway. The platform registry finds this package through the plugin
declaration in `ea_connector_line.plugin`; the actual transport logic lives in
`ea_connector_line.adapter`, which subclasses
`encre.pluginapi.gateway.BasePlatformAdapter` to speak the LINE Messaging API.

Flow for an inbound message: LINE POSTs a signed webhook delivery to the
aiohttp endpoint; `adapter` checks the `X-Line-Signature` HMAC-SHA256 digest,
normalizes each event into an `encre.pluginapi.gateway.MessageEvent`, and
forwards it to the gateway runner for session resolution and authorization.
The agent's reply is then returned via the Reply or Push endpoint, chosen based
on whether a single-use reply token is still available.

Configuration is layered: environment variables
(`LINE_CHANNEL_ACCESS_TOKEN`, `LINE_CHANNEL_SECRET`) take precedence over the
`config.yaml` `platforms.line.extra` mapping. The connector exposes the hook
surface the gateway core probes (`check_requirements`, `validate_config`,
`is_connected`, `_env_enablement`, `_standalone_send`, `_build_adapter`,
`interactive_setup`).

Public API re-exported for the platform registry:
    - `LineAdapter` -- adapter class registered for platform `line`.
    - `check_requirements` -- credential probe checking the LINE env vars.
    - `validate_config` -- config-shape probe.
    - `_build_adapter` -- registry factory constructing `LineAdapter`.
"""

from .adapter import (
    LineAdapter,
    _build_adapter,
    check_requirements,
    validate_config,
)

__all__ = [
    "LineAdapter",
    "_build_adapter",
    "check_requirements",
    "validate_config",
]
