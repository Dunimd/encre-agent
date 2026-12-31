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

"""Characterization tests for shared browser selector helpers.

Locks the CURRENT behavior of `_build_css_selector` and
`_build_js_find_element` in `_browser_selectors.py` -- the shared leaf both
the browser session and its element mixin consult.
"""

from encre.computer._browser_selectors import (
    _build_css_selector,
    _build_js_find_element,
)


def test_build_css_selector_strips_before_pseudo():
    assert _build_css_selector("a::before") == "a"


def test_build_css_selector_strips_after_pseudo():
    assert _build_css_selector("a::after") == "a"


def test_build_css_selector_keeps_plain_selector():
    assert _build_css_selector("div.container") == "div.container"
    assert _build_css_selector("#main") == "#main"


def test_build_js_find_element_uses_query_selector():
    js = _build_js_find_element("div.x")
    assert "querySelector" in js
    assert "div.x" in js


def test_build_js_find_element_returns_bounding_rect():
    js = _build_js_find_element("div.x")
    assert "getBoundingClientRect" in js


def test_build_js_find_element_is_self_invoking():
    # The snippet is an IIFE so Runtime.evaluate returns the rect directly.
    assert js_is_iife(_build_js_find_element("a"))


def js_is_iife(js: str) -> bool:
    return js.strip().startswith("(() =>") and js.strip().endswith("})()")
