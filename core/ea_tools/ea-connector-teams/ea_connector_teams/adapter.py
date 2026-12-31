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

"""Microsoft Teams platform adapter for Encre's IM gateway.

This module is one of the vendor adapters under
:mod:`encre.gateway.platforms`.  It bridges the Bot Framework message flow
(inbound webhook) and the Graph / activity REST flow (outbound delivery)
behind the single platform-adapter contract implemented by
:class:`encre.gateway.platforms.base.BasePlatformAdapter`.

Inbound: the microsoft-teams-apps SDK owns authentication and activity
parsing.  Because the SDK's default server adapter unconditionally imports
fastapi/uvicorn, this module supplies :class:`_AiohttpBridgeAdapter` so the
SDK registers its routes into an :mod:`aiohttp` application owned by the
gateway process.  Inbound message activities are normalised into a
:class:`encre.gateway.platforms.base.MessageEvent` and handed to the
:class:`encre.gateway.run.GatewayRunner` message handler, with attachments
downloaded and cached into the gateway media cache.

Outbound: agent text produced by
:class:`encre.gateway.stream_consumer.GatewayStreamConsumer` arrives at
:meth:`TeamsAdapter.send`, is markdown-formatted and chunked against the
Teams message limit, and posted through the SDK.  Adaptive Card approval
prompts use the same path via :meth:`TeamsAdapter.send_exec_approval` and
route back through :meth:`TeamsAdapter._on_card_action`.

Proactive delivery without a live gateway process is provided by
:func:`_standalone_send` for ``encre cron`` style callers.  Long-form
meeting summaries are delivered by :class:`TeamsSummaryWriter` either
through a Teams incoming webhook or directly through the Microsoft Graph.

Configuration:
    ``config.yaml`` -> ``platforms.teams.extra`` with ``client_id``,
    ``client_secret``, ``tenant_id`` and optionally ``port``.  Environment
    overrides: ``TEAMS_CLIENT_ID``, ``TEAMS_CLIENT_SECRET``,
    ``TEAMS_TENANT_ID``, ``TEAMS_PORT``, ``TEAMS_SERVICE_URL``,
    ``TEAMS_HOME_CHANNEL``, ``TEAMS_ALLOWED_USERS``,
    ``TEAMS_ALLOW_ALL_USERS``, ``TEAMS_DELIVERY_MODE``,
    ``TEAMS_INCOMING_WEBHOOK_URL``, ``TEAMS_GRAPH_ACCESS_TOKEN``,
    ``TEAMS_TEAM_ID``, ``TEAMS_CHANNEL_ID``, ``TEAMS_CHAT_ID``.

Requires:
    pip install microsoft-teams-apps aiohttp
"""

import asyncio
import os
from typing import Any, Dict, Optional

import aiohttp
from aiohttp import web
from microsoft_teams.apps import App, ActivityContext
from microsoft_teams.common.http.client import ClientOptions
from microsoft_teams.api import MessageActivity, ConversationReference as ConversationReference
from microsoft_teams.api.activities.invoke.adaptive_card import AdaptiveCardInvokeActivity
from microsoft_teams.api.models.adaptive_card import (
    AdaptiveCardActionMessageResponse,
)
from microsoft_teams.api.models.invoke_response import InvokeResponse, AdaptiveCardInvokeResponse as AdaptiveCardInvokeResponse

from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.gateway import MessageDeduplicator
from encre_agent.gateway.platforms.connector_common import (
    BasePlatformConnector,
)
from encre.pluginapi.gateway import (
    BasePlatformAdapter,
)
from .bridge_server import _AiohttpBridgeAdapter
from .inbound import _TeamsInboundMixin
from .outbound import _TeamsOutboundMixin

from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

_DEFAULT_PORT = 3978
# Bot Framework activities are JSON payloads well under 1 MiB; an explicit
# aiohttp client_max_size keeps oversized/chunked request bodies bounded.
_MAX_BODY_BYTES = 1_048_576
_WEBHOOK_PATH = "/api/messages"


