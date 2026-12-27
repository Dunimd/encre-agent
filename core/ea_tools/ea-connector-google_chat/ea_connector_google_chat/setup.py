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

"""Registration hooks, setup wizard, and standalone REST sender."""

import asyncio
import os
import re
from typing import Any, Dict, List, Optional

import aiohttp
from google.auth.transport.requests import Request as GoogleAuthRequest

from encre.pluginapi import PlatformConfig

from .auth import load_adc_credentials, load_service_account_credentials
from .common import (
    check_google_chat_requirements,
    chunk_text,
    format_message,
    logger,
    resolve_transport_settings,
)

# Strict space resource-name pattern. ``spaces/<id>`` may only contain
# Google Chat's documented character set; anything else means a tampered
# chat_id attempting to break out of the REST URL path (path traversal,
# ``?`` query injection, ``#`` fragment truncation). Per
# https://developers.google.com/workspace/chat/api/reference/rest/v1/spaces.messages/create
# the parent must be ``spaces/{space}``; ``users/{id}`` is not a valid parent.
_GCHAT_CHAT_ID_RE = re.compile(r"^spaces/[A-Za-z0-9_-]+$")
_GCHAT_THREAD_ID_RE = re.compile(r"^spaces/[A-Za-z0-9_-]+/threads/[A-Za-z0-9_-]+$")


def _validate_config(config: PlatformConfig) -> bool:
    """Return whether *config* describes a usable Google Chat inbound transport.

    Exactly one transport must be configured: an HTTP callback URL, or a
    Pub/Sub pair of project id plus subscription name.

    Args:
        config: The platform config being probed; the relevant keys live
            under ``config.extra``.

    Returns:
        ``True`` when either transport is fully specified.
    """
    extra = getattr(config, "extra", {}) or {}
    project, subscription, http_events_url = resolve_transport_settings(extra)
    return bool(http_events_url or (project and subscription))


def _check_for_registry() -> bool:
    """Registry ``check_fn``: dependencies installed AND transport configured.

    The registry pass at ``gateway/config.py:_apply_env_overrides`` appends
    the platform to ``cfg.platforms`` whenever this returns ``True``, so the
    env-var gate here is what stops an unconfigured user from accidentally
    finding ``google_chat`` enabled -- it requires either an HTTP callback
    URL or both Pub/Sub identifiers to be present.

    Returns:
        ``True`` when the dependencies are available and at least one
        inbound transport is configured via environment.
    """
    if not check_google_chat_requirements():
        return False
    project, subscription, http_events_url = resolve_transport_settings()
    return bool(http_events_url or (project and subscription))


def _is_connected(config: PlatformConfig) -> bool:
    """Report whether this platform is currently connected.

    Polled by ``GatewayConfig.get_connected_platforms()``.

    Args:
        config: The platform config being polled.

    Returns:
        ``True`` when the platform is enabled and its inbound transport is
        configured.
    """
    return bool(getattr(config, "enabled", False)) and _validate_config(config)


def _env_enablement() -> Optional[Dict[str, Any]]:
    """Seed ``PlatformConfig.extra`` from environment variables.

    Runs during ``_apply_env_overrides``, which happens before any adapter
    object exists, so ``gateway status`` and ``get_connected_platforms()``
    can reflect env-only configuration without instantiating a Pub/Sub
    client.

    Returns ``None`` when neither an HTTP callback URL nor both Pub/Sub
    identifiers are set; the caller then skips auto-enabling the platform.

    The ``home_channel`` key is a special case: the core hook converts it
    into a real ``HomeChannel`` dataclass on the ``PlatformConfig`` rather
    than merging it into ``extra``.

    Returns:
        The seed mapping of env-sourced keys, or ``None`` when no inbound
        transport is configured through the environment.
    """
    project, subscription, http_events_url = resolve_transport_settings()
    if not (http_events_url or (project and subscription)):
        return None
    seed: Dict[str, Any] = {}
    if project:
        seed["project_id"] = project
    if subscription:
        seed["subscription_name"] = subscription
    if http_events_url:
        seed["http_events_url"] = http_events_url
    http_events_audience = os.getenv("GOOGLE_CHAT_HTTP_EVENTS_AUDIENCE")
    if http_events_audience:
        seed["http_events_audience"] = http_events_audience
    http_events_sa_email = os.getenv("GOOGLE_CHAT_HTTP_EVENTS_SERVICE_ACCOUNT_EMAIL")
    if http_events_sa_email:
        seed["http_events_service_account_email"] = http_events_sa_email
    sa_json = os.getenv("GOOGLE_CHAT_SERVICE_ACCOUNT_JSON") or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    if sa_json:
        seed["service_account_json"] = sa_json
    home = os.getenv("GOOGLE_CHAT_HOME_CHANNEL")
    if home:
        seed["home_channel"] = {
            "chat_id": home,
            "name": os.getenv("GOOGLE_CHAT_HOME_CHANNEL_NAME", "Home"),
        }
    return seed


