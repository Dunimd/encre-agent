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

"""
Inbound admission policy, allowlists, mention gates, and slash authorization for Discord.
"""

from __future__ import annotations

import asyncio
import discord
import os
import re
from encre.pluginapi import Platform
from typing import Any, Optional, Tuple
from ._common import _is_obfuscated_channel, _read_dm_role_auth_guild, logger


class DiscordGatingMixin:
    """Admission policy, allowlists, mention gates, and slash authorization helpers."""

    def _discord_message_admission(
        self,
        message: Any,
        *,
        claim: bool,
    ) -> tuple[bool, bool]:
        """Return ``(admitted, role_authorized)`` for one Discord event.

        Applies the adapter's ingress gate before a message reaches the agent:
        dedup, self-authored / non-default-type rejection, bot-author policy,
        allowlist (user + role) checks, and the mention / free-channel policy.
        ``claim`` controls whether a duplicate id is recorded (True for live
        events) or only looked up (False for history scans).

        Args:
            message: Raw discord.py message to evaluate.
            claim: When True, register the id in the dedup cache; when False,
                only check it.

        Returns:
            tuple[bool, bool]: ``(admitted, role_authorized)``.
        """
        message_id = str(getattr(message, "id", ""))
        if claim:
            if self._dedup.is_duplicate(message_id):
                return False, False
        elif self._dedup.contains(message_id):
            return False, False
        if message.author == self._client.user:
            return False, False
        if message.type not in {discord.MessageType.default, discord.MessageType.reply}:
            return False, False

        role_authorized = False
        if getattr(message.author, "bot", False):
            allow_bots = os.getenv("DISCORD_ALLOW_BOTS", "none").lower().strip()
            if allow_bots == "none":
                return False, False
            if allow_bots == "mentions" and not self._self_is_explicitly_mentioned(message):
                return False, False
            if self._discord_bots_require_inline_mention() and not self._self_is_raw_mentioned(message):
                return False, False
        else:
            msg_guild = getattr(message, "guild", None)
            is_dm = isinstance(message.channel, discord.DMChannel) or msg_guild is None
            msg_channel_ids = None
            if not is_dm:
                msg_channel_ids = {str(message.channel.id)}
                parent_id = self._get_parent_channel_id(message.channel)
                if parent_id:
                    msg_channel_ids.add(parent_id)
            if not self._is_allowed_user(
                str(message.author.id),
                message.author,
                guild=msg_guild,
                is_dm=is_dm,
                channel_ids=msg_channel_ids,
            ):
                self._warn_if_fail_closed_default()
                return False, False
            role_authorized = bool(getattr(self, "_allowed_role_ids", set()))

        raw_self_mention = self._self_is_explicitly_mentioned(message)
        if not isinstance(message.channel, discord.DMChannel) and (message.mentions or raw_self_mention):
            other_bots_mentioned = any(mentioned.bot and mentioned != self._client.user for mentioned in message.mentions)
            if other_bots_mentioned and not raw_self_mention:
                return False, False
            ignore_no_mention = os.getenv("DISCORD_IGNORE_NO_MENTION", "true").lower() in {"true", "1", "yes"}
            if ignore_no_mention and not raw_self_mention and not other_bots_mentioned:
                parent_id = None
                if hasattr(message.channel, "parent_id") and message.channel.parent_id:
                    parent_id = str(message.channel.parent_id)
                free_channels = self._discord_free_response_channels()
                channel_keys = self._discord_channel_keys(message, parent_id)
                if "*" not in free_channels and not (channel_keys & free_channels):
                    return False, False

        return True, role_authorized

    async def _dispatch_discord_message(self, message: Any) -> bool:
        """Apply Discord ingress policy and dispatch one live event.

        Waits up to 30s for READY so a message that arrives during startup is
        not dropped, then runs :meth:`_discord_message_admission` and, when
        admitted, hands the event to :meth:`_handle_message`.

        Args:
            message: Raw discord.py message object from the gateway.

        Returns:
            bool: True when the message was handed to the runner, False when
            it was rejected or READY never became set.
        """
        if not self._ready_event.is_set():
            try:
                await asyncio.wait_for(self._ready_event.wait(), timeout=30.0)
            except asyncio.TimeoutError:
                pass
        admitted, role_authorized = self._discord_message_admission(
            message,
            claim=True,
        )
        if not admitted:
            return False
        return await self._handle_message(
            message,
            role_authorized=role_authorized,
        )

    def _discord_channel_ids_allowed(self, channel_ids: set[str]) -> bool:
        """True when *channel_ids* intersect ``DISCORD_ALLOWED_CHANNELS``.

        ``*`` in the allowlist matches every channel. An empty allowlist or
        empty *channel_ids* never matches.

        Args:
            channel_ids: Resolved channel ids to test.

        Returns:
            bool: True when any id is allowed.
        """
        if not channel_ids:
            return False
        allowed_raw = os.getenv("DISCORD_ALLOWED_CHANNELS", "").strip()
        if not allowed_raw:
            return False
        allowed = {c.strip() for c in allowed_raw.split(",") if c.strip()}
        if "*" in allowed:
            return True
        return bool(channel_ids & allowed)

    def _is_pairing_approved_user(self, user_id: str) -> bool:
        """True when the Discord user has an explicit Encre pairing grant.

        Consults the gateway's ``PairingStore`` for a Discord approval on the
        given user id, so pairing-authorized users pass the adapter gate
        without a static allowlist entry.

        Args:
            user_id: Discord user id to check.

        Returns:
            bool: True when the user is pairing-approved.
        """
        user_id = str(user_id or "").strip()
        if not user_id:
            return False
        try:
            from encre.pluginapi.gateway import PairingStore

            return bool(PairingStore().is_approved("discord", user_id))
        except Exception:
            return False

    def _is_allowed_user(
        self,
        user_id: str,
        author=None,
        *,
        guild=None,
        is_dm: bool = False,
        channel_ids: Optional[set[str]] = None,
    ) -> bool:
        """Check if user is allowed via DISCORD_ALLOWED_USERS or DISCORD_ALLOWED_ROLES.

        Uses OR semantics: if the user matches EITHER allowlist, they're allowed.
        With no user/role allowlists configured, guild traffic may still pass when
        ``channel_ids`` matches ``DISCORD_ALLOWED_CHANNELS`` — but only when the
        caller supplies the validated channel context (on_message, slash). Calls
        without channel context (e.g. voice utterances) do not get this bypass.

        Role checks are **scoped to the guild the message originated from**.
        For DMs (no guild context), role-based auth is disabled by default and
        only user-ID allowlist applies. Set ``discord.dm_role_auth_guild``
        in config.yaml to a specific guild ID to opt-in: role membership in
        that one guild will authorize DMs. This prevents cross-guild
        privilege escalation where a user with the configured role in any
        shared public server could DM the bot and pass the allowlist.

        Args:
            user_id: Author ID as a string.
            author: Optional Member/User object for in-guild role lookup.
            guild: The guild the message arrived in (None for DMs).
            is_dm: True if the message came from a DM channel.
            channel_ids: Resolved text-channel ids for guild traffic when an
                upstream gate has already scoped the message to a channel.
        """
        # ``getattr`` fallbacks here guard against test fixtures that build
        # an adapter via ``object.__new__(DiscordAdapter)`` and skip __init__
        # (see AGENTS.md pitfall #17 — same pattern as encre.gateway.run).
        allowed_users = getattr(self, "_allowed_user_ids", set())
        allowed_roles = getattr(self, "_allowed_role_ids", set())
        has_users = bool(allowed_users)
        has_roles = bool(allowed_roles)

        # Pairing is a first-class auth grant in the gateway auth union and in
        # Discord component buttons. Honor it here too so normal guild/DM text
        # messages do not get dropped at the adapter before the pairing-aware
        # gateway layer can see them.
        if self._is_pairing_approved_user(user_id):
            return True

        if not has_users and not has_roles:
            if os.getenv("DISCORD_ALLOW_ALL_USERS", "").strip().lower() in {"true", "1", "yes"}:
                return True
            if os.getenv("GATEWAY_ALLOW_ALL_USERS", "").strip().lower() in {"true", "1", "yes"}:
                return True
            # Channel-scoped guild access requires validated channel context.
            # Do not treat DISCORD_ALLOWED_CHANNELS alone as a user-wide bypass
            # (voice loops and other guild-scoped callers may lack channel ids).
            if not is_dm and channel_ids is not None and self._discord_channel_ids_allowed(channel_ids):
                return True
            return False
        # Check user ID allowlist (works for both DMs and guild messages).
        # ``"*"`` is honored as an open-mode wildcard, mirroring
        # ``SIGNAL_ALLOWED_USERS`` and the existing ``DISCORD_ALLOWED_CHANNELS`` /
        # ``DISCORD_IGNORED_CHANNELS`` / ``DISCORD_FREE_RESPONSE_CHANNELS``
        # semantics. This is the convention ``claw migrate`` emits ("*").
        if has_users and ("*" in allowed_users or user_id in allowed_users):
            return True
        # Role allowlist is only consulted when configured.
        if not has_roles:
            return False

        # DM path: roles require explicit opt-in via
        # ``discord.dm_role_auth_guild`` in config.yaml. Without this, a
        # user with the configured role in ANY mutual guild could DM the
        # bot and bypass the allowlist (cross-guild leakage).
        if is_dm or guild is None:
            dm_guild_id = _read_dm_role_auth_guild()
            if dm_guild_id is None:
                return False
            if self._client is None:
                return False
            dm_guild = self._client.get_guild(dm_guild_id)
            if dm_guild is None:
                return False
            try:
                uid_int = int(user_id)
            except (TypeError, ValueError):
                return False
            m = dm_guild.get_member(uid_int)
            if m is None:
                return False
            m_roles = getattr(m, "roles", None) or []
            return any(getattr(r, "id", None) in allowed_roles for r in m_roles)

        # Guild path: role check is scoped to THIS guild only.
        # 1) Prefer the direct Member object passed in (correct guild by construction).
        direct_roles = getattr(author, "roles", None) if author is not None else None
        author_guild = getattr(author, "guild", None)
        if direct_roles and (author_guild is None or author_guild.id == guild.id):
            if any(getattr(r, "id", None) in allowed_roles for r in direct_roles):
                return True
        # 2) Fallback: resolve the Member in the message's guild only — NEVER
        #    scan other mutual guilds (that is the cross-guild bypass bug).
        try:
            uid_int = int(user_id)
        except (TypeError, ValueError):
            return False
        m = guild.get_member(uid_int)
        if m is None:
            return False
        m_roles = getattr(m, "roles", None) or []
        return any(getattr(r, "id", None) in allowed_roles for r in m_roles)

    def _is_sender_authorized(
        self,
        user_id: Any,
        *,
        chat_type: str = "group",
        chat_id: Any = "",
        author: Any = None,
        guild: Any = None,
        is_dm: Optional[bool] = None,
    ) -> bool:
        """Return whether a historical message author passes the live gates.

        Channel-history context runs outside the live ``on_message`` path, so
        it needs the same allowlist/pairing decision to decide whether a
        snippet from an unknown sender must be tagged as unverified.

        Args:
            user_id: Discord user id of the historical author.
            chat_type: Gateway chat type (``"dm"``, ``"group"``, ``"channel"``).
            chat_id: Channel id that scopes channel-based allowlist access.
            author: Optional Member/User object for role lookup.
            guild: Guild the historical message belongs to, if any.
            is_dm: Explicit DM flag; derived from ``chat_type`` when omitted.

        Returns:
            bool: True when the sender is authorized to interact with the bot.
        """
        user_id_str = str(user_id or "").strip()
        if not user_id_str:
            return False
        if is_dm is None:
            is_dm = chat_type == "dm"
        channel_ids: Optional[set[str]] = None
        if not is_dm and chat_id:
            channel_ids = {str(chat_id)}
        return self._is_allowed_user(
            user_id_str,
            author=author,
            guild=guild,
            is_dm=is_dm,
            channel_ids=channel_ids,
        )

    def _warn_if_fail_closed_default(self) -> None:
        """Log once when Discord is rejecting traffic with no allowlist set."""
        if getattr(self, "_warned_fail_closed_default", False):
            return
        allowed_users = getattr(self, "_allowed_user_ids", set()) or set()
        allowed_roles = getattr(self, "_allowed_role_ids", set()) or set()
        if allowed_users or allowed_roles:
            return
        if os.getenv("DISCORD_ALLOWED_CHANNELS", "").strip():
            return
        if os.getenv("DISCORD_ALLOW_ALL_USERS", "").strip().lower() in {"true", "1", "yes"}:
            return
        if os.getenv("GATEWAY_ALLOW_ALL_USERS", "").strip().lower() in {"true", "1", "yes"}:
            return
        self._warned_fail_closed_default = True
        logger.warning(
            "[%s] Discord messages are being denied because no allowlist is configured. "
            "Set DISCORD_ALLOWED_USERS, DISCORD_ALLOWED_ROLES, or "
            "DISCORD_ALLOWED_CHANNELS, or set DISCORD_ALLOW_ALL_USERS=true for open access.",
            self.name,
        )

    def _evaluate_slash_authorization(
        self,
        interaction: "discord.Interaction",
    ) -> Tuple[bool, Optional[str]]:
        """Evaluate slash authorization without producing any response.

        Returns ``(allowed, reason)``. ``reason`` is populated only when
        ``allowed`` is False. This is the shared core used by both the
        responding wrapper (``_check_slash_authorization``) and side-effect-
        free callers like the ``/skill`` autocomplete callback, which must
        return an empty list for unauthorized users instead of leaking an
        ephemeral rejection per-keystroke.

        Fail-closed semantics for malformed payloads: when an allowlist is
        configured but the interaction is missing the data needed to
        evaluate it (no channel id with channel policy active, no user
        with user/role policy active), the gate REJECTS rather than
        falling through. Without these guards a guild interaction that
        happens to deserialize without a channel id would silently bypass
        ``DISCORD_ALLOWED_CHANNELS`` and a payload missing ``user`` would
        raise ``AttributeError`` in the user check below, surfacing as
        an opaque interaction failure rather than a clean rejection.
        """
        chan_obj = getattr(interaction, "channel", None)
        in_dm = isinstance(chan_obj, discord.DMChannel) if chan_obj is not None else False

        channel_ids: set = set()
        channel_keys: set = set()
        # ── Channel scope (mirrors on_message lines 3374-3388) ──
        # DMs aren't channel-gated — DMs follow on_message's DM lockdown
        # path which has its own user-allowlist enforcement.
        if not in_dm:
            chan_id_raw = getattr(interaction, "channel_id", None) or getattr(
                chan_obj,
                "id",
                None,
            )
            if chan_id_raw is not None:
                channel_ids.add(str(chan_id_raw))
                # Mirror on_message: also test the parent channel for threads
                # so per-channel allow/deny lists work consistently.
                if isinstance(chan_obj, discord.Thread):
                    parent_id = self._get_parent_channel_id(chan_obj)
                    if parent_id:
                        channel_ids.add(str(parent_id))

            # Name-form keys (ID + bare name + #name + parent) so allow/ignore
            # lists configured by channel name work for slash-command
            # interactions too, matching the on_message gates.
            channel_keys = self._discord_channel_keys_from_channel(
                chan_obj,
                self._get_parent_channel_id(chan_obj) if isinstance(chan_obj, discord.Thread) else None,
            )

            allowed_raw = os.getenv("DISCORD_ALLOWED_CHANNELS", "")
            if allowed_raw:
                allowed = {c.strip() for c in allowed_raw.split(",") if c.strip()}
                if "*" not in allowed:
                    if not channel_ids:
                        # Channel policy is configured but the interaction
                        # has no resolvable channel id. Fail closed.
                        return (
                            False,
                            "channel id missing with DISCORD_ALLOWED_CHANNELS configured",
                        )
                    if not (channel_keys & allowed):
                        return (False, "channel not in DISCORD_ALLOWED_CHANNELS")

            # Ignored beats allowed: even when a thread's parent channel
            # is on the allowlist, an explicit DISCORD_IGNORED_CHANNELS
            # entry on the thread or its parent rejects the interaction.
            ignored_raw = os.getenv("DISCORD_IGNORED_CHANNELS", "")
            if ignored_raw and channel_ids:
                ignored = {c.strip() for c in ignored_raw.split(",") if c.strip()}
                if "*" in ignored or (channel_keys & ignored):
                    return (False, "channel in DISCORD_IGNORED_CHANNELS")

        # ── User / role allowlist (mirrors on_message line 681) ──
        user = getattr(interaction, "user", None)
        allowed_users = getattr(self, "_allowed_user_ids", set()) or set()
        allowed_roles = getattr(self, "_allowed_role_ids", set()) or set()
        if user is None or getattr(user, "id", None) is None:
            # No identifiable user — fail closed even with allow-all opt-in.
            # Downstream slash handlers (_build_slash_event, etc.) require
            # interaction.user.id and do not synthesize a safe identity.
            if allowed_users or allowed_roles:
                return (False, "missing interaction.user with allowlist configured")
            return (False, "missing interaction.user")

        user_id = str(user.id)
        # Pass guild + is_dm so role check is scoped to the originating
        # guild and cross-guild DM bypass (#12136) can't land via the
        # slash surface either.
        interaction_guild = getattr(interaction, "guild", None)
        if not self._is_allowed_user(
            user_id,
            author=user,
            guild=interaction_guild,
            is_dm=in_dm,
            channel_ids=channel_keys if not in_dm else None,
        ):
            return (
                False,
                "user not in DISCORD_ALLOWED_USERS / DISCORD_ALLOWED_ROLES",
            )

        return (True, None)

    async def _check_slash_authorization(
        self,
        interaction: "discord.Interaction",
        command_text: str,
    ) -> bool:
        """Mirror on_message's user/role/channel gates onto a slash invocation.

        Returns True to proceed. Returns False *after* sending an ephemeral
        rejection, logging a warning, and scheduling a cross-platform admin
        alert — the caller must stop on False (the interaction has already
        been responded to).
        """
        allowed, reason = self._evaluate_slash_authorization(interaction)
        if allowed:
            return True
        return await self._reject_slash(
            interaction,
            command_text,
            reason=reason or "unauthorized",
        )

    async def _reject_slash(
        self,
        interaction: "discord.Interaction",
        command_text: str,
        *,
        reason: str,
    ) -> bool:
        """Send ephemeral reject + log warning + schedule admin alert. Returns False.

        Tolerates a missing ``interaction.user`` -- the fail-closed branch
        in ``_evaluate_slash_authorization`` deliberately routes here for
        malformed payloads (no user) when an allowlist is configured, and
        ``str(interaction.user.id)`` would raise AttributeError before the
        ephemeral rejection could be sent.
        """
        user = getattr(interaction, "user", None)
        if user is not None:
            user_id = str(getattr(user, "id", "?"))
            user_name = getattr(user, "name", "?")
        else:
            user_id = "?"
            user_name = "?"
        chan_id = getattr(interaction, "channel_id", None) or getattr(
            getattr(interaction, "channel", None),
            "id",
            None,
        )
        guild_id = getattr(interaction, "guild_id", None)

        logger.warning(
            "[Discord] Unauthorized slash attempt: user=%s id=%s channel=%s guild=%s cmd=%r reason=%r",
            user_name,
            user_id,
            chan_id,
            guild_id,
            command_text,
            reason,
        )

        try:
            await interaction.response.send_message(
                "You're not authorized to use this command.",
                ephemeral=True,
            )
        except Exception as e:
            # Interaction may already be responded to (e.g. caller deferred
            # before the auth check, or Discord retried). Best-effort only.
            logger.debug("[Discord] Could not send unauthorized ephemeral: %s", e)

        # Fire-and-forget: don't block the interaction handler on Telegram I/O.
        try:
            self._spawn_task(
                self._notify_unauthorized_slash(
                    user_name,
                    user_id,
                    chan_id,
                    guild_id,
                    command_text,
                    reason,
                ),
                name="discord-unauthorized-slash-notify",
            )
        except Exception as e:
            logger.debug("[Discord] Could not schedule admin notify task: %s", e)

        return False

    async def _notify_unauthorized_slash(
        self,
        user_name: str,
        user_id: str,
        chan_id,
        guild_id,
        command_text: str,
        reason: str,
    ) -> None:
        """Best-effort cross-platform alert to the gateway operator.

        Tries TELEGRAM first (most operators set TELEGRAM_HOME_CHANNEL),
        then SLACK. Silently no-ops if no other platform is configured
        with a home channel.

        A soft send failure -- adapter.send() returning a result with
        ``success=False`` rather than raising -- continues the fallback
        chain. Treating a SendResult(success=False) as delivered would
        mean a Telegram outage that the adapter politely surfaces (e.g.
        rate-limit, auth failure) silently swallows the alert without
        attempting Slack. Hard exceptions still take the same path via
        the except branch below.
        """
        runner = getattr(self, "gateway_runner", None)
        if not runner:
            return
        for target in (Platform.TELEGRAM, Platform.SLACK):
            try:
                adapter = runner.adapters.get(target)
                if not adapter:
                    continue
                home = runner.config.get_home_channel(target)
                if not home or not getattr(home, "chat_id", None):
                    continue
                msg = (
                    "⚠️ Unauthorized Discord slash attempt\n"
                    f"User: {user_name} ({user_id})\n"
                    f"Channel: {chan_id} (guild {guild_id})\n"
                    f"Command: {command_text}\n"
                    f"Reason: {reason}"
                )
                result = await adapter.send(str(home.chat_id), msg)
                # Only return on confirmed delivery. SendResult(success=False)
                # -> continue to the next platform.
                if getattr(result, "success", None) is False:
                    logger.debug(
                        "[Discord] Admin notify via %s returned success=False (error=%r); falling through",
                        target,
                        getattr(result, "error", None),
                    )
                    continue
                return
            except Exception as e:
                logger.debug("[Discord] Admin notify via %s failed: %s", target, e)

    def _resolve_channel_skills(self, channel_id: str, parent_id: str | None = None) -> list[str] | None:
        """Look up auto-skill bindings for a Discord channel/forum thread.

        Config format (in platform extra):
            channel_skill_bindings:
              - id: "123456"
                skills: ["skill-a", "skill-b"]
        Also checks parent_id so forum threads inherit the forum's bindings.
        """
        from encre.pluginapi.gateway import resolve_channel_skills

        return resolve_channel_skills(self.config.extra, channel_id, parent_id)

    def _resolve_channel_prompt(self, channel_id: str, parent_id: str | None = None) -> str | None:
        """Resolve a Discord per-channel prompt, preferring the exact channel over its parent."""
        from encre.pluginapi.gateway import resolve_channel_prompt

        return resolve_channel_prompt(self.config.extra, channel_id, parent_id)

    def _discord_require_mention(self) -> bool:
        """Return whether Discord channel messages require a bot mention."""
        configured = self.config.extra.get("require_mention")
        if configured is not None:
            if isinstance(configured, str):
                return configured.lower() not in {"false", "0", "no", "off"}
            return bool(configured)
        return os.getenv("DISCORD_REQUIRE_MENTION", "true").lower() not in {"false", "0", "no", "off"}

    def _discord_allow_any_attachment(self) -> bool:
        """Return whether Discord attachments bypass the SUPPORTED_DOCUMENT_TYPES allowlist.

        When True, any uploaded file is cached to disk and surfaced to the
        agent as a local path so it can be inspected via terminal / read_file
        / ffprobe / etc. Default False preserves the historical behaviour of
        dropping unsupported types with a warning log.
        """
        configured = self.config.extra.get("allow_any_attachment")
        if configured is not None:
            if isinstance(configured, str):
                return configured.lower() not in {"false", "0", "no", "off", ""}
            return bool(configured)
        return os.getenv("DISCORD_ALLOW_ANY_ATTACHMENT", "false").lower() in {"true", "1", "yes", "on"}

    def _discord_max_attachment_bytes(self) -> int:
        """Return the per-attachment byte cap. 0 means unlimited.

        The whole attachment is held in memory while being written to the
        cache, so unlimited carries a real memory cost. Default 32 MiB
        matches the historical hardcoded value.
        """
        configured = self.config.extra.get("max_attachment_bytes")
        if configured is None:
            configured = os.getenv("DISCORD_MAX_ATTACHMENT_BYTES")
        if configured is None or configured == "":
            return 32 * 1024 * 1024
        try:
            value = int(configured)
        except (TypeError, ValueError):
            logger.warning(
                "[Discord] Invalid max_attachment_bytes value %r, falling back to 32 MiB",
                configured,
            )
            return 32 * 1024 * 1024
        return max(0, value)

    @staticmethod
    def _is_discord_voice_message_attachment(att: Any) -> bool:
        """Return True when a Discord audio attachment is a native voice note."""
        marker = getattr(att, "is_voice_message", None)
        if marker is not None:
            if callable(marker):
                try:
                    return bool(marker())
                except Exception as exc:
                    logger.debug("[Discord] is_voice_message() failed for attachment: %s", exc)
                    return False
            return bool(marker)

        return getattr(att, "duration", None) is not None and getattr(att, "waveform", None) is not None

    def _discord_free_response_channels(self) -> set:
        """Return Discord channel IDs/names where no bot mention is required.

        A single ``"*"`` entry (either from a list or a comma-separated
        string) is preserved in the returned set so callers can short-circuit
        on wildcard membership, consistent with ``allowed_channels``.
        """
        raw = self.config.extra.get("free_response_channels")
        if raw is None:
            raw = os.getenv("DISCORD_FREE_RESPONSE_CHANNELS", "")
        if isinstance(raw, list):
            return {str(part).strip() for part in raw if str(part).strip()}
        # Coerce non-list scalars (str/int/float) to str before splitting.
        # YAML parses a bare numeric value such as
        # `free_response_channels: 1491973769726791812` as int; without str()
        # that would fall through the isinstance(str) branch and silently
        # return an empty set.  str() accepts whatever scalar the YAML loader
        # hands us without changing existing string/CSV semantics.
        s = str(raw).strip() if raw is not None else ""
        if s:
            return {part.strip() for part in s.split(",") if part.strip()}
        return set()

    def _raw_mentioned_user_ids(self, message: Any) -> set:
        """Extract Discord user-mention IDs directly from raw message content.

        Covers both raw forms — ``<@ID>`` and the legacy ``<@!ID>`` nickname
        form — which ``message.mentions`` does not always populate (mobile,
        edited, or relayed messages can carry the mention in the content while
        leaving the resolved ``mentions`` list empty).
        """
        content = getattr(message, "content", "") or ""
        return {match.group(1) for match in re.finditer(r"<@!?(\d+)>", content)}

    def _self_is_explicitly_mentioned(self, message: Any) -> bool:
        """Return True when this bot is explicitly @mentioned in the message.

        Treats the bot as mentioned if it is either present in the resolved
        ``message.mentions`` list OR referenced by its raw ``<@ID>`` / ``<@!ID>``
        form in the message content.
        """
        if not self._client or not self._client.user:
            return False
        if self._client.user in getattr(message, "mentions", []):
            return True
        return str(self._client.user.id) in self._raw_mentioned_user_ids(message)

    def _self_is_raw_mentioned(self, message: Any) -> bool:
        """Return True only when this bot has an inline mention token.

        Discord reply-pings can add the replied-to bot to ``message.mentions``
        without a literal ``<@bot>`` token in ``message.content``. This helper
        intentionally ignores the resolved mentions list so the bot admission
        gate can distinguish an explicit cross-bot address from a reply chip.
        """
        if not self._client or not self._client.user:
            return False
        return str(self._client.user.id) in self._raw_mentioned_user_ids(message)

    def _discord_bots_require_inline_mention(self) -> bool:
        """Whether another bot must type an inline @mention to trigger us.

        Off by default. When on, a bot-authored message only wakes this bot
        if its content contains a literal ``<@thisbot>`` token. A Discord
        reply/quote to one of our messages is NOT enough on its own, because
        Discord's reply-ping silently adds us to ``message.mentions`` even
        though the author never typed our handle — which otherwise lets two
        bots ping-pong replies at each other indefinitely. Humans are never
        affected by this gate; it only applies to bot authors.

        Config: ``discord.bots_require_inline_mention`` (or env
        ``DISCORD_BOTS_REQUIRE_INLINE_MENTION``).
        """
        configured = self.config.extra.get("bots_require_inline_mention")
        if configured is not None:
            if isinstance(configured, str):
                return configured.lower() in {"true", "1", "yes", "on"}
            return bool(configured)
        return os.getenv("DISCORD_BOTS_REQUIRE_INLINE_MENTION", "false").lower() in {
            "true",
            "1",
            "yes",
            "on",
        }

    def _discord_channel_keys(self, message: Any, parent_channel_id: Optional[str] = None) -> set[str]:
        """Return channel identifiers accepted by Discord channel config gates.

        Users commonly configure channels by Discord snowflake ID, bare name, or
        ``#name``. Include the current channel and, for threads, the parent
        channel so free-response/no-thread/allow/ignore rules work with either
        form.
        """
        channel = getattr(message, "channel", None)
        return self._discord_channel_keys_from_channel(channel, parent_channel_id)

    def _discord_channel_keys_from_channel(self, channel: Any, parent_channel_id: Optional[str] = None) -> set[str]:
        """Build channel-config gate keys directly from a channel object.

        Same key set as :meth:`_discord_channel_keys` (ID, bare name, ``#name``,
        and the parent channel for threads) but takes the channel directly so
        callers holding an ``interaction.channel`` (slash-command authorization)
        get name-form matching too — not just the ``on_message`` path.
        """
        keys: set[str] = set()

        channel_id = getattr(channel, "id", None)
        if channel_id is not None:
            keys.add(str(channel_id))

        # Obfuscated channels carry a placeholder name ("___hidden___"); only
        # the stable id may participate in config matching for them.
        if not _is_obfuscated_channel(channel):
            channel_name = str(getattr(channel, "name", "")).strip()
            if channel_name:
                keys.add(channel_name)
                keys.add(f"#{channel_name}")

        parent_id = parent_channel_id or getattr(channel, "parent_id", None)
        if parent_id:
            keys.add(str(parent_id))

        parent_channel = getattr(channel, "parent", None)
        parent_name = (
            str(getattr(parent_channel, "name", "")).strip() if parent_channel and not _is_obfuscated_channel(parent_channel) else ""
        )
        if parent_name:
            keys.add(parent_name)
            keys.add(f"#{parent_name}")

        return keys

    def _discord_thread_require_mention(self) -> bool:
        """Return whether thread participation requires @mention to follow up.

        When ``False`` (default), once the bot has participated in a thread it
        keeps responding to every message in that thread without needing to be
        mentioned again — useful for one-on-one conversations.

        When ``True``, the @mention requirement is enforced inside threads as
        well.  Set this when multiple bots share a thread and you want each
        one to only fire on explicit @mention, avoiding bot-to-bot loops or
        unwanted cross-replies.
        """
        configured = self.config.extra.get("thread_require_mention")
        if configured is not None:
            if isinstance(configured, str):
                return configured.lower() not in {"false", "0", "no", "off"}
            return bool(configured)
        return os.getenv("DISCORD_THREAD_REQUIRE_MENTION", "false").lower() in {"true", "1", "yes", "on"}

    def _discord_history_backfill(self) -> bool:
        """Return whether history backfill is enabled for shared sessions."""
        configured = self.config.extra.get("history_backfill")
        if configured is not None:
            if isinstance(configured, str):
                return configured.lower() not in {"false", "0", "no", "off"}
            return bool(configured)
        return os.getenv("DISCORD_HISTORY_BACKFILL", "true").lower() in {"true", "1", "yes"}

    def _discord_history_backfill_limit(self) -> int:
        """Return the max number of messages to scan backwards for context.

        In practice the scan usually stops much earlier — at the bot's own
        last message in the channel (the natural partition point).  This
        limit is a safety cap for cold starts and long gaps where no prior
        bot message exists in recent history.
        """
        configured = self.config.extra.get("history_backfill_limit")
        if configured is not None:
            try:
                return int(configured)
            except (ValueError, TypeError):
                pass
        raw = os.getenv("DISCORD_HISTORY_BACKFILL_LIMIT", "50")
        try:
            return int(raw)
        except (ValueError, TypeError):
            return 50
