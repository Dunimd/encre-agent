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

"""Characterization tests for answer lesson store.

Locks the CURRENT behavior of improve/evolution/answer_lessons.py --
the rejected/accepted answer pair store that turns rollbacks into lessons
with attribution.
"""

from encre.improve.evolution.answer_lessons import (
    AnswerLessonStore,
    describe_difference,
    fingerprint_request,
)


def test_fingerprint_stable_across_whitespace():
    assert fingerprint_request("Make a PPT") == fingerprint_request("  make   a ppt ")


def test_fingerprint_differs_for_different_requests():
    assert fingerprint_request("Make a PPT") != fingerprint_request("Make a chart")


def test_describe_difference_reports_length():
    d = describe_difference("short", "much longer answer text")
    assert "length" in d


def test_describe_difference_reports_dropped_terms():
    d = describe_difference("analyze the codebase", "hello world")
    assert "dropped" in d
    assert "codebase" in d or "analyze" in d


class TestAnswerLessonStore:
    def test_no_lesson_without_rejection(self):
        store = AnswerLessonStore()
        assert store.note_accepted_answer("x", "y") is None

    def test_no_lesson_for_different_request(self):
        store = AnswerLessonStore()
        store.record_rejection("write a poem", "bad poem")
        assert store.note_accepted_answer("write a story", "good story") is None

    def test_rejection_creates_pending(self):
        store = AnswerLessonStore()
        store.record_rejection("Q", "rejected answer")
        assert store.stats()["pending"] == 1
        assert store.stats()["lessons"] == 0

    def test_pair_creates_lesson(self):
        store = AnswerLessonStore()
        store.record_rejection("Make slides", "v1 slides")
        lesson = store.note_accepted_answer("Make slides", "v2 slides")
        assert lesson is not None
        assert store.stats()["pending"] == 0
        assert store.stats()["lessons"] == 1

    def test_lesson_score_starts_at_half(self):
        store = AnswerLessonStore()
        store.record_rejection("Q", "bad")
        lesson = store.note_accepted_answer("Q", "good")
        assert lesson.score == 0.5  # Laplace prior

    def test_lesson_not_stale_when_young(self):
        store = AnswerLessonStore()
        store.record_rejection("Q", "bad")
        lesson = store.note_accepted_answer("Q", "good")
        assert not lesson.is_stale  # no observations yet

    def test_lesson_becomes_stale_after_losses(self):
        store = AnswerLessonStore()
        store.record_rejection("Q", "bad")
        store.note_accepted_answer("Q", "good")
        for _ in range(5):
            store.record_rejection("different_request_" + str(_), "z")
        lessons = store._lessons
        assert any(item.is_stale for item in lessons)

    def test_guidance_empty_when_no_lesson(self):
        store = AnswerLessonStore()
        assert store.guidance_for("never asked before") == ""

    def test_guidance_returns_block_when_lesson_exists(self):
        store = AnswerLessonStore()
        store.record_rejection("PPT", "ugly slides")
        store.note_accepted_answer("PPT", "better slides")
        g = store.guidance_for("PPT", limit=1)
        assert "rejected" in g.lower() or "difference" in g.lower()

    def test_guidance_increments_applications(self):
        store = AnswerLessonStore()
        store.record_rejection("Q", "bad")
        store.note_accepted_answer("Q", "good")
        before = store._lessons[0].applications
        store.guidance_for("Q", limit=1)
        assert store._lessons[0].applications == before + 1

    def test_persistence_roundtrip(self, tmp_path):
        p = tmp_path / "lessons.json"
        store1 = AnswerLessonStore(p)
        store1.record_rejection("Q", "bad")
        store1.note_accepted_answer("Q", "good")
        store2 = AnswerLessonStore(p)
        assert store2.stats()["lessons"] == 1

    def test_rollback_lesson_increments_losses(self):
        store = AnswerLessonStore()
        store.record_rejection("Q", "v1")
        store.note_accepted_answer("Q", "v2")
        before = store._lessons[0].losses
        # A new rejection for same request should hit the existing lesson
        store.record_rejection("Q", "v2 also bad")
        assert store._lessons[0].losses == before + 1
