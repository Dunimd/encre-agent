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
Interactive prompts and component-based approvals for Discord.
"""


import discord
from encre.pluginapi.gateway import SendResult
from encre_agent.gateway.platforms.connector_common import fit_text_budget, markdown_code_block, truncate_text_preview
from typing import Any, Dict, Optional
from ._common import _env_bool, _metadata_marks_nonconversational, logger
from ._views import (
    ChoicePickerView,
    ClarifyChoiceView,
    ExecApprovalView,
    ModelPickerView,
    SlashConfirmView,
    UpdatePromptView,
    _resolve_exec_approval_admin_gate,
)


class DiscordInteractionMixin:
    """Interactive approval and picker prompt helpers."""

    async def _resolve_interaction_channel(self, interaction: discord.Interaction) -> Optional[Any]:
        """Return the interaction channel, fetching it if the payload is partial."""
        channel = getattr(interaction, "channel", None)
        if channel is not None:
            return channel
        if not self._client:
            return None
        channel_id = getattr(interaction, "channel_id", None)
        if channel_id is None:
            return None
        channel = self._client.get_channel(int(channel_id))
        if channel is not None:
            return channel
        try:
            return await self._client.fetch_channel(int(channel_id))
        except Exception:
            return None

    def _self_contained_prompt_content(self, header: str, body: str, *, code_block: bool = False, tail: str = "") -> str:
        """Build plain message content that mirrors an embed's payload.

        Discord embeds can be invisible or visually separated from the
        component row on some clients (notably web/mobile), so interactive
        prompts must carry their payload in plain ``content`` next to the
        buttons. The embed stays as progressive enhancement.
        """
        body = str(body or "")
        if code_block:
            prefix = f"{header}\n```bash\n"
            suffix = f"\n```{tail}"
        else:
            prefix = f"{header}\n\n"
            suffix = tail
        truncated_suffix = "\n... [truncated]"
        budget = max(0, self.MAX_MESSAGE_LENGTH - len(prefix) - len(suffix))
        if len(body) > budget:
            body = body[: max(0, budget - len(truncated_suffix))] + truncated_suffix
        return f"{prefix}{body}{suffix}"

    def _approval_mention_content(self) -> Optional[str]:
        """Return user mentions for approval prompts when explicitly enabled.

        Gated on ``discord.approval_mentions`` in config.yaml (bridged to the
        ``DISCORD_APPROVAL_MENTIONS`` env var). Only numeric allowlist entries
        can be mentioned; default off avoids surprise pings.
        """
        if not _env_bool("DISCORD_APPROVAL_MENTIONS", False):
            return None
        user_ids = sorted(uid for uid in self._allowed_user_ids if str(uid).isdigit())
        if not user_ids:
            return None
        return " ".join(f"<@{uid}>" for uid in user_ids)

    def _exec_approval_connection_error(self) -> Optional[str]:
        return None if self._client else "Not connected"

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
        """Send a button-based exec approval prompt for a dangerous command."""
        del choices
        connection_error = self._exec_approval_connection_error()
        if connection_error:
            return SendResult(success=False, error=connection_error)
        target_id = chat_id
        if metadata and metadata.get("thread_id"):
            target_id = metadata["thread_id"]

        channel = self._client.get_channel(int(target_id))
        if not channel:
            channel = await self._client.fetch_channel(int(target_id))

        # Keep the approval request self-contained in plain message content.
        reason_budget = 300
        reason_display = fit_text_budget(str(description or "dangerous command"), reason_budget, "... [truncated]", reserve=15)

        prompt_prefix = "⚠️ **Command Approval Required**\n\nDo you want Encre to run this command?\n\n**Requested command:**\n```bash\n"
        if smart_denied:
            prompt_prefix += "**Smart DENY:** owner override applies to this one operation only.\n\n"
        mention_content = self._approval_mention_content()
        if mention_content:
            prompt_prefix = f"{mention_content}\n{prompt_prefix}"
        prompt_tail = f"\n```\n**Reason:** {reason_display}"
        truncated_suffix = "\n... [truncated]"
        command_budget = max(0, self.MAX_MESSAGE_LENGTH - len(prompt_prefix) - len(prompt_tail))
        content_cmd_display = fit_text_budget(str(command or ""), command_budget, truncated_suffix)
        content = f"{prompt_prefix}{content_cmd_display}{prompt_tail}"

        max_embed_desc = 4088
        embed_cmd_display = truncate_text_preview(str(command or ""), max_embed_desc - 3, threshold=max_embed_desc)
        embed = discord.Embed(
            title="⚠️ Command Approval Required",
            description=markdown_code_block(embed_cmd_display),
            color=discord.Color.orange(),
        )
        embed.add_field(name="Reason", value=reason_display, inline=False)

        require_admin, admin_user_ids = _resolve_exec_approval_admin_gate(getattr(self.config, "extra", None))
        view = ExecApprovalView(
            session_key=session_key,
            allowed_user_ids=self._allowed_user_ids,
            allowed_role_ids=self._allowed_role_ids,
            require_admin=require_admin,
            admin_user_ids=admin_user_ids,
            allow_permanent=allow_permanent,
            smart_denied=smart_denied,
        )

        send_kwargs: Dict[str, Any] = {"content": content, "embed": embed, "view": view}
        if mention_content:
            allowed_mentions_cls = getattr(discord, "AllowedMentions", None)
            if allowed_mentions_cls is not None:
                send_kwargs["allowed_mentions"] = allowed_mentions_cls(
                    users=True,
                    roles=False,
                    everyone=False,
                    replied_user=False,
                )
        msg = await channel.send(**send_kwargs)
        view._message = msg
        return SendResult(success=True, message_id=str(msg.id))

    async def send_slash_confirm(
        self,
        chat_id: str,
        title: str,
        message: str,
        session_key: str,
        confirm_id: str,
        metadata: Optional[dict] = None,
    ) -> SendResult:
        """Send a three-button slash-command confirmation prompt."""
        if not self._client:
            return SendResult(success=False, error="Not connected")

        try:
            target_id = chat_id
            if metadata and metadata.get("thread_id"):
                target_id = metadata["thread_id"]

            channel = self._client.get_channel(int(target_id))
            if not channel:
                channel = await self._client.fetch_channel(int(target_id))

            # Embed description limit is 4096; message usually fits easily.
            max_desc = 4088
            body = message if len(message) <= max_desc else message[: max_desc - 3] + "..."
            embed = discord.Embed(
                title=title or "Confirm",
                description=body,
                color=discord.Color.orange(),
            )
            # Mirror the payload in plain content — embeds are invisible on
            # some clients (see send_exec_approval).
            content = self._self_contained_prompt_content(f"**{title or 'Confirm'}**", message)

            view = SlashConfirmView(
                session_key=session_key,
                confirm_id=confirm_id,
                allowed_user_ids=self._allowed_user_ids,
                allowed_role_ids=self._allowed_role_ids,
            )

            msg = await channel.send(content=content, embed=embed, view=view)
            view._message = msg  # store for on_timeout expiration editing
            return SendResult(success=True, message_id=str(msg.id))
        except Exception as e:
            return SendResult(success=False, error=str(e))

    async def send_clarify(
        self,
        chat_id: str,
        question: str,
        choices: Optional[list],
        clarify_id: str,
        session_key: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Render a clarify prompt with one Discord button per choice.

        Multi-choice mode (``choices`` non-empty): renders a button per option
        plus a final "✏️ Other (type answer)" button. Picking "Other" flips
        the clarify entry into text-capture mode so the next user message in
        the session becomes the response. Numeric clicks resolve immediately
        via ``resolve_gateway_clarify(clarify_id, choice_text)``.

        Open-ended mode (``choices`` empty/None): renders the question as
        plain embed text — no buttons. The gateway's text-intercept captures
        the next message in this session and resolves the clarify.

        Choice normalisation: ``choices`` may contain bare strings OR dicts
        (LLMs sometimes emit ``[{"description": "..."}]`` instead of bare
        strings, which would otherwise render as raw Python repr on the
        button label). Dict choices are unwrapped against the canonical
        LLM tool-call keys ``label``, ``description``, ``text``, ``title``
        in that order. Dicts with none of those keys are dropped.
        """
        if not self._client:
            return SendResult(success=False, error="Not connected")

        try:
            target_id = chat_id
            if metadata and metadata.get("thread_id"):
                target_id = metadata["thread_id"]

            channel = self._client.get_channel(int(target_id))
            if not channel:
                channel = await self._client.fetch_channel(int(target_id))

            # Discord embed description limit is 4096; trim conservatively.
            max_desc = 4088
            body = str(question or "").strip()
            if len(body) > max_desc:
                body = body[: max_desc - 3] + "..."

            embed = discord.Embed(
                title="❓ Encre needs your input",
                description=body,
                color=discord.Color.orange(),
            )

            # Normalise choices: LLMs sometimes emit `[{"description": "..."}]`
            # instead of bare strings, which would render as raw Python repr on
            # the button label. Unwrap the common shapes, then stringify.
            def _flatten_choice(c):
                """Reduce one raw choice value to a short button label string."""
                if c is None:
                    return ""
                if isinstance(c, str):
                    return c.strip()
                if isinstance(c, dict):
                    # Prefer the canonical LLM tool-call user-facing keys
                    # in the order the LLM is most likely to emit them.
                    # 'name' and 'value' are deliberately NOT here: they're
                    # Discord-component-shaped fields that could appear in
                    # dicts that aren't meant to be choices (e.g., a
                    # developer-error wiring that passes a Button-shaped
                    # object). Picking them would leak raw enum values
                    # or 4-char model identifiers onto user-facing buttons.
                    # If a dict has none of the canonical keys, drop it
                    # rather than picking some random field — a garbage
                    # button label is worse than no button at all.
                    for key in ("label", "description", "text", "title"):
                        v = c.get(key)
                        if isinstance(v, str) and v.strip():
                            return v.strip()
                    return ""
                if isinstance(c, (list, tuple)):
                    return " ".join(_flatten_choice(x) for x in c).strip()
                return str(c).strip()

            clean_choices = [s for s in (_flatten_choice(c) for c in (choices or [])) if s]
            # Discord allows up to 5 buttons per row, 5 rows per view = 25.
            # We reserve one slot for the "Other" button, so cap at 24 choices.
            clean_choices = clean_choices[:24]

            if clean_choices:
                embed.add_field(
                    name="Choices",
                    value="Pick one below, or click ✏️ Other to type a custom answer.",
                    inline=False,
                )
                view = ClarifyChoiceView(
                    choices=clean_choices,
                    clarify_id=clarify_id,
                    allowed_user_ids=self._allowed_user_ids,
                    allowed_role_ids=self._allowed_role_ids,
                )
            else:
                embed.add_field(
                    name="Reply",
                    value="Reply in this channel with your answer.",
                    inline=False,
                )
                view = None

            # Mirror the question in plain content — embeds are invisible on
            # some clients (see send_exec_approval).
            clarify_tail = (
                "\n\nPick one below, or click ✏️ Other to type a custom answer."
                if clean_choices
                else "\n\nReply in this channel with your answer."
            )
            content = self._self_contained_prompt_content(
                "❓ **Encre needs your input**",
                str(question or "").strip(),
                tail=clarify_tail,
            )
            msg = await channel.send(content=content, embed=embed, view=view) if view else await channel.send(content=content, embed=embed)
            if view:
                view._message = msg  # store for on_timeout expiration editing
            return SendResult(success=True, message_id=str(msg.id))
        except Exception as e:
            logger.warning('%s send_clarify failed: %s', self.name, e)
            return SendResult(success=False, error=str(e))

    async def send_update_prompt(
        self,
        chat_id: str,
        prompt: str,
        default: str = "",
        session_key: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an interactive button-based update prompt (Yes / No).

        Used by the gateway ``/update`` watcher when ``encre update --gateway``
        needs user input (stash restore, config migration).
        """
        if not self._client:
            return SendResult(success=False, error="Not connected")
        try:
            target_id = metadata.get("thread_id") if metadata and metadata.get("thread_id") else chat_id
            channel = self._client.get_channel(int(target_id))
            if not channel:
                channel = await self._client.fetch_channel(int(target_id))

            default_hint = f" (default: {default})" if default else ""
            embed = discord.Embed(
                title="⚕ Update Needs Your Input",
                description=f"{prompt}{default_hint}",
                color=discord.Color.gold(),
            )
            view = UpdatePromptView(
                session_key=session_key,
                allowed_user_ids=self._allowed_user_ids,
                allowed_role_ids=self._allowed_role_ids,
            )
            # Mirror the prompt in plain content — embeds are invisible on
            # some clients (see send_exec_approval).
            content = self._self_contained_prompt_content("⚕ **Update Needs Your Input**", f"{prompt}{default_hint}")
            msg = await channel.send(content=content, embed=embed, view=view)
            view._message = msg  # store for on_timeout expiration editing
            if _metadata_marks_nonconversational(metadata):
                self._nonconversational_messages.mark_many([str(msg.id)])
            return SendResult(success=True, message_id=str(msg.id))
        except Exception as e:
            return SendResult(success=False, error=str(e))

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
        """Send an interactive select-menu model picker.

        Two-step drill-down: provider dropdown → model dropdown.
        Uses Discord embeds + Select menus via ``ModelPickerView``.
        """
        if not self._client:
            return SendResult(success=False, error="Not connected")

        try:
            # Resolve target channel (use thread_id if present)
            target_id = chat_id
            if metadata and metadata.get("thread_id"):
                target_id = metadata["thread_id"]

            channel = self._client.get_channel(int(target_id))
            if not channel:
                channel = await self._client.fetch_channel(int(target_id))

            try:
                get_label = lambda x: x
                provider_label = get_label(current_provider)
            except Exception:
                provider_label = current_provider

            embed = discord.Embed(
                title="⚙ Model Configuration",
                description=(f"Current model: `{current_model or 'unknown'}`\nProvider: {provider_label}\n\nSelect a provider:"),
                color=discord.Color.blue(),
            )

            view = ModelPickerView(
                providers=providers,
                current_model=current_model,
                current_provider=current_provider,
                session_key=session_key,
                on_model_selected=on_model_selected,
                allowed_user_ids=self._allowed_user_ids,
                allowed_role_ids=self._allowed_role_ids,
            )

            msg = await channel.send(embed=embed, view=view)
            view._message = msg  # store for on_timeout expiration editing
            return SendResult(success=True, message_id=str(msg.id))

        except Exception as e:
            logger.warning('%s send_model_picker failed: %s', self.name, e)
            return SendResult(success=False, error=str(e))

    async def send_choice_picker(
        self,
        chat_id: str,
        title: str,
        choices: list,
        session_key: str,
        on_choice_selected,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a flat select-menu choice picker (one selection → one value).

        Generic single-level companion to ``send_model_picker`` used by
        `/reasoning`, `/fast`, and any future finite-choice command. Each
        choice dict: ``{"value": str, "label": str, "is_current": bool}``.
        """
        if not self._client:
            return SendResult(success=False, error="Not connected")

        try:
            target_id = chat_id
            if metadata and metadata.get("thread_id"):
                target_id = metadata["thread_id"]

            channel = self._client.get_channel(int(target_id))
            if not channel:
                channel = await self._client.fetch_channel(int(target_id))

            embed = discord.Embed(
                title="⚙ " + (title.splitlines()[0] if title else "Choose an option"),
                description="\n".join(title.splitlines()[1:]) or None,
                color=discord.Color.blue(),
            )

            view = ChoicePickerView(
                choices=choices,
                on_choice_selected=on_choice_selected,
                allowed_user_ids=self._allowed_user_ids,
                allowed_role_ids=self._allowed_role_ids,
            )

            msg = await channel.send(embed=embed, view=view)
            view._message = msg  # store for on_timeout expiration editing
            return SendResult(success=True, message_id=str(msg.id))

        except Exception as e:
            logger.warning('%s send_choice_picker failed: %s', self.name, e)
            return SendResult(success=False, error=str(e))
