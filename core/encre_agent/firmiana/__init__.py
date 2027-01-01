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

__doc__ = """Firmiana: Encre Agent's built-in personal agent (product layer).

The whole Firmiana domain lives here -- identity and prompt briefs, capability
authority, the proactive report bus and restraint gate, the autonomy governor,
and the persistent ``firmiana-main`` conversation identity.  The harness owns
none of it; the two meet only at generic host hooks
(:mod:`encre.contracts.host_hooks`).

Importing this package installs those hooks.
"""

from encre_agent.firmiana.constants import (
    AUTONOMY_SESSION_PREFIX,
    FIRMIANA_DISPLAY_NAME,
    FIRMIANA_SESSION_ID,
    FIRMIANA_STORE_NAME,
    FIRMIANA_TASK_SESSION_PREFIX,
)
from encre_agent.firmiana.registration import install_host_hooks

install_host_hooks()

__all__ = [
    "AUTONOMY_SESSION_PREFIX",
    "FIRMIANA_DISPLAY_NAME",
    "FIRMIANA_SESSION_ID",
    "FIRMIANA_STORE_NAME",
    "FIRMIANA_TASK_SESSION_PREFIX",
    "install_host_hooks",
]
