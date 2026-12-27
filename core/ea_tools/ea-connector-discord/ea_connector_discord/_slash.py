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
Native slash-command registration, synchronization, and handlers for Discord.
"""

from __future__ import annotations

import asyncio
import discord
import hashlib
import json
import os
import time
from encre.pluginapi.fs import makedirs
from encre.pluginapi.gateway import MessageEvent, MessageType
from pathlib import Path as _Path
from typing import Any, Dict, Optional
from ._common import (
    _DISCORD_COMMAND_SYNC_MUTATION_INTERVAL_SECONDS,
    _DISCORD_COMMAND_SYNC_POLICIES,
    _DISCORD_COMMAND_SYNC_STATE_FILENAME,
    _DISCORD_COMMAND_SYNC_STATE_SUBDIR,
    _DISCORD_MAX_APP_COMMANDS,
    atomic_json_write,
    logger,
)


class DiscordSlashMixin:
    """Slash-command registration, sync reconciliation, and handlers."""

    def _command_sync_state_path(self) -> _Path:
        """Return the on-disk path of the persisted slash-command sync state.

        Kept inside the profile's ``gateway/connectors/discord`` directory
        alongside the non-conversational tracker so it follows profile
        isolation.  The
        directory is created best-effort; a failure here only means the next
        sync cannot cache its fingerprint.

        Returns:
            _Path: Absolute path of ``discord_command_sync_state.json``.
        """
        from encre.pluginapi.system import get_data_dir

        directory = get_data_dir() / _DISCORD_COMMAND_SYNC_STATE_SUBDIR
        try:
            makedirs(directory)
        except Exception:
            pass
        return directory / _DISCORD_COMMAND_SYNC_STATE_FILENAME

    def _read_command_sync_state(self) -> dict:
        """Load the per-application sync state, tolerating any read failure.

        A missing, unreadable or malformed file yields ``{}``, which is the
        "never synced" state and therefore always safe: the caller simply
        performs a full sync instead of skipping one.

        Returns:
            dict: Mapped application id to sync record.
        """
        try:
            path = self._command_sync_state_path()
            if not path.exists():
                return {}
            from encre.pluginapi.system import read_json

            data = read_json(path, default=None)
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def _write_command_sync_state(self, state: dict) -> None:
        """Persist the sync state atomically and compactly.

        Written through :func:`atomic_json_write` with the smallest possible
        separators because the file is rewritten on every startup and its only
        consumers are this process's own helpers.

        Args:
            state: Mapping to persist.

        Returns:
            None.
        """
        atomic_json_write(
            self._command_sync_state_path(),
            state,
            indent=None,
            separators=(",", ":"),
        )

    def _command_sync_state_key(self, app_id: Any) -> str:
        """Return the state-map key for one Discord application id.

        Stringified so numeric ids and placeholder values share one namespace;
        ``None`` maps to ``"unknown"`` so a missing application id still gets a
        deterministic bucket instead of colliding with a real one.

        Returns:
            str: Key under which the sync record for *app_id* is stored.
        """
        return str(app_id or "unknown")

    def _desired_command_sync_fingerprint(self) -> str:
        """Hash the desired global command set into a stable fingerprint.

        Each command in the local tree is reduced to its canonical payload and
        the list is sorted by ``(type, name)`` before serialising, so the
        fingerprint is insensitive to registration order.  Comparing two
        fingerprints is therefore a cheap way to decide that nothing changed
        and no Discord mutation is needed at all.

        Returns:
            str: SHA-256 hex digest of the canonical desired command set.
        """
        tree = self._client.tree if self._client else None
        desired = []
        if tree is not None:
            desired = [self._canonicalize_app_command_payload(command.to_dict(tree)) for command in tree.get_commands()]
        desired.sort(key=lambda item: (item.get("type", 1), item.get("name", "")))
        payload = json.dumps(desired, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _command_sync_skip_reason(self, app_id: Any, fingerprint: str) -> Optional[str]:
        """Decide whether the next sync can be skipped, and why.

        Two skip conditions are honoured:

        * A pending ``retry_after_until`` from a previous 429.  Syncing again
          before Discord's clock allows it only burns the rate-limit bucket and
          delays the next genuine attempt, so the wait is surfaced to the
          operator as a reason instead of a silent no-op.
        * An identical fingerprint with a recorded successful sync.  The
          server-side command set is already correct, so every call to Discord
          can be avoided.

        Args:
            app_id: Discord application id whose state is consulted.
            fingerprint: Desired-set fingerprint computed for this startup.

        Returns:
            Optional[str]: Human-readable skip reason, or ``None`` when a sync
            should proceed.
        """
        entry = self._read_command_sync_state().get(self._command_sync_state_key(app_id))
        if not isinstance(entry, dict):
            return None
        now = time.time()
        retry_after_until = float(entry.get("retry_after_until") or 0)
        if retry_after_until > now:
            remaining = max(1, int(retry_after_until - now))
            return f"Discord asked us to wait before syncing slash commands; retry in {remaining}s"
        if entry.get("fingerprint") == fingerprint and entry.get("last_success_at"):
            return "same slash-command fingerprint already synced"
        return None

    def _record_command_sync_attempt(self, app_id: Any, fingerprint: str) -> None:
        """Record that a sync started, preserving any pending retry-after.

        Called immediately before the mutation loop so a crashed attempt is
        visible in the state file.  Existing keys are merged rather than
        replaced because a ``retry_after_until`` from an earlier rate limit
        must survive being overwritten by an attempt timestamp.

        Args:
            app_id: Discord application id being synced.
            fingerprint: Desired-set fingerprint for this attempt.

        Returns:
            None.
        """
        state = self._read_command_sync_state()
        state[self._command_sync_state_key(app_id)] = {
            **(
                state.get(self._command_sync_state_key(app_id)) if isinstance(state.get(self._command_sync_state_key(app_id)), dict) else {}
            ),
            "fingerprint": fingerprint,
            "last_attempt_at": time.time(),
        }
        self._write_command_sync_state(state)

    def _record_command_sync_rate_limit(self, app_id: Any, fingerprint: str, retry_after: float) -> None:
        """Persist Discord's retry-after so the next startup backs off.

        The clamp to at least one second keeps a fractional or zero value from
        being written as an effectively-immediate retry, which would turn a
        429 into a tight retry loop.

        Args:
            app_id: Discord application id that was rate limited.
            fingerprint: Desired-set fingerprint at the time of the limit.
            retry_after: Seconds Discord asked us to wait, already validated
                upstream.

        Returns:
            None.
        """
        retry_after = max(1.0, float(retry_after))
        state = self._read_command_sync_state()
        state[self._command_sync_state_key(app_id)] = {
            **(
                state.get(self._command_sync_state_key(app_id)) if isinstance(state.get(self._command_sync_state_key(app_id)), dict) else {}
            ),
            "fingerprint": fingerprint,
            "last_attempt_at": time.time(),
            "retry_after_until": time.time() + retry_after,
            "retry_after": retry_after,
        }
        self._write_command_sync_state(state)

    def _record_command_sync_success(self, app_id: Any, fingerprint: str, summary: dict) -> None:
        """Record a completed sync, clearing any pending retry-after.

        The record is replaced wholesale -- unlike
        :meth:`_record_command_sync_attempt` -- because a success means the
        previous wait window is over, and keeping ``retry_after_until`` would
        wrongly block the next startup.

        Args:
            app_id: Discord application id that was synced.
            fingerprint: Desired-set fingerprint that is now authoritative.
            summary: Per-operation counters returned by the safe sync pass.

        Returns:
            None.
        """
        state = self._read_command_sync_state()
        state[self._command_sync_state_key(app_id)] = {
            "fingerprint": fingerprint,
            "last_attempt_at": time.time(),
            "last_success_at": time.time(),
            "summary": summary,
        }
        self._write_command_sync_state(state)

    @staticmethod
    def _extract_discord_retry_after(exc: BaseException) -> Optional[float]:
        """Pull a retry-after delay off a Discord failure, if one is present.

        Checks the exception's own ``retry_after`` attribute first, then the
        ``Retry-After`` and ``X-RateLimit-Reset-After`` headers of an attached
        HTTP response.  Both spellings matter because discord.py exposes the
        delay on the exception for ``RateLimited`` and on the response headers
        for raw ``HTTPException``s.

        Values are clamped to at least one second so a zero or fractional
        value cannot produce a tight retry loop against a saturated bucket.

        Args:
            exc: Exception raised by a Discord REST call.

        Returns:
            Optional[float]: Seconds to wait before retrying, or ``None`` when
            no retry signal is available.
        """
        value = getattr(exc, "retry_after", None)
        if value is not None:
            try:
                return max(1.0, float(value))
            except (TypeError, ValueError):
                return None
        response = getattr(exc, "response", None)
        headers = getattr(response, "headers", None)
        if headers:
            for key in ("Retry-After", "X-RateLimit-Reset-After"):
                try:
                    raw = headers.get(key)
                except Exception:
                    raw = None
                if raw is None:
                    continue
                try:
                    return max(1.0, float(raw))
                except (TypeError, ValueError):
                    continue
        return None

    @staticmethod
    def _is_discord_rate_limit(exc: BaseException) -> bool:
        """True only for exceptions that look like Discord 429 rate limits.

        Narrower than ``hasattr(exc, 'retry_after')``: discord.py's own
        ``RateLimited`` exception and any HTTPException with status 429
        qualify. This prevents suppressing unrelated failures that happen
        to expose a ``retry_after`` attribute."""
        # discord.py emits RateLimited / HTTPException subclasses for 429s.
        # Guard with isinstance-of-class so a mocked ``discord`` module
        # (where attrs are MagicMocks, not types) doesn't trip isinstance.
        if discord is not None:
            for attr_name in ("RateLimited", "HTTPException"):
                cls = getattr(discord, attr_name, None)
                if not isinstance(cls, type):
                    continue
                if isinstance(exc, cls):
                    if attr_name == "RateLimited":
                        return True
                    status = getattr(exc, "status", None)
                    if status == 429:
                        return True
        # Fallback duck-type: something named like a rate-limit with a
        # numeric retry_after. Covers mocked clients in tests and exotic
        # transports, without swallowing arbitrary exceptions.
        name = type(exc).__name__.lower()
        if ("ratelimit" in name or "rate_limit" in name) and getattr(exc, "retry_after", None) is not None:
            return True
        response = getattr(exc, "response", None)
        status = getattr(response, "status", None) or getattr(response, "status_code", None)
        if status == 429:
            return True
        return False

    @staticmethod
    def _is_discord_unknown_interaction(exc: BaseException) -> bool:
        """True for Discord's expired interaction token error.

        Discord raises code 10062 ("Unknown interaction") when the 15-minute
        interaction token expires before the component callback runs, and some
        transports surface it as a 404 whose message contains "unknown
        interaction". Both forms are recognized here.

        Args:
            exc: Exception raised by a Discord interaction callback.

        Returns:
            bool: True when the exception is the expired-token error.
        """
        code = getattr(exc, "code", None)
        if code is None:
            data = getattr(exc, "data", None)
            if isinstance(data, dict):
                code = data.get("code")
        try:
            code = int(code)
        except (TypeError, ValueError):
            code = None

        status = getattr(exc, "status", None)
        response = getattr(exc, "response", None)
        if status is None and response is not None:
            status = getattr(response, "status", None) or getattr(response, "status_code", None)
        try:
            status = int(status)
        except (TypeError, ValueError):
            status = None

        message = str(exc).lower()
        return code == 10062 or (status == 404 and "unknown interaction" in message)

    def _command_sync_mutation_interval_seconds(self) -> float:
        """Return the pacing delay between consecutive command mutations.

        Kept as a method rather than read from the constant directly so tests
        can shorten the interval without patching module globals.

        Returns:
            float: Seconds to sleep between two command mutations.
        """
        return _DISCORD_COMMAND_SYNC_MUTATION_INTERVAL_SECONDS

    async def _sleep_between_command_sync_mutations(self) -> None:
        """Pace command mutations so the per-app bucket is not saturated.

        Discord's command-management rate-limit bucket is small; issuing many
        mutations back to back triggers a 429 that stalls the entire sync.  The
        delay is applied only between mutations, never before the first one, so
        a clean startup pays no extra latency.

        Returns:
            None.
        """
        interval = self._command_sync_mutation_interval_seconds()
        if interval > 0:
            await asyncio.sleep(interval)

    def _get_discord_command_sync_policy(self) -> str:
        """Return the slash-command sync policy for this startup.

        ``safe`` diffs against the live server state and mutates only what
        changed, ``bulk`` delegates to discord.py's tree sync, and ``off``
        skips syncing entirely.  An unrecognised value falls back to
        ``safe`` with a warning rather than failing the connection, because a
        typo in a sync policy should not prevent the gateway from coming up.

        Returns:
            str: One of the accepted policy names, always valid.
        """
        raw = str(os.getenv("DISCORD_COMMAND_SYNC_POLICY", "safe") or "").strip().lower()
        if raw in _DISCORD_COMMAND_SYNC_POLICIES:
            return raw
        if raw:
            logger.warning(
                "[%s] Invalid DISCORD_COMMAND_SYNC_POLICY=%r; falling back to 'safe'",
                self.name,
                raw,
            )
        return "safe"

    def _canonicalize_app_command_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Reduce command payloads to the semantic fields Encre manages.

        Drops transient fields such as ``id`` and ``version`` that differ
        between the local tree and the server-side copy, keeping only the
        fields the sync diff compares, so the resulting dict (and the
        fingerprint built from it) is stable across startups.

        Args:
            payload: Raw command payload dict from the local command tree.

        Returns:
            Dict[str, Any]: Canonical payload with only the compared fields.
        """
        contexts = payload.get("contexts")
        integration_types = payload.get("integration_types")
        return {
            "type": int(payload.get("type", 1) or 1),
            "name": str(payload.get("name", "") or ""),
            "description": str(payload.get("description", "") or ""),
            "default_member_permissions": self._normalize_permissions(payload.get("default_member_permissions")),
            "dm_permission": bool(payload.get("dm_permission", True)),
            "nsfw": bool(payload.get("nsfw", False)),
            "contexts": sorted(int(c) for c in contexts) if contexts else None,
            "integration_types": (sorted(int(i) for i in integration_types) if integration_types else None),
            "options": [self._canonicalize_app_command_option(item) for item in payload.get("options", []) or [] if isinstance(item, dict)],
        }

    @staticmethod
    def _normalize_permissions(value: Any) -> Optional[str]:
        """Discord emits default_member_permissions as str server-side but discord.py
        sets it as int locally. Normalize to str-or-None so the comparison is stable."""
        if value is None:
            return None
        return str(value)

    def _existing_command_to_payload(self, command: Any) -> Dict[str, Any]:
        """Build a canonical-ready dict from an AppCommand.

        discord.py's AppCommand.to_dict() does NOT include nsfw,
        dm_permission, or default_member_permissions (they live only on the
        attributes). Pull them from the attributes so the canonicalizer sees
        the real server-side values instead of defaults — otherwise any
        command using non-default permissions would diff on every startup.
        """
        payload = dict(command.to_dict())
        nsfw = getattr(command, "nsfw", None)
        if nsfw is not None:
            payload["nsfw"] = bool(nsfw)
        guild_only = getattr(command, "guild_only", None)
        if guild_only is not None:
            payload["dm_permission"] = not bool(guild_only)
        default_permissions = getattr(command, "default_member_permissions", None)
        if default_permissions is not None:
            payload["default_member_permissions"] = getattr(default_permissions, "value", default_permissions)
        return payload

    def _canonicalize_app_command_option(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Reduce one command option to the fields Encre manages.

        Mirrors :method:`_canonicalize_app_command_payload` recursively: only
        semantic option attributes are kept, non-dict entries are dropped, and
        ``choices`` are reduced to name/value pairs.  Nested sub-options are
        canonicalised with the same function, so arbitrarily deep option trees
        compare stably.

        Args:
            payload: Raw option payload from discord.py or from the local
                command tree.

        Returns:
            Dict[str, Any]: Canonical option payload suitable for hashing or
            diffing.
        """
        return {
            "type": int(payload.get("type", 0) or 0),
            "name": str(payload.get("name", "") or ""),
            "description": str(payload.get("description", "") or ""),
            "required": bool(payload.get("required", False)),
            "autocomplete": bool(payload.get("autocomplete", False)),
            "choices": [
                {
                    "name": str(choice.get("name", "") or ""),
                    "value": choice.get("value"),
                }
                for choice in payload.get("choices", []) or []
                if isinstance(choice, dict)
            ],
            "channel_types": list(payload.get("channel_types", []) or []),
            "min_value": payload.get("min_value"),
            "max_value": payload.get("max_value"),
            "min_length": payload.get("min_length"),
            "max_length": payload.get("max_length"),
            "options": [self._canonicalize_app_command_option(item) for item in payload.get("options", []) or [] if isinstance(item, dict)],
        }

    def _patchable_app_command_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Fields supported by discord.py's ``edit_global_command`` route.

        The edit route accepts a subset of the full payload; passing fields it
        does not support would raise. This reduces a canonical payload to that
        subset so an in-place edit is attempted only when the change is
        expressible as a patch, otherwise the command is recreated.

        Args:
            payload: Canonical command payload.

        Returns:
            Dict[str, Any]: Payload restricted to patchable fields.
        """
        canonical = self._canonicalize_app_command_payload(payload)
        return {
            "name": canonical["name"],
            "description": canonical["description"],
            "options": canonical["options"],
        }

    async def _safe_sync_slash_commands(self) -> Dict[str, int]:
        """Diff existing global commands and only mutate the commands that changed.

        Fetches the live global command set, canonicalizes both sides, and
        issues the smallest set of mutations: obsolete commands are deleted
        first (so the live total never exceeds Discord's 100-command cap),
        then unchanged commands are skipped, patchable differences are edited
        in place, and everything else is recreated. Every mutation is paced
        against the per-app rate-limit bucket.

        Returns:
            Dict[str, int]: Counters for ``total``, ``unchanged``, ``updated``,
            ``recreated``, ``created`` and ``deleted``.
        """
        if not self._client:
            return {
                "total": 0,
                "unchanged": 0,
                "updated": 0,
                "recreated": 0,
                "created": 0,
                "deleted": 0,
            }

        tree = self._client.tree
        app_id = getattr(self._client, "application_id", None) or getattr(getattr(self._client, "user", None), "id", None)
        if not app_id:
            raise RuntimeError("Discord application ID is unavailable for slash command sync")

        desired_payloads = [command.to_dict(tree) for command in tree.get_commands()]
        desired_by_key = {
            (int(payload.get("type", 1) or 1), str(payload.get("name", "") or "").lower()): payload for payload in desired_payloads
        }
        existing_commands = await tree.fetch_commands()
        existing_by_key = {
            (
                int(getattr(getattr(command, "type", None), "value", getattr(command, "type", 1)) or 1),
                str(command.name or "").lower(),
            ): command
            for command in existing_commands
        }

        unchanged = 0
        updated = 0
        recreated = 0
        created = 0
        deleted = 0
        http = self._client.http
        mutation_count = 0

        async def mutate(call, *args):
            """Issue one paced command mutation.

            The pacing sleep precedes every mutation except the first, so a
            clean initial sync pays no extra latency while a long diff is
            spread across Discord's per-app command bucket.

            Args:
                call: Awaitable factory to invoke for the mutation.
                *args: Positional arguments for *call*.

            Returns:
                Any: Whatever the Discord REST call returned.
            """
            nonlocal mutation_count
            if mutation_count:
                await self._sleep_between_command_sync_mutations()
            result = await call(*args)
            mutation_count += 1
            return result

        # Delete obsolete commands FIRST to stay under Discord's 100-command
        # limit. Discord rejects an upsert that would push the live total over
        # 100 (error 30032), which silently breaks ALL slash commands. If a new
        # command is created before the obsolete ones are removed, an app that
        # is already at the cap momentarily exceeds it and the whole sync fails.
        # Removing the no-longer-desired commands up front guarantees the live
        # total never rises above the cap mid-sync.
        obsolete_keys = set(existing_by_key.keys()) - set(desired_by_key.keys())
        for key in obsolete_keys:
            current = existing_by_key.pop(key)
            await mutate(http.delete_global_command, app_id, current.id)
            deleted += 1

        for key, desired in desired_by_key.items():
            current = existing_by_key.pop(key, None)
            if current is None:
                await mutate(http.upsert_global_command, app_id, desired)
                created += 1
                continue

            current_existing_payload = self._existing_command_to_payload(current)
            current_payload = self._canonicalize_app_command_payload(current_existing_payload)
            desired_payload = self._canonicalize_app_command_payload(desired)
            if current_payload == desired_payload:
                unchanged += 1
                continue

            if self._patchable_app_command_payload(current_existing_payload) == self._patchable_app_command_payload(desired):
                await mutate(http.delete_global_command, app_id, current.id)
                await mutate(http.upsert_global_command, app_id, desired)
                recreated += 1
                continue

            await mutate(http.edit_global_command, app_id, current.id, desired)
            updated += 1

        return {
            "total": len(desired_payloads),
            "unchanged": unchanged,
            "updated": updated,
            "recreated": recreated,
            "created": created,
            "deleted": deleted,
        }

    async def _run_simple_slash(
        self,
        interaction: discord.Interaction,
        command_text: str,
        followup_msg: str | None = None,
    ) -> None:
        """Common handler for simple slash commands that dispatch a command string.

        Defers the interaction (shows "thinking..."), dispatches the command,
        then cleans up the deferred response.  If *followup_msg* is provided
        the "thinking..." indicator is replaced with that text; otherwise it
        is deleted so the channel isn't cluttered.
        """
        # Log the invoker so ghost-command reports can be triaged.  Discord
        # native slash invocations are always user-initiated (no bot can fire
        # them), but mobile autocomplete / keyboard shortcuts / other users
        # in the same channel are easy to miss in post-mortems.
        try:
            _user = interaction.user
            _chan_id = getattr(interaction.channel, "id", None) or getattr(interaction, "channel_id", None)
            logger.info(
                "[Discord] slash '%s' invoked by user=%s id=%s channel=%s guild=%s",
                command_text,
                getattr(_user, "name", "?"),
                getattr(_user, "id", "?"),
                _chan_id,
                getattr(interaction, "guild_id", None),
            )
        except Exception:
            pass  # logging must never block command dispatch

        # Auth gate — must run before defer() so an ephemeral rejection can
        # be delivered on the still-unresponded interaction.
        if not await self._check_slash_authorization(interaction, command_text):
            return

        deferred_response = False
        try:
            await interaction.response.defer(ephemeral=True)
            deferred_response = True
        except Exception as e:
            if not self._is_discord_unknown_interaction(e):
                raise
            logger.warning(
                "[Discord] slash %s: interaction expired before defer. Executing command anyway, skipping interaction followup.",
                command_text,
            )
        event = self._build_slash_event(interaction, command_text)
        await self.handle_message(event)
        if not deferred_response:
            return
        try:
            if followup_msg:
                await interaction.edit_original_response(content=followup_msg)
            else:
                await interaction.delete_original_response()
        except Exception as e:
            logger.debug("Discord interaction cleanup failed: %s", e)

    def _register_slash_commands(self) -> None:
        """Register Discord slash commands on the command tree."""
        if not self._client:
            return

        tree = self._client.tree

        @tree.command(name="new", description="Start a new conversation")
        async def slash_new(interaction: discord.Interaction):
            """Start a brand new conversation."""
            await self._run_simple_slash(interaction, "/reset", "New conversation started~")

        @tree.command(name="reset", description="Reset your Encre session")
        async def slash_reset(interaction: discord.Interaction):
            """Reset the current session state."""
            await self._run_simple_slash(interaction, "/reset", "Session reset~")

        @tree.command(name="model", description="Show or change the model")
        @discord.app_commands.describe(name="Model name (e.g. anthropic/claude-sonnet-4). Leave empty to see current.")
        async def slash_model(interaction: discord.Interaction, name: str = ""):
            """Show the active model, or switch to a named one."""
            await self._run_simple_slash(interaction, f"/model {name}".strip())

        @tree.command(name="reasoning", description="Show/change reasoning effort, or toggle showing it")
        @discord.app_commands.describe(effort="Pick a level, reset the override, or show/hide reasoning. Leave empty to see current.")
        @discord.app_commands.choices(
            effort=[
                # Effort levels and the reset/show/hide subcommands all arrive on the
                # gateway's single `/reasoning <arg>` handler. Discord's native UI has
                # no subcommand affordance for a free-text field (it just funnels the
                # user into the `effort` box), so expose every accepted value as an
                # explicit choice. --global persistence stays reachable by typing the
                # command as plain text.
                discord.app_commands.Choice(name="none — disable reasoning", value="none"),
                discord.app_commands.Choice(name="minimal", value="minimal"),
                discord.app_commands.Choice(name="low", value="low"),
                discord.app_commands.Choice(name="medium", value="medium"),
                discord.app_commands.Choice(name="high", value="high"),
                discord.app_commands.Choice(name="xhigh", value="xhigh"),
                discord.app_commands.Choice(name="max", value="max"),
                discord.app_commands.Choice(name="ultra — maximum reasoning", value="ultra"),
                discord.app_commands.Choice(name="reset — clear this session's override", value="reset"),
                discord.app_commands.Choice(name="show — reveal reasoning in replies", value="show"),
                discord.app_commands.Choice(name="hide — hide reasoning from replies", value="hide"),
            ]
        )
        async def slash_reasoning(interaction: discord.Interaction, effort: str = ""):
            """Change reasoning effort or reveal/hide reasoning in replies."""
            await self._run_simple_slash(interaction, f"/reasoning {effort}".strip())

        @tree.command(name="personality", description="Set a personality")
        @discord.app_commands.describe(name="Personality name. Leave empty to list available.")
        async def slash_personality(interaction: discord.Interaction, name: str = ""):
            """Set a personality, or list the available ones."""
            await self._run_simple_slash(interaction, f"/personality {name}".strip())

        @tree.command(name="retry", description="Retry your last message")
        async def slash_retry(interaction: discord.Interaction):
            """Re-send the most recent message for a fresh answer."""
            await self._run_simple_slash(interaction, "/retry", "Retrying~")

        @tree.command(name="undo", description="Remove the last exchange")
        async def slash_undo(interaction: discord.Interaction):
            """Remove the last exchange from the conversation."""
            await self._run_simple_slash(interaction, "/undo")

        @tree.command(name="status", description="Show Encre session status")
        async def slash_status(interaction: discord.Interaction):
            """Show the current session status."""
            await self._run_simple_slash(interaction, "/status", "Status sent~")

        @tree.command(name="sethome", description="Set this chat as the home channel")
        async def slash_sethome(interaction: discord.Interaction):
            """Mark this channel as the agent's home channel."""
            await self._run_simple_slash(interaction, "/sethome")

        @tree.command(name="stop", description="Stop the running Encre agent")
        async def slash_stop(interaction: discord.Interaction):
            """Interrupt the currently running agent turn."""
            await self._run_simple_slash(interaction, "/stop", "Stop requested~")

        @tree.command(name="steer", description="Inject a message after the next tool call (no interrupt)")
        @discord.app_commands.describe(prompt="Text to inject into the agent's next tool result")
        async def slash_steer(interaction: discord.Interaction, prompt: str):
            """Append guidance for the next tool result without interrupting."""
            await self._run_simple_slash(interaction, f"/steer {prompt}".strip())

        @tree.command(name="compress", description="Compress conversation context")
        async def slash_compress(interaction: discord.Interaction):
            """Compress the conversation context to free tokens."""
            await self._run_simple_slash(interaction, "/compress")

        @tree.command(name="title", description="Set or show the session title")
        @discord.app_commands.describe(name="Session title. Leave empty to show current.")
        async def slash_title(interaction: discord.Interaction, name: str = ""):
            """Show the session title, or set a new one."""
            await self._run_simple_slash(interaction, f"/title {name}".strip())

        @tree.command(name="resume", description="Resume a previously-named session")
        @discord.app_commands.describe(name="Session name to resume. Leave empty to list sessions.")
        async def slash_resume(interaction: discord.Interaction, name: str = ""):
            """Resume a named session, or list resumable sessions."""
            await self._run_simple_slash(interaction, f"/resume {name}".strip())

        @tree.command(name="usage", description="Show token usage for this session")
        async def slash_usage(interaction: discord.Interaction):
            """Show token usage for the current session."""
            await self._run_simple_slash(interaction, "/usage")

        @tree.command(name="help", description="Show available commands")
        async def slash_help(interaction: discord.Interaction):
            """List the commands available on Discord."""
            await self._run_simple_slash(interaction, "/help")

        @tree.command(name="insights", description="Show usage insights and analytics")
        @discord.app_commands.describe(days="Number of days to analyze (default: 7)")
        async def slash_insights(interaction: discord.Interaction, days: int = 7):
            """Show usage analytics for the requested number of days."""
            await self._run_simple_slash(interaction, f"/insights {days}")

        @tree.command(name="reload-mcp", description="Reload MCP servers from config")
        async def slash_reload_mcp(interaction: discord.Interaction):
            """Re-read MCP server configuration from disk."""
            await self._run_simple_slash(interaction, "/reload-mcp")

        @tree.command(name="reload-skills", description="Re-scan skills directory for new or removed skills")
        async def slash_reload_skills(interaction: discord.Interaction):
            """Re-scan the skills directory for added or removed skills."""
            await self._run_simple_slash(interaction, "/reload-skills")

        @tree.command(name="voice", description="Toggle voice reply mode")
        @discord.app_commands.describe(mode="Voice mode: join, channel, leave, on, tts, off, or status")
        @discord.app_commands.choices(
            mode=[
                # `join` and `channel` both route to _handle_voice_channel_join in
                # gateway/run.py — expose both in the slash UI so autocomplete
                # matches what the docs advertise and what the runner accepts when
                # the command is typed as plain text.
                discord.app_commands.Choice(name="join — join your voice channel", value="join"),
                discord.app_commands.Choice(name="channel — join your voice channel (alias)", value="channel"),
                discord.app_commands.Choice(name="leave — leave voice channel", value="leave"),
                discord.app_commands.Choice(name="on — voice reply to voice messages", value="on"),
                discord.app_commands.Choice(name="tts — voice reply to all messages", value="tts"),
                discord.app_commands.Choice(name="off — text only", value="off"),
                discord.app_commands.Choice(name="status — show current mode", value="status"),
            ]
        )
        async def slash_voice(interaction: discord.Interaction, mode: str = ""):
            """Join/leave voice or switch between voice and text reply modes."""
            await self._run_simple_slash(interaction, f"/voice {mode}".strip())

        @tree.command(name="update", description="Update Encre Agent to the latest version")
        async def slash_update(interaction: discord.Interaction):
            """Upgrade the agent to the newest release."""
            await self._run_simple_slash(interaction, "/update", "Update initiated~")

        @tree.command(name="restart", description="Gracefully restart the Encre gateway")
        async def slash_restart(interaction: discord.Interaction):
            """Restart the gateway process cleanly."""
            await self._run_simple_slash(interaction, "/restart", "Restart requested~")

        @tree.command(name="approve", description="Approve a pending dangerous command")
        @discord.app_commands.describe(scope="Optional: 'all', 'session', 'always', 'all session', 'all always'")
        async def slash_approve(interaction: discord.Interaction, scope: str = ""):
            """Approve a queued dangerous command, optionally for a scope."""
            await self._run_simple_slash(interaction, f"/approve {scope}".strip())

        @tree.command(name="deny", description="Deny a pending dangerous command")
        @discord.app_commands.describe(scope="Optional: 'all' to deny all pending commands")
        async def slash_deny(interaction: discord.Interaction, scope: str = ""):
            """Deny a queued dangerous command, optionally every pending one."""
            await self._run_simple_slash(interaction, f"/deny {scope}".strip())

        @tree.command(name="thread", description="Create a new thread and start an Encre session in it")
        @discord.app_commands.describe(
            name="Thread name",
            message="Optional first message to send to Encre in the thread",
            auto_archive_duration="Auto-archive in minutes (60, 1440, 4320, 10080)",
        )
        async def slash_thread(
            interaction: discord.Interaction,
            name: str,
            message: str = "",
            auto_archive_duration: int = 1440,
        ):
            """Open a new thread and run a session inside it."""
            # defer() is performed inside the handler *after* the auth gate
            # so a rejected invoker can receive an ephemeral rejection.
            await self._handle_thread_create_slash(interaction, name, message, auto_archive_duration)

        @tree.command(name="queue", description="Queue a prompt for the next turn (doesn't interrupt)")
        @discord.app_commands.describe(prompt="The prompt to queue")
        async def slash_queue(interaction: discord.Interaction, prompt: str):
            """Stash a prompt for the next turn without interrupting the current one."""
            await self._run_simple_slash(interaction, f"/queue {prompt}", "Queued for the next turn.")

        @tree.command(name="background", description="Run a prompt in the background")
        @discord.app_commands.describe(prompt="The prompt to run in the background")
        async def slash_background(interaction: discord.Interaction, prompt: str):
            """Run a prompt on a background job instead of blocking the chat."""
            await self._run_simple_slash(interaction, f"/background {prompt}", "Background task started~")

        # ── Auto-register any gateway-available commands not yet on the tree ──
        # This ensures new commands added to COMMAND_REGISTRY in
        # encre/commands.py automatically appear as Discord slash
        # commands without needing a manual entry here.
        def _build_auto_slash_command(_name: str, _description: str, _args_hint: str = ""):
            """Build a discord.app_commands.Command that proxies to _run_simple_slash."""
            discord_name = _name.lower()[:32]
            desc = (_description or f"Run /{_name}")[:100]
            has_args = bool(_args_hint)

            if has_args:

                def _make_args_handler(__name: str, __hint: str):
                    """Build a command callback that forwards one args string."""

                    @discord.app_commands.describe(args=f"Arguments: {__hint}"[:100])
                    async def _handler(interaction: discord.Interaction, args: str = ""):
                        """Forward the interaction to the gateway command with its args."""
                        await self._run_simple_slash(interaction, f"/{__name} {args}".strip())

                    _handler.__name__ = f"auto_slash_{__name.replace('-', '_')}"
                    return _handler

                handler = _make_args_handler(_name, _args_hint)
            else:

                def _make_simple_handler(__name: str):
                    """Build a command callback that takes no arguments."""

                    async def _handler(interaction: discord.Interaction):
                        """Forward the interaction to the gateway command as-is."""
                        await self._run_simple_slash(interaction, f"/{__name}")

                    _handler.__name__ = f"auto_slash_{__name.replace('-', '_')}"
                    return _handler

                handler = _make_simple_handler(_name)

            return discord.app_commands.Command(
                name=discord_name,
                description=desc,
                callback=handler,
            )

        already_registered: set[str] = set()
        # Native commands above are registered first and are the highest
        # priority, so they always survive the 100-command cap. Reserve one
        # slot for the consolidated ``/skill`` group registered further below.
        slot_cap = _DISCORD_MAX_APP_COMMANDS - 1
        dropped_over_cap = 0
        try:
            COMMAND_REGISTRY = {}
            _is_gateway_available = False
            _resolve_config_gates = lambda x: []

            try:
                already_registered = {cmd.name for cmd in tree.get_commands()}
            except Exception:
                pass

            config_overrides = _resolve_config_gates()

            for cmd_def in COMMAND_REGISTRY:
                if not _is_gateway_available(cmd_def, config_overrides):
                    continue
                # Discord command names: lowercase, hyphens OK, max 32 chars.
                discord_name = cmd_def.name.lower()[:32]
                if discord_name in already_registered:
                    continue
                if len(already_registered) >= slot_cap:
                    dropped_over_cap += 1
                    continue
                auto_cmd = _build_auto_slash_command(
                    cmd_def.name,
                    cmd_def.description,
                    cmd_def.args_hint,
                )
                try:
                    tree.add_command(auto_cmd)
                    already_registered.add(discord_name)
                except Exception:
                    # Silently skip commands that fail registration (e.g.
                    # name conflict with a subcommand group).
                    pass

            logger.debug(
                "Discord auto-registered %d commands from COMMAND_REGISTRY",
                len(already_registered),
            )
        except Exception as e:
            logger.warning("Discord auto-register from COMMAND_REGISTRY failed: %s", e)

        # ── Plugin-registered slash commands ──
        # Plugins register via PluginContext.register_command(); we mirror
        # those into Discord's native slash picker so users get the same
        # autocomplete UX as for built-in commands. No per-platform plugin
        # API needed — plugin commands are platform-agnostic.
        try:
            _iter_plugin_command_entries = lambda: []

            for plugin_name, plugin_desc, plugin_args_hint in _iter_plugin_command_entries():
                discord_name = plugin_name.lower()[:32]
                if discord_name in already_registered:
                    continue
                if len(already_registered) >= slot_cap:
                    dropped_over_cap += 1
                    continue
                auto_cmd = _build_auto_slash_command(
                    plugin_name,
                    plugin_desc,
                    plugin_args_hint,
                )
                try:
                    tree.add_command(auto_cmd)
                    already_registered.add(discord_name)
                except Exception:
                    # Silently skip commands that fail registration (e.g.
                    # name conflict with a subcommand group).
                    pass
        except Exception as e:
            logger.warning("Discord auto-register from plugin commands failed: %s", e)

        # Register skills under a single /skill command group with category
        # subcommand groups.  This uses 1 top-level slot instead of N,
        # supporting up to 25 categories × 25 skills = 625 skills.
        self._register_skill_group(tree)

        if dropped_over_cap:
            # Staying under the cap keeps the whole sync succeeding; without
            # this guard a single over-limit command makes Discord reject the
            # entire batch (error 30032), breaking every slash command.
            logger.warning(
                "[%s] Reached Discord's limit of %d slash commands; skipped %d "
                "lower-priority command(s) to keep the command sync working. "
                "Disable slash commands you don't need or trim installed plugins "
                "to surface them all.",
                self.name,
                _DISCORD_MAX_APP_COMMANDS,
                dropped_over_cap,
            )

        # Optional defense-in-depth: hide every slash command from non-admin
        # guild members in Discord's slash picker. Server-side authorization
        # (``_check_slash_authorization``) is the actual gate; this is purely
        # UX so users don't see commands they can't invoke. Off by default
        # to preserve the slash UX for deployments that intentionally allow
        # everyone in the guild.
        if os.getenv("DISCORD_HIDE_SLASH_COMMANDS", "false").strip().lower() in {
            "true",
            "1",
            "yes",
            "on",
        }:
            self._apply_owner_only_visibility(tree)

    def _apply_owner_only_visibility(self, tree) -> None:
        """Set default_member_permissions=0 on every registered slash command.

        Discord interprets ``Permissions(0)`` as "requires no permissions",
        which paradoxically means the command is hidden from every guild
        member except those with the Administrator permission. Server admins
        can re-grant per user/role via Server Settings → Integrations →
        <bot> → Permissions.

        Authoritative gate is ``_check_slash_authorization`` on every
        invocation, which catches stale clients, role grants made by
        mistake, and direct API calls bypassing Discord's UI hide.
        """
        try:
            no_perms = discord.Permissions(0)
        except Exception as e:
            logger.warning(
                "[Discord] _apply_owner_only_visibility: cannot build Permissions(0): %s",
                e,
            )
            return
        applied = 0
        for cmd in tree.get_commands():
            try:
                cmd.default_permissions = no_perms
                applied += 1
            except Exception as e:
                logger.debug(
                    "[Discord] Could not set default_permissions on %r: %s",
                    getattr(cmd, "name", "?"),
                    e,
                )
        logger.info(
            "[Discord] Hid %d slash command(s) from non-admin guild members (opt-in defense in depth via DISCORD_HIDE_SLASH_COMMANDS).",
            applied,
        )

    def _register_skill_group(self, tree) -> None:
        """Register a single ``/skill`` command with autocomplete on the name.

        Discord enforces an ~8000-byte per-command payload limit. The older
        nested layout (``/skill <category> <name>``) registered one giant
        command whose serialized payload grew linearly with the skill
        catalog — with the default ~75 skills the payload was ~14 KB and
        ``tree.sync()`` rejected the entire slash-command batch (issues
        #11321, #10259, #11385, #10261, #10214).

        Autocomplete options are fetched dynamically by Discord when the
        user types — they do NOT count against the per-command registration
        budget. So we register ONE flat ``/skill`` command with
        ``name: str`` (autocompleted) and ``args: str = ""``. This scales
        to thousands of skills with no size math, no splitting, and no
        hidden skills. The slash picker also becomes more discoverable —
        Discord live-filters by the user's typed prefix against both the
        skill name and its description.

        The entries list and lookup dict are stored on ``self`` rather
        than captured in closure variables so :meth:`refresh_skill_group`
        can repopulate them when the user runs ``/reload-skills`` without
        needing to touch the Discord slash-command tree or trigger a
        ``tree.sync()`` call.
        """
        try:
            existing_names = set()
            try:
                existing_names = {cmd.name for cmd in tree.get_commands()}
            except Exception:
                pass

            # Populate the instance-level entries/lookup so the
            # autocomplete + handler callbacks below always read the
            # freshest state. refresh_skill_group() re-runs the same
            # collector and mutates these two attributes in place.
            self._skill_entries: list[tuple[str, str, str]] = []
            self._skill_lookup: dict[str, tuple[str, str]] = {}
            self._skill_group_reserved_names: set[str] = set(existing_names)
            self._refresh_skill_catalog_state()

            if not self._skill_entries:
                return

            async def _autocomplete_name(
                interaction: "discord.Interaction",
                current: str,
            ) -> list:
                """Filter skills by the user's typed prefix.

                Matches both the skill name and its description so
                "/skill pdf" surfaces skills whose description mentions
                PDFs even if the name doesn't. Discord caps this list at
                25 entries per query.

                Authorization: a quiet pre-check evaluates the slash
                allowlists and returns ``[]`` for unauthorized users so
                the installed skill catalog is not leaked to anyone who
                can see the command in the picker. Returning a generic
                empty list here is intentional — sending a per-keystroke
                ephemeral rejection would produce a barrage of error
                popups during typing.

                Reads ``self._skill_entries`` so a ``/reload-skills`` run
                since process start shows up on the very next keystroke.
                """
                try:
                    allowed, _reason = self._evaluate_slash_authorization(interaction)
                except Exception:
                    # Defensive: never raise from autocomplete. Fail
                    # closed by returning an empty suggestion list.
                    return []
                if not allowed:
                    return []
                q = (current or "").strip().lower()
                choices: list = []
                for name, desc, _key in self._skill_entries:
                    if not q or q in name.lower() or (desc and q in desc.lower()):
                        if desc:
                            label = f"{name} — {desc}"
                        else:
                            label = name
                        # Discord's Choice.name is capped at 100 chars.
                        if len(label) > 100:
                            label = label[:97] + "..."
                        choices.append(discord.app_commands.Choice(name=label, value=name))
                        if len(choices) >= 25:
                            break
                return choices

            @discord.app_commands.describe(
                name="Which skill to run",
                args="Optional arguments for the skill",
            )
            @discord.app_commands.autocomplete(name=_autocomplete_name)
            async def _skill_handler(
                interaction: "discord.Interaction",
                name: str,
                args: str = "",
            ):
                """Run an Encre skill picked from the /skill autocomplete list."""
                # Authorize BEFORE any skill lookup so that known and
                # unknown skill names produce identical rejections for
                # unauthorized users (no probing the installed catalog
                # via "Unknown skill: <name>" responses).
                if not await self._check_slash_authorization(interaction, "/skill"):
                    return
                entry = self._skill_lookup.get(name)
                if not entry:
                    await interaction.response.send_message(
                        f"Unknown skill: `{name}`. Start typing for autocomplete suggestions.",
                        ephemeral=True,
                    )
                    return
                _desc, cmd_key = entry
                await self._run_simple_slash(interaction, f"{cmd_key} {args}".strip())

            cmd = discord.app_commands.Command(
                name="skill",
                description="Run an Encre skill",
                callback=_skill_handler,
            )
            tree.add_command(cmd)

            logger.info(
                "[%s] Registered /skill command with %d skill(s) via autocomplete",
                self.name,
                len(self._skill_entries),
            )
            if self._skill_group_hidden_count:
                logger.info(
                    "[%s] %d skill(s) filtered out of /skill (name clamp / reserved)",
                    self.name,
                    self._skill_group_hidden_count,
                )
        except Exception as exc:
            logger.warning("[%s] Failed to register /skill command: %s", self.name, exc)

    def _refresh_skill_catalog_state(self) -> None:
        """Re-scan disk for skills and repopulate ``self._skill_entries``.

        Called once from :meth:`_register_skill_group` at startup and
        again from :meth:`refresh_skill_group` whenever the user runs
        ``/reload-skills``. No Discord API calls are made — autocomplete
        and the handler both read from these instance attributes
        directly, so an in-place mutation is sufficient.
        """
        discord_skill_commands_by_category = lambda: {}

        reserved = getattr(self, "_skill_group_reserved_names", set())
        categories, uncategorized, hidden = discord_skill_commands_by_category(
            reserved_names=set(reserved),
        )
        entries: list[tuple[str, str, str]] = list(uncategorized)
        for cat_skills in categories.values():
            entries.extend(cat_skills)
        # Stable alphabetical order so the autocomplete suggestion
        # list is predictable across restarts.
        entries.sort(key=lambda t: t[0])

        self._skill_entries = entries
        self._skill_lookup = {n: (d, k) for n, d, k in entries}
        self._skill_group_hidden_count = hidden

    def refresh_skill_group(self) -> tuple[int, int]:
        """Rescan skills and update the live ``/skill`` autocomplete state.

        Invoked by :meth:`encre.gateway.run.GatewayOrchestrator._handle_reload_skills_command`
        after the in-process skill-command registry has been refreshed. Without this call, the
        ``/skill`` autocomplete dropdown keeps showing the list captured
        at process start — new skills stay invisible and deleted skills
        return an "Unknown skill" error when clicked.

        Because autocomplete options are fetched dynamically by Discord,
        we only need to mutate the entries/lookup attributes read by the
        callbacks — no ``tree.sync()`` is required.

        Returns ``(new_count, hidden_count)``.
        """
        try:
            self._refresh_skill_catalog_state()
        except Exception as exc:
            logger.warning(
                "[%s] Failed to refresh /skill autocomplete after reload: %s",
                self.name,
                exc,
            )
            return (len(getattr(self, "_skill_entries", [])), 0)
        logger.info(
            "[%s] Refreshed /skill autocomplete: %d skill(s) available (%d filtered)",
            self.name,
            len(self._skill_entries),
            self._skill_group_hidden_count,
        )
        return (len(self._skill_entries), self._skill_group_hidden_count)

    def _build_slash_event(self, interaction: discord.Interaction, text: str) -> MessageEvent:
        """Build a MessageEvent from a Discord slash command interaction."""
        is_dm = isinstance(interaction.channel, discord.DMChannel)
        is_thread = isinstance(interaction.channel, discord.Thread)
        thread_id = None

        if is_dm:
            chat_type = "dm"
        elif is_thread:
            chat_type = "thread"
            thread_id = str(interaction.channel_id)
        else:
            chat_type = "group"

        chat_name = ""
        if not is_dm and hasattr(interaction.channel, "name"):
            chat_name = interaction.channel.name
            if hasattr(interaction.channel, "guild") and interaction.channel.guild:
                chat_name = f"{interaction.channel.guild.name} / #{chat_name}"

        # Get channel topic (if available).
        # For forum threads, inherit the parent forum's topic.
        chat_topic = self._get_effective_topic(interaction.channel, is_thread=is_thread)

        source = self.build_source(
            chat_id=str(interaction.channel_id),
            chat_name=chat_name,
            chat_type=chat_type,
            user_id=str(interaction.user.id),
            user_name=interaction.user.display_name,
            thread_id=thread_id,
            chat_topic=chat_topic,
        )

        msg_type = MessageType.COMMAND if text.startswith("/") else MessageType.TEXT
        channel_id = str(interaction.channel_id)
        parent_id = str(getattr(getattr(interaction, "channel", None), "parent_id", "") or "")
        return MessageEvent(
            text=text,
            message_type=msg_type,
            source=source,
            raw_message=interaction,
            channel_prompt=self._resolve_channel_prompt(channel_id, parent_id or None),
        )

    async def _handle_thread_create_slash(
        self,
        interaction: discord.Interaction,
        name: str,
        message: str = "",
        auto_archive_duration: int = 1440,
    ) -> None:
        """Create a Discord thread from a slash command and start a session in it."""
        if not await self._check_slash_authorization(interaction, "/thread"):
            return
        deferred_response = False
        try:
            await interaction.response.defer(ephemeral=True)
            deferred_response = True
        except Exception as e:
            if not self._is_discord_unknown_interaction(e):
                raise
            logger.warning(
                "[Discord] /thread: interaction expired before defer. Creating the thread anyway, skipping interaction followups.",
            )
        result = await self._create_thread(
            interaction,
            name=name,
            message=message,
            auto_archive_duration=auto_archive_duration,
        )

        if not result.get("success"):
            error = result.get("error", "unknown error")
            if deferred_response:
                await interaction.followup.send(f"Failed to create thread: {error}", ephemeral=True)
            return

        thread_id = result.get("thread_id")
        thread_name = result.get("thread_name") or name

        # Tell the user where the thread is
        link = f"<#{thread_id}>" if thread_id else f"**{thread_name}**"
        if deferred_response:
            await interaction.followup.send(f"Created thread {link}", ephemeral=True)

        # Track thread participation so follow-ups don't require @mention
        if thread_id:
            self._threads.mark(thread_id)

        # If a message was provided, kick off a new Encre session in the thread
        starter = (message or "").strip()
        if starter and thread_id:
            await self._dispatch_thread_session(interaction, thread_id, thread_name, starter)

    async def _dispatch_thread_session(
        self,
        interaction: discord.Interaction,
        thread_id: str,
        thread_name: str,
        text: str,
    ) -> None:
        """Build a MessageEvent pointing at a thread and send it through handle_message."""
        guild_name = ""
        if hasattr(interaction, "guild") and interaction.guild:
            guild_name = interaction.guild.name

        chat_name = f"{guild_name} / {thread_name}" if guild_name else thread_name

        # Inherit forum topic when the thread was created inside a forum channel.
        _chan = getattr(interaction, "channel", None)
        chat_topic = self._get_effective_topic(_chan, is_thread=True) if _chan else None

        source = self.build_source(
            chat_id=thread_id,
            chat_name=chat_name,
            chat_type="thread",
            user_id=str(interaction.user.id),
            user_name=interaction.user.display_name,
            thread_id=thread_id,
            chat_topic=chat_topic,
        )

        _parent_channel = self._thread_parent_channel(getattr(interaction, "channel", None))
        _parent_id = str(getattr(_parent_channel, "id", "") or "")
        _skills = self._resolve_channel_skills(thread_id, _parent_id or None)
        _channel_prompt = self._resolve_channel_prompt(thread_id, _parent_id or None)
        event = MessageEvent(
            text=text,
            message_type=MessageType.TEXT,
            source=source,
            raw_message=interaction,
            auto_skill=_skills,
            channel_prompt=_channel_prompt,
        )
        await self.handle_message(event)
