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

__doc__ = """Composition root wiring the agent runtime to the network.

:class:`EncreServer` is the composition root of the Python side of Encre: it
owns every long-lived manager (sessions, gateway adapters, automation
scheduler, plugin host) and hands them to the single
:class:`encre_agent.transport.ws.EncreWSHandler` that decodes all client messages.
Two network surfaces share one TCP port:

* the agent WebSocket at ``/ws``, used by the Electron desktop renderer and
  any headless driver, and
* the HTTP admin surface handled by :func:`encre_agent.server.admin.handle_admin`,
  reached through the ``process_request`` hook the websockets library calls
  before any upgrade.

The port begins listening first -- the "server ready" signal the desktop main
process waits on -- and the expensive or network-bound subsystems come up
afterwards in background tasks, so a slow import never delays readiness.
Shutdown runs in the strict reverse order.  :func:`run_server` is the
synchronous entry point used by the CLI and the background service wrapper
in :mod:`encre_agent.server.service`.
"""

import asyncio
import contextlib
import ipaddress
import mimetypes
import ssl
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import websockets
from encre import EncreConfig
from encre.capabilities.fs import write_bytes
from encre_agent.code_mode import install_code_mode_tool
from encre_agent.crypto import ensure_keyfile
from encre_agent.gateway.delivery import clear_active_gateway_runner, set_active_gateway_runner
from encre_agent.gateway.run import GatewayRunner
from encre_agent.migration import (
    migrate_connector_layout,
    migrate_firmiana_sessions,
    migrate_legacy_data_layout,
    migrate_legacy_workspace_layout,
    migrate_session_id_renames,
)
from encre import PluginHost
from encre import collect_tool_meta as _collect_tool_meta
from encre_agent.provider_catalog import install_providers
from encre import EncreScheduler
from encre_agent.server.admin import handle_admin
from encre_agent.server.session_manager import FIRMIANA_SESSION_ID, ZOMBIE_SILENCE_SECONDS, SessionManager
from encre_agent.transport.ws import EncreWSHandler

from encre.logging_config import get_logger, setup_logging

logger = get_logger("encre_agent.server")


# Ensure product-layer provider adapters exist before the server starts
# serving ``create_backend`` calls.  Idempotent.
install_providers()


def _ensure_server_tls(host: str) -> ssl.SSLContext:
    """Build the server TLS context, generating a self-signed pair on first use.

    The desktop client connects over ``wss://`` and ``https://`` only, so the
    listener has to speak TLS even on loopback.  Trust is established by pinning
    the certificate's SHA-256 fingerprint on the client side rather than by a
    public CA, which is why the pair is generated locally and persisted under
    ``<data>/tls``.

    Args:
        host: Bind host, used as the certificate common name.

    Returns:
        A server-side :class:`ssl.SSLContext` that serves the generated pair.

    Raises:
        OSError: When the data directory or the key file cannot be written.
    """
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    from encre_agent.paths import get_data_dir

    tls_dir = Path(get_data_dir("tls"))
    cert_path = tls_dir / "cert.pem"
    key_path = tls_dir / "key.pem"
    if not cert_path.exists() or not key_path.exists():
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name(
            [
                x509.NameAttribute(NameOID.COMMON_NAME, host),
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Encre Agent"),
            ]
        )
        now = datetime.now(timezone.utc)
        san = [x509.DNSName(host), x509.DNSName("localhost")]
        with contextlib.suppress(ValueError):
            san.append(x509.IPAddress(ipaddress.ip_address(host)))
        san.append(x509.IPAddress(ipaddress.ip_address("127.0.0.1")))
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=3650))
            .add_extension(x509.SubjectAlternativeName(san), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256())
        )
        tls_dir.mkdir(parents=True, exist_ok=True)
        write_bytes(
            key_path,
            key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            ),
            mode=0o600,
        )
        write_bytes(cert_path, cert.public_bytes(serialization.Encoding.PEM))
        logger.info("Generated self-signed TLS certificate at %s", cert_path)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(str(cert_path), str(key_path))
    return context


