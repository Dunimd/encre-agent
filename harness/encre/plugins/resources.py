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

__doc__ = """Tool / resource aggregation collaborator for :class:`PluginRegistry`.

A pure leaf: it imports nothing from :mod:`encre.plugins.registry`, so the
dependency arrow stays one-way (``registry -> resources``).  It owns the
:class:`PluginResources` mixin -- the "tool resolver" half of the registry
that turns activated plugins into the model-facing surface: candidate
gathering, trust-ranked name resolution, and the ``get_all_*`` family
(tools, skills, hooks, backends, MCP servers, sub-agents, context/UI
providers, gateway adapters, memory stores, tool metadata).

The two module helpers here (``_tool_trust_rank`` /
``_validate_plugin_tool``) are only used by this aggregation, so they live
beside it rather than in the already-large registry module.
"""


from typing import Any

from encre.logging_config import get_logger
from encre.plugins.guard import absorb
from encre.plugins.context import surface_permitted
from encre.plugins.tool_meta import collect_tool_meta as _collect_tool_meta
from encre.plugins.transport import RemoteToolProxy
from encre.plugins.types import (
    ConnectorKind,
    PluginManifest,
    PluginSource,
    PluginState,
    connector_is,
)

logger = get_logger("encre.plugins")

# Image suffixes a plugin manifest's ``icon`` may name as a package asset.
_IMAGE_ICON_SUFFIXES = (".svg", ".png", ".webp", ".gif", ".jpg", ".jpeg", ".ico")


def _plugin_tool_defaults(manifest: PluginManifest, tool_name: str) -> dict[str, Any]:
    """Presentation a plugin manifest supplies for its tools by default.

    A plugin tool without its own ``ui`` declaration (or a matching builtin
    catalog entry) used to reach the renderer with no metadata at all — the
    transcript then drew a bare name with no glyph. The manifest already
    carries the plugin's icon and official display name, so inherit both as
    the lowest-precedence defaults: any per-tool ``ui`` / ``tools_meta`` /
    builtin catalog field still wins.

    Package-relative asset paths (``assets/icon.svg``) are qualified with the
    plugin id (``<plugin>/assets/icon.svg``) because the manual catalog's
    asset entries use the fully-qualified form and the renderer resolves the
    owning plugin from that prefix. The display name is only used for
    single-tool plugins (or when it names the tool itself); multi-tool plugins
    rely on their per-tool declarations and the renderer's title-cased fallback.
    """
    out: dict[str, Any] = {}
    icon = str(getattr(manifest, "icon", "") or "").strip()
    if icon:
        is_asset = "/" in icon or icon.lower().endswith(_IMAGE_ICON_SUFFIXES)
        plugin_name = str(getattr(manifest, "name", "") or "")
        if is_asset and plugin_name and not icon.startswith(f"{plugin_name}/"):
            icon = f"{plugin_name}/{icon.lstrip('/')}"
        out["icon"] = icon
    provided = getattr(manifest, "provides_tools", None) or []
    display = str(getattr(manifest, "display_name", "") or "").strip()
    if display and len(provided) <= 1:
        out["label"] = display
    return out


def _guard_local_items(registry: Any, name: str, plugin: Any, items: Any) -> list[Any]:
    """Ensure local tool/provider objects returned to the host run under guard scope."""
    from encre.plugins.activation import _wrap_callback_value
    from encre.plugins.transport import LocalTransport

    local_rt = getattr(registry, "_local_runtime", {}).get(name)
    if local_rt is not None:
        lt, _saved, memo = local_rt
    else:
        fallback = registry.__dict__.setdefault("_resource_guard_fallback", {})
        entry = fallback.get(name)
        if entry is None or entry[0].plugin is not plugin:
            entry = (LocalTransport(plugin), {})
            fallback[name] = entry
        lt, memo = entry
    return [_wrap_callback_value(item, lt, memo) for item in (items or ())]


