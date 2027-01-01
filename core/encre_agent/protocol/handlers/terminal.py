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

__doc__ = """Terminal lifecycle handlers for the desktop's embedded terminal panel.

Mixed into ``EncreWSHandler`` to answer the terminal-related entries of that
handler's dispatch table: ``ClientTerminalListShells``, ``ClientBackgroundShellsList``,
``ClientTerminalSpawn``, ``ClientTerminalWrite``, ``ClientTerminalResize`` and
``ClientTerminalKill``.

This is the only domain handler that owns a live external process, so its
state model differs from the rest.  A spawned shell is an
``asyncio.subprocess.Process`` held in ``self._term_sessions`` under a
monotonically increasing id from ``self._term_seq``; the reader task streams
its output and is tracked in ``self._tasks``.  Output is never buffered
server-side beyond the frame in flight, so a long-lived shell cannot grow the
server's memory without bound.
Neither the session manager nor Encre Agent Core is involved -- this terminal
is a UI convenience, not agent infrastructure.

Data flow:
- stdin: ``ClientTerminalWrite`` -> ``proc.stdin.write`` + ``drain``.
- stdout: reader task -> ``decode_bytes`` -> ``terminal_data`` frames, one per
  4 KiB chunk read.

Public API:
- :class:`TerminalHandlers`
"""

import asyncio
import contextlib
import os
from typing import Any

from encre_agent.server.protocol import (
    ClientBackgroundShellsList,
    ClientTerminalKill,
    ClientTerminalListShells,
    ClientTerminalResize,
    ClientTerminalSpawn,
    ClientTerminalWrite,
)
from encre import (
    decode_bytes,
    default_shell_path,
    discover_shells,
    list_background_shells,
    shell_executable,
)


