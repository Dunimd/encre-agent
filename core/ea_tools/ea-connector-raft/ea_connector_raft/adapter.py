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

__doc__ = """Raft external-agent adapter for Encre Agent's gateway layer.

Raft (https://raft.build/, docs https://docs.raft.build/) connects Encre to a
Raft server as an *external agent*. The official integration is a local
wake-channel bridge:

* Encre runs a loopback HTTP endpoint (``GET /health`` and ``POST /wake``) and
  spawns ``RAFT_PROFILE=<slug> raft agent bridge --wake-adapter wake-channel
  --wake-channel-endpoint <url>``
  (https://docs.raft.build/developers/sdk/external-agents/).
* The bridge holds the Raft device credential and forwards content-free wake
  hints to ``POST /wake``; message bodies never reach Encre through this path.
* The agent pulls messages itself with ``raft message check`` /
  ``raft message read`` and replies with ``raft message send``
  (https://docs.raft.build/developers/sdk/external-agents/wake-and-status/).

Wake hints are content-free by contract: :func:`_has_content_field` rejects a
payload carrying ``body``, ``content``, ``message``, ``text`` or similar keys
so the bridge cannot smuggle chat content into the agent through the wake
path. Inbound wakes are de-duplicated by event id, acknowledged immediately
with ``202``, and dispatched as a background task on the normal gateway
pipeline, so ``BasePlatformAdapter.handle_message`` performs per-session
queuing and durable pending-message handling instead of the HTTP handler
blocking for an entire agent turn.

Outbound :meth:`RaftAdapter.send` is a no-op on purpose: replies are written by
the agent through the ``raft`` CLI, which owns the Raft credential and cursor
state.

Configuration lives in ``config.yaml`` under ``platforms.raft.extra``
(``host``, ``port``, ``path``, ``bridge_token``, ``profile``,
``expected_agent``, ``runtime_session``, ``max_body_bytes``) with
``RAFT_PROFILE`` / ``RAFT_EXPECTED_AGENT_ID`` environment fallback. The bridge
child process receives a scrubbed environment (no gateway/provider secrets)
plus ``RAFT_PROFILE``, ``RAFT_CHANNEL_TOKEN`` and optionally
``RAFT_EXPECTED_AGENT_ID``.

Public API
----------
``RaftAdapter``                 the adapter registered for platform ``raft``
``check_raft_requirements``     dependency probe (``raft`` CLI on PATH)
``_is_connected``               config-presence probe
``interactive_setup``           ``encre gateway setup`` wizard
``_build_adapter``              registry factory
"""


import asyncio
import hmac
import json
import os
import secrets
import shutil
import time
import uuid
from typing import Any, Dict, List, Optional

from aiohttp import web

from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageEvent,
    MessageType,
    SendResult,
)
from encre.pluginapi.system import (
    get_env_value,
    print_header,
    print_info,
    print_success,
    print_warning,
    prompt,
    prompt_yes_no,
    save_env_value,
)

from encre_agent.gateway.platforms.connector_common import BasePlatformConnector
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

DEFAULT_HOST = "127.0.0.1"

DEFAULT_PORT = 0

DEFAULT_PATH = "/wake"

DEFAULT_RUNTIME_SESSION = "default"

DEFAULT_MAX_BODY_BYTES = 16_384

#: Shared-secret header between the bridge child and the local wake endpoint.
BRIDGE_TOKEN_HEADER = "x-raft-bridge-token"

#: Wake hints may repeat (the Raft docs require idempotent handling); identical
#: event ids within this window are acknowledged without starting a second turn.
WAKE_DEDUP_TTL_SECONDS = 300.0

WAKE_DEDUP_MAX_SIZE = 512

BRIDGE_RESTART_BACKOFF_SECONDS = (2, 5, 10, 30, 60)

#: Environment variables the bridge child may inherit. Everything else (API
#: keys, gateway tokens, Encre settings) is stripped.
_BRIDGE_ENV_ALLOWLIST = (
    "PATH",
    "PATHEXT",
    "SystemRoot",
    "ComSpec",
    "HOME",
    "USERPROFILE",
    "APPDATA",
    "LOCALAPPDATA",
    "TEMP",
    "TMP",
    "TMPDIR",
    "XDG_CONFIG_HOME",
    "XDG_CACHE_HOME",
    "XDG_DATA_HOME",
    "LANG",
    "LC_ALL",
    "TERM",
)

_CONTENT_FIELD_NAMES = {
    "body",
    "content",
    "message",
    "messages",
    "preview",
    "snippet",
    "text",
}


def check_raft_requirements() -> bool:
    """Report whether the ``raft`` CLI is available on ``PATH``.

    ``aiohttp`` is imported at module import time and declared in
    ``pyproject.toml``; the CLI is required to spawn the bridge and for the
    agent's own ``raft`` commands.

    Returns:
        ``True`` when ``raft`` resolves on ``PATH``.
    """
    return shutil.which("raft") is not None