class EncreServer:
    """Composition root wiring the agent runtime to the network.

    Owns the :class:`~encre_agent.server.session_manager.SessionManager`, the
    code-index manager, the adapter (gateway) manager and the automation
    scheduler, and serves both the agent WebSocket (via
    :class:`~encre_agent.transport.ws.EncreWSHandler`) and the HTTP admin endpoints.

    Invariants:

    * Exactly one :class:`EncreWSHandler` exists and every manager is passed
      to it.  No manager is handed to any second surface, because the handler
      is the only place client messages are decoded.
    * The plugin host is attached to the shared plugin registry before
      discovery runs, so auto-activation side effects land on this server's
      host rather than on some other process's host.
    * Background tasks created during :func:`start` are recorded so
      :func:`stop` can cancel them; forgetting one leaves an un-awaited task
      that outlives the server.

    Lifecycle: construct -> :func:`start` (bind port, spawn subsystems) ->
    :func:`serve_forever` -> :func:`stop` (reverse teardown).  The object is
    bound to one event loop; :func:`stop` must be awaited on the same loop
    that :func:`start` used.
    """

    #: Image file extensions served from a plugin's package root under
    #: ``/plugin-assets``.  A plugin ships its own icon, so its picture files
    #: are readable by any local page; nothing else inside that root is
    #: exposed.
    _ASSET_IMAGE_SUFFIXES = frozenset({".svg", ".png", ".webp", ".gif", ".jpg", ".jpeg", ".ico"})

    def __init__(
        self,
        host: str = "localhost",
        port: int = 7110,
        config: EncreConfig | None = None,
        max_concurrent: int = 20,
        idle_timeout: float = 3600.0,
        scheduler: EncreScheduler | None = None,
        tls: bool = False,
    ) -> None:
        """Build the managers without starting any I/O.

        Construction is synchronous and network-free by design, so the caller
        can build the object on any thread and defer all I/O to :func:`start`.
        Construction order matters: the session manager and adapter manager
        must exist before the WebSocket handler is built, because the handler
        captures every collaborator by reference in its own constructor.

        Args:
            host: Interface to bind.
            port: Port to bind; ``0`` lets the OS assign one.
            config: Resolved configuration; a fresh
                :class:`encre.config.EncreConfig` is created when omitted.
            max_concurrent: Session manager concurrency ceiling.
            idle_timeout: Seconds an idle session survives before the cleanup
                loop reaps it.
            scheduler: An externally owned scheduler for embedding hosts
                that already manage automation-job lifecycle.
            tls: Serve the WebSocket and the HTTP admin endpoints over TLS with
                a locally generated self-signed certificate.  Enabled by
                default in the desktop product; the plaintext listener remains
                available for in-process testing and for hosts that terminate
                TLS themselves.
        """
        self.host = host
        self.port = port
        self.tls = tls
        self.config = config or EncreConfig()
        self._plugin_host = PluginHost()
        # Seed the built-in tool UI catalog first, so every connected client
        # receives each tool's own icon/label/card before any plugin
        # activates.  Plugin activation later swaps this list for the merged
        # builtin + plugin catalog via ``set_tool_meta_entries``.
        with contextlib.suppress(Exception):  # pragma: no cover - harness tool catalog is optional
            self._plugin_host.set_tool_meta_entries(_collect_tool_meta(include_builtin=True))
        # One-time rename of the legacy workspace tree and its channel tag, run
        # before any session, workspace or settings store reads the data root.
        with contextlib.suppress(Exception):
            migrate_legacy_workspace_layout()
        # One-time fold of the legacy duplicate stores (evolution/, session/,
        # two loose JSON files) into the directories that own them.
        with contextlib.suppress(Exception):
            migrate_legacy_data_layout()
        # One-time fold of the connector-era layout: top-level identity/rules/
        # plugin-state/event/audit/sandbox trees and root-level connector
        # credential files into the subtrees that own them (layout v4).
        with contextlib.suppress(Exception):
            migrate_connector_layout()
        # Relocate sessions whose id was renamed (eok-main -> firmiana-main) into
        # their canonical directory; self-guarding, so it costs one probe per
        # start when there is nothing to do.
        with contextlib.suppress(Exception):
            migrate_session_id_renames()
        # Copy existing Firmiana session trees (firmiana-main + autonomy-* self
        # runs) from the legacy global stores into <data>/firmiana/; additive
        # and idempotent, rebuilding the old location as a backup.
        with contextlib.suppress(Exception):
            migrate_firmiana_sessions()
        self._manager = SessionManager(
            max_concurrent=max_concurrent,
            idle_timeout=idle_timeout,
        )
        self._adapter_manager = GatewayRunner(
            session_manager=self._manager,
            config=self.config,
            status_callback=self._broadcast_gateway_status,
            plugin_host=self._plugin_host,
        )
        set_active_gateway_runner(self._adapter_manager)
        # Build the embedded automation scheduler, or reuse the one handed in
        # by an embedding host.
        self._scheduler = scheduler or EncreScheduler()
        self._ws_handler = EncreWSHandler(
            self._manager,
            config=self.config,
            adapter_manager=self._adapter_manager,
            scheduler=self._scheduler,
            plugin_host=self._plugin_host,
        )
        self._plugin_host._ws_broadcaster = self._ws_handler
        self._cleanup_task: asyncio.Task[None] | None = None
        self._plugin_warmup_task: asyncio.Task[None] | None = None
        # True once the shared registry's change listener has been attached
        # (guards a repeated warmup from double-binding the mirror).
        self._registry_listener_bound = False
        # Created once plugin warmup finishes; watches plugin directories.
        self._hot_reloader: Any | None = None
        # Runs the daily ea-cwh central-index upgrade and market_catalog push.
        self._market_refresher: Any | None = None
        self._background_tasks: set[asyncio.Task[Any]] = set()
        # The loop :func:`start` runs on, captured so cross-thread producers
        # (the Firmiana exit) can marshal a broadcast back onto it.
        self._loop: asyncio.AbstractEventLoop | None = None
        # Plugin name to package directory map, filled during warmup so that
        # ``/plugin-assets/<name>/<relpath>`` can serve the files an EA
        # package ships for the UI: its ``ui/`` bundle and its ``assets/``
        # images (a plugin's own icon file lives there -- the app never
        # supplies an icon on a plugin's behalf).
        self._plugin_asset_dirs: dict[str, Path] = {}

    @property
    def session_manager(self) -> SessionManager:
        """Return the server-owned session manager (the launcher seam).

        Embedding hosts route work through the same session store the network
        surfaces use, without touching ``_manager`` directly.
        """
        return self._manager

    @property
    def scheduler(self) -> EncreScheduler:
        """Return the embedded automation scheduler (the launcher seam).

        Callers that inject a scheduler through :func:`__init__` read it back
        through this seam instead of keeping their own reference to a
        possibly-defaulted one.
        """
        return self._scheduler

    async def _handle_connection(self, ws) -> None:
        """Route a WebSocket connection to the shared message handler.

        The websockets library invokes this once per accepted connection and
        keeps it running for that connection's lifetime.  The exception guard
        is the connection-level fault boundary: an unhandled raise here would
        only close the one connection, but it would also escape as a task
        exception with no log trail, so each failure is logged with its
        traceback.

        Args:
            ws: The websockets connection object for one client.
        """
        try:
            await self._ws_handler.handle(ws)
        except Exception:
            logger.exception("Unhandled error in WebSocket handler")

    def _on_firmiana_event(self, payload: dict[str, Any]) -> None:
        """Push one proactive Firmiana message to every connected client *and* persist it.

        This is the server-initiated Firmiana exit.  It forwards a fully-formed
        ``firmiana_message`` payload (``session_id``/``text``/``kind`` plus optional
        ``evidence``/``ts``, matching :func:`encre_agent.server.protocol.encode_firmiana_message`)
        through the shared WebSocket broadcaster.  It touches no client request
        and no harness turn: a client that never sends a run still receives the
        frame.

        Beyond the broadcast, the report is also appended to the ``firmiana-main``
        transcript as an ``assistant`` message and persisted, so the proactive
        voice is part of the conversation history — reopening Firmiana replays it
        rather than losing it.  ``add_message`` with role ``assistant`` is
        turn-safe: it CONTINUES the current real-user turn (or seeds the
        transcript before one exists) instead of opening a stray turn.  The
        ``firmiana-main`` session is created on demand via
        :meth:`SessionManager.load_or_create_session` (it is not an
        ``autonomy-`` id, so it is a real, resumable conversation).

        The cross-thread hop mirrors ``_on_evolution_event`` in :func:`start`:
        when the caller already runs on the server loop we schedule the work
        with ``create_task``; when it comes from another thread (the harness
        evolution surface) we hand it to the loop with
        ``run_coroutine_threadsafe``.  If :func:`start` has not run yet there is
        no loop to push on, so the message is dropped.

        Args:
            payload: The ``firmiana_message`` frame body.
        """

        async def _push() -> None:
            logger.info(
                "firmiana message broadcast session=%s kind=%s",
                payload.get("session_id", ""),
                payload.get("kind", ""),
            )
            await self._ws_handler.broadcast_event("firmiana_message", payload)
            await self._persist_firmiana_message(payload)

        server_loop = self._loop
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is not None and running is server_loop:
            running.create_task(_push())
        elif server_loop is not None:
            asyncio.run_coroutine_threadsafe(_push(), server_loop)

    async def _persist_firmiana_message(self, payload: dict[str, Any]) -> None:
        """Append one proactive Firmiana report to the ``firmiana-main`` transcript.

        Best-effort: a persistence failure must never break the broadcast that
        already went out, so every error is logged and swallowed.  The blocking
        session load and the transcript append run off the loop via
        :func:`asyncio.to_thread`; the disk write goes through
        :meth:`SessionManager._save_session_async` (executor-backed).
        """
        text = str(payload.get("text") or "").strip()
        if not text:
            return
        try:
            info = await asyncio.to_thread(self._manager.load_or_create_session, FIRMIANA_SESSION_ID)

            def _append() -> None:
                info.metadata["origin"] = "firmiana"
                info.metadata["channel"] = "firmiana"
                info.agent.session.metadata["origin"] = "firmiana"
                info.agent.session.metadata["channel"] = "firmiana"
                info.agent.session.add_message("assistant", text)

            await asyncio.to_thread(_append)
            await self._manager._save_session_async(info)
        except Exception:
            logger.debug("failed to persist proactive message", exc_info=True)

    def _call_plugin_http(self, path: str, request_headers) -> tuple[int, str, list[tuple[str, str]]] | None:
        """Dispatch an admin HTTP path to a matching plugin route, best effort.

        Plugin routes are prefix-matched: a registered route
        ``{method, path: '/plugin/foo/', handler}`` matches ``/plugin/foo/bar``.
        The handler receives ``(path, query, request_headers)`` and returns
        ``(status, body, headers)``.

        Matching rules: a registered method, when present, must equal the
        request method case-insensitively; an empty registered method is a
        wildcard and matches anything.  Path matching accepts an exact hit or
        a prefix hit, trying the slash-terminated form first so ``/plugin/foo``
        does not match ``/plugin/foobar``.

        Any exception inside a plugin handler is caught and logged rather than
        raised: a broken third-party route must not take the admin surface
        down with it.

        Args:
            path: The request target path.
            request_headers: Headers; the pseudo-header ``:method`` carries
                the HTTP verb, which is how websockets exposes it.

        Returns:
            The handler's ``(status, body, headers)`` tuple with the header
            list defaulted to empty, or ``None`` when no route matched.
        """
        try:
            method = (request_headers or {}).get(":method", "") or ""
            routes = self._plugin_host.http_routes
            if not routes:
                return None
            for route in routes:
                rpath = route.get("path", "")
                rmethod = (route.get("method") or "").upper()
                if rmethod and method and rmethod != method.upper():
                    continue
                if path == rpath or (rpath and path.startswith(rpath.rstrip("/") + "/")) or (rpath and path.startswith(rpath)):
                    handler = route.get("handler")
                    if handler is None:
                        continue
                    result = handler(path, request_headers)
                    if result is None:
                        continue
                    status, body, header_list = result
                    if header_list is None:
                        header_list = []
                    return status, body, header_list
        except Exception:
            logger.exception("Plugin HTTP route dispatch failed")
        return None

    def _serve_plugin_asset(self, path: str) -> tuple[int, str, dict[str, str]] | None:
        """Serve one plugin-bundled frontend file.

        ``/plugin-assets/<plugin_name>/<relpath>`` is resolved inside that
        plugin's own package directory, restricted to two roots:

        * ``ui/`` -- the plugin's front-end bundle, addressed relative to it
          (``index.html``, or the documented ``ui/index.html``) with whatever
          file types it loads.  The bundle may sit at ``<pkg>/ui`` or inside
          the plugin's Python module (``<pkg>/<module>/ui``, what
          ``encre-plugin init`` scaffolds and the wheel ships);
        * the package itself, restricted to :data:`_ASSET_IMAGE_SUFFIXES` --
          so a manifest can name the icon file it ships (``icon =
          "assets/icon.svg"``) and nothing else in the package is reachable.

        Path traversal is blocked by resolving the joined path and confirming
        it stays inside the root it was asked for.

        The traversal check compares resolved absolute paths rather than
        string prefixes, because ``ui/../package.json`` and a directory
        literally named ``ui-foo`` both pass a naive prefix test.  The plugin
        name itself is not resolved through the registry here: the mapping in
        :attr:`_plugin_asset_dirs` is the allow-list, so an unknown name is a
        404 rather than a chance to name an arbitrary directory.  Restricting
        the package root to picture extensions is what stops that same route
        from reading a package's source or data files.

        SVG is served as ``image/svg+xml`` and is only ever referenced from
        an ``<img>`` element: a script inside an SVG loaded that way does not
        run (the document is isolated), which is not true of inlined markup.

        Args:
            path: The full request path.

        Returns:
            ``(200, bytes, headers)`` on success; a status tuple for
            traversal (403), missing file (404) or read failure (500);
            ``None`` when the path is not shaped like an asset request or
            the plugin is unknown, letting the caller fall through to 404.
        """
        try:
            _, _, name, relpath = path.split("/", 3)
        except ValueError:
            return None
        pkg_dir = self._plugin_asset_dirs.get(name)
        if pkg_dir is None or not relpath:
            return None
        # ``encre-plugin init`` ships the front-end bundle inside the Python
        # module directory (``<pkg>/<module>/ui/panel.html``) so the wheel
        # carries it as package data; older packages keep a top-level ``ui/``.
        # Both layouts are the plugin's own UI root, nothing else is.
        roots = [pkg_dir / "ui"]
        for child in sorted(pkg_dir.iterdir()):
            if child.is_dir() and (child / "__init__.py").is_file() and (child / "ui").is_dir():
                roots.append(child / "ui")
        if Path(relpath).suffix.lower() in self._ASSET_IMAGE_SUFFIXES:
            roots.append(pkg_dir)
        # ``ui_providers.entry_point`` is documented as ``ui/panel.html`` but
        # the UI root below is already ``<pkg>/ui``.  Accept both spellings so
        # an existing package does not silently 404 (the old join produced
        # ``<pkg>/ui/ui/panel.html``).
        relpaths = [relpath]
        if relpath.startswith("ui/"):
            relpaths.insert(0, relpath[3:])
        for root in roots:
            if not root.is_dir():
                continue
            resolved_root = root.resolve()
            for candidate in relpaths:
                target = (resolved_root / candidate).resolve()
                try:
                    target.relative_to(resolved_root)
                except ValueError:
                    return 403, "Forbidden", {"Content-Type": "text/plain"}
                if not target.is_file():
                    continue
                try:
                    payload = target.read_bytes()
                except OSError:
                    return 500, "Read Failed", {"Content-Type": "text/plain"}
                content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
                return 200, payload, {"Content-Type": content_type}
        return 404, "Not Found", {"Content-Type": "text/plain"}

    def _safe_broadcast_automation_update(self, job: Any) -> None:
        """Broadcast an automation update, logging in place of raising.

        Called by the scheduler's on_complete callback.  The scheduler invokes
        this synchronously from _execute_job inside the event loop thread.
        The broadcast is fire-and-forget, so an exception raised deep inside a
        renderer write would otherwise propagate into the scheduler's job
        completion path and read as a job failure.

        Args:
            job: The completed automation job record, serialised by the
                handler into the protocol frame.
        """
        try:
            meta = getattr(job, "metadata", None)
            is_firmiana = isinstance(meta, dict) and str(meta.get("origin") or "") == "firmiana"
            if not is_firmiana:
                self._ws_handler.broadcast_automation_update(job)
        except Exception:
            logger.exception("broadcast_automation_update failed")
        try:
            from encre_agent.firmiana.actions import notify_task_completion

            notify_task_completion(job)
        except Exception:
            logger.exception("Firmiana task completion notifier failed")

    async def start(self) -> None:
        """Bind the port and start every subsystem.

        The ordering below matters and must be read top to bottom:

        1. Import websockets and fail fast, before anything is allocated.
        2. Install ``process_request`` and begin listening.  This is the
           readiness boundary: from this moment the desktop main process can
           connect, so everything afterwards must tolerate a client that
           arrives early.
        3. Resolve the OS-assigned port when ``port == 0`` and emit the ready
           lines.  The ``print`` is deliberate: the desktop main process
           parses stdout, not the log file, to learn the port.
        4. Start subsystems in the order a request would touch them, each in
           its own try/except, so one failing component degrades the server
           instead of blocking it from serving.
        """

        logger.info("Starting encre server on %s:%s", self.host, self.port)

        async def process_request(path, request_headers):
            """Decide, per inbound request, whether to accept or answer it inline.

            This is the ``process_request`` hook passed to ``websockets.serve``.
            It runs before the WebSocket handshake and is the single place where
            cross-transport concerns are resolved -- which hosts may connect,
            which paths are WS upgrades, which paths serve plugin assets, and
            which paths fall through to the HTTP admin API.

            Args:
                path: The request path, or an empty value for the WS endpoint.
                request_headers: The raw request headers, used for the local
                    origin check and forwarded to the admin handler.

            Returns:
                ``None`` to let ``websockets`` continue the handshake, or an
                ``(status, headers, body)`` tuple answering the request inline.

            Note:
                The origin check runs first and rejects foreign origins
                outright; the desktop renderer connects from ``file://`` or
                custom schemes, never from a page on another host. Admin calls
                are dispatched through ``asyncio.to_thread`` because several
                of them shell out to git, and doing that inline would freeze
                every live agent session in the process.
            """
            # Reject any cross-site browser handshake (drive-by WebSocket
            # hijacking): the desktop renderer connects over file:///custom
            # schemes or Node, never from an http(s) page on another host.
            from encre_agent.server.admin import _origin_is_local

            if not _origin_is_local(request_headers):
                return (403, [("Content-Type", "text/plain")], b"Forbidden")
            if path and path.startswith("/ws"):
                return None  # Let websockets continue the handshake
            # Serve plugin-bundled frontend assets before the admin routes.
            if path.startswith("/plugin-assets/"):
                result = self._serve_plugin_asset(path)
                if result is None:
                    return (404, [], b"Not Found")
                status, body, headers_dict = result
                if isinstance(body, str):
                    body = body.encode()
                header_list = list(headers_dict.items())
                return (status, header_list, body)
            # Handle HTTP admin endpoints.  Some of them (git status/diff/
            # push/pull/...) shell out to git with timeouts of up to 60s;
            # running that inline would freeze the whole event loop and every
            # live agent session, so the work goes to a worker thread.
            result = await asyncio.to_thread(handle_admin, path, self._manager, request_headers)
            if result is None:
                # Try the prefix-matched plugin HTTP routes next.
                try:
                    result = await asyncio.to_thread(self._call_plugin_http, path, request_headers)
                except Exception:
                    result = None
            if result is None:
                return (404, [], b"Not Found")
            status, body, header_list = result
            if isinstance(body, str):
                body = body.encode()
            return (status, header_list, body)

        ssl_context = _ensure_server_tls(self.host) if self.tls else None
        self._ws_server = await websockets.serve(
            self._handle_connection,
            self.host,
            self.port,
            process_request=process_request,
            ssl=ssl_context,
            # Keepalive must tolerate long model responses: a slow stream burst
            # (or a briefly saturated renderer) can delay keepalive pong
            # processing, so a generous 60s timeout is configured below rather
            # than a tight budget that would kill a healthy connection with
            # `1011 keepalive ping timeout`.
            ping_interval=30,
            ping_timeout=60,
            max_size=10 * 1024 * 1024,  # 10MB inbound message cap
        )
        # Read back the port the OS actually assigned when port == 0.
        actual_port = self.port
        if actual_port == 0 and self._ws_server.sockets:
            actual_port = self._ws_server.sockets[0].getsockname()[1]

        # Capture the server loop so cross-thread producers (the Firmiana exit)
        # can marshal broadcasts back onto it.
        self._loop = asyncio.get_running_loop()

        self._cleanup_task = asyncio.create_task(self._cleanup_loop())

        # Warm up the shared plugin registry in the background, so the first
        # session creation never blocks the event loop on hundreds of imports.
        self._plugin_warmup_task = asyncio.create_task(self._warmup_plugins())

        # Once warmup finishes, fire the plugin startup lifecycle hooks so
        # plugins can bind resources or start background loops.
        async def _fire_plugin_startup_after_warmup() -> None:
            """Fire the plugin startup lifecycle hook once warmup completes.

            Sequencing matters: plugins are imported during registry warmup, and
            their startup hook must run only after those imports have finished,
            otherwise a plugin would start a background loop referencing code
            that is still being loaded. Awaiting the warmup task here is what
            enforces that order without blocking :meth:`start`.

            Note:
                Both awaits are wrapped in ``contextlib.suppress`` because this
                is a fire-and-forget background task: a plugin that fails to
                import or raises in its startup hook must not take down server
                startup, only log the degraded plugin set.
            """
            with contextlib.suppress(Exception):
                await self._plugin_warmup_task
            with contextlib.suppress(Exception):
                await self._plugin_host.fire_lifecycle("startup")

        _lt = asyncio.ensure_future(_fire_plugin_startup_after_warmup())
        self._background_tasks.add(_lt)

        # Keep the Firmiana session resident: autonomous self-runs execute
        # through a live loop's delegation engine, so without any resident
        # loop (desktop closed, headless server) the governor heartbeat had
        # nothing to run on.  Loading it after warmup gives the governor a
        # real execution host for as long as this server process is alive.
        _ft = asyncio.ensure_future(self._ensure_firmiana_resident())
        self._background_tasks.add(_ft)

        # Sync adapter configs (from saved settings) into EncreConfig so that
        # the frontend sees adapter_* keys in config_data immediately -- not
        # "not configured".  Only the actual adapter connection (HTTP/WS) is
        # deferred to a background task.
        saved_config: dict[str, Any] = {}
        try:
            from encre_agent.settings_manager import load_settings

            saved_config = load_settings()
            if saved_config:
                adapter_cfgs: dict[str, dict[str, Any]] = {}
                for k, v in saved_config.items():
                    if k.startswith("adapter_"):
                        # Settings are stored flat as adapter_<name>_<field>;
                        # split on the first two underscores so field names
                        # with underscores stay intact.
                        parts = k.split("_", 2)
                        if len(parts) >= 3:
                            adapter_cfgs.setdefault(parts[1], {})[parts[2]] = v
                if adapter_cfgs:
                    self.config.adapter_configs.update(adapter_cfgs)
                    logger.info("Loaded adapter configs from saved settings: %s", list(adapter_cfgs.keys()))
        except Exception as e:
            logger.warning("Failed to load adapter configs from settings: %s", e)

        # The browser tool reads this process-global URL template at navigate
        # time.  Restore it here as well as on configure/context snapshots so
        # headless IM and automation sessions do not silently fall back to the
        # built-in provider merely because no desktop client requested config.
        try:
            from encre import set_search_engine_url

            if "default_search_engine_url" in saved_config:
                search_url = saved_config.get("default_search_engine_url")
            else:
                search_url = getattr(self.config, "default_search_engine_url", "")
            set_search_engine_url(str(search_url or ""))
        except Exception as e:
            logger.warning("Failed to apply search engine settings: %s", e)

        # The network proxy must be live before any adapter or backend opens a
        # socket: every HTTP stack in this process reads the standard proxy env
        # vars that apply_network_proxy mirrors from the saved settings
        # (General -> Network).  Applying it after the adapter manager started
        # meant connectors had already opened their (direct) connections with
        # the previous tunnel -- or none.
        try:
            from encre import apply_network_proxy

            proxy_settings = dict(saved_config)
            proxy_settings["fetch_domain_policy"] = getattr(self.config, "fetch_domain_policy", {})
            apply_network_proxy(proxy_settings)
            from encre.ssrf import set_fetch_domain_policy

            set_fetch_domain_policy(proxy_settings["fetch_domain_policy"])
        except Exception as e:
            logger.warning("Failed to apply network proxy settings: %s", e)

        # Start the gateway runner, which manages the adapter lifecycle.
        try:
            await self._adapter_manager.start()
        except Exception as e:
            logger.error("Failed to start gateway runner: %s", e)
            logger.warning("Gateway not available -- QQ, Telegram, etc. will not connect")

        # Start the adapter connections in the background (network I/O is slow).
        _t = asyncio.ensure_future(self._start_adapters())
        self._background_tasks.add(_t)

        # Boot the embedded automation scheduler.
        try:
            await self._scheduler.start(self._make_scheduler_agent_factory())
            # Register the callback so the frontend is told when jobs complete.
            self._scheduler.on_job_complete(lambda job: self._safe_broadcast_automation_update(job))
            self._scheduler.on_job_progress(
                lambda job, event_type, event_data: self._ws_handler.broadcast_automation_progress(job, event_type, event_data)
            )
            logger.info("Automation scheduler started (poll_interval=30s)")
        except Exception as e:
            logger.warning("Failed to start automation scheduler: %s", e)

        # Commitment wakeups: the autonomy governor's single commitment scan
        # (harness side) announces each stage transition as a
        # ``commitment_due`` surface event; this watcher only converts one
        # announcement into a scheduler wake.  No scan loop of its own.
        try:
            from encre import CommitmentWatcher
            from encre.improve.evolution.engine import get_shared_evolution_engine

            def _commitment_push_gateways() -> list[str]:
                """Return connected adapter names at dispatch time (fresh, never cached)."""
                try:
                    status = self._adapter_manager.get_status()
                except Exception:
                    return []
                return [str(adapter.get("name")) for adapter in (status.get("adapters") or []) if adapter.get("connected")]

            self._commitment_watcher = CommitmentWatcher(
                scheduler=self._scheduler,
                push_gateways=_commitment_push_gateways,
            )

            def _on_commitment_due(kind: str, event: Any) -> None:
                """Route one governor commitment announcement to the watcher."""
                if str(kind or "") != "commitment_due":
                    return
                raw = event if isinstance(event, dict) else getattr(event, "payload", None)
                payload = raw if isinstance(raw, dict) else {}
                try:
                    self._commitment_watcher.on_commitment_due(payload)
                except Exception:
                    logger.warning("commitment wake dispatch failed", exc_info=True)

            get_shared_evolution_engine().add_event_listener(_on_commitment_due)
            logger.info("Commitment watcher wired to the autonomy governor scan")
        except Exception as e:
            logger.warning("Failed to wire commitment watcher: %s", e)

        # Daily central-repository index refresh upgrades the ea-cwh
        # package and broadcasts a market_catalog frame when the index
        # fingerprint changes.  The first paint does not wait for it: every
        # connection receives the locally readable catalog on connect.
        try:
            from encre_agent.market_catalog import MarketCatalogRefresher

            async def _broadcast_market_catalog(payload: dict[str, Any]) -> None:
                await self._ws_handler.broadcast_event("market_catalog", payload)

            self._market_refresher = MarketCatalogRefresher(on_update=_broadcast_market_catalog)
            await self._market_refresher.start()
            logger.info("Market catalog refresher started (interval=24h)")
        except Exception as e:
            logger.warning("Failed to start market catalog refresher: %s", e)

        # Self-evolution live mirror: forwards the shared engine's mirrored
        # bus events (autonomy self-runs, funnel verdicts, fresh memory
        # candidates) plus non-bus engine notifications (the consolidation's
        # completion, announced from its timer thread) to every renderer as
        # ``evolution_event`` frames, so the evolution graph and its node
        # drawer refresh in real time.
        try:
            from encre import get_shared_evolution_engine

            server_loop = asyncio.get_running_loop()

            def _on_evolution_event(kind: str, event: Any) -> None:
                # Firmiana messages ride the same surface-listener door but have
                # their own frame type and their own listener below; skip them
                # here so an Firmiana report is never also mirrored as an
                # ``evolution_event`` (one message, one surface).
                if str(kind or "").startswith("firmiana_"):
                    return
                payload = {
                    "kind": str(kind or ""),
                    "session_id": str(getattr(event, "session_id", "") or ""),
                    "payload": getattr(event, "payload", None),
                }

                async def _push() -> None:
                    await self._ws_handler.broadcast_event("evolution_event", payload)

                try:
                    running = asyncio.get_running_loop()
                except RuntimeError:
                    running = None
                if running is server_loop:
                    server_loop.create_task(_push())
                else:
                    # A notification arriving from another thread (e.g. the
                    # consolidation's timer thread): hand it to the server loop.
                    asyncio.run_coroutine_threadsafe(_push(), server_loop)

            get_shared_evolution_engine().add_event_listener(_on_evolution_event)
            logger.info("Evolution event mirror registered")
        except Exception as e:
            logger.warning("Failed to register evolution event mirror: %s", e)

        # Firmiana proactive surface: product-layer listener registry, not the
        # evolution engine surface.  The shared proactive bus registers on the
        # engine for evolution-derived triggers (arbitration/commitment), but
        # delivery itself never depends on the engine running.
        try:
            from encre import get_shared_evolution_engine as _get_engine
            from encre_agent.firmiana.bus import (
                get_shared_proactive_report_bus,
                register_firmiana_surface_listener,
            )
            from encre_agent.firmiana.oversight import (
                notify_session_activity,
                set_session_snapshot_provider,
                set_wake_callback,
            )

            register_firmiana_surface_listener(self._on_firmiana_event)
            set_session_snapshot_provider(self._manager.oversight_activity_snapshot)
            self._manager.on_session_activity(notify_session_activity)

            def _wake_firmiana_governor() -> None:
                try:
                    from encre.improve.autonomy.governor import (
                        get_shared_autonomy_governor,
                    )

                    get_shared_autonomy_governor(_get_engine()).wake()
                except Exception:
                    logger.debug("Firmiana governor wake failed", exc_info=True)

            set_wake_callback(_wake_firmiana_governor)
            get_shared_proactive_report_bus(_get_engine())
            logger.info("Firmiana proactive surface registered")
        except Exception as e:
            logger.warning("Failed to register Firmiana proactive surface: %s", e)

        # Firmiana task creation: the product action calls back into the
        # embedded automation scheduler so "create a task" becomes a real
        # scheduled job instead of a chat-only promise.
        try:
            from encre_agent.firmiana import actions as _firmiana_actions
            from encre_agent.firmiana.actions import set_task_creator as _set_task_creator
            from encre_agent.firmiana.constants import FIRMIANA_TASK_SESSION_PREFIX

            def _firmiana_task_creator(
                *,
                title: str,
                prompt: str,
                cron: str = "",
                fire_at: float | None = None,
                metadata: dict[str, Any] | None = None,
            ) -> dict[str, Any]:
                handler = self._ws_handler
                meta = dict(metadata or {})
                meta["origin"] = "firmiana"
                meta.setdefault("session_prefix", FIRMIANA_TASK_SESSION_PREFIX)
                meta.setdefault("session_record", True)
                try:
                    job_id = handler.create_automation_job(
                        name=str(title),
                        prompt=str(prompt),
                        cron=str(cron or ""),
                        fire_at=fire_at,
                        metadata=meta,
                    )
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
                if not job_id:
                    return {"ok": False, "error": "automation scheduler is not available"}
                return {
                    "ok": True,
                    "job_id": job_id,
                    "title": str(title),
                    "cron": str(cron or ""),
                    "fire_at": fire_at,
                }

            _set_task_creator(_firmiana_task_creator)

            class _FirmianaTaskController:
                """Thin adapter over the automation scheduler for Firmiana tasks."""

                def __init__(self, scheduler: Any) -> None:
                    self._scheduler = scheduler

                @staticmethod
                def _is_firmiana(job: Any) -> bool:
                    meta = getattr(job, "metadata", None)
                    return isinstance(meta, dict) and str(meta.get("origin") or "") == "firmiana"

                @staticmethod
                def _serialize(job: Any) -> dict[str, Any]:
                    meta = getattr(job, "metadata", None)
                    meta = meta if isinstance(meta, dict) else {}
                    state = getattr(job, "state", None)
                    cron = getattr(job, "cron", None)
                    return {
                        "id": str(getattr(job, "id", "") or ""),
                        "name": str(getattr(job, "name", "") or ""),
                        "prompt": str(getattr(job, "prompt", "") or ""),
                        "cron": cron.to_expression() if cron else "",
                        "fire_at": getattr(job, "fire_at", None),
                        "state": str(getattr(state, "name", "") or state or ""),
                        "suspended": bool(getattr(job, "suspended", False)),
                        "created_at": getattr(job, "created_at", None),
                        "last_fired": getattr(job, "last_fired", None),
                        "last_result": str(getattr(job, "last_result", "") or "")[:500],
                        "goal_id": str(meta.get("goal_id") or ""),
                        "recurring": bool(meta.get("recurring")),
                    }

                def list_tasks(self) -> list[dict[str, Any]]:
                    scheduler = getattr(self, "_scheduler", None)
                    if scheduler is None:
                        return []
                    try:
                        jobs = scheduler.list_jobs(include_finished=True)
                    except Exception:
                        return []
                    out: list[dict[str, Any]] = []
                    for job in jobs:
                        if not self._is_firmiana(job):
                            continue
                        state = str(getattr(getattr(job, "state", None), "name", "") or "")
                        if state.upper() == "CANCELLED":
                            continue
                        out.append(self._serialize(job))
                    out.sort(key=lambda item: float(item.get("created_at") or 0), reverse=True)
                    return out[:50]

                def control(self, job_id: str, op: str) -> dict[str, Any]:
                    scheduler = getattr(self, "_scheduler", None)
                    if scheduler is None:
                        return {"ok": False, "error": "automation scheduler is not available"}
                    job = scheduler.get_job(job_id)
                    if job is None or not self._is_firmiana(job):
                        return {"ok": False, "error": "Firmiana task not found"}
                    state = str(getattr(getattr(job, "state", None), "name", "") or "").upper()
                    if state == "CANCELLED":
                        return {"ok": False, "error": "task is already cancelled"}
                    if op == "cancel":
                        if not scheduler.cancel(job_id):
                            return {"ok": False, "error": "could not cancel task"}
                    elif op == "pause":
                        if not job.suspended:
                            scheduler.toggle_job(job_id)
                    elif op == "resume":
                        if job.suspended:
                            now_running = scheduler.toggle_job(job_id)
                            if not now_running:
                                return {"ok": False, "error": "could not resume task"}
                    else:
                        return {"ok": False, "error": "unsupported task op"}
                    updated = scheduler.get_job(job_id) or job
                    return {"ok": True, "task": self._serialize(updated)}

            controller = _FirmianaTaskController(self._scheduler)
            _firmiana_actions.set_task_controller(controller)
            logger.info("Firmiana task creator/controller wired to automation scheduler")
        except Exception as e:
            logger.warning("Failed to wire Firmiana task bridge: %s", e)

        ws_scheme = "wss" if self.tls else "ws"
        http_scheme = "https" if self.tls else "http"
        logger.info("Server ready: %s://%s:%s/ws", ws_scheme, self.host, actual_port)
        logger.info("Admin API: %s://%s:%s/health", http_scheme, self.host, actual_port)
        # Also emit to stdout for the parent processes that parse it.
        print(f"Server ready: {ws_scheme}://{self.host}:{actual_port}/ws", flush=True)
        if not self.tls:
            logger.warning(
                "TLS disabled: the agent channel is application-layer encrypted "
                "but the TCP connection is plaintext. Enable tls=True for any "
                "listener that is not strictly host-local."
            )

    async def _ensure_firmiana_resident(self) -> None:
        """Load the Firmiana session once plugins are warm.

        The session's agent loop binds itself as an evolution runtime and owns
        a delegation engine, which is the execution host the governor needs
        for autonomous self-runs.  Waiting for plugin warmup avoids importing
        plugin packages on the startup critical path; the session stays hidden
        from normal session lists by its dedicated id.
        """
        with contextlib.suppress(Exception):
            await self._plugin_warmup_task
        try:
            info = await asyncio.to_thread(self._manager.load_or_create_session, FIRMIANA_SESSION_ID)
            logger.info("resident session ready: %s", info.session_id)
        except Exception:
            logger.warning("resident session load failed", exc_info=True)
        else:
            try:
                from encre import get_shared_evolution_engine

                get_shared_evolution_engine().start()
                logger.info("evolution governor started on resident Firmiana host")
            except Exception:
                logger.warning("evolution governor startup failed", exc_info=True)
        try:
            from encre_agent.firmiana.watch import resume_watches

            resume_watches()
        except Exception:
            logger.debug("watch service resume skipped", exc_info=True)

    async def _start_adapters(self) -> None:
        """Apply the saved config and start adapter connections in the background.

        Runs asynchronously so the server reports "ready" immediately and the
        desktop client's 30s timeout doesn't fire.  Adapter configs are already
        synced to self.config.adapter_configs synchronously, so the frontend
        sees adapter_* keys in config_data right away.

        Delayed ~8s: starting an adapter lazily imports its SDK (feishu's
        lark_oapi alone is a ~6s CPU-bound import).  Running that while the
        first desktop client is fetching config/session lists starves those
        requests (GIL) and stretches the splash phase to about 10s.
        """
        try:
            await asyncio.sleep(8)
            from encre_agent.settings_manager import load_settings

            saved_config = load_settings()
            if saved_config:
                await self._adapter_manager.apply_config(saved_config)
                logger.info("Applied adapter configs from saved settings")
        except Exception as e:
            logger.error("Failed to apply adapter configs: %s", e)

    def _automation_model_enabled(self, job_config: dict[str, Any]) -> bool:
        """Return True when the job's snapshot model is still present and enabled.

        Guards against automations that pin a model the user has disabled (or
        deleted) in the model settings panel.  Matching on ``model_id`` +
        ``base_url`` keeps distinct providers apart.
        """
        models = getattr(self.config, "models", None)
        mid = job_config.get("model_id")
        if not models or not mid:
            return False
        burl = (job_config.get("base_url") or "").rstrip("/")
        return any(getattr(m, "enabled", True) and m.model_id == mid and (m.base_url or "").rstrip("/") == burl for m in models)

    def _make_scheduler_agent_factory(self):
        """Build an agent factory for automation jobs.

        Mirrors the delegation runner: a fresh agent, bypass permissions, a
        builder-generated system prompt, and no custom overrides.  The snapshot
        model config is only applied when the model is still enabled; a job
        pinned to a disabled/deleted model runs with the active model instead.

        Args:
            None; the returned callable accepts a job config snapshot.

        Returns:
            A zero- or one-argument factory returning a configured
            :class:`encre.agent.EncreAgent` ready to execute a job.

        Note:
            ``defer_plugins=True`` matches interactive sessions: the agent
            attaches the raw registry and loads plugins on demand, so a job
            that never uses a plugin does not pay for importing every EA
            package.
        """
        from encre import EncreAgent

        def _factory(job_config: dict[str, Any] | None = None) -> EncreAgent:
            """Build one automation agent, optionally pinned to a job's model.

            Each automation job gets a fresh agent in
            :class:`AgentMode.AUTOMATION` with permissions bypassed, since a
            scheduled job has no human at the terminal to approve prompts.  A
            job config snapshot may override the model; the override is applied
            only when that model is still enabled, and the backend is rebuilt
            whenever any override was applied.

            Args:
                job_config: Optional config snapshot stored with the job.
                    Recognised keys are ``backend_type``, ``api_key``,
                    ``base_url``, ``model_id``, and ``max_tokens``; anything
                    else is ignored.

            Returns:
                A configured :class:`encre.agent.EncreAgent` ready to run the
                job, sharing the server's ``self.config`` as its base.

            Note:
                When the pinned model is disabled or no longer available the
                agent falls back to the server's active model and a warning is
                logged, so a job definition whose model is gone degrades to a
                run with a substitute model rather than failing.
            """
            from encre import AgentMode

            agent = EncreAgent(config=self.config, mode=AgentMode.AUTOMATION, defer_plugins=True)
            install_code_mode_tool(agent.tool_registry)
            agent.config.permission_mode = "bypass"
            if job_config:
                if self._automation_model_enabled(job_config):
                    agent.config.backend_type = job_config.get("backend_type", agent.config.backend_type)
                    agent.config.api_key = job_config.get("api_key", agent.config.api_key)
                    agent.config.base_url = job_config.get("base_url", agent.config.base_url)
                    agent.config.model = job_config.get("model_id", agent.config.model)
                    agent.config.max_tokens = job_config.get("max_tokens", agent.config.max_tokens)
                else:
                    logger.warning(
                        "job model_id=%s disabled/unavailable; running job with the active model instead",
                        job_config.get("model_id"),
                    )
                agent.rebuild_backend()
            return agent

        return _factory

    async def _broadcast_gateway_status(self, status: dict) -> None:
        """Called by GatewayRunner when adapter status changes.

        This is the callback wired in :func:`__init__`, so the gateway manager
        owns no reference to the WebSocket handler and cannot be constructed
        before it.  Keeping the hop here keeps adapters purely
        IM-facing: they report state, the server decides how it is shown.

        Args:
            status: Adapter status payload, forwarded unchanged to every
                connected client.
        """
        self._ws_handler.broadcast_gateway_status(status)

    def _push_gateway_status(self) -> None:
        """Bridge plugin connector specs into the registry and broadcast.

        One implementation for every push site (progressive change listener,
        end-of-warmup backstop, hot reload): ``sync_plugin_adapters`` copies
        the plugin host's accumulated adapter specs into the platform
        registry and the refreshed snapshot fans out to every client.

        Safe to call from the event loop only; registry change listeners fire
        on worker threads and must marshal here via
        ``loop.call_soon_threadsafe``.  Failures are swallowed: the sync is
        idempotent and every later push re-covers the full set.
        """
        with contextlib.suppress(Exception):
            self._adapter_manager.sync_plugin_adapters()
            self._ws_handler.broadcast_gateway_status(self._adapter_manager.get_status())

    async def _cleanup_loop(self) -> None:
        """Reap idle sessions and flag zombie runs on a fixed cadence.

        Runs every 300 seconds for the server's whole lifetime.  Idle reaping is
        the only thing that bounds memory and the size of ``data/sessions/``
        on a long-running daemon: the session manager marks state but does not
        evict on its own.  The zombie sweep is advisory -- it flags RUNNING
        sessions whose event stream has gone quiet past
        :data:`ZOMBIE_SILENCE_SECONDS` (wedged backend call, dead tool); it
        never kills.  Killing stays an explicit admin cancel.

        The task is created in :func:`start` and cancelled in :func:`stop`, so
        a server that never stops leaks one task rather than crashing.
        """
        while True:
            await asyncio.sleep(300)
            removed = await self._manager.cleanup_idle()
            if removed:
                logger.debug("Cleaned up %s idle sessions", removed)
            zombies = self._manager.sweep_zombie_sessions()
            if zombies:
                logger.warning(
                    "Zombie sessions flagged (running, silent >%.0fs): %s",
                    ZOMBIE_SILENCE_SECONDS,
                    ", ".join(zombies),
                )

    async def _warmup_plugins(self) -> None:
        """Warm up plugins and skills off the event loop.

        Discovery imports every bundled EA package (hundreds of modules) and
        loading skills reads hundreds of ``SKILL.md`` files; doing both in a
        worker thread keeps the server responsive and makes the first session
        creation cheap because the shared registries are already primed.

        The shared registry is pre-attached to ``self._plugin_host`` so every
        auto-activated plugin registers its ws_handlers / http_routes /
        lifecycle hooks / gateway adapters into the server's host.

        After warmup the plugin hot-reloader starts watching the plugin
        directories: a changed plugin is re-discovered and re-activated in the
        background and every connected client receives a ``plugin_changed``
        frame followed by a fresh ``plugin_ui_sync``.

        Every step is individually guarded because plugin code is third-party:
        a failing package must not leave the server without its plugin surface,
        and a failing warmup must not prevent the server from serving agent
        requests at all.
        """
        try:
            from encre import shared_plugin_registry, shared_plugin_registry_raw, shared_skill_registry
            from encre import PluginHotReloader

            # Attach the server's host before discovery, so auto-activation
            # side effects land on it (idempotent).
            raw_registry = shared_plugin_registry_raw()
            raw_registry.attach_host(self._plugin_host)
            # Bind the WS lifecycle mirror BEFORE discovery starts: every
            # verified plugin registers one by one during the scan and the
            # listener pushes the growing snapshot immediately (coalesced),
            # so market/settings lists fill in A→Z as each package lands
            # instead of waiting for the whole scan/activation sweep.
            if not self._registry_listener_bound:
                with contextlib.suppress(Exception):
                    self._ws_handler.bind_plugin_registry(raw_registry)
                    self._registry_listener_bound = True

            # Progressive connector display: registry change listeners fire
            # after every plugin activation (from the warmup worker thread),
            # so mirror each newly registered connector into the platform
            # registry and push the refreshed gateway status immediately.
            # The connector panel then fills card by card during warmup —
            # the same perceived behaviour as the plugin market — instead
            # of appearing in one burst once the whole activation sweep
            # ends.  The adapter-count gate keeps non-connector activations
            # from costing a sync + broadcast; the end-of-warmup push below
            # stays as the authoritative backstop.
            _warmup_loop = asyncio.get_running_loop()
            _pushed_adapter_count = len(self._plugin_host.gateway_adapters)

            def _on_registry_change_gateway() -> None:
                nonlocal _pushed_adapter_count
                count = len(self._plugin_host.gateway_adapters)
                if count == _pushed_adapter_count:
                    return
                _pushed_adapter_count = count
                _warmup_loop.call_soon_threadsafe(self._push_gateway_status)

            raw_registry.add_change_listener(_on_registry_change_gateway)

            # Phase A: prime the skills registry first.  The first
            # ``config_data`` snapshot carries ``available_skills``, so
            # priming the disk-bound (~2s) skill registry right away means
            # the boot snapshot never builds it inline and never lists
            # a half-loaded catalogue.
            await asyncio.to_thread(shared_skill_registry)

            # Phase B: the heavy plugin discovery loads hundreds of EA
            # packages (tens of seconds cold, GIL-bound).  Wait until the
            # first client's boot snapshot has landed (the ws handler sets the
            # event after its initial unified push), with a timeout so even a
            # headless server with no client ever connecting still warms up.
            # A client connecting mid-discovery is covered: its per-connection
            # plugin pushes are suppressed during warmup, and the
            # end-of-warmup broadcasts below deliver the full surface.
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._ws_handler._boot_push_done.wait(), timeout=10.0)
            # Give the client's first interactive frames an uncontended CPU window:
            # discovery imports hundreds of packages and holds the GIL, so a
            # short pause after the boot push lets those frames settle before
            # the heavy import starts.
            await asyncio.sleep(1.5)
            logger.info("plugin warmup import start")
            registry = await asyncio.to_thread(shared_plugin_registry)
            logger.info("plugin warmup discovery complete")
            # Publish the discovered lifecycle snapshot immediately, before the
            # activation sweep.  Activation imports/runs every package and can
            # take minutes; without this frame clients connected during warmup
            # receive nothing and both the plugin market and settings → plugins
            # sit on their loader the whole time.  Discovered entries are real
            # plugin states (enabled/disabled preserved); the authoritative
            # post-activation broadcast below replaces them when the sweep ends.
            with contextlib.suppress(Exception):
                await self._ws_handler.broadcast_plugin_changed(registry.snapshot_states())
            # Activate plugin code here, before the first user turn.  Activation
            # imports every package (hundreds of modules, GIL- and disk-bound);
            # doing it lazily on the first run made normal chats sit before the
            # model request with the backend burning CPU.
            try:
                _warm_host = getattr(registry, "host", None)
                await asyncio.to_thread(
                    registry.activate_all,
                    _warm_host.build_host_dict() if _warm_host is not None else None,
                )
                logger.info("plugin warmup activation complete")
            except Exception:
                logger.warning("plugin warmup activation failed", exc_info=True)
            # Mirror harness-side lifecycle changes (the agent's `manage`
            # tool) to every client.  WS handlers already broadcast after the
            # operations they initiate; registry listeners cover the paths
            # that never touch a handler, so installs/uninstalls/enable
            # toggles performed by the agent refresh the market immediately.
            if not self._registry_listener_bound:
                with contextlib.suppress(Exception):
                    self._ws_handler.bind_plugin_registry(raw_registry)
                    self._registry_listener_bound = True
            self._refresh_plugin_asset_dirs(registry)
            # Prime the shared skill registry too (bundled + builtin tool +
            # EA package + user skills).  Sessions are built with
            # ``defer_plugins=True``, so each agent attaches the raw (empty)
            # registry; warmup must fill both shared registries, or the first
            # ``config_data`` snapshot would carry an empty ``available_skills``
            # list and the settings panel would show no skills until a run
            # (which awaits ``ensure_plugins_loaded``) or a skill
            # install/update takes place.
            await asyncio.to_thread(shared_skill_registry)
            if registry.host is self._plugin_host:
                logger.info(
                    "Plugin registry warmed up (%s plugins, %s ws_handlers, %s http_routes, %s lifecycle)",
                    len(registry._plugins),
                    len(self._plugin_host.ws_handlers),
                    len(self._plugin_host.http_routes),
                    list(self._plugin_host.lifecycle_hooks.keys()),
                )
            # Dynamic authorisation: notify every connected client of
            # third-party plugins awaiting approval so the renderer shows the
            # confirmation dialog (their code is not imported until approved
            # by the user).
            with contextlib.suppress(Exception):
                await self._ws_handler.broadcast_plugin_confirm_request()
            # Hot reload: watch the plugin dirs.  On change the reloader tears
            # down the affected plugin via the registry's public API,
            # re-discovers and re-activates it, then this callback notifies
            # every client.
            self._hot_reloader = PluginHotReloader(raw_registry, on_reload=self._on_plugins_hot_reloaded)
            await self._hot_reloader.start()
            # A client connected while discovery was still running already
            # got the builtin-only tool catalog (seeded on the plugin
            # host at construction) but no plugin-sourced entries.  Re-broadcast
            # the full snapshot now that every plugin is activated; the
            # renderer's catalog signature diff makes the overlap a no-op.
            self._ws_handler._plugin_warmup_complete = True
            with contextlib.suppress(Exception):
                await self._ws_handler.broadcast_plugin_changed(registry.snapshot_states())
                await self._ws_handler.broadcast_plugin_ui_sync()
            # Clients that connected while warmup ran skipped the per-connection
            # market index push (same gate as the plugin frames above):
            # broadcast the central-repository catalog now so the market view
            # fills in on first paint instead of waiting for the refresher's
            # next cycle.
            with contextlib.suppress(Exception):
                from encre_agent.market_catalog import load_catalog

                await self._ws_handler.broadcast_event("market_catalog", await asyncio.to_thread(load_catalog))
            # Plugins that contributed gateway connector specs are now
            # activated; the progressive listener above already pushed each
            # connector as it registered, so this final sync is only the
            # backstop for clients that connected mid-warmup (they received
            # the initial status with an empty adapter list) and for any
            # activation that skipped a listener notification.  Disabled
            # adapters never emit a state transition, so without a push the
            # connector panel would stay blank until the next reconnect.
            with contextlib.suppress(Exception):
                self._push_gateway_status()
        except Exception as e:
            logger.warning("Plugin warmup failed: %s", e, exc_info=True)
        finally:
            # Flag warmup as attempted (successfully or not) so per-connection
            # plugin pushes resume for connections that arrive later.  Set
            # after the end-of-warmup broadcasts: the per-connection
            # plugin_ui_sync now goes out unconditionally (builtin-only during
            # warmup), so clients that connected before this point get the
            # merged plugin set only through the broadcast above.
            self._ws_handler._plugin_warmup_complete = True

    def _refresh_plugin_asset_dirs(self, registry: Any) -> None:
        """Rebuild the plugin name to package directory map.

        Used both at warmup and after a hot reload, so
        ``/plugin-assets/<name>/<relpath>`` keeps serving the (possibly
        relocated) bundled files of every active plugin.

        Every activated plugin with a package on disk is mapped, not only the
        ones that happen to carry a ``ui/`` directory: a plugin whose only
        front-end contribution is its own ``assets/icon.svg`` must be able to
        serve it too.  :meth:`_serve_plugin_asset` is where the roots and the
        file types actually offered are decided.

        The map is rebuilt from scratch rather than diffed: entries can vanish
        when a package is reinstalled to a different location, and an
        out-of-date entry would keep serving files that no longer belong to an
        active plugin.

        Args:
            registry: The shared plugin registry, whose ``_plugins`` mapping
                holds the activated package manifests.
        """
        asset_dirs: dict[str, Path] = {}
        for plugin_name, plugin in registry._plugins.items():
            try:
                pkg_dir_s = getattr(getattr(plugin, "manifest", None), "pkg_dir", "") or ""
                if not pkg_dir_s:
                    continue
                pkg_dir = Path(pkg_dir_s)
                if pkg_dir.is_dir():
                    asset_dirs[plugin_name] = pkg_dir
            except Exception:
                continue
        self._plugin_asset_dirs = asset_dirs

    async def _on_plugins_hot_reloaded(self, names: list[str]) -> None:
        """Refresh plugin surfaces and notify clients after a hot reload.

        Runs on the event loop after the reloader re-activates the plugins
        in *names*.  Refreshes the tool UI metadata catalog and the plugin
        assets map, then broadcasts ``plugin_changed`` (lifecycle snapshot)
        followed by ``plugin_ui_sync`` (fresh providers + tool metadata) so
        every connected renderer re-mounts plugin UI.

        The two broadcasts are ordered and both are required: the renderer
        treats ``plugin_changed`` as "the plugin set changed" and needs the ui
        sync to know what to actually render.  Sending only one leaves a client
        with stale widgets.

        Args:
            names: Plugin package names that were re-activated, used for the
                log line only.
        """
        try:
            from encre import shared_plugin_registry_raw

            registry = shared_plugin_registry_raw()
            self._refresh_plugin_asset_dirs(registry)
            self._plugin_host.set_tool_meta_entries(_collect_tool_meta(include_builtin=True))
            # Re-bridge the connector specs: reactivated plugins re-register
            # their adapters, and plugins removed by the reload are torn down.
            # Push the refreshed status so the connector panel follows the
            # plugin set without waiting for a reconnect.
            with contextlib.suppress(Exception):
                self._push_gateway_status()
            await self._ws_handler.broadcast_plugin_changed(registry.snapshot_states())
            await self._ws_handler.broadcast_plugin_ui_sync()
            logger.info("Notified clients about reloaded plugins: %s", ", ".join(names))
        except Exception as e:
            logger.warning("Plugin hot-reload notification failed: %s", e)

    async def serve_forever(self) -> None:
        """Run :func:`start` and block until the event loop is cancelled.

        The bare pending future is the run-forever idiom: it allocates nothing
        and simply keeps the loop alive, so signals and ``KeyboardInterrupt``
        from the outside can unwind it.  The ``finally`` makes :func:`stop` run
        for every exit path -- cancellation, an unhandled exception during
        :func:`start`, or an interrupt -- so a failing startup does not leave
        sessions, adapters or the socket open.
        """
        await self.start()
        try:
            await asyncio.Future()  # Keep the loop alive
        finally:
            await self.stop()

    async def stop(self) -> None:
        """Tear down every subsystem in the reverse of startup order.

        Order is load-bearing.  Plugins are stopped first because they may
        hold references to adapters and sessions; the index manager next,
        since it is synchronous and independent; then the adapters and the
        scheduler, whose workers must not outlive the session store that
        records their results.  Background tasks are cancelled only after the
        services they drive are stopped, and the WebSocket server is closed
        before the session manager shuts down, so no new connection can be
        accepted into a store that is already gone.

        Each step is individually guarded: :func:`stop` runs in a ``finally``
        block, and an exception here would replace the original exit reason in
        the traceback.

        Raises:
            Exception: Only from :func:`SessionManager.shutdown`; every other
                step swallows and logs its own error.
        """
        # Fire the plugin shutdown hooks first, so resources are released
        # before the manager/adapters that depend on them are torn down.
        with contextlib.suppress(Exception):
            await self._plugin_host.fire_lifecycle("shutdown", self._manager)
        try:
            await self._adapter_manager.stop()
        except Exception as e:
            logger.warning("Error stopping adapters: %s", e)
        clear_active_gateway_runner(self._adapter_manager)
        try:
            await self._scheduler.stop()
            logger.info("Automation scheduler stopped")
        except Exception as e:
            logger.warning("Error stopping scheduler: %s", e)
        if self._market_refresher is not None:
            try:
                await self._market_refresher.stop()
                logger.info("Market catalog refresher stopped")
            except Exception as e:
                logger.warning("Error stopping market catalog refresher: %s", e)
        if self._cleanup_task:
            self._cleanup_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._cleanup_task
        if self._plugin_warmup_task:
            self._plugin_warmup_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._plugin_warmup_task
        if hasattr(self, "_ws_server") and self._ws_server:
            self._ws_server.close()
            await self._ws_server.wait_closed()
        await self._manager.shutdown()
        # The search index runtime is a process-wide singleton rather than a
        # per-server object, so it is closed here at teardown.
        try:
            from encre import get_search_manager as _get_manager

            mgr = _get_manager()
            if mgr is not None:
                await mgr.close()
        except Exception:
            pass
        logger.info("Server stopped")


