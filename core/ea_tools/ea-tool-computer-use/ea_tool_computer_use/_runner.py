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

"""Thin command runner for the ``agent-desktop`` executable.

``agent-desktop`` prints exactly one JSON envelope per invocation and keeps no
in-process state, so the plugin owns the session: every call passes
``--session <id>`` and the refs returned by ``snapshot`` stay valid only inside
that namespace.

Design rules enforced here:

* **Never a shell.**  On Windows a bare ``@ref`` argument is PowerShell's
  splatting operator, so a shell would silently drop it.  Arguments are always
  passed as an argv list.
* **One JSON envelope, one result.**  A non-JSON or ``ok: false`` response
  becomes a typed `AgentDesktopError` carrying upstream's
  ``disposition.retry`` verdict, so callers retry only when upstream says it is
  safe.
* **Bounded runtime.**  Every call has a timeout; the child is killed on
  expiry rather than leaked.

The runner is synchronous; `AgentDesktopRunner.run` offloads it to a worker
thread so an async harness does not block its event loop.  Process startup
dominates the cost (~150 ms), which is the accepted price of keeping the
native layer out of process.
"""

import asyncio
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from encre.pluginapi.process import DEVNULL, TimeoutExpired, create_subprocess_run

from ea_tool_computer_use._binary import installer
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

#: Default per-call timeout in seconds.  Snapshots on dense apps take longer
#: than actions, so callers override this for ``snapshot``/``wait``.
DEFAULT_TIMEOUT = 60.0

#: Return codes upstream documents besides plain success/failure.
EXIT_OK = 0


@dataclass(slots=True)
class Envelope:
    """One decoded ``agent-desktop`` response.

    ``data`` is left untyped because the engine returns a mapping for most
    commands (``snapshot``, ``click``, ``status``) but a bare list for the
    window/notification listings.
    """

    command: str = ""
    data: Any = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> Envelope:
        return cls(
            command=str(payload.get("command") or ""),
            data=payload.get("data") if payload.get("data") is not None else {},
            raw=payload,
        )


class AgentDesktopError(RuntimeError):
    """A structured failure reported by ``agent-desktop``.

    Attributes:
        code: Upstream error code (``STALE_REF``, ``AMBIGUOUS_TARGET``, ...).
        suggestion: Upstream's remediation hint, when provided.
        retry: ``"safe"`` when repeating the identical call is allowed.
        details: Structured detail payload (e.g. candidate window ids).
        command: The subcommand that failed.
        stdout: Raw stdout, useful when the envelope failed to parse.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str = "",
        suggestion: str = "",
        retry: str = "",
        details: Any = None,
        command: str = "",
        stdout: str = "",
    ) -> None:
        super().__init__(message)
        self.code = code
        self.suggestion = suggestion
        self.retry = retry
        self.details = details
        self.command = command
        self.stdout = stdout

    @property
    def retryable(self) -> bool:
        """Whether upstream marked an identical retry as safe."""
        return self.retry == "safe"

    def to_dict(self) -> dict[str, Any]:
        """Return a model-friendly dict for the tool result."""
        payload: dict[str, Any] = {"error": str(self), "code": self.code}
        if self.suggestion:
            payload["suggestion"] = self.suggestion
        if self.details is not None:
            payload["details"] = self.details
        payload["retryable"] = self.retryable
        return payload


class AgentDesktopRunner:
    """Runs ``agent-desktop`` subcommands for one session namespace."""

    def __init__(self, binary: Path | None = None, session: str = "") -> None:
        self._binary = binary
        self.session = session

    @property
    def binary(self) -> Path:
        """Resolve (and install on first use) the executable path."""
        if self._binary is None:
            self._binary = installer.ensure_binary()
        return self._binary

    def _argv(self, args: Sequence[str]) -> list[str]:
        argv = [str(self.binary)]
        if self.session:
            argv += ["--session", self.session]
        argv += [str(item) for item in args]
        return argv

    def run_sync(
        self,
        args: Sequence[str],
        *,
        timeout: float = DEFAULT_TIMEOUT,
        stdin_text: str | None = None,
    ) -> Envelope:
        """Run one subcommand and decode its envelope.

        Args:
            args: Subcommand and flags, e.g. ``["snapshot", "--app", "Finder"]``.
            timeout: Seconds before the child is killed.
            stdin_text: Payload piped to the child for the ``--stdin`` variants.
                Keeping text on stdin avoids argv length limits and Windows
                quoting problems with non-ASCII content.

        Returns:
            The decoded `Envelope`.

        Raises:
            AgentDesktopError: Upstream returned ``ok: false``, a malformed
                envelope, or the call timed out.
        """
        argv = self._argv(args)
        logger.debug("agent-desktop exec: %s", argv)
        # subprocess forbids passing both ``input`` and ``stdin``; pick one.
        pipe: dict[str, Any] = {"input": stdin_text} if stdin_text is not None else {"stdin": DEVNULL}
        try:
            completed = create_subprocess_run(
                argv,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                **pipe,
            )
        except TimeoutExpired as exc:
            raise AgentDesktopError(
                f"agent-desktop {args[0] if args else ''} timed out after {timeout:.0f}s",
                command=args[0] if args else "",
                retry="safe",
            ) from exc
        except OSError as exc:
            raise AgentDesktopError(
                f"cannot execute agent-desktop at {self.binary}: {exc}",
                command=args[0] if args else "",
            ) from exc

        stdout = completed.stdout or ""
        stderr = (completed.stderr or "").strip()
        payload = _decode(stdout)
        if payload is None:
            raise AgentDesktopError(
                f"agent-desktop returned no JSON envelope (exit {completed.returncode}): {(stderr or stdout).strip()[:400]}",
                command=args[0] if args else "",
                stdout=stdout,
            )

        if payload.get("ok"):
            return Envelope.from_payload(payload)

        error = payload.get("error") or {}
        disposition = error.get("disposition") or payload.get("disposition") or {}
        raise AgentDesktopError(
            str(error.get("message") or error.get("code") or "agent-desktop failed"),
            code=str(error.get("code") or ""),
            suggestion=str(error.get("suggestion") or ""),
            retry=str(disposition.get("retry") or ""),
            details=error.get("details"),
            command=str(payload.get("command") or (args[0] if args else "")),
            stdout=stdout,
        )

    async def run(
        self,
        args: Sequence[str],
        *,
        timeout: float = DEFAULT_TIMEOUT,
        stdin_text: str | None = None,
    ) -> Envelope:
        """Async wrapper around `run_sync` on a worker thread."""
        return await asyncio.to_thread(self.run_sync, args, timeout=timeout, stdin_text=stdin_text)


def _decode(stdout: str) -> dict[str, Any] | None:
    """Decode the last non-empty line of ``stdout`` as a JSON envelope."""
    for line in reversed([ln for ln in stdout.splitlines() if ln.strip()]):
        stripped = line.strip()
        if not stripped.startswith("{"):
            continue
        try:
            parsed = json.loads(stripped)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None
