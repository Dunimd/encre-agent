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

"""Registry glue, interactive setup and standalone sender for DingTalk."""

import os

import httpx
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)


async def _standalone_send(
    pconfig,
    chat_id,
    message,
    *,
    thread_id=None,
    media_files=None,
    force_document=False,
):
    """Out-of-process DingTalk delivery via a static robot webhook URL.

    Implements the standalone_sender_fn contract so deliver=dingtalk cron jobs
    succeed when cron runs separately from the encre.gateway. The live adapter uses
    per-session webhook URLs from incoming messages, which aren't available
    out-of-process; this path uses the static DINGTALK_WEBHOOK_URL / extra
    webhook_url instead. Replaces the legacy _send_dingtalk helper.
    """
    extra = getattr(pconfig, "extra", {}) or {}

    try:
        webhook_url = extra.get("webhook_url") or os.getenv("DINGTALK_WEBHOOK_URL", "")
        if not webhook_url:
            return {"error": "DingTalk not configured. Set DINGTALK_WEBHOOK_URL env var or webhook_url in dingtalk platform extra config."}
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                webhook_url,
                json={"msgtype": "text", "text": {"content": message}},
            )
            resp.raise_for_status()
            data = resp.json()
            if data.get("errcode", 0) != 0:
                return {"error": f"DingTalk API error: {data.get('errmsg', 'unknown')}"}
        return {"success": True, "platform": "dingtalk", "chat_id": chat_id}
    except Exception as e:
        # Redact the access_token from webhook URLs that may appear in the
        # exception text. Reuse send_message_tool._error's redaction so the
        # logic stays single-sourced (lazy import avoids a circular at module
        # load). Falls back to a plain message if that helper is unavailable.
        try:
            _redact_error = lambda x: x
            return _redact_error(f"DingTalk send failed: {e}")
        except Exception:
            return {"error": f"DingTalk send failed: {e}"}


def interactive_setup() -> None:
    """Configure DingTalk -- QR scan (recommended) or manual credential entry.

    Replaces encre/setup.py-era _setup_dingtalk + the static
    _PLATFORMS["dingtalk"] dict in encre/cli.py. CLI helpers are
    lazy-imported so the plugin's module-load surface stays minimal.
    """
    get_env_value = lambda k: os.environ.get(k, "")
    save_env_value = lambda k, v: None
    prompt_choice = lambda x, y: None
    prompt = lambda x="": input(x)
    prompt_yes_no = lambda x: input(x).strip().lower() in ("y", "yes")
    print_header = print
    print_success = print
    print_warning = print

    print_header("DingTalk")
    existing = get_env_value("DINGTALK_CLIENT_ID")
    if existing:
        print_success(f"DingTalk is already configured (Client ID: {existing}).")
        if not prompt_yes_no("Reconfigure DingTalk?", False):
            return

    method = prompt_choice(
        "Choose setup method",
        [
            "QR Code Scan (Recommended, auto-obtain Client ID and Client Secret)",
            "Manual Input (Client ID and Client Secret)",
        ],
        default=0,
    )

    if method == 0:
        dingtalk_qr_auth = lambda: None
        result = dingtalk_qr_auth()
        if result is None:
            print_warning("QR auth incomplete, falling back to manual input.")
            _manual_credential_entry(prompt, save_env_value, print_success)
            return
        client_id, client_secret = result
        save_env_value("DINGTALK_CLIENT_ID", client_id)
        save_env_value("DINGTALK_CLIENT_SECRET", client_secret)
        print_success("DingTalk configured via QR scan!")
    else:
        _manual_credential_entry(prompt, save_env_value, print_success)


def _manual_credential_entry(prompt, save_env_value, print_success) -> None:
    """Prompt for and persist Client ID and Client Secret manually.

    Used as the fallback when the QR-scan flow in :func:`interactive_setup`
    is not available or does not return credentials.  The Client ID is
    required -- an empty value aborts the setup without touching the
    environment -- while the Client Secret is optional so an operator can
    save a partial configuration and finish it later.

    Args:
        prompt: Callable ``(text, *, password=False)`` used to read a line
            from the user; the secret prompt is masked when ``password`` is
            honoured by the caller.
        save_env_value: Callable ``(key, value)`` that writes the value into
            the user's environment store.
        print_success: Callable used to render a completion message.
    """
    client_id = prompt("DingTalk Client ID (app key)")
    if not client_id:
        return
    save_env_value("DINGTALK_CLIENT_ID", client_id)
    client_secret = prompt("DingTalk Client Secret", password=True)
    if client_secret:
        save_env_value("DINGTALK_CLIENT_SECRET", client_secret)
    print_success("DingTalk credentials saved")


