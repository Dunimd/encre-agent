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

"""Characterization tests for append-log crash tolerance (B4 stability).

Locks the CURRENT behaviour of ``encre.storage.io`` append-log helpers when
the log contains a torn tail (a write that was cut off mid-line, as happens
when a process dies between the append call and flush).  The ledger relies
on "skip unparsable records, keep everything before the tear" semantics for
crash recovery; these tests pin that contract so a refactor cannot silently
turn a torn tail into a crash or a data-losing truncate.

Each test uses its own log key: the default store is process-local memory
and logs accumulate across tests in the same session.
"""

import uuid
from pathlib import Path

import pytest
from encre.kernel.services import get_store
from encre.storage.io import append_jsonl, read_jsonl, read_jsonl_lines


@pytest.fixture()
def log_dir(tmp_path: Path) -> Path:
    d = tmp_path / "crash_tolerance"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _key(log_dir: Path) -> str:
    return str(log_dir / f"{uuid.uuid4().hex}.jsonl")


def test_torn_tail_skipped_complete_records_kept(log_dir: Path):
    key = _key(log_dir)
    store = get_store()
    append_jsonl(key, {"seq": 1, "phase": "model"})
    append_jsonl(key, {"seq": 2, "phase": "tools"})
    # simulate a crash mid-write: a half-flushed JSON line
    store.append(key, b'{"seq": 3, "phase": "mod')
    assert read_jsonl(key) == [
        {"seq": 1, "phase": "model"},
        {"seq": 2, "phase": "tools"},
    ]


def test_torn_tail_does_not_raise_on_lines_reader(log_dir: Path):
    key = _key(log_dir)
    store = get_store()
    append_jsonl(key, {"seq": 1})
    store.append(key, b'{"torn')
    lines = read_jsonl_lines(key)  # raw text view must not raise either
    assert lines == ['{"seq": 1}', '{"torn']


def test_non_utf8_bytes_skipped(log_dir: Path):
    key = _key(log_dir)
    store = get_store()
    append_jsonl(key, {"seq": 1})
    store.append(key, b"\xff\xfe\x00binary-noise")
    append_jsonl(key, {"seq": 2})
    assert read_jsonl(key) == [{"seq": 1}, {"seq": 2}]


def test_order_preserved_across_mix_of_good_and_bad(log_dir: Path):
    key = _key(log_dir)
    store = get_store()
    for seq in range(10):
        append_jsonl(key, {"seq": seq})
        if seq % 3 == 0:
            store.append(key, b"<<<torn>>>")
    assert [r["seq"] for r in read_jsonl(key)] == list(range(10))
