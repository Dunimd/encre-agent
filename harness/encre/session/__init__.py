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

__doc__ = """Session subsystem for Encre.

Groups the lifecycle manager and the local summary sidecar:

* :mod:`encre.session.runtime` -- the :class:`EncreSession` lifecycle manager
  (checkpoints, branches, message extraction helpers);
* the SQLite summary sidecar is supplied by the host product through
  ``encre.kernel.services.create_summary_db`` and stays storage-agnostic.
"""

from encre.session.persistence_helpers import (
    _extract_file_paths_from_messages,
    is_turn_filename,
)
from encre.session.run_state import (
    RUN_STATE_SCHEMA_VERSION,
    RunState,
    clear_run_state,
    list_pending_run_states,
    load_run_state,
    save_run_state,
)
from encre.session.runtime import (
    BranchMeta,
    EncreSession,
    SessionCheckpoint,
    _is_synthetic_user_message,
    compact_notice_anchor,
    compact_notice_position,
)

# Public spellings for host integrations (phase 6.4); the underscore names stay
# as internal aliases so existing private call sites keep working.
extract_file_paths_from_messages = _extract_file_paths_from_messages
is_synthetic_user_message = _is_synthetic_user_message

__all__ = [
    "RUN_STATE_SCHEMA_VERSION",
    "BranchMeta",
    "EncreSession",
    "RunState",
    "SessionCheckpoint",
    "_extract_file_paths_from_messages",
    "_is_synthetic_user_message",
    "clear_run_state",
    "compact_notice_anchor",
    "compact_notice_position",
    "extract_file_paths_from_messages",
    "is_synthetic_user_message",
    "is_turn_filename",
    "list_pending_run_states",
    "load_run_state",
    "save_run_state",
]
