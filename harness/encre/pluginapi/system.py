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

"""System facade for plugins.

Lazy delegation over the config / loop / session / scheduler / contract
/ skills / LSP / logging / computer / storage / installer internals so
plugins stop importing those modules directly.  Attribute resolution is
lazy: nothing is imported until a plugin actually requests a symbol.
"""

from __future__ import annotations

from encre.pluginapi._resolver import (
    delegate_dir,
    registered_dir,
    resolve_from_sources,
    resolve_registered,
)

_KEY = "system"
_HARNESS_SOURCES: tuple[str, ...] = (
    "encre.config",
    "encre.time_format",
    "encre.loop",
    "encre.session",
    "encre.scheduler",
    "encre.contract",
    "encre.contracts.delegation",
    "encre.execution",
    "encre.skills.types",
    "encre.capabilities.search.lsp.manager",
    "encre.logging_config",
    "encre.computer.browser",
    "encre.computer.ocr",
    "encre.device.context.providers.display",
    "encre.safety",
)

_cache: dict = {}


def __getattr__(name: str):
    try:
        return resolve_from_sources(name, _HARNESS_SOURCES, _cache)
    except AttributeError:
        return resolve_registered(_KEY, name, _cache)


def __dir__() -> list[str]:
    return sorted(set(delegate_dir(_HARNESS_SOURCES, _cache)) | set(registered_dir(_KEY, _cache)))
