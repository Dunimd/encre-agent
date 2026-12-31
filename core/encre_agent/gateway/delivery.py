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

__doc__ = """Gateway outbound delivery routing.

This is the *out-of-band* send path. The live chat loop (adapter receives a
message -> runner resolves a session -> agent runs ->
:class:`encre_agent.gateway.stream_consumer.GatewayStreamConsumer` edits a preview
message in place) handles conversational replies. Anything that is not a reply
to the message currently being answered -- a cron firing, a heartbeat, a
``send_message`` tool call aimed at another chat -- goes through here instead.

A single router takes a content blob plus a list of target strings and delivers
to each, handling:

- **Explicit targets** -- ``"platform:chat_id"`` strings (e.g.
  ``"telegram:123456789"``), the canonical cron send form.
- **Adapter-id targets** -- bare adapter names (e.g. ``"telegram"``), delivered
  to the adapter's auto-detected push target (``default_push_chat_id``).
- **Origin fallback** -- when no targets are given, deliver back to the
  originating chat (the live-reply path).
- **Truncation** -- outputs over :data:`MAX_PLATFORM_OUTPUT` chars are saved in
  full to an audit file and the adapter receives either the full payload (when
  it advertises ``splits_long_messages``) or a truncated payload with a
  ``"... [truncated, full output saved to <path>]"`` note.

This is independent of the live chat stream (which is driven by
:meth:`encre_agent.gateway.platforms.base.BasePlatformAdapter.handle_message`): cron
outputs and explicit-target sends flow through here and are deliberately NOT
mirrored into session history.

Public API:
    * :class:`DeliveryRouter` -- the router the runner owns.
    * :class:`DeliveryTarget` -- one parsed target string.
    * :class:`DeliveryResult` -- the per-target outcome.
"""

import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from encre_agent.paths import get_data_dir
from encre.logging_config import get_logger

logger = get_logger("encre_agent.gateway.delivery")

#: Process-wide gateway runner used by the plugin SDK facade.  ``None`` until
#: :class:`encre_agent.server.app.EncreServer` wires its runner, and cleared when
#: that runner stops so a shutting-down gateway never accepts new sends.
_ACTIVE_GATEWAY_RUNNER: Any | None = None


def set_active_gateway_runner(runner: Any) -> None:
    """Register the process-wide gateway runner backing the SDK connector push."""
    global _ACTIVE_GATEWAY_RUNNER
    _ACTIVE_GATEWAY_RUNNER = runner


def clear_active_gateway_runner(runner: Any | None = None) -> None:
    """Clear the active runner, only when *runner* is None or still current."""
    global _ACTIVE_GATEWAY_RUNNER
    if runner is None or _ACTIVE_GATEWAY_RUNNER is runner:
        _ACTIVE_GATEWAY_RUNNER = None


def get_active_gateway_runner() -> Any | None:
    """Return the active gateway runner, or ``None`` before server wiring."""
    return _ACTIVE_GATEWAY_RUNNER

# Soft cap for platform output. Outputs over this threshold are saved to disk
# in full, and the adapter receives a truncated payload with a pointer to the
# saved file (unless the adapter handles its own chunking).
MAX_PLATFORM_OUTPUT = 4000
# Suffix appended to truncated payloads to indicate the full output location.
_TRUNCATION_NOTE = "... [truncated, full output saved to {path}]"


