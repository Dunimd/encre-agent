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

"""Process-confinement regression tests (P0-4 Windows terminal / shell isolation).

The tool shells (interactive terminal sessions and background shells) are
spawned through the Rust confinement core on every platform.  These tests pin
the Windows AppContainer behaviour end to end:

* the spawned process reports the honest isolation level ``appcontainer``;
* files inside the workspace are readable and writable from the confined shell;
* reading / writing outside the workspace and opening a network connection are
  denied by the OS (not only by a Python-side guard);
* when the host refuses an AppContainer profile, the shell **fails closed**:
  a ``sandbox_degraded`` event is published, the original error is re-raised,
  and the command is never executed unconfined.

Workspace note: an unelevated Windows user cannot re-DACL ``C:\\Users``, but
the default system ACL already grants ``Everyone`` read/traverse there, so a
workspace nested below the user profile (general-mode session ``files/``
directory included) still runs under AppContainer.  The host checks that
existing access for the container SID / Everyone / built-in Users before
accepting an ancestor it cannot edit; if none grants it, the spawn still fails
closed.
"""


import asyncio
import os
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

from encre.capabilities.process import (
    BackgroundShellManager,
    TerminalSessionManager,
    spawn_confined_shell,
)
from encre.capabilities.process import sandbox as sandbox_mod
from encre.capabilities.process.sandbox import get_sandbox_event_stream

WINDOWS = sys.platform == "win32"


def _run_shell(argv: list[str], cwd, workspace, timeout_s: float = 20.0):
    """Spawn a confined shell and drain it inside one event loop.

    Spawn and drain must share a loop: when the host degrades, the fallback
    is an ``asyncio`` subprocess bound to the loop that spawned it.
    """
    async def run():
        proc = await spawn_confined_shell(argv, cwd=str(cwd), workspace=str(workspace))
        out = bytearray()
        err = bytearray()
        code: int | None = None
        deadline = asyncio.get_running_loop().time() + timeout_s
        while asyncio.get_running_loop().time() < deadline:
            out += await proc.drain_stdout(65536, 50)
            err += await proc.drain_stderr(65536, 20)
            code = await proc.wait(20)
            if code is not None:
                out += await proc.drain_stdout(65536, 100)
                err += await proc.drain_stderr(65536, 100)
                break
        isolation = proc.isolation
        proc.close()
        return bytes(out), bytes(err), code, isolation

    return asyncio.run(run())


@pytest.fixture
def confined_ws():
    """A workspace the host is able to confine (see module docstring)."""
    if WINDOWS:
        anchor = Path(tempfile.gettempdir()).anchor
        base = Path(anchor) / f"encre-sbx-test-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    else:
        base = Path(tempfile.gettempdir()) / f"encre-sbx-test-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    ws = base / "ws"
    try:
        ws.mkdir(parents=True)
    except OSError as exc:  # pragma: no cover - host policy dependent
        pytest.skip(f"cannot create a confinable workspace at {base}: {exc}")
    try:
        yield ws
    finally:
        shutil.rmtree(base, ignore_errors=True)


@pytest.mark.skipif(not WINDOWS, reason="Windows AppContainer confinement")
def test_confined_shell_runs_inside_workspace(confined_ws):
    ws = confined_ws
    (ws / "inside.txt").write_text("inside-ok", encoding="utf-8")
    out, _err, code, isolation = _run_shell(
        ["cmd.exe", "/C", "echo shell-hi & type inside.txt"],
        cwd=ws,
        workspace=ws,
    )
    assert isolation == "appcontainer"
    assert code == 0
    assert b"shell-hi" in out
    assert b"inside-ok" in out


@pytest.mark.skipif(not WINDOWS, reason="Windows AppContainer confinement")
def test_appcontainer_blocks_escape_read_write_and_network(confined_ws):
    ws = confined_ws
    outside = ws.parent / "outside"
    outside.mkdir()
    secret = outside / "secret.txt"
    secret.write_text("top-secret", encoding="utf-8")
    escaped = outside / "escaped.txt"
    script = (
        f"try {{ Get-Content '{secret}' -ErrorAction Stop | Out-Null; 'READ-LEAK' }}"
        f" catch {{ 'READ-DENIED' }}; "
        f"try {{ Set-Content '{escaped}' 'x' -ErrorAction Stop; 'WRITE-LEAK' }}"
        f" catch {{ 'WRITE-DENIED' }}; "
        f"try {{ $r = Invoke-WebRequest -Uri 'http://127.0.0.1:9/' -TimeoutSec 3 "
        f"-UseBasicParsing -ErrorAction Stop; 'NET-LEAK' }} catch {{ 'NET-BLOCKED' }}; "
        f"Set-Content 'made.txt' 'ok'; 'INSIDE=' + (Get-Content 'made.txt')"
    )
    out, _err, _code, isolation = _run_shell(
        ["powershell.exe", "-NoLogo", "-NoProfile", "-Command", script],
        cwd=ws,
        workspace=ws,
        timeout_s=30.0,
    )
    assert isolation == "appcontainer"
    assert b"READ-DENIED" in out and b"READ-LEAK" not in out
    assert b"WRITE-DENIED" in out and b"WRITE-LEAK" not in out
    assert b"NET-BLOCKED" in out and b"NET-LEAK" not in out
    assert b"INSIDE=ok" in out
    assert not escaped.exists()


