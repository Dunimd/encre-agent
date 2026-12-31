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

"""Photon Spectrum (iMessage) platform adapter for Encre.

This adapter talks to the official Photon Stable (1.0 / Spectrum) runtime. The
Stable runtime is the TypeScript ``spectrum-ts`` SDK, which holds the long-lived
gRPC subscription to Spectrum Cloud for both inbound and outbound traffic; the
official HTTP APIs are management-plane only (Dashboard and Spectrum project
APIs). This adapter therefore drives ``spectrum-ts`` through a supervised Node
sidecar (``sidecar/index.mjs``).

Inbound:
    ``Spectrum.messages`` is a long-lived gRPC stream. The sidecar serializes
    each inbound message into a normalized JSON event and streams it to this
    adapter over loopback ``GET /inbound`` (NDJSON). A background task consumes
    that stream, dedupes on ``messageId``, and dispatches a ``MessageEvent`` to
    the gateway via ``BasePlatformAdapter.handle_message``. No webhook, no
    public URL, no signing secret.

Outbound:
    ``send`` / ``edit_message`` / ``send_typing`` / attachment sends and
    reactions are loopback POSTs to the sidecar's control endpoints,
    authenticated with a shared bearer token (``X-Encre-Sidecar-Token``).
    Outbound media goes through spectrum-ts' ``attachment()`` / ``voice()``
    content builders via the sidecar's ``/send-attachment`` endpoint.
"""

import asyncio
import base64
import json
import mimetypes
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.encoding import decode_bytes
from encre.pluginapi.fs import makedirs, write_text
from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageEvent,
    MessageType,
    ProcessingOutcome,
    SendResult,
    cache_audio_from_bytes,
    cache_document_from_bytes,
    cache_image_from_bytes,
    cache_image_from_url,
    classify_send_error,
    strip_markdown,
    validate_media_delivery_path,
)
from encre.pluginapi.system import (
    encrypt,
    get_data_dir,
    get_env_value,
    read_json,
    windows_hide_flags,
)

from .auth import load_project_credentials
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Photon sidecar constants and iMessage message limits.
# ---------------------------------------------------------------------------

_DEFAULT_SIDECAR_PORT = 8789
_DEFAULT_SIDECAR_BIND = "127.0.0.1"

# Photon iMessage messages have no documented size limit on the SDK side, but
# the underlying iMessage protocol caps practical message size at about 16 KB.
# Keep a conservative cap matching the BlueBubbles adapter.
_MAX_MESSAGE_LENGTH = 8000

# Dedup parameters: the gRPC stream is at-least-once and a sidecar reconnect can
# replay events, so retain 4k ids for about 48 hours.
_DEDUP_MAX_SIZE = 4000
_DEDUP_WINDOW_SECONDS = 48 * 3600

_SIDECAR_DIR = Path(__file__).parent / "sidecar"

# Cap on the automatic ``npm install`` of the sidecar's spectrum-ts dependency.
_NPM_INSTALL_TIMEOUT = 600
_SIDECAR_STARTUP_TIMEOUT = 20.0
_HEALTH_CHECK_INTERVAL = 15.0
_HEALTH_FAILURE_LIMIT = 4

# Minimum interval (seconds) between typing-indicator calls for the same chat.
_TYPING_COOLDOWN_SECONDS = 5.0

# Group-chat wake words used when ``require_mention`` is on. Group messages are
# dropped unless they match one of these patterns, matching the BlueBubbles
# iMessage adapter behavior and defaults so both iMessage adapters gate group
# chats the same way.
_DEFAULT_MENTION_PATTERNS = [
    r"(?<![\w@])@?encre\s+agent\b[,:\-]?",
    r"(?<![\w@])@?encre\b[,:\-]?",
]


# ---------------------------------------------------------------------------
# Module-level helpers shared with check_fn, sidecar management, and standalone
# send.
# ---------------------------------------------------------------------------


def _coerce_port(value: Any, default: int) -> int:
    """Coerce a loosely typed port value to ``int``, defaulting on failure.

    Args:
        value: Raw port value from config extra or an environment variable.
        default: Port returned when ``value`` is ``None`` or not int-coercible.

    Returns:
        The coerced port number, or ``default`` when coercion fails.
    """

    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _sidecar_runtime_dir() -> Path:
    """Writable runtime directory for the sidecar entry script and node_modules.

    The plugin package directory is often read-only (site-packages or a
    packaged build), so the bundled sidecar files are copied here and
    ``npm install`` writes ``node_modules`` alongside them under the Encre data
    directory.

    Returns:
        The sidecar runtime directory path.
    """

    return Path(get_data_dir()) / "gateway" / "connectors" / "photon" / "sidecar"


def _sidecar_state_path() -> Path:
    """Return the encrypted shared state file used by standalone senders."""

    return _sidecar_runtime_dir() / "sidecar-state.json"


def _read_sidecar_state() -> Dict[str, Any]:
    """Read the published sidecar connection state (port, bind, token, pid).

    Returns:
        The decoded state dict, or ``{}`` when the file is missing/corrupt.
    """

    path = _sidecar_state_path()
    if not path.exists():
        return {}
    try:
        data = read_json(path, default={})
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_sidecar_state(*, port: int, bind: str, token: str, pid: Optional[int]) -> None:
    """Persist the running sidecar's address and token for out-of-process use.

    The payload is encrypted through ``encrypt`` before being written with the
    plain sandbox-aware text writer (which does not encrypt again).
    """

    try:
        runtime_dir = _sidecar_runtime_dir()
        makedirs(runtime_dir)
        payload = {
            "port": port,
            "bind": bind,
            "token": token,
            "pid": pid,
            "updated_at": int(time.time()),
        }
        path = _sidecar_state_path()
        write_text(path, encrypt(json.dumps(payload)))
        if sys.platform != "win32":
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
    except Exception as exc:
        logger.warning("could not publish sidecar state: %s", exc)


def _clear_sidecar_state(expected_pid: Optional[int]) -> None:
    """Remove the shared sidecar state file if it belongs to ``expected_pid``."""

    path = _sidecar_state_path()
    if not path.exists():
        return
    state = _read_sidecar_state()
    stored_pid = state.get("pid")
    if expected_pid is not None and stored_pid not in (None, expected_pid):
        return
    try:
        path.unlink()
    except OSError:
        pass


def _sync_sidecar_files(runtime_dir: Path) -> None:
    """Copy the bundled sidecar entry script and manifest into ``runtime_dir``.

    Files are rewritten only when their contents differ, so a plugin upgrade
    updates the runtime copy while an unchanged restart touches nothing.
    """

    makedirs(runtime_dir)
    for filename in ("index.mjs", "package.json"):
        source = _SIDECAR_DIR / filename
        if not source.is_file():
            raise RuntimeError(f"bundled Photon sidecar file is missing: {source}")
        try:
            source_text = source.read_text(encoding="utf-8")
        except OSError as exc:
            raise RuntimeError(f"could not read bundled Photon sidecar file {source}: {exc}") from exc
        target = runtime_dir / filename
        try:
            if target.is_file() and target.read_text(encoding="utf-8") == source_text:
                continue
        except OSError:
            pass
        write_text(target, source_text)


