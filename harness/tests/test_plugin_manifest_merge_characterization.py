# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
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

from __future__ import annotations

"""Characterization tests for plugin manifest merging.

Locks the CURRENT behavior of `PluginDiscovery._merge_manifest` -- the
JSON-manifest-overrides-code-manifest precedence for hybrid plugins.
"""

from encre.plugins.discovery import PluginDiscovery
from encre.plugins.registry import PluginManifest


def _m(**kw) -> PluginManifest:
    kw.setdefault("name", "n")
    kw.setdefault("version", "1.0")
    return PluginManifest(**kw)


def test_merge_fills_empty_description():
    target, override = _m(), _m(description="D")
    PluginDiscovery._merge_manifest(target, override)
    assert target.description == "D"


def test_merge_keeps_nonempty_description():
    target, override = _m(description="Original"), _m(description="D")
    PluginDiscovery._merge_manifest(target, override)
    assert target.description == "Original"


def test_merge_fills_author_icon_homepage():
    target = _m()
    override = _m(author="A", icon="I", homepage="H")
    PluginDiscovery._merge_manifest(target, override)
    assert target.author == "A"
    assert target.icon == "I"
    assert target.homepage == "H"


def test_merge_keeps_existing_author():
    target, override = _m(author="Mine"), _m(author="Theirs")
    PluginDiscovery._merge_manifest(target, override)
    assert target.author == "Mine"


def test_merge_does_not_touch_name():
    target, override = _m(name="keep"), _m(name="other")
    PluginDiscovery._merge_manifest(target, override)
    assert target.name == "keep"
