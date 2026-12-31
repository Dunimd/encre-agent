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

__doc__ = """Shared CSS/JS selector helpers for the Encre Agent browser session.

A pure leaf shared by the browser session and its element mixin: it imports
nothing from :mod:`encre.computer.browser`, so both `browser` and
`_browser_element` can depend on it without a cycle.  Owns the CSS-selector
normalisation (`_build_css_selector`) and the JS snippet that locates an
element's bounding rect (`_build_js_find_element`).
"""


import json


def _build_css_selector(selector: str) -> str:
    """Remove pseudo-elements that CDP ``Runtime.evaluate`` can't handle."""
    return selector.replace("::before", "").replace("::after", "")


def _build_js_find_element(selector: str) -> str:
    """Generate JS to find an element's bounding rect."""
    return f"""(() => {{
    let el = document.querySelector({json.dumps(selector)});
    if (!el) return null;
    let r = el.getBoundingClientRect();
    return {{ x: r.x, y: r.y, width: r.width, height: r.height }};
}})()"""
