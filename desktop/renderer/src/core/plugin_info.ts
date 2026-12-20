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

import type { PluginStateEntry } from "./types.js";

/** Emitted after a snapshot arrives, so open cards can repaint. */
export const PLUGIN_STATES_CHANGED = "encre-plugin-info-changed";

/** The subset of a lifecycle entry a card cares about. */
export interface PluginInfo {
  name: string;
  version: string;
  /** Short human-friendly label; blank falls back to `name` when rendered. */
  display_name?: string;
  author?: string;
  email?: string;
  homepage?: string;
  repository?: string;
  docs?: string;
  icon?: string;
}

let _byName: Map<string, PluginInfo> = new Map();
let _states: PluginStateEntry[] | null = null;
let _lastSignature: string | null = null;

function normalize(entry: Partial<PluginInfo> & { name?: string }): PluginInfo | null {
  const name = (entry.name || "").trim();
  if (!name) return null;
  return {
    name,
    version: entry.version || "",
    display_name: entry.display_name,
    author: entry.author,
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
  window.dispatchEvent(new CustomEvent(PLUGIN_STATES_CHANGED));
  return true;
}

/** The last complete lifecycle snapshot, `null` while no frame has arrived. */
export function pluginStates(): PluginStateEntry[] | null {
  return _states;
}

/** Contribution surfaces a plugin manifest can declare in `provides`. */
export type PluginProvideKind = "mcp" | "agents" | "skills" | "gateways" | "rules";

/** Name of one `provides` entry: generated packages carry `{name: ...}`,
 *  legacy declarations may use a bare string. */
function provideItemName(item: unknown): string {
  if (typeof item === "string") return item;
  if (item && typeof item === "object" && "name" in (item as Record<string, unknown>)) {
    return String((item as Record<string, unknown>).name ?? "");
  }
  return "";
}

/** Every lifecycle entry whose manifest claims `kind`/`name`. */
function pluginProviders(kind: PluginProvideKind, name: string): PluginStateEntry[] {
  const wanted = (name || "").trim();
  if (!wanted) return [];
  return (_states || []).filter((entry) => {
    const raw = (entry.provides as Record<string, unknown> | undefined)?.[kind];
    return Array.isArray(raw) && raw.some((item) => provideItemName(item) === wanted);
  });
}

/**
 * Resolve the plugin package that declares a given contribution name.
 *
 * MCP servers and sub-agents are contributed through `provides.mcp` /
 * `provides.agents` on the lifecycle snapshot; generated packages carry the
 * contribution entry as `{name: ...}` while legacy declarations may use a
 * bare string.
 */
export function findPluginByProvide(kind: PluginProvideKind, name: string): string | null {
  return pluginProviders(kind, name)[0]?.name ?? null;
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
export function pluginProviderReady(kind: PluginProvideKind, name: string): boolean {
  const wanted = (name || "").trim();
  if (!wanted) return false;
  if (_states === null) return true;
  const providers = pluginProviders(kind, wanted);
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
export function pluginProvides(kind: PluginProvideKind, name: string): boolean {
  if (_states === null) return true;
  return pluginProviders(kind, name).length > 0;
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
