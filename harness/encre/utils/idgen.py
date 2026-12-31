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

__doc__ = """Deterministic, hierarchical id generator for sessions, branches and entities.

Every id produced by :class:`BranchIDGenerator` follows the same colon-delimited
shape::

    {session_id}:{branch_id}:{entity_type}:{local_id}

where ``entity_type`` is a short tag (``M`` for messages, ``TC`` for tool calls,
``AF`` for artifacts, ``CP`` for compacted snapshots, ``B`` for branches, ...).
Keeping ids structured this way lets the rest of the system group, route and
debug events without an extra lookup table.

The format is the persisted on-disk format for session history (session JSONL
message ids, branch records and compaction checkpoints all embed it), so it
must remain stable across releases.
"""


class BranchIDGenerator:
    """Generate IDs in format {session_id}:{branch_id}:{entity_type}:{local_id}"""

    @staticmethod
    def branch_id(session_id: str, num: int) -> str:
        # Branch entity: zero-padded local index plus the "B" entity tag.
        return f"{session_id}:br_{num:04d}:B:0"

    @staticmethod
    def message_id(session_id: str, branch_id: str, seq: int) -> str:
        # Message entity: monotonic per-branch sequence number.
        return f"{session_id}:{branch_id}:M:{seq}"

    @staticmethod
    def toolcall_id(session_id: str, branch_id: str, uid: str) -> str:
        # Tool call entity: uniqueness comes from the caller-supplied uid.
        return f"{session_id}:{branch_id}:TC:{uid[:8]}"

    @staticmethod
    def artifact_id(session_id: str, branch_id: str, path_hash: str) -> str:
        # Artifact entity: keyed by a hash of the referenced file path.
        return f"{session_id}:{branch_id}:AF:{path_hash[:8]}"

    @staticmethod
    def compact_id(session_id: str, branch_id: str, seq: int) -> str:
        # Compacted-snapshot entity: per-branch compaction sequence number.
        return f"{session_id}:{branch_id}:CP:{seq}"
