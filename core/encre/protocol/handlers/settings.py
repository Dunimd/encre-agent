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

"""Settings-domain handlers: models, providers, agents, MCP, data.

Owns every client-visible configuration surface and is one of the mixin
families composed into :class:`encre.transport.ws.EncreWSHandler` (mapped into
``_DISPATCH`` under ``ClientConfigure``, ``ClientGetConfig``,
``ClientListModels``, ``ClientFetchModels``, ``ClientValidateModel``,
``ClientUpdateProviders``, ``ClientSetActiveModel``, ``ClientDeleteModel``,
``ClientUpdateMCP``, ``ClientUpdateAgent``, ``ClientAgentList`` /
``ClientAgentCreate`` / ``ClientAgentDelete`` / ``ClientAgentUpdate`` /
``ClientAgentSetActive``, ``ClientUpdateSubAgents``, ``ClientExportData``,
``ClientImportData``, ``ClientGetUsageStats``, ``ClientPing`` and
``ClientWechatScan``).

Two config stores are involved and this module keeps them in step:

- ``self._default_config`` -- the connection-wide default that new sessions
  inherit. Changes made by any of these handlers are mirrored into it so an
  :mod:`encre.gateway` adapter session started later sees the same backend,
  models and providers.
- ``session.agent.config`` -- the live per-session config read by the Rust loop
  and the backend factory. This is what actually takes effect for the session
  being edited.

The runtime overlay store (:mod:`encre.config_store`, persisting to
``<data_dir>/config/ui.json``) is reached through ``_persist_config`` and
``_persist_mcp_json``, which are provided by the composed host class.

Public API highlights:
  - :meth:`SettingsHandlers._h_configure` -- generic patch entry point.
  - :meth:`SettingsHandlers._h_update_providers` -- provider namespace
    management with duplicate-name rejection.
  - :meth:`SettingsHandlers._h_validate_model` -- endpoint probe plus live
    capability and reasoning-level detection.
  - :meth:`SettingsHandlers._models_updated_payload` -- the single source of
    truth for the ``models_updated`` frame.
"""

import asyncio
import contextlib
import json
import logging
import os
import time
import traceback
from typing import Any

from encre import AgentConfig, ModelConfig
from encre import ProviderConfig, SubAgentConfig
from encre import config_store, load_config
from encre.keybinds import save_keybinds
from encre.model_selection import model_identity, resolve_model_index
from encre.protocol.handlers.base import _inject_context_windows, _resolve_model_context_windows
from encre.protocol.handlers.workspace_store import _load_workspace_config, _save_workspace_config
from encre.server.protocol import (
    ClientAgentCreate,
    ClientAgentDelete,
    ClientAgentList,
    ClientAgentSetActive,
    ClientAgentUpdate,
    ClientConfigure,
    ClientDeleteModeHook,
    ClientDeleteModel,
    ClientDeleteWorkspaceHook,
    ClientExportData,
    ClientFetchModels,
    ClientGetConfig,
    ClientGetSessionFilesDir,
    ClientGetUsageStats,
    ClientImportData,
    ClientListModeHooks,
    ClientListModels,
    ClientPing,
    ClientPluginConfigGet,
    ClientPluginConfigSet,
    ClientSaveModeHook,
    ClientSaveWorkspaceHook,
    ClientSetActiveModel,
    ClientUpdateAgent,
    ClientUpdateMCP,
    ClientUpdateProviders,
    ClientUpdateSubAgents,
    ClientUpdateWorkspaceHooks,
    ClientValidateModel,
    ClientWechatScan,
)
from encre import is_synthetic_user_message
from encre.settings_manager import (
    load_settings,
    save_custom_slash_commands,
)
from encre import set_search_engine_url

logger = logging.getLogger("encre.transport.ws")


