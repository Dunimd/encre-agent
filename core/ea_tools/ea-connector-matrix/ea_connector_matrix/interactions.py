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

"""
Matrix interactive prompts backed by emoji reactions.

"""

import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


from encre.pluginapi.gateway import (
    SendResult,
)

from encre_agent.gateway.platforms.connector_common import (
    SMART_DENY_NOTICE,
    markdown_code_block,
    truncate_text_preview,
)

from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

from .common import _MATRIX_MODEL_PICKER_REACTIONS, _MATRIX_CHOICE_PICKER_REACTIONS


@dataclass
class _MatrixApprovalPrompt:
    """State of one pending exec approval answered through Matrix reactions."""

    def __init__(
        self,
        session_key: str,
        chat_id: str,
        message_id: str,
        resolved: bool = False,
        requester_user_id: str | None = None,
        expires_at: float | None = None,
    ):
        """Record the request a reaction approval prompt is answering.

        Approval prompts live entirely in Matrix reaction state, so this dataclass
        is the join key between the message the bot posted, the session that asked
        for approval, and the reactor who answered. ``bot_reaction_events`` maps
        each emoji the bot itself added to its reaction event id, so those control
        reactions can be redacted when the prompt resolves or expires.

        Args:
            session_key: Session that requested the approval.
            chat_id: Room the prompt message lives in.
            message_id: Event id the bot's prompt message has.
            resolved: Pre-set when restoring an already-answered prompt.
            requester_user_id: Matrix user id of the original requester, or
                ``None`` when that metadata was unavailable.
            expires_at: Monotonic deadline, or ``None`` for a prompt that never
                times out.
        """

        self.session_key = session_key

        self.chat_id = chat_id

        self.message_id = message_id

        self.resolved = resolved

        self.requester_user_id = requester_user_id

        self.expires_at = expires_at

        self.bot_reaction_events: dict[str, str] = {}  # emoji -> event_id


@dataclass
class _MatrixModelPickerPrompt:
    """State of one pending model picker answered through Matrix reactions."""

    chat_id: str

    message_id: str

    session_key: str

    choices: dict[str, tuple[str, str]]

    on_model_selected: Any

    requester_user_id: str | None = None

    expires_at: float | None = None

    resolved: bool = False

    bot_reaction_events: dict[str, str] = field(default_factory=dict)


@dataclass
class _MatrixChoicePickerPrompt:
    """State of one pending choice picker prompt (for example /reasoning, /fast)."""

    chat_id: str

    message_id: str

    session_key: str

    choices: dict[str, str]  # emoji -> value

    on_choice_selected: Any

    requester_user_id: str | None = None

    expires_at: float | None = None

    resolved: bool = False

    bot_reaction_events: dict[str, str] = field(default_factory=dict)


