#!/usr/bin/env python3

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

__doc__ = """Persistent session-owned teams: runtime, persistence and role registry."""


from encre.team.roles import (
    ROLE_ARCHITECT,
    ROLE_CODER,
    ROLE_DEBUGGER,
    ROLE_GENERAL,
    ROLE_RESEARCHER,
    ROLE_REVIEWER,
    ROLE_TESTER,
    AgentRole,
    RoleRegistry,
)
from encre.team.runtime import (
    add_team_task,
    claim_team_task,
    delete_team,
    ensure_team,
    list_team_tasks,
    load_team,
    record_team_member,
    record_team_member_attempt,
    run_team_task,
    save_team,
    team_path,
    update_team_task,
)

__all__ = [
    "ROLE_ARCHITECT",
    "ROLE_CODER",
    "ROLE_DEBUGGER",
    "ROLE_GENERAL",
    "ROLE_RESEARCHER",
    "ROLE_REVIEWER",
    "ROLE_TESTER",
    "AgentRole",
    "RoleRegistry",
    "add_team_task",
    "claim_team_task",
    "delete_team",
    "list_team_tasks",
    "update_team_task",
    "ensure_team",
    "list_teams",
    "load_team",
    "record_team_member",
    "record_team_member_attempt",
    "run_team_task",
    "save_team",
    "team_path",
]