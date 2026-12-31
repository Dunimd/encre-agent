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

__doc__ = """
Reaction-based processing feedback for Discord.
"""


import asyncio
import os
from encre.pluginapi.gateway import MessageEvent, ProcessingOutcome
from typing import Any
from ._common import logger


class DiscordReactionMixin:
    """Processing-state reaction helpers."""

    async def _add_reaction(self, message: Any, emoji: str) -> bool:
        """Add an emoji reaction to a Discord message.

        Args:
            message: Discord message to react on.
            emoji: Emoji name or ``name:id`` string.

        Returns:
            bool: True when the reaction was added, False on any error.
        """
        if not message or not hasattr(message, "add_reaction"):
            return False
        try:
            await message.add_reaction(emoji)
            return True
        except Exception as e:
            logger.debug('%s add_reaction failed (%s): %s', self.name, emoji, e)
            return False

    async def _remove_reaction(self, message: Any, emoji: str) -> bool:
        """Remove the bot's own emoji reaction from a Discord message.

        Args:
            message: Discord message to remove the reaction from.
            emoji: Emoji name or ``name:id`` string.

        Returns:
            bool: True when the reaction was removed, False on any error.
        """
        if not message or not hasattr(message, "remove_reaction") or not self._client or not self._client.user:
            return False
        try:
            await message.remove_reaction(emoji, self._client.user)
            return True
        except Exception as e:
            logger.debug('%s remove_reaction failed (%s): %s', self.name, emoji, e)
            return False

    def _reactions_enabled(self) -> bool:
        """Check if message reactions are enabled via config/env.

        Reaction feedback is disabled by setting ``DISCORD_REACTIONS`` to
        ``false`` / ``0`` / ``no``; any other value (including unset) keeps
        it on.

        Returns:
            bool: True when reaction feedback is enabled.
        """
        return os.getenv("DISCORD_REACTIONS", "true").lower() not in {"false", "0", "no"}

    async def on_processing_start(self, event: MessageEvent) -> None:
        """Add an in-progress reaction and record durable handling state.

        Posts the ``👀`` acknowledgement when reactions are enabled, then
        records the message as processing (with the ack flag) in the recovery
        ledger so a crash mid-turn is distinguishable from a completed reply.

        Args:
            event: Message event that started processing.

        Returns:
            None.
        """
        message = event.raw_message
        acked = False
        if self._reactions_enabled() and hasattr(message, "add_reaction"):
            acked = await self._add_reaction(message, "👀")
        await asyncio.to_thread(
            self._record_discord_processing_start,
            event,
            emoji_ack=acked,
        )

    async def on_processing_complete(self, event: MessageEvent, outcome: ProcessingOutcome) -> None:
        """Swap the in-progress reaction for final reaction and durable state.

        Records the terminal outcome in the recovery ledger, then replaces the
        ``👀`` ack with ``✅`` on success or ``❌`` on failure. Reactions are
        skipped entirely when disabled.

        Args:
            event: Message event that finished processing.
            outcome: Terminal outcome of the agent run.

        Returns:
            None.
        """
        await asyncio.to_thread(
            self._record_discord_processing_complete,
            event,
            outcome,
        )
        if not self._reactions_enabled():
            return
        message = event.raw_message
        if hasattr(message, "add_reaction"):
            await self._remove_reaction(message, "👀")
            if outcome == ProcessingOutcome.SUCCESS:
                await self._add_reaction(message, "✅")
            elif outcome == ProcessingOutcome.FAILURE:
                await self._add_reaction(message, "❌")