def _coerce_port(value: Any, *, default: int = _DEFAULT_PORT) -> int:
    """Coerce a config or environment port value to an integer.

    Args:
        value: The raw value, typically a string read from
            ``TEAMS_PORT``.
        default: Returned when ``value`` cannot be converted.

    Returns:
        The parsed port, or ``default`` when parsing fails.  A bad value
        must never abort adapter construction: falling back to
        :data:`_DEFAULT_PORT` is preferable to a crash in plugin discovery.
    """
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def check_requirements() -> bool:
    """Report whether the Teams dependencies are importable.

    The SDK and aiohttp are imported at module scope (declared in the
    plugin's dependencies), so reaching this function means they loaded.

    Args:
        None.

    Returns:
        ``True``.
    """
    return True


def validate_config(config) -> bool:
    """Report whether the configuration carries the minimum credentials.

    Connector fields in ``config.extra`` are checked first and the environment
    second, matching :meth:`TeamsAdapter.__init__` so validation and
    construction never disagree about which value wins.

    Args:
        config: Platform configuration carrying an ``extra`` mapping.

    Returns:
        ``True`` when a client id, client secret and tenant id are all
        present.
    """
    extra = getattr(config, "extra", {}) or {}
    client_id = extra.get("client_id") or os.getenv("TEAMS_CLIENT_ID") or ""
    client_secret = extra.get("client_secret") or os.getenv("TEAMS_CLIENT_SECRET") or ""
    tenant_id = extra.get("tenant_id") or os.getenv("TEAMS_TENANT_ID") or ""
    return bool(client_id and client_secret and tenant_id)


def is_connected(config) -> bool:
    """Report whether Teams is minimally configured.

    Thin wrapper over :func:`validate_config` kept because the registry
    entry exposes a separate ``is_connected`` callable.

    Args:
        config: Platform configuration carrying an ``extra`` mapping.

    Returns:
        ``True`` when the minimum credentials are present.
    """
    return validate_config(config)


def _env_enablement() -> dict | None:
    """Seed ``PlatformConfig.extra`` from env vars during gateway config load.

    Called by the platform registry's env-enablement hook BEFORE adapter
    construction, so ``gateway status`` and ``get_connected_platforms()``
    reflect env-only configuration without instantiating the Teams SDK.
    Returns ``None`` when Teams isn't minimally configured.

    The special ``home_channel`` key in the returned dict becomes a proper
    ``HomeChannel`` dataclass on the ``PlatformConfig`` via the core hook.
    """
    client_id = os.getenv("TEAMS_CLIENT_ID", "").strip()
    client_secret = os.getenv("TEAMS_CLIENT_SECRET", "").strip()
    tenant_id = os.getenv("TEAMS_TENANT_ID", "").strip()
    if not (client_id and client_secret and tenant_id):
        return None
    seed: dict = {
        "client_id": client_id,
        "client_secret": client_secret,
        "tenant_id": tenant_id,
    }
    port = os.getenv("TEAMS_PORT", "").strip()
    if port:
        try:
            seed["port"] = int(port)
        except ValueError:
            pass
    service_url = os.getenv("TEAMS_SERVICE_URL", "").strip()
    if service_url:
        seed["service_url"] = service_url
    home = os.getenv("TEAMS_HOME_CHANNEL", "").strip()
    if home:
        seed["home_channel"] = {
            "chat_id": home,
            "name": os.getenv("TEAMS_HOME_CHANNEL_NAME", "Home"),
        }
    return seed


# Bot Framework default service URL for the global Teams endpoint.  Some
# regional/government tenants need a different host (e.g.
# ``https://smba.infra.gov.teams.microsoft.us/``) which can be supplied via
# ``TEAMS_SERVICE_URL`` or ``extra['service_url']``.
_DEFAULT_TEAMS_SERVICE_URL = "https://smba.trafficmanager.net/teams/"

