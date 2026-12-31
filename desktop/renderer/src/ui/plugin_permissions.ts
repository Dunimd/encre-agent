/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
 * The Encre Agent project belongs to the Dunimd Team.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * You may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 * 
 * DISCLAIMER: Users must comply with applicable AI regulations.
 * Non-compliance may result in service termination or legal liability.
 */

/**
 * Canonical plugin permission vocabulary and presentation metadata.
 *
 * This is the single source of truth shared by the plugin manager (market
 * detail / installed plugin settings) and connector authorization previews.
 * Permission names therefore always stay identical wherever they appear:
 * surface tokens (`connectors:register`, …), engine resource grants
 * (`network`, `network_listen`, `process_spawn`, …) and UI grants.
 *
 * Labels are renderer locale keys (`market.perm*`, `market.grant*`); callers
 * translate them with `t(...)`.  Raw ids are kept for the auditor tooltip.
 */

import { pluginStates } from "../core/plugin_info.js";
import type { ConnectorKind, PluginStateEntry } from "../core/types.js";
import { CONNECTOR_ICON, lucideIcon, subagentGlyph } from "./primitives.js";

export type PermissionRisk = "low" | "mid" | "high";

export interface PermMeta {
  icon: string;
  /** Translation key; absent means the raw token is shown unchanged. */
  labelKey?: string;
  risk: PermissionRisk;
}

export interface PluginPermissionItem {
  /** Stable identifier: surface token, resource grant key or UI key. */
  id: string;
  icon: string;
  /** Renderer-locale key; absent means display the raw id. */
  labelKey?: string;
  risk: PermissionRisk;
  kind: "surface" | "resource" | "ui";
}

export interface PluginPermissionSource {
  permissions?: string[];
  resources?: Record<string, unknown>;
  uiPermissions?: Record<string, unknown>;
}

export interface PluginPermissionSections {
  surface: PluginPermissionItem[];
  resource: PluginPermissionItem[];
  ui: PluginPermissionItem[];
}

// Mirrors the backend permission vocabulary: resource tokens plus every
// surface token in harness/encre/plugins/context.py SURFACE_PERMISSIONS.
export const PERM_META: Record<string, PermMeta> = {
  "filesystem:read": { icon: "eye", labelKey: "market.permRead", risk: "low" },
  "filesystem:write": { icon: "pencil-line", labelKey: "market.permWrite", risk: "mid" },
  network: { icon: "globe", labelKey: "market.permNetwork", risk: "mid" },
  "network:outbound": { icon: "globe", labelKey: "market.permNetwork", risk: "mid" },
  "process:exec": { icon: "terminal", labelKey: "market.permExec", risk: "high" },
  shell: { icon: "terminal", labelKey: "market.permExec", risk: "high" },
  "tools:register": { icon: "layout-grid", labelKey: "market.permToolsRegister", risk: "low" },
  "skills:register": { icon: "wand-2", labelKey: "market.permSkillsRegister", risk: "low" },
  "backends:register": { icon: "cpu", labelKey: "market.permBackendsRegister", risk: "mid" },
  "loop:intercept": { icon: "iteration-cw", labelKey: "market.permLoopIntercept", risk: "high" },
  "permissions:register": { icon: "shield-check", labelKey: "market.permPermissionsRegister", risk: "mid" },
  "commands:register": { icon: "square-terminal", labelKey: "market.permCommandsRegister", risk: "low" },
  "sub_agents:register": { icon: "subagent", labelKey: "market.permSubAgentsRegister", risk: "mid" },
  "templates:register": { icon: "layout-template", labelKey: "market.permTemplatesRegister", risk: "low" },
  "context:register": { icon: "layers", labelKey: "market.permContextRegister", risk: "low" },
  "connectors:register": { icon: CONNECTOR_ICON, labelKey: "market.permConnectorsRegister", risk: "mid" },
  "rules:register": { icon: "scroll-text", labelKey: "market.permRulesRegister", risk: "low" },
  "ui:register": { icon: "layout-panel-left", labelKey: "market.permUiRegister", risk: "mid" },
  "memory:register": { icon: "brain", labelKey: "market.permMemoryRegister", risk: "low" },
  "ws:register": { icon: "radio", labelKey: "market.permWsRegister", risk: "mid" },
  "http:register": { icon: "route", labelKey: "market.permHttpRegister", risk: "mid" },
  "lifecycle:register": { icon: "refresh-cw", labelKey: "market.permLifecycleRegister", risk: "low" },
  "*": { icon: "infinity", labelKey: "market.permAll", risk: "high" },
};

