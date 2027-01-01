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

__doc__ = """Firmiana identity constants owned by the product layer.

Firmiana is Encre Agent's built-in personal agent.  The whole domain lives in
this package (``core/encre_agent/firmiana``); the harness carries none of it.
"""

#: The single persistent Firmiana conversation's session id.  Firmiana is one
#: ongoing user-agent thread rather than a per-task session, so every surface
#: keys off this one id.
FIRMIANA_SESSION_ID = "firmiana-main"

#: Logical store namespace (``<data>/firmiana``) owning Firmiana's own session
#: trees: the resident ``firmiana-main`` thread and every ``autonomy-*``
#: self-run record.  Profile, goal, activity, grant and audit files share the
#: same directory; the session manager ignores those non-session files.
FIRMIANA_STORE_NAME = "firmiana"

#: Prefix of unattended self-run session ids persisted under the Firmiana
#: session namespace.
AUTONOMY_SESSION_PREFIX = "autonomy-"

#: Prefix of Firmiana-origin scheduled-task run session ids persisted under the
#: Firmiana session namespace (and therefore governed by Firmiana's authority).
FIRMIANA_TASK_SESSION_PREFIX = "firmiana-task-"

#: The display name shown in session bars and status surfaces.
FIRMIANA_DISPLAY_NAME = "Firmiana"

__all__ = [
    "AUTONOMY_SESSION_PREFIX",
    "FIRMIANA_DISPLAY_NAME",
    "FIRMIANA_SESSION_ID",
    "FIRMIANA_STORE_NAME",
    "FIRMIANA_TASK_SESSION_PREFIX",
]
