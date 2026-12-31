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

__doc__ = """Private host-boundary bridge for harness-shipped builtin plugins.

Third-party plugins are rejected from importing this module by ``sdk_guard``
(private ``encre.pluginapi._*`` modules are not public facade exports).
"""

import sys
from collections.abc import Callable
from typing import Any

from encre.kernel.services import host_scoped_call as _host_scoped_call

__all__ = ["host_scoped_call"]


def host_scoped_call(operation: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run a builtin plugin's host-owned operation outside the active tool guard."""
    frame = sys._getframe(1)
    module = frame.f_globals.get("__name__", "")
    if not module.startswith("encre.builtin_plugins."):
        raise PermissionError("host_scoped_call is restricted to harness builtin plugins")
    return _host_scoped_call(operation, *args, **kwargs)