# Allowlist of Bot Framework service hosts that may receive a freshly
# minted bearer token.  Operator-supplied URLs are matched against this
# allowlist to block SSRF / token-exfiltration via a tampered env var.
_ALLOWED_TEAMS_SERVICE_HOSTS = frozenset(
    {
        "smba.trafficmanager.net",
        "smba.infra.gov.teams.microsoft.us",
    }
)

# Conservative pattern for Bot Framework conversation IDs.  Real values
# combine digits, colons, hyphens, dots, '@', and the ``thread.skype`` /
# ``thread.tacv2`` suffixes; reject anything outside this set so a hostile
# value cannot path-traverse out of ``/v3/conversations/<id>/activities``.
import re as _re_teams

_TEAMS_CONV_ID_RE = _re_teams.compile(r"^[A-Za-z0-9:@\-_.]+$")


def _validate_teams_service_url(raw: str) -> Optional[str]:
    """Return a normalized service URL or ``None`` if it is not allowed.

    Requires ``https://`` and a host in ``_ALLOWED_TEAMS_SERVICE_HOSTS``.
    The trailing slash is added if absent so callers can append
    ``v3/conversations/...`` without double slashes.
    """
    if not raw:
        return None
    try:
        from urllib.parse import urlparse

        parsed = urlparse(raw)
    except Exception:
        return None
    if parsed.scheme != "https":
        return None
    if parsed.hostname not in _ALLOWED_TEAMS_SERVICE_HOSTS:
        return None
    normalized = raw if raw.endswith("/") else raw + "/"
    return normalized


async def _standalone_send(
    pconfig,
    chat_id: str,
    message: str,
    *,
    thread_id: Optional[str] = None,
    media_files: Optional[list] = None,
    force_document: bool = False,
) -> Dict[str, Any]:
    """Acquire a Bot Framework bearer token and POST a single message activity.

    Used by ``tools/send_message_tool._send_via_adapter`` when the gateway
    runner is not in this process (e.g. ``encre cron`` running as a
    separate process from ``encre gateway``).  Without this hook,
    ``deliver=teams`` cron jobs fail with ``No live adapter for platform``.

    Configuration: requires ``TEAMS_CLIENT_ID``, ``TEAMS_CLIENT_SECRET``,
    ``TEAMS_TENANT_ID``, ``TEAMS_HOME_CHANNEL`` (the conversation ID), and
    optionally ``TEAMS_SERVICE_URL`` (Bot Framework service host; must be
    a known Bot Framework endpoint, see ``_ALLOWED_TEAMS_SERVICE_HOSTS``).

    Security: ``service_url`` is validated against an allowlist of known
    Bot Framework hosts to block SSRF / token-exfiltration via a tampered
    env var.  ``chat_id`` is validated to match the documented Bot
    Framework ID character set so it cannot escape the URL path.

    ``media_files`` and ``force_document`` are accepted for signature
    parity but not implemented for the standalone path; messages with
    attachments will send as text-only.  The live adapter handles
    attachments via the SDK.
    """
    extra = getattr(pconfig, "extra", {}) or {}
    client_id = extra.get("client_id") or os.getenv("TEAMS_CLIENT_ID") or ""
    client_secret = extra.get("client_secret") or os.getenv("TEAMS_CLIENT_SECRET") or ""
    tenant_id = extra.get("tenant_id") or os.getenv("TEAMS_TENANT_ID") or ""
    if not (client_id and client_secret and tenant_id):
        return {"error": "Teams standalone send: TEAMS_CLIENT_ID, TEAMS_CLIENT_SECRET, and TEAMS_TENANT_ID are all required"}

    raw_service_url = extra.get("service_url") or os.getenv("TEAMS_SERVICE_URL") or _DEFAULT_TEAMS_SERVICE_URL
    service_url = _validate_teams_service_url(raw_service_url)
    if service_url is None:
        return {
            "error": (
                f"Teams standalone send: TEAMS_SERVICE_URL host is not on the "
                f"Bot Framework allowlist; expected one of "
                f"{sorted(_ALLOWED_TEAMS_SERVICE_HOSTS)}"
            )
        }

    # Bot Framework conversation IDs are restricted to a known character
    # set; anything else means a tampered chat_id trying to break out of
    # the URL path.
    if not chat_id:
        return {"error": "Teams standalone send: chat_id (conversation ID) is required"}
    if not _TEAMS_CONV_ID_RE.match(chat_id):
        return {"error": "Teams standalone send: chat_id contains characters outside the Bot Framework conversation ID set"}
    if not _TEAMS_CONV_ID_RE.match(tenant_id):
        return {"error": "Teams standalone send: TEAMS_TENANT_ID contains characters outside the expected set"}

    token_url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"
    activities_url = f"{service_url}v3/conversations/{chat_id}/activities"

    try:
        # Per-request timeouts so a slow STS endpoint cannot starve the
        # subsequent activity POST of its budget.
        per_request_timeout = aiohttp.ClientTimeout(total=15.0)
        async with aiohttp.ClientSession(trust_env=True) as session:
            async with session.post(
                token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "scope": "https://api.botframework.com/.default",
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=per_request_timeout,
            ) as token_resp:
                if token_resp.status >= 400:
                    body = await token_resp.text()
                    return {"error": f"Teams standalone send: token request failed ({token_resp.status}): {body[:300]}"}
                token_payload = await token_resp.json()
            access_token = token_payload.get("access_token")
            if not access_token:
                return {"error": "Teams standalone send: token response missing access_token"}

            activity = {
                "type": "message",
                "text": message,
                "textFormat": "markdown",
            }
            async with session.post(
                activities_url,
                json=activity,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                },
                timeout=per_request_timeout,
            ) as send_resp:
                if send_resp.status >= 400:
                    body = await send_resp.text()
                    return {"error": f"Teams standalone send: activity post failed ({send_resp.status}): {body[:300]}"}
                send_payload = await send_resp.json()
        return {
            "success": True,
            "message_id": send_payload.get("id"),
        }
    except asyncio.CancelledError:
        raise
    except Exception as e:
        logger.debug("Teams standalone send raised", exc_info=True)
        return {"error": f"Teams standalone send failed: {e}"}