def _path_value(value: Any) -> str:
    """Normalize a configured wake path into an absolute URL path."""
    path = str(value or DEFAULT_PATH).strip() or DEFAULT_PATH
    if not path.startswith("/"):
        path = f"/{path}"
    return path


def _has_content_field(value: Any) -> bool:
    """Recursively detect chat-content fields inside a wake payload."""
    if isinstance(value, dict):
        for key, nested in value.items():
            if str(key).strip().lower() in _CONTENT_FIELD_NAMES:
                return True
            if _has_content_field(nested):
                return True
    elif isinstance(value, list):
        return any(_has_content_field(item) for item in value)
    return False


def _wake_delivery_id(payload: Dict[str, Any]) -> str:
    """Extract a stable event id from a wake payload, or generate one."""
    for key in (
        "eventId",
        "attemptId",
        "messageId",
        "delivery_id",
        "wake_id",
        "id",
    ):
        value = payload.get(key)
        if value:
            return str(value)
    return uuid.uuid4().hex


class RaftAdapter(BasePlatformConnector, BasePlatformAdapter):
    """Local wake-channel endpoint and bridge supervisor for Raft."""

    SUPPORTS_MESSAGE_EDITING = False

    def __init__(self, config: PlatformConfig):
        """Bind the adapter to its config without opening any socket."""
        super().__init__(config, Platform.RAFT)

        extra = config.extra or {}

        self._host: str = str(extra.get("host") or DEFAULT_HOST)

        self._port: int = int(extra.get("port", DEFAULT_PORT))

        self._path: str = _path_value(extra.get("path", DEFAULT_PATH))

        self._bridge_token: str = str(extra.get("bridge_token") or "")

        self._profile: str = str(extra.get("profile") or os.getenv("RAFT_PROFILE", "") or "").strip()

        self._expected_agent: str = str(extra.get("expected_agent") or os.getenv("RAFT_EXPECTED_AGENT_ID", "") or "").strip()

        self._runtime_session: str = str(extra.get("runtime_session", DEFAULT_RUNTIME_SESSION) or DEFAULT_RUNTIME_SESSION)

        self._max_body_bytes: int = max(1, int(extra.get("max_body_bytes", DEFAULT_MAX_BODY_BYTES)))

        self._runner: Optional[web.AppRunner] = None

        self._bridge_process: Optional[asyncio.subprocess.Process] = None

        self._bridge_task: Optional[asyncio.Task] = None

        self._bridge_stopping = False

        self._seen_wakes: Dict[str, float] = {}

    @property
    def authorization_is_upstream(self) -> bool:
        """Wake requests are authenticated by the per-session bridge token."""
        return True

    @property
    def runtime_session(self) -> str:
        """Chat id that wake-injected messages are attributed to."""
        return self._runtime_session

    # -- Connection lifecycle -----------------------------------------------

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Bind the local wake server and start supervising the bridge child."""
        if self._runner is not None:
            return True

        if not self._bridge_token:
            self._bridge_token = secrets.token_hex(32)
            logger.info("Auto-generated bridge token")

        self._bridge_stopping = False
        self._running = True

        app = web.Application(client_max_size=self._max_body_bytes)
        app.router.add_get("/health", self._handle_health)
        app.router.add_post(self._path, self._handle_wake)

        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, self._host, self._port)
        try:
            await site.start()
        except OSError as exc:
            await runner.cleanup()
            self._running = False
            logger.error(
                "Could not bind %s:%d: %s. Set a different platforms.raft.extra.host/port.",
                self._host,
                self._port,
                exc,
            )
            return False

        self._runner = runner
        bound_port = self._port
        server = getattr(site, "_server", None)
        if bound_port == 0 and server is not None and getattr(server, "sockets", None):
            bound_port = server.sockets[0].getsockname()[1]

        self._mark_connected()
        logger.info("Wake endpoint listening on %s:%d%s", self._host, bound_port, self._path)

        self._bridge_task = self._spawn_task(self._bridge_loop(bound_port), name="raft-bridge")
        return True

    async def disconnect(self) -> None:
        """Stop the bridge and background tasks, then tear down the server."""
        self._running = False
        self._bridge_stopping = True

        await self._stop_bridge()
        if self._bridge_task is not None:
            self._bridge_task.cancel()
            try:
                await self._bridge_task
            except asyncio.CancelledError:
                pass
            self._bridge_task = None

        await self._cancel_background_tasks()

        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None

        self._seen_wakes.clear()
        self._mark_disconnected()
        logger.info("Disconnected")

    # -- Bridge child process -----------------------------------------------

    def _build_bridge_env(self) -> Dict[str, str]:
        """Return a scrubbed environment for the bridge child process."""
        env = {key: os.environ[key] for key in _BRIDGE_ENV_ALLOWLIST if key in os.environ}
        if self._profile:
            env["RAFT_PROFILE"] = self._profile
        if self._expected_agent:
            env["RAFT_EXPECTED_AGENT_ID"] = self._expected_agent
        env["RAFT_CHANNEL_TOKEN"] = self._bridge_token
        return env

    async def _bridge_loop(self, port: int) -> None:
        """Spawn the bridge, restart it with backoff when it exits unexpectedly."""
        backoff_idx = 0
        while self._running and not self._bridge_stopping:
            proc = await self._start_bridge(port)
            if proc is None:
                return
            self._bridge_process = proc
            started_at = time.monotonic()
            try:
                returncode = await proc.wait()
            except asyncio.CancelledError:
                raise
            finally:
                if self._bridge_process is proc:
                    self._bridge_process = None
            if self._bridge_stopping or not self._running:
                return
            if time.monotonic() - started_at >= 60.0:
                backoff_idx = 0
            delay = BRIDGE_RESTART_BACKOFF_SECONDS[min(backoff_idx, len(BRIDGE_RESTART_BACKOFF_SECONDS) - 1)]
            logger.warning("Bridge exited with code %s; restarting in %.0fs", returncode, delay)
            await asyncio.sleep(delay)
            backoff_idx += 1

    async def _start_bridge(self, port: int) -> Optional[asyncio.subprocess.Process]:
        """Launch ``raft agent bridge`` pointed at the local wake endpoint."""
        raft_bin = shutil.which("raft")
        if not raft_bin:
            logger.warning("raft CLI not found in PATH; bridge not spawned (wake endpoint still serves)")
            return None
        if not self._profile:
            logger.warning("RAFT_PROFILE not set; bridge not spawned (wake endpoint still serves)")
            return None

        endpoint = f"http://{self._host}:{port}{self._path}"
        cmd: List[str] = [
            raft_bin,
            "agent",
            "bridge",
            "--wake-adapter",
            "wake-channel",
            "--wake-channel-endpoint",
            endpoint,
        ]
        if self._expected_agent:
            cmd.extend(["--expected-agent", self._expected_agent])

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                env=self._build_bridge_env(),
            )
            logger.info("Spawned bridge pid=%s profile=%s endpoint=%s", proc.pid, self._profile, endpoint)
            return proc
        except (FileNotFoundError, OSError) as exc:
            logger.error("Failed to spawn bridge: %s", exc)
            return None

    async def _stop_bridge(self) -> None:
        """Terminate the current bridge process, escalating to kill."""
        proc = self._bridge_process
        if proc is None:
            return
        self._bridge_process = None
        if proc.returncode is not None:
            return
        try:
            proc.terminate()
            await asyncio.wait_for(proc.wait(), timeout=5)
            logger.info("Bridge process terminated (pid=%s)", proc.pid)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            logger.warning("Bridge process killed after timeout (pid=%s)", proc.pid)
        except ProcessLookupError:
            pass
        except Exception:
            logger.exception("Error stopping bridge")

    # -- Outbound messaging -------------------------------------------------

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """No-op outbound hook: the agent replies through the ``raft`` CLI.

        Raft delivery needs the agent credential and message cursor held by
        the CLI, so the adapter must not duplicate the agent's own
        ``raft message send`` call.
        """
        logger.debug("adapter send is a no-op; agent replies via raft CLI")
        return SendResult(success=True)

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Describe a Raft chat without contacting the Raft server."""
        return {"name": f"raft/{chat_id}", "type": "raft"}

    # -- HTTP handlers ------------------------------------------------------

    async def _handle_health(self, request: "web.Request") -> "web.Response":
        """``GET /health`` -- unauthenticated liveness probe."""
        return web.json_response(
            {
                "status": "ok",
                "platform": "raft",
                "runtimeSession": self._runtime_session,
            }
        )

    async def _handle_wake(self, request: "web.Request") -> "web.Response":
        """``POST <path>`` -- accept a content-free wake hint from the bridge."""
        if not self._validate_bridge_token(request.headers.get(BRIDGE_TOKEN_HEADER, "")):
            return web.json_response({"ok": False, "error": "unauthorized"}, status=401)

        content_length = request.content_length or 0
        if content_length > self._max_body_bytes:
            return web.json_response({"ok": False, "error": "payload_too_large"}, status=413)

        try:
            raw_body = await request.read()
        except web.HTTPRequestEntityTooLarge:
            return web.json_response({"ok": False, "error": "payload_too_large"}, status=413)
        except Exception:
            return web.json_response({"ok": False, "error": "bad_request"}, status=400)

        if len(raw_body) > self._max_body_bytes:
            return web.json_response({"ok": False, "error": "payload_too_large"}, status=413)

        payload: Dict[str, Any] = {}
        if raw_body.strip():
            try:
                parsed = json.loads(raw_body)
            except json.JSONDecodeError:
                return web.json_response({"ok": False, "error": "invalid_json"}, status=400)
            if not isinstance(parsed, dict):
                return web.json_response({"ok": False, "error": "invalid_payload"}, status=400)
            payload = parsed

        if _has_content_field(payload):
            return web.json_response({"ok": False, "error": "content_not_allowed"}, status=400)

        accepted = await self._accept_wake(payload)
        if not accepted:
            return web.json_response(
                {
                    "ok": False,
                    "error": "not_ready",
                    "runtimeSession": self._runtime_session,
                },
                status=503,
                headers={"Retry-After": "1"},
            )

        return web.json_response(
            {
                "ok": True,
                "runtimeSession": self._runtime_session,
            },
            status=202,
        )

    def _validate_bridge_token(self, token: str) -> bool:
        """Constant-time check of the bridge's shared secret."""
        if not self._bridge_token or not token:
            return False
        return hmac.compare_digest(token.encode(), self._bridge_token.encode())

    def _is_duplicate_wake(self, delivery_id: str) -> bool:
        """Record a wake id and report whether it was already seen recently."""
        now = time.time()
        if len(self._seen_wakes) > WAKE_DEDUP_MAX_SIZE:
            cutoff = now - WAKE_DEDUP_TTL_SECONDS
            self._seen_wakes = {k: v for k, v in self._seen_wakes.items() if v > cutoff}
        if delivery_id in self._seen_wakes:
            return True
        self._seen_wakes[delivery_id] = now
        return False

    async def _accept_wake(self, payload: Dict[str, Any]) -> bool:
        """Schedule a wake event on the gateway pipeline without blocking."""
        if self._message_handler is None:
            logger.warning("Wake received before gateway message handler was attached")
            return False

        delivery_id = _wake_delivery_id(payload)
        if self._is_duplicate_wake(delivery_id):
            logger.debug("Duplicate wake %s acknowledged without a new turn", delivery_id)
            return True

        source = self.build_source(
            chat_id=self._runtime_session,
            chat_name="Raft channel",
            chat_type="dm",
            user_id="raft-bridge",
            user_name="Raft Bridge",
        )

        event = MessageEvent(
            text=self._wake_prompt(),
            message_type=MessageType.TEXT,
            source=source,
            raw_message=payload,
            message_id=delivery_id,
        )

        task = self._spawn_task(self.handle_message(event), name=f"raft-wake-{delivery_id}")
        if task is None:
            self._seen_wakes.pop(delivery_id, None)
            return False
        return True

    @staticmethod
    def _wake_prompt() -> str:
        """Build the content-free prompt injected for a wake hint."""
        return (
            "Raft wake hint received. New Raft messages or events may be pending. "
            "Use the Raft CLI (`raft message check` to pull pending messages, "
            "`raft message read --target <target>` to read a conversation, and "
            "`raft message send` to reply) to read and answer them."
        )