def interactive_setup() -> None:
    """Interactive Google Chat configuration wizard.

    Called by the ``encre setup`` flow, which uses these wizard hooks for
    platform packages rather than a static platform data block. The steps
    mirror those of the built-in platforms: print the GCP prerequisites,
    prompt for the environment variables, and persist them to
    ``<data dir>/.env`` so the next gateway start picks them up.
    """
    from encre.pluginapi.system import (
        get_env_value,
        print_info,
        print_success,
        print_warning,
        prompt,
        prompt_yes_no,
        save_env_value,
    )

    existing_sub = get_env_value("GOOGLE_CHAT_SUBSCRIPTION_NAME")
    if existing_sub:
        print_info(f"Google Chat: already configured (subscription: {existing_sub})")
        if not prompt_yes_no("Reconfigure Google Chat?", False):
            return

    print_info("Google Chat needs a GCP project, a Pub/Sub topic + subscription,")
    print_info("and a Service Account with Pub/Sub Subscriber on the subscription.")
    print_info("Walkthrough:")
    print_info("  1. Create or select a GCP project; enable Google Chat API + Cloud Pub/Sub API.")
    print_info("  2. Create a Service Account (no project-level IAM role needed).")
    print_info("  3. Create a Pub/Sub topic (e.g. encre-chat-events) and a Pull subscription.")
    print_info("  4. On the TOPIC: add chat-api-push@system.gserviceaccount.com as Pub/Sub Publisher.")
    print_info("  5. On the SUBSCRIPTION: grant your Service Account Pub/Sub Subscriber.")
    print_info("  6. Download the Service Account JSON key.")
    print_info("  7. Google Chat API console →Configuration: connection = Cloud Pub/Sub,")
    print_info("     point at the topic, enable 1:1 + group, restrict visibility.")
    print_info("  8. Install the bot in a space (fires ADDED_TO_SPACE and resolves its user_id).")
    print_info("")
    print_info("Full guide: website/docs/user-guide/messaging/google_chat.md")
    print_info("")

    project = prompt(
        "GCP project ID (e.g. my-project)",
        default=get_env_value("GOOGLE_CHAT_PROJECT_ID") or "",
    )
    if not project:
        print_warning("Project ID is required; skipping Google Chat setup")
        return
    save_env_value("GOOGLE_CHAT_PROJECT_ID", project.strip())

    subscription = prompt(
        "Pub/Sub subscription (projects/<proj>/subscriptions/<sub>)",
        default=get_env_value("GOOGLE_CHAT_SUBSCRIPTION_NAME") or "",
    )
    if not subscription:
        print_warning("Subscription is required; skipping Google Chat setup")
        return
    save_env_value("GOOGLE_CHAT_SUBSCRIPTION_NAME", subscription.strip())

    sa_path = prompt(
        "Path to Service Account JSON (or inline JSON)",
        default=get_env_value("GOOGLE_CHAT_SERVICE_ACCOUNT_JSON") or "",
        password=True,
    )
    if sa_path:
        save_env_value("GOOGLE_CHAT_SERVICE_ACCOUNT_JSON", sa_path.strip())

    if prompt_yes_no("Restrict access to specific users? (recommended)", True):
        allowed = prompt(
            "Allowed user emails (comma-separated)",
            default=get_env_value("GOOGLE_CHAT_ALLOWED_USERS") or "",
        )
        if allowed:
            save_env_value("GOOGLE_CHAT_ALLOWED_USERS", allowed.replace(" ", ""))
            print_success("Allowlist configured")
        else:
            save_env_value("GOOGLE_CHAT_ALLOWED_USERS", "")
    else:
        save_env_value("GOOGLE_CHAT_ALLOW_ALL_USERS", "true")
        print_warning("⚠️  Open access: anyone who can DM the bot can command it.")

    home = prompt(
        "Home space for cron/notification delivery (e.g. spaces/AAAA, or empty)",
        default=get_env_value("GOOGLE_CHAT_HOME_CHANNEL") or "",
    )
    if home:
        save_env_value("GOOGLE_CHAT_HOME_CHANNEL", home.strip())

    print()
    print_success("Google Chat configuration saved to data dir/.env")
    print_info("Restart the gateway: encre gateway restart")


