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

"""Device context facade for plugins.

Lazy delegation over the device context providers so hardware-aware
plugins stop importing ``encre.device.*`` directly.
"""

from __future__ import annotations

from encre.pluginapi._resolver import delegate_dir, resolve_from_sources

_SOURCES: tuple[str, ...] = (
    "encre.device.context.base",
    "encre.device.permissions",
    "encre.device.context.providers.hardware",
    "encre.device.context.providers.gpu",
    "encre.device.context.providers.platform_",
    "encre.device.context.providers.battery",
    "encre.device.context.providers.location",
    "encre.device.context.providers.network",
    "encre.device.context.providers.sensors",
    "encre.device.context.providers.display",
)

_cache: dict = {}


def __getattr__(name: str):
    return resolve_from_sources(name, _SOURCES, _cache)


def __dir__() -> list[str]:
    return delegate_dir(_SOURCES, _cache)
