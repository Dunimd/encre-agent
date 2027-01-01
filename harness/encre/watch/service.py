#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

__doc__ = """Process-wide watch service locator.

The content-watch engine (today a mandatory builtin, later a normal plugin)
registers itself here so the product layer can read/resume watches without
importing a specific plugin module. Missing registration degrades to ``None``.
"""

import threading
from collections.abc import Callable
from typing import Any

__all__ = ["get_watch_service", "register_watch_service"]

_SERVICE: Any = None
_LOCK = threading.Lock()


def register_watch_service(service: Any) -> Callable[[], None]:
    """Register *service* as the process-wide watch service."""
    global _SERVICE
    with _LOCK:
        _SERVICE = service

    def _undo() -> None:
        global _SERVICE
        with _LOCK:
            if _SERVICE is service:
                _SERVICE = None

    return _undo


def get_watch_service() -> Any:
    """Return the registered watch service, or ``None`` when unavailable."""
    with _LOCK:
        return _SERVICE
