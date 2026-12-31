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

__doc__ = """Delegation package: the single engine behind ``DelegationPort``.

``encre.delegation.engine.DelegationEngine`` owns spawn, handles, status,
cancellation and result normalisation.  The two mechanisms it drives are
``SubAgentRunner`` (in-process child loop) and ``SubAgentBundle`` (external
agent CLI).  Team / DAG / task orchestration consumes the engine through the
loop's public ``delegate`` entry.
"""


from typing import Any

from encre.delegation.engine import DelegationEngine

__all__ = ["DelegationEngine", "delegate"]


async def delegate(agent: Any, prompt: str, **options: Any) -> dict[str, Any]:
    """Delegate one unit of work from ``agent`` to a child agent.

    ``agent`` is an :class:`~encre.agent.EncreAgent`; the call forwards to
    the loop's public delegation entry so every delegation path shares the
    same :class:`DelegationEngine`.  Keyword arguments are forwarded to
    :meth:`encre.loop.runner.EncreLoop.delegate`.
    """
    return await agent.loop.delegate(prompt, **options)