class TeamsAdapter(_TeamsInboundMixin, _TeamsOutboundMixin, BasePlatformConnector, BasePlatformAdapter):
    """Microsoft Teams adapter built on the microsoft-teams-apps SDK.

    Owns one aiohttp webhook server for the lifetime of a connection.  The
    SDK is responsible for auth and activity parsing; this adapter is
    responsible for the HTTP surface, for turning inbound activities into
    gateway :class:`MessageEvent` objects, and for pushing outbound text and
    adaptive cards through the SDK.

    Invariants:
        * ``_conv_refs`` is keyed by conversation id and only ever read on
          the outbound path.  A missing entry is not an error: the adapter
          falls back to sending by chat id.
        * Outbound calls are guarded by ``_app`` being set.  Sending before
          :meth:`connect` returns a failed :class:`SendResult` rather than
          raising, so a caller cannot take down a turn.
    """

    MAX_MESSAGE_LENGTH = 28000  # Teams text message limit (~28 KB)
    splits_long_messages = True  # send() chunks via truncate_message()

    def __init__(self, config: PlatformConfig):
        """Resolve credentials and initialize adapter state.

        No I/O happens here: :meth:`connect` starts the server.

        Args:
            config: Platform configuration.  Its ``extra`` mapping supplies
                ``client_id``, ``client_secret``, ``tenant_id`` and
                ``port``; the environment wins where both are set.
        """
        super().__init__(config, Platform("teams"))
        extra = config.extra or {}
        self._client_id = extra.get("client_id") or os.getenv("TEAMS_CLIENT_ID", "")
        self._client_secret = extra.get("client_secret") or os.getenv("TEAMS_CLIENT_SECRET", "")
        self._tenant_id = extra.get("tenant_id") or os.getenv("TEAMS_TENANT_ID", "")
        self._port = _coerce_port(extra.get("port") or os.getenv("TEAMS_PORT", str(_DEFAULT_PORT)))
        self._app: Optional["App"] = None
        self._runner: Optional["web.AppRunner"] = None
        self._dedup = MessageDeduplicator(max_size=1000)
        # chat_id -> ConversationReference, captured from inbound messages
        # so outbound cards are sent with the right conversation type
        # (personal / group chat / channel).
        self._conv_refs: Dict[str, Any] = {}

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Install the SDK if needed, then start the webhook server.

        Lazy installation is attempted first, so a process that starts
        without the SDK can still come up.  Once the SDK is importable the
        adapter creates the aiohttp application, registers the SDK routes
        into it through :class:`_AiohttpBridgeAdapter`, binds the message
        and card-action handlers, and starts a TCP site on all interfaces.

        Args:
            is_reconnect: Whether this call follows a reconnect.  The server
                bind is unconditional, so the flag is accepted for
                signature parity but does not change the path taken.

        Returns:
            ``True`` when the webhook server is listening.  ``False`` when
            the SDK or aiohttp could not be made available, when
            credentials are missing, or when starting the site raised.

        Raises:
            Nothing; every failure is recorded with
            :meth:`_set_fatal_error` so the runner can decide whether to
            retry.
        """
        if not self._client_id or not self._client_secret or not self._tenant_id:
            self._set_fatal_error(
                "MISSING_CREDENTIALS",
                "TEAMS_CLIENT_ID, TEAMS_CLIENT_SECRET, and TEAMS_TENANT_ID are all required",
                retryable=False,
            )
            return False

        try:
            # Create the aiohttp application first: the bridge adapter wires
            # the SDK's routes into it during ``initialize()``.
            # client_max_size caps Bot Framework activity bodies, which are
            # JSON and well under 1 MiB; the explicit limit keeps oversized
            # or chunked bodies from being buffered without bound on a
            # 0.0.0.0 bind (same pattern as webhook.py / raft, #58536/#58902).
            aiohttp_app = web.Application(client_max_size=_MAX_BODY_BYTES)
            aiohttp_app.router.add_get("/health", lambda _: web.Response(text="ok"))

            self._app = App(
                client_id=self._client_id,
                client_secret=self._client_secret,
                tenant_id=self._tenant_id,
                http_server_adapter=_AiohttpBridgeAdapter(aiohttp_app),
                client=ClientOptions(headers={"User-Agent": "Encre"}),
            )

            # Register message handler before initialize()
            @self._app.on_message
            async def _handle_message(ctx: ActivityContext[MessageActivity]):
                """Route one inbound message activity to the adapter."""
                await self._on_message(ctx)

            @self._app.on_card_action
            async def _handle_card_action(
                ctx: ActivityContext[AdaptiveCardInvokeActivity],
            ) -> InvokeResponse[AdaptiveCardActionMessageResponse]:
                """Route one inbound adaptive card button click to the adapter."""
                return await self._on_card_action(ctx)

            # initialize() calls register_route() on the bridge, which adds
            # POST /api/messages to aiohttp_app automatically
            await self._app.initialize()

            self._runner = web.AppRunner(aiohttp_app)
            await self._runner.setup()
            site = web.TCPSite(self._runner, "0.0.0.0", self._port)
            await site.start()

            self._running = True
            self._mark_connected()
            logger.info(
                "Webhook server listening on 0.0.0.0:%d%s",
                self._port,
                _WEBHOOK_PATH,
            )
            return True

        except Exception as e:
            self._set_fatal_error(
                "CONNECT_FAILED",
                f"Teams connection failed: {e}",
                retryable=True,
            )
            logger.error("Failed to connect: %s", e)
            return False

    async def disconnect(self) -> None:
        """Stop the webhook server and release the SDK app.

        Idempotent: every handle is checked before use, so a second call and
        a call before :meth:`connect` are both no-ops rather than errors.

        Args:
            None.

        Returns:
            Nothing.
        """
        self._running = False
        if self._runner:
            await self._runner.cleanup()
            self._runner = None
        self._app = None
        self._mark_disconnected()
        logger.info("Disconnected")


# -- Interactive setup -------------------------------------------------------


def interactive_setup() -> None:
    """Interactive ``encre gateway setup`` flow for the Teams platform.

    Walks the operator through the Teams CLI bootstrap and records the
    credentials in the data-dir ``.env``.  Lazy-imports the setup helpers so
    this plugin stays importable in non-CLI contexts that have no terminal.

    Args:
        None.

    Returns:
        Nothing.  Returns early when the operator declines to reconfigure,
        or when a required credential is left blank.

    Note:
        Restricting access is offered as the recommended path; choosing open
        access records ``TEAMS_ALLOW_ALL_USERS=true``, which is what
        :meth:`_on_card_action` checks before honoring an approval click.
    """
    from encre.pluginapi.system import (
        get_env_value,
        save_env_value,
    )
    from encre.pluginapi.system import (
        prompt,
        prompt_yes_no,
        print_info,
        print_success,
        print_warning,
    )

    existing_id = get_env_value("TEAMS_CLIENT_ID")
    if existing_id:
        print_info(f"Teams: already configured (app ID: {existing_id})")
        if not prompt_yes_no("Reconfigure Teams?", False):
            return

    print_info("You'll need the Teams CLI. If you haven't already:")
    print_info("  npm install -g @microsoft/teams.cli@preview")
    print_info("  teams login")
    print()
    print_info("Then expose port 3978 publicly (devtunnel / ngrok / cloudflared),")
    print_info("and create your bot:")
    print_info('  teams app create --name "Encre" --endpoint "https://<tunnel>/api/messages"')
    print()
    print_info("The CLI will print CLIENT_ID, CLIENT_SECRET, and TENANT_ID. Paste them below.")
    print()

    client_id = prompt("Client ID", default=existing_id or "")
    if not client_id:
        print_warning("Client ID is required —skipping Teams setup")
        return
    save_env_value("TEAMS_CLIENT_ID", client_id.strip())

    client_secret = prompt("Client secret", default=get_env_value("TEAMS_CLIENT_SECRET") or "", password=True)
    if not client_secret:
        print_warning("Client secret is required —skipping Teams setup")
        return
    save_env_value("TEAMS_CLIENT_SECRET", client_secret.strip())

    tenant_id = prompt("Tenant ID", default=get_env_value("TEAMS_TENANT_ID") or "")
    if not tenant_id:
        print_warning("Tenant ID is required —skipping Teams setup")
        return
    save_env_value("TEAMS_TENANT_ID", tenant_id.strip())

    print()
    print_info("To find your AAD object ID for the allowlist: teams status --verbose")
    if prompt_yes_no("Restrict access to specific users? (recommended)", True):
        allowed = prompt(
            "Allowed AAD object IDs (comma-separated)",
            default=get_env_value("TEAMS_ALLOWED_USERS") or "",
        )
        if allowed:
            save_env_value("TEAMS_ALLOWED_USERS", allowed.replace(" ", ""))
            print_success("Allowlist configured")
        else:
            save_env_value("TEAMS_ALLOWED_USERS", "")
    else:
        save_env_value("TEAMS_ALLOW_ALL_USERS", "true")
        print_warning("⚠️  Open access —anyone who can message the bot can command it.")

    print()
    print_success("Teams configuration saved to data dir/.env")
    print_info("Install the app in Teams:  teams app install --id <teamsAppId>")
    print_info("Restart the gateway:       encre gateway restart")


# -- Plugin entry point ------------------------------------------------------


def _build_adapter(config):
    """Construct the adapter for the platform registry entry.

    Registered as ``adapter_factory`` on the :class:`PlatformEntry` below
    and invoked by :class:`encre.gateway.run.GatewayRunner` once
    configuration is validated.

    Args:
        config: A :class:`encre.gateway.config.PlatformConfig` for Teams.

    Returns:
        A configured :class:`TeamsAdapter` instance.
    """
    return TeamsAdapter(config)
