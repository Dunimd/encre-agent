#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

"""Filesystem facade for plugins: the only sanctioned way to touch disk.

A plugin must not call ``open``/``os.replace`` itself.  The seam behind this
facade enforces the writable mounts, rejects symlink/hardlink/device-path
escapes, and performs the one atomic write the project has.  The plugin
therefore gets the file operation without getting the capability.
"""

from __future__ import annotations

from encre.pluginapi._resolver import delegate_dir, resolve_from_sources

_SOURCES: tuple[str, ...] = ("encre.capabilities.fs",)

_cache: dict = {}


def __getattr__(name: str):
    return resolve_from_sources(name, _SOURCES, _cache)


def __dir__() -> list[str]:
    return delegate_dir(_SOURCES, _cache)
