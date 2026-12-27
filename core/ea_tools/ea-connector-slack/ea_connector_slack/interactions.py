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

"""Approval prompts, slash commands and Block Kit interaction mixin for ``SlackAdapter``."""

import logging
import os
import re
import time
from typing import Any, Dict, Optional

from encre.pluginapi import Platform
from encre.pluginapi.gateway import MessageEvent, MessageType, SendResult

from encre_agent.gateway.platforms.connector_common import (
    build_section_context_blocks,
    map_approval_action,
    map_slash_confirm_action,
    truncate_text_preview,
)

from .common import _slash_user_id

logger = logging.getLogger(__name__)


class _SlackInteractionsMixin:
    """Slash-command, approval and Block Kit action handling for ``SlackAdapter``."""

    def _exec_approval_connection_error(self) -> Optional[str]:
        return None if self._app else "Not connected"

    async def _send_exec_approval_prompt(
        self,
        *,
        chat_id: str,
        command: str,
        session_key: str,
        description: str,
        metadata: Optional[Dict[str, Any]],
        choices: list[str],
        allow_permanent: bool,
        smart_denied: bool,
    ) -> SendResult:
        """Send a Block Kit approval prompt with interactive buttons."""
        thread_ts = self._resolve_thread_ts(None, metadata)

        # Slack hard-caps a section block's text at 3000 chars; budget the
        # preview against the fixed header/reason so execute_code approvals
        # cannot push the block over the limit.
        header = ":warning: *Command Approval Required*\n"
        if smart_denied:
            header += "*Smart DENY:* owner override applies to this one operation only.\n"
        reason = f"Reason: {description[:500]}"
        budget = 3000 - len(header) - len(reason) - len("``````\n") - len("...")
        cmd_preview = truncate_text_preview(command, budget)

        action_specs = {
            "once": ("Allow Once", "encre_approve_once", "primary"),
            "session": ("Allow Session", "encre_approve_session", None),
            "always": ("Always Allow", "encre_approve_always", None),
            "deny": ("Deny", "encre_deny", "danger"),
        }
        actions = []
        for key in choices:
            text_label, action_id, style = action_specs[key]
            button: Dict[str, Any] = {
                "type": "button",
                "text": {"type": "plain_text", "text": text_label},
            }
            if style is not None:
                button["style"] = style
            button["action_id"] = action_id
            button["value"] = session_key
            actions.append(button)
        blocks = [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"{header}```{cmd_preview}```\n{reason}",
                },
            },
            {"type": "actions", "elements": actions},
        ]

        kwargs: Dict[str, Any] = {
            "channel": chat_id,
            "text": f"⚠️ Command approval required: {cmd_preview[:100]}",
            "blocks": blocks,
        }
        if thread_ts:
            kwargs["thread_ts"] = thread_ts

        result = await self._get_client(chat_id, team_id=self._metadata_team_id(metadata)).chat_postMessage(**kwargs)
        msg_ts = result.get("ts", "")
        if msg_ts:
            self._approval_resolved[msg_ts] = False

        return SendResult(success=True, message_id=msg_ts, raw=result)

    async def send_slash_confirm(
        self,
        chat_id: str,
        title: str,
        message: str,
        session_key: str,
        confirm_id: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a Block Kit three-option slash-command confirmation prompt."""
        if not self._app:
            return SendResult(success=False, error="Not connected")

        try:
            thread_ts = self._resolve_thread_ts(None, metadata)
            # Apply the same 3000-char section-block cap as send_exec_approval:
            # budget the body against the rendered title so the wrapper never
            # pushes the block over the limit (overflow -> invalid_blocks ->
            # the buttons vanish).
            _title = (title or "Confirm")[:150]
            budget = 3000 - len(f"*{_title}*\n\n") - len("...")
            body = message[:budget] + "..." if len(message) > budget else message
            # Pack session_key and confirm_id into the button value so the
            # callback handler can resolve them without extra bookkeeping.
            value = f"{session_key}|{confirm_id}"

            blocks = [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*{_title}*\n\n{body}",
                    },
                },
                {
                    "type": "actions",
                    "elements": [
                        {
                            "type": "button",
                            "text": {"type": "plain_text", "text": "Approve Once"},
                            "style": "primary",
                            "action_id": "encre_confirm_once",
                            "value": value,
                        },
                        {
                            "type": "button",
                            "text": {"type": "plain_text", "text": "Always Approve"},
                            "action_id": "encre_confirm_always",
                            "value": value,
                        },
                        {
                            "type": "button",
                            "text": {"type": "plain_text", "text": "Cancel"},
                            "style": "danger",
                            "action_id": "encre_confirm_cancel",
                            "value": value,
                        },
                    ],
                },
            ]

            kwargs: Dict[str, Any] = {
                "channel": chat_id,
                "text": f"{title or 'Confirm'}: {body[:100]}",
                "blocks": blocks,
            }
            if thread_ts:
                kwargs["thread_ts"] = thread_ts

            result = await self._get_client(chat_id, team_id=self._metadata_team_id(metadata)).chat_postMessage(**kwargs)
            return SendResult(success=True, message_id=result.get("ts", ""), raw=result)
        except Exception as e:
            logger.error("[Slack] send_slash_confirm failed: %s", e, exc_info=True)
            return SendResult(success=False, error=str(e))

    def _is_interactive_user_authorized(
        self,
        user_id: str,
        *,
        channel_id: str = "",
        user_name: Optional[str] = None,
        team_id: str = "",
    ) -> bool:
        """Return whether a Slack interactive caller may perform gated actions."""
        normalized_user_id = str(user_id or "").strip()
        if not normalized_user_id:
            return False

        runner = getattr(getattr(self, "_message_handler", None), "__self__", None)
        auth_fn = getattr(runner, "_is_user_authorized", None)
        if callable(auth_fn):
            try:
                from encre.pluginapi.gateway import SessionSource

                source = SessionSource(
                    platform=Platform.SLACK,
                    chat_id=str(channel_id or normalized_user_id),
                    chat_type="dm" if str(channel_id or "").startswith("D") else "group",
                    user_id=normalized_user_id,
                    user_name=str(user_name).strip() if user_name else None,
                    scope_id=str(team_id) if team_id else None,
                )
                return bool(auth_fn(source))
            except Exception:
                logger.debug(
                    "[Slack] Falling back to env-only interactive auth for user %s",
                    normalized_user_id,
                    exc_info=True,
                )

        if os.getenv("SLACK_ALLOW_ALL_USERS", "").lower() in {"true", "1", "yes"}:
            return True

        def _env(name: str) -> str:
            """Read one allowlist variable from the process environment.

            Args:
                name: Environment variable name, e.g. ``SLACK_ALLOWED_USERS``.

            Returns:
                The stripped value, or ``""`` when unset.
            """
            return (os.getenv(name) or "").strip()

        allowed_ids = set()
        platform_allowlist = _env("SLACK_ALLOWED_USERS")
        if platform_allowlist:
            allowed_ids.update(uid.strip() for uid in platform_allowlist.split(",") if uid.strip())
        global_allowlist = _env("GATEWAY_ALLOWED_USERS")
        if global_allowlist:
            allowed_ids.update(uid.strip() for uid in global_allowlist.split(",") if uid.strip())

        if allowed_ids:
            return "*" in allowed_ids or normalized_user_id in allowed_ids

        if _env("SLACK_ALLOW_ALL_USERS").lower() in {"true", "1", "yes"}:
            return True
        return _env("GATEWAY_ALLOW_ALL_USERS").lower() in {"true", "1", "yes"}

    async def _handle_slash_confirm_action(self, ack, body, action) -> None:
        """Acknowledge a slash-confirm button click and resolve it in the background."""
        await ack()
        self._spawn_task(
            self._process_slash_confirm_action(body, action),
            name="slack-slash-confirm",
        )

    async def _process_slash_confirm_action(self, body: Dict[str, Any], action: Dict[str, Any]) -> None:
        """Apply a slash-confirm button click and rewrite the prompt message."""
        team_id = self._event_team_id({}, body)
        action_id = action.get("action_id", "")
        value = action.get("value", "")
        message = body.get("message", {})
        msg_ts = message.get("ts", "")
        channel_id = body.get("channel", {}).get("id", "")
        user_name = body.get("user", {}).get("name", "unknown")
        user_id = body.get("user", {}).get("id", "")
        if not self._is_interactive_user_authorized(
            user_id,
            channel_id=channel_id,
            user_name=user_name,
            team_id=team_id,
        ):
            logger.warning(
                "[Slack] Unauthorized slash-confirm click by %s (%s) - ignoring",
                user_name,
                user_id,
            )
            return

        # Recover session_key and confirm_id from the button value
        if "|" not in value:
            logger.warning("[Slack] Malformed slash-confirm value: %s", value)
            return
        session_key, confirm_id = value.split("|", 1)

        choice = map_slash_confirm_action(action_id)

        label_map = {
            "once": f"✅Approved once by {user_name}",
            "always": f"🔒 Always approved by {user_name}",
            "cancel": f"❌Cancelled by {user_name}",
        }
        decision_text = label_map.get(choice, f"Resolved by {user_name}")

        updated_blocks = build_section_context_blocks(message, decision_text, "Confirmation prompt")

        try:
            await self._get_client(channel_id, team_id=team_id or None).chat_update(
                channel=channel_id,
                ts=msg_ts,
                text=decision_text,
                blocks=updated_blocks,
            )
        except Exception as e:
            logger.warning("[Slack] Failed to update slash-confirm message: %s", e)

        # Resolve the confirmation through the module-level primitive, then
        # post whatever follow-up it produced.
        try:
            result_text = await self.resolve_slash_confirm(session_key, confirm_id, choice)
            if result_text:
                post_kwargs: Dict[str, Any] = {
                    "channel": channel_id,
                    "text": result_text,
                }
                # Follow the prompt's thread so the follow-up reply lands with it
                thread_ts = message.get("thread_ts") or msg_ts
                if thread_ts:
                    post_kwargs["thread_ts"] = thread_ts
                await self._get_client(channel_id, team_id=team_id or None).chat_postMessage(**post_kwargs)
            logger.info(
                "Slack button resolved slash-confirm for session %s (choice=%s, user=%s)",
                session_key,
                choice,
                user_name,
            )
        except Exception as exc:
            logger.error(
                "Failed to resolve slash-confirm from Slack button: %s",
                exc,
                exc_info=True,
            )

    async def _handle_feedback_action(self, ack, body, action) -> None:
        """Ack Slack AI feedback button clicks and record the choice."""
        await ack()

        value = str(action.get("value") or "")
        message = body.get("message", {}) or {}
        channel_id = (body.get("channel") or {}).get("id", "")
        user_id = (body.get("user") or {}).get("id", "")
        logger.info(
            "[Slack] Feedback button clicked: value=%s user=%s channel=%s ts=%s",
            value,
            user_id,
            channel_id,
            message.get("ts", ""),
        )

    async def _handle_approval_action(self, ack, body, action) -> None:
        """Acknowledge an approval button click and resolve it in the background."""
        await ack()
        self._spawn_task(
            self._process_approval_action(body, action),
            name="slack-approval-action",
        )

    async def _process_approval_action(self, body: Dict[str, Any], action: Dict[str, Any]) -> None:
        """Apply an approval button click, rewrite the prompt and unblock the agent."""
        team_id = self._event_team_id({}, body)
        action_id = action.get("action_id", "")
        session_key = action.get("value", "")
        message = body.get("message", {})
        msg_ts = message.get("ts", "")
        channel_id = body.get("channel", {}).get("id", "")
        user_name = body.get("user", {}).get("name", "unknown")
        user_id = body.get("user", {}).get("id", "")

        if not self._is_interactive_user_authorized(
            user_id,
            channel_id=channel_id,
            user_name=user_name,
            team_id=team_id,
        ):
            logger.warning(
                "[Slack] Unauthorized approval click by %s (%s) - ignoring",
                user_name,
                user_id,
            )
            return

        # Translate the button's action_id into an approval choice
        choice = map_approval_action(action_id, "deny")

        # Guard against double clicks: an atomic pop lets exactly one caller
        # through (first caller sees False, later ones get True and return).
        if self._approval_resolved.pop(msg_ts, True):
            return

        # Rewrite the prompt message with the decision and drop the buttons
        label_map = {
            "once": f"✅Approved once by {user_name}",
            "session": f"✅Approved for session by {user_name}",
            "always": f"✅Approved permanently by {user_name}",
            "deny": f"❌Denied by {user_name}",
        }
        decision_text = label_map.get(choice, f"Resolved by {user_name}")

        updated_blocks = build_section_context_blocks(message, decision_text, "Command approval request")

        try:
            await self._get_client(channel_id, team_id=team_id or None).chat_update(
                channel=channel_id,
                ts=msg_ts,
                text=decision_text,
                blocks=updated_blocks,
            )
        except Exception as e:
            logger.warning("[Slack] Failed to update approval message: %s", e)

        # Resolve the approval, which unblocks the waiting agent thread
        try:
            count = self.resolve_exec_approval(session_key, choice)
            logger.info(
                "Slack button resolved %d approval(s) for session %s (choice=%s, user=%s)",
                count,
                session_key,
                choice,
                user_name,
            )
        except Exception as exc:
            logger.error("Failed to resolve gateway approval from Slack button: %s", exc)

        # The approval state was already consumed by the atomic pop above

    async def _handle_slash_command(self, command: dict) -> None:
        """Dispatch Slack slash commands.

        Every gateway command in COMMAND_REGISTRY is registered as a native
        Slack slash command (``/btw``, ``/stop``, ``/model``, ...), matching
        the Discord and Telegram adapters: the slash name is the command and
        anything after it is the argument list.

        ``/encre <subcommand> [args]`` is accepted too, both so existing
        workspace manifests keep working and so users have one entry point for
        free-form questions (``/encre what's the weather`` -- text that is not
        a slash command is routed as a regular message).
        """
        slash_name = (command.get("command") or "").lstrip("/").strip()
        text = command.get("text", "").strip()
        user_id = command.get("user_id", "")
        channel_id = command.get("channel_id", "")
        team_id = command.get("team_id", "")

        # Record which workspace owns this channel
        if team_id and channel_id:
            self._channel_team[channel_id] = team_id

        if slash_name in {"encre", ""}:
            # Route /encre <subcommand> [args], plus free-form questions.
            # An empty slash_name also lands here, for callers that leave
            # command["command"] unset.
            from encre.pluginapi.system import slack_subcommand_map

            subcommand_map = slack_subcommand_map()
            subcommand_map["compact"] = "/compress"
            # Guard against whitespace-only text where ``text`` is truthy but
            # ``text.split()`` returns ``[]`` (e.g. user sends ``/encre   ``).
            parts = text.split() if text else []
            first_word = parts[0] if parts else ""
            if first_word in subcommand_map:
                rest = text[len(first_word) :].strip()
                text = f"{subcommand_map[first_word]} {rest}".strip() if rest else subcommand_map[first_word]
            elif text:
                # Treat it as a plain question
                pass
            else:
                text = "/help"
        else:
            # Native /<slash_name> [args]: dispatch through the gateway
            # command handler by re-adding the slash prefix.
            text = f"/{slash_name} {text}".strip()

        # Slash commands may come from DMs or shared channels.  Only a DM
        # channel ID keeps DM semantics; shared channels keep group semantics
        # so distinct users do not collide into a single session key.
        is_dm = str(channel_id).startswith("D")
        source = self.build_source(
            chat_id=channel_id,
            chat_type="dm" if is_dm else "group",
            user_id=user_id,
            scope_id=team_id or None,
        )

        event = MessageEvent(
            text=text,
            message_type=(MessageType.COMMAND if text.startswith("/") else MessageType.TEXT),
            source=source,
            raw_message=command,
        )

        # Stash the Slack response_url so the first reply for this
        # channel+user can be sent ephemerally instead of posting the
        # "Running /cmd..." acknowledgement handle_encre_command would show.
        # Stash only for COMMAND events (text starting with "/"): free-form
        # questions sent as "/encre <question>" need public replies so the
        # whole channel can read the agent's answer.
        response_url = command.get("response_url", "")
        if response_url and user_id and channel_id and text.startswith("/"):
            self._slash_command_contexts[(channel_id, user_id)] = {
                "response_url": response_url,
                "ts": time.monotonic(),
            }

        # Publish the user id as a ContextVar so send() can pick the matching
        # stashed response_url when several users slash concurrently.
        _slash_user_id_token = _slash_user_id.set(user_id or None)
        try:
            await self.handle_message(event)
        finally:
            _slash_user_id.reset(_slash_user_id_token)

    def _register_command_handlers(self, app: Any) -> None:
        """Register the shared native slash-command listener on ``app``."""
        # Register slash command handler(s)
        #
        # Every gateway command in COMMAND_REGISTRY is a native Slack slash
        # command, matching Discord's and Telegram's model (e.g. /btw,
        # /stop, /model work directly with no /encre prefix). One regex
        # matcher dispatches all of them to a single handler, so the code
        # does not need N identical @app.command() decorators.
        #
        # Those slash commands must ALSO be declared in the Slack app
        # manifest (see `encre slack manifest`). In Socket Mode Slack routes
        # the command event over the socket regardless of the manifest's
        # request URL, but it will not deliver an event for a slash command
        # the manifest does not declare.
        from encre.pluginapi.system import slack_native_slashes

        _slash_names = [name for name, _d, _h in slack_native_slashes()]
        if _slash_names:
            _slash_pattern = re.compile(r"^/(?:" + "|".join(re.escape(n) for n in _slash_names) + r")$")
        else:  # pragma: no cover - registry always non-empty
            _slash_pattern = re.compile(r"^/encre$")

        @app.command(_slash_pattern)
        async def handle_encre_command(ack, command):
            """Handle a native Slack slash command delivered by the shared matcher.

            One regex matcher dispatches every gateway command, so the
            manifest needs one entry per command while the adapter only
            needs this single listener. An ephemeral ``Running /cmd…`` ack
            is sent up front so the invoker gets feedback while the agent
            runs; the later reply replaces that ack through the stashed
            ``response_url``.

            Args:
                ack: slack-bolt's acknowledgement callable, used to post
                    the ephemeral progress message.
                command: The slash command payload; ``command`` holds the
                    raw ``/name`` string and ``text`` the argument list.
            """
            slash = (command.get("command") or "").lstrip("/")
            await ack(
                response_type="ephemeral",
                text=f"Running `/{slash}`…",
            )
            self._spawn_task(self._handle_slash_command(command), name="slack-slash-command")

    def _register_action_handlers(self, app: Any) -> None:
        """Register the Block Kit approval, slash-confirm and feedback action listeners on ``app``."""
        # Register Block Kit action handlers for the approval buttons
        for _action_id in (
            "encre_approve_once",
            "encre_approve_session",
            "encre_approve_always",
            "encre_deny",
        ):
            app.action(_action_id)(self._handle_approval_action)

        # Register Block Kit action handlers for the slash-confirm buttons
        # (generic three-option prompts; see tools/slash_confirm.py).
        for _action_id in (
            "encre_confirm_once",
            "encre_confirm_always",
            "encre_confirm_cancel",
        ):
            app.action(_action_id)(self._handle_slash_confirm_action)

        app.action("encre_feedback")(self._handle_feedback_action)
