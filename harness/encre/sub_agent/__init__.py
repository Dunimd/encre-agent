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

__doc__ = """Sub-agent isolation helpers.

Delegation itself is owned by :class:`encre.delegation.DelegationEngine`
(spawn / handles / status / results).  This package only carries the
per-delegation isolation mechanisms the engine and its callers reuse:

* :class:`~encre.sub_agent.cache.CacheContext` -- prefix-cache handoff from
  parent to child.
* :class:`~encre.sub_agent.worktree.WorktreeIsolation` -- git-worktree
  isolation for a child run.

There is no separate runner or background registry here; the engine is the
single owner.
"""


from encre.sub_agent.cache import CacheContext
from encre.sub_agent.worktree import WorktreeIsolation

__all__ = [
    "CacheContext",
    "WorktreeIsolation",
]
