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

"""Characterization tests for the EncreScheduler orchestrator.

Locks the CURRENT in-memory scheduling behavior of `EncreScheduler` in
`scheduler.py` (the orchestrator that stayed behind after the data-model
extraction), so further scheduler refactors are guarded by a green suite.
"""

from encre.scheduler import EncreScheduler, JobState, ScheduleType


def _sched(tmp_path):
    return EncreScheduler(durable_path=str(tmp_path / "jobs.json"))


def test_schedule_one_shot_returns_id_and_registers(tmp_path):
    sched = _sched(tmp_path)
    job_id = sched.schedule("once", "do it", fire_at=9999999999.0)
    assert isinstance(job_id, str) and job_id
    job = sched.get_job(job_id)
    assert job is not None
    assert job.name == "once"
    assert job.prompt == "do it"
    assert job.schedule_type == ScheduleType.ONE_SHOT


def test_schedule_recurring_sets_cron(tmp_path):
    sched = _sched(tmp_path)
    job_id = sched.schedule("periodic", "run", cron="0 2 * * *")
    job = sched.get_job(job_id)
    assert job.schedule_type == ScheduleType.RECURRING
    assert job.cron is not None
    assert job.cron.to_expression() == "0 2 * * *"


def test_cancel_marks_job_cancelled(tmp_path):
    sched = _sched(tmp_path)
    job_id = sched.schedule("j", "p", fire_at=9999999999.0)
    assert sched.cancel(job_id) is True
    assert sched.get_job(job_id).state == JobState.CANCELLED


def test_cancel_unknown_job_returns_false(tmp_path):
    sched = _sched(tmp_path)
    assert sched.cancel("no-such-id") is False


def test_list_jobs_excludes_cancelled_by_default(tmp_path):
    sched = _sched(tmp_path)
    sched.schedule("keep", "p", fire_at=9999999999.0)
    drop = sched.schedule("drop", "p", fire_at=9999999999.0)
    sched.cancel(drop)
    names = [j.name for j in sched.list_jobs()]
    assert "keep" in names
    assert "drop" not in names
    # but explicitly listing cancelled state surfaces it
    cancelled = [j.name for j in sched.list_jobs(state=JobState.CANCELLED)]
    assert "drop" in cancelled