def _declared_sidecar_spec(runtime_dir: Path) -> str:
    """Return the declared ``spectrum-ts`` dependency spec from package.json."""

    package = runtime_dir / "package.json"
    try:
        data = json.loads(package.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    deps = data.get("dependencies") if isinstance(data, dict) else None
    if not isinstance(deps, dict):
        return ""
    return str(deps.get("spectrum-ts") or "")


def _installed_sidecar_version(runtime_dir: Path) -> Optional[str]:
    """Return the installed ``spectrum-ts`` version, or ``None`` when absent."""

    package = runtime_dir / "node_modules" / "spectrum-ts" / "package.json"
    if not package.is_file():
        return None
    try:
        data = json.loads(package.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    version = data.get("version") if isinstance(data, dict) else None
    return str(version) if version else None


def _parse_version(value: str) -> Optional[Tuple[int, int, int]]:
    """Parse a leading ``major.minor.patch`` triple from a version string."""

    match = re.match(r"^\s*[v=]?(\d+)\.(\d+)\.(\d+)", value or "")
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def _version_satisfies(installed: str, spec: str) -> bool:
    """Check ``installed`` against a ``^``, ``~``, or exact semver spec."""

    inst = _parse_version(installed)
    spec = (spec or "").strip()
    if inst is None or not spec:
        return False

    if spec.startswith("^"):
        base = _parse_version(spec[1:])
        if base is None or inst < base:
            return False
        if base[0] > 0:
            return inst[0] == base[0]
        if base[1] > 0:
            return inst[0] == 0 and inst[1] == base[1]
        return inst == base

    if spec.startswith("~"):
        base = _parse_version(spec[1:])
        if base is None or inst < base:
            return False
        return inst[0] == base[0] and inst[1] == base[1]

    base = _parse_version(spec)
    return base is not None and inst == base


def _sidecar_deps_ready(runtime_dir: Path) -> bool:
    """Return whether ``spectrum-ts`` is installed and satisfies the declared spec."""

    declared = _declared_sidecar_spec(runtime_dir)
    installed = _installed_sidecar_version(runtime_dir)
    return bool(declared and installed and _version_satisfies(installed, declared))


def _install_sidecar_deps(runtime_dir: Path) -> None:
    """Install the sidecar's ``spectrum-ts`` dependency with ``npm`` (blocking).

    Runs off the event loop through ``asyncio.to_thread``. Raises a descriptive
    ``RuntimeError`` when npm is missing, fails, or times out.
    """

    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("npm is required to install the Photon sidecar dependency (spectrum-ts); install Node.js with npm")

    try:
        result = subprocess.run(  # noqa: S603
            [npm, "install", "--no-audit", "--no-fund", "--omit=dev"],
            cwd=str(runtime_dir),
            capture_output=True,
            text=True,
            check=False,
            timeout=_NPM_INSTALL_TIMEOUT,
            creationflags=windows_hide_flags(),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"npm install timed out after {_NPM_INSTALL_TIMEOUT}s") from exc
    except OSError as exc:
        raise RuntimeError(f"failed to run npm install: {exc}") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()[-1000:]
        raise RuntimeError(f"npm install failed (exit {result.returncode}): {detail}")

    if not _sidecar_deps_ready(runtime_dir):
        declared = _declared_sidecar_spec(runtime_dir)
        raise RuntimeError(f"npm install completed but spectrum-ts does not satisfy {declared!r}")


def check_requirements() -> bool:
    """Return True when Node can run the sidecar and its dependency can be satisfied."""

    if not (_SIDECAR_DIR / "index.mjs").is_file() or not (_SIDECAR_DIR / "package.json").is_file():
        return False

    node_bin = os.getenv("PHOTON_NODE_BIN") or "node"
    if not shutil.which(node_bin):
        return False

    try:
        runtime_dir = _sidecar_runtime_dir()
    except Exception:
        return False

    if _sidecar_deps_ready(runtime_dir):
        return True

    # The first connect installs spectrum-ts automatically when npm is present.
    return bool(shutil.which("npm"))


def _resolve_project_credentials(extra: Optional[Dict[str, Any]] = None) -> Tuple[str, str]:
    """Resolve ``(project_id, project_secret)`` from env, config extra, or auth.json.

    Precedence is ``config.extra`` -> env store -> the on-disk credential store,
    used identically by ``validate_config`` and adapter construction.
    """

    extra = extra or {}
    stored_id, stored_sec = load_project_credentials()
    project_id = extra.get("project_id") or get_env_value("PHOTON_PROJECT_ID") or stored_id or ""
    project_secret = extra.get("project_secret") or get_env_value("PHOTON_PROJECT_SECRET") or stored_sec or ""
    return str(project_id), str(project_secret)


def validate_config(cfg: PlatformConfig) -> bool:
    """Report whether Photon project credentials are resolvable for ``cfg``.

    Args:
        cfg: Platform config under test.

    Returns:
        True when both a project id and a project secret can be resolved from
        any source, False otherwise.
    """

    project_id, project_secret = _resolve_project_credentials(cfg.extra or {})
    return bool(project_id and project_secret)


def is_connected(cfg: PlatformConfig) -> bool:
    """Module-level connectivity probe used by gateway status.

    Spectrum Cloud re-authenticates from the project secret on every connect,
    so credential resolvability is the strongest offline signal available
    without constructing an adapter.

    Args:
        cfg: Platform config under test.

    Returns:
        True when `validate_config` finds complete credentials.
    """

    return validate_config(cfg)


def _env_enablement() -> Optional[dict]:
    """Seed PlatformConfig.extra from env so env-only setups appear in status.

    The special ``home_channel`` key is handled by the core plugin hook and
    becomes a proper ``HomeChannel`` on ``PlatformConfig``.
    """

    project_id, project_secret = load_project_credentials()
    if not (project_id and project_secret):
        return None

    seed: dict = {"project_id": project_id, "project_secret": project_secret}
    home = (os.getenv("PHOTON_HOME_CHANNEL") or "").strip()
    if home:
        seed["home_channel"] = {
            "chat_id": home,
            "name": os.getenv("PHOTON_HOME_CHANNEL_NAME", "Home"),
        }
    return seed


def _markdown_enabled() -> bool:
    """Send agent replies as markdown (spectrum-ts ``markdown()`` builder).

    iMessage renders markdown natively; other Spectrum platforms degrade to
    readable plain text. ``PHOTON_MARKDOWN=false`` is the kill-switch back to
    stripped plain text.
    """

    return os.getenv("PHOTON_MARKDOWN", "true").strip().lower() not in {
        "false",
        "0",
        "no",
    }


# ---------------------------------------------------------------------------
# PhotonAdapter implementation.
# ---------------------------------------------------------------------------


class PhotonAdapter(BasePlatformAdapter):
    """Bidirectional bridge to Photon Spectrum via the Node spectrum-ts sidecar.

    Inbound: consume the sidecar's ``/inbound`` gRPC stream.
    Outbound: loopback POSTs to the sidecar's control channel.
    """

    MAX_MESSAGE_LENGTH = _MAX_MESSAGE_LENGTH
    max_message_length = _MAX_MESSAGE_LENGTH
    SUPPORTS_MESSAGE_EDITING = True

    _SENT_IDS_MAX = 1000
    _LAST_INBOUND_CHATS_MAX = 200
    _DM_CHAT_GUID_RE = re.compile(r"^any;-;(\+\d{6,})$")

    def __init__(self, config: PlatformConfig):
        """Configure credentials, sidecar settings, and runtime state.

        Credential precedence is env -> ``config.extra`` -> the on-disk store,
        so env-only and config-file installs behave identically. The sidecar is
        only described here (port, bind address, bearer token, autostart flag,
        Node binary) and is spawned later by `connect`.

        The bearer token is generated randomly when unset.

        Args:
            config: The platform config slice for this adapter.

        Note:
            Group-mention gating reads ``config.extra`` before
            ``PHOTON_REQUIRE_MENTION``, matching the BlueBubbles iMessage
            channel so the two gate group chats identically.
        """

        super().__init__(config, Platform("photon"))

        extra = config.extra or {}
        self._project_id, self._project_secret = _resolve_project_credentials(extra)

        self._sidecar_port = _coerce_port(
            extra.get("sidecar_port") or os.getenv("PHOTON_SIDECAR_PORT"),
            _DEFAULT_SIDECAR_PORT,
        )
        self._sidecar_bind = _DEFAULT_SIDECAR_BIND
        self._sidecar_token = os.getenv("PHOTON_SIDECAR_TOKEN") or secrets.token_hex(16)
        self._autostart_sidecar = str(os.getenv("PHOTON_SIDECAR_AUTOSTART", "true")).strip().lower() not in (
            "0",
            "false",
            "no",
        )
        self._node_bin = os.getenv("PHOTON_NODE_BIN") or shutil.which("node") or "node"

        # With markdown on, format_message preserves fences and the sidecar's
        # markdown() builder renders them (or degrades them readably).
        self.supports_code_blocks = _markdown_enabled()

        # Runtime state for the sidecar, inbound stream, and health monitor.
        self._sidecar_proc: Optional[subprocess.Popen] = None
        self._sidecar_supervisor_task: Optional[asyncio.Task] = None
        self._inbound_task: Optional[asyncio.Task] = None
        self._sidecar_health_task: Optional[asyncio.Task] = None
        self._inbound_running = False
        self._http_client: Optional[httpx.AsyncClient] = None
        self._sidecar_health_interval = _HEALTH_CHECK_INTERVAL
        self._last_degraded_state: Optional[str] = None

        # Lightweight in-memory dedup. The gRPC stream is at-least-once, so the
        # same messageId may arrive more than once (e.g. after a reconnect).
        self._seen_messages: Dict[str, float] = {}

        # Ids of messages we sent (bounded, insertion-order eviction). Inbound
        # reaction events are only routed to the agent when they target one of
        # these; a tapback on a human-to-human message is not addressed to us.
        self._sent_message_ids: Dict[str, float] = {}

        # Latest inbound message id per chat (bounded). Lets the agent-facing
        # react action default to "the message that triggered me".
        self._last_inbound_by_chat: Dict[str, str] = {}

        # Last typing-indicator send time per chat, for cooldown gating.
        self._typing_last_sent: Dict[str, float] = {}

        # Group-chat mention gating (parity with BlueBubbles). When enabled,
        # group messages are ignored unless they match a wake word; DMs are
        # always processed. Config key wins, then the env var.
        require_mention = extra.get("require_mention")
        if require_mention is None:
            require_mention = os.getenv("PHOTON_REQUIRE_MENTION")
        self.require_mention = str(require_mention).strip().lower() in {
            "true",
            "1",
            "yes",
            "on",
        }
        self._mention_patterns = self._compile_mention_patterns(
            extra["mention_patterns"] if "mention_patterns" in extra else os.getenv("PHOTON_MENTION_PATTERNS")
        )

    # -- Group-mention gating, parity with BlueBubbles --------------------

    @staticmethod
    def _compile_mention_patterns(raw: Any) -> "list[re.Pattern]":
        """Compile group-mention wake words from config/env.

        ``raw`` is a list (config or env JSON), a string (env var: JSON list,
        or comma/newline-separated), or None (use Encre defaults). Mirrors the
        BlueBubbles implementation so both iMessage channels accept the same
        configuration shapes.
        """

        if raw is None:
            patterns = list(_DEFAULT_MENTION_PATTERNS)
        elif isinstance(raw, str):
            text = raw.strip()
            try:
                loaded = json.loads(text) if text else []
            except (ValueError, TypeError):
                loaded = None
            patterns = loaded if isinstance(loaded, list) else [part.strip() for line in text.splitlines() for part in line.split(",")]
        elif isinstance(raw, list):
            patterns = raw
        else:
            patterns = [raw]

        compiled: "list[re.Pattern]" = []
        for pattern in patterns:
            text = str(pattern).strip()
            if not text:
                continue
            try:
                compiled.append(re.compile(text, re.IGNORECASE))
            except re.error as exc:
                logger.warning("Invalid mention pattern %r: %s", text, exc)
        return compiled

    def _message_matches_mention_patterns(self, text: str) -> bool:
        """Return whether ``text`` contains any configured group wake word."""

        if not text or not self._mention_patterns:
            return False
        return any(pattern.search(text) for pattern in self._mention_patterns)

    def _clean_mention_text(self, text: str) -> str:
        """Strip a leading wake word before dispatch."""

        if not text:
            return text
        stripped = text.lstrip()
        for pattern in self._mention_patterns:
            match = pattern.match(stripped)
            if match:
                cleaned = stripped[match.end() :].lstrip(" ,:-")
                return cleaned or text
        return text

    # -- Connection lifecycle ---------------------------------------------

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Start the sidecar and the inbound stream, or record a fatal error.

        Follows the `BasePlatformAdapter.connect` contract: report problems
        through `_set_fatal_error` and return False instead of raising, so the
        gateway's reconnect policy owns the backoff. Sidecar startup is a
        prerequisite for both directions of traffic because the sidecar owns
        the upstream gRPC stream.

        Args:
            is_reconnect: True when the gateway retries after a prior drop.

        Returns:
            True only when the adapter is connected and the inbound stream
            plus the sidecar health monitor are both running.
        """

        if self._http_client is not None or self._inbound_running or self._sidecar_proc is not None or self._background_tasks:
            await self.disconnect()

        if not self._project_id or not self._project_secret:
            self._project_id, self._project_secret = _resolve_project_credentials(self.config.extra if self.config is not None else None)

        if not self._project_id or not self._project_secret:
            self._set_fatal_error(
                "MISSING_CREDENTIALS",
                "PHOTON_PROJECT_ID and PHOTON_PROJECT_SECRET are required for the Photon connector",
                retryable=False,
            )
            return False

        client = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0))
        self._http_client = client

        if self._autostart_sidecar:
            try:
                await self._start_sidecar()
            except Exception as exc:
                logger.error("failed to start sidecar: %s", exc)
                retryable = "HTTP 401" not in str(exc)
                self._set_fatal_error(
                    "SIDECAR_FAILED",
                    f"failed to start Photon sidecar: {exc}",
                    retryable=retryable,
                )
                await self._stop_sidecar()
                try:
                    await client.aclose()
                except Exception:
                    pass
                self._http_client = None
                return False
        else:
            state, status, detail = await self._probe_sidecar(timeout=5.0)
            if state == "error" and status == 401 and self._adopt_published_token():
                state, status, detail = await self._probe_sidecar(timeout=5.0)
            if state != "ok":
                if state == "error" and status == 401:
                    message = (
                        f"Photon sidecar at {self._sidecar_bind}:{self._sidecar_port} rejected the connector token "
                        "(HTTP 401); set PHOTON_SIDECAR_TOKEN to match the running sidecar"
                    )
                    retryable = False
                else:
                    message = (
                        "Photon sidecar autostart is disabled and no reachable sidecar answered at "
                        f"{self._sidecar_bind}:{self._sidecar_port}: {detail or status}"
                    )
                    retryable = True
                self._set_fatal_error("SIDECAR_UNREACHABLE", message, retryable=retryable)
                try:
                    await client.aclose()
                except Exception:
                    pass
                self._http_client = None
                return False
            _write_sidecar_state(
                port=self._sidecar_port,
                bind=self._sidecar_bind,
                token=self._sidecar_token,
                pid=None,
            )

        self._inbound_running = True
        self._last_degraded_state = None
        self._inbound_task = self._spawn_task(self._inbound_loop(), name="photon-inbound")
        self._sidecar_health_task = self._spawn_task(self._monitor_sidecar_health(), name="photon-sidecar-health")
        self._mark_connected()

        logger.info(
            "connected: sidecar on %s:%d, streaming inbound over gRPC",
            self._sidecar_bind,
            self._sidecar_port,
        )
        return True

    async def disconnect(self) -> None:
        """Stop the inbound stream, the sidecar, and the HTTP client in order.

        Idempotent, and safe to call before `connect` ever succeeded.
        """

        self._inbound_running = False
        await self._stop_sidecar()
        await self._cancel_background_tasks()
        self._inbound_task = None
        self._sidecar_health_task = None
        self._sidecar_supervisor_task = None

        if self._http_client is not None:
            try:
                await self._http_client.aclose()
            except Exception:
                pass
            self._http_client = None

        self._mark_disconnected()

    # -- Sidecar process management ---------------------------------------

    def _adopt_published_token(self) -> bool:
        """Reuse the token from the shared sidecar state file when no env token is set.

        Lets a fresh gateway process attach to a sidecar that is already
        listening on the configured loopback port without requiring the
        operator to pin ``PHOTON_SIDECAR_TOKEN``.
        """

        if os.getenv("PHOTON_SIDECAR_TOKEN"):
            return False

        state = _read_sidecar_state()
        token = state.get("token")
        if not isinstance(token, str) or not token or token == self._sidecar_token:
            return False

        state_port = _coerce_port(state.get("port"), 0)
        if state_port and state_port != self._sidecar_port:
            return False

        state_bind = state.get("bind")
        if isinstance(state_bind, str) and state_bind and state_bind != self._sidecar_bind:
            return False

        self._sidecar_token = token
        return True

    async def _probe_sidecar(self, timeout: float = 2.0) -> Tuple[str, Optional[int], Optional[str]]:
        """Probe ``POST /healthz`` on the configured loopback sidecar address.

        Returns:
            ``("ok", 200, None)`` for a healthy Photon sidecar,
            ``("error", status, detail)`` when something answered but was not a
            healthy sidecar, or ``("unreachable", None, detail)`` when no
            listener accepted the connection.
        """

        url = f"http://{self._sidecar_bind}:{self._sidecar_port}/healthz"
        headers = {"X-Encre-Sidecar-Token": self._sidecar_token}
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(url, headers=headers)
        except httpx.RequestError as exc:
            return "unreachable", None, str(exc)

        if resp.status_code == 200:
            try:
                data = resp.json()
            except ValueError:
                data = None
            if isinstance(data, dict) and data.get("ok") is True:
                return "ok", 200, None
            return "error", 200, "unexpected /healthz response body"

        return "error", resp.status_code, (resp.text or "")[:200]

    async def _start_sidecar(self) -> None:
        """Reuse a live sidecar or install deps, spawn one, and wait for ready.

        Raises:
            RuntimeError: The port is held by a foreign process/sidecar,
                dependencies cannot be installed, the child exits early, or
                the readiness deadline is exceeded.
        """

        state, status, detail = await self._probe_sidecar(timeout=2.0)
        if state == "error" and status == 401 and self._adopt_published_token():
            state, status, detail = await self._probe_sidecar(timeout=2.0)
        if state == "ok":
            logger.info("reusing running sidecar on %s:%d", self._sidecar_bind, self._sidecar_port)
            _write_sidecar_state(
                port=self._sidecar_port,
                bind=self._sidecar_bind,
                token=self._sidecar_token,
                pid=None,
            )
            return

        if state == "error":
            if status == 401:
                raise RuntimeError(
                    f"Photon sidecar port {self._sidecar_port} rejected this connector's token (HTTP 401); "
                    "set PHOTON_SIDECAR_TOKEN to match the running sidecar or set PHOTON_SIDECAR_PORT to another port"
                )
            raise RuntimeError(
                f"Photon sidecar port {self._sidecar_port} answered HTTP {status} instead of Photon sidecar health "
                f"({detail}); set PHOTON_SIDECAR_PORT to another port"
            )

        runtime_dir = _sidecar_runtime_dir()
        await asyncio.to_thread(_sync_sidecar_files, runtime_dir)

        if not await asyncio.to_thread(_sidecar_deps_ready, runtime_dir):
            logger.info("installing sidecar dependencies (spectrum-ts) into %s", runtime_dir)
            await asyncio.to_thread(_install_sidecar_deps, runtime_dir)

        node_path = shutil.which(self._node_bin)
        if not node_path:
            raise RuntimeError(f"Node.js runtime not found ({self._node_bin}); install Node.js or set PHOTON_NODE_BIN")

        env = os.environ.copy()
        env["PHOTON_PROJECT_ID"] = self._project_id
        env["PHOTON_PROJECT_SECRET"] = self._project_secret
        env["PHOTON_SIDECAR_PORT"] = str(self._sidecar_port)
        env["PHOTON_SIDECAR_BIND"] = self._sidecar_bind
        env["PHOTON_SIDECAR_TOKEN"] = self._sidecar_token
        env["PHOTON_CURSOR_FILE"] = str(runtime_dir / "cursor.json")
        # The sidecar exits when its stdin pipe hits EOF, so a gateway death of
        # any kind cannot leave it orphaned on the loopback port.
        env["PHOTON_SIDECAR_WATCH_STDIN"] = "1"

        try:
            proc = subprocess.Popen(  # noqa: S603
                [node_path, str(runtime_dir / "index.mjs")],
                cwd=str(runtime_dir),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env=env,
                start_new_session=(sys.platform != "win32"),
                creationflags=windows_hide_flags(),
            )
        except OSError as exc:
            raise RuntimeError(f"failed to spawn Photon sidecar: {exc}") from exc

        self._sidecar_proc = proc
        self._sidecar_supervisor_task = self._spawn_task(
            self._supervise_sidecar(proc),
            name="photon-sidecar-supervisor",
        )

        deadline = time.monotonic() + _SIDECAR_STARTUP_TIMEOUT
        last_detail = "no response yet"
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                exit_code = proc.returncode
                await self._stop_sidecar()
                raise RuntimeError(f"Photon sidecar exited with code {exit_code} before becoming ready")

            state, status, detail = await self._probe_sidecar(timeout=2.0)
            if state == "ok":
                _write_sidecar_state(
                    port=self._sidecar_port,
                    bind=self._sidecar_bind,
                    token=self._sidecar_token,
                    pid=proc.pid,
                )
                return

            if state == "error":
                await self._stop_sidecar()
                if status == 401:
                    raise RuntimeError(
                        f"Photon sidecar port {self._sidecar_port} answered HTTP 401 during startup; "
                        "set PHOTON_SIDECAR_PORT to another port"
                    )
                raise RuntimeError(
                    f"Photon sidecar port {self._sidecar_port} answered HTTP {status} during startup ({detail}); "
                    "set PHOTON_SIDECAR_PORT to another port"
                )

            last_detail = detail or last_detail
            await asyncio.sleep(0.25)

        await self._stop_sidecar()
        raise RuntimeError(f"Photon sidecar did not become ready within {_SIDECAR_STARTUP_TIMEOUT:.0f}s: {last_detail}")

    async def _supervise_sidecar(self, proc: subprocess.Popen) -> None:
        """Pump the sidecar's stdout/stderr into our logger and report crashes."""

        stdout = proc.stdout
        if stdout is not None:
            try:
                while True:
                    line = await asyncio.to_thread(stdout.readline)
                    if not line:
                        break
                    logger.info("%s", decode_bytes(line).rstrip())
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("supervisor read error: %s", exc)

        if self._sidecar_proc is proc and self._inbound_running:
            exit_code = proc.poll()
            if exit_code is None:
                try:
                    exit_code = await asyncio.to_thread(proc.wait, 1.0)
                except (subprocess.TimeoutExpired, OSError):
                    exit_code = proc.poll()

            logger.error("sidecar exited unexpectedly (code %s)", exit_code)
            self._inbound_running = False
            self._set_fatal_error(
                "SIDECAR_CRASHED",
                f"Photon sidecar exited unexpectedly (code {exit_code})",
                retryable=True,
            )
            await self._stop_sidecar()

    async def _stop_sidecar(self) -> None:
        """Shut the owned sidecar down, escalating from polite to forced.

        Idempotent. A sidecar that we merely reused (no child process) is left
        running. The shared state file is removed only when it belongs to this
        process.
        """

        proc = self._sidecar_proc
        self._sidecar_proc = None
        supervisor = self._sidecar_supervisor_task
        self._sidecar_supervisor_task = None

        if proc is None:
            return

        try:
            if proc.poll() is None:
                try:
                    async with httpx.AsyncClient(timeout=2.0) as client:
                        await client.post(
                            f"http://{self._sidecar_bind}:{self._sidecar_port}/shutdown",
                            headers={"X-Encre-Sidecar-Token": self._sidecar_token},
                            timeout=2.0,
                        )
                except Exception:
                    pass

            if proc.stdin is not None:
                try:
                    proc.stdin.close()
                except Exception:
                    pass

            try:
                await asyncio.to_thread(proc.wait, 3.0)
            except subprocess.TimeoutExpired:
                if sys.platform != "win32":
                    try:
                        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)  # windows-footgun: ok
                    except OSError:
                        try:
                            proc.terminate()
                        except OSError:
                            pass
                else:
                    try:
                        proc.terminate()
                    except OSError:
                        pass

                try:
                    await asyncio.to_thread(proc.wait, 2.0)
                except subprocess.TimeoutExpired:
                    try:
                        proc.kill()
                    except OSError:
                        pass
                    try:
                        await asyncio.to_thread(proc.wait, 1.0)
                    except (subprocess.TimeoutExpired, OSError):
                        pass
        finally:
            _clear_sidecar_state(proc.pid)
            if supervisor is not None and supervisor is not asyncio.current_task():
                supervisor.cancel()

    # -- Inbound stream consumer ------------------------------------------

    async def _inbound_loop(self) -> None:
        """Consume the sidecar's ``/inbound`` NDJSON stream, with reconnect.

        The sidecar owns the gRPC reconnect/heartbeat to Photon; this loop only
        re-opens the loopback HTTP stream if it drops (e.g. when the sidecar
        restarts).
        """

        client = self._http_client
        if client is None:
            return

        url = f"http://{self._sidecar_bind}:{self._sidecar_port}/inbound"
        headers = {"X-Encre-Sidecar-Token": self._sidecar_token}
        backoff = 1.0

        while self._inbound_running:
            try:
                async with client.stream("GET", url, headers=headers, timeout=None) as resp:
                    if resp.status_code == 401:
                        raise RuntimeError("sidecar rejected inbound stream token (HTTP 401)")
                    if resp.status_code != 200:
                        raise RuntimeError(f"/inbound returned {resp.status_code}")

                    backoff = 1.0
                    async for line in resp.aiter_lines():
                        if not self._inbound_running:
                            break
                        line = line.strip()
                        if not line:
                            continue  # heartbeat frame
                        await self._on_inbound_line(line)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if not self._inbound_running:
                    break
                logger.warning(
                    "inbound stream dropped (%s); reconnecting in %.1fs",
                    exc,
                    backoff,
                )
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30.0)

    async def _monitor_sidecar_health(self) -> None:
        """Watch the loopback sidecar process health.

        The sidecar itself reconnects the upstream Spectrum gRPC stream with
        exponential backoff, so a degraded upstream stream is only logged (and
        logged again when it recovers) rather than treated as fatal. Only a
        sidecar process that stops answering the loopback health check for
        several consecutive probes is promoted to a fatal error.
        """

        failures = 0
        while self._inbound_running:
            await asyncio.sleep(self._sidecar_health_interval)
            if not self._inbound_running:
                break

            try:
                data = await self._sidecar_call("/healthz", {})
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                failures += 1
                logger.debug(
                    "sidecar health check failed (%d/%d): %s",
                    failures,
                    _HEALTH_FAILURE_LIMIT,
                    exc,
                )
                if failures >= _HEALTH_FAILURE_LIMIT:
                    logger.error("Photon sidecar stopped answering health checks: %s", exc)
                    self._inbound_running = False
                    self._set_fatal_error(
                        "SIDECAR_UNRESPONSIVE",
                        f"Photon sidecar health check failed {failures} times: {exc}",
                        retryable=True,
                    )
                    await self._stop_sidecar()
                    if self._inbound_task is not None and self._inbound_task is not asyncio.current_task():
                        self._inbound_task.cancel()
                    return
                continue

            failures = 0
            stream = data.get("stream") if isinstance(data, dict) else None
            if isinstance(stream, dict) and stream.get("ok") is False:
                state = str(stream.get("state") or "unknown")
                last_issue = str(stream.get("lastIssue") or "unknown stream issue")
                if state != self._last_degraded_state:
                    logger.warning(
                        "upstream stream degraded (state=%s): %s; the sidecar keeps reconnecting",
                        state,
                        last_issue,
                    )
                    self._last_degraded_state = state
            elif self._last_degraded_state is not None:
                state = str(stream.get("state") or "connected") if isinstance(stream, dict) else "connected"
                logger.info("upstream stream recovered (state=%s)", state)
                self._last_degraded_state = None

    async def _on_inbound_line(self, line: str) -> None:
        """Parse, dedupe, and dispatch one line of the sidecar's inbound stream.

        Duplicate ``messageId`` values are dropped before dispatch, since the
        sidecar's gRPC source is at-least-once. An id is remembered only after
        dispatch succeeds, so a transient dispatch failure cannot silently
        lose the message for the rest of the dedup window.

        Args:
            line: One raw line from ``GET /inbound``, already stripped.
        """

        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            logger.debug("skipping non-JSON inbound line")
            return

        if not isinstance(event, dict):
            logger.debug("skipping non-object inbound event")
            return

        msg_id = event.get("messageId")
        if msg_id and self._seen_recent(str(msg_id)):
            return

        try:
            await self._dispatch_inbound(event)
        except Exception:
            logger.exception("inbound dispatch failed")
            return

        if msg_id:
            self._remember_seen(str(msg_id))

    def _seen_recent(self, msg_id: str) -> bool:
        """Return whether ``msg_id`` was dispatched within the dedup window."""

        now = time.time()
        seen = self._seen_messages
        t = seen.get(msg_id)
        if t is None:
            return False
        if now - t < _DEDUP_WINDOW_SECONDS:
            return True
        del seen[msg_id]
        return False

    def _remember_seen(self, msg_id: str) -> None:
        """Record ``msg_id`` with bounded size, evicting the oldest entries.

        The size cap is independent of expiry, so a burst of unique ids cannot
        grow memory without limit inside the window.

        Args:
            msg_id: Inbound ``messageId`` from a sidecar event.
        """

        now = time.time()
        seen = self._seen_messages
        if msg_id in seen:
            del seen[msg_id]  # refresh insertion order
        seen[msg_id] = now
        if len(seen) > _DEDUP_MAX_SIZE:
            for old in list(seen.keys())[: len(seen) - _DEDUP_MAX_SIZE]:
                del seen[old]

    async def _dispatch_inbound(self, event: Dict[str, Any]) -> None:
        """Normalize a sidecar inbound event and dispatch it to the gateway.

        Event shape (from ``sidecar/index.mjs``)::

            {
              "messageId": "...",
              "platform": "imessage",
              "space": {"id": "...", "type": "dm"|"group", "phone": "+E164"},
              "sender": {"id": "+E164"},
              "content": {"type": "text", "text": "..."}
                       | {"type": "attachment"|"voice", "id", "name",
                          "mimeType", "size", "duration"?, "data"?,
                          "encoding"?}
                       | {"type": "reaction", "emoji": "<tapback>",
                          "targetMessageId": "..." | null,
                          "targetDirection": "inbound"|"outbound" | null,
                          "targetText": "..." | null}
                       | {"type": "group", "items": [...]},
              "replyTo": {"messageId": "...", "text": "...",
                          "direction": "inbound"|"outbound",
                          "senderId": "..."},
              "timestamp": "2026-05-14T19:06:32.000Z"
            }

        Attachment and voice content carry the bytes inline as base64 ``data``
        (with ``encoding == "base64"``) when the sidecar could read them within
        its size cap; otherwise only metadata is present and a marker is
        surfaced.
        """

        space = event.get("space") or {}
        sender = event.get("sender") or {}
        content = event.get("content") or {}

        if not isinstance(space, dict) or not isinstance(content, dict):
            logger.warning("inbound event has a malformed space or content")
            return

        space_id = space.get("id") or ""
        if not space_id:
            logger.warning("inbound missing space.id")
            return

        chat_type = "group" if space.get("type") == "group" else "dm"
        sender = sender if isinstance(sender, dict) else {}
        sender_id = sender.get("id") or space.get("phone") or space_id

        ts_str = event.get("timestamp") or ""
        try:
            timestamp = datetime.fromisoformat(ts_str.replace("Z", "+00:00")) if ts_str else datetime.now(tz=timezone.utc)
        except ValueError:
            timestamp = datetime.now(tz=timezone.utc)

        reply_info = event.get("replyTo") if isinstance(event.get("replyTo"), dict) else {}
        reply_kwargs: Dict[str, Any] = {}
        reply_id = reply_info.get("messageId")
        if reply_id:
            reply_kwargs["reply_to_message_id"] = str(reply_id)
            reply_kwargs["reply_to_text"] = reply_info.get("text") or None
            reply_kwargs["reply_to_author_id"] = reply_info.get("senderId") or None
            reply_kwargs["reply_to_is_own_message"] = reply_info.get("direction") == "outbound" or str(reply_id) in self._sent_message_ids

        # Media attachments (local cached paths) handed to the agent via the
        # gateway's image-routing path, exactly like the BlueBubbles channel.
        media_urls: List[str] = []
        media_types: List[str] = []

        def _normalize_binary_payload(payload: Dict[str, Any]) -> tuple[str, MessageType, List[str], List[str]]:
            """Coerce one inbound attachment or voice payload into a dispatch tuple."""

            is_voice = payload.get("type") == "voice"
            name = payload.get("name") or ("voice" if is_voice else "(unnamed)")
            mime = payload.get("mimeType") or ""
            mtype = MessageType.VOICE if is_voice else _attachment_message_type(mime)
            cached = _cache_inbound_attachment(payload, name, mime, force_audio=is_voice)

            if cached:
                return (
                    "(voice)" if is_voice else "(attachment)",
                    mtype,
                    [cached],
                    [mime or ("audio/mp4" if is_voice else "application/octet-stream")],
                )

            label = "voice" if is_voice else "attachment"
            duration = payload.get("duration")
            duration_text = f", duration: {duration}s" if isinstance(duration, (int, float)) else ""
            return (
                f"[Photon {label} received: {name} ({mime or 'unknown MIME'}{duration_text})]",
                mtype,
                [],
                [],
            )

        ctype = content.get("type")

        if ctype == "reaction":
            # Route only tapbacks on messages we sent: those are implicitly
            # addressed to the bot (synthetic text event). Reactions on
            # human-to-human messages are not for us. Checked before the
            # mention gate, since a tapback never carries a wake word.
            target_id = content.get("targetMessageId")
            is_ours = content.get("targetDirection") == "outbound" or (target_id and target_id in self._sent_message_ids)
            if not is_ours:
                logger.debug("ignoring reaction on a message we didn't send")
                return

            emoji = content.get("emoji") or ""
            source = self.build_source(
                chat_id=space_id,
                chat_name=space_id,
                chat_type=chat_type,
                user_id=sender_id,
                user_name=sender_id or None,
            )
            await self.handle_message(
                MessageEvent(
                    text=f"reaction:added:{emoji}",
                    message_type=MessageType.TEXT,
                    source=source,
                    message_id=event.get("messageId"),
                    reply_to_message_id=target_id,
                    reply_to_text=content.get("targetText") or None,
                    reply_to_is_own_message=True,
                    raw_message=event,
                    timestamp=timestamp,
                )
            )
            return

        # Anything past here is a real (reactable) message: remember it as the
        # chat's latest inbound so add_reaction can target it when the caller
        # does not pass an explicit message id. Recorded before the mention
        # gate, since a reaction to a non-wake-word group message is valid.
        self._record_last_inbound(space_id, event.get("messageId"))

        if ctype == "text":
            text = content.get("text") or ""
            mtype = MessageType.TEXT
        elif ctype in {"attachment", "voice"}:
            text, mtype, media_urls, media_types = _normalize_binary_payload(content)
        elif ctype == "group":
            text_parts: List[str] = []
            mtype = MessageType.TEXT
            for item in content.get("items") or []:
                if not isinstance(item, dict):
                    continue
                item_content = item.get("content") or {}
                if not isinstance(item_content, dict):
                    continue
                item_type = item_content.get("type")
                if item_type == "text":
                    item_text = item_content.get("text") or ""
                    if item_text:
                        text_parts.append(item_text)
                    continue
                if item_type in {"attachment", "voice"}:
                    marker, item_mtype, item_urls, item_types = _normalize_binary_payload(item_content)
                    if mtype == MessageType.TEXT:
                        mtype = item_mtype
                    media_urls.extend(item_urls)
                    media_types.extend(item_types)
                    if not item_urls:
                        text_parts.append(marker)
                    continue
                if item_type:
                    text_parts.append(f"[Photon content type not handled: {item_type}]")

            if media_urls and mtype == MessageType.TEXT:
                mtype = MessageType.DOCUMENT
            text = "\n".join(part for part in text_parts if part).strip()
            if not text:
                text = "(attachment)" if media_urls else "[Photon empty group received]"
        else:
            text = f"[Photon content type not handled: {ctype}]"
            mtype = MessageType.TEXT

        # Group-mention gating (parity with BlueBubbles). In group chats with
        # require_mention enabled, drop messages that do not hit a wake word;
        # strip the leading wake word from the ones that do. DMs are never
        # gated.
        if chat_type == "group" and self.require_mention:
            if not self._message_matches_mention_patterns(text):
                logger.debug("ignoring group message (require_mention=true, no mention pattern matched)")
                return
            text = self._clean_mention_text(text)

        source = self.build_source(
            chat_id=space_id,
            chat_name=space_id,
            chat_type=chat_type,
            user_id=sender_id,
            user_name=sender_id or None,
        )
        message_event = MessageEvent(
            text=text,
            message_type=mtype,
            source=source,
            message_id=event.get("messageId"),
            raw_message=event,
            timestamp=timestamp,
            media_urls=media_urls,
            media_types=media_types,
            **reply_kwargs,
        )
        await self.handle_message(message_event)

    # -- Outbound ----------------------------------------------------------

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send one text message through the live sidecar.

        Args:
            chat_id: Spectrum space id to post to.
            content: Agent output text, before formatting.
            reply_to: Message id to thread the reply under, when supported.
            metadata: Adapter-specific extras, retained for the base signature.

        Returns:
            `SendResult`; failures are returned, never raised.
        """

        return await self._sidecar_send(chat_id, self.format_message(content), reply_to=reply_to)

    async def edit_message(
        self,
        chat_id: str,
        message_id: str,
        content: str,
        *,
        finalize: bool = False,
    ) -> SendResult:
        """Rewrite a previously sent message via the sidecar's ``/edit`` endpoint.

        Used by the gateway stream consumer for progressive delivery. When the
        edit fails, the consumer falls back to sending the final text as a new
        message instead of duplicating every streaming frame.

        Args:
            chat_id: Spectrum space id the message lives in.
            message_id: Message id returned by an earlier send.
            content: Replacement text (formatted here like ``send``).
            finalize: True for the final streaming frame.

        Returns:
            `SendResult`; failures are returned, never raised.
        """

        text = self.format_message(content)
        if len(text) > self.MAX_MESSAGE_LENGTH:
            logger.warning(
                "truncating edit from %d to %d chars",
                len(text),
                self.MAX_MESSAGE_LENGTH,
            )
            text = text[: self.MAX_MESSAGE_LENGTH]

        body: Dict[str, Any] = {
            "spaceId": chat_id,
            "messageId": message_id,
            "text": text,
        }
        if _markdown_enabled():
            body["format"] = "markdown"

        try:
            data = await self._sidecar_call("/edit", body)
        except Exception as exc:
            return self._send_failure(exc)

        return SendResult(success=True, message_id=str(data.get("messageId") or message_id))

    # -- Outbound media ----------------------------------------------------

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an image from a URL, caching it to a local path first.

        The sidecar's ``attachment()`` builder reads from a filesystem path, so
        URL-based sends download first (off the event loop). When the download
        fails, fall back to the base implementation, which sends the URL as
        plain text rather than dropping the message silently.

        Args:
            chat_id: Spectrum space id to post to.
            image_url: Public or vendor-signed image URL.
            caption: Optional caption text.
            reply_to: Message id to thread the reply under, when supported.
            metadata: Adapter-specific extras, retained for the base signature.

        Returns:
            `SendResult` for the attachment, or for the text fallback.
        """

        local_path: Optional[str] = None
        try:
            local_path = await asyncio.to_thread(cache_image_from_url, image_url)
        except Exception as exc:
            logger.debug("image URL cache failed: %s", exc)

        if not local_path:
            return await super().send_image(chat_id, image_url, caption or "")

        return await self._sidecar_send_attachment(
            chat_id,
            local_path,
            caption=caption or "",
            reply_to=reply_to,
        )

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> SendResult:
        """Send an image already on local disk."""

        return await self._sidecar_send_attachment(
            chat_id,
            image_path,
            caption=caption,
            reply_to=reply_to,
        )

    async def send_voice(
        self,
        chat_id: str,
        audio_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> SendResult:
        """Send an audio file as a voice note.

        Passes ``kind="voice"`` so the sidecar uses spectrum-ts' ``voice()``
        content builder.
        """

        return await self._sidecar_send_attachment(
            chat_id,
            audio_path,
            caption=caption,
            kind="voice",
            reply_to=reply_to,
        )

    async def send_video(
        self,
        chat_id: str,
        video_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> SendResult:
        """Send a video from a local path.

        Videos ride the same ``attachment()`` builder as images and documents.
        """

        return await self._sidecar_send_attachment(
            chat_id,
            video_path,
            caption=caption,
            reply_to=reply_to,
        )

    async def send_document(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> SendResult:
        """Send a generic document from a local path.

        Forwards ``file_name`` as spectrum-ts' display filename override.
        """

        return await self._sidecar_send_attachment(
            chat_id,
            file_path,
            name=file_name,
            caption=caption,
            reply_to=reply_to,
        )

    async def send_animation(
        self,
        chat_id: str,
        animation_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a GIF animation by delegating to the image path.

        iMessage has no separate animation container -- a GIF arrives as an
        ordinary image attachment and plays inline.
        """

        return await self.send_image(chat_id, animation_url, caption, reply_to, metadata)

    async def send_typing(self, chat_id: str, metadata=None) -> None:
        """Show the typing indicator, throttled per chat."""

        now = time.time()
        if now - self._typing_last_sent.get(chat_id, 0.0) < _TYPING_COOLDOWN_SECONDS:
            return
        self._typing_last_sent[chat_id] = now
        try:
            await self._sidecar_call("/typing", {"spaceId": chat_id, "state": "start"})
        except Exception as exc:
            logger.debug("send_typing failed: %s", exc)

    async def stop_typing(self, chat_id: str) -> None:
        """Clear the typing indicator for a chat."""

        self._typing_last_sent.pop(chat_id, None)
        try:
            await self._sidecar_call("/typing", {"spaceId": chat_id, "state": "stop"})
        except Exception as exc:
            logger.debug("stop_typing failed: %s", exc)

    # -- Reactions (tapbacks) ----------------------------------------------

    def _record_sent_message(self, message_id: Optional[str]) -> None:
        """Remember a message id we sent, for inbound reaction routing."""

        if not message_id:
            return
        sent = self._sent_message_ids
        if message_id in sent:
            del sent[message_id]  # refresh insertion order
        sent[message_id] = time.time()
        if len(sent) > self._SENT_IDS_MAX:
            for old in list(sent.keys())[: len(sent) - self._SENT_IDS_MAX]:
                del sent[old]

    @classmethod
    def _normalize_chat_key(cls, chat_id: str) -> str:
        """Fold a DM chat GUID to the bare E.164 phone number."""

        match = cls._DM_CHAT_GUID_RE.match(chat_id)
        return match.group(1) if match else chat_id

    def _record_last_inbound(self, chat_id: Optional[str], message_id: Optional[str]) -> None:
        """Track the most recent inbound message id per chat."""

        if not chat_id or not message_id:
            return
        key = self._normalize_chat_key(chat_id)
        last = self._last_inbound_by_chat
        if key in last:
            del last[key]  # refresh insertion order
        last[key] = message_id
        if len(last) > self._LAST_INBOUND_CHATS_MAX:
            for old in list(last.keys())[: len(last) - self._LAST_INBOUND_CHATS_MAX]:
                del last[old]

    def _reactions_enabled(self) -> bool:
        """Report whether the automatic per-message tapback hooks are opted in."""

        return os.getenv("PHOTON_REACTIONS", "false").strip().lower() in {
            "true",
            "1",
            "yes",
            "on",
        }

    async def _add_reaction(self, chat_id: str, message_id: str, emoji: str) -> bool:
        """Tapback ``emoji`` onto a message. Soft-fails (False), never raises."""

        try:
            await self._sidecar_call(
                "/react",
                {"spaceId": chat_id, "messageId": message_id, "emoji": emoji},
            )
            return True
        except Exception as exc:
            logger.debug("add_reaction failed: %s", exc)
            return False

    async def _remove_reaction(self, chat_id: str, message_id: str) -> bool:
        """Retract our tapback from a message. Soft-fails (False), never raises."""

        try:
            await self._sidecar_call("/unreact", {"spaceId": chat_id, "messageId": message_id})
            return True
        except Exception as exc:
            logger.debug("remove_reaction failed: %s", exc)
            return False

    async def add_reaction(
        self,
        chat_id: str,
        emoji: str,
        message_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Tapback ``emoji`` onto a message in ``chat_id``.

        Without ``message_id``, targets the chat's most recent inbound message.
        """

        target = message_id or self._last_inbound_by_chat.get(self._normalize_chat_key(chat_id))
        if not target:
            return {
                "success": False,
                "error": "no message to react to -- pass message_id (no inbound message seen in this chat since the gateway started)",
            }

        if not await self._add_reaction(chat_id, target, emoji):
            return {"success": False, "error": "reaction failed (see gateway debug log)"}

        return {"success": True, "message_id": target}

    async def remove_reaction(self, chat_id: str, message_id: Optional[str] = None) -> Dict[str, Any]:
        """Retract our tapback from a message (best-effort)."""

        target = message_id or self._last_inbound_by_chat.get(self._normalize_chat_key(chat_id))
        if not target:
            return {"success": False, "error": "no message to unreact -- pass message_id"}

        if not await self._remove_reaction(chat_id, target):
            return {"success": False, "error": "unreact failed (see gateway debug log)"}

        return {"success": True, "message_id": target}

    async def on_processing_start(self, event: MessageEvent) -> None:
        """Tapback "thinking" on the triggering message while the agent works."""

        if not self._reactions_enabled():
            return
        chat_id = getattr(event.source, "chat_id", None)
        message_id = getattr(event, "message_id", None)
        if chat_id and message_id:
            await self._add_reaction(chat_id, message_id, "\U0001f440")

    async def on_processing_complete(self, event: MessageEvent, outcome: ProcessingOutcome) -> None:
        """Swap the progress tapback for a fail/success result tapback."""

        if not self._reactions_enabled():
            return
        chat_id = getattr(event.source, "chat_id", None)
        message_id = getattr(event, "message_id", None)
        if not chat_id or not message_id:
            return

        await self._remove_reaction(chat_id, message_id)
        if outcome == ProcessingOutcome.SUCCESS:
            await self._add_reaction(chat_id, message_id, "\U0001f44d")
        elif outcome == ProcessingOutcome.FAILURE:
            await self._add_reaction(chat_id, message_id, "\U0001f44e")
        # CANCELLED: leave the message unreacted.

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Return whatever we know about a Spectrum space id."""

        return {"name": chat_id, "type": "dm", "id": chat_id}

    def format_message(self, content: str) -> str:
        """Shape agent output into the outbound grammar Photon accepts.

        With markdown enabled the text is forwarded verbatim so the sidecar can
        hand it to spectrum-ts' ``markdown()`` builder. With
        ``PHOTON_MARKDOWN=false`` the same text is flattened through
        ``strip_markdown``.
        """

        if _markdown_enabled():
            return content
        return strip_markdown(content)

    def _send_failure(self, exc: BaseException) -> SendResult:
        """Build a classified ``SendResult`` for a failed sidecar request."""

        detail = str(exc) or type(exc).__name__
        kind = classify_send_error(exc=exc, error_text=detail)
        if isinstance(exc, httpx.RequestError) and kind == "unknown":
            kind = "transient"
        retryable = kind in {"transient", "rate_limited"}
        return SendResult(success=False, error=detail, retryable=retryable, error_kind=kind)

    async def _sidecar_send(self, space_id: str, text: str, reply_to: Optional[str] = None) -> SendResult:
        """Post one text message to the sidecar's ``/send`` endpoint.

        Applies the outbound length cap, forwards ``format: markdown`` only
        when markdown is on, and records the created ``messageId`` for later
        tapback correlation. A transient failure is retried once with the same
        ``clientMessageId`` so the iMessage provider can deduplicate; threaded
        replies are not retried because spectrum-ts' reply builder does not
        accept a client message id.
        """

        if len(text) > self.MAX_MESSAGE_LENGTH:
            logger.warning(
                "truncating outbound from %d to %d chars",
                len(text),
                self.MAX_MESSAGE_LENGTH,
            )
            text = text[: self.MAX_MESSAGE_LENGTH]

        body: Dict[str, Any] = {
            "spaceId": space_id,
            "text": text,
            "clientMessageId": secrets.token_hex(16),
        }
        if _markdown_enabled():
            body["format"] = "markdown"
        if reply_to:
            body["replyTo"] = reply_to

        attempts = 1 if reply_to else 2
        last_failure: Optional[SendResult] = None
        for attempt in range(attempts):
            try:
                data = await self._sidecar_call("/send", body)
            except Exception as exc:
                failure = self._send_failure(exc)
                last_failure = failure
                if attempt + 1 < attempts and failure.retryable:
                    logger.warning("send failed (%s); retrying once", failure.error)
                    await asyncio.sleep(1.0)
                    continue
                return failure

            message_id = data.get("messageId")
            self._record_sent_message(message_id)
            return SendResult(success=True, message_id=message_id)

        return last_failure or SendResult(success=False, error="Photon send failed", error_kind="unknown")

    async def _sidecar_send_attachment(
        self,
        space_id: str,
        path: str,
        *,
        name: Optional[str] = None,
        mime_type: Optional[str] = None,
        caption: Optional[str] = None,
        kind: str = "attachment",
        reply_to: Optional[str] = None,
    ) -> SendResult:
        """POST a local file to the sidecar's ``/send-attachment`` endpoint."""

        # Defense-in-depth: re-validate the path before handing it to the Node
        # sidecar. The gateway already filters MEDIA paths, but send_*_file /
        # cron callers may pass arbitrary strings.
        safe_path = validate_media_delivery_path(str(path))
        if not safe_path:
            return SendResult(success=False, error=f"unsafe or missing attachment path: {path}")

        if not mime_type:
            guessed, _ = mimetypes.guess_type(safe_path)
            mime_type = guessed or None

        body: Dict[str, Any] = {
            "spaceId": space_id,
            "path": safe_path,
            "kind": "voice" if kind == "voice" else "attachment",
        }
        if name:
            body["name"] = name
        if mime_type:
            body["mimeType"] = mime_type
        if caption:
            body["caption"] = caption
        if reply_to:
            body["replyTo"] = reply_to

        try:
            data = await self._sidecar_call("/send-attachment", body)
        except Exception as exc:
            return self._send_failure(exc)

        if data.get("captionError"):
            logger.warning("attachment delivered but caption failed: %s", data["captionError"])

        message_id = data.get("messageId")
        self._record_sent_message(message_id)
        return SendResult(success=True, message_id=message_id)

    async def _sidecar_call(
        self,
        path: str,
        body: Dict[str, Any],
        timeout: float = 30.0,
    ) -> Dict[str, Any]:
        """POST one JSON body to a sidecar control endpoint and decode the reply.

        Args:
            path: Sidecar endpoint path, e.g. ``"/send"`` or ``"/typing"``.
            body: JSON-serialisable request body.
            timeout: Request timeout in seconds.

        Returns:
            The decoded response body. Guaranteed not to carry ``ok: false``.

        Raises:
            RuntimeError: The adapter is not connected, the endpoint answered a
                non-200 status, or the body reported ``ok: false``.

        Note:
            A fresh `httpx.AsyncClient` is opened per call rather than reusing
            ``_http_client``, because this method may be reached from a worker
            thread on a different event loop than the persistent streaming
            client.
        """

        if self._http_client is None:
            raise RuntimeError("Photon adapter not connected")

        url = f"http://{self._sidecar_bind}:{self._sidecar_port}{path}"
        headers = {"X-Encre-Sidecar-Token": self._sidecar_token}

        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=body, headers=headers)

        if resp.status_code == 401:
            raise RuntimeError("Photon sidecar rejected the connector token (HTTP 401); set PHOTON_SIDECAR_TOKEN to match the sidecar")
        if resp.status_code != 200:
            raise RuntimeError(f"Photon sidecar {path} returned {resp.status_code}: {(resp.text or '')[:200]}")

        try:
            data = resp.json() or {}
        except ValueError as exc:
            raise RuntimeError(f"Photon sidecar {path} returned invalid JSON: {exc}") from exc

        if not isinstance(data, dict):
            raise RuntimeError(f"Photon sidecar {path} returned an unexpected response")

        if data.get("ok") is False or "ok" not in data:
            raise RuntimeError(f"Photon sidecar {path} reported error: {data.get('error') or 'unknown error'}")

        return data


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _attachment_message_type(mime: str) -> MessageType:
    """Map an inbound attachment MIME type to the closest `MessageType`."""

    mime = (mime or "").lower()
    if mime.startswith("image/"):
        return MessageType.PHOTO
    if mime.startswith("video/"):
        return MessageType.VIDEO
    if mime.startswith("audio/"):
        return MessageType.AUDIO
    return MessageType.DOCUMENT


# MIME -> file-extension maps for caching inbound attachment bytes. These mirror
# the BlueBubbles iMessage channel so both adapters name cached media the same.
_IMAGE_EXT_BY_MIME = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/heic": ".jpg",
    "image/heif": ".jpg",
    "image/tiff": ".jpg",
}

_AUDIO_EXT_BY_MIME = {
    "audio/mp3": ".mp3",
    "audio/mpeg": ".mp3",
    "audio/ogg": ".ogg",
    "audio/wav": ".wav",
    "audio/x-caf": ".mp3",
    "audio/mp4": ".m4a",
    "audio/aac": ".m4a",
}


def _cache_inbound_attachment(
    content: Dict[str, Any],
    name: str,
    mime: str,
    *,
    force_audio: bool = False,
) -> Optional[str]:
    """Decode a base64-inlined inbound attachment and cache it locally.

    The sidecar inlines the attachment bytes as ``content["data"]`` (base64).
    We decode them and route to the shared media cache by MIME type, returning
    the cached absolute path so the caller can populate ``media_urls``. Returns
    ``None`` when there are no bytes (over the sidecar's inline cap or a failed
    read) or when caching fails, so the caller can fall back to a text marker.
    """

    data_b64 = content.get("data")
    if not data_b64:
        return None

    try:
        raw = base64.b64decode(data_b64)
    except (ValueError, TypeError) as exc:
        logger.warning("failed to decode inbound attachment bytes: %s", exc)
        return None

    mime = (mime or "").lower()
    suffix = Path(name).suffix if name else ""

    try:
        if mime.startswith("image/"):
            ext = suffix or _IMAGE_EXT_BY_MIME.get(mime, ".jpg")
            try:
                return cache_image_from_bytes(raw, ext)
            except ValueError:
                # Bytes don't look like a supported image (e.g. HEIC magic) --
                # still deliver them as a document rather than dropping them.
                return cache_document_from_bytes(raw, name)

        if force_audio or mime.startswith("audio/"):
            ext = suffix or _AUDIO_EXT_BY_MIME.get(mime, ".m4a" if force_audio else ".mp3")
            return cache_audio_from_bytes(raw, ext)

        # Video, application/*, and everything else -> document cache.
        return cache_document_from_bytes(raw, name)
    except Exception as exc:
        logger.warning("failed to cache inbound attachment %s: %s", name, exc)
        return None


# ---------------------------------------------------------------------------
# Standalone (out-of-process) send for cron deliveries when the gateway is not
# co-resident. Reuses a live sidecar already listening on the configured port
# (cron processes cannot spawn the sidecar themselves).
# ---------------------------------------------------------------------------


async def _standalone_send(
    pconfig: PlatformConfig,
    chat_id: str,
    message: str,
    *,
    thread_id: Optional[str] = None,  # noqa: ARG001 -- Spectrum has no threads yet
    media_files: Optional[list] = None,
    force_document: bool = False,  # noqa: ARG001 -- iMessage auto-detects file kind
) -> Dict[str, Any]:
    """Deliver a message from a process with no live gateway connection.

    This is the cron and one-shot sender path: the caller has a
    `PlatformConfig` but no `PhotonAdapter`. The function borrows a sidecar
    that an already-running gateway left listening on the loopback port,
    discovering its address and token from ``PHOTON_SIDECAR_TOKEN`` /
    ``PHOTON_SIDECAR_PORT`` or the shared state file the adapter publishes.

    Text is sent before media so it leads the thread, each file goes out as
    its own ``/send-attachment`` call, and every path is re-validated with
    ``validate_media_delivery_path`` before it is handed to the Node process.

    Args:
        pconfig: Platform config for this platform.
        chat_id: Spectrum space id to post into.
        message: Text body; truncated to ``_MAX_MESSAGE_LENGTH``. An empty
            string skips the text step and sends media only.
        thread_id: Unused; Spectrum has no reply threads.
        media_files: ``(path, is_voice)`` pairs, as produced by
            `BasePlatformAdapter.filter_media_delivery_paths`.
        force_document: Unused; iMessage auto-detects the file kind.

    Returns:
        ``{"success": True, "message_id": ...}`` on delivery, or an
        ``{"error": ...}`` dict describing the failure. Never raises.
    """

    extra = pconfig.extra or {}
    state = _read_sidecar_state()
    port = _coerce_port(
        extra.get("sidecar_port") or os.getenv("PHOTON_SIDECAR_PORT") or state.get("port"),
        _DEFAULT_SIDECAR_PORT,
    )
    bind = str(state.get("bind") or os.getenv("PHOTON_SIDECAR_BIND") or _DEFAULT_SIDECAR_BIND)
    token = get_env_value("PHOTON_SIDECAR_TOKEN") or os.getenv("PHOTON_SIDECAR_TOKEN")
    if not token and isinstance(state.get("token"), str):
        token = state["token"]

    if not token:
        return {
            "error": (
                "Photon standalone send requires a running sidecar. Start the gateway once so it "
                "publishes the sidecar state file, or set PHOTON_SIDECAR_TOKEN."
            )
        }

    base = f"http://{bind}:{port}"
    headers = {"X-Encre-Sidecar-Token": token}
    last_message_id: Optional[str] = None

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            # 1. Text body first (if any), so it leads the conversation.
            if message:
                text = message if _markdown_enabled() else strip_markdown(message)
                if len(text) > _MAX_MESSAGE_LENGTH:
                    text = text[:_MAX_MESSAGE_LENGTH]
                send_body: Dict[str, Any] = {
                    "spaceId": chat_id,
                    "text": text,
                    "clientMessageId": secrets.token_hex(16),
                }
                if _markdown_enabled():
                    send_body["format"] = "markdown"

                resp = await client.post(f"{base}/send", json=send_body, headers=headers)
                if resp.status_code != 200:
                    return {"error": f"sidecar returned {resp.status_code}: {(resp.text or '')[:200]}"}

                data = resp.json() or {}
                if not isinstance(data, dict) or not data.get("ok"):
                    error = data.get("error") if isinstance(data, dict) else None
                    return {"error": error or "sidecar reported failure"}

                last_message_id = data.get("messageId")

            # 2. Each attachment as a separate /send-attachment call.
            for item in media_files or []:
                try:
                    media_path, is_voice = item
                except (TypeError, ValueError):
                    logger.warning("standalone send skipping malformed media entry")
                    continue

                safe_path = validate_media_delivery_path(str(media_path))
                if not safe_path:
                    logger.warning("standalone send skipping unsafe path")
                    continue

                guessed, _ = mimetypes.guess_type(safe_path)
                att_body: Dict[str, Any] = {
                    "spaceId": chat_id,
                    "path": safe_path,
                    "kind": "voice" if is_voice else "attachment",
                }
                if guessed:
                    att_body["mimeType"] = guessed

                resp = await client.post(f"{base}/send-attachment", json=att_body, headers=headers)
                if resp.status_code != 200:
                    return {"error": f"sidecar returned {resp.status_code}: {(resp.text or '')[:200]}"}

                data = resp.json() or {}
                if not isinstance(data, dict) or not data.get("ok"):
                    error = data.get("error") if isinstance(data, dict) else None
                    return {"error": error or "sidecar reported failure"}

                last_message_id = data.get("messageId") or last_message_id

        return {"success": True, "message_id": last_message_id}
    except Exception as exc:
        return {"error": f"Photon standalone send failed: {exc}"}


def _build_adapter(config):
    """Adapter factory for the ``photon`` platform registry entry.

    Called by `encre.gateway.run.GatewayRunner` when it resolves
    ``Platform.PHOTON`` to a live adapter, so it must not perform I/O or
    block; sidecar startup is deferred to `PhotonAdapter.connect`.

    Args:
        config: The `PlatformConfig` assembled from ``config.yaml`` plus
            environment overrides.

    Returns:
        A new, not-yet-connected `PhotonAdapter`.
    """

    return PhotonAdapter(config)