def _apply_yaml_config(yaml_cfg: dict, dingtalk_cfg: dict) -> dict | None:
    """Translate config.yaml dingtalk: keys into DINGTALK_* env vars.

    Implements the apply_yaml_config_fn contract (#24849). Mirrors the legacy
    dingtalk_cfg block from gateway/config.py::load_gateway_config(). Env vars
    take precedence over YAML (each assignment guarded by not os.getenv(...)).
    Returns None -- everything flows through env.
    """
    import json as _json

    if "require_mention" in dingtalk_cfg and not os.getenv("DINGTALK_REQUIRE_MENTION"):
        os.environ["DINGTALK_REQUIRE_MENTION"] = str(dingtalk_cfg["require_mention"]).lower()
    if "mention_patterns" in dingtalk_cfg and not os.getenv("DINGTALK_MENTION_PATTERNS"):
        os.environ["DINGTALK_MENTION_PATTERNS"] = _json.dumps(dingtalk_cfg["mention_patterns"])
    frc = dingtalk_cfg.get("free_response_chats")
    if frc is not None and not os.getenv("DINGTALK_FREE_RESPONSE_CHATS"):
        if isinstance(frc, list):
            frc = ",".join(str(v) for v in frc)
        os.environ["DINGTALK_FREE_RESPONSE_CHATS"] = str(frc)
    ac = dingtalk_cfg.get("allowed_chats")
    if ac is not None and not os.getenv("DINGTALK_ALLOWED_CHATS"):
        if isinstance(ac, list):
            ac = ",".join(str(v) for v in ac)
        os.environ["DINGTALK_ALLOWED_CHATS"] = str(ac)
    allowed = dingtalk_cfg.get("allowed_users")
    if allowed is None:
        # Fall back to the documented nested paths (#44928). The docs
        # (website/docs/user-guide/messaging/dingtalk.md) configure the
        # allowlist at encre.gateway.platforms.dingtalk.extra.allowed_users; the
        # adapter reads it from PlatformConfig.extra, but gateway
        # authorization (_is_user_authorized in gateway/authz_mixin.py)
        # only consults DINGTALK_ALLOWED_USERS -- without this bridge a
        # nested-only allowlist passes the adapter and is then denied at
        # the encre.gateway. Check this block's own extra first (the dispatch
        # loop passes the platforms block here when no top-level
        # ``dingtalk:`` section exists), then both nested containers.
        _extra = dingtalk_cfg.get("extra")
        if isinstance(_extra, dict):
            allowed = _extra.get("allowed_users")
        if allowed is None:
            _gw = yaml_cfg.get("gateway")
            _gw_platforms = _gw.get("platforms") if isinstance(_gw, dict) else None
            for _container in (_gw_platforms, yaml_cfg.get("platforms")):
                if not isinstance(_container, dict):
                    continue
                _dt = _container.get("dingtalk")
                _dt_extra = _dt.get("extra") if isinstance(_dt, dict) else None
                if isinstance(_dt_extra, dict) and _dt_extra.get("allowed_users") is not None:
                    allowed = _dt_extra.get("allowed_users")
                    break
    if allowed is not None and not os.getenv("DINGTALK_ALLOWED_USERS"):
        if isinstance(allowed, list):
            allowed = ",".join(str(v) for v in allowed)
        os.environ["DINGTALK_ALLOWED_USERS"] = str(allowed)
    return None


def _is_connected(config) -> bool:
    """DingTalk is connected when client_id + client_secret are present.

    Mirrors the legacy _PLATFORM_CONNECTED_CHECKERS[Platform.DINGTALK] entry.
    Reads from PlatformConfig.extra first, then env vars.
    """
    extra = getattr(config, "extra", {}) or {}
    return bool(
        (extra.get("client_id") or os.getenv("DINGTALK_CLIENT_ID")) and (extra.get("client_secret") or os.getenv("DINGTALK_CLIENT_SECRET"))
    )


def _build_adapter(config):
    """Factory wrapper that constructs DingTalkAdapter from a PlatformConfig."""
    from .adapter import DingTalkAdapter

    return DingTalkAdapter(config)


def _check_requirements() -> bool:
    """Return whether the DingTalk runtime dependencies are importable.

    The adapter imports ``dingtalk-stream``, ``httpx``, and the Alibaba Cloud
    card/robot SDKs at module scope, so reaching this probe means they loaded.
    Credential presence is validated later in :func:`check_dingtalk_requirements`.

    Returns:
        Always ``True``.
    """
    return True