async def _standalone_send(
    pconfig: Any,
    chat_id: str,
    message: str,
    *,
    thread_id: Optional[str] = None,
    media_files: Optional[List[str]] = None,
    force_document: bool = False,
) -> Dict[str, Any]:
    """POST one Google Chat message over REST, without the google-cloud SDK.

    Used by ``tools/send_message_tool._send_via_adapter`` when the gateway
    runner is not running in this process -- for example ``encre cron`` as a
    separate process from ``encre gateway``. Without this hook a cron job
    with ``deliver=google_chat`` fails with "No live adapter for platform".

    Configuration: service-account credentials from
    ``GOOGLE_CHAT_SERVICE_ACCOUNT_JSON``, ``GOOGLE_APPLICATION_CREDENTIALS``,
    or Application Default Credentials, plus a space resource name as
    ``chat_id`` (e.g. ``spaces/AAAA-BBBB``).

    Security: ``chat_id`` and ``thread_id`` are validated against Google
    Chat's documented resource-name character set before substitution into
    the REST URL, so a tampered value cannot path-traverse or inject a query
    or fragment.

    ``media_files`` and ``force_document`` are accepted only for signature
    parity; the standalone path does not implement attachments, so such
    messages go out text-only. The live adapter handles attachments properly.

    Args:
        pconfig: The platform config carrying optional ``extra`` overrides.
        chat_id: Space resource name, e.g. ``spaces/AAAA``.
        message: Plain text body to send.
        thread_id: Optional thread resource name to reply into.
        media_files: Accepted for parity; ignored on this path.
        force_document: Accepted for parity; ignored on this path.

    Returns:
        A dict with either the created message info or an ``error`` string.
    """
    if not chat_id:
        return {"error": "Google Chat standalone send: chat_id (space resource) is required"}
    if not _GCHAT_CHAT_ID_RE.match(chat_id):
        return {"error": (f"Google Chat standalone send: chat_id {chat_id!r} must match 'spaces/<id>' with only [A-Za-z0-9_-] in the id")}
    if thread_id is not None and not _GCHAT_THREAD_ID_RE.match(thread_id):
        return {"error": (f"Google Chat standalone send: thread_id {thread_id!r} must match 'spaces/<id>/threads/<id>'")}

    extra = getattr(pconfig, "extra", {}) or {}
    sa_value = (
        str(extra.get("service_account_json") or "").strip()
        or os.getenv("GOOGLE_CHAT_SERVICE_ACCOUNT_JSON")
        or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    )

    try:
        if sa_value:
            creds = load_service_account_credentials(str(sa_value))
        else:
            creds = load_adc_credentials()
    except asyncio.CancelledError:
        raise
    except Exception as e:
        return {"error": f"Google Chat standalone send: credential load failed: {e}"}

    # Bound the synchronous urllib3-backed token refresh so a hung Google
    # STS endpoint cannot stall the cron scheduler indefinitely.
    try:
        await asyncio.wait_for(
            asyncio.to_thread(creds.refresh, GoogleAuthRequest()),
            timeout=10.0,
        )
    except asyncio.TimeoutError:
        return {"error": "Google Chat standalone send: token refresh timed out"}
    except asyncio.CancelledError:
        raise
    except Exception as e:
        return {"error": f"Google Chat standalone send: token refresh failed: {e}"}

    token = getattr(creds, "token", None)
    if not token:
        return {"error": "Google Chat standalone send: refreshed credentials have no token"}

    chunks = chunk_text(format_message(message))
    if not chunks:
        return {"error": "Google Chat standalone send: message is empty"}

    url = f"https://chat.googleapis.com/v1/{chat_id}/messages"
    message_id: Optional[str] = None
    current_thread = thread_id

    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30.0), trust_env=True) as session:
            for chunk in chunks:
                body: Dict[str, Any] = {"text": chunk}
                params: Optional[Dict[str, str]] = None
                if current_thread:
                    body["thread"] = {"name": current_thread}
                    # Required by spaces.messages.create: without it Google
                    # Chat ignores thread.name and starts a new thread.
                    params = {"messageReplyOption": "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"}
                async with session.post(
                    url,
                    json=body,
                    params=params,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                    },
                ) as resp:
                    if resp.status >= 400:
                        text = await resp.text()
                        return {"error": (f"Google Chat standalone send: API returned {resp.status}: {text[:300]}")}
                    payload = await resp.json()
                message_id = payload.get("name") or message_id
                response_thread = (payload.get("thread") or {}).get("name")
                if response_thread:
                    current_thread = response_thread
        return {
            "success": True,
            "message_id": message_id,
        }
    except asyncio.CancelledError:
        raise
    except Exception as e:
        logger.debug("Google Chat standalone send raised", exc_info=True)
        return {"error": f"Google Chat standalone send failed: {e}"}


def _check_requirements() -> bool:
    """Adapter-spec availability probe: always report the platform as available.

    Deliberately a trivial ``True``. The real gates are
    `check_google_chat_requirements` and `_check_for_registry` (are the
    Pub/Sub or HTTP-callback environment variables actually configured), and
    the latter is what decides whether ``google_chat`` ends up in
    ``cfg.platforms`` at all. Making this probe strict would make
    ``gateway status`` hide the platform for users who configure it through
    ``config.yaml`` rather than the environment.

    Returns:
        Always ``True``.
    """
    return True
