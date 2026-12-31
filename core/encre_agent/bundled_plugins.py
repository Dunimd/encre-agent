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

__doc__ = """Resolve where the product ships its bundled plugin packages.

The harness side of plugin deployment (``encre.plugins``) scans package
directories and knows nothing about product layout.  This module supplies the
product half of that split: it computes the location of ``ea_tools/`` for the
current run mode and, via :func:`install_bundled_plugin_source`, hands that
locator to ``set_bundled_source_provider`` so package scanning can discover the
bundled plugins.

The locator distinguishes two run modes:

* frozen build — the plugins sit at ``<bundle>/ea_tools`` inside the PyInstaller
  contents directory, which ``sys._MEIPASS`` points at;
* source checkout — the plugins sit at ``<repo>/core/ea_tools``, one level above
  the ``core/encre`` package that contains this module.

A pip-installed product ships no plugin tree, so the locator returns ``None``
and discovery falls back to entry points and the install directory.
"""

import sys
from pathlib import Path


def bundled_plugin_source() -> Path | None:
    """Return the directory that holds the bundled plugin packages, if any.

    Resolution order: in a frozen build the PyInstaller temporary contents
    directory is consulted first; otherwise the path one directory above this
    module is used.

    Returns:
        The ``ea_tools`` directory when it exists on disk, otherwise ``None``
        (which tells package scanning to fall back to entry points and the
        install directory).
    """
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidate = Path(meipass) / "ea_tools"
            if candidate.is_dir():
                return candidate
        return None
    candidate = Path(__file__).resolve().parents[1] / "ea_tools"
    return candidate if candidate.is_dir() else None


def install_bundled_plugin_source() -> None:
    """Register :func:`bundled_plugin_source` as the harness locator.

    The import is local so that registering this product hook does not force
    the harness package to import product code.  Calling it more than once is
    harmless: it simply rebinds the same callable.
    """
    from encre import set_bundled_source_provider

    set_bundled_source_provider(bundled_plugin_source)
