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

"""Tests for the read-only /doctor operational report."""


import json


def test_doctor_reports_structured_checks(tmp_path, monkeypatch):
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    from encre_agent.server.admin import handle_admin

    response = handle_admin("/doctor", None, None)  # type: ignore[arg-type]
    assert response is not None
    status, body, _headers = response
    assert status == 200
    report = json.loads(body)
    assert report["status"] in {"ok", "degraded", "error"}
    assert isinstance(report.get("version"), str) and report["version"]
    checks = {item["id"]: item for item in report["checks"]}
    assert {"python", "data_dir", "logs", "native", "config_store", "plugins"} <= set(checks)
    for item in checks.values():
        assert item["status"] in {"ok", "warn", "fail"}
        assert isinstance(item["detail"], str)


def test_doctor_missing_parent_data_dir_is_reported(tmp_path, monkeypatch):
    nested = tmp_path / "missing" / "nested" / "data"
    monkeypatch.setenv("ENCRE_DATA_DIR", str(nested))
    from encre_agent.server.admin import handle_admin

    response = handle_admin("/doctor", None, None)  # type: ignore[arg-type]
    assert response is not None
    status, body, _headers = response
    assert status == 200
    report = json.loads(body)
    checks = {item["id"]: item for item in report["checks"]}
    assert checks["data_dir"]["status"] == "fail"