class PluginResources:
    """Mixin: aggregate tools and resources from activated plugins.

    Duck-typed against the host registry: reads ``self._plugins``,
    ``self._manifests``, ``self._transports``, ``self._states`` and the
    per-resource caches, plus :meth:`list_activated`.
    """

    def _active_contributor_names(self) -> list[str]:
        """Activated plugins whose contributions are currently enabled.

        Activation and enablement are independent: a disabled plugin stays
        runtime-activated, but its tools/skills/hooks/agents/etc. are withheld
        from every effective surface until the user enables it again.
        """
        return [name for name in self.list_activated() if not self.is_plugin_disabled(name)]

    def _permitted_contributor_names(self, surface: str) -> list[str]:
        """Enabled plugins that are also permitted to contribute *surface*.

        Aggregation is fail-closed: a plugin whose manifest does not declare
        the surface's permission token (or whose token the engine policy
        denies) contributes nothing on that surface.
        """
        permitted: list[str] = []
        for name in self._active_contributor_names():
            manifest = self._manifests.get(name)
            plugin = self._plugins.get(name)
            declarative_static = bool(
                getattr(plugin, "_declarative_static", False)
            )
            if manifest is None or not surface_permitted(
                manifest, surface, allow_static=declarative_static
            ):
                continue
            permitted.append(name)
        return permitted

    def _gather_tool_candidates(self) -> list[tuple[PluginManifest, str, Any]]:
        """Every activated plugin's tools as ``(manifest, owner, tool)`` triples.

        Transport-backed plugins contribute :class:`RemoteToolProxy` wrappers
        built from the advertised metadata; local plugins contribute their live
        objects.  A tool failing :func:`_validate_plugin_tool` is dropped here
        with a warning, so a malformed plugin can neither put a blank name in
        the model-facing payload nor smuggle an unusable schema past it.
        """
        candidates: list[tuple[PluginManifest, str, Any]] = []
        for name in self._permitted_contributor_names("tools"):
            manifest = self._manifests.get(name)
            if manifest is None:
                continue
            transport = self._transports.get(name)
            if transport is not None:
                metas = absorb(
                    transport.get_tool_metas,
                    default=(),
                    context=f"transport {name!r} get_tool_metas",
                )
                items: Any = [RemoteToolProxy(meta, transport) for meta in metas or ()]
            else:
                plugin = self._plugins[name]
                raw_items = absorb(
                    plugin.get_tools,
                    default=(),
                    context=f"plugin {name!r} get_tools",
                )
                items = _guard_local_items(self, name, plugin, raw_items)
            for tool in items or ():
                problem = _validate_plugin_tool(tool)
                if problem:
                    logger.warning("Plugin %r tool dropped: %s", name, problem)
                    continue
                candidates.append((manifest, name, tool))
        return candidates

    def _resolve_tools(self) -> list[tuple[PluginManifest, str, Any]]:
        """Collision-free ``(manifest, owner, tool)`` list in stable order.

        Memoised for the cache epoch; both tool selection and tool ownership
        read it so the name the model can call and the plugin the permission
        engine checks can never disagree.
        """
        if self._resolved_tools is not None:
            return self._resolved_tools
        winners: dict[str, tuple[int, int, tuple[PluginManifest, str, Any]]] = {}
        for order, (manifest, owner, tool) in enumerate(self._gather_tool_candidates()):
            key = (_tool_trust_rank(manifest), order)
            current = winners.get(tool.name)
            if current is None:
                winners[tool.name] = (key[0], key[1], (manifest, owner, tool))
            elif key < (current[0], current[1]):
                logger.warning(
                    "Tool name conflict %r: %r shadows %r (higher-trust source wins)",
                    tool.name,
                    owner,
                    current[2][1],
                )
                winners[tool.name] = (key[0], key[1], (manifest, owner, tool))
            else:
                logger.warning(
                    "Tool name conflict %r: %r is ignored, %r already provides it",
                    tool.name,
                    owner,
                    current[2][1],
                )
        self._resolved_tools = [
            winners[name][2] for name in sorted(winners, key=lambda k: winners[k][1])
        ]
        return self._resolved_tools

    def _select_tools(self, activation: str | None) -> list[Any]:
        """Tools from activated plugins, optionally restricted to one tier.

        ``activation`` selects the manifest ``activation`` value to include
        (``"core"`` or ``"deferred"``); ``None`` spans both.
        """
        return [
            tool
            for manifest, _owner, tool in self._resolve_tools()
            if activation is None or manifest.activation == activation
        ]

    def get_core_tools(self) -> list[Any]:
        """Return tools from activated plugins declaring ``activation="core"``.

        The tier is a grouping label only: :meth:`get_all_tools` registers
        both tiers.  Model visibility is decided separately by discovery.
        """
        if self._core_tool_cache is None:
            self._core_tool_cache = self._select_tools("core")
        return self._core_tool_cache

    def get_deferred_tools(self) -> list[Any]:
        """Return tools from activated plugins declaring ``activation="deferred"``.

        Kept for the manifest tier vocabulary.  The split is informational:
        :meth:`get_all_tools` registers every activated plugin's tools, while
        the session's discovery activation controls model visibility.
        """
        if self._deferred_tool_cache is None:
            self._deferred_tool_cache = self._select_tools("deferred")
        return self._deferred_tool_cache

    def get_all_tools(self) -> list[Any]:
        """Return every tool from activated plugins, collisions resolved.

        This is the injection source for the agent's executable tool registry.
        Registration alone does not expose a tool to the model; discovery
        owns that decision.
        """
        if self._tool_cache is None:
            self._tool_cache = self._select_tools(None)
        return self._tool_cache

    def get_all_skills(self) -> list[Any]:
        """Return deduplicated skills from every activated plugin."""
        if self._skill_cache is not None:
            return self._skill_cache
        skills: list[Any] = []
        seen: set[str] = set()
        for name in self._permitted_contributor_names("skills"):
            transport = self._transports.get(name)
            if transport is not None:
                for skill in absorb(
                    transport.get_skill_metas,
                    default=(),
                    context=f"transport {name!r} get_skill_metas",
                ):
                    skill_name = (
                        getattr(skill, "name", "")
                        if not isinstance(skill, dict)
                        else skill.get("name", "")
                    )
                    if skill_name and skill_name not in seen:
                        seen.add(skill_name)
                        skills.append(skill)
                continue
            plugin = self._plugins[name]
            for skill in absorb(
                plugin.get_skills, default=(), context=f"plugin {name!r} get_skills"
            ):
                skill_name = getattr(skill, "name", "")
                if skill_name and skill_name not in seen:
                    seen.add(skill_name)
                    skills.append(skill)
        self._skill_cache = skills
        return skills

    def get_all_rules(self) -> list[dict[str, Any]]:
        """Return deduplicated rules from every activated plugin.

        Rules are plugin-owned documents (``contributes.rules`` entries on
        the manifest, or overridden by the plugin's ``get_rules()``).  Only
        activated plugins contribute; deactivating a plugin withdraws its
        rules — there is no file-system rule scan beside this.
        """
        if self._rule_cache is not None:
            return self._rule_cache
        rules: list[dict[str, Any]] = []
        seen: set[str] = set()
        for name in self._permitted_contributor_names("rules"):
            if name in self._transports:
                continue
            plugin = self._plugins[name]
            for rule in absorb(plugin.get_rules, default=(), context=f"plugin {name!r} get_rules"):
                if not isinstance(rule, dict):
                    continue
                rule_name = str(rule.get("name", "") or "").strip()
                if not rule_name or rule_name in seen:
                    continue
                seen.add(rule_name)
                entry = dict(rule)
                entry.setdefault("plugin", name)
                rules.append(entry)
        self._rule_cache = rules
        return rules

    def get_all_hooks(self) -> dict[str, list[dict[str, Any]]]:
        """Return event_type -> hook descriptors across activated plugins.

        Each descriptor dict carries the live ``handler`` callable plus
        registration metadata (``priority`` / ``timeout`` / ``source`` /
        ``handler_ref``).  Sources: the plugin's ``get_hooks()`` method
        (plain ``(event, handler)`` pairs get an empty metadata dict),
        transport-advertised hook metas, and declarative manifest
        ``provides_hooks`` entries resolved at activation.
        """
        if self._hook_cache is not None:
            return self._hook_cache
        hooks: dict[str, list[dict[str, Any]]] = {}
        for name in self._permitted_contributor_names("loop"):
            transport = self._transports.get(name)
            if transport is not None:
                for event_type, hook_meta in absorb(
                    transport.get_hook_metas,
                    default=(),
                    context=f"transport {name!r} get_hook_metas",
                ):
                    handler = hook_meta.get("handler") if isinstance(hook_meta, dict) else hook_meta
                    if handler is not None:
                        desc = (
                            dict(hook_meta) if isinstance(hook_meta, dict) else {"handler": handler}
                        )
                        desc["handler"] = handler
                        desc.setdefault("source", name)
                        hooks.setdefault(event_type, []).append(desc)
                continue
            plugin = self._plugins[name]
            for event_type, handler in absorb(
                plugin.get_hooks, default=(), context=f"plugin {name!r} get_hooks"
            ):
                hooks.setdefault(event_type, []).append({"handler": handler, "source": name})
        # Declarative manifest hooks (resolved handlers with priority /
        # timeout metadata), keyed per plugin so deactivation drops them.
        for name, descs in self._decl_hooks.items():
            if self._states.get(name) != PluginState.ACTIVATED or self.is_plugin_disabled(name):
                continue
            for desc in descs:
                hooks.setdefault(str(desc["event"]), []).append(dict(desc))
        self._hook_cache = hooks
        return hooks

    def get_all_backends(self) -> dict[str, type[Any]]:
        """Return name -> backend class mappings from activated plugins."""
        if self._backend_cache is not None:
            return self._backend_cache
        backends: dict[str, type[Any]] = {}
        for name in self._permitted_contributor_names("backends"):
            transport = self._transports.get(name)
            if transport is not None:
                # Distributed plugins cannot register backend classes
                # (they live in a separate process/remote host)
                continue
            plugin = self._plugins[name]
            backends.update(
                absorb(plugin.get_backends, default=(), context=f"plugin {name!r} get_backends")
            )
        # Declarative manifest backends (``contributes.backends`` name ->
        # "module:Class", resolved at activation).
        for name, decl in self._decl_backends.items():
            if self._states.get(name) == PluginState.ACTIVATED and not self.is_plugin_disabled(
                name
            ):
                backends.update(decl)
        self._backend_cache = backends
        return backends

    def get_all_connectors(self, kind: ConnectorKind | str) -> list[dict[str, Any]]:
        """Merge connector descriptors of *kind* from activated plugins.

        Every connector subtype is declared in the manifest's unified
        ``provides_connectors`` surface (``contributes.connectors`` or the
        ``[tool.ea]`` mirror); *kind* selects ``im`` or ``mcp`` while keeping
        the aggregation path identical.  Entries are deduplicated by connector
        name in activation order and returned as canonical descriptors (with
        their ``kind`` field intact).  The aggregation is intentionally
        uncached because the connector set is reconciled on every plugin
        reload.
        """
        connectors: list[dict[str, Any]] = []
        seen: set[str] = set()
        for name in self._permitted_contributor_names("connectors"):
            manifest = self._manifests.get(name)
            for entry in getattr(manifest, "provides_connectors", None) or []:
                if not connector_is(entry, kind):
                    continue
                connector_name = str(entry.get("name", ""))
                if connector_name and connector_name not in seen:
                    seen.add(connector_name)
                    connectors.append(dict(entry))
        return connectors

    def get_all_sub_agent_defs(self) -> list[dict[str, Any]]:
        """Merge sub-agent definitions from every activated plugin (dedup by name).

        Sources are the manifest's ``provides_agent`` entries.  The agent
        converts them into ``SubAgentConfig`` objects; plugin sub-agents
        run alongside the main agent without altering its identity.
        """
        defs: list[dict[str, Any]] = []
        seen: set[str] = set()
        for name in self._permitted_contributor_names("sub_agents"):
            manifest = self._manifests.get(name)
            for entry in getattr(manifest, "provides_agent", None) or []:
                if not isinstance(entry, dict):
                    continue
                agent_name = str(entry.get("name", ""))
                if agent_name and agent_name not in seen:
                    seen.add(agent_name)
                    defs.append(dict(entry))
        return defs

    # S6-S9: Extension surface aggregation ─────────────────────────────

    def get_all_context_providers(self) -> list[Any]:
        """Return context providers from every activated plugin (S6).

        Each provider has ``name``, ``priority``, and ``provide(state)``
        that returns a list of message dicts injected into the agent
        context before each turn.
        """
        if self._context_cache is not None:
            return self._context_cache
        providers: list[Any] = []
        for name in self._permitted_contributor_names("context_providers"):
            plugin = self._plugins[name]
            raw_items = absorb(
                plugin.get_context_providers,
                default=(),
                context=f"plugin {name!r} get_context_providers",
            )
            providers.extend(_guard_local_items(self, name, plugin, raw_items))
        self._context_cache = providers
        return providers

    def get_all_ui_providers(self) -> list[Any]:
        """Return UI providers from every activated plugin (S7).

        Each provider has ``name``, ``entry_point`` (JS module path),
        and ``mount_point`` (sidebar/panel/settings/chat-overlay).
        """
        if self._ui_cache is not None:
            return self._ui_cache
        providers: list[Any] = []
        for name in self._permitted_contributor_names("ui_providers"):
            plugin = self._plugins[name]
            providers.extend(
                absorb(
                    plugin.get_ui_providers, default=(), context=f"plugin {name!r} get_ui_providers"
                )
            )
        self._ui_cache = providers
        return providers

    def get_all_tool_meta(self) -> list[Any]:
        """Return the merged tool UI metadata catalog (v0.6+).

        Combines the built-in catalog from :mod:`encre.tools.tool_ui` with
        every activated plugin's declarations, plugins winning over builtins
        field-by-field.  A plugin tool's own ``ui=`` attribute is picked up
        here too, so presentation can travel next to the implementation just as
        it does for builtins — the plugin's explicit ``tools_meta`` still
        overrides it.  Each entry is ``{"name", "meta", "source"}`` and drives
        the frontend tool cards, so no tool name is hardcoded in the renderer.
        """
        if self._tool_meta_cache is not None:
            return self._tool_meta_cache
        contributions: dict[str, dict[str, Any]] = {}
        for manifest, owner, tool in self._resolve_tools():
            ui = getattr(tool, "ui", None)
            contributions[tool.name] = {
                "name": tool.name,
                "meta": dict(ui) if isinstance(ui, dict) else {},
                "source": owner,
                "defaults": _plugin_tool_defaults(manifest, tool.name),
            }
        for name in self._permitted_contributor_names("tools"):
            declared = absorb(
                self._plugins[name].get_tool_meta,
                default=(),
                context=f"plugin {name!r} get_tool_meta",
            )
            for item in declared or ():
                if not isinstance(item, dict):
                    continue
                tool_name = str(item.get("name", ""))
                if not tool_name:
                    continue
                existing = contributions.get(tool_name, {})
                meta = dict(existing.get("meta", {}))
                meta.update(item.get("meta") or {})
                defaults = existing.get("defaults")
                if defaults is None and name in self._manifests:
                    defaults = _plugin_tool_defaults(self._manifests[name], tool_name) or None
                entry: dict[str, Any] = {"name": tool_name, "meta": meta, "source": name}
                if defaults:
                    entry["defaults"] = defaults
                contributions[tool_name] = entry
        entries = _collect_tool_meta(
            plugin_entries=[contributions[key] for key in sorted(contributions)],
            include_builtin=True,
        )
        self._tool_meta_cache = entries
        return entries

    def get_all_gateway_adapters(self) -> list[Any]:
        """Return ``im`` connector gateway adapters.

        Each adapter implements ``connect()`` / ``disconnect()`` /
        ``send_message()`` / ``receive_message()``.  The surface permission
        token is the unified ``connectors:register`` token shared with the
        other connector subtype.
        """
        if self._gateway_cache is not None:
            return self._gateway_cache
        adapters: list[Any] = []
        for name in self._permitted_contributor_names("gateway_adapters"):
            plugin = self._plugins[name]
            adapters.extend(
                absorb(
                    plugin.get_gateway_adapters,
                    default=(),
                    context=f"plugin {name!r} get_gateway_adapters",
                )
            )
        self._gateway_cache = adapters
        return adapters

    def get_all_memory_stores(self) -> list[Any]:
        """Return alternative memory storage backends (S9).

        Each store implements ``store()`` / ``retrieve()`` / ``search()``
        / ``delete()``.
        """
        if self._memory_cache is not None:
            return self._memory_cache
        stores: list[Any] = []
        for name in self._permitted_contributor_names("memory_stores"):
            plugin = self._plugins[name]
            stores.extend(
                absorb(
                    plugin.get_memory_stores,
                    default=(),
                    context=f"plugin {name!r} get_memory_stores",
                )
            )
        self._memory_cache = stores
        return stores


