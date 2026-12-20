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
 * Data-center domain types.
 *
 * The data center is a first-class Encre Agent Desktop Subwindow (ESD) page (same tier as the browser tab), not
 * a webview. It is split into halves that must stay separate:
 *
 * - **registry** (`registry.ts`) — what data *can* exist: the four categories and
 *   the modules inside them. Static, hand-maintained schema.
 * - **provider** (`provider.ts`) — what data *does* exist right now: per-module
 *   record counts and rows, served by core over the unified WebSocket protocol,
 *   so no page imports data directly.
 *
 * Every user-visible string in the registry is an **i18n key**, never a literal:
 * the schema is static but the labels are not.
 */

/**
 * How a cell is rendered. Each value maps onto one `.dc--<type>` class in
 * styles.css -- see `list.ts::formatClass`.
 *
 * `html` is the escape hatch for cells the page builds itself (a lucide icon,
 * an action button); its content is written by the renderer, never by a
 * record from core.
 */
export type ColumnType =
  | "text"
  | "strong"
  | "mono"
  | "num"
  | "secret"
  | "bool"
  | "html";

/**
 * Track for a *middle* column. The leading column is always the shared name
 * cell and a trailing `action` column is always the shared actions cell, so
 * only the columns in between need a size; leave it unset to get the shared
 * flexible cell.
 *
 * Tracks are definite so a header cell and its body cell cannot drift apart.
 */
export type ColumnWidth = "mid" | "date" | "flag" | "action";

export interface ColumnDef {
  /** Key into {@link Row}. */
  k: string;
  /** i18n key for the column header. */
  labelKey: string;
  /** Cell rendering class. Defaults to plain text. */
  t?: ColumnType;
  /** Grid track class. Defaults to `mid`. */
  w?: ColumnWidth;
}

export interface Row {
  id: string;
  [key: string]: unknown;
}

export interface CategoryDef {
  id: string;
  /** i18n key for the category name. */
  nameKey: string;
  /** i18n key for the one-line description under the name. */
  noteKey: string;
  /** Lucide icon name, kebab-case. */
  icon: string;
  /** Pie slice fill + the category tile's icon-chip background. */
  color: string;
  /** Icon colour drawn on top of {@link color}. */
  fg: string;
  /** Module ids, in display order. */
  items: string[];
}

/** One row of the home page's category list (= one pie slice). */
export interface CategoryCount {
  id: string;
  nameKey: string;
  color: string;
  /** File count for the category (directory stores count their entries). */
  n: number;
  /** Bytes on disk — the pie's slice weight. */
  bytes: number;
}

/** Real statistics for one module, as reported by core's survey. */
export interface ModuleStat {
  files: number;
  bytes: number;
}

/** One module entry of a survey category (the survey counts files and bytes
 *  only -- directory stores count entries, not files). */
export interface SurveyModule {
  id: string;
  files: number;
  bytes: number;
}

/** One category of the survey payload. */
export interface SurveyCategory {
  id: string;
  files: number;
  bytes: number;
  modules: SurveyModule[];
}

/** The full `datacenter_survey` payload core reports: the data root it
 *  scanned plus per-category / per-module statistics. */
export interface SurveyPayload {
  root: string;
  generated_at?: number;
  total_bytes: number;
  categories: SurveyCategory[];
}

/** One module's records, fetched from core. */
export interface ModuleRows {
  rows: Row[];
  /** Total record count on the backend (may exceed `rows.length`). */
  total: number;
  /** True when the backend capped what it sent. */
  truncated: boolean;
}

/** Static metadata for one module (category pages render from this). */
export interface ModuleMeta {
  id: string;
  /** i18n key for the module name. */
  labelKey: string;
  /**
   * Lucide icon name, kebab-case — with one exception: `subagent` selects the
   * shared sub-agent glyph (`ui/primitives.ts::subagentGlyph`) instead of a
   * lucide lookup, so a delegated run wears the same mark as everywhere else
   * in the app.
   */
  icon: string;
  /** Set when the module has a table view backed by a core row reader. */
  columns?: ColumnDef[];
  /**
   * Column whose distinct values become the module page's filter options —
   * the automation history's "All tasks" pattern: pick a value, match rows,
   * instead of typing a substring. Must name one of `columns`.
   */
  filter?: string;
}

/** One `tool_calls` entry of a trace message, verbatim from the turn file
 *  (`arguments` keeps the model's raw string form; core clips only length). */
export interface TraceToolCall {
  id: string;
  name: string;
  arguments: string;
}

/** One message of a turn's detail payload. `blocks` is present only when
 *  the on-disk content was a block list; image payloads are omitted there
 *  (stated by `omitted: true`) rather than shipped to the renderer. */
export interface TraceMessage {
  role: string;
  name: string;
  tool_call_id: string;
  /** Message timestamp in milliseconds when the turn file recorded one. */
  ts: number;
  /** Plain text of the body (joined text blocks), length-clipped by core. */
  text: string;
  /** Display-only failure flag on tool results (`Error…` / traceback). */
  error: boolean;
  tool_calls: TraceToolCall[];
  blocks?: Array<Record<string, unknown>>;
}

/** One turn summary of the overview payload. */
export interface TraceTurnSummary {
  index: number;
  file: string;
  count: number;
  tools: string[];
  tool_count: number;
  preview: string;
  ts: number;
  error: boolean;
  /** True when the turn carries the assembled system prompt. */
  has_system: boolean;
}

/** One row of the overview's flat event stream. `kind: "call"` carries the
 *  paired tool result (matched server-side by `tool_call_id`); `call` is the
 *  call's index within its assistant message (detail lookup), -1 for msgs. */
export interface TraceEvent {
  kind: "msg" | "call";
  role?: string;
  name?: string;
  turn: number;
  step: number;
  call: number;
  ts: number;
  end: number;
  preview?: string;
  args?: string;
  result?: string;
  error: boolean;
}

/**
 * Whatever the `datacenter_session` wire message returned. Overview mode
 * fills `turns`; detail mode fills `turn` + `entries`; the `error` field
 * carries core's verdict (`not_found` / `bad_turn` / `no_turns` / `""`).
 */
export interface SessionTracePayload {
  id: string;
  error: string;
  name?: string;
  channel?: string;
  created?: number;
  updated?: number;
  messages?: number;
  turn_count?: number;
  truncated?: boolean;
  turns?: TraceTurnSummary[];
  events?: TraceEvent[];
  events_truncated?: boolean;
  turn?: number;
  /** Detail mode only: the turn file the entries came from. */
  file?: string;
  entries?: TraceMessage[];
}

/**
 * Supplies the dynamic half of the page. The numbers come from the core
 * server's `datacenter_survey` wire message; `load()` must be awaited
 * once before the synchronous getters return real values.
 */
export interface DataProvider {
  /** Fetch the survey from core. Resolves false when core is unreachable. */
  load(): Promise<boolean>;
  /** The data root core reported, e.g. `~/.dunimd/encre`. Empty pre-survey. */
  readonly root: string;
  /** Per-category statistics, in `CATEGORIES` order. */
  countsByCategory(): CategoryCount[];
  /** File count for one module. */
  countOf(moduleId: string): number;
  /** Files + bytes for one module. Zeros until the survey lands. */
  statOf(moduleId: string): ModuleStat;
  /** Records for one module, fetched live from core. */
  fetchRows(moduleId: string): Promise<ModuleRows>;
  /** One session's conversation trace: overview, or one turn's detail. */
  fetchSessionTrace(sid: string, turn?: number): Promise<SessionTracePayload | null>;
  /** File count across every module. */
  total(): number;
}