def _is_connected(config: PlatformConfig) -> bool:
    """Report whether Raft is configured, without opening a socket."""
    extra = config.extra or {}
    return bool(extra.get("bridge_token") or extra.get("profile") or os.getenv("RAFT_PROFILE"))


def interactive_setup() -> None:
    """Interactive ``encre gateway setup`` flow for the Raft platform."""
    print_header("Raft")

    existing_profile = get_env_value("RAFT_PROFILE")

    if existing_profile:
        print_info(f"Raft: already configured (profile: {existing_profile})")
        if not prompt_yes_no("Reconfigure Raft?", False):
            print_info(f"Keeping RAFT_PROFILE={existing_profile}.")
            return

    print_info("Connect Encre Agent to Raft as an external agent.")
    print_info("Create the External Agent in Raft, install the Raft CLI, then log in:")
    print_info("  raft agent login --server <server-url> --agent <agent-id> --profile-slug <slug>")
    print_info("Or approve in a browser on another machine:")
    print_info("  raft agent login start --server <server-url> --agent <agent-id> --profile-slug <slug>")
    print_info("  raft agent login wait --server <server-url> --agent <agent-id> --device-code <code> --profile-slug <slug>")
    print()

    profile = prompt("Raft profile slug", default=existing_profile or "")
    if not profile:
        print_warning("Raft profile slug is required; skipping Raft setup")
        return

    save_env_value("RAFT_PROFILE", profile.strip())
    print()
    print_success("Raft configuration saved")


def _build_adapter(config):
    """Registry factory for :class:`RaftAdapter`."""
    return RaftAdapter(config)
