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
 * What data *can* exist, and how it is grouped.
 *
 * Kept separate from `provider.ts` (what data *does* exist): the registry is
 * static schema — categories, and the modules inside them — while the
 * numbers are dynamic. Adding a module means adding an id to a category's
 * `items` here plus a {@link ModuleMeta} entry; the pages never change.
 *
 * The four categories follow the real layout of `~/.dunimd/encre`: browsers
 * persist their own encrypted stores, logs are their own subtree, runtime holds
 * sessions/workspaces, and system holds keys/rollback/policy/cache.
 *
 * Array order *is* the page order, top to bottom and clockwise from 12 o'clock
 * on the donut. It runs from the data a user came for outwards to the internals:
 * runtime (what the agent produced), logs (the record of it), browser (the
 * browser's own stores), system (keys, rollback, policy, caches).
 *
 * Deliberately absent: model, agent, MCP, skill, command, gateway, memory and
 * rules all live under the **settings** panel, and the library index is not a
 * data store. The data center must not reimplement any of them.
 *
 * Colours reuse the project's existing accent palette — the same hues the
 * agent-mode cards and status colours already use — so the chart reads as
 * part of the app rather than as a foreign widget. Category icons are one
 * lucide line family at one size: cpu (runtime), file-clock (logs),
 * globe (browser), server (system).
 *
 * Module icons follow the same rule with one deliberate exception: the
 * sub-agent record module wears the shared sub-agent glyph
 * (`ui/primitives.ts::subagentGlyph`), the same mark the sub-agent panel and
 * the delegation tool strips draw, because no lucide icon stands for it. Every
 * other module icon is a lucide name.
 */

import type { CategoryDef, ColumnDef, ModuleMeta } from "./types.js";

/**
 * Column sets for the record tables -- one per module whose core row reader
 * has landed. They feed the shared table (`list.ts::buildList`), which maps
 * every `t` onto a `.dc--*` format class and every `w` onto a `.dc--*` track.
 *
 * A module without an entry here has no reader yet, so it cannot show
 * records; the category page still navigates to it, and the page has to say
 * so honestly rather than invent a table.
 */
const col = (
  k: string,
  labelKey: string,
  t?: ColumnDef["t"],
  w?: ColumnDef["w"],
): ColumnDef => ({ k, labelKey, t, w });

const COOKIE_COLUMNS: ColumnDef[] = [
  col("name", "datacenter.col.name", "strong"),
  col("value", "datacenter.col.value", "mono"),
  col("domain", "datacenter.col.domain", "text", "mid"),
  col("expires", "datacenter.col.expires", "num", "date"),
  col("secure", "datacenter.col.secure", "bool", "flag"),
  col("httpOnly", "datacenter.col.httpOnly", "bool", "flag"),
];

const HISTORY_COLUMNS: ColumnDef[] = [
  col("title", "datacenter.col.title", "strong"),
  col("url", "datacenter.col.url", "mono"),
];

const BOOKMARK_COLUMNS: ColumnDef[] = [
  col("name", "datacenter.col.name", "strong"),
  col("url", "datacenter.col.url", "mono"),
  col("folder", "datacenter.col.folder", "text", "mid"),
  col("dateAdded", "datacenter.col.dateAdded", "num", "date"),
];

const LOGIN_COLUMNS: ColumnDef[] = [
  col("origin", "datacenter.col.origin", "text"),
  col("username", "datacenter.col.username", "text"),
  col("kind", "datacenter.col.kind", "text", "mid"),
  col("password", "datacenter.col.password", "secret", "mid"),
];

/* Site permissions are session state in the Electron main process, not a
   file under the data root -- see `CoreProvider.fetchRows`. */
const PERMS_COLUMNS: ColumnDef[] = [
  col("origin", "datacenter.col.origin", "text"),
  col("permission", "datacenter.col.permission", "strong"),
  col("granted", "datacenter.col.granted", "bool", "flag"),
];

const STORAGE_COLUMNS: ColumnDef[] = [
  col("origin", "datacenter.col.origin", "text"),
  col("key", "datacenter.col.key", "strong"),
  col("value", "datacenter.col.value", "mono"),
];

/**
 * The sessions module does not render the shared record table -- its records
 * are conversations, and `sessions.ts::buildSessionList` draws them as one
 * uniform single-line row (shared icon, name, trailing chips) instead.
 * `columns` therefore names only the filter column: `ModulePage`'s filter
 * gate (`filterKey`) requires the key to exist here, and the channel
 * dropdown is the one control the page keeps.
 */
const SESSION_COLUMNS: ColumnDef[] = [
  col("channel", "datacenter.col.channel", "text", "mid"),
];

/**
 * A delegated run (`sub_agents/<id>/`): the task it was given, how much of a
 * conversation it produced, and when it last wrote.  No identity column -- the
 * sub-agent's own role is not persisted beside its turns, so the table shows
 * only what is on disk.
 */
const SUBAGENT_COLUMNS: ColumnDef[] = [
  col("name", "datacenter.col.task", "strong"),
  col("messages", "datacenter.col.messages", "num", "mid"),
  col("turns", "datacenter.col.turns", "num", "mid"),
  col("updated", "datacenter.col.updated", "num", "date"),
];

/**
 * One settled scheduler firing.  `name` is also the filter column, which turns
 * the page's dropdown into the automation panel's "all tasks" picker; `state`
 * and `result` stay the wire values core reported (the panel localises its own
 * copy, this table is the raw record).
 */
const AUTOHISTORY_COLUMNS: ColumnDef[] = [
  col("name", "datacenter.col.task", "strong"),
  col("state", "datacenter.col.state", "text", "mid"),
  col("result", "datacenter.col.result", "text"),
  col("time", "datacenter.col.started", "num", "date"),
];

const EVENT_COLUMNS: ColumnDef[] = [
  col("session", "datacenter.col.session", "mono"),
  col("events", "datacenter.col.events", "num", "mid"),
  col("lastEvent", "datacenter.col.lastEvent", "text", "mid"),
  col("updated", "datacenter.col.updated", "num", "date"),
];

const TELEMETRY_COLUMNS: ColumnDef[] = [
  col("model", "datacenter.col.model", "strong"),
  col("inputTokens", "datacenter.col.inputTokens", "num", "mid"),
  col("outputTokens", "datacenter.col.outputTokens", "num", "mid"),
  col("cost", "datacenter.col.cost", "num", "mid"),
];

const AUDIT_COLUMNS: ColumnDef[] = [
  col("time", "datacenter.col.started", "num", "date"),
  col("plugin", "datacenter.col.plugin", "text", "mid"),
  col("tool", "datacenter.col.tool", "mono"),
  col("ok", "datacenter.col.ok", "bool", "flag"),
  col("durationMs", "datacenter.col.durationMs", "num", "mid"),
];

export const CATEGORIES: CategoryDef[] = [
  {
    id: "runtime",
    nameKey: "datacenter.category.runtime",
    noteKey: "datacenter.category.runtimeNote",
    icon: "cpu",
    color: "#22c55e",
    fg: "#ffffff",
    items: ["sessions", "workspaces", "subagents", "autohistory"],
  },
  {
    id: "logs",
    nameKey: "datacenter.category.logs",
    noteKey: "datacenter.category.logsNote",
    icon: "file-clock",
    color: "#f59e0b",
    fg: "#ffffff",
    items: ["runlog", "events", "telemetry", "audit"],
  },
  {
    id: "browser",
    nameKey: "datacenter.category.browser",
    noteKey: "datacenter.category.browserNote",
    icon: "globe",
    color: "#3b82f6",
    fg: "#ffffff",
    items: ["logins", "cookies", "storage", "bookmarks", "history", "perms"],
  },
  {
    id: "system",
    nameKey: "datacenter.category.system",
    noteKey: "datacenter.category.systemNote",
    icon: "server",
    color: "#8b5cf6",
    fg: "#ffffff",
    items: ["keyfile", "rollback", "safety", "device", "bridge", "cache"],
  },
];

export const categoryById = (id: string): CategoryDef | undefined =>
  CATEGORIES.find((c) => c.id === id);

/**
 * Static metadata for every module, keyed by id. The category pages render
 * their module lists from `CategoryDef.items` + this map; the numbers come
 * from the provider. Icons are lucide names, except `subagent`, which is the
 * shared sub-agent glyph.
 */
export const MODULES: Record<string, ModuleMeta> = {
  // runtime
  sessions: { id: "sessions", labelKey: "datacenter.module.sessions", icon: "message-square", columns: SESSION_COLUMNS, filter: "channel" },
  workspaces: { id: "workspaces", labelKey: "datacenter.module.workspaces", icon: "monitor", columns: SESSION_COLUMNS, filter: "channel" },
  subagents: { id: "subagents", labelKey: "datacenter.module.subagents", icon: "subagent", columns: SUBAGENT_COLUMNS },
  autohistory: { id: "autohistory", labelKey: "datacenter.module.autohistory", icon: "clock", columns: AUTOHISTORY_COLUMNS, filter: "name" },
  // logs
  runlog: { id: "runlog", labelKey: "datacenter.module.runlog", icon: "file-text" },
  events: { id: "events", labelKey: "datacenter.module.events", icon: "list", columns: EVENT_COLUMNS },
  telemetry: { id: "telemetry", labelKey: "datacenter.module.telemetry", icon: "chart-column", columns: TELEMETRY_COLUMNS },
  audit: { id: "audit", labelKey: "datacenter.module.audit", icon: "shield-check", columns: AUDIT_COLUMNS },
  // browser
  logins: { id: "logins", labelKey: "datacenter.module.logins", icon: "key", columns: LOGIN_COLUMNS, filter: "origin" },
  cookies: { id: "cookies", labelKey: "datacenter.module.cookies", icon: "cookie", columns: COOKIE_COLUMNS, filter: "domain" },
  storage: { id: "storage", labelKey: "datacenter.module.storage", icon: "database", columns: STORAGE_COLUMNS, filter: "origin" },
  bookmarks: { id: "bookmarks", labelKey: "datacenter.module.bookmarks", icon: "bookmark", columns: BOOKMARK_COLUMNS, filter: "folder" },
  history: { id: "history", labelKey: "datacenter.module.history", icon: "history", columns: HISTORY_COLUMNS },
  perms: { id: "perms", labelKey: "datacenter.module.perms", icon: "shield", columns: PERMS_COLUMNS, filter: "permission" },
  // system
  keyfile: { id: "keyfile", labelKey: "datacenter.module.keyfile", icon: "lock" },
  rollback: { id: "rollback", labelKey: "datacenter.module.rollback", icon: "rotate-ccw" },
  safety: { id: "safety", labelKey: "datacenter.module.safety", icon: "shield" },
  device: { id: "device", labelKey: "datacenter.module.device", icon: "monitor" },
  bridge: { id: "bridge", labelKey: "datacenter.module.bridge", icon: "plug" },
  cache: { id: "cache", labelKey: "datacenter.module.cache", icon: "box" },
};
