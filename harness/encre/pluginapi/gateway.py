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

"""Gateway facade for connector plugins.

Lazy delegation over the gateway platform helper modules (platform
base helpers, dedup/thread trackers, scoped locks, session keys,
pairing stores, slash access, channel directory, HTTP client limits,
platform registry).  Connector adapters must import these helpers
through this facade instead of reaching into ``encre.gateway.*``.
"""

from __future__ import annotations

from encre.pluginapi._resolver import (
    registered_dir,
    resolve_registered,
)

_KEY = "gateway"
_cache: dict = {}


def __getattr__(name: str):
    return resolve_registered(_KEY, name, _cache)


def __dir__() -> list[str]:
    return registered_dir(_KEY, _cache)
