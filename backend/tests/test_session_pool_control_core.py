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

"""Control paths must reach running sessions parked by a workspace switch."""

import contextlib
from pathlib import Path
from types import SimpleNamespace

from encre_agent.server.session_manager import SessionInfo, SessionManager


class _FakeSession:
    def __init__(self, channel: str) -> None:
        self.metadata = {"channel": channel}
        self.updated_at = 10.0
        self.last_message_at = 12.0

    def get_summary(self) -> tuple[int, str]:
        return 1, "hello"


def test_live_lookup_reaches_parked_pool(tmp_path: Path) -> None:
    manager = SessionManager(sessions_dir=str(tmp_path / "sessions"))
    info = SessionInfo(
        session_id="parked-ws",
        agent=SimpleNamespace(session=_FakeSession("workspace")),
        sessions_dir=str(tmp_path / "workspace-sessions"),
    )
    manager._dir_sessions[str(tmp_path / "workspace-sessions")] = {"parked-ws": info}

    assert manager.get_live_session("parked-ws") is info
    assert manager.get_live_session("missing") is None


def test_resident_listing_includes_parked_sessions(tmp_path: Path) -> None:
    manager = SessionManager(sessions_dir=str(tmp_path / "sessions"))
    active = SessionInfo(
        session_id="active-normal",
        agent=SimpleNamespace(session=_FakeSession("normal")),
        sessions_dir=str(tmp_path / "sessions"),
    )
    parked = SessionInfo(
        session_id="parked-workspace",
        agent=SimpleNamespace(session=_FakeSession("workspace")),
        sessions_dir=str(tmp_path / "workspace-sessions"),
    )
    manager._sessions["active-normal"] = active
    manager._dir_sessions[str(tmp_path / "workspace-sessions")] = {"parked-workspace": parked}

    rows = {row["session_id"]: row for row in manager.list_all_resident_sessions()}

    assert set(rows) == {"active-normal", "parked-workspace"}
    assert rows["parked-workspace"]["channel"] == "workspace"
    assert rows["parked-workspace"]["preview"] == "hello"
    assert rows["parked-workspace"]["message_count"] == 1


def test_remove_session_cancels_and_closes_loop_runtime(tmp_path: Path) -> None:
    """Eviction must stop the loop tree and release its backend, not just cancel the task."""
    import asyncio
    from types import SimpleNamespace

    manager = SessionManager(sessions_dir=str(tmp_path / "sessions"))
    events: list[str] = []

    class _Loop:
        async def abort_inflight(self) -> None:
            events.append("abort")

        def cancel(self) -> None:
            events.append("cancel")

        def _finalize_cancelled_turn(self) -> int:
            events.append("finalize")
            return 0

        async def aclose(self) -> None:
            events.append("aclose")

    agent = SimpleNamespace(
        session=_FakeSession("normal"),
        loop=_Loop(),
        telemetry=SimpleNamespace(flush=lambda: events.append("flush")),
    )
    info = SessionInfo(
        session_id="evict-me",
        agent=agent,
        sessions_dir=str(tmp_path / "sessions"),
    )
    manager._sessions["evict-me"] = info
    manager._save_session = lambda saved: events.append("save")  # type: ignore[method-assign]

    asyncio.run(manager.remove_session("evict-me"))

    assert manager.get_live_session("evict-me") is None
    assert events == ["abort", "cancel", "finalize", "flush", "save", "aclose"]


def test_cancel_session_runtime_sync_signals_loop_and_task() -> None:
    """Disk deletion runs the synchronous teardown, which must still stop the loop tree."""
    from types import SimpleNamespace

    manager = SessionManager(sessions_dir="unused")
    events: list[str] = []

    class _Loop:
        def cancel(self) -> None:
            events.append("loop-cancel")

    class _Task:
        def done(self) -> bool:
            return False

        def cancel(self) -> None:
            events.append("task-cancel")

    info = SimpleNamespace(agent=SimpleNamespace(loop=_Loop()), agent_task=_Task())

    manager._cancel_session_runtime_sync(info)

    assert events == ["loop-cancel", "task-cancel"]


