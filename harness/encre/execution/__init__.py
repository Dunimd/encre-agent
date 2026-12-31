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

__doc__ = """Durable execution ownership for Encre Agent Harness."""

from encre.execution.kernel import (
    ExecutionClaim,
    ExecutionConflict,
    ExecutionKernel,
    ExecutionOwnershipError,
    ExecutionRecord,
    ExecutionStatus,
    InjectedFault,
    LostExecutionOwnership,
    StaleFenceError,
    get_execution_kernel,
    make_owner_id,
    reset_execution_kernel,
    session_execution_id,
)
from encre.execution.scope import (
    FenceContext,
    assert_side_effect_fence,
    current_fence_context,
    execution_fence_scope,
)
from encre.execution.kernel import fault_injection_active, fault_point

__all__ = [
    "ExecutionClaim",
    "ExecutionConflict",
    "ExecutionKernel",
    "ExecutionOwnershipError",
    "ExecutionRecord",
    "ExecutionStatus",
    "FenceContext",
    "InjectedFault",
    "LostExecutionOwnership",
    "StaleFenceError",
    "assert_side_effect_fence",
    "current_fence_context",
    "execution_fence_scope",
    "fault_injection_active",
    "fault_point",
    "get_execution_kernel",
    "make_owner_id",
    "reset_execution_kernel",
    "session_execution_id",
]
