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

"""Cross-platform storage-key validation and FileStore root confinement."""

import os
from pathlib import Path

import pytest

from encre.storage.file_store import FileStore
from encre.storage.keys import join_storage_path, storage_key


@pytest.mark.parametrize(
    "parts",
    [
        ("a", "bad\x00name"),
        ("a", "line\nbreak"),
        ("a", "tab\tname"),
        ("a", "dir/file:stream"),
        ("a", "dir/what?"),
        ("a", "trailing."),
        ("a", "trailing "),
        ("a", "CON"),
        ("a", "nul.txt"),
        ("a", "com1.log"),
        ("a", "LPT9"),
    ],
)
def test_storage_key_rejects_unsafe_cross_platform_segments(parts):
    with pytest.raises(ValueError):
        storage_key(*parts)


def test_storage_key_still_accepts_portable_names():
    assert storage_key("sessions", "abc-123", "files", ".hidden") == "sessions/abc-123/files/.hidden"
    assert storage_key("memory", "中文目录", "item.json") == "memory/中文目录/item.json"
    assert storage_key("./a//b/./c") == "a/b/c"
    assert storage_key("") == ""
    assert join_storage_path("C:\\data", "x", "y") == "C:/data/x/y"


def test_file_store_rejects_symlink_escape(tmp_path: Path):
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    link = root / "escape"
    try:
        os.symlink(outside, link, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symlink creation unavailable on this host: {exc}")
    store = FileStore(root=root)
    with pytest.raises(ValueError, match="escapes"):
        store.write("escape/payload.txt", b"nope")
    assert not (outside / "payload.txt").exists()
    with pytest.raises(ValueError, match="escapes"):
        store.read("escape/payload.txt")


def test_file_store_allows_symlink_within_root(tmp_path: Path):
    root = tmp_path / "root"
    target = root / "real"
    target.mkdir(parents=True)
    link = root / "alias"
    try:
        os.symlink(target, link, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symlink creation unavailable on this host: {exc}")
    store = FileStore(root=root)
    store.write("alias/value.txt", b"ok")
    assert (target / "value.txt").is_file()
    assert store.read("alias/value.txt") == b"ok"


def test_file_store_list_skips_entries_with_invalid_logical_names(tmp_path: Path):
    root = tmp_path / "root"
    sub = root / "data"
    sub.mkdir(parents=True)
    (sub / "ok.txt").write_text("1", encoding="utf-8")
    if os.name != "nt":
        # POSIX allows colons in file names; such a name cannot form a
        # portable logical key and must not break listing the rest.
        (sub / "bad:name.txt").write_text("2", encoding="utf-8")
    store = FileStore(root=root)
    entries = store.list("data")
    names = [entry.name for entry in entries]
    assert "ok.txt" in names
    assert all(entry.key == f"data/{entry.name}" for entry in entries)


def test_plugin_storage_sdk_rejects_host_paths_and_rejects_empty_keys():
    from encre.pluginapi import storage

    for bad in ("", "/etc/passwd", "../escape", "a/../../escape", "C:\\Users\\x"):
        with pytest.raises((ValueError, TypeError)):
            storage.read_text(bad)
        with pytest.raises((ValueError, TypeError)):
            storage.write_text(bad, "x")
    with pytest.raises(ValueError):
        storage.join_storage_path("/abs", "child")

    key = storage.storage_key("plugin_sdk_boundary", "doc.txt")
    storage.write_text(key, "你好")
    assert storage.key_exists(key)
    assert storage.read_text(key) == "你好"
    storage.delete_stored(key)
    assert not storage.key_exists(key)
