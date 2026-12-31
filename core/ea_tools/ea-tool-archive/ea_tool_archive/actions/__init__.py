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

__doc__ = """Package: ea_tool_archive.actions

Action registry for the ``archive`` tool.

Each action lives in its own module (``create``, ``extract``, ``list``,
``info``) and exposes a uniform ``async run(**kwargs) -> str`` entry
point. :func:`dispatch` resolves the requested ``action`` against this
registry so the top-level tool module stays a thin schema + assembly
layer.
"""


from typing import Any

from ea_tool_archive.actions import create, extract, info, list as list_entries

#: Supported archive actions, keyed by the ``action`` argument the model
#: passes. ``list`` is imported under an alias to avoid shadowing the
#: builtin inside this module.
_ACTIONS = {
    "create": create.run,
    "extract": extract.run,
    "list": list_entries.run,
    "info": info.run,
}


async def dispatch(action: str, **kwargs: Any) -> str:
    """Route an archive tool call to its action module.

    Args:
        action: One of ``create`` / ``extract`` / ``list`` / ``info``.
        kwargs: Tool call arguments forwarded verbatim to the action.

    Returns:
        Whatever the action returns (status string or JSON payload), or
        the unknown-action error listing the supported set.
    """
    runner = _ACTIONS.get(action)
    if runner is None:
        return f"Unknown action: {action}. Supported: create, extract, list, info"
    return await runner(**kwargs)