@pytest.mark.skipif(not WINDOWS, reason="Windows AppContainer confinement")
def test_terminal_session_reports_appcontainer_isolation(confined_ws):
    ws = confined_ws
    mgr = TerminalSessionManager()
    result = asyncio.run(
        mgr.execute(
            "powershell",
            "Write-Output tm-ok",
            cwd=str(ws),
            workspace=str(ws),
            timeout=40,
        )
    )
    try:
        assert result["success"] is True
        assert result["isolation"] == "appcontainer"
        assert "tm-ok" in result["stdout"]
    finally:
        for record in list(mgr._sessions.values()):
            try:
                asyncio.run(record.process.kill_tree(force=True))
            except Exception:
                pass
        mgr._sessions.clear()


@pytest.mark.skipif(not WINDOWS, reason="Windows AppContainer confinement")
def test_background_shell_reports_appcontainer_isolation(confined_ws):
    ws = confined_ws

    async def run() -> dict:
        bm = BackgroundShellManager()
        rec = await bm.spawn(
            "echo bg-ok", cwd=str(ws), terminal="cmd", workspace=str(ws),
        )
        chunks: list[str] = []
        for _ in range(150):
            await asyncio.sleep(0.1)
            data = bm.read_new_output(rec.id)
            chunks.append(data.get("stdout", ""))
            if not data["running"] and data["exit_code"] is not None:
                data["stdout"] = "".join(chunks)
                return data
        data = bm.read_new_output(rec.id)
        data["stdout"] = "".join(chunks) + data.get("stdout", "")
        return data

    data = asyncio.run(run())
    assert data["isolation"] == "appcontainer"
    assert "bg-ok" in data["stdout"]
    assert data["exit_code"] == 0


@pytest.mark.skipif(not WINDOWS, reason="Windows AppContainer confinement")
def test_user_profile_workspace_uses_inherited_ancestor_acl(tmp_path):
    """General-mode session files live under the user profile.  The default
    system ACL on ``C:\\Users`` already grants Everyone read/traverse, so the
    AppContainer may use that ancestor without writing its DACL, and the
    confined shell still reads/writes inside its workspace."""
    ws = tmp_path / "profile_ws"
    ws.mkdir()
    (ws / "seed.txt").write_text("profile-ok", encoding="utf-8")
    out, _err, code, isolation = _run_shell(
        ["cmd.exe", "/C", "cd & echo profile-hi & type seed.txt & echo made>made.txt"],
        cwd=ws,
        workspace=ws,
        timeout_s=30.0,
    )
    assert isolation == "appcontainer"
    assert code == 0
    assert b"profile-ok" in out
    assert (ws / "made.txt").read_text(encoding="utf-8").strip() == "made"


@pytest.mark.skipif(not WINDOWS, reason="Windows AppContainer confinement")
def test_spawn_confined_shell_fails_closed_and_publishes(monkeypatch, tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()

    def refuse(*_args, **_kwargs):
        raise RuntimeError("AppContainer profile unavailable for test")

    monkeypatch.setattr(sandbox_mod, "spawn_confined", refuse)
    stream = get_sandbox_event_stream()
    assert stream is not None
    seen: list[object] = []
    detach = stream.add_tap(seen.append)

    async def run():
        return await spawn_confined_shell(
            ["cmd.exe", "/C", "echo degraded-ok"],
            cwd=str(ws),
            workspace=str(ws),
        )

    try:
        with pytest.raises(RuntimeError, match="AppContainer profile unavailable"):
            asyncio.run(run())
    finally:
        detach()
    degraded = [ev for ev in seen if getattr(ev, "event_type", "") == "sandbox_degraded"]
    assert degraded, "a refused AppContainer spawn must publish a degraded event"
    assert "AppContainer" in degraded[0].reason
