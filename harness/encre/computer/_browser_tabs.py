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

__doc__ = """Tab-management collaborator for the Encre Agent browser session.

A collaborator mixin: it imports nothing from :mod:`encre.computer.browser`,
so the import arrow stays one-way (``browser -> _browser_tabs``).  Unlike the
pure-leaf desktop mixins, these methods drive shared CDP connection state
(``self._transport`` / ``self._page`` / ``self._page_targets`` ...), which the
host session owns and provides via `self`.  Owns target refresh, tab listing,
switching, creation and closing.
"""


from typing import Any

from encre.computer.cdp import CDPTransport, _get_page_websocket_url
from encre.logging_config import get_logger

logger = get_logger(__name__)


class BrowserTabMixin:
    """Mixin: CDP target/tab lifecycle for a browser session.

    Reads and mutates host-owned connection state through `self` (the CDP
    transport, page targets, current-target index); the host session
    provides those attributes and the `_apply_viewport` / `_tick` /
    `_ensure_browser` helpers these methods call.
    """

    # ------------------------------------------------------------------
    # Tab management
    # ------------------------------------------------------------------

    async def _refresh_targets(self) -> list[dict[str, Any]]:
        """Re-fetch the target list from the browser."""
        try:
            # We need browser-level WS for target management.
            # Connect a temporary transport to the browser endpoint.
            browser_ws = f"ws://localhost:{self._port}/devtools/browser"
            temp = CDPTransport()
            await temp.connect(browser_ws)
            result = await temp.send("Target.getTargets")
            await temp.disconnect()
            targets = result.get("targetInfos", [])
            pages = [t for t in targets if t.get("type") == "page"]
            self._page_targets = pages
            return pages
        except Exception:
            logger.debug("_refresh_targets failed", exc_info=True)
            return self._page_targets

    async def _switch_to_target(self, target_id: str) -> None:
        """Disconnect from current page and connect to a new one."""
        if self._transport:
            await self._transport.disconnect()

        page_ws = await _get_page_websocket_url(self._port, target_id)
        self._transport = CDPTransport()
        await self._transport.connect(page_ws)
        self._page_ws_url = page_ws
        await self._apply_viewport()

    async def list_tabs(self) -> list[dict[str, Any]]:
        """List all open tabs with metadata."""
        await self._ensure_browser()
        await self._refresh_targets()
        result = []
        for i, t in enumerate(self._page_targets):
            tid = t.get("id", "")
            url = t.get("url", "")
            title = t.get("title", "")
            result.append({
                "index": i,
                "url": url,
                "title": title,
                "active": i == self._current_target_index,
                "targetId": tid,
            })
        return result

    async def switch_tab(self, index: int) -> bool:
        """Switch to the tab at *index*."""
        try:
            await self._ensure_browser()
            await self._refresh_targets()
            if index < 0 or index >= len(self._page_targets):
                return False
            tid = self._page_targets[index]["id"]
            await self._switch_to_target(tid)
            self._current_target_index = index
            self._tick()
            return True
        except Exception:
            logger.debug("switch_tab failed", exc_info=True)
            return False

    async def new_tab(self, url: str | None = None) -> dict[str, Any]:
        """Open a new tab, optionally navigating to *url*."""
        await self._ensure_browser()
        browser_ws = f"ws://localhost:{self._port}/devtools/browser"
        temp = CDPTransport()
        await temp.connect(browser_ws)
        result = await temp.send("Target.createTarget", {
            "url": url or "about:blank",
        })
        await temp.disconnect()
        new_target = result
        await self._refresh_targets()

        # Find the index of the new target
        new_id = new_target.get("targetId")
        for i, t in enumerate(self._page_targets):
            if t.get("id") == new_id:
                self._current_target_index = i
                break

        # Switch to the new tab
        if new_id:
            await self._switch_to_target(new_id)

        self._tick()
        return {"index": self._current_target_index, "url": url or "", "title": ""}

    async def close_tab(self, index: int | None = None) -> bool:
        """Close the tab at *index* (default: current tab)."""
        try:
            await self._ensure_browser()
            if index is None:
                index = self._current_target_index
            await self._refresh_targets()
            if index < 0 or index >= len(self._page_targets):
                return False
            tid = self._page_targets[index]["id"]

            browser_ws = f"ws://localhost:{self._port}/devtools/browser"
            temp = CDPTransport()
            await temp.connect(browser_ws)
            await temp.send("Target.closeTarget", {"targetId": tid})
            await temp.disconnect()

            # Re-anchor to first remaining tab
            await self._refresh_targets()
            if self._page_targets:
                await self._switch_to_target(self._page_targets[0]["id"])
                self._current_target_index = 0
            else:
                self._current_target_index = -1
            self._tick()
            return True
        except Exception:
            logger.debug("close_tab failed", exc_info=True)
            return False

    # ------------------------------------------------------------------
    # Navigation