@dataclass(frozen=True)
class DeliveryTarget:
    """A resolved delivery destination.

    Frozen because targets are parsed once per :meth:`DeliveryRouter.deliver`
    call and then only read. It carries both the human-entered form and the
    split form, which keeps failure reporting able to quote what the caller
    actually typed.

    Attributes:
        raw: The original target string (e.g. ``"telegram:123"`` or
            ``"telegram"``). Surfaced verbatim in every
            :class:`DeliveryResult`.
        platform: The adapter/platform name (e.g. ``"telegram"``).
        chat_id: The explicit chat id, or ``None`` when the target was a bare
            adapter id (resolved at send time via ``default_push_chat_id``).
    """

    raw: str
    platform: str
    chat_id: str | None = None

    @classmethod
    def parse(cls, raw: str) -> "DeliveryTarget":
        """Parse a target string into a :class:`DeliveryTarget`.

        Accepted forms:
        - ``"platform:chat_id"`` -- explicit chat.
        - ``"platform"`` -- adapter id, resolved to its push target at send.

        Args:
            raw: The target as the caller wrote it. Surrounded whitespace is
                stripped; an empty chat id after the colon is treated as a
                bare adapter-id target rather than an error.

        Returns:
            The parsed target.

        Note:
            ``split(":", 1)`` keeps any further colons inside the chat id
            intact, which matters for platforms that namespace ids with colons.
        """
        raw = raw.strip()
        if ":" in raw:
            platform, chat_id = raw.split(":", 1)
            return cls(raw=raw, platform=platform.strip(), chat_id=chat_id.strip() or None)
        return cls(raw=raw, platform=raw, chat_id=None)


@dataclass
class DeliveryResult:
    """Outcome for one target of a :meth:`DeliveryRouter.deliver` call.

    One result is produced per input target string, in input order, so callers
    can zip the two lists to report partial success.

    Attributes:
        target: The raw target string this result is for.
        success: Whether the adapter reported a successful send.
        message_id: Platform message id, when the adapter returned one.
        error: Failure description; only populated on failure.
        truncated: Whether the payload was truncated before sending.
        saved_path: Where the full untruncated output was written.
    """

    target: str
    success: bool
    message_id: str | None = None
    error: str | None = None
    truncated: bool = False
    saved_path: str | None = None


