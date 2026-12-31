/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
 * The Encre Agent project belongs to the Dunimd Team.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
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
 * Slash command catalogue for the composer.
 *
 * The backend harness registry is the single source of definitions (core,
 * product, settings, project and plugin commands all arrive in one
 * `slash_commands` snapshot). Goal and Spec are session modes and live in
 * `ui/session-modes.ts`; they never appear in this catalogue or its lists.
 */

import { PLUGIN_STATES_CHANGED, pluginStates } from "../core/plugin_info.js";

/** A slash command exposed in the composer's command palette. */
export interface SlashCommand {
  id: string;
  name: string;
  title: string;
  description: string;
  icon: string;
  prompt?: string;
  source?: string;
  /** Owning plugin name for `source: "plugin"` commands (empty otherwise). */
  plugin?: string;
  /** Alternative spellings accepted by lookup/parsing (e.g. `compress`). */
  aliases?: string[];
  /** Definition owner: `core`, `product`, or `custom` (user/project/plugin). */
  layer?: string;
  /** Workspace modes this command is visible in; empty means every mode. */
  availability?: string[];
}

/** Incoming command shape from the backend unified registry. */
export interface ServerSlashCommand {
  name: string;
  title: string;
  description: string;
  icon: string;
  prompt?: string;
  source?: string;
  plugin?: string;
  aliases?: string[];
  layer?: string;
  availability?: string[];
}

/** Live runtime facts that decide whether a slash command can run right now. */
export interface SlashCommandRuntime {
  running: boolean;
  pendingPermission: boolean;
  hasMessages: boolean;
  workspaceMode: string;
}

function normalizeServerCommand(s: ServerSlashCommand): SlashCommand {
  const id = s.name;
  return {
    id,
    name: s.name,
    title: s.title || s.name,
    description: s.description || "",
    icon: s.icon || "wand-2",
    prompt: s.prompt,
    source: s.source || "user",
    plugin: s.plugin || undefined,
    aliases: Array.isArray(s.aliases) ? s.aliases : undefined,
    layer: s.layer,
    availability: Array.isArray(s.availability) && s.availability.length
      ? s.availability.map((m) => String(m))
      : undefined,
  };
}

/** Active slash commands — authoritative catalogue delivered by the backend. */
export let SLASH_COMMANDS: SlashCommand[] = [];

/** Latest backend snapshot (kept raw so plugin lifecycle changes can rebuild). */
let _serverLayer: ServerSlashCommand[] = [];

/** A plugin-contributed command is only real while its owning plugin is
 *  installed, enabled and activated. Before the first lifecycle snapshot lands
 *  there is nothing to check against, so the command is kept. */
function pluginCommandAvailable(cmd: ServerSlashCommand): boolean {
  const states = pluginStates();
  if (states === null) return true;
  const owner = (cmd.plugin || "").trim();
  if (!owner) return false;
  const entry = states.find((e) => e.name === owner);
  if (!entry) return false;
  return entry.installed !== false && entry.enabled !== false && entry.state === "activated";
}

function rebuildSlashCommands(): void {
  const seen = new Set<string>();
  const next: SlashCommand[] = [];
  for (const raw of _serverLayer) {
    if (!raw || !raw.name) continue;
    // `/help` only re-opened the More slash-command page the user is already
    // looking at, so the desktop UI keeps it out of the catalogue entirely
    // (list, autocomplete, search and parsing all read SLASH_COMMANDS).
    if (raw.name === "help" && raw.layer === "product") continue;
    if (raw.source === "plugin" && !pluginCommandAvailable(raw)) continue;
    const cmd = normalizeServerCommand(raw);
    if (seen.has(cmd.id)) continue;
    seen.add(cmd.id);
    next.push(cmd);
  }
  SLASH_COMMANDS = next;
}

/** Replace the active catalogue with the backend's unified `slash_commands`
 *  snapshot. Every endpoint consumes this same list; there is no second
 *  custom/project/plugin merge layer in the renderer. */
