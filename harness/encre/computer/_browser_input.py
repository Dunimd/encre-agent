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

__doc__ = """Human-like input collaborator for the Encre Agent browser session.

A collaborator mixin: it imports nothing from :mod:`encre.computer.browser`,
so the import arrow stays one-way (``browser -> _browser_input``).  Owns the
human-like pointer/keyboard layer -- smoothstep easing, bezier mouse paths
with jitter and overshoot, scroll pacing, and the click / drag / type /
hotkey actions that drive the shared CDP connection (``self._transport``,
``self._mouse_pos``, frame-pacing constants) owned by the host session.
"""


import asyncio
import random
from typing import Any

from encre.logging_config import get_logger

logger = get_logger(__name__)


_CDP_KEYS: dict[str, str] = {
    "Enter": "Enter",
    "Tab": "Tab",
    "Escape": "Escape",
    "Backspace": "Backspace",
    "Delete": "Delete",
    "ArrowUp": "ArrowUp",
    "ArrowDown": "ArrowDown",
    "ArrowLeft": "ArrowLeft",
    "ArrowRight": "ArrowRight",
    "Home": "Home",
    "End": "End",
    "PageUp": "PageUp",
    "PageDown": "PageDown",
    "Control": "Control",
    "Alt": "Alt",
    "Shift": "Shift",
    "Meta": "Meta",
    " ": "Space",
}


def _translate_key(key: str) -> str:
    """Map a friendly key name to its CDP key identifier (identity if unknown)."""
    return _CDP_KEYS.get(key, key)


