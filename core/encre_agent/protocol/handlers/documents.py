#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

__doc__ = """Office document editing handlers for the desktop Office viewer.

Mixed into ``EncreWSHandler`` to answer ``ClientDocumentEdit``: one command
from the viewer's editing ribbon (Word "append text", Excel "write sheet",
PowerPoint "add slide", ...) is executed by the *same* plugin tool the agent
calls -- ``document`` (ea-tool-document), ``spreadsheet``
(ea-tool-spreadsheet) or ``presentation`` (ea-tool-presentation).  There is no
second editor implementation: the viewer's buttons are thin clients of those
three tools, so a button and an agent turn produce byte-identical results.

Data flow:
- The renderer sends ``document_edit`` with ``request_id``, ``tool``,
  ``action``, ``file_path`` and ``params``.
- The handler looks the tool up in this connection's agent tool registry; if
  the plugin has not been activated yet (``EncreAgent(defer_plugins=True)``)
  it is activated through the shared plugin registry and the lookup retried.
- ``await tool.execute(**{**params, "action": action, "file_path": path})``
  runs the real write on disk.
- The reply ``document_edit_result`` echoes ``request_id`` so the viewer can
  reload the file and mark the feed entry done.

Public API:
- :class:`DocumentHandlers`
"""

from typing import Any

from encre_agent.server.protocol import ClientDocumentEdit
from encre.logging_config import get_logger

logger = get_logger(__name__)

#: Plugin tool names the Office viewer is allowed to invoke.  Restricting the
#: frame to these three keeps ``document_edit`` from becoming a generic tool
#: execution surface for an arbitrary plugin tool.
_EDIT_TOOLS = frozenset({"document", "spreadsheet", "presentation"})

#: Tool name -> plugin that owns it (used when the tool is not yet in the
#: agent's registry because plugin activation is lazy).
_TOOL_PLUGINS = {
    "document": "ea-tool-document",
    "spreadsheet": "ea-tool-spreadsheet",
    "presentation": "ea-tool-presentation",
}


class DocumentHandlers:
    """Handlers for the Office viewer's plugin-backed editing commands.

    Mixed into ``EncreWSHandler``; the class itself is stateless.  All lookups
    go through the connection's current :class:`SessionInfo` agent, falling
    back to the shared plugin registry when a plugin tool is not registered on
    the agent yet.
    """

    def _resolve_edit_tool(self, name: str) -> Any | None:
        """Return the executable tool object for ``name``, activating lazily."""
        tool = None
        try:
            info = self._info
        except Exception:
            info = None
        if info is not None:
            agent = getattr(info, "agent", None)
            registry = getattr(agent, "tool_registry", None)
            if registry is not None:
                try:
                    tool = registry.get_tool(name)
                except Exception:
                    tool = None
                if tool is None:
                    tools = registry.list_tools()
                    tool = tools.get(name)
        if tool is not None:
            return tool

        # Lazy plugin activation: the agent may not have loaded the bundled
        # tool plugin yet.  Activate it through the shared registry (the same
        # instance the agent reads from) and look the tool up again.
        plugin_name = _TOOL_PLUGINS.get(name)
        if not plugin_name:
            return None
        try:
            from encre import shared_plugin_registry

            # The discovering accessor (not ``*_raw``) runs plugin discovery
            # once per process, which must happen before ``activate`` can find
            # the bundled ea-tool-* packages.
            shared = shared_plugin_registry()
            active = shared.list_activated()
            if plugin_name not in active:
                shared.activate(plugin_name)
        except Exception:
            logger.debug("lazy activation of %s failed", plugin_name, exc_info=True)
            return None

        # Re-read the registry's tool list after activation.
        try:
            for candidate in shared.get_all_tools():
                if getattr(candidate, "name", "") == name and hasattr(candidate, "execute"):
                    return candidate
        except Exception:
            logger.debug("tool lookup after activation failed", exc_info=True)
        return None

    async def _fan_out_edit(self, msg_type: str, **fields: Any) -> None:
        """Broadcast one standard tool_* frame to every live connection.

        Used to surface the viewer's ribbon-driven edits in the chat/live feed
        with the same event shape as a model tool call.  Best-effort: a failed
        broadcast never fails the edit itself (the file is already written).
        """
        try:
            from encre_agent.protocol.handlers.base import _BroadcastWs

            broadcaster = _BroadcastWs(self)
            await self._send(broadcaster, msg_type, **fields)
        except Exception:
            logger.debug("broadcast of %s failed", msg_type, exc_info=True)

    async def _h_document_edit(self, ws: Any, msg: ClientDocumentEdit) -> None:
        """Execute one Office plugin tool call and report the outcome.

        Args:
            ws: The connection to answer.
            msg: ``ClientDocumentEdit`` with the tool name, action, target
                file path and remaining tool parameters.

        Returns:
            None.  Sends ``document_edit_result`` with ``request_id``, ``ok``,
            ``tool``, ``action`` and the tool's result string (or ``error``).
        """
        tool_name = (msg.tool or "").strip()
        path = (msg.file_path or "").strip()
        action = (msg.action or "").strip()
        if tool_name not in _EDIT_TOOLS:
            await self._send(
                ws,
                "document_edit_result",
                request_id=msg.request_id,
                ok=False,
                tool=tool_name,
                action=action,
                result="",
                error=f"Unsupported document tool: {tool_name!r}",
            )
            return
        if not path:
            await self._send(
                ws,
                "document_edit_result",
                request_id=msg.request_id,
                ok=False,
                tool=tool_name,
                action=action,
                result="",
                error="Missing file_path",
            )
            return

        tool = self._resolve_edit_tool(tool_name)
        if tool is None or not hasattr(tool, "execute"):
            await self._send(
                ws,
                "document_edit_result",
                request_id=msg.request_id,
                ok=False,
                tool=tool_name,
                action=action,
                result="",
                error=f"Plugin tool '{tool_name}' is not available",
            )
            return

        kwargs: dict[str, Any] = dict(msg.params or {})
        kwargs["action"] = action
        kwargs["file_path"] = path
        call_id = f"docedit:{msg.request_id or ''}"
        if msg.prompt:
            await self._fan_out_edit(
                "tool_call_start",
                id=call_id,
                name=tool_name,
                session_id=msg.session_id,
            )
        try:
            result = await tool.execute(**kwargs)
            text = "" if result is None else str(result)
            ok = not text.lstrip().startswith("Error")
            if msg.prompt:
                # The viewer's own ribbon buttons are not model tool calls, so
                # they would leave no trace in the chat transcript.  Fan the
                # same call out to every connection as the standard
                # tool_call_* frames -- the agent turn's event shape -- so the
                # viewer's live feed shows it exactly like an agent edit.
                await self._fan_out_edit(
                    "tool_call_end",
                    id=call_id,
                    session_id=msg.session_id,
                )
                await self._fan_out_edit(
                    "tool_result",
                    id=call_id,
                    content=text,
                    is_error=not ok,
                    session_id=msg.session_id,
                )
            await self._send(
                ws,
                "document_edit_result",
                request_id=msg.request_id,
                ok=ok,
                tool=tool_name,
                action=action,
                result=text,
                error="" if ok else text,
            )
        except Exception as exc:
            logger.error("%s %s failed: %s", tool_name, action, exc, exc_info=True)
            await self._send(
                ws,
                "document_edit_result",
                request_id=msg.request_id,
                ok=False,
                tool=tool_name,
                action=action,
                result="",
                error=str(exc),
            )
