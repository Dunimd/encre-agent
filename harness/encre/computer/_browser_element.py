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

__doc__ = """Selector-based element actions for the Encre Agent browser session.

A collaborator mixin: it imports nothing from :mod:`encre.computer.browser`,
so the import arrow stays one-way (``browser -> _browser_element``).  Owns
the high-level, selector-driven actions -- locating an element's bounding
rect, clicking / typing / hovering by CSS selector, filling forms, selecting
options, waiting for selectors and scrolling.  These delegate raw pointer and
keyboard motion to :class:`BrowserInputMixin` (resolved via `self`), and drive
the shared CDP transport / browser state owned by the host session.
"""


import asyncio
import json
import time

from encre.computer._browser_selectors import _build_css_selector, _build_js_find_element
from encre.logging_config import get_logger

logger = get_logger(__name__)


class BrowserElementMixin:
    """Mixin: selector-based element actions over CDP.

    Delegates raw pointer/keyboard motion to `BrowserInputMixin` (`self.click_at`
    / `self.move_mouse`, resolved via the MRO) and drives the host-owned CDP
    transport and browser state (`self._transport` / `self._ensure_browser` /
    `self._tick`).
    """

    # ------------------------------------------------------------------
    # Selector-based actions
    # ------------------------------------------------------------------

    async def _find_element_rect(self, selector: str) -> dict | None:
        """Get bounding rect of the first element matching *selector*."""
        js = _build_js_find_element(_build_css_selector(selector))
        result = await self._transport.send("Runtime.evaluate", {
            "expression": js,
            "returnByValue": True,
        })
        val = result.get("result", {}).get("value")
        if val and isinstance(val, dict) and val.get("x") is not None:
            return val
        return None

    async def click(self, selector: str) -> bool:
        """Click the first element matching CSS *selector*."""
        try:
            await self._ensure_browser()
            rect = await self._find_element_rect(selector)
            if rect is None:
                return False
            cx = rect["x"] + rect["width"] / 2
            cy = rect["y"] + rect["height"] / 2
            return await self.click_at(int(cx), int(cy))
        except Exception:
            return False

    async def type_text(self, selector: str, text: str) -> bool:
        """Type text into the element matched by *selector*."""
        try:
            await self._ensure_browser()
            rect = await self._find_element_rect(selector)
            if rect is None:
                return False
            cx = int(rect["x"] + rect["width"] / 2)
            cy = int(rect["y"] + rect["height"] / 2)
            await self.click_at(cx, cy)
            # Clear existing content via Ctrl+A + Delete
            await self._transport.send("Input.dispatchKeyEvent", {
                "type": "rawKeyDown", "key": "Control",
            })
            await self._transport.send("Input.dispatchKeyEvent", {
                "type": "rawKeyDown", "key": "a",
            })
            await self._transport.send("Input.dispatchKeyEvent", {
                "type": "keyUp", "key": "a",
            })
            await self._transport.send("Input.dispatchKeyEvent", {
                "type": "keyUp", "key": "Control",
            })
            await self._transport.send("Input.dispatchKeyEvent", {
                "type": "rawKeyDown", "key": "Delete",
            })
            await self._transport.send("Input.dispatchKeyEvent", {
                "type": "keyUp", "key": "Delete",
            })
            # Use Input.insertText for non-ASCII text (CJK, etc.) to avoid
            # keyDown/keyUp corruption; for pure ASCII use per-char events
            # so the page sees realistic keyboard typing.
            if text.isascii():
                for ch in text:
                    await self._transport.send("Input.dispatchKeyEvent", {
                        "type": "keyDown", "key": ch,
                    })
                    await self._transport.send("Input.dispatchKeyEvent", {
                        "type": "char", "text": ch,
                    })
                    await self._transport.send("Input.dispatchKeyEvent", {
                        "type": "keyUp", "key": ch,
                    })
            else:
                await self._transport.send("Input.insertText", {
                    "text": text,
                })
            self._tick()
            return True
        except Exception:
            return False

    async def hover(self, selector: str) -> bool:
        """Hover over the first element matching *selector*."""
        try:
            await self._ensure_browser()
            rect = await self._find_element_rect(selector)
            if rect is None:
                return False
            cx = int(rect["x"] + rect["width"] / 2)
            cy = int(rect["y"] + rect["height"] / 2)
            return await self.move_mouse(cx, cy)
        except Exception:
            return False

    async def fill_form(self, fields: dict[str, str]) -> bool:
        """Fill multiple form fields (selector -> value)."""
        try:
            await self._ensure_browser()
            for sel, val in fields.items():
                await self.type_text(sel, val)
            return True
        except Exception:
            return False

    async def select_option(self, selector: str, value: str | list[str], by: str = "value") -> bool:
        """Select an option in a <select> element.

        *by* can be ``"value"``, ``"label"``, or ``"index"``.
        """
        try:
            await self._ensure_browser()
            values = [value] if isinstance(value, str) else value
            if by == "index":
                js = f"""(s => {{
                    let idx = {json.dumps(values)};
                    idx.forEach(i => {{ if (s.options[i]) s.options[i].selected = true; }});
                    s.dispatchEvent(new Event('change', {{ bubbles: true }}));
                }}(document.querySelector({json.dumps(_build_css_selector(selector))})))"""
            elif by == "label":
                js = f"""(s => {{
                    let labels = {json.dumps(values)};
                    [...s.options].forEach(o => {{
                        if (labels.includes(o.label)) o.selected = true;
                    }});
                    s.dispatchEvent(new Event('change', {{ bubbles: true }}));
                }}(document.querySelector({json.dumps(_build_css_selector(selector))})))"""
            else:
                js = f"""(s => {{
                    let vals = {json.dumps(values)};
                    [...s.options].forEach(o => {{
                        if (vals.includes(o.value)) o.selected = true;
                    }});
                    s.dispatchEvent(new Event('change', {{ bubbles: true }}));
                }}(document.querySelector({json.dumps(_build_css_selector(selector))})))"""

            await self._transport.send("Runtime.evaluate", {
                "expression": js,
            })
            self._tick()
            return True
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Wait / scroll
    # ------------------------------------------------------------------

    async def wait_for_selector(self, selector: str, timeout: int | None = None) -> bool:
        """Wait for *selector* to appear in the DOM."""
        timeout = timeout or self.timeout
        deadline = time.time() + timeout / 1000
        while time.time() < deadline:
            try:
                rect = await self._find_element_rect(selector)
                if rect is not None:
                    return True
            except Exception:
                logger.debug("exception suppressed", exc_info=True)
            await asyncio.sleep(0.2)
        return False

    async def scroll_to(self, x: int = 0, y: int = 0) -> None:
        """Scroll the page to absolute position (x, y) with a human-like
        wheel gesture.

        A real user cannot ``window.scrollTo`` — wheel events must fire in a
        fast-start/slow-stop series. If the gesture undershoots (wheel deltas
        can be clamped at the document edge), one programmatic correction
        finishes the remaining gap so the functional contract holds.
        """
        await self._ensure_browser()
        vp = await self.get_viewport()
        cur_x = float(getattr(vp, "scroll_x", 0) or 0)
        cur_y = float(getattr(vp, "scroll_y", 0) or 0)
        dx = float(x) - cur_x
        dy = float(y) - cur_y
        if abs(dx) >= 1 or abs(dy) >= 1:
            await self._human_scroll(dx, dy)
            try:
                vp2 = await self.get_viewport()
                gap_x = float(x) - float(getattr(vp2, "scroll_x", 0) or 0)
                gap_y = float(y) - float(getattr(vp2, "scroll_y", 0) or 0)
                if abs(gap_x) > 1 or abs(gap_y) > 1:
                    await self._transport.send("Runtime.evaluate", {
                        "expression": f"window.scrollTo({x}, {y})",
                    })
            except Exception:
                logger.debug("exception suppressed", exc_info=True)
        self._tick()