class BrowserInputMixin:
    """Mixin: human-like mouse/keyboard input over CDP.

    Reads and mutates host-owned input state through `self` (the CDP
    transport, current mouse position, frame-pacing constants); the host
    provides those attributes and the `_ensure_browser` / `_tick` helpers.
    """

    @staticmethod
    def _smoothstep(t: float) -> float:
        """S-curve easing (3t^2 - 2t^3): slow start, fast middle, soft stop."""
        return t * t * (3.0 - 2.0 * t)

    async def _human_move_to(self, x: float, y: float, button: str | None = None) -> None:
        """Move the virtual pointer to (x, y) along a human-like trajectory.

        Quadratic bezier with a random perpendicular bow (never a straight
        laser line), smoothstep velocity profile, randomized frame pacing,
        sub-pixel hand jitter and a ~20% chance of overshoot-then-correct.
        """
        x0, y0 = self._mouse_pos
        dx, dy = x - x0, y - y0
        dist = (dx * dx + dy * dy) ** 0.5
        if dist < 2:
            ev: dict[str, Any] = {"type": "mouseMoved", "x": x, "y": y}
            if button:
                ev["button"] = button
            await self._transport.send("Input.dispatchMouseEvent", ev)
            self._mouse_pos = (x, y)
            return

        steps = max(6, min(28, int(dist / 22)))
        # Control point: midpoint nudged along the perpendicular; the bow
        # scales with distance (capped) and flips side at random.
        bow = random.uniform(-0.18, 0.18) * min(dist, 600)
        ux, uy = -dy / dist, dx / dist
        cx = (x0 + x) / 2.0 + ux * bow
        cy = (y0 + y) / 2.0 + uy * bow

        overshoot = random.random() < 0.2
        tx, ty = x, y
        if overshoot:
            tx = x + dx / dist * random.uniform(2.0, 6.0)
            ty = y + dy / dist * random.uniform(2.0, 6.0)

        for i in range(1, steps + 1):
            e = self._smoothstep(i / steps)
            u = 1.0 - e
            # Hand jitter on every frame except the final one: the pointer
            # must settle exactly on the target (no 0.5px edge-hover misses).
            jx = 0.0 if i == steps else random.uniform(-0.6, 0.6)
            jy = 0.0 if i == steps else random.uniform(-0.6, 0.6)
            px = u * u * x0 + 2.0 * u * e * cx + e * e * tx + jx
            py = u * u * y0 + 2.0 * u * e * cy + e * e * ty + jy
            ev = {"type": "mouseMoved", "x": px, "y": py}
            if button:
                ev["button"] = button
            await self._transport.send("Input.dispatchMouseEvent", ev)
            await asyncio.sleep(random.uniform(*self._MOVE_FRAME_MS) / 1000.0)

        if overshoot:
            ev: dict[str, Any] = {"type": "mouseMoved", "x": x, "y": y}
            if button:
                ev["button"] = button
            await self._transport.send("Input.dispatchMouseEvent", ev)
            await asyncio.sleep(random.uniform(0.02, 0.05))

        self._mouse_pos = (float(x), float(y))

    async def _human_scroll(self, delta_x: float, delta_y: float) -> None:
        """Send a wheel gesture for the given total delta.

        Split into frames with an ease-out velocity profile — a real fling
        starts fast and bleeds off — with randomized frame deltas and pacing
        so the series never looks metronome-regular.
        """
        if abs(delta_x) < 1 and abs(delta_y) < 1:
            return
        total = abs(delta_y) + abs(delta_x)
        frames = max(2, min(14, int(total / 110) + 2))
        px, py = self._mouse_pos
        for i in range(frames):
            prev = (1.0 - i / frames) ** 1.6
            cur = (1.0 - (i + 1) / frames) ** 1.6
            frac = prev - cur
            fx = delta_x * frac + (random.uniform(-6, 6) if abs(delta_x) > 30 else 0.0)
            fy = delta_y * frac + (random.uniform(-6, 6) if abs(delta_y) > 30 else 0.0)
            await self._transport.send("Input.dispatchMouseEvent", {
                "type": "mouseWheel", "x": px, "y": py,
                "deltaX": fx, "deltaY": fy,
            })
            await asyncio.sleep(random.uniform(*self._SCROLL_FRAME_MS) / 1000.0)

    async def agent_control_request(self, request: str) -> dict[str, Any]:
        """Ask the user (via the takeover pill) for a control change.

        ``user_takeover`` requests that the USER operate the page (logins,
        CAPTCHAs, payments — anything the user must do by hand and the Agent
        must never see); ``agent_control`` requests that the user hand
        control back to the Agent. The host relay intercepts this method —
        it is not a real CDP command — surfaces the request on the pill and
        answers ``{"granted": bool, "reason": str}`` after the user responds
        (a timeout counts as denied). A request never changes control by
        itself: only the user's answer does.
        """
        await self._ensure_browser()
        try:
            result = await self._transport.send("Encre.agentControlRequest", {"request": request})
        except Exception:
            return {"granted": False, "reason": "unavailable"}
        return result if isinstance(result, dict) else {"granted": False, "reason": "unsupported"}

    async def _mouse_event(self, x: int, y: int, action: str = "click", button: str = "left", click_count: int = 1) -> None:
        """Send mouse events to the page, approaching the target with a
        human-like pointer trajectory and an aiming pause before pressing."""
        await self._human_move_to(x, y)
        # Aiming pause: a hand stops before it presses.
        await asyncio.sleep(random.uniform(0.04, 0.12))
        if action == "double":
            for _ in range(2):
                await self._transport.send("Input.dispatchMouseEvent", {
                    "type": "mousePressed",
                    "x": x, "y": y,
                    "button": button,
                    "clickCount": 2,
                })
                await self._transport.send("Input.dispatchMouseEvent", {
                    "type": "mouseReleased",
                    "x": x, "y": y,
                    "button": button,
                    "clickCount": 2,
                })
        else:
            await self._transport.send("Input.dispatchMouseEvent", {
                "type": "mousePressed",
                "x": x, "y": y,
                "button": button,
                "clickCount": click_count,
            })
            await self._transport.send("Input.dispatchMouseEvent", {
                "type": "mouseReleased",
                "x": x, "y": y,
                "button": button,
                "clickCount": click_count,
            })

    async def click_at(self, x: int, y: int) -> bool:
        """Click at coordinates (x, y)."""
        try:
            await self._ensure_browser()
            await self._mouse_event(x, y, "click")
            self._tick()
            return True
        except Exception:
            logger.debug("click_at failed", exc_info=True)
            return False

    async def double_click_at(self, x: int, y: int) -> bool:
        """Double-click at coordinates (x, y)."""
        try:
            await self._ensure_browser()
            await self._mouse_event(x, y, "double")
            self._tick()
            return True
        except Exception:
            return False

    async def right_click_at(self, x: int, y: int) -> bool:
        """Right-click at coordinates (x, y)."""
        try:
            await self._ensure_browser()
            await self._mouse_event(x, y, "click", button="right")
            self._tick()
            return True
        except Exception:
            return False

    async def move_mouse(self, x: int, y: int) -> bool:
        """Move the mouse to (x, y) along a human-like trajectory."""
        try:
            await self._ensure_browser()
            await self._human_move_to(x, y)
            self._tick()
            return True
        except Exception:
            return False

    async def hover_at(self, x: int, y: int) -> bool:
        """Hover at coordinates (alias for move_mouse)."""
        return await self.move_mouse(x, y)

    async def drag(self, x1: int, y1: int, x2: int, y2: int) -> bool:
        """Drag from (x1, y1) to (x2, y2) along a human-like trajectory."""
        try:
            await self._ensure_browser()
            await self._human_move_to(x1, y1)
            # Grip pause before the press, then drag along a curved, eased
            # path with the button held, then a small settle before release.
            await asyncio.sleep(random.uniform(0.04, 0.1))
            await self._transport.send("Input.dispatchMouseEvent", {
                "type": "mousePressed", "x": x1, "y": y1,
                "button": "left", "clickCount": 1,
            })
            await self._human_move_to(x2, y2, button="left")
            await asyncio.sleep(random.uniform(0.03, 0.08))
            await self._transport.send("Input.dispatchMouseEvent", {
                "type": "mouseReleased", "x": x2, "y": y2,
                "button": "left", "clickCount": 1,
            })
            self._tick()
            return True
        except Exception:
            return False

    async def type_at(self, x: int, y: int, text: str) -> bool:
        """Click at (x, y) then type text."""
        try:
            await self._ensure_browser()
            await self.click_at(x, y)
            # Use Input.insertText for non-ASCII text to avoid keyDown/keyUp
            # corruption with CJK characters.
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

    async def press_key(self, key: str) -> None:
        """Press a keyboard key."""
        await self._ensure_browser()
        cdp_key = _translate_key(key)
        await self._transport.send("Input.dispatchKeyEvent", {
            "type": "rawKeyDown",
            "key": cdp_key,
        })
        # For Enter, also send a char event so the page processes the submission
        if cdp_key == "Enter":
            await self._transport.send("Input.dispatchKeyEvent", {
                "type": "char",
                "text": "\r",
                "key": "Enter",
            })
        await self._transport.send("Input.dispatchKeyEvent", {
            "type": "keyUp",
            "key": cdp_key,
        })
        self._tick()

    async def hotkey(self, keys: list[str]) -> bool:
        """Press a hotkey combination (e.g. ['Control', 'c'])."""
        if not keys:
            return False
        try:
            await self._ensure_browser()
            # Press all modifier keys down
            for k in keys:
                await self._transport.send("Input.dispatchKeyEvent", {
                    "type": "rawKeyDown",
                    "key": _translate_key(k),
                    "windowsVirtualKeyCode": 0,
                })
            # Release in reverse order
            for k in reversed(keys):
                await self._transport.send("Input.dispatchKeyEvent", {
                    "type": "keyUp",
                    "key": _translate_key(k),
                })
            self._tick()
            return True
        except Exception:
            return False
