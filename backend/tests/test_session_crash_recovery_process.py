#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

"""Crash-recovery injection: an abruptly dead writer must leave committed data readable.

A child process saves a real encrypted session through the product FileStore,
leaves a torn next-turn file behind, then exits with ``os._exit(137)`` (no
cleanup, no flush).  The parent process verifies the committed transcript is
readable and that the encrypted ``session.db`` mirror still recovers it after
every turn file, view and event log is gone.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

_CHILD = r"""
import os
import sys
from pathlib import Path

from encre_agent.file_store import install_storage

install_storage()

from encre.config import EncreConfig
from encre.session import EncreSession

session_dir = Path(sys.argv[1])
session = EncreSession(EncreConfig(model="x", backend_type="openai"))
session.add_message("user", "committed question", id="m-u1")
session.add_message("assistant", "committed answer", id="m-a1")
session.save_to_dir(str(session_dir))
# Crash mid-write of the next turn: leave only a torn tail.
(session_dir / "turn_9999.json").write_bytes(b'{"torn":')
os._exit(137)
"""


def test_abrupt_process_death_keeps_committed_session_and_db_mirror(tmp_path: Path) -> None:
    from encre.session.persistence_helpers import load_transcript_messages

    session_dir = tmp_path / "sessions" / "crash-one"
    env = dict(os.environ)
    extra = os.pathsep.join([str(ROOT / "harness"), str(ROOT / "core")])
    env["PYTHONPATH"] = extra + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, "-c", _CHILD, str(session_dir)],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 137, proc.stderr[-2000:]
    assert (session_dir / "turn_9999.json").read_bytes() == b'{"torn":'

    recovered = load_transcript_messages(str(session_dir))
    assert [(m.get("id"), m.get("content")) for m in recovered] == [
        ("m-u1", "committed question"),
        ("m-a1", "committed answer"),
    ]

    # Simulate loss of every turn file, view.json and events.jsonl: the
    # encrypted session.db recovery mirror must remain the final copy.
    for entry in list(session_dir.iterdir()):
        if entry.name.startswith("turn_") or entry.name in ("view.json", "events.jsonl"):
            entry.unlink()
    mirrored = load_transcript_messages(str(session_dir))
    assert [(m.get("id"), m.get("content")) for m in mirrored] == [
        ("m-u1", "committed question"),
        ("m-a1", "committed answer"),
    ]
