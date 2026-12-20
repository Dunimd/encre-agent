"""Characterization tests for browser human-input pure helpers.

Locks the CURRENT behavior of the pure helpers in
`_browser_input.py`: `_smoothstep` (S-curve easing for pointer motion)
and `_translate_key` / `_CDP_KEYS` (friendly key name -> CDP key id).
"""
from __future__ import annotations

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