def test_delete_session_stops_runtime_then_purges(tmp_path: Path) -> None:
    """Canonical async delete: force-kill (no finalize), close loop, then purge."""
    import asyncio
    from types import SimpleNamespace

    manager = SessionManager(sessions_dir=str(tmp_path / "sessions"))
    events: list[str] = []
    info = SessionInfo(
        session_id="del-me",
        agent=SimpleNamespace(session=_FakeSession("normal")),
        sessions_dir=str(tmp_path / "sessions"),
    )
    manager._sessions["del-me"] = info

    def _kill(sid: str, timeout: float = 3.0, *, finalize: bool = True) -> bool:
        events.append(f"kill:{sid}:{finalize}")
        return True

    async def _close(target: object) -> None:
        events.append("close")

    def _purge(sid: str) -> bool:
        events.append(f"purge:{sid}")
        return True

    manager.force_kill_session = _kill  # type: ignore[method-assign]
    manager._close_session_runtime = _close  # type: ignore[method-assign]
    manager._delete_session_from_disk = _purge  # type: ignore[method-assign]

    assert asyncio.run(manager.delete_session("del-me")) is True
    assert events == ["kill:del-me:False", "close", "purge:del-me"]


def test_schedule_cancel_finalization_threadsafe(tmp_path: Path) -> None:
    """Archive kills from a worker thread; the deferred finalize must marshal onto the task loop."""
    import asyncio
    from types import SimpleNamespace

    manager = SessionManager(sessions_dir=str(tmp_path / "sessions"))
    events: list[str] = []

    class _Loop:
        def _finalize_cancelled_turn(self) -> int:
            events.append("finalize")
            return 0

    info = SessionInfo(
        session_id="archive-running",
        agent=SimpleNamespace(session=_FakeSession("normal"), loop=_Loop()),
        sessions_dir=str(tmp_path / "sessions"),
    )

    async def _save(target: object) -> None:
        events.append("save")

    manager._save_session_async = _save  # type: ignore[method-assign]

    async def scenario() -> None:
        task = asyncio.create_task(asyncio.sleep(0))
        await task
        info.agent_task = task
        await asyncio.to_thread(manager.schedule_cancel_finalization, info)
        for _ in range(50):
            if "save" in events:
                break
            await asyncio.sleep(0.01)

    asyncio.run(scenario())
    assert events == ["finalize", "save"]


def test_schedule_cancel_finalization_deduplicates_per_session(tmp_path: Path) -> None:
    """Two cancel paths racing for one session must run a single finalize/save."""
    import asyncio
    from types import SimpleNamespace

    manager = SessionManager(sessions_dir=str(tmp_path / "sessions"))
    events: list[str] = []

    class _Loop:
        def _finalize_cancelled_turn(self) -> int:
            events.append("finalize")
            return 0

    info = SessionInfo(
        session_id="dup-finalize",
        agent=SimpleNamespace(session=_FakeSession("normal"), loop=_Loop()),
        sessions_dir=str(tmp_path / "sessions"),
    )

    async def scenario() -> None:
        task = asyncio.create_task(asyncio.sleep(0))
        await task
        info.agent_task = task
        started = asyncio.Event()
        release = asyncio.Event()

        async def _save(target: object) -> None:
            events.append("save")
            started.set()
            await release.wait()

        manager._save_session_async = _save  # type: ignore[method-assign]
        manager.schedule_cancel_finalization(info)
        manager.schedule_cancel_finalization(info)
        await asyncio.wait_for(started.wait(), timeout=1.0)
        await asyncio.sleep(0.02)
        release.set()
        await asyncio.sleep(0.02)

    asyncio.run(scenario())
    assert events == ["finalize", "save"]


