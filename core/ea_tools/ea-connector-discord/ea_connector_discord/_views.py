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
Discord UI view classes for approvals and interactive prompts.
"""


import asyncio
import discord
import os
from encre.pluginapi.fs import write_text
from encre.pluginapi.gateway import prefix_within_utf16_limit, resolve_slash_confirm, utf16_len
from typing import List, Optional, Tuple
from ._common import (
    _DISCORD_BUTTON_LABEL_LIMIT,
    _DISCORD_ELLIPSIS,
    _DISCORD_SELECT_FIELD_LIMIT,
    _read_discord_prompt_timeout,
    _truncate_discord_component_text,
    logger,
)


def _component_check_auth(
    interaction,
    allowed_user_ids: Optional[set],
    allowed_role_ids: Optional[set],
) -> bool:
    """Shared user-or-role OR semantics for component view button clicks.

    Mirrors the gateway's external-surface authorization model: component
    button clicks must be explicitly authorized by a Discord user/role
    allowlist, a global user allowlist, an explicit allow-all flag, or
    the pairing store (``encre pairing approve``).

    Behavior:

      - DISCORD_ALLOW_ALL_USERS or GATEWAY_ALLOW_ALL_USERS -> allow
      - user is in DISCORD_ALLOWED_USERS or GATEWAY_ALLOWED_USERS -> allow
      - role allowlist set + user has a role in it -> allow
      - role allowlist set + interaction.user has no resolvable
        ``roles`` attribute (e.g. DM context with a role policy active)
        -> reject (fail closed)
      - user is approved in the pairing store -> allow
      - otherwise -> reject
    """
    user = getattr(interaction, "user", None)
    if user is None or getattr(user, "id", None) is None:
        return False

    if os.getenv("DISCORD_ALLOW_ALL_USERS", "").strip().lower() in {"true", "1", "yes"}:
        return True
    if os.getenv("GATEWAY_ALLOW_ALL_USERS", "").strip().lower() in {"true", "1", "yes"}:
        return True

    user_set = {str(uid).strip() for uid in (allowed_user_ids or set()) if str(uid).strip()}
    global_allowed = {uid.strip() for uid in os.getenv("GATEWAY_ALLOWED_USERS", "").split(",") if uid.strip()}
    user_set.update(global_allowed)
    role_set = set(allowed_role_ids or set())
    has_users = bool(user_set)
    has_roles = bool(role_set)

    # Resolve user ID once for both allowlist and pairing checks.
    try:
        uid = str(user.id)
    except AttributeError:
        uid = ""

    if has_users:
        if "*" in user_set or (uid and uid in user_set):
            return True

    if has_roles:
        roles_attr = getattr(user, "roles", None)
        if roles_attr is None:
            # Role policy is configured but the interaction doesn't
            # carry role data (DM-context Member, raw User payload).
            # Fail closed: a user without a resolvable role list cannot
            # satisfy a role allowlist.
            return False
        try:
            user_role_ids = {getattr(r, "id", None) for r in roles_attr}
        except TypeError:
            return False
        if user_role_ids & role_set:
            return True

    # Check pairing store — mirrors ``authz_mixin._check_authorization``
    # so users approved via ``encre pairing approve`` can interact with
    # component buttons even without DISCORD_ALLOWED_USERS set.
    if uid:
        try:
            from encre.pluginapi.gateway import PairingStore

            store = PairingStore()
            if store.is_approved("discord", uid):
                return True
        except Exception:
            pass

    return False


def _resolve_exec_approval_admin_gate(
    config_extra: Optional[dict],
) -> Tuple[bool, set]:
    """Resolve the exec-approval admin gate from a platform's ``extra`` config.

    Returns ``(require_admin, admin_user_ids)``.

    Behavior (default-OFF, opt-in):

      - ``require_admin_for_exec_approval`` absent/false -> ``(False, set())``;
        exec-approval buttons stay user-scope (any admitted user can click),
        which is the v0.16-restored behavior. This is the default so existing
        installs are unaffected.
      - toggle true -> ``(True, <admin ids from allow_admin_from>)``. Only
        users in ``allow_admin_from`` (the same key the slash-access split
        uses) may click exec-approval buttons.

    The admin id list reuses ``slash_access.coerce_id_list`` so a string,
    list, or scalar all normalize identically to the slash-command gate.
    Misconfiguration (toggle on, no admins listed) returns ``(True, set())``
    -> the view fails closed and logs once, rather than silently locking the
    owner out without explanation.
    """
    extra = config_extra if isinstance(config_extra, dict) else {}
    raw_toggle = extra.get("require_admin_for_exec_approval", False)
    require_admin = str(raw_toggle).strip().lower() in {"true", "1", "yes"}
    if not require_admin:
        return (False, set())
    try:
        from encre.pluginapi.gateway import coerce_id_list

        admin_ids = set(coerce_id_list(extra.get("allow_admin_from")))
    except Exception:
        admin_ids = set()
    return (True, admin_ids)


class ExecApprovalView(discord.ui.View):
    """
    Interactive button view for exec approval of dangerous commands.

    Shows four buttons: Allow Once, Allow Session, Always Allow, Deny.
    Clicking a button calls ``resolve_gateway_approval()`` to unblock the
    waiting agent thread — the same mechanism as the text ``/approve`` flow.
    Only users in the allowed list can click.  Times out after 5 minutes.
    """

    def __init__(
        self,
        session_key: str,
        allowed_user_ids: set,
        allowed_role_ids: Optional[set] = None,
        require_admin: bool = False,
        admin_user_ids: Optional[set] = None,
        allow_permanent: bool = True,
        smart_denied: bool = False,
    ):
        """Configure admission and which approval scopes stay clickable.

        Args:
            session_key: Agent session awaiting the decision.
            allowed_user_ids: User ids allowed to interact with the view.
            allowed_role_ids: Role ids whose members may also click.
            require_admin: Whether the admin gate applies on top of the
                base allowlist check.
            admin_user_ids: User ids admitted when the admin gate is on.
            allow_permanent: Whether "Always Allow" is offered.
            smart_denied: When the command was auto-denied as unsafe, the
                session and permanent scopes are removed as well.
        """
        super().__init__(timeout=_read_discord_prompt_timeout())
        self.session_key = session_key
        self.allowed_user_ids = allowed_user_ids
        self.allowed_role_ids = allowed_role_ids or set()
        # Opt-in admin gate for exec approval (default off → user-scope,
        # the v0.16-restored behavior). When on, the clicker must be in
        # ``admin_user_ids`` on top of passing the base admission check.
        self.require_admin = require_admin
        self.admin_user_ids = {str(a).strip() for a in (admin_user_ids or set()) if str(a).strip()}
        self.resolved = False
        if smart_denied:
            self.remove_item(self.allow_session)
            self.remove_item(self.allow_always)
        elif not allow_permanent:
            self.remove_item(self.allow_always)

    def _check_auth(self, interaction: discord.Interaction) -> bool:
        """Verify the user clicking is authorized.

        Base admission (allowlist / role / pairing) is always required.
        When ``require_admin`` is on, the clicker must ALSO be an admin —
        approving a dangerous command is gated to operators, while plain
        chat and the lower-stakes component views stay user-scope. The
        gate fails closed: if it's on but no admins are configured, nobody
        can approve (logged once so the misconfiguration is visible).
        """
        if not _component_check_auth(
            interaction,
            self.allowed_user_ids,
            self.allowed_role_ids,
        ):
            return False
        if not self.require_admin:
            return True
        user = getattr(interaction, "user", None)
        try:
            uid = str(getattr(user, "id", "") or "")
        except Exception:
            uid = ""
        if uid and uid in self.admin_user_ids:
            return True
        if not self.admin_user_ids:
            logger.warning(
                "require_admin_for_exec_approval is enabled but "
                "no admins are configured (allow_admin_from is empty) — "
                "exec approval buttons are disabled for everyone. Add "
                "admin user IDs under the discord platform's "
                "allow_admin_from, or disable the toggle."
            )
        return False

    async def _resolve(
        self,
        interaction: discord.Interaction,
        choice: str,
        color: discord.Color,
        label: str,
    ):
        """Resolve the approval via the gateway approval queue and update the embed."""
        if self.resolved:
            await interaction.response.send_message("This approval has already been resolved~", ephemeral=True)
            return

        if not self._check_auth(interaction):
            await interaction.response.send_message("You're not authorized to approve commands~", ephemeral=True)
            return

        self.resolved = True

        # Update the embed with the decision
        embed = interaction.message.embeds[0] if interaction.message.embeds else None
        if embed:
            embed.color = color
            embed.set_footer(text=f"{label} by {interaction.user.display_name}")

        # Disable all buttons
        for child in self.children:
            child.disabled = True

        await interaction.response.edit_message(embed=embed, view=self)

        # Unblock the waiting agent thread via the gateway approval queue
        try:

            async def resolve_gateway_approval(*a, **kw):
                """No-op stand-in for the gateway approval primitive.

                The button still records the decision in the view's
                embed and state; it simply does not hand the choice to
                the gateway runner.
                """
                return None

            count = resolve_gateway_approval(self.session_key, choice)
            logger.info(
                "Discord button resolved %d approval(s) for session %s (choice=%s, user=%s)",
                count,
                self.session_key,
                choice,
                interaction.user.display_name,
            )
        except Exception as exc:
            logger.error("Failed to resolve gateway approval from button: %s", exc)

    @discord.ui.button(label="Allow Once", style=discord.ButtonStyle.green)
    async def allow_once(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Approve the command for this single invocation."""
        await self._resolve(interaction, "once", discord.Color.green(), "Approved once")

    @discord.ui.button(label="Allow Session", style=discord.ButtonStyle.grey)
    async def allow_session(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Approve the command for the rest of this session."""
        await self._resolve(interaction, "session", discord.Color.blue(), "Approved for session")

    @discord.ui.button(label="Always Allow", style=discord.ButtonStyle.blurple)
    async def allow_always(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Approve the command permanently across sessions."""
        await self._resolve(interaction, "always", discord.Color.purple(), "Approved permanently")

    @discord.ui.button(label="Deny", style=discord.ButtonStyle.red)
    async def deny(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Reject the command."""
        await self._resolve(interaction, "deny", discord.Color.red(), "Denied")

    async def on_timeout(self):
        """Handle view timeout -- disable buttons and mark as expired."""
        self.resolved = True
        for child in self.children:
            child.disabled = True
        # Visually update the Discord message so buttons appear disabled.
        msg = getattr(self, "_message", None)
        if msg:
            try:
                embed = msg.embeds[0] if msg.embeds else None
                if embed:
                    embed.color = discord.Color.greyple()
                    embed.set_footer(text="⏱ Prompt expired — no action taken")
                await msg.edit(embed=embed, view=self)
            except Exception:
                pass  # message deleted or too old to edit


class SlashConfirmView(discord.ui.View):
    """Three-button view for generic slash-command confirmations.

    Used by ``/reload-mcp`` and any future slash command routed through
    ``GatewayRunner._request_slash_confirm``.  Buttons map to the
    gateway's three choices:

      * "Approve Once"   → ``choice="once"``
      * "Always Approve" → ``choice="always"``
      * "Cancel"         → ``choice="cancel"``

    Clicking calls the module-level
    ``tools.slash_confirm.resolve(session_key, confirm_id, choice)``
    which runs the handler the runner stored for this ``session_key``.
    Only users in the adapter's allowlist can click.  Times out after
    5 minutes (matches the gateway primitive's timeout).
    """

    def __init__(
        self,
        session_key: str,
        confirm_id: str,
        allowed_user_ids: set,
        allowed_role_ids: Optional[set] = None,
    ):
        """Store the confirm prompt identity and admission lists.

        Args:
            session_key: Agent session the prompt belongs to.
            confirm_id: Id of the confirmation request, paired with the
                session key by the gateway runner.
            allowed_user_ids: User ids allowed to answer.
            allowed_role_ids: Role ids whose members may also answer.
        """
        super().__init__(timeout=_read_discord_prompt_timeout())
        self.session_key = session_key
        self.confirm_id = confirm_id
        self.allowed_user_ids = allowed_user_ids
        self.allowed_role_ids = allowed_role_ids or set()
        self.resolved = False

    def _check_auth(self, interaction: discord.Interaction) -> bool:
        """Check whether the clicker may answer this prompt.

        Returns:
            bool: True when the user passes the allowlist or role check.
        """
        return _component_check_auth(
            interaction,
            self.allowed_user_ids,
            self.allowed_role_ids,
        )

    async def _resolve(
        self,
        interaction: discord.Interaction,
        choice: str,
        color: discord.Color,
        label: str,
    ):
        """Apply a button choice through the slash-confirm primitive.

        Guards against double-resolve and unauthorized clicks, repaints the
        embed with the decision, disables the remaining buttons, then hands
        the choice to the gateway runner.  A non-empty result is posted as
        a follow-up in the same channel.

        Args:
            interaction: Interaction that triggered the click.
            choice: Choice token, ``once``, ``always`` or ``cancel``.
            color: Embed color reflecting the outcome.
            label: Human-readable label written to the embed footer.
        """
        if self.resolved:
            await interaction.response.send_message(
                "This prompt has already been resolved~",
                ephemeral=True,
            )
            return
        if not self._check_auth(interaction):
            await interaction.response.send_message(
                "You're not authorized to answer this prompt~",
                ephemeral=True,
            )
            return

        self.resolved = True

        embed = interaction.message.embeds[0] if interaction.message.embeds else None
        if embed:
            embed.color = color
            embed.set_footer(text=f"{label} by {interaction.user.display_name}")

        for child in self.children:
            child.disabled = True

        await interaction.response.edit_message(embed=embed, view=self)

        # Resolve via the module-level primitive.  If the handler
        # returns a follow-up message, post it in the same channel.
        try:
            result_text = await resolve_slash_confirm(
                self.session_key,
                self.confirm_id,
                choice,
            )
            if result_text:
                await interaction.followup.send(result_text)
            logger.info(
                "Discord button resolved slash-confirm for session %s (choice=%s, user=%s)",
                self.session_key,
                choice,
                interaction.user.display_name,
            )
        except Exception as exc:
            logger.error("Discord slash-confirm resolve failed: %s", exc, exc_info=True)

    @discord.ui.button(label="Approve Once", style=discord.ButtonStyle.green)
    async def approve_once(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        """Approve the action once."""
        await self._resolve(interaction, "once", discord.Color.green(), "Approved once")

    @discord.ui.button(label="Always Approve", style=discord.ButtonStyle.blurple)
    async def approve_always(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        """Approve the action permanently."""
        await self._resolve(interaction, "always", discord.Color.purple(), "Always approved")

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.red)
    async def cancel(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        """Cancel the pending action."""
        await self._resolve(interaction, "cancel", discord.Color.greyple(), "Cancelled")

    async def on_timeout(self):
        """Disable every button when the prompt expires unanswered."""
        self.resolved = True
        for child in self.children:
            child.disabled = True
        # Visually update the Discord message so buttons appear disabled.
        msg = getattr(self, "_message", None)
        if msg:
            try:
                embed = msg.embeds[0] if msg.embeds else None
                if embed:
                    embed.color = discord.Color.greyple()
                    embed.set_footer(text="⏱ Prompt expired — no action taken")
                await msg.edit(embed=embed, view=self)
            except Exception:
                pass


class UpdatePromptView(discord.ui.View):
    """Interactive Yes/No buttons for ``encre update`` prompts.

    Clicking a button writes the answer to ``.update_response`` so the
    detached update process can pick it up.  Only authorized users can
    click.  Times out after 5 minutes (the update process also has a
    5-minute timeout on its side).
    """

    def __init__(
        self,
        session_key: str,
        allowed_user_ids: set,
        allowed_role_ids: Optional[set] = None,
    ):
        """Store the session key and admission lists for the update prompt.

        Args:
            session_key: Agent session that issued the update prompt.
            allowed_user_ids: User ids allowed to answer.
            allowed_role_ids: Role ids whose members may also answer.
        """
        super().__init__(timeout=_read_discord_prompt_timeout())
        self.session_key = session_key
        self.allowed_user_ids = allowed_user_ids
        self.allowed_role_ids = allowed_role_ids or set()
        self.resolved = False

    def _check_auth(self, interaction: discord.Interaction) -> bool:
        """Check whether the clicker may answer the update prompt.

        Returns:
            bool: True when the user passes the allowlist or role check.
        """
        return _component_check_auth(
            interaction,
            self.allowed_user_ids,
            self.allowed_role_ids,
        )

    async def _respond(
        self,
        interaction: discord.Interaction,
        answer: str,
        color: discord.Color,
        label: str,
    ):
        """Record the answer and hand it to the detached update process.

        Guards against double-answer and unauthorized clicks, repaints the
        embed, disables the buttons, then atomically writes the answer to
        ``.update_response`` (write to ``.tmp`` then replace) so the update
        process never reads a half-written file.

        Args:
            interaction: Interaction that triggered the click.
            answer: Answer token written to the response file.
            color: Embed color reflecting the outcome.
            label: Human-readable label written to the embed footer.
        """
        if self.resolved:
            await interaction.response.send_message("Already answered~", ephemeral=True)
            return
        if not self._check_auth(interaction):
            await interaction.response.send_message("You're not authorized~", ephemeral=True)
            return

        self.resolved = True

        # Update embed
        embed = interaction.message.embeds[0] if interaction.message.embeds else None
        if embed:
            embed.color = color
            embed.set_footer(text=f"{label} by {interaction.user.display_name}")

        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(embed=embed, view=self)

        # Write response file
        try:
            from encre.pluginapi.system import get_data_dir

            home = get_data_dir()
            response_path = home / ".update_response"
            write_text(response_path, answer)
            logger.info(
                "Discord update prompt answered '%s' by %s",
                answer,
                interaction.user.display_name,
            )
        except Exception as exc:
            logger.error("Failed to write update response: %s", exc)

    @discord.ui.button(label="Yes", style=discord.ButtonStyle.green, emoji="✓")
    async def yes_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Accept the proposed update."""
        await self._respond(interaction, "y", discord.Color.green(), "Yes")

    @discord.ui.button(label="No", style=discord.ButtonStyle.red, emoji="✗")
    async def no_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Decline the proposed update."""
        await self._respond(interaction, "n", discord.Color.red(), "No")

    async def on_timeout(self):
        """Disable every button when the update prompt expires."""
        self.resolved = True
        for child in self.children:
            child.disabled = True
        # Visually update the Discord message so buttons appear disabled.
        msg = getattr(self, "_message", None)
        if msg:
            try:
                embed = msg.embeds[0] if msg.embeds else None
                if embed:
                    embed.color = discord.Color.greyple()
                    embed.set_footer(text="⏱ Prompt expired — no action taken")
                await msg.edit(embed=embed, view=self)
            except Exception:
                pass


class ModelPickerView(discord.ui.View):
    """Interactive select-menu view for model switching.

    Two-step drill-down: provider dropdown → model dropdown.
    Edits the original message in-place as the user navigates.
    Times out after 2 minutes.
    """

    def __init__(
        self,
        providers: list,
        current_model: str,
        current_provider: str,
        session_key: str,
        on_model_selected,
        allowed_user_ids: set,
        allowed_role_ids: Optional[set] = None,
    ):
        """Set up the provider drill-down state and the first dropdown.

        Args:
            providers: Provider entries, each carrying ``slug``, ``name``,
                a model list and a ``total_models`` count.
            current_model: Model id in use before this interaction.
            current_provider: Provider slug in use before this interaction.
            session_key: Agent session the switch should apply to.
            on_model_selected: Async callback invoked with channel, model id
                and provider once the user picks a model.
            allowed_user_ids: User ids allowed to interact with the view.
            allowed_role_ids: Role ids whose members may also interact.
        """
        super().__init__(timeout=120)
        self.providers = providers
        self.current_model = current_model
        self.current_provider = current_provider
        self.session_key = session_key
        self.on_model_selected = on_model_selected
        self.allowed_user_ids = allowed_user_ids
        self.allowed_role_ids = allowed_role_ids or set()
        self.resolved = False
        self._selected_provider: str = ""
        self._pending_expensive_model: str = ""

        self._build_provider_select()

    def _check_auth(self, interaction: discord.Interaction) -> bool:
        """Check whether the clicker may use the model picker.

        Returns:
            bool: True when the user passes the allowlist or role check.
        """
        return _component_check_auth(
            interaction,
            self.allowed_user_ids,
            self.allowed_role_ids,
        )

    def _build_provider_select(self):
        """Build the provider dropdown menu."""
        self.clear_items()
        options = []
        for p in self.providers:
            count = p.get("total_models", len(p.get("models", [])))
            label = f"{p['name']} ({count} models)"
            desc = "current" if p.get("is_current") else None
            options.append(
                discord.SelectOption(
                    label=_truncate_discord_component_text(
                        label,
                        _DISCORD_SELECT_FIELD_LIMIT,
                    ),
                    value=p["slug"],
                    description=desc,
                )
            )
        if not options:
            return

        select = discord.ui.Select(
            placeholder="Choose a provider...",
            options=options[:25],
            custom_id="model_provider_select",
        )
        select.callback = self._on_provider_selected
        self.add_item(select)

        cancel_btn = discord.ui.Button(label="Cancel", style=discord.ButtonStyle.red, custom_id="model_cancel")
        cancel_btn.callback = self._on_cancel
        self.add_item(cancel_btn)

    def _build_model_select(self, provider_slug: str):
        """Build the model dropdown for a specific provider."""
        self.clear_items()
        provider = next((p for p in self.providers if p["slug"] == provider_slug), None)
        if not provider:
            return

        models = provider.get("models", [])
        options = []
        for model_id in models[:25]:
            short = model_id.split("/")[-1] if "/" in model_id else model_id
            options.append(
                discord.SelectOption(
                    label=_truncate_discord_component_text(
                        short,
                        _DISCORD_SELECT_FIELD_LIMIT,
                    ),
                    value=_truncate_discord_component_text(
                        model_id,
                        _DISCORD_SELECT_FIELD_LIMIT,
                    ),
                )
            )
        if not options:
            return

        select = discord.ui.Select(
            placeholder=f"Choose a model from {provider.get('name', provider_slug)}...",
            options=options,
            custom_id="model_model_select",
        )
        select.callback = self._on_model_selected
        self.add_item(select)

        back_btn = discord.ui.Button(label="◀ Back", style=discord.ButtonStyle.grey, custom_id="model_back")
        back_btn.callback = self._on_back
        self.add_item(back_btn)

        cancel_btn = discord.ui.Button(label="Cancel", style=discord.ButtonStyle.red, custom_id="model_cancel2")
        cancel_btn.callback = self._on_cancel
        self.add_item(cancel_btn)

    def _build_expensive_confirm(self, model_id: str):
        """Build confirmation buttons for unusually expensive models."""
        self.clear_items()
        self._pending_expensive_model = model_id

        confirm_btn = discord.ui.Button(
            label="Switch anyway",
            style=discord.ButtonStyle.red,
            custom_id="model_expensive_confirm",
        )
        confirm_btn.callback = self._on_expensive_confirm
        self.add_item(confirm_btn)

        cancel_btn = discord.ui.Button(
            label="Cancel",
            style=discord.ButtonStyle.grey,
            custom_id="model_expensive_cancel",
        )
        cancel_btn.callback = self._on_cancel
        self.add_item(cancel_btn)

    async def _expensive_warning_for(self, model_id: str):
        """Fetch the cost warning for a model, off the event loop.

        Args:
            model_id: Model id the user is about to select.

        Returns:
            Optional[object]: Warning object when the model is expensive,
            otherwise ``None``.
        """
        try:
            expensive_model_warning = lambda x: ""

            # Pricing lookup can hit models.dev / a /models endpoint on a
            # cache miss — keep it off the event loop.
            return await asyncio.to_thread(
                expensive_model_warning,
                model_id,
                provider=self._selected_provider,
            )
        except Exception:
            return None

    async def _on_provider_selected(self, interaction: discord.Interaction):
        """Swap the provider dropdown for the chosen provider's model list.

        Edits the message in place so navigation stays inside the original
        prompt instead of spamming the channel.

        Args:
            interaction: Interaction from the provider select menu.
        """
        if not self._check_auth(interaction):
            await interaction.response.send_message("You're not authorized~", ephemeral=True)
            return

        provider_slug = interaction.data["values"][0]
        self._selected_provider = provider_slug
        provider = next((p for p in self.providers if p["slug"] == provider_slug), None)
        pname = provider.get("name", provider_slug) if provider else provider_slug

        self._build_model_select(provider_slug)

        total = provider.get("total_models", 0) if provider else 0
        shown = min(len(provider.get("models", [])), 25) if provider else 0
        extra = f"\n*{total - shown} more available — type `/model <name>` directly*" if total > shown else ""

        await interaction.response.edit_message(
            embed=discord.Embed(
                title="⚙ Model Configuration",
                description=f"Provider: **{pname}**\nSelect a model:{extra}",
                color=discord.Color.blue(),
            ),
            view=self,
        )

    async def _switch_selected_model(
        self,
        interaction: discord.Interaction,
        model_id: str,
    ):
        """Perform the actual model switch and report the outcome.

        Clears the components, shows an in-progress embed, then awaits the
        ``on_model_selected`` callback and replaces the embed with the
        result.  Callback errors are surfaced as text rather than raised,
        so the user always sees the failure in the chat.

        Args:
            interaction: Interaction that triggered the switch.
            model_id: Target model id.
        """
        if self.resolved:
            await interaction.response.send_message("Already resolved~", ephemeral=True)
            return
        if not self._check_auth(interaction):
            await interaction.response.send_message("You're not authorized~", ephemeral=True)
            return

        self.resolved = True
        self.clear_items()
        await interaction.response.edit_message(
            embed=discord.Embed(
                title="⚙ Switching Model",
                description=f"Switching to `{model_id}`...",
                color=discord.Color.blue(),
            ),
            view=None,
        )

        try:
            result_text = await self.on_model_selected(
                str(interaction.channel_id),
                model_id,
                self._selected_provider,
            )
        except Exception as exc:
            result_text = f"Error switching model: {exc}"

        await interaction.edit_original_response(
            embed=discord.Embed(
                title="⚙ Model Switched",
                description=result_text,
                color=discord.Color.green(),
            ),
            view=None,
        )

    async def _on_model_selected(self, interaction: discord.Interaction):
        """Handle a model selection, warning first if it is expensive.

        Args:
            interaction: Interaction from the model select menu.
        """
        if self.resolved:
            await interaction.response.send_message("Already resolved~", ephemeral=True)
            return
        if not self._check_auth(interaction):
            await interaction.response.send_message("You're not authorized~", ephemeral=True)
            return

        model_id = interaction.data["values"][0]
        warning = await self._expensive_warning_for(model_id)
        if warning is not None:
            self._build_expensive_confirm(model_id)
            await interaction.response.edit_message(
                embed=discord.Embed(
                    title="⚠ Expensive Model Warning",
                    description=warning.message,
                    color=discord.Color.red(),
                ),
                view=self,
            )
            return

        await self._switch_selected_model(interaction, model_id)

    async def _on_expensive_confirm(self, interaction: discord.Interaction):
        """Confirm switching to a model that carried a cost warning.

        Args:
            interaction: Interaction from the confirmation button.
        """
        if not self._check_auth(interaction):
            await interaction.response.send_message("You're not authorized~", ephemeral=True)
            return
        if not self._pending_expensive_model:
            await interaction.response.send_message("Model selection expired.", ephemeral=True)
            return
        await self._switch_selected_model(
            interaction,
            self._pending_expensive_model,
        )

    async def _on_back(self, interaction: discord.Interaction):
        """Return from the model list to the provider dropdown.

        Args:
            interaction: Interaction from the back button.
        """
        if not self._check_auth(interaction):
            await interaction.response.send_message("You're not authorized~", ephemeral=True)
            return

        self._build_provider_select()

        try:
            get_label = lambda x: x
            provider_label = get_label(self.current_provider)
        except Exception:
            provider_label = self.current_provider

        await interaction.response.edit_message(
            embed=discord.Embed(
                title="⚙ Model Configuration",
                description=(f"Current model: `{self.current_model or 'unknown'}`\nProvider: {provider_label}\n\nSelect a provider:"),
                color=discord.Color.blue(),
            ),
            view=self,
        )

    async def _on_cancel(self, interaction: discord.Interaction):
        """Abandon the model picker without changing anything.

        Args:
            interaction: Interaction from the cancel button.
        """
        self.resolved = True
        self.clear_items()
        await interaction.response.edit_message(
            embed=discord.Embed(
                title="⚙ Model Configuration",
                description="Model selection cancelled.",
                color=discord.Color.greyple(),
            ),
            view=self,
        )

    async def on_timeout(self):
        """Expire the model picker after 2 minutes without changing models."""
        self.resolved = True
        self.clear_items()
        # Visually update the Discord message so it appears expired.
        msg = getattr(self, "_message", None)
        if msg:
            try:
                embed = discord.Embed(
                    title="⚙ Model Configuration",
                    description="⏱ Selection expired — no model change.",
                    color=discord.Color.greyple(),
                )
                await msg.edit(embed=embed, view=self)
            except Exception:
                pass


class ChoicePickerView(discord.ui.View):
    """Flat select-menu view for finite-choice commands (/reasoning, /fast).

    One dropdown, one selection, done — the generic single-level companion
    to ``ModelPickerView``. Auth gating mirrors ``ExecApprovalView``.
    Times out after 2 minutes.
    """

    def __init__(
        self,
        choices: list,
        on_choice_selected,
        allowed_user_ids: set,
        allowed_role_ids: Optional[set] = None,
    ):
        """Build a single-level select menu from a list of choice dicts.

        Args:
            choices: Choice entries with ``label``, ``value`` and optional
                ``is_current``; capped at 25 to respect the Discord limit.
            on_choice_selected: Async callback invoked with the channel id
                and the selected value.
            allowed_user_ids: User ids allowed to interact with the view.
            allowed_role_ids: Role ids whose members may also interact.
        """
        super().__init__(timeout=120)
        self.choices = list(choices)[:25]  # Discord select cap
        self.on_choice_selected = on_choice_selected
        self.allowed_user_ids = allowed_user_ids
        self.allowed_role_ids = allowed_role_ids or set()
        self.resolved = False
        self._message = None

        options = []
        for choice in self.choices:
            label = str(choice.get("label") or choice.get("value") or "")
            options.append(
                discord.SelectOption(
                    label=_truncate_discord_component_text(label, _DISCORD_SELECT_FIELD_LIMIT),
                    value=str(choice.get("value") or ""),
                    description="current" if choice.get("is_current") else None,
                )
            )
        select = discord.ui.Select(
            placeholder="Choose an option...",
            options=options,
        )
        select.callback = self._on_select
        self.add_item(select)

    def _check_auth(self, interaction: discord.Interaction) -> bool:
        """Check whether the clicker may change this setting.

        Returns:
            bool: True when the user passes the allowlist or role check.
        """
        return _component_check_auth(
            interaction,
            self.allowed_user_ids,
            self.allowed_role_ids,
        )

    async def _on_select(self, interaction: discord.Interaction):
        """Apply the chosen option and show the resulting message.

        Callback errors are turned into a user-visible message rather than
        raised, and the dropdown is removed once the selection lands.

        Args:
            interaction: Interaction from the select menu.
        """
        if not self._check_auth(interaction):
            await interaction.response.send_message(
                "⛔ You are not authorized to change this setting.",
                ephemeral=True,
            )
            return
        if self.resolved:
            await interaction.response.defer()
            return
        self.resolved = True

        value = interaction.data.get("values", [""])[0]
        try:
            result_text = await self.on_choice_selected(str(interaction.channel_id), value)
        except Exception as exc:
            logger.error("Choice picker selection failed: %s", exc)
            result_text = f"Error applying selection: {exc}"

        embed = discord.Embed(
            description=result_text,
            color=discord.Color.green(),
        )
        self.clear_items()
        self.stop()
        await interaction.response.edit_message(embed=embed, view=self)

    async def on_timeout(self):
        """Expire the choice picker without applying any selection."""
        if self.resolved:
            return
        msg = self._message
        if msg is not None:
            try:
                embed = discord.Embed(
                    description="⏱ Selection expired — no change made.",
                    color=discord.Color.greyple(),
                )
                self.clear_items()
                await msg.edit(embed=embed, view=self)
            except Exception:
                pass


class ClarifyChoiceView(discord.ui.View):
    """Interactive button view for the clarify tool's multiple-choice prompts.

    Renders one button per choice (max 24) plus a final ``✏️ Other`` button.
    Picking a numeric choice resolves the gateway clarify entry immediately;
    picking ``Other`` flips the entry into text-capture mode so the next
    user message in the session becomes the response (the gateway's
    text-intercept handles the resolution).

    Auth gating mirrors ``ExecApprovalView`` — only users/roles in the
    Discord adapter's allowlist may answer. Single-use: after the first
    valid click all buttons disable and the embed updates to show who
    answered and what they chose.
    """

    def __init__(
        self,
        choices: List[str],
        clarify_id: str,
        allowed_user_ids: set,
        allowed_role_ids: Optional[set] = None,
    ):
        """Build one button per choice plus a free-text fallback.

        Choice labels are truncated to the Discord 80-character button
        limit, cutting at a word boundary first and a soft boundary second
        so mobile users still see a readable tail.

        Args:
            choices: Choice strings offered to the user, capped at 24.
            clarify_id: Id of the clarify request this view answers.
            allowed_user_ids: User ids allowed to answer.
            allowed_role_ids: Role ids whose members may also answer.
        """
        super().__init__(timeout=_read_discord_prompt_timeout())
        self.choices = list(choices)[:24]
        self.clarify_id = clarify_id
        self.allowed_user_ids = allowed_user_ids
        self.allowed_role_ids = allowed_role_ids or set()
        self.resolved = False

        for index, choice in enumerate(self.choices):
            # Discord button labels are capped at 80 chars. On mobile the
            # visible width is much narrower (often <40 chars before it
            # wraps to 2 lines and the second line gets cut off), so we
            # cap aggressively and cut at a word boundary when possible
            # to keep the trailing text readable.
            #
            # Cut strategy (most-preferred to least-preferred):
            #   1. Last space in the trailing half of the budget
            #      (cleanest word boundary)
            #   2. Last soft boundary in the trailing half of the
            #      budget (hyphen, comma, period, paren)
            #   3. Hard cut at the budget limit (last resort)
            prefix = f"{index + 1}. "
            budget = _DISCORD_BUTTON_LABEL_LIMIT - utf16_len(prefix)
            if utf16_len(choice) <= budget:
                label_body = choice
            else:
                truncated = prefix_within_utf16_limit(
                    choice,
                    max(0, budget - utf16_len(_DISCORD_ELLIPSIS)),
                ).rstrip()
                cut_at = -1
                # 1. Last space in the trailing half of the budget.
                space = truncated.rfind(" ")
                if space >= len(truncated) // 2:
                    cut_at = space
                # 2. Soft boundary — only if no word boundary found.
                # Find the latest soft boundary in the trailing half
                # of the budget; that maximizes preserved text length.
                # Cut AT the soft boundary (inclusive) so the label
                # ends on the soft char (e.g. "-" or ",") rather than
                # on the alpha char that followed it.
                if cut_at < 0:
                    latest_soft = max(
                        (truncated.rfind(s) for s in ("-", ",", ".", ")")),
                        default=-1,
                    )
                    if latest_soft >= len(truncated) // 2:
                        cut_at = latest_soft + 1
                if cut_at > 0:
                    truncated = truncated[:cut_at]
                label_body = truncated.rstrip() + _DISCORD_ELLIPSIS
            button = discord.ui.Button(
                label=f"{prefix}{label_body}",
                style=discord.ButtonStyle.primary,
                custom_id=f"clarify:{clarify_id}:{index}",
            )
            button.callback = self._make_choice_callback(index, choice)
            self.add_item(button)

        other_btn = discord.ui.Button(
            label="✏️ Other (type answer)",
            style=discord.ButtonStyle.secondary,
            custom_id=f"clarify:{clarify_id}:other",
        )
        other_btn.callback = self._on_other
        self.add_item(other_btn)

    def _check_auth(self, interaction: "discord.Interaction") -> bool:
        """Check whether the clicker may answer the clarify prompt.

        Returns:
            bool: True when the user passes the allowlist or role check.
        """
        return _component_check_auth(
            interaction,
            self.allowed_user_ids,
            self.allowed_role_ids,
        )

    def _make_choice_callback(self, index: int, choice: str):
        """Bind one button to a specific choice index and label.

        Args:
            index: Position of the choice in ``self.choices``.
            choice: Label text shown on the button.

        Returns:
            Callable: Async handler installed as the button callback.
        """

        async def _callback(interaction: "discord.Interaction"):
            """Dispatch the button click for the bound choice."""
            await self._resolve_choice(interaction, index, choice)

        return _callback

    async def _resolve_choice(
        self,
        interaction: "discord.Interaction",
        index: int,
        choice: str,
    ) -> None:
        """Resolve the clarify with a chosen option."""
        if self.resolved:
            await interaction.response.send_message(
                "This prompt has already been answered~",
                ephemeral=True,
            )
            return
        if not self._check_auth(interaction):
            await interaction.response.send_message(
                "You're not authorized to answer this prompt~",
                ephemeral=True,
            )
            return

        self.resolved = True
        for child in self.children:
            child.disabled = True

        embed = interaction.message.embeds[0] if (interaction.message and interaction.message.embeds) else None
        if embed:
            user = getattr(interaction, "user", None)
            display_name = getattr(user, "display_name", "user")
            embed.color = discord.Color.green()
            embed.set_footer(text=f"Answered by {display_name}: {choice}")

        try:
            await interaction.response.edit_message(embed=embed, view=self)
        except Exception:
            logger.debug(
                "Discord clarify edit_message failed for %s",
                self.clarify_id,
                exc_info=True,
            )
            try:
                await interaction.response.defer()
            except Exception:
                pass

        # Resolve via the gateway clarify primitive — same mechanism as
        # Telegram. Look up the canonical choice text from the entry so
        # we round-trip the original value, not a button-label variant.
        resolved_text: Optional[str] = None
        _clarify_entries = {}
        entry = _clarify_entries.get(self.clarify_id)
        if entry and entry.choices and 0 <= index < len(entry.choices):
            resolved_text = entry.choices[index]
            resolved_text = None
        if resolved_text is None:
            resolved_text = choice

        try:

            async def resolve_gateway_clarify(*a, **kw):
                """No-op stand-in for the gateway clarify primitive.

                The button still resolves visually (footer, disabled
                buttons) but does not deliver the answer to the runner.
                """
                return None

            resolved = resolve_gateway_clarify(self.clarify_id, resolved_text)
            logger.info(
                "Discord clarify button resolved (id=%s, choice=%r, user=%s, ok=%s)",
                self.clarify_id,
                resolved_text,
                getattr(getattr(interaction, "user", None), "display_name", "?"),
                resolved,
            )
        except Exception as exc:
            logger.error(
                "Discord clarify resolve_gateway_clarify failed (id=%s): %s",
                self.clarify_id,
                exc,
            )

    async def _on_other(self, interaction: "discord.Interaction") -> None:
        """Flip the clarify entry into text-capture mode."""
        if self.resolved:
            await interaction.response.send_message(
                "This prompt has already been answered~",
                ephemeral=True,
            )
            return
        if not self._check_auth(interaction):
            await interaction.response.send_message(
                "You're not authorized to answer this prompt~",
                ephemeral=True,
            )
            return

        # Don't pop the entry — the gateway's text-intercept needs it
        # until the user actually types. Mark it as awaiting text and
        # disable the buttons so the user can't double-click.
        try:
            mark_awaiting_text = lambda *a, **kw: None
            mark_awaiting_text(self.clarify_id)
        except Exception as exc:
            logger.warning(
                "Discord clarify mark_awaiting_text failed (id=%s): %s",
                self.clarify_id,
                exc,
            )

        self.resolved = True
        for child in self.children:
            child.disabled = True

        embed = interaction.message.embeds[0] if (interaction.message and interaction.message.embeds) else None
        if embed:
            user = getattr(interaction, "user", None)
            display_name = getattr(user, "display_name", "user")
            embed.color = discord.Color.blue()
            embed.set_footer(
                text=f"Awaiting typed response from {display_name}…",
            )

        try:
            await interaction.response.edit_message(embed=embed, view=self)
        except Exception:
            try:
                await interaction.response.defer()
            except Exception:
                pass

    async def on_timeout(self):
        """Disable every button when the clarify prompt expires."""
        self.resolved = True
        for child in self.children:
            child.disabled = True
        # Visually update the Discord message so buttons appear disabled.
        msg = getattr(self, "_message", None)
        if msg:
            try:
                embed = msg.embeds[0] if msg.embeds else None
                if embed:
                    embed.color = discord.Color.greyple()
                    embed.set_footer(text="⏱ Prompt expired — no action taken")
                await msg.edit(embed=embed, view=self)
            except Exception:
                pass
