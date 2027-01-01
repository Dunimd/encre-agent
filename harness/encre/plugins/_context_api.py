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

from collections.abc import Callable
from typing import Any
from encre.logging_config import get_logger

logger = get_logger('encre.plugins')


_UNDO = Callable[[], None]


def _noop_undo() -> None:
    """Undo closure for registrations the host cannot reverse."""


class _ApiBase:
    """Shared no-host guard for context APIs."""

    _label = "api"

    def __init__(self, host: Any, plugin_name: str) -> None:
        self._host = host
        self._plugin = plugin_name

    def _absent(self) -> _UNDO:
        logger.warning(
            "Plugin '%s': %s host not available in this embedding — the "
            "registration was silently dropped (pass a host dict to "
            "activate()/emit_activation_event)",
            self._plugin,
            self._label,
        )
        return _noop_undo


class _ToolsApi(_ApiBase):
    """``encre.tools`` — register tools into the live tool registry."""

    _label = "tools"

    def register(self, tool: Any) -> _UNDO:
        """Register *tool*; returns its undo closure."""
        if not self._ctx._gate("tools"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        wrap = getattr(self._ctx, "_guard_wrap", None)
        if callable(wrap):
            tool = wrap(tool)
        try:
            return self._ctx.record_undo(self._host.plugin_register_tool(tool, source=self._plugin))
        except TypeError:
            return self._ctx.record_undo(self._host.register_tool(tool))


class _BackendsApi(_ApiBase):
    """``encre.backends`` — register model backend classes."""

    _label = "backends"

    def register(self, name: str, backend_class: type) -> _UNDO:
        """Register backend class under *name*; returns undo."""
        if not self._ctx._gate("backends"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(self._host.plugin_register_backend(name, backend_class, source=self._plugin))


class _LoopApi(_ApiBase):
    """``encre.loop`` — intercept loop phases via the event backbone."""

    _label = "loop"

    def intercept(
        self,
        phase: str,
        handler: Callable[..., Any],
        *,
        priority: int = 100,
        timeout: float = 5.0,
    ) -> _UNDO:
        """Register *handler* as a phase hook on the backbone; returns undo.

        Args:
            phase: The lifecycle phase to intercept.
            handler: The plugin handler callable.
            priority: Lower runs earlier (default ``100``); the built-in
                arbitration layer keeps priority over plugin handlers.
            timeout: Per-invocation wall-clock budget in seconds.
        """
        if not self._ctx._gate("loop"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        self._host.on(
            phase,
            handler,
            source=self._plugin,
            priority=priority,
            timeout=timeout,
        )
        return self._ctx.record_undo(lambda: self._host.off(phase, handler))


class _EventsApi(_ApiBase):
    """``encre.events`` — typed plugin event pub/sub (always permitted)."""

    _label = "events"

    def subscribe(self, event_type: str, handler: Callable[..., Any]) -> _UNDO:
        """Subscribe to *event_type*; returns the unsubscribe closure."""
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(self._host.subscribe(event_type, handler, source=self._plugin))

    def emit(self, event_type: str, payload: dict[str, Any] | None = None) -> None:
        """Emit a plugin event (best effort; never raises into the plugin)."""
        if self._host is None:
            return
        try:
            self._host.emit(event_type, payload or {}, source=self._plugin)
        except Exception:
            logger.debug("Plugin '%s' emit %s failed", self._plugin, event_type, exc_info=True)


class _PermissionsApi(_ApiBase):
    """``encre.permissions`` — register permission policies."""

    _label = "permissions"

    def register(self, policy: Any) -> _UNDO:
        """Register *policy*; returns undo."""
        if not self._ctx._gate("permissions"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(self._host.plugin_register_policy(policy, source=self._plugin))


class _CommandsApi(_ApiBase):
    """``encre.commands`` — register slash commands."""

    _label = "commands"

    def register(self, command: dict[str, Any]) -> _UNDO:
        """Register a slash-command definition; returns undo."""
        if not self._ctx._gate("commands"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(self._host.plugin_register_command(command, source=self._plugin))


class _SubAgentsApi(_ApiBase):
    """``encre.sub_agents`` — register sub-agent definitions."""

    _label = "sub_agents"

    def register(self, definition: dict[str, Any]) -> _UNDO:
        """Register a sub-agent definition; returns undo."""
        if not self._ctx._gate("sub_agents"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(self._host.plugin_register_sub_agent(definition, source=self._plugin))


class _TemplatesApi(_ApiBase):
    """``encre.templates`` -- register prompt templates."""

    _label = "templates"

    def register(self, name: str, template: str) -> _UNDO:
        """Register prompt template under *name*; returns undo."""
        if not self._ctx._gate("templates"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(self._host.plugin_register_template(name, template, source=self._plugin))

    def render(self, name: str, **variables: Any) -> str:
        """Render a registered template with ``{var}`` substitution.

        Usable by any plugin at runtime (and by the prompt pipeline when
        expanding ``{{tpl:NAME}}`` references in command prompt bodies).
        Unknown names or bad format strings return an empty string rather
        than raising into the caller.
        """
        if self._host is None:
            return ""
        try:
            template = self._host._templates.get(name)
        except Exception:
            return ""
        if not isinstance(template, str):
            return ""
        try:
            return template.format(**variables)
        except Exception:
            logger.debug("Template %r render failed", name, exc_info=True)
            return ""


class _ContextProvidersApi(_ApiBase):
    """``encre.context_providers`` -- inject context messages (S6).

    Plugins register providers that the agent loop calls to assemble
    additional context messages before each turn.  Each provider has a
    ``name``, ``priority`` (lower = earlier), and ``provide(context_state)``
    that returns a list of message dicts.
    """

    _label = "context_providers"

    def register(self, provider: Any) -> _UNDO:
        """Register a context *provider*; returns undo."""
        if not self._ctx._gate("context_providers"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        wrap = getattr(self._ctx, "_guard_wrap", None)
        if callable(wrap):
            provider = wrap(provider)
        return self._ctx.record_undo(self._host.plugin_register_context_provider(provider, source=self._plugin))


class _UIProvidersApi(_ApiBase):
    """``encre.ui_providers`` -- inject desktop UI components (S7).

    Plugins register UI providers that the Electron renderer loads as
    dynamic modules.  Each provider has a ``name``, ``entry_point``
    (JS/TS module path), and ``mount_point`` (where in the UI tree it
    attaches: sidebar / panel / settings / chat-overlay).
    """

    _label = "ui_providers"

    def register(self, provider: Any) -> _UNDO:
        """Register a UI *provider*; returns undo."""
        if not self._ctx._gate("ui_providers"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(self._host.plugin_register_ui_provider(provider, source=self._plugin))


class _UIContributionsApi(_ApiBase):
    """``encre.ui_contributions`` -- declarative UI contributions.

    A contribution is a JSON-safe ``{kind, spec}`` declaration the renderer
    renders into an existing first-party surface: ``theme`` (CSS variable
    overrides), ``settings`` (rows in the General page or a dedicated page),
    ``context_menu`` (extra menu items) and ``search_mode`` (extra search
    modes).  Plugins declare data only; the renderer keeps full control of
    the markup.
    """

    _label = "ui_contributions"

    def register(self, kind: str, spec: Any) -> _UNDO:
        """Register a *contribution* of *kind*; returns undo."""
        if not self._ctx._gate("ui_contributions"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(self._host.plugin_register_contribution(kind, spec, source=self._plugin))


class _GatewayAdaptersApi(_ApiBase):
    """``encre.gateway_adapters`` -- register IM platform adapters (S8).

    Plugins register gateway adapters that connect the agent to IM
    platforms (Telegram, WeChat, QQ Bot, Slack, Discord, etc.).  Each
    adapter implements ``connect()`` / ``disconnect()`` / ``send_message()``
    / ``receive_message()``.
    """

    _label = "gateway_adapters"

    def register(self, adapter: Any) -> _UNDO:
        """Register a gateway *adapter*; returns undo."""
        if not self._ctx._gate("gateway_adapters"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(self._host.plugin_register_gateway_adapter(adapter, source=self._plugin))


class _MemoryStoresApi(_ApiBase):
    """``encre.memory_stores`` -- register memory storage backends (S9).

    Plugins register alternative memory stores (vector DB, graph DB,
    custom backends).  Each store implements ``store()`` / ``retrieve()``
    / ``search()`` / ``delete()``.
    """

    _label = "memory_stores"

    def register(self, store: Any) -> _UNDO:
        """Register a memory *store*; returns undo."""
        if not self._ctx._gate("memory_stores"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(self._host.plugin_register_memory_store(store, source=self._plugin))


class _WatchProvidersApi(_ApiBase):
    """``encre.watch_providers`` -- register external-source watchers.

    A provider declares ``kind`` plus an async ``poll(target, params, state)``
    returning a :class:`~encre.watch.WatchObservation`. The content-watch
    engine schedules it like the builtin ``url_diff`` / ``rss`` providers;
    deactivating the plugin removes the provider through the recorded undo.
    """

    _label = "watch_providers"

    def register(self, provider: Any) -> _UNDO:
        """Register a watch *provider*; returns undo."""
        if not self._ctx._gate("watch_providers"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(
            self._host.plugin_register_watch_provider(provider, source=self._plugin)
        )


class _WSHandlersApi(_ApiBase):
    """``encre.ws_handlers`` -- register custom WS message handlers.

    Plugins register handlers for custom client message types.  When the
    server's main dispatch table misses a message, plugin handlers are
    checked by message type string.

    A plugin handler is declared as ``handler(action, payload)`` (sync or
    async); the return value is sent back to the caller as a
    ``plugin_ui_result`` frame.  For the built-in UI action channel, register
    ``"plugin_ui_action"``: the server routes each frame by its ``plugin``
    field to the owning plugin's handler.
    """

    _label = "ws_handlers"

    def register(self, message_type: str, handler: Any) -> _UNDO:
        """Register a WS handler for *message_type*; returns undo."""
        if not self._ctx._gate("ws_handlers"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(
            self._host.plugin_register_ws_handler(
                message_type,
                _adapt_ws_handler(handler),
                source=self._plugin,
            )
        )


def _adapt_ws_handler(handler: Any) -> Any:
    """Adapt a plugin ``(action, payload)`` handler to the host's 3-arg call shape.

    The server invokes every plugin handler as ``(ws_handler, ws, frame)``.
    Plugins must not see the transport, so the frame's ``action`` and
    ``payload`` are unpacked here and the plugin's return value is passed
    back to the server, which turns it into a ``plugin_ui_result`` frame.
    """
    if not callable(handler):
        raise TypeError("ws handler must be callable")

    async def _adapter(_ws_handler: Any, _ws: Any, frame: dict[str, Any]) -> Any:
        action = str(frame.get("action", "") or "")
        payload = frame.get("payload")
        if not isinstance(payload, dict):
            payload = {} if payload is None else {"value": payload}
        result = handler(action, payload)
        if hasattr(result, "__await__"):
            result = await result
        return result

    return _adapter


class _HTTPRoutesApi(_ApiBase):
    """``encre.http_routes`` -- register custom HTTP admin routes.

    Plugins register HTTP route handlers.  When the server's hardcoded
    admin routes miss a path, plugin routes are checked by prefix match.
    """

    _label = "http_routes"

    def register(self, method: str, path: str, handler: Any) -> _UNDO:
        """Register an HTTP route; returns undo."""
        if not self._ctx._gate("http_routes"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(self._host.plugin_register_http_route(method, path, handler, source=self._plugin))


class _LifecycleApi(_ApiBase):
    """``encre.lifecycle`` -- register server lifecycle hooks.

    Plugins register handlers for ``startup`` and ``shutdown`` events.
    Startup hooks fire after the server is ready; shutdown hooks fire
    before the server stops.
    """

    _label = "lifecycle"

    def register(self, event: str, handler: Any) -> _UNDO:
        """Register a lifecycle *handler* for *event*; returns undo."""
        if not self._ctx._gate("lifecycle"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        return self._ctx.record_undo(self._host.plugin_register_lifecycle_hook(event, handler, source=self._plugin))


class _BroadcastApi(_ApiBase):
    """``encre.broadcast`` -- push a server-initiated frame to every client.

    The frame is delivered to every connected renderer with the given
    ``event_type`` and keyword ``payload``; use it for plugin-owned state
    changes that the frontend must observe without polling.
    """

    _label = "broadcast"

    async def send(self, event_type: str, payload: dict[str, Any] | None = None) -> None:
        """Broadcast ``event_type`` with ``payload`` to all connected clients."""
        if not self._ctx._gate("broadcast"):
            return
        if self._host is None:
            self._absent()
            return
        try:
            await self._host.broadcast(event_type, payload or {})
        except Exception:
            logger.debug("Plugin '%s' broadcast %s failed", self._plugin, event_type, exc_info=True)


class _ServicesApi(_ApiBase):
    """``encre.services`` -- replace core capability providers on this loop.

    A *seam* is a named capability the loop resolves through
    :class:`encre.services.ServiceRegistry`.  Replacing a provider takes
    effect immediately on every consumer because they hold live references,
    and the returned undo restores the previous provider.

    Built-in seam names include ``"compact.engine"``, ``"compact.pipeline"``,
    ``"context.compiler"``, ``"prompt.builder"``, ``"rollback.git"`` and
    ``"safety.engine"``.  ``names()`` lists what the running loop offers.
    """

    _label = "services"

    def register(self, name: str, provider: Any) -> _UNDO:
        """Replace the provider served by seam ``name``; returns undo."""
        if not self._ctx._gate("services"):
            return _noop_undo
        if self._host is None:
            return self._absent()
        try:
            return self._ctx.record_undo(self._host.replace(name, provider))
        except Exception:
            logger.warning(
                "Plugin '%s': could not replace service %r", self._plugin, name,
                exc_info=True,
            )
            return _noop_undo

    def resolve(self, name: str) -> Any:
        """Return the provider currently serving ``name`` (``None`` if absent)."""
        if not self._ctx._gate("services"):
            return None
        if self._host is None:
            self._absent()
            return None
        return self._host.resolve(name)

    def names(self) -> list[str]:
        """Return every registered seam name on this loop."""
        if not self._ctx._gate("services"):
            return []
        if self._host is None:
            return []
        return self._host.names()