/** Render a permission glyph.  `subagent` is the app's shared sub-agent mark
 *  (the same glyph the sub-agent panel uses), every other value is a lucide
 *  icon name. */
export function permIconHtml(icon: string): string {
  return icon === "subagent" ? subagentGlyph() : lucideIcon(icon);
}

// Resource grants that may appear in the manifest `permissions` list.  Kept
// explicit so surface tokens such as `memory:register` are not misread as
// resource grants by a prefix match.
export const RESOURCE_PERMISSIONS = new Set([
  "filesystem:read",
  "filesystem:write",
  "network",
  "network:outbound",
  "process:exec",
  "shell",
  "network_listen",
  "file_read",
  "file_write",
  "process_spawn",
  "environment",
  "clipboard",
  "screen",
  "memory_read",
  "memory_write",
  "session_read",
  "llm_call",
  "config_read",
  "config_write",
  "system_info",
]);

// Legacy alias tokens carried inside the `permissions` list map onto the
// engine's canonical resource grant keys, so a plugin declaring both shapes
// renders one row per capability instead of a duplicate read/write pair.
const RESOURCE_ALIAS_TARGET: Record<string, string> = {
  "filesystem:read": "file_read",
  "filesystem:write": "file_write",
  "network:outbound": "network",
  "process:exec": "process_spawn",
  shell: "process_spawn",
};

export function canonicalResourceKey(key: string): string {
  const id = (key || "").trim().toLowerCase();
  return RESOURCE_ALIAS_TARGET[id] || id;
}

export function isResourceToken(token: string): boolean {
  const id = (token || "").trim().toLowerCase();
  return RESOURCE_PERMISSIONS.has(id) || id.startsWith("filesystem:");
}

export function permMeta(id: string): PermMeta {
  const raw = (id || "").trim().toLowerCase();
  const key = raw === "*" ? "*" : raw.replace(/:\*$/, ":register");
  const exact = PERM_META[key];
  if (exact) return exact;
  if (key.startsWith("filesystem:write")) return PERM_META["filesystem:write"];
  if (key.startsWith("filesystem")) return PERM_META["filesystem:read"];
  if (key.startsWith("network")) return PERM_META.network;
  if (key.startsWith("process") || key.startsWith("shell")) return PERM_META["process:exec"];
  return { icon: "shield", risk: "mid" };
}

/**
 * The two deeper grant layers use the engine's own key names as identifiers
 * (``file_write``, ``process_spawn``, ``tool_meta``).  The face of a grant
 * row is translated copy (one line: glyph + plain-language label); the raw
 * engine identifier rides the row's tooltip for the auditor.  The key set
 * mirrors the engine manifest one-to-one — ``resources`` (network,
 * network_listen, file_read/write, process_spawn, environment, clipboard,
 * screen, memory_read/write, session_read, llm_call, config_read/write,
 * system_info) and ``ui_permissions`` (all, providers, tool_meta,
 * contributions) — see harness/encre/plugins/types.py.
 */
const GRANT_ICONS: Record<string, string> = {
  "filesystem:read": "eye",
  "filesystem:write": "pencil-line",
  "network:outbound": "globe",
  "process:exec": "terminal",
  shell: "terminal",
  network: "globe",
  network_listen: "radio",
  file_read: "eye",
  file_write: "pencil-line",
  process_spawn: "terminal",
  environment: "braces",
  clipboard: "clipboard",
  screen: "monitor",
  memory_read: "brain",
  memory_write: "brain",
  session_read: "messages-square",
  llm_call: "sparkles",
  config_read: "settings",
  config_write: "settings",
  system_info: "cpu",
  all: "shield",
  providers: "layout-panel-left",
  tool_meta: "component",
  contributions: "blocks",
};

/** Engine grant key → its translated label key.  A key missing here (an
 *  unmapped grant) falls back to showing the raw id. */