def test_cancel_finalizer_skips_after_session_restarted(tmp_path: Path) -> None:
    """A deferred finalizer must not touch a newer run that replaced the task."""
    import asyncio
    from types import SimpleNamespace

    manager = SessionManager(sessions_dir=str(tmp_path / "sessions"))
    events: list[str] = []

    class _Loop:
        def _finalize_cancelled_turn(self) -> int:
            events.append("finalize")
            return 0

    info = SessionInfo(
        session_id="restarted-finalize",
        agent=SimpleNamespace(session=_FakeSession("normal"), loop=_Loop()),
        sessions_dir=str(tmp_path / "sessions"),
    )

    async def _save(target: object) -> None:
        events.append("save")

    manager._save_session_async = _save  # type: ignore[method-assign]

    async def scenario() -> None:
        old_task = asyncio.create_task(asyncio.sleep(0))
        await old_task
        info.agent_task = old_task
        manager.schedule_cancel_finalization(info)
        new_task = asyncio.create_task(asyncio.sleep(10))
        info.agent_task = new_task
        await asyncio.sleep(0.05)
        new_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await new_task

    asyncio.run(scenario())
    assert events == []


def test_list_archived_sessions_keys_disk_rows_by_index_id(tmp_path: Path) -> None:
    """Disk archived rows must use the index key and keep existing metadata."""
    sdir = tmp_path / "sessions"
    (sdir / "arc-1").mkdir(parents=True)
    manager = SessionManager(sessions_dir=str(sdir))
    manager._load_index_for_dir = lambda _d: {  # type: ignore[method-assign]
        "arc-1": {"archived": True, "workspace": "D:/ws", "metadata": {"tag": "keep"}}
    }
    rows = manager.list_archived_sessions()
    assert [r["session_id"] for r in rows] == ["arc-1"]
    assert rows[0]["metadata"]["tag"] == "keep"
    assert rows[0]["metadata"]["workspace"] == "D:/ws"
    assert rows[0]["metadata"]["workspace_path"] == "D:/ws"


def test_shutdown_cancels_pending_debounce_without_sleep(tmp_path: Path) -> None:
    """Shutdown must not wait out the 2s debounce timer for sleeping saves."""
    import asyncio
    import time

    manager = SessionManager(sessions_dir=str(tmp_path / "sessions"))
    info = SessionInfo(
        session_id="shutdown-debounce",
        agent=SimpleNamespace(session=_FakeSession("normal")),
        sessions_dir=str(tmp_path / "sessions"),
    )
    manager._sessions[info.session_id] = info
    saved: list[str] = []

    async def _save(target: object) -> None:
        saved.append("saved")

    async def _noop_cancel(*args, **kwargs):
        return None

    manager._save_session_async = _save  # type: ignore[method-assign]
    manager._cancel_session_runtime = _noop_cancel  # type: ignore[method-assign]

    async def scenario() -> None:
        manager._schedule_save(info)
        start = time.monotonic()
        await manager.shutdown()
        assert time.monotonic() - start < 1.0

    asyncio.run(scenario())
    assert saved == ["saved"]


def test_cleanup_idle_evicts_parked_workspace_sessions(tmp_path: Path) -> None:
    """Idle sweep must cover parked workspace pools, not just the active pool."""
    import asyncio

    manager = SessionManager(sessions_dir=str(tmp_path / "sessions"), idle_timeout=1.0)
    info = SessionInfo(
        session_id="parked-idle",
        agent=SimpleNamespace(session=_FakeSession("workspace")),
        sessions_dir=str(tmp_path / "workspace-sessions"),
    )
    info.last_active = 0.0
    manager._dir_sessions[str(tmp_path / "workspace-sessions")] = {"parked-idle": info}
    saved: list[str] = []
    manager._save_session = lambda target: saved.append(target.session_id)  # type: ignore[method-assign]

    evicted = asyncio.run(manager.cleanup_idle())

    assert evicted == 1
    assert manager.get_live_session("parked-idle") is None
    assert saved == ["parked-idle"]
