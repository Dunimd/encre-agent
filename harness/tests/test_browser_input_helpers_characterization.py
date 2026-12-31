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

"""Characterization tests for browser human-input pure helpers.

Locks the CURRENT behavior of the pure helpers in
`_browser_input.py`: `_smoothstep` (S-curve easing for pointer motion)
and `_translate_key` / `_CDP_KEYS` (friendly key name -> CDP key id).
"""

from encre.computer._browser_input import (
    _CDP_KEYS,
    BrowserInputMixin,
    _translate_key,
)


def test_smoothstep_endpoints():
    assert BrowserInputMixin._smoothstep(0.0) == 0.0
    assert BrowserInputMixin._smoothstep(1.0) == 1.0


def test_smoothstep_midpoint_is_half():
    assert BrowserInputMixin._smoothstep(0.5) == 0.5


def test_smoothstep_is_monotonic_s_curve():
    prev = -1.0
    for i in range(11):
        v = BrowserInputMixin._smoothstep(i / 10)
        assert v >= prev, "smoothstep must be non-decreasing"
        prev = v


def test_translate_key_maps_known_key():
    assert _translate_key("Enter") == "Enter"
    assert _translate_key("Tab") == "Tab"
    assert _translate_key("Escape") == "Escape"


def test_translate_key_unknown_falls_back_to_identity():
    assert _translate_key("Nope") == "Nope"
    assert _translate_key("F13") == "F13"


def test_cdp_keys_covers_common_keys():
    for key in ("Enter", "Tab", "Escape", "Backspace"):
        assert key in _CDP_KEYS
