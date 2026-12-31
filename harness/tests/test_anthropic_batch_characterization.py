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

"""Characterization tests for Anthropic batch payload parsing.

Locks the CURRENT behavior of `_parse_anthropic_batch` in
`backends/anthropic.py`.
"""

from encre.backends.anthropic import _parse_anthropic_batch


def test_parse_batch_extracts_id_and_status():
    b = _parse_anthropic_batch(
        {"id": "batch_1", "processing_status": "completed"}, "anthropic"
    )
    assert b.id == "batch_1"
    assert b.status == "completed"
    assert b.provider == "anthropic"


def test_parse_batch_status_falls_back_to_status():
    b = _parse_anthropic_batch({"id": "b", "status": "in_progress"}, "p")
    assert b.status == "in_progress"


def test_parse_batch_request_counts_typed():
    b = _parse_anthropic_batch(
        {"id": "b", "request_counts": {"succeeded": 3, "failed": 1}}, "p"
    )
    assert b.request_counts == {"succeeded": 3, "failed": 1}


def test_parse_batch_metadata_excludes_known_keys():
    b = _parse_anthropic_batch(
        {"id": "b", "processing_status": "x", "custom": "val"}, "p"
    )
    assert b.metadata.get("custom") == "val"
    assert "id" not in b.metadata
    assert "processing_status" not in b.metadata
