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


"""Teams meeting summary delivery helpers."""


import html
import os
from typing import Any, Optional

import httpx

from urllib.parse import quote


from microsoft_teams.api import ConversationReference as ConversationReference


from microsoft_teams.api.models.invoke_response import AdaptiveCardInvokeResponse as AdaptiveCardInvokeResponse


from encre.pluginapi import PlatformConfig
from encre.pluginapi.system import get_logger


def _parse_bool(value: Any, *, default: bool = False) -> bool:
    """Coerce a config or environment value to a boolean.

    Teams settings arrive from three places with three different shapes:
    ``bool`` from ``config.yaml``, ``str`` from environment variables, and
    ``None`` when unset.  Accepting any of them here keeps the callers free
    of per-source branching.

    Args:
        value: The raw value, of any type.
        default: Returned when ``value`` is a string that names no known
            boolean.  Real ``bool`` input is always returned unchanged, so
            ``False`` is never confused with "unset".

    Returns:
        ``True`` for ``1``/``true``/``yes``/``on``, ``False`` for
        ``0``/``false``/``no``/``off``, otherwise ``default``.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
    return default


logger = get_logger(__name__)


class _StaticAccessTokenProvider:
    """Minimal token-provider shim so outbound Graph delivery can reuse the shared client."""

    def __init__(self, access_token: str):
        """Store a static bearer token.

        Args:
            access_token: A pre-acquired Microsoft Graph access token, or any
                value that stringifies to empty when absent.
        """
        self._access_token = str(access_token or "").strip()

    async def get_access_token(self, *, force_refresh: bool = False) -> str:
        """Return the stored token to satisfy the Graph client protocol.

        Args:
            force_refresh: Ignored; a static token cannot be refreshed.

        Returns:
            The stored token.

        Raises:
            ValueError: When no token was supplied, since Graph delivery has
                no other way to authenticate.
        """
        del force_refresh
        if not self._access_token:
            raise ValueError("TEAMS_GRAPH_ACCESS_TOKEN is required for graph delivery mode.")
        return self._access_token

    def clear_cache(self) -> None:
        """No-op cache clear, matching the real token provider interface.

        Args:
            None.

        Returns:
            ``None``.
        """
        return None


class TeamsSummaryWriter:
    """Pipeline-facing Teams outbound delivery surface.

    This stays inside the existing Teams platform plugin so the meeting-pipeline
    PR can reuse one Teams integration surface instead of introducing a second
    adapter elsewhere in the gateway core.
    """

    def __init__(
        self,
        platform_config: PlatformConfig | None = None,
        *,
        graph_client: Any | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Bind the delivery dependencies.

        Args:
            platform_config: Optional platform configuration used as a base
                layer for delivery settings.  Its ``extra`` mapping, token
                and home channel are folded in before any per-call config.
            graph_client: Optional pre-built Graph client, mainly for tests.
                When ``None``, :meth:`_build_graph_client` constructs one.
            transport: Optional HTTP transport injected for tests; passed
                straight through to the httpx client.
        """
        self._platform_config = platform_config
        self._graph_client = graph_client
        self._transport = transport

    async def write_summary(
        self,
        payload: Any,
        config: dict[str, Any] | None,
        existing_record: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Deliver a meeting summary and report the delivery record.

        This is the entry point used by the meeting pipeline.  It selects a
        delivery mode, suppresses a duplicate send when a record already
        exists, and delegates to the mode-specific implementation.

        Args:
            payload: The rendered meeting summary object, exposing ``title``,
                ``summary``, ``key_decisions``, ``action_items`` and
                ``risks``.
            config: Per-call delivery overrides, merged on top of the
                platform config and the environment.
            existing_record: A previous successful delivery record.  When
                present and ``force_resend`` is not set, it is returned
                unchanged so the pipeline treats the summary as already
                delivered.

        Returns:
            A dict describing the delivery: the mode used and the target
            identifiers, message id and status the provider returned.

        Raises:
            ValueError: When the resolved mode is neither ``incoming_webhook``
                nor ``graph``, or when a required value for the chosen mode
                is missing.
        """
        merged = self._resolve_delivery_config(config)
        if existing_record and not _parse_bool(merged.get("force_resend"), default=False):
            return dict(existing_record)

        mode = str(merged.get("delivery_mode") or merged.get("mode") or "").strip().lower()
        if not mode:
            if merged.get("incoming_webhook_url"):
                mode = "incoming_webhook"
            elif merged.get("chat_id") or (merged.get("team_id") and merged.get("channel_id")):
                mode = "graph"
        if mode == "incoming_webhook":
            return await self._write_summary_via_incoming_webhook(payload, merged)
        if mode == "graph":
            return await self._write_summary_via_graph(payload, merged)
        raise ValueError("Teams delivery_mode must be 'incoming_webhook' or 'graph'.")

    def _resolve_delivery_config(self, config: dict[str, Any] | None) -> dict[str, Any]:
        """Merge delivery settings from the three configuration sources.

        Precedence, lowest to highest: the platform configuration ``extra``
        mapping, then the environment, then the per-call ``config``.  This
        matches the rest of the gateway, where a per-call override always
        wins and the environment wins over the file.

        Args:
            config: Per-call overrides, or ``None``.

        Returns:
            The merged dict.  The platform ``token`` and ``home_channel``
            are promoted to ``access_token`` and ``channel_id`` so both
            delivery modes see a uniform key set.
        """
        merged: dict[str, Any] = {}
        platform_cfg = self._platform_config
        if platform_cfg is not None:
            merged.update(dict(platform_cfg.extra or {}))
            if platform_cfg.token and "access_token" not in merged:
                merged["access_token"] = platform_cfg.token
            if platform_cfg.home_channel:
                merged.setdefault("channel_id", platform_cfg.home_channel.chat_id)
        merged.update(dict(config or {}))

        env_defaults = {
            "delivery_mode": os.getenv("TEAMS_DELIVERY_MODE", ""),
            "incoming_webhook_url": os.getenv("TEAMS_INCOMING_WEBHOOK_URL", ""),
            "access_token": os.getenv("TEAMS_GRAPH_ACCESS_TOKEN", ""),
            "team_id": os.getenv("TEAMS_TEAM_ID", ""),
            "channel_id": os.getenv("TEAMS_CHANNEL_ID", ""),
            "chat_id": os.getenv("TEAMS_CHAT_ID", ""),
        }
        for key, value in env_defaults.items():
            if value and not merged.get(key):
                merged[key] = value
        return merged

    async def _write_summary_via_incoming_webhook(
        self,
        payload: Any,
        config: dict[str, Any],
    ) -> dict[str, Any]:
        """Post a summary markdown payload to a Teams incoming webhook.

        Args:
            payload: The rendered summary object.
            config: Resolved delivery config; must contain a webhook URL.

        Returns:
            Dict with the mode, the URL used, the HTTP status and a
            ``delivered`` flag.

        Raises:
            ValueError: When ``incoming_webhook_url`` is missing.
            httpx.HTTPStatusError: When the webhook rejects the payload.
        """
        webhook_url = str(config.get("incoming_webhook_url") or "").strip()
        if not webhook_url:
            raise ValueError("TEAMS_INCOMING_WEBHOOK_URL is required for incoming_webhook mode.")
        body = {"text": self._render_summary_markdown(payload)}
        async with httpx.AsyncClient(timeout=20.0, transport=self._transport) as client:
            response = await client.post(webhook_url, json=body)
            response.raise_for_status()
        return {
            "delivery_mode": "incoming_webhook",
            "webhook_url": webhook_url,
            "status_code": response.status_code,
            "delivered": True,
        }

    async def _write_summary_via_graph(
        self,
        payload: Any,
        config: dict[str, Any],
    ) -> dict[str, Any]:
        """Post a summary through the Microsoft Graph chat or channel API.

        A ``chat_id`` delivers to a private chat; otherwise ``team_id`` and
        ``channel_id`` together target a team channel.  Graph accepts HTML
        bodies, so the payload is rendered with :meth:`_render_summary_html`.

        Args:
            payload: The rendered summary object.
            config: Resolved delivery config.

        Returns:
            Dict with the mode, the target type, the identifiers used and
            the ``id``/``webUrl`` Graph returned for the created message.

        Raises:
            ValueError: When neither a ``chat_id`` nor a ``team_id`` and
                ``channel_id`` pair is configured.
        """
        graph_client = self._build_graph_client(config)
        chat_id = str(config.get("chat_id") or "").strip()
        if chat_id:
            path = f"/chats/{quote(chat_id, safe='')}/messages"
            response = await graph_client.post_json(
                path,
                json_body={"body": {"contentType": "html", "content": self._render_summary_html(payload)}},
            )
            return {
                "delivery_mode": "graph",
                "target_type": "chat",
                "chat_id": chat_id,
                "message_id": (response or {}).get("id"),
                "web_url": (response or {}).get("webUrl"),
            }

        team_id = str(config.get("team_id") or "").strip()
        channel_id = str(config.get("channel_id") or "").strip()
        if not team_id or not channel_id:
            raise ValueError("Graph delivery mode requires chat_id, or both team_id and channel_id.")
        path = f"/teams/{quote(team_id, safe='')}/channels/{quote(channel_id, safe='')}/messages"
        response = await graph_client.post_json(
            path,
            json_body={"body": {"contentType": "html", "content": self._render_summary_html(payload)}},
        )
        return {
            "delivery_mode": "graph",
            "target_type": "channel",
            "team_id": team_id,
            "channel_id": channel_id,
            "message_id": (response or {}).get("id"),
            "web_url": (response or {}).get("webUrl"),
        }

    def _build_graph_client(self, config: dict[str, Any]) -> Any:
        """Construct or return the Microsoft Graph client.

        A statically supplied client (tests) wins.  Otherwise a static
        bearer token from the config is wrapped in
        :class:`_StaticAccessTokenProvider`; when no token is present the
        credentials in the environment are used instead.

        Args:
            config: Resolved delivery config.

        Returns:
            A Graph client bound to the selected token provider.
        """
        if self._graph_client is not None:
            return self._graph_client

        from encre.pluginapi.gateway import MicrosoftGraphTokenProvider
        from encre.pluginapi.gateway import MicrosoftGraphClient

        access_token = str(config.get("access_token") or "").strip()
        if access_token:
            return MicrosoftGraphClient(
                _StaticAccessTokenProvider(access_token),
                transport=self._transport,
            )
        return MicrosoftGraphClient(
            MicrosoftGraphTokenProvider.from_env(),
            transport=self._transport,
        )

    def _render_summary_markdown(self, payload: Any) -> str:
        """Render the summary as markdown for an incoming webhook.

        Incoming webhooks only accept ``text`` as markdown, so the sections
        are laid out as a heading followed by three bulleted lists.

        Args:
            payload: The rendered summary object.

        Returns:
            The markdown string.
        """
        lines = [
            f"**{self._title(payload)}**",
            "",
            f"Summary: {self._text(getattr(payload, 'summary', None), 'No summary available.')}",
            "",
            "Key decisions:",
            *self._bullet_lines(getattr(payload, "key_decisions", None)),
            "",
            "Action items:",
            *self._bullet_lines(getattr(payload, "action_items", None)),
            "",
            "Risks:",
            *self._bullet_lines(getattr(payload, "risks", None)),
        ]
        return "\n".join(lines)

    def _render_summary_html(self, payload: Any) -> str:
        """Render the summary as HTML for the Graph API.

        Every interpolated value is HTML-escaped, because the payload comes
        from meeting transcription text that the user did not author for
        this context.

        Args:
            payload: The rendered summary object.

        Returns:
            The HTML string.
        """
        sections = [
            ("Summary", [self._text(getattr(payload, "summary", None), "No summary available.")]),
            ("Key decisions", list(getattr(payload, "key_decisions", None) or [])),
            ("Action items", list(getattr(payload, "action_items", None) or [])),
            ("Risks", list(getattr(payload, "risks", None) or [])),
        ]
        blocks = [f"<h2>{html.escape(self._title(payload))}</h2>"]
        for heading, items in sections:
            blocks.append(f"<h3>{html.escape(heading)}</h3>")
            if len(items) == 1 and heading == "Summary":
                blocks.append(f"<p>{html.escape(str(items[0]))}</p>")
                continue
            if items:
                rendered = "".join(f"<li>{html.escape(str(item))}</li>" for item in items if str(item).strip())
                blocks.append(rendered and f"<ul>{rendered}</ul>" or "<p>None</p>")
            else:
                blocks.append("<p>None</p>")
        return "".join(blocks)

    @staticmethod
    def _title(payload: Any) -> str:
        """Return the display title for a summary.

        Falls back to the meeting reference id when no title is set, and to
        a placeholder string when neither is available, so the rendered
        output never has an empty heading.

        Args:
            payload: The rendered summary object.

        Returns:
            The title string.
        """
        title = getattr(payload, "title", None)
        if title:
            return str(title)
        meeting_ref = getattr(payload, "meeting_ref", None)
        meeting_id = getattr(meeting_ref, "meeting_id", None) if meeting_ref else None
        return f"Meeting {meeting_id or 'summary'}"

    @staticmethod
    def _text(value: Any, default: str) -> str:
        """Return a non-empty string for a summary field.

        Args:
            value: The raw field value, possibly ``None`` or whitespace.
            default: Returned when ``value`` renders as empty.

        Returns:
            The stripped string, or ``default``.
        """
        text = str(value or "").strip()
        return text or default

    @classmethod
    def _bullet_lines(cls, values: Any) -> list[str]:
        """Render a summary list field as markdown bullets.

        Blank entries are dropped rather than rendered as empty bullets, and
        a wholly empty field becomes a single ``- None`` bullet so the
        section is never absent from the layout.

        Args:
            values: Iterable of items, possibly ``None``.

        Returns:
            The rendered bullet lines.
        """
        items = [str(item).strip() for item in (values or []) if str(item).strip()]
        return [f"- {item}" for item in items] or ["- None"]
