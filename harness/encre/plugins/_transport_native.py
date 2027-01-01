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

__doc__ = """Native-sandbox child process helpers for :mod:`encre.plugins.transport`.

Owns environment preparation, the ``SandboxSession`` Popen adapter and the
spawn helper that confines plugin workers through the native core.
"""


import contextlib
import json
import threading
from pathlib import Path
from typing import Any

from encre.capabilities.process import TimeoutExpired
from encre.logging_config import get_logger

from ._transport_core import (
    _LineReader,
    _NativeStdin,
    _plugin_read_paths,
    _plugin_write_paths,
)

logger = get_logger("encre.plugins.transport.native")

__all__ = ["_NativeSandboxProcess", "_prepare_env", "_spawn_native_worker"]


def _prepare_env(
    extra: dict[str, str] | None = None,
    allow: list[str] | None = None,
) -> dict[str, str]:
    """Build the child-process environment via the Rust sandbox policy.

    Sensitive variables (TOKEN/KEY/SECRET/PASSWORD/CREDENTIAL) never cross
    the plugin boundary unless the plugin's effective ``resource/environment``
    grant lists them in *allow* — the filtering itself lives in the native
    core so every platform shares one implementation.
    """
    try:
        from encre import native_api as _native

        return dict(_native.plugin_sandbox_prepare_env(dict(extra or {}), list(allow or [])))
    except Exception as exc:
        # The native core is the authoritative filter; if it is somehow
        # unavailable, fail closed — spawn no child with a dirty environment.
        raise RuntimeError(f"plugin_sandbox_prepare_env unavailable: {exc}") from exc


class _NativeSandboxProcess:
    """Popen-compatible handle over a Rust ``SandboxSession``.

    All spawn-time confinement (Landlock plugin policy / macOS sandbox /
    Windows AppContainer + Job Object), environment filtering and resource
    limits are owned by Rust.  Python only writes/reads the protocol lines.
    """

    def __init__(self, session: Any, isolation: str) -> None:
        self._session = session
        self.isolation = isolation
        self._returncode: int | None = None
        self._stdout = _LineReader(session, "stdout")
        self._stderr = _LineReader(session, "stderr")
        self.stdin = _NativeStdin(session)

    @property
    def pid(self) -> int:
        return int(self._session.pid())

    @property
    def stdout(self) -> _LineReader:
        return self._stdout

    @property
    def stderr(self) -> _LineReader:
        return self._stderr

    def poll(self) -> int | None:
        if self._returncode is not None:
            return self._returncode
        try:
            code = self._session.wait(0)
        except Exception:
            return self._returncode
        if code is not None:
            self._returncode = int(code)
        return self._returncode

    def wait(self, timeout: float | None = None) -> int:
        if timeout is None:
            # The native API treats 0ms as "poll once"; loop bounded slices
            # for the Popen contract's blocking wait.
            while True:
                code = self._session.wait(1000)
                if code is not None:
                    break
        else:
            code = self._session.wait(max(0, int(timeout * 1000)))
            if code is None:
                raise TimeoutExpired(cmd="plugin-worker", timeout=timeout)
        self._returncode = int(code)
        return self._returncode

    def terminate(self) -> None:
        with contextlib.suppress(Exception):
            self._session.kill()
        self._returncode = -1

    def kill(self) -> None:
        self.terminate()

    def close(self) -> None:
        self.stdin.close()


def _spawn_native_worker(
    argv: list[str],
    cwd: str,
    env: dict[str, str],
    pkg_dir: Path,
    plugin_name: str,
    grants: dict[str, Any] | None,
    timeout: float = 120.0,
    limits_json: str | None = None,
) -> _NativeSandboxProcess | None:
    """Spawn through the native OS sandbox; ``None`` means unavailable/failed.

    Never falls back to an unisolated process itself: the caller decides
    whether isolation is mandatory (default, fail-closed) or explicitly
    allowed to run unisolated (``allow_unisolated=True``).
    """
    try:
        from encre import native_api as _native

        cls = getattr(_native, "SandboxSession", None)
        spawn = getattr(cls, "spawn_confined", None) if cls is not None else None
        if not callable(spawn):
            return None
        result: dict[str, Any] = {}
        result_lock = threading.Lock()

        def _spawn() -> None:
            try:
                value = spawn(
                    argv,
                    cwd,
                    env,
                    None,
                    _plugin_read_paths(pkg_dir, grants),
                    _plugin_write_paths(plugin_name, grants),
                    json.dumps(grants or {}, ensure_ascii=False),
                    limits_json,
                )
                with result_lock:
                    abandoned = bool(result.get("abandoned"))
                    if not abandoned:
                        result["value"] = value
                if abandoned:
                    # Caller already timed out: kill the child instead of
                    # leaking a confined process that nobody owns.
                    with contextlib.suppress(Exception):
                        value[0].kill()
            except BaseException as exc:
                with result_lock:
                    result["error"] = exc

        worker = threading.Thread(target=_spawn, name="native-sandbox-spawn", daemon=True)
        worker.start()
        worker.join(timeout=timeout)
        with result_lock:
            timed_out = "value" not in result and "error" not in result
            if timed_out:
                result["abandoned"] = True
        if timed_out:
            logger.warning(
                "Native plugin sandbox spawn timed out for '%s' after %.0fs; "
                "native confinement unavailable for this attempt",
                plugin_name,
                timeout,
            )
            return None
        if "error" in result:
            raise result["error"]
        session, level = result["value"]
        return _NativeSandboxProcess(session, str(level))
    except Exception as exc:
        logger.warning("Native plugin sandbox spawn failed for '%s': %s", plugin_name, exc)
        return None
