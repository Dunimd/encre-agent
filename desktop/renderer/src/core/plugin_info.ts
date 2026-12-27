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
 * Plugin lifecycle facts the chat layer needs but does not own.
 *
 * The backend pushes one snapshot per plugin on every lifecycle change
 * (`plugin_changed`). Management surfaces read their own copy from that
 * event; the fault card cannot, because it renders inside a pure string
 * function with no state access. This module is the one place both kinds of
 * consumer read from, so a plugin's identity, version and support channels
 * are always the same numbers.
 *
 * The full last snapshot is kept here as well, readable through
 * `pluginStates()`. The frame goes out on connect and after warmup, so a
 * surface that only subscribes when the user opens it would otherwise sit on
 * a "loading" state forever, waiting for a push that already happened.
 */

import type { PluginStateEntry, SkillInfo, SubAgentConfig } from "./types.js";

/** Emitted after a snapshot arrives, so open cards can repaint. */
export const PLUGIN_STATES_CHANGED = "encre-plugin-info-changed";

/** The subset of a lifecycle entry a card cares about. */
export interface PluginInfo {
  name: string;
  version: string;
  /** Short human-friendly label; blank falls back to `name` when rendered. */
  display_name?: string;
  author?: string;
  co_authors?: string[];
  email?: string;
  homepage?: string;
  repository?: string;
  docs?: string;
  icon?: string;
}

let _byName: Map<string, PluginInfo> = new Map();
let _states: PluginStateEntry[] | null = null;
let _lastSignature: string | null = null;
/** True once the backend finished warmup (or the snapshot is a settled cache). */
let _settled = false;

function normalize(entry: Partial<PluginInfo> & { name?: string }): PluginInfo | null {
  const name = (entry.name || "").trim();
  if (!name) return null;
  return {
    name,
    version: entry.version || "",
    display_name: entry.display_name,
    author: entry.author,
    co_authors: entry.co_authors,
    email: entry.email,
    homepage: entry.homepage,
    repository: entry.repository,
    docs: entry.docs,
    icon: entry.icon,
  };
}

/** Replaces the snapshot. Returns false when an identical snapshot is replayed. */
export function setPluginInfo(
  entries: Array<Partial<PluginInfo>>,
  signature?: string,
  settled = _settled,
): boolean {
  if (signature !== undefined) {
    if (signature === _lastSignature) return false;
  } else if (entries === _states) {
    return false;
  }
  const next = new Map<string, PluginInfo>();
  for (const entry of entries || []) {
    const info = normalize(entry);
    if (info) next.set(info.name, info);
  }
  _byName = next;
  // Same array, full fidelity: management surfaces that need tier, state,
  // installed/enabled read it back through `pluginStates()` instead of
  // keeping a second copy that can lag behind this one.
  _states = (entries || []) as PluginStateEntry[];
  _lastSignature = signature ?? null;
  _settled = settled;
  window.dispatchEvent(new CustomEvent(PLUGIN_STATES_CHANGED));
  return true;
}

/** The last complete lifecycle snapshot, `null` while no frame has arrived. */
export function pluginStates(): PluginStateEntry[] | null {
  return _states;
}

/** True when the snapshot is final (warmup complete or cached replay): render directly, no stagger. */
export function pluginStatesSettled(): boolean {
  return _settled;
}

/** Contribution surfaces a plugin manifest can declare in `provides`. */
export type PluginProvideKind = "connectors" | "agents" | "skills" | "rules";

/** Canonical connector subtypes carried in `provides.connectors`. */
export type ConnectorKind = "im" | "mcp";

/** Name of one `provides` entry: connector entries carry `{kind, name}`,
 *  generated agents carry `{name: ...}`, skills/rules carry strings. */
function provideItemName(
  kind: PluginProvideKind,
  item: unknown,
  connectorKind?: ConnectorKind,
): string {
  if (kind === "connectors") {
    if (!item || typeof item !== "object") return "";
    const entry = item as Record<string, unknown>;
    if (connectorKind && String(entry.kind ?? "").trim().toLowerCase() !== connectorKind) return "";
    return String(entry.name ?? "").trim();
  }
  const raw = typeof item === "string"
    ? item
    : item && typeof item === "object" && "name" in (item as Record<string, unknown>)
      ? String((item as Record<string, unknown>).name ?? "")
      : "";
  const name = raw.trim();
  // The skill registry normalises names to lowercase hyphenated form, while a
  // manifest can still declare its raw file stem (`tool_x`). Collapse both to
  // the same key so an installed skill plugin always matches its live skill.
  return kind === "skills" ? name.toLowerCase().replace(/_/g, "-") : name;
}

function provideNameKey(kind: PluginProvideKind, name: string): string {
  const trimmed = (name || "").trim();
  return kind === "skills" ? trimmed.toLowerCase().replace(/_/g, "-") : trimmed;
}

/** Every lifecycle entry whose manifest claims `kind`/`name` (and connector subtype). */
function pluginProviders(
  kind: PluginProvideKind,
  name: string,
  connectorKind?: ConnectorKind,
): PluginStateEntry[] {
  const wanted = provideNameKey(kind, name);
  if (!wanted) return [];
  return (_states || []).filter((entry) => {
    const raw = (entry.provides as Record<string, unknown> | undefined)?.[kind];
    return Array.isArray(raw) && raw.some((item) => provideNameKey(kind, provideItemName(kind, item, connectorKind)) === wanted);
  });
}

/**
 * Resolve the plugin package that declares a given contribution name.
 *
 * Connectors (both IM and MCP subtypes) are contributed through
 * `provides.connectors` as `{kind, name}` descriptors; sub-agents use
 * `provides.agents`, skills use `provides.skills` and rules use
 * `provides.rules`.
 */
