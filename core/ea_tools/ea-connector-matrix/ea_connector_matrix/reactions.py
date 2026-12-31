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
Matrix emoji-reaction lifecycle and reaction-driven prompt handling.

"""

import asyncio
import os
import time
from typing import Any, Optional

from mautrix.types import (
    EventType,
    RoomID,
)

from encre.pluginapi.gateway import (
    MessageEvent,
    ProcessingOutcome,
)


from .interactions import _MatrixApprovalPrompt, _MatrixChoicePickerPrompt, _MatrixModelPickerPrompt
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)


class _MatrixReactionMixin:
    """Lifecycle reactions, prompt reaction handling and expiry cleanup."""

    async def _send_reaction(
        self,
        room_id: str,
        event_id: str,
        emoji: str,
    ) -> Optional[str]:
        """Send an emoji reaction to a message in a room.

        Args:
            room_id: Room containing the target message.
            event_id: Event to annotate.
            emoji: Reaction key, for example ``"\U0001f44d"``.

        Returns:
            The reaction event id on success, or ``None`` on failure.
        """

        if not self._client:
            return None

        content = {
            "m.relates_to": {
                "rel_type": "m.annotation",
                "event_id": event_id,
                "key": emoji,
            }
        }

        try:
            resp_event_id = await self._client.send_message_event(
                RoomID(room_id),
                EventType.REACTION,
                content,
            )

            logger.debug("Matrix: sent reaction %s to %s", emoji, event_id)

            return str(resp_event_id)

        except Exception as exc:
            logger.debug("Matrix: reaction send error: %s", exc)

            return None

    async def _redact_reaction(
        self,
        room_id: str,
        reaction_event_id: str,
        reason: str = "",
    ) -> bool:
        """Remove a reaction by redacting its event.

        Args:
            room_id: Room the reaction lives in.
            reaction_event_id: Event id of the reaction to redact.
            reason: Optional redaction reason.

        Returns:
            True when the redaction succeeded.
        """

        return await self.redact_message(room_id, reaction_event_id, reason)

    def _schedule_reaction_redaction(
        self,
        room_id: str,
        reaction_event_id: str,
        reason: str = "",
    ) -> None:
        """Redact a reaction after a short delay so message delivery settles.

        Args:
            room_id: Room the reaction lives in.
            reaction_event_id: Event id of the reaction to redact.
            reason: Optional redaction reason.
        """

        async def _redact_later() -> None:
            """Redact the bot's processing reaction once message delivery settles.

            Lifecycle reactions such as the "eyes" indicator are added the moment
            processing starts. Redacting them synchronously would race the
            homeserver's own event propagation and surface "missing event" errors in
            some clients, so the redaction sleeps for
            ``_reaction_redaction_delay_seconds`` first.

            Cancelled tasks re-raise so the enclosing gather observes the
            cancellation; other failures are logged at debug level because a
            leftover reaction is cosmetic and must never propagate.

            """

            try:
                if self._reaction_redaction_delay_seconds:
                    await asyncio.sleep(self._reaction_redaction_delay_seconds)

                if not await self._redact_reaction(room_id, reaction_event_id, reason):
                    logger.debug("Matrix: failed to redact reaction %s", reaction_event_id)

            except asyncio.CancelledError:
                raise

            except Exception as exc:
                logger.debug(
                    "Matrix: delayed reaction redaction failed for %s: %s",
                    reaction_event_id,
                    exc,
                )

        self._spawn_task(_redact_later(), name="matrix-redact-reaction")

    async def on_processing_start(self, event: MessageEvent) -> None:
        """Add an eyes reaction when the agent starts processing a message.

        A no-op when reactions are disabled via ``MATRIX_REACTIONS``.

        Args:
            event: The inbound message that triggered processing.
        """

        if not self._reactions_enabled:
            return

        msg_id = event.message_id

        room_id = event.source.chat_id

        if msg_id and room_id:
            reaction_event_id = await self._send_reaction(room_id, msg_id, "\U0001f440")

            if reaction_event_id:
                self._pending_reactions[(room_id, msg_id)] = reaction_event_id

    async def on_processing_complete(
        self,
        event: MessageEvent,
        outcome: ProcessingOutcome,
    ) -> None:
        """Replace the eyes reaction with a checkmark (success) or cross (failure).

        A no-op when reactions are disabled or when the outcome is a cancellation.

        Args:
            event: The message whose processing finished.
            outcome: Result of the processing run.
        """

        if not self._reactions_enabled:
            return

        msg_id = event.message_id

        room_id = event.source.chat_id

        if not msg_id or not room_id:
            return

        if outcome == ProcessingOutcome.CANCELLED:
            return

        reaction_key = (room_id, msg_id)

        if reaction_key in self._pending_reactions:
            eyes_event_id = self._pending_reactions.pop(reaction_key)

            self._schedule_reaction_redaction(
                room_id,
                eyes_event_id,
                "processing complete",
            )

        await self._send_reaction(
            room_id,
            msg_id,
            "\u2705" if outcome == ProcessingOutcome.SUCCESS else "\u274c",
        )

    async def _on_reaction(self, event: Any) -> None:
        """Handle an inbound reaction event and route it to the matching prompt.

        Reactions are filtered for self-senders and duplicates, then matched
        against pending approval, model picker, and choice picker prompts in that
        order.

        Args:
            event: Matrix reaction event delivered by the sync loop.
        """

        sender = str(getattr(event, "sender", ""))

        if self._is_self_sender(sender):
            return

        event_id = str(getattr(event, "event_id", ""))

        if self._is_duplicate_event(event_id):
            return

        room_id = str(getattr(event, "room_id", ""))

        content = getattr(event, "content", None)

        if content:
            relates_to = content.get("m.relates_to", {}) if isinstance(content, dict) else getattr(content, "relates_to", {})

            reacts_to = ""

            key = ""

            if isinstance(relates_to, dict):
                reacts_to = relates_to.get("event_id", "")

                key = relates_to.get("key", "")

            elif hasattr(relates_to, "event_id"):
                reacts_to = str(getattr(relates_to, "event_id", ""))

                key = str(getattr(relates_to, "key", ""))

            logger.info(
                "Matrix: reaction %s from %s on %s in %s",
                key,
                sender,
                reacts_to,
                room_id,
            )

            # Check whether this reaction answers an open approval prompt.

            prompt = self._approval_prompts_by_event.get(reacts_to)

            if prompt and not prompt.resolved:
                if room_id != prompt.chat_id:
                    return

                if self._matrix_prompt_expired(prompt):
                    await self._expire_matrix_approval_prompt(room_id, reacts_to, prompt)

                    return

                if not await self._validate_matrix_prompt_reactor(room_id, reacts_to, sender, prompt, "approval"):
                    return

                choice = self._approval_reaction_map.get(key)

                if not choice:
                    await self._send_invalid_reaction_feedback(
                        room_id,
                        reacts_to,
                        "That reaction is not valid for this approval prompt.",
                    )

                    return

                try:
                    count = self.resolve_exec_approval(prompt.session_key, choice)

                    if count:
                        prompt.resolved = True

                        self._approval_prompts_by_event.pop(reacts_to, None)

                        self._approval_prompt_by_session.pop(prompt.session_key, None)

                        logger.info(
                            "Matrix reaction resolved %d approval(s) for session %s (choice=%s, user=%s)",
                            count,
                            prompt.session_key,
                            choice,
                            sender,
                        )

                        # Remove the bot's own seed reactions, leaving only the user's.

                        self._schedule_prompt_reaction_redactions(room_id, prompt, "approval resolved")

                except Exception as exc:
                    logger.error("Failed to resolve gateway approval from Matrix reaction: %s", exc)

                return

            model_prompt = self._model_picker_prompts_by_event.get(reacts_to)

            if model_prompt and not model_prompt.resolved:
                if room_id != model_prompt.chat_id:
                    return

                if self._matrix_prompt_expired(model_prompt):
                    await self._expire_matrix_model_picker_prompt(room_id, reacts_to, model_prompt)

                    return

                if not await self._validate_matrix_prompt_reactor(room_id, reacts_to, sender, model_prompt, "model picker"):
                    return

                selection = model_prompt.choices.get(key)

                if not selection:
                    await self._send_invalid_reaction_feedback(
                        room_id,
                        reacts_to,
                        "That reaction is not one of the available model choices.",
                    )

                    return

                model_prompt.resolved = True

                self._model_picker_prompts_by_event.pop(reacts_to, None)

                model_id, provider_slug = selection

                try:
                    confirmation = await model_prompt.on_model_selected(room_id, model_id, provider_slug)

                    self._schedule_prompt_reaction_redactions(room_id, model_prompt, "model picker resolved")

                    if confirmation:
                        await self.send(room_id, confirmation, reply_to=reacts_to)

                except Exception as exc:
                    logger.error("Failed to switch model from Matrix reaction: %s", exc)

                    await self.send(
                        room_id,
                        f"Failed to switch model: {exc}",
                        reply_to=reacts_to,
                    )

                return

            choice_prompt = self._choice_picker_prompts_by_event.get(reacts_to)

            if choice_prompt and not choice_prompt.resolved:
                if room_id != choice_prompt.chat_id:
                    return

                if self._matrix_prompt_expired(choice_prompt):
                    await self._expire_matrix_choice_picker_prompt(room_id, reacts_to, choice_prompt)

                    return

                if not await self._validate_matrix_prompt_reactor(room_id, reacts_to, sender, choice_prompt, "choice picker"):
                    return

                value = choice_prompt.choices.get(key)

                if value is None:
                    await self._send_invalid_reaction_feedback(
                        room_id,
                        reacts_to,
                        "That reaction is not one of the available choices.",
                    )

                    return

                choice_prompt.resolved = True

                self._choice_picker_prompts_by_event.pop(reacts_to, None)

                try:
                    confirmation = await choice_prompt.on_choice_selected(room_id, value)

                    self._schedule_prompt_reaction_redactions(room_id, choice_prompt, "choice picker resolved")

                    if confirmation:
                        await self.send(room_id, confirmation, reply_to=reacts_to)

                except Exception as exc:
                    logger.error("Failed to apply choice from Matrix reaction: %s", exc)

                    await self.send(
                        room_id,
                        f"Failed to apply selection: {exc}",
                        reply_to=reacts_to,
                    )

                return

    def _matrix_prompt_expired(self, prompt: Any) -> bool:
        """Report whether a reaction prompt has passed its deadline.

        Both prompt dataclasses store ``expires_at`` as a monotonic timestamp, so
        this is safe against wall-clock jumps (NTP steps, laptop suspend) that would
        otherwise make a prompt expire instantly or never expire at all.

        Args:
            prompt: A prompt object; the ``expires_at`` attribute is read via
                ``getattr`` so this works for the approval, model-picker, and
                choice-picker dataclasses alike.

        Returns:
            ``True`` when the deadline is set and already in the past.

        """

        expires_at = getattr(prompt, "expires_at", None)

        return expires_at is not None and time.monotonic() > float(expires_at)

    async def _validate_matrix_prompt_reactor(
        self,
        room_id: str,
        target_event_id: str,
        sender: str,
        prompt: Any,
        prompt_label: str,
    ) -> bool:
        """Decide whether a reaction may drive a pending approval or picker prompt.

        Reaction controls grant real authority -- approving a dangerous command, or
        selecting the model the next turn runs on -- so two gates apply.  First the
        reactor must be an authorized Matrix user unless
        ``GATEWAY_ALLOW_ALL_USERS`` is set.  Second, when requester metadata is
        recorded and ``MATRIX_APPROVAL_REQUIRE_SENDER`` is enabled, only the user
        who triggered the prompt may answer it; this stops a bystander in a shared
        room from approving work they did not request.

        A rejected reaction is not silent: a short explanation is threaded onto the
        prompt message so the reactor learns why nothing happened.

        Args:
            room_id: Room containing the prompt.
            target_event_id: Event id the reaction was attached to.
            sender: Matrix user id of the reactor.
            prompt: The prompt object being answered.
            prompt_label: Human-readable prompt kind for log lines.

        Returns:
            ``True`` when the reaction is authorized to take effect.

        """

        allow_all = os.getenv("GATEWAY_ALLOW_ALL_USERS", "").lower() in {
            "true",
            "1",
            "yes",
        }

        if not allow_all and not (self._allowed_user_ids and sender in self._allowed_user_ids):
            logger.info(
                "Matrix: ignoring %s reaction from unauthorized user %s on %s",
                prompt_label,
                sender,
                target_event_id,
            )

            await self._send_invalid_reaction_feedback(
                room_id,
                target_event_id,
                "Only an authorized Matrix user can use these controls.",
            )

            return False

        requester = getattr(prompt, "requester_user_id", None)

        approval_require_sender = getattr(self, "_approval_require_sender", True)

        if approval_require_sender and requester and sender != requester:
            logger.info(
                "Matrix: ignoring %s reaction from %s; requester is %s",
                prompt_label,
                sender,
                requester,
            )

            await self._send_invalid_reaction_feedback(
                room_id,
                target_event_id,
                "Only the user who requested this action can use these controls.",
            )

            return False

        return True

    async def _send_invalid_reaction_feedback(
        self,
        room_id: str,
        target_event_id: str,
        text: str,
    ) -> None:
        """Reply to an invalid reaction explaining why it had no effect.

        Reactions are silent by design, so an unauthorized or expired control would
        otherwise vanish with no explanation.  This posts *text* threaded onto the
        prompt message; if that send itself fails the error is only logged at debug
        level, because notification is a best-effort courtesy and must never
        propagate out of the reaction handler.

        Args:
            room_id: Room to post into.
            target_event_id: Event to thread the reply under.
            text: Message to send.

        """

        try:
            await self.send(room_id, text, reply_to=target_event_id)

        except Exception as exc:
            logger.debug("Matrix: failed to send invalid reaction feedback: %s", exc)

    async def _expire_matrix_approval_prompt(
        self,
        room_id: str,
        target_event_id: str,
        prompt: "_MatrixApprovalPrompt",
    ) -> None:
        """Close an approval prompt that reached its deadline.

        Marks the prompt resolved, removes it from both the per-event and
        per-session lookup indexes, redacts the bot's own control reactions so the
        stale emoji stop accepting clicks, and posts an expiry notice onto the
        prompt message.  Dropping from both indexes matters: the event index is
        what reaction handlers look up, while the session index is what stops a
        second approval prompt from being raised for the same session.

        Args:
            room_id: Room the prompt message lives in.
            target_event_id: Event id the reactions are attached to.
            prompt: The prompt being closed.

        """

        prompt.resolved = True

        self._approval_prompts_by_event.pop(target_event_id, None)

        self._approval_prompt_by_session.pop(prompt.session_key, None)

        self._schedule_prompt_reaction_redactions(room_id, prompt, "approval expired")

        await self._send_invalid_reaction_feedback(
            room_id,
            target_event_id,
            "This approval prompt has expired. Run the command again if you still want to approve it.",
        )

    async def _expire_matrix_model_picker_prompt(
        self,
        room_id: str,
        target_event_id: str,
        prompt: "_MatrixModelPickerPrompt",
    ) -> None:
        """Close a model-picker prompt that reached its deadline.

        Structurally the same teardown as
        :meth:`_expire_matrix_approval_prompt`, but the model picker is keyed only
        by event id: it has no per-session index, because a pending ``/model``
        picker never blocks the next turn the way an approval gate does.

        Args:
            room_id: Room the prompt message lives in.
            target_event_id: Event id the reactions are attached to.
            prompt: The prompt being closed.

        """

        prompt.resolved = True

        self._model_picker_prompts_by_event.pop(target_event_id, None)

        self._schedule_prompt_reaction_redactions(room_id, prompt, "model picker expired")

        await self._send_invalid_reaction_feedback(
            room_id,
            target_event_id,
            "This model picker has expired. Run `/model` again to choose a model.",
        )

    async def _expire_matrix_choice_picker_prompt(
        self,
        room_id: str,
        target_event_id: str,
        prompt: "_MatrixChoicePickerPrompt",
    ) -> None:
        """Close a choice-picker prompt that reached its deadline."""

        prompt.resolved = True

        self._choice_picker_prompts_by_event.pop(target_event_id, None)

        self._schedule_prompt_reaction_redactions(room_id, prompt, "choice picker expired")

        await self._send_invalid_reaction_feedback(
            room_id,
            target_event_id,
            "This choice picker has expired. Run the command again to choose an option.",
        )

    def _schedule_prompt_reaction_redactions(
        self,
        room_id: str,
        prompt: Any,
        reason: str,
    ) -> None:
        """Redact every seeded prompt reaction through the delayed redaction path."""

        for emoji, evt_id in prompt.bot_reaction_events.items():
            self._schedule_reaction_redaction(room_id, evt_id, reason)

            logger.debug("Matrix: scheduled prompt reaction redaction %s (%s)", emoji, evt_id)