class DeliveryRouter:
    """Routes outbound content to one or more platform targets.

    Owned by :class:`encre_agent.gateway.run.GatewayRunner` (which holds the
    live adapter instances). Callers (automation/cron push, the send engine)
    pass a content blob and a list of target strings; the router resolves each
    to a live adapter, applies truncation, and sends.

    Lifecycle: constructed once with the adapter manager -> ``deliver()`` as
    many times as needed -> discarded at gateway shutdown. The router itself
    holds no state beyond configuration, so it is safe to share across tasks.

    Failure isolation: a missing adapter, an unresolvable chat id, or a send
    exception is recorded on that target's :class:`DeliveryResult` and the loop
    moves on. One bad target never suppresses the good ones, which is what
    makes multi-target cron sends reportable instead of all-or-nothing.
    """

    def __init__(
        self,
        adapter_manager: Any,
        *,
        max_output: int = MAX_PLATFORM_OUTPUT,
        audit_dir: str | Path | None = None,
    ) -> None:
        """Initialize the delivery router with an adapter manager and optional config.

        Args:
            adapter_manager: The gateway's adapter manager instance, holding
                live adapter references keyed by platform name. The router
                reads its private ``_instances`` mapping directly, so this is
                a gateway-internal contract rather than a public API.
            max_output: Maximum output length before truncation is applied.
                Defaults to :data:`MAX_PLATFORM_OUTPUT`.
            audit_dir: Directory for saving truncated output files. Defaults
                to ``<data_dir>/telemetry/audit/delivery`` if not provided.
        """
        self._am = adapter_manager
        self._max_output = max_output
        if audit_dir is None:
            audit_dir = Path(get_data_dir("telemetry", "audit")) / "delivery"
        self._audit_dir = Path(audit_dir)

    # --- Adapter lookup ---

    def _get_adapter(self, platform: str) -> Any | None:
        """Look up a live adapter instance by platform name.

        Args:
            platform: The platform/adapter name to look up.

        Returns:
            The adapter instance if it is running, or ``None`` with a warning
            logged if not found. ``None`` is not an exception: a cron target
            pointing at a platform that failed to start is a normal operating
            condition that should report per-target failure, not abort the
            whole delivery.
        """
        instances = getattr(self._am, "_instances", {}) or {}
        adapter = instances.get(platform)
        if adapter is None:
            logger.debug("adapter '%s' not running", platform)
        return adapter

    def _resolve_default_chat_id(self, adapter: Any) -> str | None:
        """Resolve a bare target's chat id: home channel, then last inbound chat."""
        config = getattr(adapter, "config", None)
        home = getattr(config, "home_channel", None) if config is not None else None
        chat_id = getattr(home, "chat_id", None) if home is not None else None
        if chat_id:
            return str(chat_id)
        gateway_config = getattr(self._am, "_gateway_config", None)
        homes = getattr(gateway_config, "home_channels", None) or {}
        name = str(getattr(adapter, "name", "") or "")
        home = homes.get(name) if isinstance(homes, dict) else None
        chat_id = getattr(home, "chat_id", None) if home is not None else None
        if chat_id:
            return str(chat_id)
        push = getattr(adapter, "default_push_chat_id", None)
        if push:
            return str(push)
        return None

    def _resolve_chat_id(self, adapter: Any, target: DeliveryTarget) -> str | None:
        """Resolve the chat id for a target, falling back to the adapter's
        home channel or auto-detected push target (the most recent inbound chat).
        """
        if target.chat_id:
            return target.chat_id
        push = self._resolve_default_chat_id(adapter)
        if push is None:
            logger.debug("target '%s' has no explicit chat_id and adapter has no default push target", target.raw)
        return push

    # --- Output truncation ---

    def _maybe_truncate(self, content: str, adapter: Any) -> tuple[str, bool, str | None]:
        """Apply truncation per the adapter's capability bits.

        Returns ``(payload, truncated, saved_path)``:
        - If the adapter self-chunks (``splits_long_messages``), the full
          content is returned unchanged.
        - Otherwise, over-cap content is saved to an audit file and a
          truncated payload with a note is returned.
        - Under-cap content passes through unchanged.

        Args:
            content: The full output text.
            adapter: The target adapter, consulted for its
                ``splits_long_messages`` capability bit.

        Returns:
            Tuple of payload to send, whether truncation happened, and the
            audit file path when it did.

        Note:
            The cut point is computed as ``max_output - len(note) - 1`` so that
            ``payload + newline + note`` lands exactly on the cap. This keeps
            the delivered payload inside the platform limit while still
            pointing at the full output.
        """
        if not content or len(content) <= self._max_output:
            return content, False, None
        if getattr(adapter, "splits_long_messages", False):
            # Adapter chunks the payload itself -- pass it through untouched.
            return content, False, None
        # Over cap: truncate and save the full output to disk for audit.
        saved = self._save_audit(content)
        note = _TRUNCATION_NOTE.format(path=saved)
        cut = self._max_output - len(note) - 1
        if cut < 0:
            cut = 0
        payload = content[:cut] + "\n" + note
        logger.info("truncated %d -> %d chars, full saved to %s", len(content), len(payload), saved)
        return payload, True, saved

    def _save_audit(self, content: str) -> str:
        """Write the full content to an encrypted audit file and return its path."""
        from encre_agent.secure_io import write_text

        try:
            name = f"output_{int(time.time() * 1000)}.txt"
            path = self._audit_dir / name
            write_text(path, content)
            return str(path)
        except Exception:
            logger.exception("failed to save audit output")
            return "<save failed>"

    # --- Delivery ---

    async def deliver(
        self,
        content: str,
        targets: list[str] | None = None,
        *,
        origin: tuple[str, str] | None = None,
    ) -> list[DeliveryResult]:
        """Deliver content to each target.

        Args:
            content: The text to deliver. Truncation is applied per target, so
                the same blob may be shortened for one platform and passed in
                full to another.
            targets: Target strings (``"platform:chat_id"`` or ``"platform"``).
                When ``None`` or empty, falls back to ``origin`` (the
                originating platform + chat id) if provided.
            origin: Optional ``(platform, chat_id)`` fallback when no explicit
                targets are given (the live-reply or cron-home case).

        Returns:
            One :class:`DeliveryResult` per target, in target order. An empty
            list when there was nowhere to deliver.
        """
        if not targets and origin is not None:
            plat, chat = origin
            targets = [f"{plat}:{chat}" if chat else plat]
        if not targets:
            logger.info("no targets and no origin -- nothing to deliver")
            return []

        results: list[DeliveryResult] = []
        for raw in targets:
            target = DeliveryTarget.parse(raw)
            adapter = self._get_adapter(target.platform)
            if adapter is None:
                results.append(DeliveryResult(target=raw, success=False, error=f"adapter '{target.platform}' not running"))
                continue
            chat_id = self._resolve_chat_id(adapter, target)
            if not chat_id:
                results.append(DeliveryResult(target=raw, success=False, error="no resolvable chat_id"))
                continue
            payload, truncated, saved = self._maybe_truncate(content, adapter)
            try:
                res = await adapter.send(chat_id, payload)
                results.append(
                    DeliveryResult(
                        target=raw,
                        success=bool(getattr(res, "success", False)),
                        message_id=getattr(res, "message_id", None),
                        error=getattr(res, "error", None) if not getattr(res, "success", False) else None,
                        truncated=truncated,
                        saved_path=saved,
                    )
                )
            except Exception as e:
                logger.warning("send to '%s' failed: %s", raw, e)
                results.append(DeliveryResult(target=raw, success=False, error=str(e)))
        return results


