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

"""Tests for the catalog memo and the persisted check stamp.

``load_catalog`` memoizes the loaded payload until ``invalidate_catalog_cache``
is called, so repeated loads within a run reuse the same object instead of
re-reading and re-validating the index. The check stamp stores the timestamp
of the last successful market refresh so a subsequent run can skip a download
that already succeeded.
"""


import concurrent.futures
import threading
import time

import encre_agent.market_catalog as mc


def test_load_catalog_is_memoized_until_invalidated(tmp_path, monkeypatch):
    calls = {"n": 0}

    def fake_read_index():
        calls["n"] += 1
        return {
            "index_version": str(calls["n"]),
            "generated_at": "g",
            "plugins": [{"name": "a"}],
        }

    monkeypatch.setattr(mc, "read_index", fake_read_index)
    monkeypatch.setattr(mc, "_cache_file", lambda: tmp_path / "catalog.json")
    monkeypatch.setattr(mc, "_read_cache", lambda: None)
    monkeypatch.setattr(mc, "_write_cache", lambda _index: None)
    mc.invalidate_catalog_cache()

    first = mc.load_catalog()
    second = mc.load_catalog()
    assert calls["n"] == 1, "repeat loads must not re-read/validate the index"
    assert first is second

    mc.invalidate_catalog_cache()
    third = mc.load_catalog()
    assert calls["n"] == 2
    assert third["index_version"] == "2"


def test_check_stamp_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "_check_stamp_file", lambda: tmp_path / "checked.json")
    assert mc.read_last_check() == 0.0
    mc.write_last_check(123.5)
    assert mc.read_last_check() == 123.5


def test_catalog_entry_uses_name_index(tmp_path, monkeypatch):
    class NoIterList(list):
        def __iter__(self):
            raise AssertionError("catalog lookup must not rescan plugins")

    monkeypatch.setattr(mc, "read_index", lambda: {
        "index_version": "1",
        "generated_at": "g",
        "plugins": [{"name": "demo", "version": "1"}],
    })
    monkeypatch.setattr(mc, "_cache_file", lambda: tmp_path / "catalog.json")
    mc.invalidate_catalog_cache()
    payload = mc.load_catalog()
    payload["plugins"] = NoIterList(payload["plugins"])

    assert mc.catalog_entry("demo") == {"name": "demo", "version": "1"}
    assert mc.catalog_entry("missing") is None


def test_unchanged_catalog_is_not_rewritten(tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.setattr(mc, "read_index", lambda: {
        "index_version": "1",
        "generated_at": "g",
        "plugins": [{"name": "demo"}],
    })
    monkeypatch.setattr(mc, "_cache_file", lambda: tmp_path / "catalog.json")
    writes = []
    original = Path.write_text

    def counted(self, data, *args, **kwargs):
        writes.append(self)
        return original(self, data, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", counted)
    mc.invalidate_catalog_cache()
    mc.load_catalog()
    mc.invalidate_catalog_cache()
    mc.load_catalog()

    assert len(writes) == 1
    assert not list(tmp_path.glob("*.tmp"))


def test_concurrent_cold_loads_share_one_read(tmp_path, monkeypatch):
    calls = []
    lock = threading.Lock()
    barrier = threading.Barrier(8)

    def slow_read():
        with lock:
            calls.append(1)
        time.sleep(0.03)
        return {"index_version": "1", "generated_at": "g", "plugins": [{"name": "demo"}]}

    def load():
        barrier.wait()
        return mc.load_catalog()

    monkeypatch.setattr(mc, "read_index", slow_read)
    monkeypatch.setattr(mc, "_cache_file", lambda: tmp_path / "catalog.json")
    mc.invalidate_catalog_cache()
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        payloads = list(pool.map(lambda _: load(), range(8)))

    assert len(calls) == 1
    assert all(payload is payloads[0] for payload in payloads)


def test_failed_cache_replace_removes_temporary_file(tmp_path, monkeypatch):
    from pathlib import Path

    target = tmp_path / "catalog.json"
    monkeypatch.setattr(mc, "_cache_file", lambda: target)

    def fail_replace(_self, _target):
        raise OSError("simulated replace failure")

    monkeypatch.setattr(Path, "replace", fail_replace)
    mc._write_cache({"index_version": "1", "generated_at": "g", "plugins": []})

    assert list(tmp_path.iterdir()) == []

