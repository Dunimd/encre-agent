#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

"""Host seam: the only place the project asks the machine who it is.

A container sees the host through a narrow set of interfaces; everything
else is invisible.  The same rule applies here: three primitives that used
to be re-implemented per module (``socket.gethostname``, ``socket.getfqdn``
and a raw ``ctypes`` call for the ANSI code page) live here once.

* :func:`hostname` / :func:`fqdn` -- the machine identity used by device
  context, telemetry and gateway status.  No module calls ``socket`` for
  this.
* :func:`system_ansi_codepage` -- the code page that ``cmd.exe`` and
  locale-driven child processes actually write in.  ``locale`` lies about it
  on Windows, so the kernel32 query is the only reliable source; it is the
  single implementation behind :mod:`encre.capabilities._encoding`.

Hardware *inventory* is deliberately not here: displays, GPUs and input
devices belong to :mod:`encre.device.context.providers`, which is the one
implementation of those probes.  This module covers host identity and the
console encoding contract only.
"""

from __future__ import annotations

import socket
import sys

from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = ["fqdn", "hostname", "system_ansi_codepage"]


def hostname() -> str:
    """The machine's short hostname, or ``"unknown"`` when unavailable."""
    try:
        return socket.gethostname() or "unknown"
    except OSError:
        return "unknown"


def fqdn() -> str:
    """The machine's fully qualified name, falling back to :func:`hostname`."""
    try:
        return socket.getfqdn() or hostname()
    except OSError:
        return hostname()


def system_ansi_codepage() -> str | None:
    """The system ANSI code page as a Python codec name (``"cp936"``).

    ``locale.getpreferredencoding()`` may report ``utf-8`` even when the
    ANSI code page is 936, so the kernel32 ``GetACP`` query is used on
    Windows and ``None`` is returned elsewhere (POSIX systems are UTF-8 by
    contract).
    """
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        code_page = int(ctypes.windll.kernel32.GetACP())
    except Exception:
        logger.debug("[capabilities.host] GetACP unavailable", exc_info=True)
        return None
    return f"cp{code_page}" if code_page else None
