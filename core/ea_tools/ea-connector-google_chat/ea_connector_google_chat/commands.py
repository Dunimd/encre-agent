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

"""In-chat ``/setup-files`` OAuth onboarding command."""

import asyncio
import contextlib
import io
from typing import Any, Dict, Optional

from .common import logger


class _GoogleChatSetupFilesMixin:
    """Handler for the bot-local ``/setup-files`` OAuth setup command."""

    async def _handle_setup_files_command(
        self,
        chat_id: str,
        thread_id: Optional[str],
        raw_text: str,
        sender_email: Optional[str] = None,
    ) -> bool:
        """Run the in-chat OAuth setup flow for native attachment delivery.

        Returns ``True`` if the message was consumed (no agent dispatch),
        ``False`` if it should fall through to the agent.

        Subcommands:
          /setup-files                  -> show status + next step
          /setup-files start            -> print OAuth URL
          /setup-files revoke           -> revoke and delete stored token
          /setup-files <CODE_OR_URL>    -> exchange auth code for token
        """
        from . import oauth as oauth_helper

        # Normalise the email: lowercase + strip. The on-disk token path is
        # sanitized further inside the helper, but applying the same
        # normalization at both ends keeps the cache lookups consistent.
        sender_key = sender_email.strip().lower() if sender_email else None

        parts = raw_text.split(maxsplit=1)
        arg = parts[1].strip() if len(parts) > 1 else ""

        async def _reply(text: str) -> None:
            body: Dict[str, Any] = {"text": text}
            if thread_id:
                body["thread"] = {"name": thread_id}
            try:
                await self._create_message(chat_id, body)
            except Exception:
                logger.debug(
                    "/setup-files reply send failed",
                    exc_info=True,
                )

        # No argument: report what is already configured and the next step.
        if not arg:
            client_secret_present = oauth_helper._client_secret_path().exists()
            token_path = oauth_helper._token_path(sender_key)
            token_present = token_path.exists()
            creds = await asyncio.to_thread(oauth_helper.load_user_credentials, sender_key) if token_present else None
            if creds is not None:
                who = sender_key or "shared (legacy)"
                await _reply(
                    "✅Native attachment delivery is **active** for "
                    f"`{who}`.\n"
                    f"Token: `{token_path}`\n"
                    "Send `/setup-files revoke` to disable."
                )
                return True
            if not client_secret_present:
                await _reply(
                    "🔧 Native attachment delivery is **not configured**.\n"
                    "**Step 1 (one-time, on the host):** create OAuth client "
                    "credentials at "
                    "https://console.cloud.google.com/apis/credentials →"
                    "*Create credentials* →*OAuth client ID* →*Desktop app*. "
                    "Download the JSON. Then on the host run:\n"
                    "```\n"
                    "python -m ea_connector_google_chat.oauth "
                    "--client-secret /path/to/client_secret.json\n"
                    "```\n"
                    "**Step 2:** come back here and send `/setup-files start`."
                )
                return True
            await _reply("🔧 Client credentials are stored but you haven't authorized yet. Send `/setup-files start` to begin.")
            return True

        if arg == "start":
            if not oauth_helper._client_secret_path().exists():
                await _reply("⚠️ No client credentials stored for this profile. Send `/setup-files` (no args) for setup instructions.")
                return True
            try:
                # Reuse the helper's URL generation, but capture stdout on a sync
                # thread so nothing is printed into the gateway terminal.
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    await asyncio.to_thread(
                        oauth_helper.get_auth_url,
                        sender_key,
                    )
                auth_url = buf.getvalue().strip().splitlines()[-1]
            except SystemExit:
                await _reply("❌Couldn't generate the OAuth URL. Check the gateway logs and verify the client_secret.json is valid.")
                return True
            except Exception as exc:
                logger.warning(
                    "/setup-files start failed: %s",
                    exc,
                )
                await _reply(f"❌Error: {exc}")
                return True
            await _reply(
                "1. Open this URL in your browser and authorize:\n"
                f"{auth_url}\n\n"
                "2. After clicking *Allow*, your browser will fail to load "
                "`http://localhost:1/?...&code=...`. That's expected.\n\n"
                "3. Copy the entire failed URL from the browser's URL bar "
                "and paste it back here as: `/setup-files <PASTE_URL>` "
                "(or just the `code=...` value).\n\n"
                "Tip: the URL contains your access grant; keep it private."
            )
            return True

        if arg == "revoke":
            try:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    await asyncio.to_thread(oauth_helper.revoke, sender_key)
                output = buf.getvalue().strip() or "Revoked."
            except SystemExit:
                output = "Revoke completed (some steps may have been skipped)."
            except Exception as exc:
                logger.warning(
                    "/setup-files revoke failed: %s",
                    exc,
                )
                await _reply(f"❌Error revoking: {exc}")
                return True
            # Drop the cached credentials so subsequent uploads fall through to
            # the setup-instructions text notice right away. Evict only the
            # sender's slot -- Bob revoking must not break Alice's per-user
            # token, nor the shared single-user fallback that other users
            # may still rely on.
            if sender_key:
                self._user_creds_by_email.pop(sender_key, None)
                self._user_chat_api_by_email.pop(sender_key, None)
            else:
                self._user_credentials = None
                self._user_chat_api = None
            await _reply(f"✅Done.\n```\n{output}\n```")
            return True

        # Anything else is treated as the auth code, or the failed-redirect
        # URL the user pasted back.
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                await asyncio.to_thread(
                    oauth_helper.exchange_auth_code,
                    arg,
                    sender_key,
                )
            output = buf.getvalue().strip()
        except SystemExit:
            await _reply(
                "❌Token exchange failed. The code may have expired or "
                "the URL is malformed. Send `/setup-files start` to get "
                "a fresh OAuth URL."
            )
            return True
        except Exception as exc:
            logger.warning(
                "/setup-files exchange failed: %s",
                exc,
            )
            await _reply(f"❌Error: {exc}")
            return True

        # Re-load credentials into the adapter so the next file send uses
        # them WITHOUT a gateway restart.
        try:
            new_creds = await asyncio.to_thread(
                oauth_helper.load_user_credentials,
                sender_key,
            )
            if new_creds is not None:
                new_api = await asyncio.to_thread(lambda: oauth_helper.build_user_chat_service(new_creds))
                if sender_key:
                    self._user_creds_by_email[sender_key] = new_creds
                    self._user_chat_api_by_email[sender_key] = new_api
                else:
                    self._user_credentials = new_creds
                    self._user_chat_api = new_api
                await _reply("✅Authorized! Native attachment delivery is now active. Try asking me to send you a PDF.")
                return True
        except Exception as exc:
            logger.warning(
                "post-exchange creds load failed: %s",
                exc,
            )

        await _reply(
            "⚠️ Token exchanged but the gateway couldn't load the new "
            "credentials in-memory. Restart the gateway and the token "
            f"at `{oauth_helper._token_path(sender_key)}` will be picked "
            f"up.\nHelper output:\n```\n{output}\n```"
        )
        return True