export const GRANT_LABELS: Record<string, string> = {
  "filesystem:read": "market.grantFileRead",
  "filesystem:write": "market.grantFileWrite",
  "network:outbound": "market.grantNetwork",
  "process:exec": "market.grantProcessSpawn",
  shell: "market.permExec",
  network: "market.grantNetwork",
  network_listen: "market.grantNetworkListen",
  file_read: "market.grantFileRead",
  file_write: "market.grantFileWrite",
  process_spawn: "market.grantProcessSpawn",
  environment: "market.grantEnvironment",
  clipboard: "market.grantClipboard",
  screen: "market.grantScreen",
  memory_read: "market.grantMemoryRead",
  memory_write: "market.grantMemoryWrite",
  session_read: "market.grantSessionRead",
  llm_call: "market.grantLlmCall",
  config_read: "market.grantConfigRead",
  config_write: "market.grantConfigWrite",
  system_info: "market.grantSystemInfo",
  all: "market.grantAll",
  providers: "market.grantProviders",
  tool_meta: "market.grantToolMeta",
  contributions: "market.grantContributions",
};

const GRANT_HIGH = new Set([
  "file_write", "filesystem:write", "process_spawn", "process:exec", "shell",
  "memory_write", "config_write", "all",
]);
const GRANT_LOW = new Set([
  "file_read", "filesystem:read", "memory_read", "system_info", "providers", "tool_meta", "contributions",
]);

export function grantMeta(key: string): { icon: string; risk: PermissionRisk } {
  const id = (key || "").trim().toLowerCase();
  const risk = GRANT_HIGH.has(id) ? "high" : GRANT_LOW.has(id) ? "low" : "mid";
  return { icon: GRANT_ICONS[id] || "shield", risk };
}

function surfaceItem(token: string): PluginPermissionItem {
  const meta = permMeta(token);
  return { id: token.trim(), icon: meta.icon, labelKey: meta.labelKey, risk: meta.risk, kind: "surface" };
}

function grantItem(key: string, kind: "resource" | "ui"): PluginPermissionItem {
  const meta = grantMeta(key);
  const normalized = (key || "").trim().toLowerCase();
  return {
    id: key,
    icon: meta.icon,
    labelKey: GRANT_LABELS[normalized],
    risk: meta.risk,
    kind,
  };
}

/** Flatten a plugin manifest's permission declarations into the same ordered
 *  sections the plugin manager renders: surface permissions, resource grants
 *  (from `resources` plus resource tokens in `permissions`), then UI grants. */
export function pluginPermissionSections(source: PluginPermissionSource): PluginPermissionSections {
  const declared = (source.permissions ?? []).map((p) => String(p ?? "").trim()).filter(Boolean);
  const surfaceTokens = declared.filter((token) => !isResourceToken(token) && token !== "skills:register");
  const resourceKeys = [
    ...new Set([
      ...Object.keys(source.resources ?? {}),
      ...declared.filter(isResourceToken).map(canonicalResourceKey),
    ]),
  ];
  const uiKeys = Object.keys(source.uiPermissions ?? {});
  return {
    surface: surfaceTokens.map(surfaceItem),
    resource: resourceKeys.map((key) => grantItem(key, "resource")),
    ui: uiKeys.map((key) => grantItem(key, "ui")),
  };
}

/** Flat ordered list matching the plugin manager's permission order. */
export function pluginPermissionItems(source: PluginPermissionSource): PluginPermissionItem[] {
  const sections = pluginPermissionSections(source);
  return [...sections.surface, ...sections.resource, ...sections.ui];
}

/** The plugin package that contributes the given connector (IM adapter or
 *  MCP server), with its declared manifest permissions. */
export function connectorPluginState(kind: ConnectorKind, name: string): PluginStateEntry | undefined {
  return (pluginStates() ?? []).find((plugin) =>
    (plugin.provides?.connectors ?? []).some((entry) => entry.kind === kind && entry.name === name),
  );
}

/** Flattened manifest permissions for a connector plugin.  IM connectors are
 *  matched by adapter name; MCP packages by server name.  `connectors:register`
 *  is the default connector registration permission and is omitted from the
 *  user preview; every remaining grant is returned. */
export function connectorPluginPermissions(
  kind: ConnectorKind,
  name: string,
): PluginPermissionItem[] {
  const plugin = connectorPluginState(kind, name);
  if (!plugin) return [];
  return pluginPermissionItems({
    permissions: plugin.permissions,
    resources: plugin.resources,
    uiPermissions: plugin.ui_permissions,
  }).filter((item) => item.id !== "connectors:register");
}