export function applyUnifiedCommands(serverCmds: ServerSlashCommand[]): void {
  _serverLayer = Array.isArray(serverCmds) ? serverCmds : [];
  rebuildSlashCommands();
}

// Plugin enable/disable/uninstall flips a plugin command's availability even
// when no new config frame carries the change yet; rebuild and notify the
// palette listeners so the stale entry cannot stay pickable.
if (typeof window !== "undefined") {
  window.addEventListener(PLUGIN_STATES_CHANGED, () => {
    if (_serverLayer.length === 0) return;
    rebuildSlashCommands();
    window.dispatchEvent(new CustomEvent("slash-commands-updated"));
  });
}

/** Label for a command chip: the command's own title. */
export function commandChipLabel(cmd: SlashCommand): string {
  return cmd.title || cmd.id || cmd.name;
}

/**
 * Finds a slash command by name, id or alias (case-insensitive, leading `/`
 * trimmed). Session modes are resolved by `findSessionMode` instead.
 */
export function findSlashCommand(name: string): SlashCommand | undefined {
  const normalized = name.toLowerCase().replace(/^\//, "");
  return SLASH_COMMANDS.find(
    (cmd) =>
      cmd.name.toLowerCase() === normalized ||
      cmd.id.toLowerCase() === normalized ||
      (cmd.aliases || []).some((a) => a.toLowerCase() === normalized),
  );
}

/**
 * Parses a raw composer input string into a slash command plus trailing text.
 * Mode triggers such as `/goal` / `/spec` are parsed by
 * `parseSessionModeInput` in `ui/session-modes.ts`.
 */
export function parseSlashInput(text: string): { command: SlashCommand; rest: string; exact: boolean } | null {
  const trimmed = text.trimStart();
  if (!trimmed.startsWith("/")) return null;

  const match = /^\/([^\s/]+)(?:\s+([\s\S]*))?$/.exec(trimmed);
  if (!match) return null;

  const command = findSlashCommand(match[1]);
  if (!command) return null;
  const token = match[1].toLowerCase();
  const exact = trimmed === `/${command.name}` || trimmed === `/${token}`;
  return {
    command,
    rest: match[2] || "",
    exact,
  };
}

/** Whether the command's declared mode gate allows the active workspace mode. */
function commandAllowsMode(cmd: SlashCommand, mode?: string): boolean {
  if (!mode || !cmd.availability || cmd.availability.length === 0) return true;
  return cmd.availability.includes(mode);
}

/**
 * Whether a command can be activated in the current runtime. Static mode
 * availability comes from the backend definition; runtime-only built-ins also
 * require the state they operate on (a live turn, a pending permission prompt,
 * or a non-empty idle conversation for compaction).
 */
export function isSlashCommandAvailable(cmd: SlashCommand, runtime: SlashCommandRuntime): boolean {
  if (!commandAllowsMode(cmd, runtime.workspaceMode)) return false;
  switch (cmd.id) {
    case "stop":
      return runtime.running || runtime.pendingPermission;
    case "steer":
      return runtime.running;
    case "approve":
    case "deny":
      return runtime.pendingPermission;
    case "compact":
      return runtime.hasMessages && !runtime.running && !runtime.pendingPermission;
    default:
      return true;
  }
}

/** Returns slash commands whose name/title/description match the query and
 *  whose declared availability includes the requested workspace mode. */
export function matchingSlashCommands(query: string, mode?: string): SlashCommand[] {
  const normalized = query.toLowerCase().replace(/^\//, "");
  const inMode = SLASH_COMMANDS.filter((cmd) => commandAllowsMode(cmd, mode));
  if (!normalized) return inMode;
  return inMode.filter((cmd) =>
    cmd.name.toLowerCase().startsWith(normalized) ||
    cmd.title.toLowerCase().includes(normalized) ||
    cmd.description.toLowerCase().includes(normalized)
  );
}

/** Whether a command matches the typed query by name (for highlight). */
export function commandMatchesQuery(cmd: SlashCommand, query: string): boolean {
  const q = query.toLowerCase().replace(/^\//, "");
  if (!q) return true;
  return cmd.name.toLowerCase().startsWith(q);
}