class TerminalHandlers:
    """Handlers for the embedded terminal's lifecycle messages.

    Mixed into ``EncreWSHandler``; the class itself is stateless.  All
    per-terminal state lives in ``self._term_sessions`` (owned by the composed
    handler) for the lifetime of the spawned process, with the id counter in
    ``self._term_seq`` and the reader tasks tracked in ``self._tasks``.

    Invariants:
    - Every id handed out is unique for the lifetime of the server process,
      since ``_term_seq`` is only ever incremented.
    - ``_term_sessions`` is pruned by the reader task's ``finally`` block when
      the process exits on its own, ``_h_terminal_kill``, and connection
      teardown.  A write or resize against a dead id must fail quietly rather
      than raise.
    - The reader task is the only writer to the connection for a given
      terminal, so its frames are ordered by construction.
    """

    async def _h_terminal_list_shells(self, ws: Any, msg: ClientTerminalListShells) -> None:
        """Report the shells that exist on this machine to the terminal panel.

        Args:
            ws: The connection to answer.
            msg: ``ClientTerminalListShells``; carries no payload.

        Returns:
            None.  Sends ``terminal_shells`` with the probed list.

        Note:
            The list comes from the harness process capability, which probes
            the live host (PATH, ``/etc/shells``, environment-derived install
            roots).  The product layer keeps no hardcoded shell list.
        """
        shells = [
            {
                "name": str(shell["name"]),
                "path": str(shell["path"]),
                "args": list(shell.get("args") or []),
            }
            for shell in discover_shells()
        ]
        await self._send(ws, "terminal_shells", shells=shells)

    async def _h_background_shells_list(
        self, ws: Any, msg: ClientBackgroundShellsList
    ) -> None:
        """Report running background terminals spawned by the terminal tool.

        Args:
            ws: The connection to answer.
            msg: ``ClientBackgroundShellsList`` with optional ``session_id``.

        Returns:
            None.  Sends ``background_shells`` with the session id and only the
            running shells tracked by the harness ``BackgroundShellManager``.
            Sidebar terminal tabs are separate UI processes and never match.
        """
        session_id = (msg.session_id or "").strip()
        shells = list_background_shells(
            session_id=session_id or None,
            running_only=True,
        )
        await self._send(
            ws,
            "background_shells",
            session_id=session_id,
            shells=shells,
        )

    async def _h_terminal_spawn(self, ws: Any, msg: ClientTerminalSpawn) -> None:
        """Start a shell subprocess and begin streaming its output.

        Args:
            ws: The connection that owns this terminal.
            msg: ``ClientTerminalSpawn`` with the optional ``shell`` and
                ``shell_args``; when omitted or ``auto`` the host-discovered
                default shell is used.

        Returns:
            None.  Sends ``terminal_spawned`` with the new terminal id, or an
            ``error`` frame with code ``terminal_error`` when the process
            cannot be created.

        Raises:
            Never.

        Note:
            ``stderr`` is merged into ``stdout`` so the panel renders one
            interleaved stream, which is what a real terminal shows.  The
            process is created with ``hidden_subprocess_kwargs()`` so it does
            not open a visible console window on Windows.  The id is allocated
            only after the process starts, so a failed spawn never burns a
            number.  The reader task is spawned last and tracked in
            ``self._tasks`` so it can be awaited or discarded on shutdown.
        """
        requested = (msg.shell or "").strip()
        try:
            from encre import config_store

            ui_settings = config_store.load_settings_file()
        except Exception:
            ui_settings = {}
        if not isinstance(ui_settings, dict):
            ui_settings = {}
        configured_shell = str(ui_settings.get("terminal_shell") or "auto").strip()
        if not requested or requested.lower() == "auto":
            if configured_shell and configured_shell.lower() != "auto":
                shell = shell_executable(configured_shell) or default_shell_path()
            else:
                shell = default_shell_path()
        else:
            shell = shell_executable(requested) or requested
        if not shell:
            await self._send(
                ws,
                "error",
                message="Terminal spawn failed: no available shell found on this system",
                code="terminal_error",
            )
            return
        shell_args = msg.shell_args or []
        # Resolve cwd per the settings panel's ``terminal_start_dir``:
        # - home (default): the user's home directory, matching the desktop
        #   terminal;
        # - workspace: the connection's active workspace directory, or the
        #   current session's files/ directory when no workspace is active.
        # Never fall back to the host data root as a generic shell cwd.
        start_dir = str(ui_settings.get("terminal_start_dir") or "home").strip().lower()
        workspace = str(getattr(self, "_workspace_path", "") or "").strip()
        if start_dir != "workspace":
            spawn_cwd = os.path.expanduser("~")
        elif workspace:
            if not os.path.isdir(workspace):
                await self._send(
                    ws,
                    "error",
                    message=f"Terminal spawn failed: workspace directory is missing: {workspace}",
                    code="terminal_error",
                )
                return
            spawn_cwd = workspace
        else:
            session_id = str(getattr(self, "_current_session_id", "") or "").strip()
            if not session_id:
                info = getattr(self, "_info", None)
                session_id = str(getattr(info, "session_id", "") or "").strip()
            if not session_id:
                ensure_session = getattr(self, "_get_or_create_session", None)
                if callable(ensure_session):
                    try:
                        info = ensure_session()
                        session_id = str(getattr(info, "session_id", "") or "").strip()
                    except Exception:
                        session_id = ""
            if not session_id:
                await self._send(
                    ws,
                    "error",
                    message="Terminal spawn failed: no active session for general mode",
                    code="terminal_error",
                )
                return
            try:
                from encre.capabilities.process.sandbox import get_session_files_dir

                spawn_cwd = str(await asyncio.to_thread(get_session_files_dir, session_id))
            except Exception as e:
                await self._send(
                    ws,
                    "error",
                    message=f"Terminal spawn failed: cannot prepare session files directory: {e}",
                    code="terminal_error",
                )
                return
        try:
            from encre import hidden_subprocess_kwargs
            term_kwargs = hidden_subprocess_kwargs()
            term_kwargs["cwd"] = spawn_cwd
            proc = await asyncio.create_subprocess_exec(
                shell, *shell_args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                **term_kwargs,
            )
        except Exception as e:
            await self._send(ws, "error", message=f"Terminal spawn failed: {e}", code="terminal_error")
            return
        tid = self._term_seq
        self._term_seq += 1
        term_info: dict[str, Any] = {"proc": proc}
        self._term_sessions[tid] = term_info
        await self._send(ws, "terminal_spawned", id=tid)

        # The reader runs for the life of the process.  It forwards decoded
        # 4 KiB chunks as they arrive so the panel does not wait for the
        # process to exit.
        async def _read_stdout(*, proc=proc, tid=tid):
            """Stream one spawned shell's stdout into the terminal panel.

            Runs for the whole life of the process, reading 4 KiB chunks and
            forwarding a decoded copy as a ``terminal_data`` frame immediately
            so the panel paints as the process writes rather than after it
            exits.

            Args:
                proc: The ``asyncio`` subprocess being drained; captured as a
                    keyword default so the closure cannot pick up a later
                    terminal's process.
                tid: The terminal id echoed in every frame.

            Returns:
                None.

            Note:
                Output is decoded with the lossy terminal decoder first and
                falls back to a latin-1 replace decode, so an undecodable byte
                sequence still renders instead of stalling the stream.  The
                ``finally`` clause pops the terminal from ``self._term_sessions``
                and sends one empty ``terminal_data`` frame as the EOF marker the
                panel uses to close the prompt.
            """
            try:
                while True:
                    data = await proc.stdout.read(4096)
                    if not data:
                        break
                    try:
                        decoded = decode_bytes(data)
                    except Exception:
                        decoded = data.decode("latin-1", errors="replace")
                    await self._send(ws, "terminal_data", id=tid, data=decoded)
            except Exception:
                pass
            finally:
                self._term_sessions.pop(tid, None)
                # The connection may close while the reader is unwinding; an
                # EOF marker is best-effort and must not surface as an
                # unhandled task exception.
                with contextlib.suppress(Exception):
                    await self._send(ws, "terminal_data", id=tid, data="")

        # Spawn the reader as a task so output decoding never blocks the
        # event loop; it is tracked so shutdown can await or discard it, and
        # discarded on completion so repeated spawns do not accumulate done
        # tasks for the lifetime of the connection.
        _t = asyncio.ensure_future(_read_stdout())
        self._track_task(_t, self._tasks)

    async def _h_terminal_write(self, ws: Any, msg: ClientTerminalWrite) -> None:
        """Send typed input to a running terminal.

        Args:
            ws: The connection to answer.
            msg: ``ClientTerminalWrite`` with the terminal ``id`` and the
                ``data`` to send.

        Returns:
            None.  Sends an ``error`` frame with code ``terminal_not_found``
            when the id is unknown.

        Raises:
            Never.

        Note:
            Writing to a closed stdin is swallowed rather than reported.  The
            terminal may be in the middle of exiting at exactly this moment,
            and surfacing that as an error would make normal typing flaky.
            The reader task announces an ended terminal separately by sending
            an empty ``terminal_data`` frame.
        """
        tinfo = self._term_sessions.get(msg.id)
        if tinfo is None:
            await self._send(ws, "error", message="Terminal not found", code="terminal_not_found")
            return
        proc = tinfo["proc"]
        if proc.stdin and not proc.stdin.is_closed():
            try:
                proc.stdin.write(msg.data.encode("utf-8", errors="replace"))
                await proc.stdin.drain()
            except Exception:
                pass

    async def _h_terminal_resize(self, ws: Any, msg: ClientTerminalResize) -> None:
        """Acknowledge a resize request but perform no work.

        The panel is served by a byte stream over a pipe rather than a real
        PTY, so there is no controlling terminal to inform about a new size.
        The message type stays wired in so the desktop can keep sending resize
        requests unchanged when the backend grows a PTY; the frame is simply
        ignored.

        Args:
            ws: The connection to answer.
            msg: ``ClientTerminalResize`` with the new dimensions.

        Returns:
            None.  No frame is sent.
        """
        pass

    async def _h_terminal_kill(self, ws: Any, msg: ClientTerminalKill) -> None:
        """Stop a terminal, escalating to a hard kill if it hangs.

        Args:
            ws: The connection to answer.
            msg: ``ClientTerminalKill`` with the terminal ``id``.

        Returns:
            None.  No frame is sent; the reader task announces termination on
            its own by emitting an empty ``terminal_data`` frame.

        Raises:
            Never.

        Note:
            The order is graceful first: ``terminate`` is given three seconds,
            and only if the process is still alive is ``kill`` used.  A shell
            that exits quickly on terminate is not disturbed further.  An id
            that is already gone is a no-op, since the reader task may have
            pruned the entry by the time the click arrives.  The entry is
            removed unconditionally at the end so a later write cannot find a
            dead process.
        """
        tinfo = self._term_sessions.get(msg.id)
        if tinfo is None:
            return
        proc = tinfo["proc"]
        if proc.returncode is None:
            try:
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), timeout=3)
                except TimeoutError:
                    proc.kill()
                    await proc.wait()
            except Exception:
                pass
        self._term_sessions.pop(msg.id, None)