def _source_priority(source: PluginSource) -> int:
    """Return the discovery priority of a plugin source (higher overrides)."""
    _order = {
        PluginSource.BUNDLED: 0,
        PluginSource.MANDATORY: 1,
        PluginSource.INSTALLED: 1,
        PluginSource.PROJECT: 2,
        PluginSource.USER: 3,
    }
    # Higher number => discovered later => higher precedence on collision
    return _order.get(source, 1)


def _tool_trust_rank(manifest: PluginManifest) -> int:
    """Precedence for tool-name collisions — lower rank wins.

    A tool name is a single unprefixed key in the model-facing payload, so the
    resolution rule has to protect the core surface: an unrelated third-party
    plugin must not be able to shadow ``file_read`` just because its name
    sorts first.  :func:`_source_priority` ranks bundled lowest and user
    highest, so using it directly makes the most-trusted source win. Note this
    is deliberately the *opposite* of :meth:`PluginRegistry.register`, where a
    same-named local copy intentionally overrides the shipped one.
    """
    return _source_priority(manifest.source)


def _validate_plugin_tool(tool: Any) -> str:
    """Return ``""`` when *tool* can be exposed to the model, else the reason.

    Plugin tools reach the payload builder through bare ``getattr`` calls, so
    without this check an unnamed tool lands as a blank entry and a
    non-object ``input_schema`` is forwarded to the provider untouched.
    """
    name = getattr(tool, "name", None)
    if not isinstance(name, str) or not name.strip():
        return "has no usable 'name'"
    if not callable(getattr(tool, "execute", None)):
        return f"tool {name!r} has no callable 'execute'"
    if not isinstance(getattr(tool, "description", ""), str):
        return f"tool {name!r} has a non-string 'description'"
    schema = getattr(tool, "input_schema", None)
    if schema is None or not isinstance(schema, dict):
        return f"tool {name!r} has a non-dict 'input_schema'"
    if schema and schema.get("type") != "object":
        return f"tool {name!r} 'input_schema' must describe an object, got {schema.get('type')!r}"
    return ""