class SettingsHandlers:
    """Model, config, MCP, agent and data-management mixin.

    Composed into :class:`encre.transport.ws.EncreWSHandler`; every method
    assumes the host provides ``_get_or_create_session``, ``_manager``,
    ``_default_config``, ``_adapter_manager``, ``_workspace_path``, ``_send``,
    ``_persist_config``, ``_persist_mcp_json``, ``_build_config_data``,
    ``_build_skills_list``, ``_build_memory_list``, ``_build_global_rules_list``,
    ``_build_usage_stats``, ``_push_all_data`` and ``_poll_wechat_scan``.

    Invariant:
        Any mutation that can be observed by another session or by a future
        session is applied to ``session.agent.config`` AND mirrored into
        ``_default_config``, then persisted exactly once with a single
        :func:`_persist_config` call. Applying both halves and persisting only
        at the end guarantees that a handler failing midway never leaves a
        partially written config on disk.
    """

    async def _h_ping(self, ws: Any, msg: ClientPing) -> None:
        """Heartbeat: bump the current session and reply with a pong.

        Touching the session keeps the "last active" ordering accurate even
        for clients that are idle but still connected.
        """
        if self._info:
            self._manager.touch(self._info.session_id)
        await self._send(ws, "pong")

    async def _h_list_models(self, ws: Any, msg: ClientListModels) -> None:
        """Return the model list advertised by the active backend.

        The backend call is bounded to five seconds; a slow or unreachable
        provider must not wedge the UI, so both the timeout and the
        absent-backend case degrade to an empty list instead of raising.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientListModels` request.
        """
        info = self._get_or_create_session()
        self._manager.touch(info.session_id)
        backend = info.agent.loop.backend
        if backend is None:
            # No backend configured yet -- return empty model list instead of
            # crashing with AttributeError.
            models = []
        else:
            try:
                models = await asyncio.wait_for(backend.list_models(), timeout=5)
            except asyncio.TimeoutError:
                logger.warning("[list_models] provider timed out, returning empty list")
                models = []
        await self._send(ws, "models_list", models=models)

    async def _h_configure(self, ws: Any, msg: ClientConfigure) -> None:
        """Apply a config patch from the frontend, persist, and push.

        This is the generic settings panel entry point: the client sends an
        arbitrary key/value patch and this handler routes each key to its real
        sink. Empty strings and ``None`` values are skipped so a partially
        filled form cannot zero out working settings.

        Key routing:

        - ``default_search_engine_url`` -> global runtime state via
          :func:`encre.tools.runtime.set_search_engine_url`.
        - ``language`` / ``language_preference`` -> live session plus
          ``_default_config``; the loop's cached system prompt is cleared so
          the next turn is rebuilt with the new language immediately.
        - Backend keys (``backend_type``, ``api_key``, ``base_url``,
          ``model``) -> live session, backend rebuild, and a mirror into
          ``_default_config`` so :mod:`encre.gateway` adapter sessions pick
          the same credentials up.
        - ``adapter_<name>_<field>`` ->
          :func:`encre.gateway.adapter_manager.AdapterManager.apply_config`
          for the running instance, and a merge into ``adapter_configs`` for
          persistence.
        - ``custom_slash_commands``, ``keybinds`` -> their own persistence
          helpers.
        - ``plugin_config/<plugin>/<field>`` -> the canonical plugin-settings
          store (:func:`encre.config_store.set_plugin_config`).  Plugin rows in
          the settings panel write here, so a value set in the UI is the same
          one the plugin reads at runtime through
          :meth:`encre.plugins.context.PluginContext.plugin_config_get`.
        - ``network_proxy_*`` -> persisted like every other UI key, then
          mirrored onto the proxy environment variables by
          :func:`encre.proxy_env.apply_network_proxy`; the backend is rebuilt
          **after** that apply, because HTTP clients snapshot the proxy when
          they are constructed. Empty strings are honoured here (clearing a
          field is a real operation).
        - ``permission_settings`` -> :func:`Agent.safety.set_policies` for
          immediate enforcement plus a merge into config. An empty dict is a
          read request and returns the persisted values.

        Only one :func:`_persist_config` call runs, at the very end, so no
        partially updated configuration can reach disk. The reply is followed
        by a unified data push so every panel refreshes from one consistent
        snapshot.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientConfigure` request carrying the patch.
        """
        session = self._manager.get_session(self._current_session_id) if self._current_session_id else None
        if session is None:
            session = self._get_or_create_session()
        self._manager.touch(session.session_id)
        # Grab the snapshot BEFORE any mutation: the reply push is a diff
        # against it, so only fields the patch actually touched reach the
        # frontend rather than a whole config_data rebuild.
        before_snapshot = await asyncio.to_thread(self._build_config_data, session)
        _backend_keys = {"backend_type", "api_key", "base_url", "model"}
        # Proxy keys join the rebuild trigger set: LLM clients cache their
        # httpx transport when the backend is constructed, so switching the
        # proxy has to rebuild the backend for the fresh tunnel to apply.
        _network_proxy_keys = {k for k in msg.config if k.startswith("network_proxy_")}
        # Domain policy changes re-arm the local policy proxy too: the proxy
        # must see the same table the permission layer enforces.  They do NOT
        # require a backend rebuild (only proxy/network keys do).
        _domain_policy_keys = {"fetch_domain_policy", "fetch_domain_default"}
        _proxy_reapply_keys = _network_proxy_keys | (
            _domain_policy_keys & set(msg.config.keys())
        )
        _rebuild = (_backend_keys | _network_proxy_keys) & set(msg.config.keys())
        logger.info("[configure] keys=%s, rebuild=%s", list(msg.config.keys()), _rebuild)
        # Plugin-declared settings rows write into the canonical
        # ``plugin_config/<plugin>/<field>`` namespace.  They are collected
        # here and handed to the plugin-config store below: a generic
        # ``setattr`` cannot own them (they are not EncreConfig fields) and
        # silently dropping them is exactly why plugin settings never survived
        # a restart.
        _plugin_patch: dict[str, Any] = {}
        _applied_panel_values: dict[str, Any] = {}
        _string_list_keys = {"device_context_providers", "model_pool_cycle_order"}
        for key, value in msg.config.items():
            # Null means "do not change" for every field.  An empty string is
            # a real value for text/path/proxy fields: it clears the previous
            # value.  Lists may also be emptied explicitly (provider
            # whitelist, model-cycle order).
            if value is None:
                logger.info("[configure] skip key=%s (null)", key)
                continue
            if key == "permission_settings":
                # Owned by the dedicated merge/read branch below.  Generic
                # setattr here would replace the whole policy table before
                # that branch could merge the partial patch.
                continue
            if hasattr(session.agent.config, key):
                old_val = getattr(session.agent.config, key)
                try:
                    if isinstance(old_val, bool) and not isinstance(value, bool):
                        value = str(value).strip().lower() in ("1", "true", "yes", "on")
                    elif isinstance(old_val, int) and not isinstance(old_val, bool) and not isinstance(value, int):
                        value = int(value)
                    elif isinstance(old_val, float) and not isinstance(value, (int, float)):
                        value = float(value)
                    elif key in _string_list_keys and not isinstance(value, list):
                        if isinstance(value, str) and value.strip():
                            decoded = json.loads(value)
                            if not isinstance(decoded, list):
                                raise ValueError("expected a JSON list")
                            value = decoded
                        elif value == "":
                            value = []
                        else:
                            raise ValueError("expected a list")
                    if key in _string_list_keys:
                        if not isinstance(value, list):
                            raise ValueError("expected a list")
                        value = [str(item) for item in value if str(item)]
                except (TypeError, ValueError, json.JSONDecodeError):
                    logger.warning("[configure] key=%s rejected invalid value %r", key, value)
                    continue
                setattr(session.agent.config, key, value)
                if key in config_store.PANEL_SETTING_KEYS:
                    _applied_panel_values[key] = value
                logger.info("[configure] set %s: %r -> %r", key, old_val, value)
            elif key.startswith("plugin_config/"):
                _plugin_patch[key] = value
            else:
                logger.warning("[configure] key=%s NOT found on EncreConfig, skipping", key)
        # Mirror accepted panel settings into _default_config so sessions
        # created later (new_session / resume) inherit them instead of stale
        # values.  _applied_panel_values excludes rejected/unknown keys and
        # null values; canonical request values preserve coercion and
        # deliberate empty strings/lists.
        _previous_global_language = getattr(self._default_config, "language", None)
        for key, value in _applied_panel_values.items():
            if hasattr(self._default_config, key):
                setattr(self._default_config, key, value)
        if "default_search_engine_url" in _applied_panel_values:
            set_search_engine_url(_applied_panel_values["default_search_engine_url"])
        # Existing sessions keep the config snapshot they were created with;
        # run_config is only used when a session is loaded/created.  Mirror
        # process-global panel values into those live objects too, otherwise
        # the same setting works in one conversation and silently stays stale
        # in another until restart.  A workspace's explicit language override
        # is the exception: it must survive a global language change.
        if _applied_panel_values and self._manager is not None:
            for other in self._manager.iter_sessions():
                if other is session:
                    continue
                other_cfg = getattr(getattr(other, "agent", None), "config", None)
                if other_cfg is None:
                    continue
                workspace = str(getattr(other_cfg, "workspace", "") or "").strip()
                workspace_overrides: dict[str, Any] | None = None
                for key, value in _applied_panel_values.items():
                    if not hasattr(other_cfg, key):
                        continue
                    if key == "language":
                        if workspace_overrides is None:
                            workspace_overrides = _load_workspace_config(workspace) if workspace else {}
                        if "language" in workspace_overrides:
                            continue
                        # Preserve a value that differs from the previous
                        # global default (for example an externally resumed
                        # session with its own language), but update sessions
                        # that still inherit the old global value.
                        if getattr(other_cfg, key, None) != _previous_global_language:
                            continue
                    setattr(other_cfg, key, value)
                if {"language", "language_preference"} & _applied_panel_values.keys():
                    other_loop = getattr(getattr(other, "agent", None), "loop", None)
                    if other_loop is not None:
                        other_loop._sys_prompt_cache = None
        # The requesting session may have a workspace language override too:
        # restore it after applying a global language patch to the live object.
        _request_workspace = str(getattr(session.agent.config, "workspace", "") or "").strip()
        _request_ws_overrides = _load_workspace_config(_request_workspace) if _request_workspace else {}
        if "language" in _request_ws_overrides:
            session.agent.config.language = _request_ws_overrides["language"]
        # Force clear the requesting session's system-prompt cache whenever
        # language or language_preference changes. The cache is keyed on the
        # old language, so leaving it would reuse the previous instructions.
        if {"language", "language_preference"} & _applied_panel_values.keys():
            if hasattr(session, "agent") and hasattr(session.agent, "loop"):
                session.agent.loop._sys_prompt_cache = None
                logger.info("[configure] cleared _sys_prompt_cache due to language change")
        if self._adapter_manager:
            adapter_keys = {k: v for k, v in msg.config.items() if k.startswith("adapter_")}
            if adapter_keys:
                await self._adapter_manager.apply_config(adapter_keys)
                # Write adapter configs onto EncreConfig so they persist across restarts
                parsed: dict[str, dict[str, Any]] = {}
                for ak, av in adapter_keys.items():
                    parts = ak.split("_", 2)
                    if len(parts) >= 3:
                        parsed.setdefault(parts[1], {})[parts[2]] = av
                # Handle unbind: once every credential field for a weixin
                # adapter is blank, drop the config outright instead of
                # persisting an empty entry.
                for aid, fields in list(parsed.items()):
                    if (
                        aid == "weixin"
                        and "app_id" in fields
                        and "token" in fields
                        and not fields.get("app_id")
                        and not fields.get("token")
                    ):
                        session.agent.config.adapter_configs.pop(aid, None)
                        self._default_config.adapter_configs.pop(aid, None)
                        parsed.pop(aid, None)
                        continue
                    # Merge rather than replace, so fields the client did not
                    # resend (for example push_chat_id) survive the partial
                    # update.
                    if aid in session.agent.config.adapter_configs:
                        session.agent.config.adapter_configs[aid].update(fields)
                    else:
                        session.agent.config.adapter_configs[aid] = fields
                    if aid in self._default_config.adapter_configs:
                        self._default_config.adapter_configs[aid].update(fields)
                    else:
                        self._default_config.adapter_configs[aid] = fields
                logger.info("[configure] applied %d adapter config keys and persisted", len(adapter_keys))
        if "custom_slash_commands" in msg.config:
            custom_cmds = msg.config["custom_slash_commands"]
            if isinstance(custom_cmds, list):
                save_custom_slash_commands(custom_cmds)
                logger.info("[configure] saved %d custom slash commands", len(custom_cmds))
        if "keybinds" in msg.config:
            raw = msg.config["keybinds"]
            if isinstance(raw, dict):
                save_keybinds(raw)
                logger.info("[configure] saved keybinds (%d entries)", len(raw.get("keybinds", [])))
        if "permission_settings" in msg.config:
            raw = msg.config["permission_settings"]
            if isinstance(raw, dict):
                # An empty dict means a read: return the persisted settings
                # instead of wiping the live ones.
                if not raw:
                    msg.config["permission_settings"] = dict(session.agent.config.permission_settings)
                else:
                    # EncreConfig is the single source of the policy table; the
                    # safety engine serialises it into every permission check
                    # (splitting capabilities from per-tool entries itself), so
                    # writing it here is all that is needed.
                    session.agent.config.permission_settings = {**session.agent.config.permission_settings, **raw}
                    self._default_config.permission_settings = dict(session.agent.config.permission_settings)
                    session.agent.safety.invalidate_policy_cache()
                    for other in self._manager.iter_sessions() if self._manager is not None else ():
                        if other is session:
                            continue
                        other_cfg = getattr(getattr(other, "agent", None), "config", None)
                        if other_cfg is None:
                            continue
                        other_cfg.permission_settings = dict(session.agent.config.permission_settings)
                        with contextlib.suppress(Exception):
                            other.agent.safety.invalidate_policy_cache()
                    logger.info("[configure] applied permission_settings (%d entries)", len(raw))
        # A single write at the end: models, adapters, UI settings and
        # permission_settings all hit disk in one pass, so a partially
        # updated config can never be saved.
        self._persist_config(session)
        if _plugin_patch:
            for pkey, pvalue in _plugin_patch.items():
                config_store.set_plugin_config(pkey, pvalue)
            logger.info("[configure] saved %d plugin setting(s)", len(_plugin_patch))
        if _proxy_reapply_keys:
            # Reflect the just-persisted proxy settings into the process
            # environment. Runs AFTER the persist so load_settings() reads the
            # values that just reached disk -- the same source the startup
            # path uses.
            try:
                from encre import apply_network_proxy

                proxy_settings = load_settings()
                # The domain policy lives on EncreConfig (not the flat UI
                # overlay), but the local policy proxy needs the same table
                # in order to enforce it process-wide. Borrow it from the
                # live session here rather than duplicating a store.
                proxy_settings["fetch_domain_policy"] = getattr(
                    session.agent.config, "fetch_domain_policy", {}
                )
                proxy_settings["fetch_domain_default"] = getattr(
                    session.agent.config, "fetch_domain_default", "allow"
                )
                apply_network_proxy(proxy_settings)
            except Exception as exc:
                logger.warning("[configure] network proxy apply failed: %s", exc)
        if _rebuild:
            # The backend is rebuilt AFTER the proxy environment is refreshed:
            # every HTTP client snapshots the proxy configuration when it is
            # constructed, so building it first captured the previous tunnel
            # and the new proxy setting appeared to have no effect.
            session.agent.rebuild_backend()
            logger.info("[configure] backend rebuilt due to key change")
            # Mirror the backend keys into _default_config so adapter
            # sessions spawned by the EventRouter use the same credentials
            # instead of the stale startup values.
            for key in _backend_keys:
                if key in msg.config and msg.config.get(key):
                    setattr(self._default_config, key, msg.config[key])
            if "models" in msg.config and isinstance(msg.config["models"], list):
                self._default_config.models = [ModelConfig.from_dict(m) if isinstance(m, dict) else m for m in msg.config["models"]]
                self._default_config.apply_active_model()
                logger.info("[configure] synced models to _default_config")
        # Echo canonical values: accepted fields use their coerced value,
        # while rejected/null fields echo the current config so an optimistic
        # renderer can roll back immediately.  Unknown keys are omitted;
        # adapter and special stores retain their original request values.
        configured_echo: dict[str, Any] = {}
        for key in msg.config:
            if key in _applied_panel_values:
                configured_echo[key] = _applied_panel_values[key]
            elif hasattr(session.agent.config, key):
                configured_echo[key] = getattr(session.agent.config, key)
            elif key.startswith("plugin_config/"):
                configured_echo[key] = msg.config[key]
            elif key.startswith("adapter_") or key in {
                "custom_slash_commands", "keybinds", "permission_settings"
            }:
                configured_echo[key] = msg.config[key]
        await self._send(ws, "configured", config=configured_echo)
        # Config changed -- push ONLY the fields the patch touched. A full
        # unified push here re-walked every session index, memory store, and
        # telemetry file to refresh the panels the edited keys never affect;
        # incremental patch keeps the same payload shape, so the frontend
        # applies it via the same config applier.
        patch = await self._send_config_patch(ws, session, before_snapshot)
        await self._broadcast_panel_settings(ws, patch)

    async def _h_wechat_scan(self, ws: Any, msg: ClientWechatScan) -> None:
        """Request a platform QR code for login and start background polling.

        Supports every scan-login adapter (``weixin``, ``qqbot``, ``wecom``);
        the target platform comes from ``msg.adapter_id``. A QR URL can be
        fetched without a live, fully connected adapter, so if no matching
        instance is running a temporary one is built from the stored config.
        Once the URL is delivered the handler spawns a tracked polling task
        that waits for scan confirmation.

        Every failure mode replies with ``wechat_scan_result`` carrying
        ``success=False`` rather than raising, so the login dialog always gets
        a usable answer.
        """
        platform = str(msg.adapter_id or "weixin").strip() or "weixin"
        if not self._adapter_manager:
            await self._send(ws, "wechat_scan_result", qrcode_url="", success=False, message="Server not ready")
            return
        try:
            # Prefer a running adapter instance; otherwise build a temporary
            # one so get_qrcode_url() works without the adapter being fully
            # connected (QR fetch needs no token).
            instances = getattr(self._adapter_manager, "_instances", {}) or {}
            adapter = instances.get(platform)
            if adapter is None:
                from encre.gateway.config import PlatformConfig as _PC
                from encre.gateway.platform_registry import platform_registry

                entry = platform_registry.get(platform)
                if entry is None:
                    await self._send(ws, "wechat_scan_result", qrcode_url="", success=False, message=f"{platform} adapter class not found")
                    return
                # Carry any stored endpoint config forward when present, so a
                # self-hosted endpoint keeps operating.
                stored = getattr(self._adapter_manager, "_stored_configs", {}).get(platform, {})
                if platform == "weixin":
                    _cfg = _PC(
                        enabled=False,
                        token=stored.get("token", ""),
                        extra={"base_url": stored.get("base_url", "")},
                    )
                else:
                    _cfg = _PC(enabled=False, extra={})
                adapter = entry.adapter_factory(_cfg)
            if not hasattr(adapter, "get_qrcode_url"):
                await self._send(
                    ws, "wechat_scan_result", qrcode_url="", success=False, message=f"{platform} adapter does not support QR login"
                )
                return
            url, qrcode_token = await adapter.get_qrcode_url()
            await self._send(ws, "wechat_scan_result", qrcode_url=url, success=True, message="")
            # Cancel any prior poll task for this platform: its late
            # scan_confirmed/qr_expired events must not overwrite the new QR.
            old_task = self._wechat_poll_tasks.pop(platform, None)
            if old_task and not old_task.done():
                old_task.cancel()
            # Poll for scan confirmation in the background; the socket may
            # come and go while the user is scanning.
            if qrcode_token:
                _t = asyncio.ensure_future(self._poll_wechat_scan(ws, adapter, qrcode_token, platform=platform))
                self._tasks.add(_t)
                self._wechat_poll_tasks[platform] = _t
        except Exception as e:
            await self._send(ws, "wechat_scan_result", qrcode_url="", success=False, message=str(e))

    async def _h_get_config(self, ws: Any, msg: ClientGetConfig) -> None:
        """Return the current configuration data and available skills.

        The config builder performs disk and file-system work, so it runs on a
        worker thread; on failure it falls back to serialising the live config
        object directly. Skill discovery is attached as ``available_skills``,
        and the workspace context plus the session-files directory are injected
        so the renderer can wire its panels up in a single round trip.

        An explicit ``msg.session_id`` targets the session the client is
        VIEWING: the snapshot (and its files directory) is then built for that
        session instead of whichever session this socket happens to have bound
        -- a drifted binding made the general-mode explorer tree resolve
        another session's root and show nothing.
        """
        info = None
        wanted_sid = getattr(msg, "session_id", "") or ""
        if wanted_sid:
            info = self._manager.get_session(wanted_sid)
            if info is None:
                info = await asyncio.to_thread(
                    self._manager.load_or_create_session,
                    wanted_sid, config=self._default_config)
        if info is None:
            info = self._get_or_create_session()
        self._manager.touch(info.session_id)

        try:
            config_data = await asyncio.to_thread(self._build_config_data, info)
        except Exception:
            config_data = info.agent.config.to_dict(encrypt_api_keys=False)
            self._apply_panel_settings(config_data, self._default_config or info.agent.config)
        available = await self._build_skills_list(info)
        config_data["available_skills"] = available
        config_data["workspace_mode"] = "workspace" if self._workspace_path else "normal"
        config_data["workspace_path"] = self._workspace_path
        from encre.protocol.handlers.base import _apply_session_files_dir

        _apply_session_files_dir(config_data, info.session_id)
        await self._send(ws, "config_data", config=config_data)

    async def _h_get_session_files_dir(self, ws: Any, msg: ClientGetSessionFilesDir) -> None:
        """Reply with the absolute per-session files directory for one session.

        The explorer tree roots at this path in general mode. A dedicated round
        trip (instead of piggybacking on the config snapshot) has no
        intermediate layers that could drop the answer: the reply is keyed by
        the session the renderer ASKED about, never by whichever session this
        socket happens to have bound.
        """
        from encre import get_session_files_dir

        sid = msg.session_id or ""
        if not sid:
            sid = self._current_session_id or self._get_or_create_session().session_id
        # Ensure the session exists on disk; a brand-new session has no state
        # yet and its files dir must exist before the tree can list it.
        session = self._manager.get_session(sid)
        if session is None:
            await asyncio.to_thread(
                self._manager.load_or_create_session,
                sid, config=self._default_config)
        # str(): get_session_files_dir yields a WindowsPath, which the JSON
        # encoder cannot serialise it.
        await self._send(ws, "session_files_dir", session_id=sid,
                         path=str(get_session_files_dir(sid)))

    def _models_updated_payload(self, info: Any) -> dict[str, Any]:
        """Build the unified ``models_updated`` payload.

        Carries the flattened model list (for the model selector), the
        provider-centric list (for the settings panel), the active model index,
        and the owning session id -- one consistent snapshot from a single
        source of truth. Every caller that needs to announce a model/provider
        change goes through this method so the fields can never drift apart.

        Args:
            info: The session whose agent config is the source of truth.

        Returns:
            A dict ready to be splatted into :func:`_send` as keyword
            arguments. API keys are always excluded from the serialised models.
        """
        cfg = info.agent.config
        models_dict = _inject_context_windows([m.to_dict(encrypt_api_keys=False) if isinstance(m, ModelConfig) else m for m in cfg.models])
        providers_dict = [p.to_dict(encrypt_api_keys=False) if isinstance(p, ProviderConfig) else p for p in cfg.providers]
        return {
            "models": models_dict,
            "providers": providers_dict,
            "active_model_index": cfg.active_model_index,
            # Tag the frame with the session whose config it describes so that a
            # background conversation's model event can never redraw the
            # selector of the conversation the user is actually viewing.
            "session_id": info.session_id,
        }

    async def _send_models_updated(self, ws: Any, info: Any) -> None:
        """Emit one ``models_updated`` frame using the unified payload.

        Thin wrapper over :func:`_models_updated_payload` so that every
        model/provider mutation handler sends byte-identical frames.
        """
        await self._send(ws, "models_updated", **self._models_updated_payload(info))

    def _remember_session_model(self, info: Any, index: int) -> None:
        """Persist the active model on the session that actually uses it.

        The flat model list is rebuilt from providers at every launch, so an
        index alone cannot survive a restart. Store the model's identity in
        the session metadata instead; ``load_or_create_session`` restores it
        for general-mode conversations.

        Args:
            info: Session whose model was selected.
            index: Selected position in ``info.agent.config.models``.
        """
        cfg = info.agent.config
        if not 0 <= index < len(cfg.models):
            return
        session = getattr(info.agent, "session", None)
        identity = model_identity(cfg.models[index])
        if session is None or identity is None:
            return
        session.metadata["active_model"] = identity
        try:
            self._manager._schedule_save(info)
        except Exception:
            logger.debug("[model scope] session save failed", exc_info=True)

    def _sync_model_scope(self, info: Any, index: int) -> None:
        """Apply a model selection to the storage scope that owns it.

        General mode: the conversation keeps its own choice, and the connection
        default mirrors it so the next new conversation starts where this one
        is.

        Workspace mode: the choice belongs to the workspace, not the
        conversation. It is written into ``.encre/config.json`` and pushed onto
        every resident session of the same workspace, which is what keeps all
        conversations of one project on one model. The global default is
        deliberately left untouched so one workspace's model can never leak
        into another workspace or into general mode.

        Args:
            info: Session the selection was made in.
            index: Selected position in ``info.agent.config.models``.
        """
        cfg = info.agent.config
        if not 0 <= index < len(cfg.models):
            return
        self._remember_session_model(info, index)
        workspace = (getattr(self, "_workspace_path", "") or "").strip()
        if workspace:
            identity = model_identity(cfg.models[index])
            if identity is not None and os.path.isdir(workspace):
                _save_workspace_config(workspace, {"active_model": identity})
            self._propagate_workspace_model(info, identity, workspace)
            return
        self._default_config.active_model_index = index
        self._default_config.apply_active_model()

    def _propagate_workspace_model(
        self,
        info: Any,
        identity: dict[str, str] | None,
        workspace: str,
    ) -> None:
        """Move every resident conversation of *workspace* onto *identity*.

        Each session is resolved on its own: their model lists can differ
        after an edit performed on another connection, so the index from the
        requesting session is meaningless in a sibling's list.

        Args:
            info: Session that initiated the switch (already updated).
            identity: Durable model identity to apply.
            workspace: Absolute workspace path shared by the siblings.
        """
        if identity is None:
            return
        for other in self._manager.iter_sessions():
            if other is info:
                continue
            other_cfg = other.agent.config
            if (other_cfg.workspace or "").strip() != workspace:
                continue
            other_index = resolve_model_index(other_cfg, identity)
            if other_index is None:
                continue
            if getattr(other_cfg.models[other_index], "enabled", True) is False:
                continue
            other_cfg.active_model_index = other_index
            other_cfg.apply_active_model()
            # Rebuild idle siblings now so their context-window gauge shows
            # the shared model's window the moment they are opened. A running
            # sibling is untouched: its next run rebuilds from this config.
            task = getattr(other, "agent_task", None)
            if task is None or task.done():
                try:
                    other.agent.rebuild_backend()
                except Exception:
                    logger.debug("[model scope] sibling backend rebuild failed", exc_info=True)
            session = getattr(other.agent, "session", None)
            if session is not None:
                session.metadata["active_model"] = dict(identity)
            try:
                self._manager._schedule_save(other)
            except Exception:
                logger.debug("[model scope] sibling save failed", exc_info=True)

    async def _h_update_providers(self, ws: Any, msg: ClientUpdateProviders) -> None:
        """Replace the provider list, rebuild the backend, and persist.

        Providers are the durable container for models: replacing the list
        re-derives the flat ``config.models`` view, re-resolves context
        windows, and rebuilds the backend so the new credentials take effect
        immediately. The change is mirrored into ``_default_config`` so
        sessions created afterwards inherit it.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientUpdateProviders` request carrying the full
                provider list and the intended active model index.
        """
        info = self._get_or_create_session()
        self._manager.touch(info.session_id)
        # Snapshot BEFORE mutating: the reply push diffs against this
        # snapshot so that only providers/models (and fields derived from them)
        # surface in the frontend.
        before_snapshot = await asyncio.to_thread(self._build_config_data, info)
        providers = [ProviderConfig.from_dict(p) if isinstance(p, dict) else p for p in msg.providers]
        # Provider names share ONE namespace: built-in providers are identified
        # by their official catalog label, custom ones (openai_compatible) by
        # the user-defined name. Duplicates are rejected outright -- e.g. a
        # custom provider may not masquerade as "DeepSeek" when the built-in
        # DeepSeek is already configured. The display name is what the model
        # selector shows, so ambiguity there would make it impossible to tell
        # which endpoint a model actually talks to.
        from encre.provider_catalog import PROVIDERS as _backend_providers

        label_by_id = {str(p.get("id", "")): str(p.get("label", "")) for p in _backend_providers}
        seen: dict[str, str] = {}
        for p in providers:
            if not isinstance(p, ProviderConfig) or not p.backend_type:
                continue
            if p.backend_type == "openai_compatible":
                display = p.name.strip()
                if not display:
                    await self._send(ws, "error", message="Custom provider requires a name", code="provider_name_required")
                    return
            else:
                display = label_by_id.get(p.backend_type, p.backend_type)
            key = display.casefold()
            if key in seen:
                await self._send(ws, "error", message=f"Duplicate provider name '{display}'", code="duplicate_provider")
                return
            seen[key] = display
        info.agent.config.providers = providers
        info.agent.config.active_model_index = msg.active_model_index
        _resolve_model_context_windows(info.agent.config.models)
        info.agent.config.apply_active_model()
        info.agent.rebuild_backend()
        # Providers are shared, but the active model is scoped: in a general
        # conversation just mirrors it into the connection default, while a
        # workspace session writes it to the project and its siblings.
        self._default_config.providers = providers
        self._sync_model_scope(info, msg.active_model_index)
        logger.info("[update_providers] providers=%d, calling _persist_config", len(providers))
        self._persist_config(info)
        await self._send_models_updated(ws, info)
        # Providers changed -- push the config delta only. The ``models_updated``
        # frame above covers the selector's immediate needs; the patch refreshes
        # every other config-bound panel without re-pushing the whole unified
        # snapshot.
        await self._send_config_patch(ws, info, before_snapshot)

    async def _send_context_usage_frame(self, ws: Any, info: Any) -> None:
        """Re-baseline the context gauge after a model switch.

        Delegates to the single canonical payload builder so the frame
        carries the composition and the NEW model's context window (a switch
        to a 1M model must not keep rendering against the old 128K cap).
        """
        await self.push_context_usage(ws, info, None)

    async def _h_set_active_model(self, ws: Any, msg: ClientSetActiveModel) -> None:
        """Activate a model by index and rebuild the backend.

        The chosen model must be enabled; disabled entries are refused so the
        UI cannot strand a session on credentials that will never authenticate.
        Context windows are re-resolved and the backend is rebuilt because
        ``backend_type`` / ``api_key`` / ``base_url`` are all properties of
        the active model, not of the provider list.

        The selection is scoped: a general-mode conversation remembers it for
        itself (and the connection default mirrors it for the next new
        conversation), while a workspace conversation writes it to the
        project's ``.encre/config.json`` and applies it to every resident
        conversation of that workspace. Workspace choices never touch the
        global default, so projects stay isolated from each other.

        A switch is also RECORDED like a tool call: a persisted UI notice on
        the session plus a live ``model_switch`` frame, so the desktop shows
        the "模型已从 A 更改为 B" line for manual switches exactly as it does
        for automatic model-pool cycling. A fresh ``context_usage`` frame
        follows so the context gauge re-baselines on the NEW model's window
        immediately (a 1M model must not keep rendering against the old 128K
        cap, and a switch down to 128K must show the smaller budget at once).
        """
        info = self._get_or_create_session()
        self._manager.touch(info.session_id)
        if 0 <= msg.model_index < len(info.agent.config.models):
            # Do not activate a disabled model.
            target = info.agent.config.models[msg.model_index]
            if not target.enabled:
                await self._send(ws, "error", message=f"Model '{target.name}' is disabled", code="model_disabled")
                return
            _prev_model = ""
            try:
                _prev_active = info.agent.config.get_active_model()
                _prev_model = getattr(_prev_active, "model_id", "") or ""
            except Exception:
                _prev_model = ""
            info.agent.config.active_model_index = msg.model_index
            _resolve_model_context_windows(info.agent.config.models)
            info.agent.config.apply_active_model()
            info.agent.rebuild_backend()
            # Remember the choice in the scope that owns the model (this session in
            # general mode, the entire workspace in workspace mode).
            self._sync_model_scope(info, msg.model_index)
            self._persist_config(info)
            await self._send_models_updated(ws, info)
            # ── Record and announce the switch ─────────────────────────
            _new_model = getattr(target, "model_id", "") or getattr(target, "name", "")
            session = getattr(info.agent, "session", None)
            # A conversation that has not started yet gets no switch record:
            # there is no round to anchor the line to, and informing the user
            # "model changed" for a conversation with no content is noise.
            _has_turn = session is not None and any(m.get("role") == "user" and not is_synthetic_user_message(m) for m in session.messages)
            if _new_model and _new_model != _prev_model and _has_turn:
                _notice_id = f"ms-{int(time.time() * 1000)}-{msg.model_index}"
                _notice: dict = {}
                if session is not None:
                    try:
                        _notice = (
                            session.record_ui_notice(
                                "model_switch",
                                {
                                    "from_model": _prev_model,
                                    "to_model": _new_model,
                                    "reason": "",
                                    "source": "manual",
                                },
                                notice_id=_notice_id,
                            )
                            or {}
                        )
                    except Exception:
                        logger.warning("[set_active_model] notice record failed", exc_info=True)
                    # Persist the notice with the session (no turn is running,
                    # so nothing else would trigger a save).
                    try:
                        self._manager._schedule_save(info)
                    except Exception:
                        logger.debug("[set_active_model] schedule_save failed", exc_info=True)
                # Consecutive switches with no round in between coalesce on the
                # session: the returned notice carries the net change
                # (chain-start from_model -> final model) beneath the ORIGINAL
                # id, so live clients refresh the existing line in place.
                await self._send(
                    ws,
                    "model_switch",
                    from_model=str(_notice.get("from_model", _prev_model)),
                    to_model=str(_notice.get("to_model", _new_model)),
                    reason=str(_notice.get("reason", "")),
                    source=str(_notice.get("source", "manual")),
                    notice_id=str(_notice.get("id", _notice_id)),
                    anchor_id=str(_notice.get("anchor_id", "")),
                    session_id=info.session_id,
                )
            # Re-baseline the context gauge against the new backend's window.
            await self._send_context_usage_frame(ws, info)
        else:
            await self._send(ws, "error", message="Invalid model index", code="invalid_index")

    async def _h_delete_model(self, ws: Any, msg: ClientDeleteModel) -> None:
        """Delete a model from its owning provider and rebuild the backend.

        The flat ``config.models`` view is index-addressed by the client, but
        models actually live under providers, so the target is located by
        object identity and removed from the provider that owns it. The active
        index is then adjusted for the shift and clamped into range -- deleting
        below the active index moves it, and deleting the last model must not
        leave a dangling index.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientDeleteModel` request.

        Raises:
            Nothing; failures are reported as ``error`` frames so the settings
            panel can surface them without disconnecting.
        """
        info = self._get_or_create_session()
        self._manager.touch(info.session_id)
        try:
            flat = info.agent.config.models
            if 0 <= msg.model_index < len(flat):
                logger.info("[delete_model] deleting index=%d, total_models=%d", msg.model_index, len(flat))
                # Locate the owning provider by object identity: the flat view
                # stamps the same ModelConfig instances the providers hold, so
                # ``is`` is both fast and unambiguous.
                target = flat[msg.model_index]
                for provider in info.agent.config.providers:
                    for j, m in enumerate(provider.models):
                        if m is target:
                            del provider.models[j]
                            break
                    else:
                        continue
                    break
                if msg.model_index < info.agent.config.active_model_index:
                    info.agent.config.active_model_index -= 1
                if info.agent.config.active_model_index >= len(info.agent.config.models):
                    info.agent.config.active_model_index = max(0, len(info.agent.config.models) - 1)
                if info.agent.config.models:
                    _resolve_model_context_windows(info.agent.config.models)
                    info.agent.config.apply_active_model()
                    info.agent.rebuild_backend()
                # Mirror the whole provider set and the adjusted index so new
                # sessions do not resurrect the deleted model. The active model
                # itself follows the same scope rule as a manual switch.
                self._default_config.providers = info.agent.config.providers
                if info.agent.config.models:
                    self._sync_model_scope(info, info.agent.config.active_model_index)
                else:
                    self._default_config.active_model_index = info.agent.config.active_model_index
                self._persist_config(info)
                await self._send_models_updated(ws, info)
                logger.info("[delete_model] done, remaining=%d", len(info.agent.config.models))
            else:
                logger.warning("[delete_model] invalid index %d (max %d)", msg.model_index, len(flat))
                await self._send(ws, "error", message="Invalid model index", code="invalid_index")
        except Exception as exc:
            logger.error("[delete_model] failed: %s\n%s", exc, traceback.format_exc())
            await self._send(ws, "error", message=f"Delete model failed: {exc}", code="handler_error")

    async def _h_fetch_models(self, ws: Any, msg: ClientFetchModels) -> None:
        """Fetch the model catalogue from a provider endpoint.

        Builds a throw-away backend from the supplied credentials -- nothing is
        persisted here -- and asks it for its model list. The returned ids are
        passed through unmodified, so the settings UI decides how to render
        them. A failure to construct the backend (unknown provider type) and a
        failure to call it (network or auth error) are reported separately so
        the dialog can show actionable text instead of a generic failure.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientFetchModels` request carrying provider
                credentials and an optional ``extra_headers`` map for gateways
                that need auth headers.
        """
        from encre import create_backend
        from encre import format_backend_error

        backend = create_backend(
            msg.backend_type,
            api_key=msg.api_key,
            base_url=msg.base_url,
            model="",
            extra_headers=msg.headers or None,
        )
        if backend is None:
            await self._send(ws, "error", message=f"Unknown backend type: {msg.backend_type}", code="api_error")
        else:
            model_ids: list[str] = []
            try:
                model_ids = await backend.list_models()
            except Exception as e:
                await self._send(ws, "error", message=format_backend_error(e, "Failed to fetch models:"), code="api_error")
            finally:
                await backend.aclose()
            if model_ids:
                await self._send(ws, "models_fetched", models=model_ids)

    async def _h_validate_model(self, ws: Any, msg: ClientValidateModel) -> None:
        """Validate a model endpoint and probe its live capabilities.

        Constructs a throw-away backend from the supplied credentials and fires
        a minimal non-streaming chat to confirm the endpoint answers. On
        success the handler runs two optional live probes:

        * :func:`~encre.backends.multimodal.probe_backend_capabilities` --
          reports whether the endpoint accepts multimodal input, so the dialog
          can disable the toggle instead of failing the save.
        * :func:`~encre.backends.multimodal.probe_reasoning_levels` -- reports
          which reasoning levels the provider currently accepts; this result,
          never a static table, drives the level selector.

        The response always carries ``context_window``, resolved from the model
        registry without a network call.

        With ``msg.save_only`` ("Save Only") the connectivity chat and the
        capability probe are skipped entirely: only the context window and,
        when ``probe_reasoning`` is set, the reasoning levels are refreshed.

        Nothing is persisted here: the results are returned so the provider
        dialog can attach them to the model row before calling
        ``update_providers``. Probe failures are logged and degraded to
        ``"unknown"`` rather than failing validation, because a flaky probe
        should not block a working credential.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientValidateModel` request.
        """
        from dataclasses import replace

        from encre import create_backend
        from encre import format_backend_error
        from encre import PROBE_CHAT_TIMEOUT as _PROBE_CHAT_TIMEOUT, PROBE_REASONING_TIMEOUT as _PROBE_REASONING_TIMEOUT, PROBE_TOTAL_TIMEOUT as _PROBE_TOTAL_TIMEOUT, ProbeTimeoutError as _ProbeTimeoutError, validate_chat as _validate_chat, probe_backend_capabilities, probe_reasoning_levels
        from encre import DEFAULT_RETRY_CONFIG

        def _timed_out(kind: str) -> str:
            """Format a probe timeout message.

            Args:
                kind: The probe that timed out (``"auth"`` or ``"models"``).

            Returns:
                A human-readable message naming the model and the probe.
            """
            return f"{msg.model_id}: {kind} timed out"

        # Probes must never retry: the retry engine would turn one hung
        # endpoint into minutes of backoff, which is precisely why validation
        # always timed out. Fail fast and report the real error instead.
        probe_retry = replace(DEFAULT_RETRY_CONFIG, max_retries=0, rate_limit_retries=0)
        # The sub-page's sampling overrides belong to the candidate config:
        # stamp them on every probe backend so relays that require
        # temperature/top_p/top_k do not reject a perfectly usable model.
        _sampling = {
            k: v
            for k, v in {
                "temperature": msg.temperature,
                "top_p": msg.top_p,
                "top_k": msg.top_k,
            }.items()
            if v is not None
        }
        backend = create_backend(
            msg.backend_type,
            api_key=msg.api_key,
            base_url=msg.base_url,
            model=msg.model_id,
            extra_headers=msg.headers or None,
            retry_config=probe_retry,
            http_timeout=_PROBE_CHAT_TIMEOUT,
            **_sampling,
        )
        if backend is None:
            await self._send(
                ws,
                "model_validation_error",
                model_id=msg.model_id,
                request_id=msg.request_id,
                message=f"Unknown backend type: {msg.backend_type}",
            )
        else:
            validated = False
            caps: dict[str, str] = {}
            probe_multimodal = "unknown"
            reasoning_levels: list[str] = []
            reasoning_support = "unknown"
            # Context window comes from the model registry (no network
            # call) and is always returned, so a Save Only also persists the real
            # window rather than leaving a zero for a later load to fill in.
            context_window = 0
            try:
                context_window = int(backend.context_window_size() or 0)
            except Exception:
                context_window = 0
            try:
                if msg.save_only:
                    # Save Only refreshes exactly two things: the context window
                    # (above) and, when the thinking toggle is on, the reasoning
                    # levels (below). No connectivity chat and no other
                    # capability probe runs.
                    validated = True
                else:
                    # The whole validation is time-boxed: a hung endpoint must be
                    # able to fail the request rather than holding the WebSocket
                    # open for minutes. The chat timeout is deliberately shorter
                    # than the default backend timeout so that an unresponsive "hi"
                    # reply gets surfaced quickly.
                    try:
                        await asyncio.wait_for(
                            _validate_chat(backend, msg.max_tokens),
                            timeout=_PROBE_CHAT_TIMEOUT,
                        )
                    except asyncio.TimeoutError:
                        raise _ProbeTimeoutError(_timed_out("connectivity probe"))
                    validated = True
                    # Full capability probe runs synchronously here, so the
                    # dialog waits on the result before closing.
                    try:
                        caps = await asyncio.wait_for(
                            probe_backend_capabilities(
                                backend,
                                include_multimodal=bool(msg.multimodal),
                            ),
                            timeout=_PROBE_TOTAL_TIMEOUT,
                        )
                        if msg.multimodal:
                            probe_multimodal = caps.get("multimodal_input", "unknown")
                    except asyncio.TimeoutError:
                        logger.warning(
                            "[validate_model] capability probe timed out for %s",
                            msg.model_id,
                        )
                    except Exception:
                        logger.warning(
                            "[validate_model] capability probe failed for %s: %s",
                            msg.model_id,
                            traceback.format_exc(),
                        )
                    if msg.multimodal and probe_multimodal == "unsupported":
                        # Provider-level capability toggle: the endpoint just
                        # has no support for multimodal -- record the probe
                        # result and let the caller decide (no hard failure; the
                        # model is saved without multimodal enabled).
                        logger.info(
                            "[validate_model] multimodal unsupported for %s",
                            msg.model_id,
                        )

                # Reasoning-level verification: every candidate level is probed
                # live against the endpoint; only accepted levels are reported.
                # Providers change level support constantly, so this result --
                # never a static table -- drives the frontend level selector.
                # Skipped entirely when the capability toggle is off (no probe,
                # nothing recorded).
                if msg.probe_reasoning:
                    try:
                        reasoning_levels, reasoning_support = await asyncio.wait_for(
                            probe_reasoning_levels(
                                msg.backend_type,
                                msg.api_key,
                                msg.base_url,
                                msg.model_id,
                                headers=msg.headers or None,
                                sampling=_sampling,
                            ),
                            timeout=_PROBE_REASONING_TIMEOUT,
                        )
                        caps["reasoning"] = reasoning_support
                    except asyncio.TimeoutError:
                        logger.warning(
                            "[validate_model] reasoning probe timed out for %s",
                            msg.model_id,
                        )
                    except Exception:
                        reasoning_levels, reasoning_support = [], "unknown"
                        logger.warning(
                            "[validate_model] reasoning probe failed for %s: %s",
                            msg.model_id,
                            traceback.format_exc(),
                        )
            except _ProbeTimeoutError as e:
                await self._send(ws, "model_validation_error", model_id=msg.model_id, request_id=msg.request_id, message=str(e))
            except Exception as e:
                await self._send(
                    ws,
                    "model_validation_error",
                    model_id=msg.model_id,
                    request_id=msg.request_id,
                    message=format_backend_error(e, "Validation failed:"),
                )
            finally:
                await backend.aclose()

            if validated:
                # Validate-only: probe results go back to the caller so
                # the provider dialog can pin them to the model row before
                # persisting through ``update_providers``. Nothing is saved here.
                await self._send(
                    ws,
                    "model_validated",
                    backend_type=msg.backend_type,
                    model_id=msg.model_id,
                    request_id=msg.request_id,
                    multimodal_support=probe_multimodal,
                    reasoning_levels=reasoning_levels,
                    capabilities=caps,
                    context_window=context_window,
                )

    async def _h_update_mcp(self, ws: Any, msg: ClientUpdateMCP) -> None:
        """Replace the MCP server list, persist it, and reconnect.

        Accepts two input shapes so the settings panel and external clients can
        both round-trip easily: the standard ``mcpServers`` map
        (``{name: {config}, ...}``) and a flat list of entry dicts. In the map
        form each entry is given a default transport of ``stdio`` unless one is
        specified, and ``transport`` is normalised onto ``type``.

        Both the JSON sidecar and the main config are written before the
        reconnect, so a crash between the two leaves the JSON authoritative.
        Failures are reported as ``error`` frames without disconnecting.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientUpdateMCP` request carrying the full server
                list (empty list to remove all servers).
        """
        info = self._get_or_create_session()
        self._manager.touch(info.session_id)
        try:
            # Accept both the flat list form and the standard mcpServers map
            # form ({name: {config}, ...}).
            raw = msg.mcp_servers
            if isinstance(raw, dict):
                # Map form: promote each config under its key as "name".
                servers = []
                for name, cfg in raw.items():
                    entry: dict[str, Any] = {"name": name, **cfg}
                    # Normalise the transport field name to "type".
                    if "type" not in entry and "transport" in entry:
                        entry["type"] = entry.pop("transport")
                    if "type" not in entry:
                        entry["type"] = "stdio"
                    servers.append(entry)
            elif isinstance(raw, list):
                servers = list(raw)
            else:
                servers = []

            logger.info("[update_mcp] updating %d servers", len(servers))
            # Unified plugin pipeline: each server becomes an ``mcp-<name>``
            # declarative plugin package under the user plugin root. The package
            # manifest declares ``contributes.mcp_servers`` so the plugin loader
            # injects the entry into ``config.mcp_servers`` on every startup --
            # the folder/config store is no longer the install target; the
            # plugin root is.
            from encre import shared_plugin_registry_raw
            from encre import install_package, mcp_spec, plugins_root, uninstall_package

            registry = shared_plugin_registry_raw()
            plugins_root = plugins_root()
            wanted: dict[str, Any] = {}
            for srv in servers:
                name = str(srv.get("name", "")).strip()
                if not name:
                    continue
                spec = mcp_spec(name, srv, source="user")
                wanted[spec.plugin_name] = spec

            # Reconcile removals: plugin packages whose server disappeared.
            if plugins_root.is_dir():
                for entry in list(plugins_root.iterdir()):
                    if not (entry.is_dir() and entry.name.startswith("mcp-")):
                        continue
                    if entry.name in wanted:
                        continue
                    uninstall_package(registry, entry.name)
                    logger.info("[update_mcp] removed stale MCP plugin %s", entry.name)

            # (Re)write one declarative package for each server.
            for plugin_name, spec in wanted.items():
                result = install_package(registry, spec)
                if not result.ok:
                    logger.warning(
                        "[update_mcp] install of %s failed: %s", plugin_name, result.reason)

            # Persist: the plugin loader re-injects servers on every
            # startup, so the persisted config list remains empty -- the plugin
            # root is the single source of truth. The JSON sidecar keeps a
            # read-only mirror for external tools (Claude Code compatibility).
            info.agent.config.mcp_servers = []
            self._persist_mcp_json(info, servers)
            self._persist_config(info)
            # Runtime: live list so reconnect adopts the new set up now.
            info.agent.config.mcp_servers = servers
            await info.agent.reconnect_mcp()
            await self.broadcast_plugin_changed(registry.snapshot_states())
            await self.broadcast_plugin_ui_sync()
            await self._send(ws, "mcp_updated", mcp_servers=servers)
            logger.info("[update_mcp] done")
        except Exception as exc:
            logger.error("[update_mcp] failed: %s\n%s", exc, traceback.format_exc())
            await self._send(ws, "error", message=f"MCP update failed: {exc}", code="handler_error")

    async def _h_list_mode_hooks(self, ws: Any, msg: ClientListModeHooks) -> None:
        """List every hook the settings page manages.

        ``general`` and ``automation`` are flat lists of entries. The
        ``workspace`` scope is a set of buckets -- one per configured workspace
        -- so the page lists workspaces first and drills into one, exactly like
        the model page lists providers before their models.
        """
        try:
            await self._send(ws, "mode_hooks_list", **self._hooks_frame())
        except Exception as exc:
            logger.error("[list_mode_hooks] failed: %s\n%s", exc, traceback.format_exc())
            await self._send(ws, "error", message=f"List hooks failed: {exc}", code="handler_error")

    def _hooks_workspace(self) -> str:
        """The workspace root the connection's agent is operating in, if any."""
        info = getattr(self, "_info", None)
        config = getattr(getattr(info, "agent", None), "config", None)
        return str(getattr(config, "workspace", "") or "")

    def _agent_mode_scope(self) -> str:
        """The hook scope the LIVE agent actually runs under.

        Editing one mode's hook list must never inject those hooks into a
        session running another mode: the hook is stored for every session of
        that mode, and the agent picks it up when it is built under that mode.
        An empty string means "unknown" (tests, very early boot) and keeps the
        reload-everything behaviour.
        """
        info = getattr(self, "_info", None)
        mode = getattr(getattr(info, "agent", None), "mode", None)
        text = str(getattr(mode, "value", mode) or "").strip().lower()
        return "general" if text == "idle" else text

    @staticmethod
    def _same_path(left: str, right: str) -> bool:
        """True when two paths resolve to the same directory on this platform."""
        import os

        if not left or not right:
            return False
        return os.path.normcase(os.path.normpath(left)) == os.path.normcase(os.path.normpath(right))

    def _workspace_row(
        self,
        path: str,
        enabled: bool,
        hooks: list,
        current: str,
        exists: bool = True,
    ) -> dict:
        """One row of the work-mode list: a workspace and what it brings."""
        from encre import project_hook_file, read_project_hooks, workspace_name

        return {
            "path": path,
            "name": workspace_name(path),
            "enabled": bool(enabled),
            "hooks": list(hooks or []),
            # What the project declares in its own files: listed under the
            # bucket so the page never claims ownership of repository hooks.
            "project_hooks": read_project_hooks(path),
            "hook_file": project_hook_file(path) or "",
            "current": self._same_path(path, current),
            "exists": exists,
        }

    def _workspace_rows(self) -> list:
        """One row per workspace the app already knows about.

        The source of truth is the application's own workspace registry (the
        same encrypted list the work-mode sidebar renders), NOT the hook store:
        a freshly opened project has no hook bucket yet, and it must still show
        up so its hooks can be configured. Store buckets whose workspace was
        removed from the registry stay visible too, so their hooks are never
        orphaned. The open project is added last as a fallback.
        """
        from encre import list_workspaces

        current = self._hooks_workspace()
        buckets = {b["path"]: b for b in list_workspaces()}
        rows: list[dict] = []
        seen: list[str] = []

        try:
            from encre.protocol.handlers.workspace_store import _load_workspaces

            configured = _load_workspaces() or []
        except Exception as exc:  # pragma: no cover - defensive guard
            logger.warning("[mode_hooks] workspace registry unavailable: %s", exc)
            configured = []

        for record in configured:
            path = str(record.get("path") or "")
            if not path or any(self._same_path(path, p) for p in seen):
                continue
            seen.append(path)
            bucket = next(
                (b for p, b in buckets.items() if self._same_path(p, path)),
                None,
            )
            row = self._workspace_row(
                path,
                bucket["enabled"] if bucket else True,
                bucket["hooks"] if bucket else [],
                current,
                exists=bucket is not None,
            )
            # A user-renamed workspace retains its display name.
            row["name"] = str(record.get("name") or "") or row["name"]
            rows.append(row)

        for path, bucket in buckets.items():
            if any(self._same_path(path, p) for p in seen):
                continue
            seen.append(path)
            rows.append(self._workspace_row(path, bucket["enabled"], bucket["hooks"], current))

        if current and not any(self._same_path(current, p) for p in seen):
            # The open project has no bucket yet: list it so hooks can be added
            # right where the user is working, without an extra step.
            rows.append(self._workspace_row(current, True, [], current, exists=False))

        # Open project first, then alphabetical order of display name.
        rows.sort(key=lambda r: (not r["current"], (r["name"] or r["path"]).lower()))
        return rows

    def _hooks_frame(self) -> dict:
        """The complete ``mode_hooks_list`` payload.

        Every edit echoes the full frame: the tables are small, and one shape
        keeps all tabs in sync after any change.
        """
        from encre import MODE_SCOPES, SIMPLE_SCOPES, load_mode_hooks

        return {
            "scopes": list(MODE_SCOPES),
            "hooks": {s: load_mode_hooks(s) for s in SIMPLE_SCOPES},
            "workspaces": self._workspace_rows(),
        }

    def _agent_hook_system(self):
        info = getattr(self, "_info", None)
        return getattr(getattr(info, "agent", None), "hook_system", None)

    def _reload_mode_hooks_now(self, scope: str) -> None:
        """Re-register a flat scope's hooks on the live agent immediately.

        Editing a hook should not require restarting the session: drop the
        handlers that came from this scope's source and re-apply the list.
        """
        from encre import SIMPLE_SCOPES, apply_hooks_for_mode

        if scope not in SIMPLE_SCOPES:
            return
        hook_system = self._agent_hook_system()
        if hook_system is None:
            return
        live_scope = self._agent_mode_scope()
        if live_scope and live_scope != scope:
            # This session runs another mode: its handlers are already correct.
            return
        marker = f"<hooks:{scope}>"
        for entry in list(hook_system.list_handlers()):
            if str(entry.get("source_path", "")) == marker:
                hook_system.unregister_handler(str(entry.get("handler_id", "")))
        apply_hooks_for_mode(hook_system, scope)

    def _reload_workspace_hooks(self, edited_workspace: str | None = None) -> None:
        """Re-register the open project's hooks -- its bucket and its files.

        Only the project this connection is actually working in can be live:
        editing another workspace's list stores the change without touching the
        running session, which would otherwise lose its own handlers.
        """
        from encre import WORKSPACE_SCOPE, apply_hooks_for_mode

        hook_system = self._agent_hook_system()
        if hook_system is None:
            return
        live_scope = self._agent_mode_scope()
        if live_scope and live_scope != WORKSPACE_SCOPE:
            return
        workspace = self._hooks_workspace()
        if edited_workspace and workspace and not self._same_path(edited_workspace, workspace):
            return
        for entry in list(hook_system.list_handlers()):
            if str(entry.get("source_path", "")).startswith("<hooks:workspace"):
                hook_system.unregister_handler(str(entry.get("handler_id", "")))
        if workspace:
            from encre import load_project_hooks

            load_project_hooks(hook_system, workspace)
        apply_hooks_for_mode(hook_system, WORKSPACE_SCOPE, workspace or None)

    def _hook_scope_ok(self, scope: str) -> bool:
        from encre import SIMPLE_SCOPES

        return scope in SIMPLE_SCOPES

    async def _h_save_mode_hook(self, ws: Any, msg: ClientSaveModeHook) -> None:
        """Create or update one flat-scope entry, then hot-reload the scope."""
        from encre import upsert_mode_hook

        try:
            scope = str(getattr(msg, "scope", "") or "").strip()
            if not self._hook_scope_ok(scope):
                await self._send(
                    ws,
                    "error",
                    message=f"Unknown hook scope: {scope!r}",
                    code="bad_request",
                )
                return
            hook = dict(getattr(msg, "hook", {}) or {})
            # Project-file bookkeeping fields have no place in the store.
            for stale in ("source", "previous_source", "previous_command"):
                hook.pop(stale, None)
            saved = upsert_mode_hook(scope, hook)
            if saved is None:
                await self._send(
                    ws,
                    "error",
                    message="Invalid hook entry (check name / event_type / command / hook_type)",
                    code="bad_request",
                )
                return
            self._reload_mode_hooks_now(scope)
            await self._send(ws, "mode_hooks_list", **self._hooks_frame())
        except Exception as exc:
            logger.error("[save_mode_hook] failed: %s\n%s", exc, traceback.format_exc())
            await self._send(ws, "error", message=f"Save hook failed: {exc}", code="handler_error")

    async def _h_delete_mode_hook(self, ws: Any, msg: ClientDeleteModeHook) -> None:
        """Delete one flat-scope entry by its id, then hot-reload the scope."""
        from encre import delete_mode_hook

        try:
            scope = str(getattr(msg, "scope", "") or "").strip()
            if not self._hook_scope_ok(scope):
                await self._send(
                    ws,
                    "error",
                    message=f"Unknown hook scope: {scope!r}",
                    code="bad_request",
                )
                return
            hook_id = str(getattr(msg, "hook_id", "") or "")
            delete_mode_hook(scope, hook_id)
            self._reload_mode_hooks_now(scope)
            await self._send(ws, "mode_hooks_list", **self._hooks_frame())
        except Exception as exc:
            logger.error("[delete_mode_hook] failed: %s\n%s", exc, traceback.format_exc())
            await self._send(ws, "error", message=f"Delete hook failed: {exc}", code="handler_error")

    async def _h_save_workspace_hook(self, ws: Any, msg: ClientSaveWorkspaceHook) -> None:
        """Create or update one hook in one workspace's bucket."""
        from encre import upsert_workspace_hook

        try:
            workspace = str(getattr(msg, "workspace", "") or "").strip()
            if not workspace:
                await self._send(
                    ws,
                    "error",
                    message="No workspace given: every hook belongs to one workspace",
                    code="bad_request",
                )
                return
            hook = dict(getattr(msg, "hook", {}) or {})
            for stale in ("source", "previous_source", "previous_command"):
                hook.pop(stale, None)
            saved = upsert_workspace_hook(workspace, hook)
            if saved is None:
                await self._send(
                    ws,
                    "error",
                    message="Invalid hook entry (check name / event_type / command / hook_type)",
                    code="bad_request",
                )
                return
            self._reload_workspace_hooks(workspace)
            await self._send(ws, "mode_hooks_list", **self._hooks_frame())
        except Exception as exc:
            logger.error("[save_workspace_hook] failed: %s\n%s", exc, traceback.format_exc())
            await self._send(ws, "error", message=f"Save workspace hook failed: {exc}", code="handler_error")

    async def _h_delete_workspace_hook(self, ws: Any, msg: ClientDeleteWorkspaceHook) -> None:
        """Delete one hook from one workspace's bucket by its id."""
        from encre import delete_workspace_hook

        try:
            workspace = str(getattr(msg, "workspace", "") or "").strip()
            hook_id = str(getattr(msg, "hook_id", "") or "")
            if not workspace or not hook_id:
                await self._send(
                    ws,
                    "error",
                    message="Workspace and hook id are both required",
                    code="bad_request",
                )
                return
            delete_workspace_hook(workspace, hook_id)
            self._reload_workspace_hooks(workspace)
            await self._send(ws, "mode_hooks_list", **self._hooks_frame())
        except Exception as exc:
            logger.error("[delete_workspace_hook] failed: %s\n%s", exc, traceback.format_exc())
            await self._send(ws, "error", message=f"Delete workspace hook failed: {exc}", code="handler_error")

    async def _h_update_workspace_hooks(self, ws: Any, msg: ClientUpdateWorkspaceHooks) -> None:
        """Add, enable/disable or remove an entire workspace bucket."""
        from encre import add_workspace, remove_workspace, set_workspace_enabled

        try:
            workspace = str(getattr(msg, "workspace", "") or "").strip()
            if not workspace:
                await self._send(
                    ws,
                    "error",
                    message="No workspace given",
                    code="bad_request",
                )
                return
            if bool(getattr(msg, "remove", False)):
                if not remove_workspace(workspace):
                    await self._send(
                        ws,
                        "error",
                        message=f"Unknown workspace: {workspace!r}",
                        code="bad_request",
                    )
                    return
            else:
                enabled = bool(getattr(msg, "enabled", True))
                if not set_workspace_enabled(workspace, enabled):
                    # The workspace exists in the app but has no hook bucket
                    # yet: flipping its switch is how the bucket gets created.
                    if not add_workspace(workspace):
                        await self._send(
                            ws,
                            "error",
                            message=f"Unknown workspace: {workspace!r}",
                            code="bad_request",
                        )
                        return
                    if not enabled:
                        set_workspace_enabled(workspace, False)
            self._reload_workspace_hooks(workspace)
            await self._send(ws, "mode_hooks_list", **self._hooks_frame())
        except Exception as exc:
            logger.error("[update_workspace_hooks] failed: %s\n%s", exc, traceback.format_exc())
            await self._send(ws, "error", message=f"Update workspace failed: {exc}", code="handler_error")

    async def _h_plugin_config_get(self, ws: Any, msg: ClientPluginConfigGet) -> None:
        """Read one plugin-config value from the encrypted config store.

        Plugin config lives under namespaced keys such as
        ``plugin_config/<plugin>/<field>`` inside the ``plugin_config`` group
        file, so the desktop surface and the plugin runtime (via the
        PluginContext SDK) read/write the exact same store.
        """
        try:
            value = load_config().get(str(msg.key))
            await self._send(ws, "plugin_config_loaded", key=str(msg.key), value=value)
        except Exception as exc:
            logger.error("[plugin_config_get] failed: %s\n%s", exc, traceback.format_exc())
            await self._send(ws, "error", message=f"plugin config read failed: {exc}", code="handler_error")

    async def _h_plugin_config_set(self, ws: Any, msg: ClientPluginConfigSet) -> None:
        """Persist one plugin-config value and confirm to the sender."""
        try:
            config_store.set_plugin_config(str(msg.key), msg.value)
            await self._send(ws, "plugin_config_saved", key=str(msg.key))
        except Exception as exc:
            logger.error("[plugin_config_set] failed: %s\n%s", exc, traceback.format_exc())
            await self._send(ws, "error", message=f"plugin config save failed: {exc}", code="handler_error")

    async def _h_update_agent(self, ws: Any, msg: ClientUpdateAgent) -> None:
        """Update the live agent configuration and persist it.

        Each field is applied independently: a missing or empty value is
        ignored so a partial update never wipes an already set prompt or
        mode. ``max_turns`` uses a ``> 0`` guard rather than a truthiness check
        because 0 is also a meaningful "unbounded" sentinel in the config model.

        The response echoes the resulting values (not just what changed) so the
        settings panel can reconcile its local state with the server in one
        frame.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientUpdateAgent` request; every field is
                optional.
        """
        info = self._get_or_create_session()
        self._manager.touch(info.session_id)
        if msg.system_prompt is not None:
            info.agent.config.system_prompt = msg.system_prompt
            if not self._workspace_path:
                self._default_config.system_prompt = msg.system_prompt
        if msg.specialty is not None and msg.specialty:
            info.agent.config.default_specialty = msg.specialty
            if not self._workspace_path:
                self._default_config.default_specialty = msg.specialty
        if msg.permission_mode is not None and msg.permission_mode:
            info.agent.config.permission_mode = msg.permission_mode
            if not self._workspace_path:
                self._default_config.permission_mode = msg.permission_mode
        if msg.max_turns is not None:
            try:
                max_turns = int(msg.max_turns)
            except (TypeError, ValueError):
                max_turns = -1
            if max_turns >= 0:
                info.agent.config.max_turns = max_turns
                if not self._workspace_path:
                    self._default_config.max_turns = max_turns
        info.agent.loop._sys_prompt_cache = None
        self._persist_config(info)
        # A workspace-bound session inherits these fields from the project
        # own ``.encre/config.json`` (see ``_apply_workspace_config``), which
        # overrides the global config on every workspace open / session resume.
        # ``_persist_config`` only writes the global store, so without mirroring
        # the change into the workspace overlay a permission-mode (or prompt /
        # specialty / max-turns) edit was silently reverted on the next restart
        # -- the user set full access yet was asked to authorize again every
        # launch. Mirror the workspace-owned fields the caller actually sent
        # so the overlay matches the applied config.
        if self._workspace_path:
            ws_patch: dict[str, Any] = {}
            if msg.system_prompt is not None:
                ws_patch["system_prompt"] = msg.system_prompt or None
            if msg.specialty is not None and msg.specialty:
                ws_patch["specialty"] = msg.specialty
            if msg.permission_mode is not None and msg.permission_mode:
                ws_patch["permission_mode"] = msg.permission_mode
            if msg.max_turns is not None and msg.max_turns >= 0:
                ws_patch["max_turns"] = msg.max_turns
            if ws_patch:
                try:
                    await asyncio.to_thread(
                        _save_workspace_config,
                        self._workspace_path,
                        ws_patch,
                    )
                except Exception as exc:
                    logger.error(
                        "[update_agent] failed to mirror config into workspace %s: %s",
                        self._workspace_path,
                        exc,
                    )
        await self._send(
            ws,
            "agent_updated",
            config={
                "system_prompt": info.agent.config.system_prompt,
                "specialty": info.agent.config.default_specialty,
                "permission_mode": info.agent.config.permission_mode,
                "max_turns": info.agent.config.max_turns,
            },
        )

    async def _h_export_data(self, ws: Any, msg: ClientExportData) -> None:
        """Export the entire data directory as a plaintext zip archive.

        Decrypts every file into a plaintext zip on disk, then hands back its
        path so the UI can attach it to a download. The heavy work runs in a
        worker thread (``asyncio.to_thread``) so the event loop stays
        responsive during large exports.

        Progress is streamed as ``data_export_progress`` events, throttled to
        roughly 150 ms so thousands of small files cannot flood the socket. The
        final tick is always emitted regardless of the throttle.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientExportData` request; ``request_id`` is
                echoed back on the result frame so the UI can match it against
                the progress stream.
        """
        from encre.migration import export_all

        loop = asyncio.get_running_loop()
        last_state: dict[str, object] = {"pct": -1, "t": 0.0}

        def _export_progress(done: int, total: int, cur: str) -> None:
            """Stream export progress events, throttled at ~150 ms."""
            pct = int(done * 100 / max(total, 1))
            now = loop.time()
            # Throttle to ~150 ms so thousands of small files cannot flood the
            # socket; the final tick is always emitted.
            if done < total and now - last_state["t"] < 0.15 and pct == last_state["pct"]:
                return
            last_state["pct"] = pct
            last_state["t"] = now
            loop.call_soon_threadsafe(
                lambda cur=cur: loop.create_task(
                    self._send(
                        ws,
                        "data_export_progress",
                        done=done,
                        total=total,
                        percent=pct,
                        file=cur,
                    )
                )
            )

        try:
            zpath = await asyncio.to_thread(export_all, None, _export_progress)
            await self._send(
                ws,
                "data_exported_zip",
                zip_path=str(zpath),
                filename=zpath.name,
                request_id=msg.request_id,
            )
        except Exception as e:
            logger.error("[export_data] failed: %s", e)
            await self._send(ws, "error", message=str(e), code="export_data_error")

    async def _h_import_data(self, ws: Any, msg: ClientImportData) -> None:
        """Import a data archive, re-encrypting with this machine's key.

        Reads the plaintext zip from the user-picked path (the same machine
        that produced it), re-encrypts every file under this machine's fresh
        key, and writes it into the data directory. ``msg.mode`` selects the
        conflict policy (overwrite vs. skip).

        Progress is streamed as ``data_import_progress`` events with the same
        150 ms throttle as export. The final ``data_import_done`` frame reports
        counts for restored, skipped, overwritten and kept files so the UI can
        summarise the outcome.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientImportData` request carrying the zip path and
                the conflict mode.
        """
        from encre.migration import import_all

        if not msg.zip_path:
            await self._send(ws, "error", message="No zip path provided", code="invalid_request")
            return
        loop = asyncio.get_running_loop()
        last_state = {"pct": -1, "t": 0.0}

        def _import_progress(done: int, total: int, cur: str) -> None:
            """Stream import progress events, throttled at ~150 ms."""
            pct = int(done * 100 / max(total, 1))
            now = loop.time()
            if done < total and now - last_state["t"] < 0.15 and pct == last_state["pct"]:
                return
            last_state["pct"] = pct
            last_state["t"] = now
            loop.call_soon_threadsafe(
                lambda cur=cur: loop.create_task(
                    self._send(
                        ws,
                        "data_import_progress",
                        done=done,
                        total=total,
                        percent=pct,
                        file=cur,
                    )
                )
            )

        try:
            result = await asyncio.to_thread(import_all, msg.zip_path, msg.mode, _import_progress)
            await self._send(
                ws,
                "data_import_done",
                files=result["files"],
                restored=result["restored"],
                skipped=result["skipped"],
                overwritten=result["overwritten"],
                kept=result["kept"],
            )
        except Exception as e:
            logger.error("[import_data] failed: %s", e)
            await self._send(ws, "error", message=str(e), code="import_data_error")

    async def _h_agent_list(self, ws: Any, msg: ClientAgentList) -> None:
        """Return the saved agent profiles and the active index."""
        info = self._get_or_create_session()
        agents = [a.to_dict() for a in info.agent.config.agents]
        await self._send(ws, "agents_list", agents=agents, active_index=info.agent.config.active_agent_index)

    async def _h_agent_create(self, ws: Any, msg: ClientAgentCreate) -> None:
        """Append a new agent profile and persist the whole list."""
        info = self._get_or_create_session()
        agent_data = dict(msg.agent)
        agent = AgentConfig.from_dict(agent_data)
        info.agent.config.agents.append(agent)
        self._persist_config(info)
        agents = [a.to_dict() for a in info.agent.config.agents]
        await self._send(ws, "agents_updated", agents=agents, active_index=info.agent.config.active_agent_index)

    async def _h_agent_delete(self, ws: Any, msg: ClientAgentDelete) -> None:
        """Delete an agent profile by index and persist.

        An out-of-range index is logged and ignored rather than raising, so a
        stale UI cannot corrupt the list. The active index is clamped when the
        last profile is removed. The full list is always echoed back, even on a
        no-op delete, so the client can reconcile.
        """
        info = self._get_or_create_session()
        idx = msg.index
        total_before = len(info.agent.config.agents)
        logger.info("[agent_delete] index=%d, total_before=%d", idx, total_before)
        if 0 <= idx < total_before:
            deleted_name = info.agent.config.agents[idx].name
            del info.agent.config.agents[idx]
            logger.info("[agent_delete] deleted agent '%s' at index %d", deleted_name, idx)
            if info.agent.config.active_agent_index >= len(info.agent.config.agents):
                info.agent.config.active_agent_index = len(info.agent.config.agents) - 1
                logger.info("[agent_delete] adjusted active_agent_index to %d", info.agent.config.active_agent_index)
            self._persist_config(info)
        else:
            logger.warning("[agent_delete] invalid index %d (total=%d)", idx, total_before)
        agents = [a.to_dict() for a in info.agent.config.agents]
        await self._send(ws, "agents_updated", agents=agents, active_index=info.agent.config.active_agent_index)
        logger.info("[agent_delete] done, remaining=%d", len(agents))

    async def _h_agent_update(self, ws: Any, msg: ClientAgentUpdate) -> None:
        """Update an agent profile in place and persist.

        An out-of-range index is a silent no-op so a stale client cannot shift
        the list. The response echoes the full list regardless of whether
        anything changed, keeping the client and server trivially reconcilable.
        """
        info = self._get_or_create_session()
        idx = msg.index
        if 0 <= idx < len(info.agent.config.agents):
            agent_data = dict(msg.agent)
            updated = AgentConfig.from_dict(agent_data)
            info.agent.config.agents[idx] = updated
            self._persist_config(info)
        agents = [a.to_dict() for a in info.agent.config.agents]
        await self._send(ws, "agents_updated", agents=agents, active_index=info.agent.config.active_agent_index)

    async def _h_agent_set_active(self, ws: Any, msg: ClientAgentSetActive) -> None:
        """Activate an agent profile by index and persist.

        ``-1`` is a valid index meaning "no profile" (the default agent), which
        is why the lower bound is ``-1`` rather than ``0``. An out-of-range
        positive index is ignored so a stale client cannot point at a profile
        that no longer exists.
        """
        info = self._get_or_create_session()
        idx = msg.index
        if -1 <= idx < len(info.agent.config.agents):
            info.agent.config.active_agent_index = idx
            self._persist_config(info)
        agents = [a.to_dict() for a in info.agent.config.agents]
        await self._send(ws, "agents_updated", agents=agents, active_index=info.agent.config.active_agent_index)

    async def _h_update_sub_agents(self, ws: Any, msg: ClientUpdateSubAgents) -> None:
        """Replace the sub-agent list, persist, and send the visible set.

        The whole list is written in one pass (no merge), so the request is
        authoritative. Profiles marked ``hidden`` are persisted but filtered
        out of the response, since they exist for internal routing and should
        not appear in the picker.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientUpdateSubAgents` request carrying the full
                replacement list (an empty list removes all).
        """
        info = self._get_or_create_session()
        self._manager.touch(info.session_id)
        try:
            logger.info("[update_sub_agents] updating, count=%d", len(msg.sub_agents))
            sub_agents = [SubAgentConfig.from_dict(s) if isinstance(s, dict) else s for s in msg.sub_agents]
            # Unified plugin pipeline: each sub-agent becomes an
            # ``agent-<name>`` declarative plugin package under the user plugin
            # root. The manifest declares ``contributes.agents`` so the plugin
            # loader injects the definition into ``config.sub_agents`` on every
            # startup -- alongside the main agent, never altering its identity.
            # The persisted ``sub_agents`` list stays empty; the plugin root is
            # the sole source of truth.
            from encre import shared_plugin_registry_raw
            from encre import agent_spec, install_package, plugins_root, uninstall_package

            registry = shared_plugin_registry_raw()
            plugins_root = plugins_root()
            wanted: dict[str, Any] = {}
            for sa in sub_agents:
                data = sa.to_dict() if isinstance(sa, SubAgentConfig) else dict(sa)
                name = str(data.get("name", "")).strip()
                if not name:
                    continue
                spec = agent_spec(data, source="user")
                wanted[spec.plugin_name] = spec

            # Reconcile removals: plugin packages whose agent disappeared.
            if plugins_root.is_dir():
                for entry in list(plugins_root.iterdir()):
                    if not (entry.is_dir() and entry.name.startswith("agent-")):
                        continue
                    if entry.name in wanted:
                        continue
                    uninstall_package(registry, entry.name)
                    logger.info("[update_sub_agents] removed stale agent plugin %s", entry.name)

            # (Re)write one declarative package for each sub-agent.
            for plugin_name, spec in wanted.items():
                result = install_package(registry, spec)
                if not result.ok:
                    logger.warning(
                        "[update_sub_agents] install of %s failed: %s",
                        plugin_name, result.reason)

            # Persist empty; the plugin loader re-injects them on startup.
            info.agent.config.sub_agents = []
            self._persist_config(info)
            # Runtime: live list so the picker reflects the change right away;
            # reload_plugins() then re-injects the plugin packages with name
            # reconciliation so nothing gets duplicated.
            info.agent.config.sub_agents = sub_agents
            info.agent.reload_plugins()
            await self.broadcast_plugin_changed(registry.snapshot_states())
            await self.broadcast_plugin_ui_sync()
            sub_agents_dict = [s.to_dict() if isinstance(s, SubAgentConfig) else s for s in sub_agents if not getattr(s, "hidden", False)]
            await self._send(ws, "sub_agents_updated", sub_agents=sub_agents_dict)
            logger.info("[update_sub_agents] done")
        except Exception as exc:
            logger.error("[update_sub_agents] failed: %s\n%s", exc, traceback.format_exc())
            await self._send(ws, "error", message=f"Sub agents update failed: {exc}", code="handler_error")

    async def _h_get_usage_stats(self, ws: Any, msg: ClientGetUsageStats) -> None:
        """Return aggregated usage statistics across all sessions."""
        await self._send(ws, "usage_stats", stats=self._build_usage_stats())

    def _build_usage_stats(self) -> dict[str, Any]:
        """Aggregate usage stats and resolve model display names.

        Reads the raw telemetry rollup and enriches it with human-readable
        model names from the live config. A model that is no longer in the
        user's config is kept as its raw id with ``model_status`` of
        ``"deleted"`` -- the historical record must survive config churn rather
        than silently becoming ``(unknown model)``. ``"unknown"`` ids get
        ``model_status`` of ``"unknown"``.

        The per-model breakdown is re-keyed onto display names so tokens from
        the same model but different ids do not split into separate bars. Any
        failure returns a fully zeroed shape so the UI never has to handle a
        missing field.
        """
        try:
            from encre import EncreTelemetry

            stats = EncreTelemetry.get_all_sessions_usage()
            model_names: dict[str, str] = {}
            if self._default_config:
                for mc in self._default_config.models:
                    mid = (mc.model_id or "").strip()
                    if mid and mc.name:
                        model_names[mid] = mc.name
            if stats.get("sessions"):
                for s in stats["sessions"]:
                    raw = (s.get("model", "") or "").strip()
                    if not raw or raw == "unknown":
                        s["model"] = "(unknown model)"
                        s["model_status"] = "unknown"
                    elif raw in model_names:
                        s["model"] = model_names[raw]
                        s["model_status"] = "active"
                    else:
                        # Model is no longer in the user's config: keep the raw
                        # id so the historical record is preserved.
                        s["model"] = raw
                        s["model_status"] = "deleted"
            if stats.get("model_breakdown"):
                mb: dict[str, dict[str, Any]] = {}
                for raw, data in stats["model_breakdown"].items():
                    if not raw or raw == "unknown":
                        display = "(unknown model)"
                    elif raw in model_names:
                        display = model_names[raw]
                    else:
                        display = raw
                    if display in mb:
                        for k in ("input_tokens", "output_tokens", "total_tokens", "turns"):
                            mb[display][k] = mb[display].get(k, 0) + data.get(k, 0)
                    else:
                        mb[display] = dict(data)
                stats["model_breakdown"] = mb
            return stats
        except Exception:
            return {
                "total_sessions": 0,
                "total_tokens": 0,
                "total_input_tokens": 0,
                "total_output_tokens": 0,
                "total_tool_calls": 0,
                "tool_call_breakdown": {},
                "model_breakdown": {},
                "sessions": [],
            }