class _MatrixInteractionMixin:
    """Reaction-driven approval, model-picker and choice-picker prompts."""

    def _exec_approval_connection_error(self) -> Optional[str]:
        return None if self._client else "Not connected"

    async def _seed_prompt_reactions(self, chat_id: str, message_id: str, prompt: Any, emojis: Any) -> None:
        """Add the bot's control reactions to a prompt message."""

        for emoji in emojis:
            try:
                reaction_event_id = await self._send_reaction(chat_id, message_id, emoji)

                if reaction_event_id:
                    prompt.bot_reaction_events[emoji] = str(reaction_event_id)

            except Exception as exc:
                logger.debug("Matrix: failed to add prompt reaction %s: %s", emoji, exc)

    async def _send_exec_approval_prompt(
        self,
        *,
        chat_id: str,
        command: str,
        session_key: str,
        description: str,
        metadata: Optional[dict],
        choices: list[str],
        allow_permanent: bool,
        smart_denied: bool,
    ) -> SendResult:
        """Post a reaction-based approval prompt for a dangerous command."""
        requester_user_id = str((metadata or {}).get("requester_user_id") or "") or None
        cmd_preview = truncate_text_preview(command, 2000)

        if smart_denied:
            scope_choices = f"{SMART_DENY_NOTICE}\n"
        else:
            scope_choices = "Reply `!approve session` to approve this pattern for the session, "
            if allow_permanent:
                scope_choices += "`!approve always` to approve permanently, "

        text = (
            "⚠️**Dangerous command requires approval**\n"
            f"{markdown_code_block(cmd_preview)}\n"
            f"Reason: {description}\n\n"
            f"{scope_choices}Reply `!approve` to execute once, or `!deny` to cancel.\n\n"
            "You can also click the reaction to approve:\n"
            "✅ = approve\n"
            "❌ = deny"
        )

        result = await self.send(chat_id, text, metadata=metadata)
        if not result.success or not result.message_id:
            return result

        prompt = _MatrixApprovalPrompt(
            session_key=session_key,
            chat_id=chat_id,
            message_id=result.message_id,
            requester_user_id=requester_user_id,
            expires_at=time.monotonic() + max(self._approval_timeout_seconds, 0),
        )

        old_event = self._approval_prompt_by_session.get(session_key)
        if old_event:
            self._approval_prompts_by_event.pop(old_event, None)
        self._approval_prompts_by_event[result.message_id] = prompt
        self._approval_prompt_by_session[session_key] = result.message_id

        reactions = ("\u2705", "\U0001f501", "\u274c") if "always" in choices else ("\u2705", "\u274c")

        await self._seed_prompt_reactions(chat_id, result.message_id, prompt, reactions)

        return result

    async def send_model_picker(
        self,
        chat_id: str,
        providers: list,
        current_model: str,
        current_provider: str,
        session_key: str,
        on_model_selected,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Post a reaction-based model picker for the session.

        Models from every provider are flattened into one ordered choice list,
        capped at the number of available keycap reactions. When no model is
        available the picker degrades to a plain text message instead.

        Args:
            chat_id: Room to post the picker in.
            providers: Provider dicts with ``slug``, ``name``, and ``models``.
            current_model: Currently selected model id.
            current_provider: Currently selected provider slug.
            session_key: Session the selection applies to.
            on_model_selected: Callback fired with the chosen model and provider.
            metadata: Extra metadata; ``requester_user_id`` gates later replies.

        Returns:
            A :class:`SendResult` for the picker message.
        """

        if not self._client:
            return SendResult(success=False, error="Not connected")

        flat_choices: list[tuple[str, str, str, str]] = []

        for provider in providers or []:
            provider_slug = str(provider.get("slug") or "")

            provider_name = str(provider.get("name") or provider_slug)

            models = provider.get("models") or []

            for model_id in models:
                if len(flat_choices) >= len(_MATRIX_MODEL_PICKER_REACTIONS):
                    break

                flat_choices.append(
                    (
                        _MATRIX_MODEL_PICKER_REACTIONS[len(flat_choices)],
                        str(model_id),
                        provider_slug,
                        provider_name,
                    )
                )

            if len(flat_choices) >= len(_MATRIX_MODEL_PICKER_REACTIONS):
                break

        if not flat_choices:
            return await self.send(
                chat_id,
                "No authenticated models are available for this session.",
                metadata=metadata,
            )

        try:
            from encre.pluginapi.system import get_label

            provider_label = get_label(current_provider)

        except Exception:
            provider_label = current_provider

        lines = [
            "—**Model Configuration**",
            f"Current model: `{current_model or 'unknown'}`",
            f"Provider: {provider_label or 'unknown'}",
            "",
            "React to choose a model:",
        ]

        choices: dict[str, tuple[str, str]] = {}

        for emoji, model_id, provider_slug, provider_name in flat_choices:
            choices[emoji] = (model_id, provider_slug)

            lines.append(f"{emoji} `{model_id}` —{provider_name}")

        result = await self.send(chat_id, "\n".join(lines), metadata=metadata)

        if not result.success or not result.message_id:
            return result

        prompt = _MatrixModelPickerPrompt(
            chat_id=chat_id,
            message_id=result.message_id,
            session_key=session_key,
            choices=choices,
            on_model_selected=on_model_selected,
            requester_user_id=str((metadata or {}).get("requester_user_id") or "") or None,
            expires_at=time.monotonic() + max(self._approval_timeout_seconds, 0),
        )

        self._model_picker_prompts_by_event[result.message_id] = prompt

        await self._seed_prompt_reactions(chat_id, result.message_id, prompt, choices)

        return result

    async def send_choice_picker(
        self,
        chat_id: str,
        title: str,
        choices: list,
        session_key: str,
        on_choice_selected,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Post a reaction-based single-level choice picker.

        Generic companion to :meth:`send_model_picker` for pickers such as
        /reasoning and /fast. Each choice dict carries ``value``, ``label``, and
        an optional ``is_current`` flag that appends "current" to the label.
        Choices beyond the available reaction slots are dropped silently.

        Args:
            chat_id: Room to post the picker in.
            title: Picker heading line.
            choices: Choice dicts with ``value``, ``label``, and ``is_current``.
            session_key: Session the selection applies to.
            on_choice_selected: Callback fired with the chosen value.
            metadata: Extra metadata; ``requester_user_id`` gates later replies.

        Returns:
            A :class:`SendResult` for the picker message, or a failure result when
            no choice can be rendered.
        """

        if not self._client:
            return SendResult(success=False, error="Not connected")

        emoji_choices: dict[str, str] = {}

        lines = [title, ""]

        for i, choice in enumerate(choices):
            if i >= len(_MATRIX_CHOICE_PICKER_REACTIONS):
                break

            emoji = _MATRIX_CHOICE_PICKER_REACTIONS[i]

            value = str(choice.get("value") or "")

            label = str(choice.get("label") or value)

            if choice.get("is_current"):
                label = f"{label} —current"

            emoji_choices[emoji] = value

            lines.append(f"{emoji} {label}")

        if not emoji_choices:
            return SendResult(success=False, error="No choices")

        lines.append("")

        lines.append("React to choose.")

        result = await self.send(chat_id, "\n".join(lines), metadata=metadata)

        if not result.success or not result.message_id:
            return result

        prompt = _MatrixChoicePickerPrompt(
            chat_id=chat_id,
            message_id=result.message_id,
            session_key=session_key,
            choices=emoji_choices,
            on_choice_selected=on_choice_selected,
            requester_user_id=str((metadata or {}).get("requester_user_id") or "") or None,
            expires_at=time.monotonic() + max(self._approval_timeout_seconds, 0),
        )

        self._choice_picker_prompts_by_event[result.message_id] = prompt

        await self._seed_prompt_reactions(chat_id, result.message_id, prompt, emoji_choices)

        return result
