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

"""Characterization tests for compaction summary-validation helpers.

Locks the CURRENT behavior of the pure functions in
`compact/_compaction.py`: `extract_user_requirements` (pulls the primary
request out of a compact summary) and `_validate_summary_sections` (checks
a model-generated summary covers the 9 required headings).
"""

from encre.compact._compaction import (
    _REQUIRED_SECTION_HEADINGS,
    _validate_summary_sections,
    extract_user_requirements,
)


def test_extract_user_requirements_plain_label():
    summary = "## Compact Summary\n\nPrimary Request and Intent:\nBuild the thing.\n\n## Files"
    out = extract_user_requirements(summary)
    assert "=== User Requirements" in out
    assert "Build the thing." in out
    assert "=== End User Requirements ===" in out


def test_extract_user_requirements_heading_with_intent():
    summary = "Primary Request and Intent:\nDo the refactor.\n\nrest"
    out = extract_user_requirements(summary)
    assert "Do the refactor." in out


def test_extract_user_requirements_missing_returns_empty():
    assert extract_user_requirements("no primary request section here") == ""


def test_extract_user_requirements_truncates_long_request():
    long_req = "x" * 900
    summary = f"Primary Request and Intent:\n{long_req}\n\n## Pending Tasks"
    out = extract_user_requirements(summary)
    assert "..." in out
    assert "=== End User Requirements ===" in out


def test_validate_all_sections_present():
    summary = "\n".join(f"## {h}" for h in _REQUIRED_SECTION_HEADINGS)
    v = _validate_summary_sections(summary)
    assert v.missing == []
    assert len(v.found) == len(_REQUIRED_SECTION_HEADINGS)


def test_validate_all_sections_missing_when_empty():
    v = _validate_summary_sections("")
    assert v.found == []
    assert v.missing == list(_REQUIRED_SECTION_HEADINGS)


def test_validate_detects_missing_sections():
    # Only include two of the nine headings.
    summary = "## Primary Request and Intent\n## Current Work"
    v = _validate_summary_sections(summary)
    assert "Primary Request and Intent" in v.found
    assert "Current Work" in v.found
    assert "Pending Tasks" in v.missing
    assert "Optional Next Step" in v.missing


def test_validate_matches_lowercased_heading():
    summary = "primary request and intent"
    v = _validate_summary_sections(summary)
    assert "Primary Request and Intent" in v.found