def run_server(
    host: str = "localhost",
    port: int = 7110,
    config: EncreConfig | None = None,
    max_concurrent: int = 20,
    config_file: str | None = None,
    scheduler: Any | None = None,
    tls: bool = False,
) -> None:
    """Convenience function that runs the server synchronously.

    Owns configuration resolution and the ``asyncio.run`` boundary.  Called
    directly by the desktop main process and by
    :func:`encre_agent.server.service.run_service`; both get an identical server
    no matter who launched it.

    Args:
        host: Interface to bind.
        port: Port to bind; ``0`` for OS assignment.
        config: Pre-resolved configuration; takes precedence over
            ``config_file``, so callers that already loaded and merged config
            do not have it reloaded from disk.
        max_concurrent: Session concurrency ceiling.
        config_file: Explicit config path; only used when ``config`` is
            ``None``, in which case auto-discovery still applies.
        scheduler: Optional externally owned scheduler, forwarded to
            :class:`EncreServer`.
        tls: Serve the agent channel and the HTTP admin endpoints over TLS with
            a locally generated self-signed certificate.

    Raises:
        OSError: From config or keyfile I/O.
        KeyboardInterrupt: Swallowed after logging, which is what lets
            :func:`serve_forever`'s ``finally`` finish a clean shutdown.

    Note:
        :func:`ensure_keyfile` runs before anything else: every other
        component encrypts state with this key, so building the session
        manager before the keyfile exists would create a store that cannot
        be read back.
    """
    # Make sure the crypto keyfile exists before anything else runs.
    ensure_keyfile()

    if config_file:
        config = EncreConfig.from_file(config_file)
    elif config is None:
        config = EncreConfig.from_file()  # Auto-discover the config file.

    # Merge general settings from the encrypted settings file.
    if config is not None:
        try:
            from encre_agent.settings_manager import _GENERAL_SETTINGS_KEYS, load_settings

            stored = load_settings()
            for key in _GENERAL_SETTINGS_KEYS:
                if key in stored and hasattr(config, key):
                    setattr(config, key, stored[key])
        except Exception:
            pass

    server = EncreServer(
        host=host,
        port=port,
        config=config,
        max_concurrent=max_concurrent,
        scheduler=scheduler,
        tls=tls,
    )
    try:
        asyncio.run(server.serve_forever())
    except KeyboardInterrupt:
        logger.info("Server interrupted, shutting down...")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Encre Agent Server")
    parser.add_argument("--host", default="localhost", help="Host to bind to")
    parser.add_argument("--port", type=int, default=7110, help="Port to bind to")
    parser.add_argument("--config", help="Path to config file (yaml/toml)")
    parser.add_argument("--max-concurrent", type=int, default=20, help="Max concurrent agent sessions")
    parser.add_argument("--tls", action="store_true", help="Serve wss:// and https:// with a self-signed certificate")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    parser.add_argument("--service", action="store_true", help="Run as background service (daemon mode)")

    args = parser.parse_args()

    if args.service:
        from encre_agent.server.service import run_service

        run_service(
            host=args.host,
            port=args.port,
            config_file=args.config,
            max_concurrent=args.max_concurrent,
            log_level=args.log_level,
        )
    else:
        from encre_agent.paths import get_log_file

        setup_logging(
            level=args.log_level,
            log_file=str(get_log_file()),
            rotation="10 MB",
            retention="7 days",
            intercept_stdlib=True,
        )

        config = None
        if args.config:
            config = EncreConfig.from_file(args.config)

        run_server(
            host=args.host,
            port=args.port,
            config=config,
            max_concurrent=args.max_concurrent,
            tls=args.tls,
        )