def list_connectors() -> list[dict[str, Any]]:
    """List connected gateway connectors for the plugin SDK.

    Returns one descriptor per live adapter: ``name`` (target prefix),
    ``label`` (display name), ``connected`` (always ``True`` for this list) and
    ``default_target`` (``"<name>:<chat_id>"`` when a home channel or inbound
    chat is known, otherwise ``None``).  Empty when no gateway runner is active.
    """
    runner = get_active_gateway_runner()
    if runner is None:
        return []
    instances = getattr(runner, "instances", {}) or {}
    delivery = getattr(runner, "delivery", None)
    connectors: list[dict[str, Any]] = []
    for name, adapter in sorted(instances.items()):
        label = str(name)
        try:
            from encre_agent.gateway.platform_registry import platform_registry

            entry = platform_registry.get(name)
            if entry is not None and getattr(entry, "label", None):
                label = str(entry.label)
        except Exception:
            logger.debug("platform label lookup failed", exc_info=True)
        default_chat = delivery._resolve_default_chat_id(adapter) if delivery is not None else getattr(adapter, "default_push_chat_id", None)
        default_target = f"{name}:{default_chat}" if default_chat else None
        connectors.append(
            {
                "name": name,
                "label": label,
                "connected": True,
                "default_target": default_target,
            }
        )
    return connectors


async def deliver_to_connectors(
    content: str,
    targets: list[str] | None = None,
    *,
    origin: tuple[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Deliver content through the gateway's unified connector router.

    Args:
        content: Message text to send.
        targets: Options such as ``"qqbot"`` (uses that connector's home
            channel or most recent inbound chat) or ``"qqbot:<chat_id>"``.
            When omitted or empty, every connected connector is targeted.
        origin: Optional ``(platform, chat_id)`` fallback when no targets are
            supplied and no connector instances exist.

    Returns:
        A list of serialized :class:`DeliveryResult` dicts in target order.
    """
    runner = get_active_gateway_runner()
    if runner is None:
        raise RuntimeError("gateway is not running")
    if not targets:
        instances = getattr(runner, "instances", {}) or {}
        targets = sorted(instances)
    if not targets and origin is None:
        return []
    results = await runner.delivery.deliver(content, list(targets) if targets else None, origin=origin)
    return [asdict(result) for result in results]