export function findPluginByProvide(kind: PluginProvideKind, name: string, connectorKind?: ConnectorKind): string | null {
  return pluginProviders(kind, name, connectorKind)[0]?.name ?? null;
}
/**
 * Whether an MCP server row belongs to the Connector panel's MCP mode.
 *
 * A manual MCP server installed from Connector → MCP is a product-generated EA
 * package (tags carry both `mcp` and `generated`).  An MCP server declared by
 * any other plugin package is an internal contribution of that plugin — like
 * its tools or skills — and must not be listed or edited as a separate plugin:
 * hiding it here also keeps edit/delete/toggle from turning it into one.
 * Built-in web search calls Exa inside its own implementation and injects no
 * MCP server at all.
 */
export function mcpServerEditable(name: string): boolean {
  const wanted = (name || "").trim();
  if (!wanted || _states === null) return true;
  const providers = pluginProviders("connectors", wanted, "mcp");
  if (providers.length === 0) return true;
  return providers.every((entry) => {
    const tags = Array.isArray(entry.tags) ? entry.tags : [];
    return tags.includes("mcp") && tags.includes("generated");
  });
}

/**
 * Whether a resource claimed by plugins is backed by an installed, enabled
 * and activated plugin right now.
 *
 * - No lifecycle snapshot yet → `true` (nothing to verify against).
 * - No plugin claims the name → `true` (user-defined entry, e.g. a hand-written
 *   sub-agent, answers to no plugin).
 * - One or more plugins claim it → at least one must be installed, enabled and
 *   activated. A disabled or uninstalled provider's stale contribution must
 *   never surface in pickers.
 */
export function pluginProviderReady(
  kind: PluginProvideKind,
  name: string,
  connectorKind?: ConnectorKind,
): boolean {
  const wanted = provideNameKey(kind, name);
  if (!wanted) return false;
  if (_states === null) return true;
  const providers = pluginProviders(kind, wanted, connectorKind);
  if (providers.length === 0) return true;
  return providers.some((entry) =>
    entry.installed !== false && entry.enabled !== false && entry.state === "activated",
  );
}

/**
 * Whether any plugin in the lifecycle snapshot claims `kind`/`name`.
 *
 * Unlike `pluginProviderReady`, a name no plugin claims is rejected: skills
 * exist only as plugin contributions, so a legacy hand-written skill (no
 * `provides.skills` entry answers to it) must not surface in pickers. While
 * no snapshot has arrived yet the claim is unknown, so the check passes and
 * leaves the decision to the catalogue, which the backend already builds
 * from live plugins.
 */
export function pluginProvides(
  kind: PluginProvideKind,
  name: string,
  connectorKind?: ConnectorKind,
): boolean {
  if (_states === null) return true;
  return pluginProviders(kind, name, connectorKind).length > 0;
}

/** One gate every plugin-backed resource picker/panel uses: the name must be
 *  claimed by a plugin and, when claimed, that provider must be installed,
 *  enabled and activated. */
export function pluginContributionReady(
  kind: PluginProvideKind,
  name: string,
  connectorKind?: ConnectorKind,
): boolean {
  return pluginProvides(kind, name, connectorKind) && pluginProviderReady(kind, name, connectorKind);
}

function byName<T extends { name: string }>(a: T, b: T): number {
  return String(a.name).localeCompare(String(b.name), undefined, {
    sensitivity: "base", numeric: true,
  });
}

/**
 * The one frontend skill catalogue every surface consumes.
 *
 * `available_skills` is already built from activated plugins on the backend;
 * this gate also rejects legacy hand-written entries and stale contributions
 * of plugins that were disabled or uninstalled after the catalogue was built.
 * Dedupes by name and sorts stably so Menus, Settings and Search show the
 * exact same rows in the exact same order.
 */
export function pluginSkillsCatalog(
  skills: readonly SkillInfo[] | null | undefined,
): SkillInfo[] {
  const seen = new Set<string>();
  return (skills || []).filter((skill) => {
    const name = String(skill?.name || "").trim();
    if (!name || seen.has(name) || !pluginContributionReady("skills", name)) return false;
    seen.add(name);
    return true;
  }).sort(byName);
}

/**
 * The one frontend sub-agent catalogue every surface consumes.
 *
 * Sub-agents are plugin contributions only: hidden internal roles and legacy
 * hand-written entries are rejected here, and stale contributions are gated
 * by their provider's installed + enabled + activated lifecycle state.
 */
export function pluginAgentsCatalog(
  agents: readonly SubAgentConfig[] | null | undefined,
): SubAgentConfig[] {
  const seen = new Set<string>();
  return (agents || []).filter((agent) => {
    const name = String(agent?.name || "").trim();
    if (!name || agent.hidden || seen.has(name) || !pluginContributionReady("agents", name)) return false;
    seen.add(name);
    return true;
  }).sort(byName);
}

/** Look up one plugin by manifest name. */
export function pluginInfo(name: string | undefined): PluginInfo | undefined {
  if (!name) return undefined;
  return _byName.get(name);
}

/**
 * The support channels of a plugin, in the order the fault card walks them:
 * e-mail first, then the official site, then the repository, then docs.
 */
export function pluginContact(name: string | undefined): { kind: string; value: string }[] {
  const info = pluginInfo(name);
  if (!info) return [];
  const order: Array<[string, string | undefined]> = [
    ["email", info.email],
    ["homepage", info.homepage],
    ["repository", info.repository],
    ["docs", info.docs],
  ];
  return order
    .filter(([, value]) => !!value && !!value.trim())
    .map(([kind, value]) => ({ kind, value: value!.trim() }));
}
