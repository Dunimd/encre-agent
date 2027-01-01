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

from __future__ import annotations

import json

from encre.builtin_plugins.terminal.output import _envelope


def _payload(**kwargs):
    raw = _envelope(
        "echo hi",
        "hi\n",
        "",
        0,
        None,
        5,
        {"binary": False, "output_bytes": 3},
        {"binary": False, "output_bytes": 0},
        1000,
        **kwargs,
    )
    return json.loads(raw)


def test_envelope_reports_full_enforcement_for_os_isolation() -> None:
    payload = _payload(isolation="landlock")
    assert payload["isolation"] == "landlock"
    assert payload["enforcement"] == "full"


def test_envelope_reports_partial_enforcement_when_unconfined() -> None:
    payload = _payload(isolation="none")
    assert payload["isolation"] == "none"
    assert payload["enforcement"] == "partial"
    explicit = _payload(isolation="none", enforcement="partial")
    assert explicit["enforcement"] == "partial"


def test_envelope_omits_isolation_fields_only_when_not_supplied() -> None:
    payload = _payload()
    assert "isolation" not in payload
    assert "enforcement" not in payload
