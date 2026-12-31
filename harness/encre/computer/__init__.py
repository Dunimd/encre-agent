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

__doc__ = """Browser automation primitives for Encre Agent.

This package owns the Chrome DevTools Protocol browser surface used by the
``browser`` tool plugin: the session handle, its tab/input/element mixins
(:mod:`._browser_*`), the CDP transport, plus two collaborators that browser
automation shares with other callers — :mod:`ocr` (used by the multimodal
backend) and :mod:`engine_bridge` (the requester bridge wired in
``encre.agent``).

Desktop UI control is **not** here. It lives in the ``ea-tool-computer-use``
plugin, which drives the OS accessibility tree through a vendored
``agent-desktop`` binary. The former in-process desktop stack
(``computer_use`` / ``desktop`` / ``vlm`` and its helpers) was removed once
that plugin stopped using it.

The package re-exports the browser session primitives so callers can import
them from ``encre.computer`` directly.
"""


from encre.computer.browser import BrowserState, BrowserViewport, EncreBrowserSession

__all__ = [
    "BrowserState",
    "BrowserViewport",
    "EncreBrowserSession",
]
