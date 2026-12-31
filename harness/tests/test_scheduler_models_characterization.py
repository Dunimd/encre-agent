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

"""Characterization tests for scheduler data-model serialization contracts.

Locks the CURRENT behavior of `ScheduledJob`, `JobExecution`, `CronSchedule`
and the state enums before any refactor of `scheduler.py`, so a god-class
split is guarded by a green suite.
"""

import pytest

from encre.scheduler import (
    CronSchedule,
    JobExecution,
    JobState,
    ScheduledJob,
    ScheduleType,
)

# ── enums ─────────────────────────────────────────────────────────────

def test_schedule_type_members():
    assert set(ScheduleType.__members__) == {"ONE_SHOT", "RECURRING"}


def test_job_state_members():
    assert set(JobState.__members__) == {
        "PENDING", "RUNNING", "COMPLETED", "FAILED", "CANCELLED",
    }


# ── CronSchedule ──────────────────────────────────────────────────────

def test_cron_parse_valid():
    cs = CronSchedule.parse("*/5 0 1 1 *")
    assert cs.minute == "*/5"
    assert cs.hour == "0"
    assert cs.day_of_month == "1"
    assert cs.month == "1"
    assert cs.day_of_week == "*"


def test_cron_parse_invalid_field_count_raises():
    with pytest.raises(ValueError):
        CronSchedule.parse("* * *")  # only 3 fields


def test_cron_parse_to_expression_roundtrip():
    expr = "*/10 3 1 1 0"
    assert CronSchedule.parse(expr).to_expression() == expr


# ── JobExecution ──────────────────────────────────────────────────────

def test_job_execution_roundtrip():
    ex = JobExecution(time=1000.0, state="COMPLETED", result="ok",
                      session_id="s1", fail_count=0, name="job", job_id="j1")
    d = ex.to_dict()
    assert d["state"] == "COMPLETED"
    assert d["job_id"] == "j1"
    back = JobExecution.from_dict(d)
    assert back.time == 1000.0
    assert back.state == "COMPLETED"
    assert back.result == "ok"
    assert back.job_id == "j1"


def test_job_execution_from_dict_defaults():
    ex = JobExecution.from_dict({"time": 1.0, "state": "FAILED"})
    assert ex.result == ""
    assert ex.fail_count == 0
    assert ex.session_id is None


# ── ScheduledJob ──────────────────────────────────────────────────────

def _sample_job() -> ScheduledJob:
    return ScheduledJob(
        id="j1", name="periodic", prompt="do things",
        schedule_type=ScheduleType.RECURRING,
        cron=CronSchedule.parse("0 2 * * *"),
        state=JobState.PENDING,
        session_id="sess-1",
    )


def test_scheduled_job_serializes_enums_as_names():
    d = _sample_job().to_dict()
    assert d["schedule_type"] == "RECURRING"
    assert d["state"] == "PENDING"


def test_scheduled_job_serializes_cron_as_expression():
    d = _sample_job().to_dict()
    assert d["cron"] == "0 2 * * *"


def test_scheduled_job_roundtrip():
    job = _sample_job()
    back = ScheduledJob.from_dict(job.to_dict())
    assert back.id == "j1"
    assert back.name == "periodic"
    assert back.prompt == "do things"
    assert back.schedule_type == ScheduleType.RECURRING
    assert back.state == JobState.PENDING
    assert back.cron is not None
    assert back.cron.to_expression() == "0 2 * * *"
    assert back.session_id == "sess-1"


def test_scheduled_job_one_shot_cron_none_roundtrip():
    job = ScheduledJob(
        id="j2", name="once", prompt="p",
        schedule_type=ScheduleType.ONE_SHOT, fire_at=1234.0,
    )
    back = ScheduledJob.from_dict(job.to_dict())
    assert back.cron is None
    assert back.fire_at == 1234.0
    assert back.schedule_type == ScheduleType.ONE_SHOT
