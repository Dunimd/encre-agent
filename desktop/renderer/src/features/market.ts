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
 * Plugin market view — web app-store style.
 *
 * A content-area sub-view sharing the #agents-view slot and motion contract
 * (see the "Sub-view switch" block in styles.css).  Two data planes merge
 * into one browsable store:
 *
 *   - the LOCAL registry snapshot: core/stream.ts re-dispatches every
 *     `plugin_changed` frame as `encre-plugin-states` carrying
 *     PluginStateEntry[] (name, version, state, installed, enabled, ...);
 *   - the CENTRAL index (ea-cwh): `market_catalog` frames arrive on connect
 *     and whenever the daily index refresh changes, re-dispatched as
 *     `encre-market-catalog` with curated display fields, the pinned
 *     version and the PyPI package per published plugin.
 *
 * Cards/detail render the merge (MarketItem): local state wins for what is
 * installed and drives the "updatable" badge when the index pins a newer
 * version than the local one.  "Installed" means the package is present on
 * this machine — the app's own system-default packages and entry-point
 * installs included — not merely written in `installed.json`, which only
 * market/zip installs ever touched.
 *
 * Both planes are mirrored into `core/plugin_info.ts` and
 * `core/market_index.ts` by the stream, and `hydrate()` reads them back on
 * open: the frames go out during boot while this view can only be opened by
 * a click afterwards, so listening alone would wait for a push that already
 * happened.
 *
 * Layout: two tabs (Discover / Installed) sharing the sub-view tab control
 * with Automation, with the search box docked right — one flat store page.
 * The Discover tab is the store front of the CENTRAL index ONLY: a plugin
 * that never went through ``encre-plugin publish`` has no curated entry and
 * is not browsable there; locally installed plugins surface in Installed.
 * The merged list and filtered base are cached, and the search is debounced
 * so hundreds of entries stay smooth.
 *
 * An index that has published nothing is reported as such — its real version
 * and entry count, never a shelf of made-up entries — and the view then
 * opens on Installed, because that is the half of the store this machine can
 * actually show.
 *
 * Real protocol wiring:
 *   install/update -> {type:"market_install", name} (ledger + activation;
 *                     the backend pulls the pinned wheel when the index
 *                     is newer)
 *   uninstall -> {type:"plugin_uninstall", name}   (asked first, Dialog.confirm)
 *   enable    -> {type:"plugin_enable", name}
 *   disable   -> {type:"plugin_disable", name}     (asked first, Dialog.confirm)
 *   skill text -> {type:"get_skill_detail", name}  -> `skill_detail` (body + the
 *                     package's own file list)
 *   skill file -> {type:"get_skill_file", name, path} -> `skill_file`, read from
 *                     inside the skill's own directory
 * Results arrive back as `encre-plugin-lifecycle-ok` / `-error` DOM events
 * plus an authoritative `encre-plugin-states` snapshot, which re-renders.
 *
 * `mandatory` tier entries are runtime core and hidden from the market.
 */

import { t } from "./i18n.js";
import { EALoader } from "./ealoader.js";
import { isDemoMode, demoItemName, demoDescText, demoPreviewText, demoModelName } from "./demo_mode.js";
import { send } from "../core/ws.js";
import { getState, showToast } from "../core/state.js";
import { permissionModeGroup } from "../core/permission_mode.js";
import { permissionPickerHtml, bindPermissionPicker } from "../ui/permission_picker.js";
import { modelProviderDisplayNameImpl } from "../app-model-selector.js";
import { scheduleRender } from "../core/render_scheduler.js";
import { escapeAttr as esc } from "../core/text.js";
import { emptyCenter, emptyTitle, emptyState, settingsCard, lucideIcon, modelFormRow, modelFormLabel } from "../ui/primitives.js";
import { guardHtml, safeCreateIcons } from "../core/ui_boundary.js";
import { renderPluginSlot, PLUGIN_SLOTS } from "../plugin_sdk/slots.js";
import { renderDropdownImpl, bindDropdownImpl, type DropdownOption } from "../ui/dropdown.js";
import { runScheduledRenderNow } from "../core/render_scheduler.js";
import { registerSurface, unregisterSurface } from "../core/scope.js";
import { hideViewAnimated, removeAnimated, showViewAnimated } from "../ui/animate.js";
import { renderCrumbs } from "../ui/crumbs.js";
import { mountPanelEditor } from "../ui/panel_editor.js";
import { Dialog } from "../ui/dialog.js";
import { PROGRESS_HOLD_MS, PROGRESS_WATCHDOG_MS, progressBar } from "../ui/progress.js";
import { metaFor, toolIconHtml } from "../chat/tool_meta.js";
import { pluginIconHtml } from "../ui/plugin_assets.js";
import { openConnectorAuth } from "../ui/connector_auth.js";
import { platformIconHtml } from "../ui/icons.js";
import { iconButton } from "../ui/icon-button.js";
import { handleMarkdownContentClick, renderMarkdown } from "../chat/chat_markdown.js";
import { pluginStates } from "../core/plugin_info.js";
import { marketIndex } from "../core/market_index.js";
import type { MarketCatalogEntry, PluginStateEntry } from "../core/types.js";

/** In-flight lifecycle operation per plugin name; cleared by the next
 *  snapshot / lifecycle reply.  Renders spinner-disabled buttons so a click
 *  cannot double-fire while the server works. */
type PendingOp = "install" | "uninstall" | "enable" | "disable";

/** Collapse `references/../notes.md` into `notes.md` the way a link inside a
 *  skill document spells it, so the reader can match it against the list of
 *  files the package really carries. */
function resolveSkillPath(path: string): string {
  const out: string[] = [];
  for (const part of path.split("/")) {
    if (!part || part === ".") continue;
    if (part === "..") out.pop();
    else out.push(part);
  }
  return out.join("/");
}

/** One market card: the merge of the local registry state and the central
 *  (ea-cwh) catalogue entry under the same plugin name.  Either plane can
 *  be absent — a bundled plugin unknown to the index, or a catalogue-only
 *  plugin that has never been installed here. */
interface MarketItem {
  name: string;
  /** Display version: the local one when installed, else the index one. */
  version: string;
  description: string;
  /** Short human-friendly label; blank falls back to `name` when rendered. */
  displayName: string;
  author: string;
  icon: string;
  tags: string[];
  permissions: string[];
  /** Engine-level resource grants (the fail-closed layer). */
  resources: Record<string, unknown>;
  /** Renderer surfaces the plugin may reach. */
  uiPermissions: Record<string, unknown>;
  provides: Record<string, string[]>;
  homepage: string;
  repository: string;
  docs: string;
  email: string;
  local?: PluginStateEntry;
  central?: MarketCatalogEntry;
  installed: boolean;
  /** Index pins a strictly newer version than the installed one. */
  updatable: boolean;
}

/**
 * A manifest states a machine grant (``filesystem:write``); a person needs to
 * know what that means and how much it costs.  Each known grant maps to one
 * sentence-shaped label, the glyph of the capability, and a risk tier; the
 * raw id stays under the label so an auditor still sees the exact grant.
 * Unknown grants are shown as-is rather than guessed at.
 */
interface PermMeta {
  icon: string;
  labelKey: string;
  risk: "low" | "mid" | "high";
}

const PERM_META: Record<string, PermMeta> = {
  "filesystem:read": { icon: "eye", labelKey: "market.permRead", risk: "low" },
  "filesystem:write": { icon: "pencil-line", labelKey: "market.permWrite", risk: "mid" },
  network: { icon: "globe", labelKey: "market.permNetwork", risk: "mid" },
  "network:outbound": { icon: "globe", labelKey: "market.permNetwork", risk: "mid" },
  "process:exec": { icon: "terminal", labelKey: "market.permExec", risk: "high" },
  shell: { icon: "terminal", labelKey: "market.permExec", risk: "high" },
};

function permMeta(id: string): PermMeta {
  const key = (id || "").trim().toLowerCase();
  const exact = PERM_META[key];
  if (exact) return exact;
  if (key.startsWith("filesystem:write")) return PERM_META["filesystem:write"];
  if (key.startsWith("filesystem")) return PERM_META["filesystem:read"];
  if (key.startsWith("network") || key.includes("http")) return PERM_META.network;
  if (key.startsWith("process") || key.startsWith("shell")) return PERM_META["process:exec"];
  return { icon: "shield", labelKey: "market.permOther", risk: "mid" };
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
  network: "globe",
  network_listen: "radio",
  file_read: "eye",
  file_write: "pencil-line",
  process_spawn: "terminal",
  environment: "variable",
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
  tool_meta: "wrench",
  contributions: "blocks",
};

/** Engine grant key → its translated label key.  A key missing here (an
 *  unmapped grant) falls back to showing the raw id. */
const GRANT_LABELS: Record<string, string> = {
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
  "file_write", "process_spawn", "memory_write", "config_write", "all",
]);
const GRANT_LOW = new Set([
  "file_read", "memory_read", "system_info", "providers", "tool_meta", "contributions",
]);

function grantMeta(key: string): { icon: string; risk: "low" | "mid" | "high" } {
  const id = (key || "").trim().toLowerCase();
  const risk = GRANT_HIGH.has(id) ? "high" : GRANT_LOW.has(id) ? "low" : "mid";
  return { icon: GRANT_ICONS[id] || "shield", risk };
}

/** One shelf of the store: what kind of contribution a plugin makes. */
type MarketGroup = "skill" | "mcp" | "agent" | "tool" | "core";

/**
 * A package whose whole identity IS its tools (``ea-tool-*``, or anything
 * that contributes nothing but tools).  Its detail page does not list them:
 * printing "Tools: grep" under a page titled "ea-tool-grep" repeats what the
 * page already says.  Every other kind — skills / connectors / agents / core
 * — does use tools, so there the section is exactly what the reader needs.
 */
function isToolOnlyPackage(a: MarketItem): boolean {
  // The shelf IS the identity: something filed under tools has nothing to
  // gain from a list that repeats its own tools.  Skills, connectors, agents
  // and core plugins sit on other shelves and keep the section.
  return groupOf(a) === "tool";
}

/** Tags every package carries (packaging metadata, not a shelf topic). */
const GENERIC_TAGS = new Set(["encre", "ea", "official", "plugin", "plugins", "system", "system-default"]);

/** The word the hero sets after Discover — always English, like the brand word
 *  itself, in every locale, and each shelf gets its own colour so the
 *  headline says which store you are in before you read the word. */
const HERO_BRAND: Record<MarketGroup, { label: string; color: string }> = {
  skill: { label: "Skills", color: "#059669" },
  mcp: { label: "Connectors", color: "#0891b2" },
  agent: { label: "Agents", color: "#7c3aed" },
  tool: { label: "Tools", color: "#ea580c" },
  core: { label: "Core", color: "#475569" },
};

/** Five fixed residents per shelf: bundled plugins whose icons stand for
 *  that store face. Shelves without bundled residents (connectors, agents,
 *  core) show their own items instead — the banner's icons must belong to
 *  the shelf you are standing in, never one shared set for every tab. */
const HERO_RESIDENTS: Partial<Record<MarketGroup, string[]>> = {
  skill: ["ea-skill-deep-research", "ea-skill-data-analysis", "ea-skill-audio", "ea-skill-image-generation", "ea-skill-canvas-design"],
  tool: ["ea-tool-agent", "ea-tool-browser", "ea-tool-image", "ea-tool-database", "ea-tool-email"],
};

/**
 * The shelf a plugin belongs on.  A plugin can declare several surfaces
 * (a tool plugin also ships its use-instructions as a skill), so the order
 * decides: an MCP server or an agent provider is shelved as such, a plugin
 * that exposes tools is a tool, everything else that ships skills is a skill,
 * and the mandatory tier is core.  Name prefixes are the last resort for
 * index-only entries whose declaration the index has not published.
 */
function groupOf(a: MarketItem): MarketGroup {
  if (a.local?.tier === "mandatory") return "core";
  const p = a.provides || {};
  if ((p.mcp || []).length || (p.gateways || []).length) return "mcp";
  if ((p.agents || []).length) return "agent";
  if ((p.tools || []).length) return "tool";
  if ((p.skills || []).length) return "skill";
  if (a.name.startsWith("ea-tool-")) return "tool";
  if (a.name.startsWith("ea-skill-")) return "skill";
  return "core";
}

/** Card icon for one market item.  Gateway connector plugins (S8:
 *  provides.gateways) show the same platform icon file the connector
 *  settings panel uses (keyed by adapter id, e.g. "qqbot"), never the
 *  manifest's generic lucide fallback — the store face and the panel face
 *  must be the same glyph.  Everything else keeps its manifest icon. */
function itemIconHtml(a: MarketItem): string {
  const gateways = (a.provides || {}).gateways || [];
  if (gateways.length) return platformIconHtml(gateways[0], 22);
  return pluginIconHtml(a.icon, a.name, { emojiClass: "market-emoji" });
}

/** Dotted-version compare (>0 when `a` is newer).  Numeric segments
 *  compare numerically, others lexically; missing trailing segments count
 *  as "0".  Heuristic, not full PEP440 — mirrors the backend's
 *  `market_catalog.version_gt`. */
function vcmp(a: string, b: string): number {
  const pa = String(a || "").split(/[._+-]/);
  const pb = String(b || "").split(/[._+-]/);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const sa = i < pa.length ? pa[i] : "0";
    const sb = i < pb.length ? pb[i] : "0";
    if (sa === sb) continue;
    const na = Number(sa);
    const nb = Number(sb);
    if (Number.isInteger(na) && Number.isInteger(nb)) return na > nb ? 1 : -1;
    return sa > sb ? 1 : -1;
  }
  return 0;
}

/** Which catalogue an instance speaks for.  The two surfaces share this
 *  whole view — same top bar, same hero, same chips, same rows, same detail
 *  page — and differ only in the data plane behind them. */
export type MarketMode = "remote" | "installed";

export interface MarketOptions {
  /** "remote" (default) = the central index; "installed" = this machine. */
  mode?: MarketMode;
  /** Embedded inside settings: no view animation, no Installed / Add-plugin
   *  header actions (they name surfaces that only make sense in the app
   *  view). */
  embedded?: boolean;
}

export class Market {
  private el: HTMLElement;
  private mode: MarketMode;
  private embedded: boolean;
  private body: HTMLElement | null = null;
  /** The category tab strip in the top bar (All / Skills / Connectors / …). */
  private cats: HTMLElement | null = null;
  private tabbar: HTMLElement | null = null;
  /** The crumb band the detail page lives under (shared crumbs component). */
  private crumbBar: HTMLElement | null = null;
  /** Its right end: the plugin's own links plus the Settings button (remote). */
  private pageTools: HTMLElement | null = null;
  private built = false;
  private bound = false;
  private isOpen = false;
  private mounted = false;

  private query = "";
  /** The active category tab — one of the five contribution shelves
   *  (skill / mcp / agent / tool / core). */
  private category: MarketGroup = "skill";
  /** The active tag chip (a plugin-declared tag), "" for All. */
  private tagFilter = "";
  private detailName: string | null = null;

  /** The live registry snapshot — the market's local data plane. */
  private states: PluginStateEntry[] = [];
  /** Central index (ea-cwh) entries — the market's catalogue data plane. */
  private central: MarketCatalogEntry[] = [];
  private centralSource = "none";
  /** Curated-index provenance, shown verbatim in the empty state so an
   *  empty store reads as "this index has published nothing yet" instead of
   *  looking like a failed load. */
  private indexVersion = "";
  private generatedAt = "";
  /** True once each plane delivered its first snapshot (even an empty
   *  one).  The "loading" state only applies while BOTH are outstanding —
   *  after that an empty market is a legitimate state, not a wait. */
  private statesArrived = false;
  private catalogArrived = false;
  private pending = new Map<string, PendingOp>();
  /** When each in-flight operation's progress bar started, so the bar can hold
   *  for one full sweep even when the reply lands sooner. */
  private pendingSince = new Map<string, number>();
  /** A repaint asked for while an operation was in flight.  It is done the
   *  moment the bar retires, never in the middle of it. */
  private repaintOwed = false;
  /** Skill texts the backend answered, by skill name. */
  private skillDetails = new Map<string, { description: string; body: string; files: string[] }>();
  /** Skill text requests already sent, cleared when their reply lands. */
  private skillDetailPending = new Set<string>();
  /** Files of a skill package already read, keyed `skill::path`. */
  private skillFiles = new Map<string, string>();
  /** Which of those reads came back unreadable, so the reader says so once. */
  private skillFileErrors = new Set<string>();
  /** Reads already asked for, so a redraw cannot double-fire one request. */
  private skillFilePending = new Set<string>();
  /** Package READMEs already fetched, keyed by plugin name — the About tab. */
  private readmes = new Map<string, string>();
  /** README reads already asked for, so a redraw cannot double-fire one. */
  private readmePending = new Set<string>();
  /** Which sheet of the detail page is showing: the package README (About)
   *  or the contribution catalogue (Details).  About is the entry. */
  private detailTab: "about" | "details" = "about";
  /** The floating SKILL.md reader, while it is open. */
  private skillReader: HTMLElement | null = null;
  /** Which skill the reader shows and the files walked into, oldest first. */
  private readerView: { skill: string; trail: string[] } | null = null;
  /** The Add-plugin editor card (`.panel-editor` on #main-content), while open. */
  private addEditor: HTMLElement | null = null;

  /** The current filtered result — the grouped list drawn on screen. */
  private list: MarketItem[] = [];
  private searchTimer: number | null = null;

  constructor(root?: HTMLElement | null, opts: MarketOptions = {}) {
    this.el = root || document.getElementById("market-view")!;
    this.mode = opts.mode || "remote";
    this.embedded = !!opts.embedded;
    this.el.addEventListener("click", (e) => this.onClick(e));
    this.el.addEventListener("input", (e) => this.onInput(e));
  }

  /**
   * Paint into an embedded host (settings → plugins panel).  Same shell, same
   * rendering path as the app view; only the view animation is skipped,
   * because the host panel owns its own visibility.
   */
  mount(): void {
    if (!this.mounted) {
      this.mounted = true;
      this.buildShell();
      this.bindEvents();
    }
    this.isOpen = true;
    this.hydrate();
    this.renderBody();
  }

  open(): void {
    if (this.isOpen) return;
    this.isOpen = true;
    if (!this.built) this.buildShell();
    if (!this.bound) this.bindEvents();
    this.hydrate();
    this.renderBody();
    showViewAnimated(this.el);
  }

  close(): void {
    if (!this.isOpen) return;
    this.isOpen = false;
    this.skillReader?.remove();
    this.skillReader = null;
    this.closeAddPanel();
    this.pending.clear();
    this.pendingSince.clear();
    hideViewAnimated(this.el);
  }

  toggle(): void {
    if (this.isOpen) this.close();
    else this.open();
  }

  get active(): boolean {
    return this.isOpen;
  }

  // ── Add-plugin editor (`.panel-editor` on #main-content) ───────────

  /**
   * Open the Add-plugin editor.  One form, exited through the footer
   * Cancel/Confirm pair only: a save/cancel main page, so the unified arrow
   * contract hides the top-bar arrow and leaving with an edited-but-
   * unsubmitted form asks before discarding.  The first two rows pick
   * the plugin type (agent / MCP / skill package) and the install method
   * (manual configuration / ZIP package — the skill package is ZIP-only), and
   * the body below swaps to the matching form.  Both paths funnel into the
   * standard-plugin install pipeline: a manual config is turned into a
   * manifest package by the backend, a ZIP goes through plugin_install.
   */
  private openAddPanel(): void {
    if (this.addEditor?.isConnected) return;
    const host = document.getElementById("main-content");
    if (!host) return;

    const envRowHtml = (): string => `
      <div class="mcp-env-row">
        <input type="text" class="model-form-input mcp-env-key" placeholder="${t("settings.mcpEnvKey")}" />
        <input type="text" class="model-form-input mcp-env-value" placeholder="${t("settings.mcpEnvValue")}" />
        ${iconButton({ extraClass: "mcp-env-remove", tooltip: t("settings.remove") })}
      </div>`;

    // Five plugin kinds the installer covers; each maps to exactly one
    // install pipeline (see refreshBody / submit) so a kind can never leak
    // into another's path.
    const typeOptions: DropdownOption[] = [
      { id: "agent", label: t("market.addTypeAgent") },
      { id: "mcp", label: t("market.addTypeMcp") },
      { id: "skill", label: t("market.addTypeSkill") },
      { id: "tool", label: t("market.addTypeTool") },
      { id: "core", label: t("market.addTypeCore") },
    ];
    const methodOptionsFull: DropdownOption[] = [
      { id: "manual", label: t("market.addMethodManual") },
      { id: "zip", label: t("market.addMethodZip") },
      { id: "plugin", label: t("market.addMethodPlugin") },
    ];
    const transportOptions: DropdownOption[] = [
      { id: "stdio", label: t("settings.transportTagStdio") },
      { id: "http", label: t("settings.transportTagHttp") },
    ];
    // Execution-model options for the agent form — enabled models only (the
    // same filter the automation dialog applies), ids are flat modelConfigs
    // indexes.  The permission picker mirrors the four chat permission modes.
    const allModels = getState().modelConfigs || [];
    const enabledModels = allModels.filter((m) => m.enabled !== false);
    const modelOptions: DropdownOption[] = enabledModels.map((m) => ({
      id: String(allModels.indexOf(m)),
      label: isDemoMode() ? demoModelName(m.model_id) : m.name,
      hint: modelProviderDisplayNameImpl.call(null, allModels.indexOf(m)),
    }));
    // The initially selected execution model falls back to the first enabled
    // one when the active index points at a disabled model.
    let agentModelIndex = (() => {
      const idx = getState().activeModelIndex;
      if (allModels[idx] && allModels[idx].enabled !== false) return idx;
      const first = allModels.findIndex((m) => m.enabled !== false);
      return first >= 0 ? first : idx;
    })();
    let agentPerm = permissionModeGroup("default");

    const handle = mountPanelEditor(host, {
      title: t("market.addPlugin"),
      // Save/cancel main page → the unified contract auto-hides the top-bar
      // arrow (the footer owns exiting); the custom Cancel/Confirm pair is
      // wired by the shared shell, and leaving with edits still in the form
      // asks before discarding them.
      chrome: {},
      // The body is styled purely by the stylesheet here (no inline flex).
      bodyStyle: "",
      footerButtonsHtml: `
              <button type="button" class="btn" data-add-cancel>${t("common.cancel")}</button>
              <button type="button" class="btn btn--primary" data-add-ok>${t("common.confirm")}</button>`,
      cancelSelector: "[data-add-cancel]",
      onClose: () => this.closeAddPanel(),
      bodyHtml: `
      <div class="model-form-row auto-model-perm-row">
            <div class="auto-model-perm-col">
              ${modelFormLabel("")}${t("market.addTypeLabel")}</label>
              <div class="model-form-dropdown-row">
                ${renderDropdownImpl("market-add-type-dd", typeOptions, "agent", () => {})}
              </div>
            </div>
            <div class="auto-model-perm-col">
              ${modelFormLabel("")}${t("market.addMethodLabel")}</label>
              <div class="model-form-dropdown-row" data-add="method-dd-slot">
                ${renderDropdownImpl("market-add-method-dd", methodOptionsFull, "manual", () => {})}
              </div>
            </div>
          </div>
          <div class="market-add-form hidden" data-add-body="agent">
            ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.subAgentName")}</label><input type="text" class="model-form-input" data-add="agent-name" placeholder="${t("settings.subAgentNamePlaceholder")}" />`)}
            ${modelFormRow(`${modelFormLabel("")}${t("settings.description")}</label><input type="text" class="model-form-input" data-add="agent-desc" placeholder="${t("settings.subAgentDescPlaceholder")}" />`)}
            <div class="model-form-row auto-model-perm-row">
              <div class="auto-model-perm-col">
                ${modelFormLabel("")}${t("automation.modelLabel")}</label>
                <div class="model-form-dropdown-row">
                  ${renderDropdownImpl("market-add-agent-model-dd", modelOptions, String(agentModelIndex), () => {})}
                </div>
              </div>
              <div class="auto-model-perm-col">
                ${modelFormLabel("")}${t("input.permissionMode")}</label>
                <div class="model-form-dropdown-row">
                  ${permissionPickerHtml("market-add-agent-perm", agentPerm)}
                </div>
              </div>
            </div>
            ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.systemPrompt")}</label><textarea class="setting-rich-text" data-add="agent-prompt" placeholder="${t("settings.subAgentSystemPromptPlaceholder")}"></textarea>`)}
          </div>
          <div class="market-add-form hidden" data-add-body="mcp">
            ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.serverName")}</label><input type="text" class="model-form-input" data-add="mcp-name" placeholder="${t("settings.mcpNamePlaceholder")}" />`)}
            ${modelFormRow(`${modelFormLabel("")}${t("settings.mcpTransport")}</label><div class="model-form-dropdown-row">
                ${renderDropdownImpl("market-add-mcp-transport", transportOptions, "stdio", () => {})}
              </div>`)}
            <div class="mcp-transport-fields" data-add="mcp-stdio">
              ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.mcpCommand")}</label><input type="text" class="model-form-input" data-add="mcp-command" placeholder="${t("settings.mcpCommandPlaceholder")}" />`)}
              ${modelFormRow(`${modelFormLabel("")}${t("settings.mcpArgs")}</label><input type="text" class="model-form-input" data-add="mcp-args" placeholder="${t("settings.mcpArgsPlaceholder")}" />`)}
            </div>
            <div class="mcp-transport-fields" data-add="mcp-http" style="display:none">
              ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.mcpUrl")}</label><input type="text" class="model-form-input" data-add="mcp-url" placeholder="${t("settings.mcpUrlPlaceholder")}" />`)}
            </div>
            <div class="model-form-row" style="flex-direction:column;align-items:stretch">
              <div class="mcp-env-label-row">
                ${modelFormLabel("")}${t("settings.mcpEnvVars")}</label>
                <button type="button" class="btn-icon" data-add="mcp-add-env" data-tooltip="${t("settings.mcpAddEnv")}">
                  ${lucideIcon("plus")}
                </button>
              </div>
              <div data-add="mcp-env-list"></div>
            </div>
          </div>
          <div class="market-add-form hidden" data-add-body="zip">
            <div class="market-add-dropzone" data-add-pick>
              ${lucideIcon("upload")}
              <span class="market-add-drop-hint">${t("market.addZipHint")}</span>
              <span class="market-add-drop-file"></span>
              <input type="file" accept=".zip" class="market-add-file-input" style="display:none" />
            </div>
          </div>
        </div>`,
    });
    const editor = handle.editor;
    editor.dataset.marketAdd = "1";
    this.addEditor = editor;
    // The add-editor is a click-away-adjacent floating surface: registering it
    // as ephemeral means every view switch (leaving the market for settings,
    // swapping sessions) closes it through the same door as every popup,
    // instead of it lingering above the view it no longer belongs to.
    registerSurface(editor, {
      scope: "ephemeral",
      onClose: () => { this.addEditor = null; },
    });
    // The shared shell already ran lucide over the whole card.

    const body = editor.querySelector(".dialog-body") as HTMLElement;
    const okBtn = editor.querySelector("[data-add-ok]") as HTMLButtonElement;
    let addType: "agent" | "mcp" | "skill" | "tool" | "core" = "agent";
    let method: "manual" | "zip" | "plugin" = "manual";
    let transport: "stdio" | "http" = "stdio";
    let file: File | null = null;

    // The gate: every kind maps to ONE pipeline, and every path ends in a
    // STANDARD plugin package — a self-contained EA Python package.
    // manual config → packaged by the backend (plugin_install_agent /
    // plugin_install_mcp convert it into a standard package); a plain zip
    // → converted through the standard install pipeline (plugin_install);
    // a plugin package (.whl / .zip) → installed directly (the same
    // plugin_install door, already standard).  skill / tool / core are
    // package-only: their method dropdown collapses to the zip choice.
    const rebuildMethodDd = (): void => {
      const slot = editor.querySelector("[data-add=\"method-dd-slot\"]") as HTMLElement | null;
      if (!slot) return;
      const locked = addType === "skill" || addType === "tool" || addType === "core";
      if (locked && method !== "zip") method = "zip";
      const choices = locked ? methodOptionsFull.filter((o) => o.id === "zip") : methodOptionsFull;
      slot.innerHTML = renderDropdownImpl("market-add-method-dd", choices, method, () => {});
      bindDropdownImpl("market-add-method-dd", (val) => {
        method = val as "manual" | "zip" | "plugin";
        refreshBody();
      });
    };
    const refreshBody = (): void => {
      const manualView = (addType === "agent" || addType === "mcp") && method === "manual";
      const next = manualView ? addType : "zip";
      body.querySelectorAll<HTMLElement>("[data-add-body]").forEach((el) => {
        el.classList.toggle("hidden", el.dataset.addBody !== next);
      });
      // The dropzone names the door: a plain zip is converted to a standard
      // package on install, a plugin package (.whl / .zip) goes in as-is.
      const hint = body.querySelector(".market-add-drop-hint") as HTMLElement | null;
      if (hint) hint.textContent = method === "plugin" ? t("market.addPluginHint") : t("market.addZipHint");
      const picker = body.querySelector(".market-add-file-input") as HTMLInputElement | null;
      if (picker) picker.accept = method === "plugin" ? ".whl,.zip" : ".zip";
      okBtn.textContent = manualView ? t("common.confirm") : t("market.install");
    };
    rebuildMethodDd();
    refreshBody();

    const submit = (): void => {
      const toastErr = (msg: string): void => showToast(t("market.brand"), msg, "error");
      // ZIP path: the package goes through the standard plugin install
      // pipeline (plugin_install) — the same door a manual config's
      // generated manifest package enters through.  skill / tool / core
      // packages land here unconditionally.
      const manualView = (addType === "agent" || addType === "mcp") && method === "manual";
      if (!manualView) {
        if (!file) { toastErr(t("market.addNeedFile")); return; }
        const reader = new FileReader();
        reader.onload = () => {
          const data = String(reader.result || "");
          const b64 = data.includes(",") ? data.slice(data.indexOf(",") + 1) : data;
          send({ type: "plugin_install", data_b64: b64, filename: file!.name });
          showToast(t("market.brand"), t("market.install"));
        };
        reader.readAsDataURL(file);
        this.closeAddPanel();
        return;
      }
      if (addType === "mcp") {
        const name = (body.querySelector("[data-add=\"mcp-name\"]") as HTMLInputElement)?.value?.trim() || "";
        if (!name) { toastErr(t("settings.mcpNameRequired")); return; }
        const server: Record<string, unknown> = { type: transport };
        if (transport === "http") {
          const url = (body.querySelector("[data-add=\"mcp-url\"]") as HTMLInputElement)?.value?.trim() || "";
          if (!url) { toastErr(t("settings.mcpUrlRequired")); return; }
          server.url = url;
          server.timeout = 60;
        } else {
          const command = (body.querySelector("[data-add=\"mcp-command\"]") as HTMLInputElement)?.value?.trim() || "";
          if (!command) { toastErr(t("settings.mcpCommandRequired")); return; }
          server.command = command;
          const argsRaw = (body.querySelector("[data-add=\"mcp-args\"]") as HTMLInputElement)?.value?.trim() || "";
          server.args = argsRaw ? argsRaw.split(/\s+/) : [];
        }
        // A row without a key is dropped (unnamed variables cannot be
        // addressed); an empty VALUE is kept — an unset variable is meaningful.
        const env: Record<string, string> = {};
        body.querySelectorAll<HTMLElement>("[data-add=\"mcp-env-list\"] .mcp-env-row").forEach((row) => {
          const k = (row.querySelector(".mcp-env-key") as HTMLInputElement)?.value?.trim();
          const v = (row.querySelector(".mcp-env-value") as HTMLInputElement)?.value || "";
          if (k) env[k] = v;
        });
        if (Object.keys(env).length > 0) server.env = env;
        send({ type: "plugin_install_mcp", name, server });
        showToast(t("market.brand"), t("market.install"));
        this.closeAddPanel();
        return;
      }
      // agent: the SUB-A form verbatim (same fields, same placeholders, same
      // validation copy as the settings editor) — but gated: the confirmed
      // config is packaged via plugin_install_agent and never touches the
      // settings sub-agents list.
      const name = (body.querySelector("[data-add=\"agent-name\"]") as HTMLInputElement)?.value?.trim() || "";
      const description = (body.querySelector("[data-add=\"agent-desc\"]") as HTMLInputElement)?.value?.trim() || "";
      const prompt = (body.querySelector("[data-add=\"agent-prompt\"]") as HTMLTextAreaElement)?.value || "";
      if (!name) { toastErr(t("settings.subAgentNameRequired")); return; }
      if (!prompt.trim()) { toastErr(t("settings.subAgentPromptRequired")); return; }
      send({
        type: "plugin_install_agent",
        agent: {
          name, description, system_prompt: prompt.trim(),
          model_index: agentModelIndex, permission_mode: agentPerm,
        },
      });
      showToast(t("market.brand"), t("market.install"));
      this.closeAddPanel();
    };

    // The shared shell owns the arrow and the cancel wiring (per the unified
    // contract: leaving with unsaved edits asks before discarding); only the
    // confirm button is delegated here.  The two dropdowns drive the body;
    // the MCP transport switch flips its stdio/http field groups.
    editor.addEventListener("click", (e) => {
      if ((e.target as HTMLElement).closest("[data-add-ok]")) submit();
    });
    bindDropdownImpl("market-add-type-dd", (val) => {
      addType = (val === "mcp" || val === "skill" || val === "tool" || val === "core") ? val : "agent";
      // A package-only type collapses the method dropdown to the zip choice
      // (rebuilt, since the option set itself changes).
      rebuildMethodDd();
      refreshBody();
    });

    // MCP transport switch + env rows.
    bindDropdownImpl("market-add-mcp-transport", (val) => {
      transport = (val === "http" ? "http" : "stdio");
      const stdioEl = body.querySelector("[data-add=\"mcp-stdio\"]") as HTMLElement | null;
      const httpEl = body.querySelector("[data-add=\"mcp-http\"]") as HTMLElement | null;
      if (stdioEl) stdioEl.style.display = transport === "http" ? "none" : "";
      if (httpEl) httpEl.style.display = transport === "http" ? "" : "none";
    });
    const envList = body.querySelector("[data-add=\"mcp-env-list\"]") as HTMLElement;
    body.querySelector("[data-add=\"mcp-add-env\"]")?.addEventListener("click", () => {
      const row = document.createElement("div");
      row.innerHTML = envRowHtml();
      const el = row.firstElementChild as HTMLElement;
      envList.appendChild(el);
      el.querySelector<HTMLInputElement>(".mcp-env-key")?.focus();
      safeCreateIcons(el);
    });
    envList.addEventListener("click", (e) => {
      const btn = (e.target as HTMLElement).closest(".mcp-env-remove");
      if (btn) (btn.closest(".mcp-env-row") as HTMLElement | null)?.remove();
    });

    // Archive picker: click to browse, drag & drop to drop.
    const dropzone = body.querySelector(".market-add-dropzone") as HTMLElement;
    const fileInput = body.querySelector(".market-add-file-input") as HTMLInputElement;
    const dropFile = body.querySelector(".market-add-drop-file") as HTMLElement;
    dropzone.addEventListener("click", () => fileInput.click());
    fileInput.addEventListener("change", () => {
      const picked = fileInput.files?.[0] || null;
      file = picked;
      dropFile.textContent = picked?.name || "";
    });
    dropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      const dropped = e.dataTransfer?.files?.[0] || null;
      if (dropped) {
        file = dropped;
        dropFile.textContent = dropped.name;
      }
    });

    // ── Agent extras: execution model + permission mode ──
    // The model picker and the permission picker both bind through their
    // shared components, so this panel matches every other model/permission
    // surface (same rows, same icons, same guarded "bypass" switch).
    bindDropdownImpl("market-add-agent-model-dd", (val) => {
      const idx = parseInt(val);
      if (!Number.isNaN(idx)) agentModelIndex = idx;
    });
    bindPermissionPicker(body, "market-add-agent-perm", agentPerm, {
      onChange: (value) => { agentPerm = permissionModeGroup(value); },
    });
  }

  /** Dismiss the add editor with the unified exit animation. */
  private closeAddPanel(): void {
    const editor = this.addEditor;
    if (!editor) return;
    this.addEditor = null;
    // Release the scope ownership first so the view-switch closer can never
    // run against a panel that is already animating out.
    unregisterSurface(editor);
    removeAnimated(editor, undefined, "closing");
  }

  // ── Shell & events ────────────────────────────────────────────────

  private buildShell(): void {
    this.built = true;
    this.el.innerHTML = `
      <div class="market">
        <div class="market-page-bar hidden">
          <div class="market-crumb-slot"></div>
          <div class="market-page-tools"></div>
        </div>
        <div class="market-topbar">
          <div class="automation-tabs market-cats"></div>
          <div class="market-top-actions">
            <div class="market-search">
              ${lucideIcon("search")}
              <input class="market-search-input" type="text" placeholder="${t("market.searchPlaceholder")}" />
            </div>
            ${this.embedded ? "" : `
            <button type="button" class="market-top-btn" data-action="open-installed">${t("market.catInstalled")}</button>
            <button type="button" class="market-top-btn market-top-btn-primary" data-action="add-plugin">${t("market.addPlugin")}</button>`}
          </div>
        </div>
        <div class="market-body"></div>
      </div>
    `;
    this.body = this.el.querySelector(".market-body");
    this.cats = this.el.querySelector(".market-cats");
    this.tabbar = this.el.querySelector(".market-topbar");
    this.crumbBar = this.el.querySelector(".market-crumb-slot");
    this.pageTools = this.el.querySelector(".market-page-tools");
    this.refreshIcons(this.el);
  }

  private bindEvents(): void {
    this.bound = true;
    window.addEventListener("encre-plugin-states", (ev) => {
      this.applyStates((ev as CustomEvent<PluginStateEntry[]>).detail);
      if (this.isOpen) this.renderBody();
    });
    window.addEventListener("encre-market-catalog", (ev) => {
      this.applyCatalog((ev as CustomEvent<{
        source: string;
        index_version: string;
        generated_at: string;
        plugins: MarketCatalogEntry[];
      }>).detail);
      if (this.isOpen) this.renderBody();
    });
    // One skill's own text, answering the request the page made for it.  The
    // card was drawn without it, so redraw once per newly learned skill.
    window.addEventListener("encre-skill-detail", (ev) => {
      const d = (ev as CustomEvent<{
        name: string;
        description?: string;
        body?: string;
        files?: string[];
        error?: string;
      }>).detail;
      if (!d?.name) return;
      this.skillDetailPending.delete(d.name);
      if (this.skillDetails.has(d.name)) return;
      this.skillDetails.set(d.name, {
        description: d.description || "",
        body: d.error ? "" : (d.body || ""),
        files: d.error ? [] : (d.files || []),
      });
      if (this.isOpen && this.detailName) this.renderBody();
    });
    // One file inside a skill package, answering the reader's walk.  The reply
    // lands on the card that asked for it, wherever in the trail it is.
    window.addEventListener("encre-skill-file", (ev) => {
      const d = (ev as CustomEvent<{
        name: string;
        path: string;
        content?: string;
        error?: string;
      }>).detail;
      if (!d?.name || !d.path) return;
      const key = `${d.name}::${d.path}`;
      this.skillFilePending.delete(key);
      if (d.error) this.skillFileErrors.add(key);
      else this.skillFiles.set(key, d.content || "");
      if (this.skillReader) this.renderSkillReader();
    });
    // One package README, answering the detail page's About tab.  The tab was
    // drawn without it, so redraw once per newly learned README.
    window.addEventListener("encre-plugin-readme", (ev) => {
      const d = (ev as CustomEvent<{ name: string; body?: string; error?: string }>).detail;
      if (!d?.name) return;
      this.readmePending.delete(d.name);
      this.readmes.set(d.name, d.error ? "" : (d.body || ""));
      if (this.isOpen && this.detailName === d.name) this.renderBody();
    });
    window.addEventListener("encre-plugin-lifecycle-ok", (ev) => {
      const d = (ev as CustomEvent<{ type: string; name: string }>).detail;
      if (d.name) {
        this.endOp(d.name);
        // A fresh market install usually needs credentials (API key etc.):
        // surface the same connector-auth card the gateway uses, saving into
        // the unified plugin-config store (`plugin_config/<plugin>/settings`).
        if (d.type === "market_installed") {
          const entry = (this.states ?? []).find((s) => s.name === d.name);
          const displayName = entry?.display_name || d.name;
          openConnectorAuth({
            connectorName: displayName,
            connectorIconHtml: pluginIconHtml(entry?.icon || "", d.name, { emojiClass: "market-emoji" }),
            // Same app tile as the adapter/MCP cards (one shared grammar).
            appIconHtml: `<img src="assets/Encre.svg" alt="" width="34" height="34" draggable="false" style="user-select:none" />`,
            permissions: [],
            startAtConfig: true,
            config: {
              html: `<div class="model-form-row">
                  <label class="model-form-label">${t("settings.apiKey")}</label>
                  <input type="password" class="model-form-input" data-connector-key="api_key"
                    placeholder="${t("settings.enterApiKey")}" autocomplete="off" required />
                </div>`,
              showSave: true,
              saveLabel: t("connector.save"),
              onSave: (values) => {
                void send({ type: "plugin_config_set", key: `plugin_config/${d.name}/settings`, value: values });
              },
            },
          });
        }
        return;
      }
      if (this.isOpen) this.renderBody();
    });
    window.addEventListener("encre-plugin-lifecycle-error", (ev) => {
      const d = (ev as CustomEvent<{ type: string; name?: string; message: string }>).detail;
      if (this.isOpen) showToast(t("market.brand"), d.message || t("market.opFailed"));
      if (d.name) this.endOp(d.name);
      else if (this.isOpen) this.renderBody();
    });
  }

  /** Mark an operation in flight and remember when its bar started running. */
  private beginOp(name: string, op: PendingOp): void {
    const started = Date.now();
    this.pending.set(name, op);
    this.pendingSince.set(name, started);
    this.repaintOwed = false;
    // A lost lifecycle reply would otherwise hold the repaint forever.
    setTimeout(() => {
      if (this.pendingSince.get(name) === started) this.endOp(name);
    }, PROGRESS_WATCHDOG_MS);
    // This is the frame the bar starts on, so it is never held back — but it
    // still paints through the scheduler's immediate mode (one path, one
    // boundary).
    runScheduledRenderNow("market", () => {
      if (this.isOpen) this.paintBody();
    }, 50);
  }

  /** Clear an operation once its bar has completed one sweep.  The lifecycle
   *  reply can land before the animation has run, and a half-shown bar reads
   *  as a glitch rather than as work that happened. */
  private endOp(name: string): void {
    const started = this.pendingSince.get(name);
    const remain = started === undefined ? 0 : PROGRESS_HOLD_MS - (Date.now() - started);
    if (remain <= 0) {
      this.finishOp(name);
      return;
    }
    setTimeout(() => this.finishOp(name), remain);
  }

  /** Drop the in-flight mark and repaint whatever the snapshot now says. */
  private finishOp(name: string): void {
    this.pending.delete(name);
    this.pendingSince.delete(name);
    if (this.isOpen) this.renderBody();
  }

  /** Take in one local-registry snapshot.  `null` means "nothing arrived". */
  private applyStates(states: PluginStateEntry[] | null): void {
    if (!states || states === this.states) return;
    this.states = states;
    this.itemsCache = null;
    this.statesArrived = true;
  }

  /** Take in one central-index frame. */
  private applyCatalog(d: {
    source?: string;
    index_version?: string;
    generated_at?: string;
    plugins?: MarketCatalogEntry[];
  } | null): void {
    if (!d) return;
    const plugins = d.plugins || [];
    if (plugins === this.central && (d.source || "none") === this.centralSource
      && (d.index_version || "") === this.indexVersion
      && (d.generated_at || "") === this.generatedAt) return;
    this.central = plugins;
    this.centralSource = d.source || "none";
    this.indexVersion = d.index_version || "";
    this.generatedAt = d.generated_at || "";
    this.itemsCache = null;
    this.catalogArrived = true;
  }

  /**
   * Adopt what the backend already delivered before this view existed.
   *
   * Both planes arrive as one-shot frames — the registry snapshot on connect
   * and after warmup, the index alongside them — while this view can only be
   * opened by a click, i.e. strictly after boot.  Reading the shared stores
   * here is what stops an open market from waiting forever on a push that
   * already happened, which is exactly how it got stuck on "loading".
   *
   * It also picks the honest landing tab: a curated index that has published
   * nothing yet is not a storefront, so the market opens on what this machine
   * actually has instead of an empty shelf.  Nothing is invented to fill it.
   */
  private hydrate(): void {
    this.applyStates(pluginStates());
    const index = marketIndex();
    this.applyCatalog(index
      ? {
        source: index.source,
        index_version: index.indexVersion,
        generated_at: index.generatedAt,
        plugins: index.plugins,
      }
      : null);
  }

  /**
   * The top bar's category strip — the Automation view's own tab control
   * (`.automation-tabs` / `.automation-tab`), the same one the settings
   * plugins panel uses, so both surfaces switch categories with one component.
   */
  private renderCats(): void {
    if (!this.cats) return;
    // No "all" shelf: the five contribution shelves ARE the store — the
    // plugins (all) grouping is folded into core, so the strip reads
    // skills / connectors / agents / tools / core.
    const defs = this.catDefs();
    this.cats.innerHTML = defs.map((d) => `
      <button type="button" class="automation-tab${d.key === this.category ? " active" : ""}"
        data-action="category" data-group="${d.key}">${d.label}</button>`).join("");
  }

  /**
   * The crumb band above a plugin page: plugins / <name>.
   *
   * Built by app's own crumb component (the one the data center pages and
   * the session bar use), so the trail, its separator and its truncation look
   * identical everywhere.  Its root is the single way back out of a plugin.
   *
   * At the row's far end sit the plugin's own links, then — on the store
   * front only — the settings button that opens the plugin settings editor
   * directly (no dropdown in between).  Both are the row's own icon-button
   * dialect; the settings-embedded shelf leaves the row empty, its plugin
   * page carries the enable/disable switch in the header's action column
   * instead.
   */
  private showCrumb(a: MarketItem): void {
    if (!this.crumbBar) return;
    this.crumbBar.closest(".market-page-bar")?.classList.remove("hidden");
    renderCrumbs(this.crumbBar, [
      { label: t("market.crumbRoot"), onActivate: () => this.closeDetail() },
      // Same user-facing rule as the card and detail title: show the
      // display name, falling back to the package name when blank.
      { label: this.displayNameOf(a) },
    ]);
    if (this.pageTools && !this.embedded) {
      const links = this.linksOf(a).map(([icon, href]) => `
        <a class="btn-icon" href="${esc(href)}" target="_blank" rel="noopener noreferrer" title="${esc(href)}">
          ${lucideIcon(icon)}
        </a>`).join("");
      // On the store front the row ends in a single settings button that
      // hands over to settings' plugin panel (the installed plugin's settings
      // page lives there) — no popup editor in between, and no button on the
      // settings-embedded shelf, whose plugin page IS the settings page.
      this.pageTools.innerHTML = `${links}${a.local && a.local.tier !== "mandatory" ? `
        <button type="button" class="btn-icon" data-action="plugin-settings" data-name="${esc(a.name)}" data-tooltip="${esc(t("market.pluginSettings"))}" aria-label="${esc(t("market.pluginSettings"))}">
          ${lucideIcon("settings")}
        </button>` : ""}`;
      this.refreshIcons(this.pageTools);
    }
  }

  /** The support channel the plugin declares, as one [glyph, href] row: the
   *  homepage only — repository / docs / e-mail repeated the same jump with
   *  different doors, so they stay in the manifest, not on the toolbar. */
  private linksOf(a: MarketItem): Array<[string, string]> {
    return a.homepage ? [["globe", a.homepage]] : [];
  }

  // ── Hand-off to settings' plugin panel ─────────────────────────────

  /**
   * Open a plugin's page by package name — the entry the store front's
   * settings button lands on: settings' plugin panel is asked to open (the
   * shared `__encreOpenSettings` hook) and then this method brings the
   * plugin's settings page up inside it.
   */
  openPlugin(name: string): void {
    if (!name || !this.find(name)) return;
    this.detailName = name;
    this.renderBody();
  }

  /** Persist the enabled flag and repaint; the snapshot reply does the rest.
   *  Turning a plugin off takes its skills and tools out of the running loop,
   *  so it asks first; turning one back on needs no asking. */
  private async setPluginEnabled(name: string, enabled: boolean): Promise<void> {
    if (this.pending.has(name)) return;
    if (!enabled && !(await this.ask(t("market.actionDisable"), t("market.disableConfirm", { name })))) return;
    this.beginOp(name, enabled ? "enable" : "disable");
    send({ type: enabled ? "plugin_enable" : "plugin_disable", name });
  }

  /** Remove the plugin package; the lifecycle reply repaints the page. */
  private async uninstall(name: string): Promise<void> {
    if (this.pending.has(name)) return;
    if (!(await this.ask(t("market.uninstall"), t("market.uninstallConfirm", { name })))) return;
    this.beginOp(name, "uninstall");
    send({ type: "plugin_uninstall", name });
  }

  /** The app's own yes/no card, in the same container every other destructive
   *  action uses.  Resolves false when the user backs out. */
  private ask(title: string, body: string): Promise<boolean> {
    return Dialog.confirm(title, body, {
      scope: "app",
    });
  }

  /** Leave the plugin page and show the list again. */
  private closeDetail(): void {
    if (!this.detailName) return;
    this.detailName = null;
    this.closeSkillReader();
    this.renderBody();
  }

  // ── Data helpers ──────────────────────────────────────────────────

  /** The merged store: local registry entries ∪ central index entries.
   *  Core (mandatory tier) rides along — it is browsable under its own
   *  section but offers no lifecycle controls.  Yanked index rows stay
   *  visible only where something is already installed.  Tab semantics
   *  (see `filteredBase()`): Discover browses the central index exclusively,
   *  Installed browses what is installed locally. */
  /** Merged view cache. `items()` is consulted several times per repaint
   *  (hero, chips, list); rebuilding the ~250-entry merge each time was pure
   *  work. Invalidated whenever either data plane is replaced. */
  private itemsCache: MarketItem[] | null = null;
  private itemsByName = new Map<string, MarketItem>();
  private searchTextByName = new Map<string, string>();
  private modeItemsCache: { source: MarketItem[]; mode: MarketMode; items: MarketItem[] } | null = null;

  private items(): MarketItem[] {
    if (this.itemsCache) return this.itemsCache;
    const byName = new Map<string, MarketItem>();
    // Hidden plugins (builtin plumbing such as the memory graph) stay fully
    // registered and active but never appear on any plugin surface.
    const hiddenNames = new Set(this.states.filter((p) => p.hidden).map((p) => p.name));
    for (const p of this.states) {
      if (hiddenNames.has(p.name)) continue;
      byName.set(p.name, {
        name: p.name,
        version: p.version || "",
        description: p.description || "",
        displayName: p.display_name || "",
        author: p.author || "",
        icon: p.icon || "",
        tags: p.tags || [],
        permissions: p.permissions || [],
        resources: p.resources || {},
        uiPermissions: p.ui_permissions || {},
        provides: p.provides || {},
        homepage: p.homepage || "",
        repository: p.repository || "",
        docs: p.docs || "",
        email: p.email || "",
        local: p,
        installed: !!p.installed,
        updatable: false,
      });
    }
    for (const c of this.central) {
      if (hiddenNames.has(c.name)) continue;
      const it = byName.get(c.name);
      if (!it) {
        if (c.yanked) continue;
        byName.set(c.name, {
          name: c.name,
          version: c.version || "",
          description: c.description || "",
          displayName: c.display_name || "",
          author: c.author || "",
          icon: c.icon || "",
          tags: c.tags || [],
          permissions: c.permissions || [],
          resources: {},
          uiPermissions: {},
          provides: c.provides || {},
          homepage: c.homepage || "",
          repository: c.repository || "",
          docs: c.docs || "",
          email: c.email || "",
          central: c,
          installed: false,
          updatable: false,
        });
        continue;
      }
      it.central = c;
      // The installed copy's own manifest is the truth for what is on
      // disk; the index only fills fields the local manifest left blank.
      const pick = (cur: string, next: string) => cur || next;
      it.description = pick(it.description, c.description || "");
      it.displayName = pick(it.displayName, c.display_name || "");
      it.author = pick(it.author, c.author || "");
      it.icon = pick(it.icon, c.icon || "");
      it.homepage = pick(it.homepage, c.homepage || "");
      it.repository = pick(it.repository, c.repository || "");
      it.docs = pick(it.docs, c.docs || "");
      it.email = pick(it.email, c.email || "");
      if (!it.tags.length) it.tags = c.tags || [];
      if (!it.permissions.length) it.permissions = c.permissions || [];
      if (!Object.keys(it.provides).length) it.provides = c.provides || {};
      it.updatable =
        it.installed && !c.yanked && vcmp(c.version || "", it.local?.version || "") > 0;
    }
    const items = [...byName.values()];
    this.itemsByName = byName;
    this.searchTextByName = new Map(items.map((item) => [item.name,
      `${item.name} ${item.displayName} ${item.description} ${item.author} ${item.tags.join(" ")}`
        .toLowerCase(),
    ]));
    this.itemsCache = items;
    this.modeItemsCache = null;
    return items;
  }

  private find(name: string): MarketItem | undefined {
    this.items();
    return this.itemsByName.get(name);
  }

  /** The category strip's shelves, in reading order.  MCP reuses the app's
   *  word for it (connectors) rather than inventing a second name for the
   *  same thing. */
  private catDefs(): { key: MarketGroup; label: string; icon: string }[] {
    return [
      { key: "skill", label: t("market.surfaceSkills"), icon: "sparkles" },
      { key: "mcp", label: t("market.surfaceMcp"), icon: "server" },
      { key: "agent", label: t("market.catAgent"), icon: "bot" },
      { key: "tool", label: t("market.surfaceTools"), icon: "wrench" },
      { key: "core", label: t("market.catCore"), icon: "package" },
    ];
  }

  /**
   * What this instance sells: the central index (remote store) or this
   * machine's installed packages (settings plugins panel).  One view, two
   * data planes — a locally installed entry that IS in the index keeps its
   * Installed badge on the remote side.
   */
  private filteredBase(): MarketItem[] {
    const q = this.query;
    const items = this.items();
    let base = this.modeItemsCache;
    if (!base || base.source !== items || base.mode !== this.mode) {
      const filtered = this.mode === "installed"
        ? items.filter((p) => p.installed)
        : items.filter((p) => !!p.central && !p.central.yanked);
      base = { source: items, mode: this.mode, items: filtered };
      this.modeItemsCache = base;
    }
    let apps = base.items;
    if (q) {
      apps = apps.filter((p) => (this.searchTextByName.get(p.name) || "").includes(q));
    }
    // Installed-first reads like a store ("your" apps surface), updatable
    // next so an available update is never buried, then alphabetical for
    // stable browsing.
    return [...apps].sort((a, b) =>
      (b.installed ? 1 : 0) - (a.installed ? 1 : 0)
      || (b.updatable ? 1 : 0) - (a.updatable ? 1 : 0)
      || a.name.localeCompare(b.name));
  }

  // ── Rendering ─────────────────────────────────────────────────────

  /** Ask for a repaint.  Held while a lifecycle operation is in flight: a
   *  snapshot landing mid-operation would rebuild the bar (restarting its
   *  fill) and paint the new state before the fill has run, so the repaint is
   *  remembered and done once, when the bar retires.  Held the same way while
   *  the skill reader is open, so closing it reveals the page left as it was. */
  private renderBody(): void {
    if (this.pending.size > 0 || this.skillReader) {
      this.repaintOwed = true;
      return;
    }
    this.repaintOwed = false;
    // Coalesced with every other surface: one market paint per frame even
    // when a snapshot and a lifecycle event land in the same tick.
    scheduleRender("market", () => {
      if (!this.isOpen) return;
      // A lifecycle operation may have started after this paint was queued;
      // hold it until the operation retires, exactly like a direct call would.
      if (this.pending.size > 0 || this.skillReader) {
        this.repaintOwed = true;
        return;
      }
      this.paintBody();
    }, 50);
  }

  /** Identifier of the view whose markup is currently painted. A repaint of
   *  the same view preserves its scroll; switching view starts at the top. */
  private paintedView = "";
  /** Markup currently in the body. Data-plane and lifecycle pushes arrive in
   *  bursts and most of them do not change a single card; re-injecting the
   *  same HTML would still rebuild every node, re-run Lucide over the whole
   *  grid and drop hover state. */
  private paintedHtml = "";

  /** Swap the body markup without losing the reader's place. */
  private paintBodyHtml(html: string, viewKey: string): void {
    if (!this.body) return;
    if (this.paintedView === viewKey && this.paintedHtml === html) return;
    const prevTop = this.body.scrollTop;
    const sameView = this.paintedView === viewKey;
    this.paintedView = viewKey;
    this.paintedHtml = html;
    this.body.innerHTML = html;
    this.body.scrollTop = sameView ? prevTop : 0;
    this.refreshIcons(this.body);
    // Any in-flight data mount (README fetch, first boot) hosts the project's
    // standard EALoader — the operation progress bar never stands in for
    // loading.
    const mount = this.body.querySelector("[data-loader-mount]") as HTMLElement | null;
    if (mount) {
      // Keep the market boot loader as compact as the inline detail loader;
      // the full-body mount only supplies the centering area.
      EALoader.mountCentered(mount, "96px");
    }
  }

  private paintBody(): void {
    if (!this.body) return;
    if (this.detailName) {
      const app = this.find(this.detailName);
      if (app) {
        if (this.tabbar) this.tabbar.classList.add("hidden");
        this.showCrumb(app);
        this.paintBodyHtml(
          guardHtml(
            "market-detail",
            this.detailName,
            // `PLUGIN_SLOTS.marketDetail` slot: a plugin may take over the detail page;
            // the first-party page stays the guarded fallback.
            () => renderPluginSlot(PLUGIN_SLOTS.marketDetail, {
              name: app.name,
              display: this.displayNameOf(app),
              version: (app.local ? app.local.version : app.central?.version) || app.version || "",
            }, () => this.renderDetail(app)),
            emptyCenter(emptyTitle(esc(this.displayNameOf(app)))),
          ),
          `detail:${this.detailName}`,
        );
        this.requestSkills(app.provides.skills || []);

        return;
      }
      this.detailName = null; // vanished from the snapshot — fall back
    }
    if (this.tabbar) this.tabbar.classList.remove("hidden");
    this.crumbBar?.closest(".market-page-bar")?.classList.add("hidden");
    if (this.pageTools) this.pageTools.innerHTML = "";
    // Each data plane gates its own first paint: the store waits for the
    // index, the installed view waits for the registry snapshot.  The
    // category strip is drawn anyway — which shelves exist never depends on
    // data that has not landed yet.
    this.renderCats();
    if (this.mode === "installed" ? !this.statesArrived : !this.catalogArrived) {
      // Genuinely still booting: this data plane has not spoken yet.  The
      // project's standard loader stands in — no op progress bar here.
      this.paintBodyHtml(
        `<div class="market-loader-mount" data-loader-mount></div>`,
        "loading",
      );
      return;
    }
    this.renderList();
  }

  /**
   * The store: a category rail on the left and the grid of the chosen
   * category on the right.  Picking a shelf replaces the grid instead of
   * scrolling past the other shelves — Tools is one click from Skills, never
   * a 185-row scroll away.  Counts come from this tab's own data plane, and
   * when the active shelf has nothing here (tab switch, search) the first
   * non-empty one takes over so the page never opens on an empty shelf.
   */
  private renderList(): void {
    if (!this.body) return;
    const base = this.filteredBase();
    let rows = base.filter((a) => groupOf(a) === this.category);
    if (this.tagFilter) rows = rows.filter((a) => (a.tags || []).includes(this.tagFilter));
    this.list = rows;
    // The store front: hero (homepage only — the settings plugins panel
    // embeds the same list without the banner), tag chips, then the grid.
    const hero = this.mode === "remote" ? this.renderHero() : "";
    const chips = this.renderChips(base);
    let grid = "";
    if (!rows.length) {
      // Two honest states only: a search that matched nothing, or a shelf
      // that is empty.  No explainer copy about where the data comes from —
      // the page never lectures the user about its own plumbing.
      grid = this.query || this.tagFilter
        ? emptyState("search-x", t("market.noResults"))
        : emptyState("layout-grid", this.mode === "installed" ? t("market.emptyInstalled") : t("market.emptyMarket"));
    } else {
      // One plugin's malformed metadata must not blank the store: a failed
      // card is replaced by a minimal card carrying only its own name.
      grid = `<div class="market-grid">${rows.map((a) => guardHtml(
        "market-card",
        a.name,
        // `PLUGIN_SLOTS.marketCard` slot: a plugin may take over one store row; the
        // first-party card stays the guarded fallback.
        () => renderPluginSlot(PLUGIN_SLOTS.marketCard, {
          name: a.name,
          display: this.displayNameOf(a),
          description: this.descriptionOf(a),
          installed: String(a.installed === true),
          updatable: String(a.updatable === true),
        }, () => this.renderCard(a)),
        `<div class="market-app"><div class="market-app-name">${esc(this.displayNameOf(a))}</div></div>`,
      )).join("")}</div>`;
    }
    // Category/tab/search changes are a new view (start at the top); a
    // repaint caused by a data-plane refresh keeps the scroll position.
    this.paintBodyHtml(
      `${hero}${chips}${grid}`,
      `list:${this.mode}:${this.category}:${this.tagFilter}:${this.query}`,
    );
  }

  /**
   * The store's own front page, re-cut for the active category: the headline
   * names the shelf in its own colour, and the art carries that shelf's own
   * icons — fixed bundled residents where a shelf has them, the shelf's own
   * entries where it does not — so each tab's banner belongs to that tab.
   */
  private renderHero(): string {
    const brand = HERO_BRAND[this.category];
    // Residents when the shelf has them; otherwise the shelf's own entries
    // (a connector shelf's banner shows connectors). Looked up by name in
    // the merged plane, so each glyph is a plugin's declared icon; a slot
    // whose icon cannot resolve pads with a plain glyph, never goes empty.
    const residents = HERO_RESIDENTS[this.category];
    const items = this.items();
    const names = residents ?? items
      .filter((it) => !!it.central && !it.central.yanked && groupOf(it) === this.category)
      .slice(0, 5).map((it) => it.name);
    const pads = ["bot", "globe", "image", "database", "mail"];
    const art = names.map((name, i) => {
      const icon = this.itemsByName.get(name)?.icon;
      const html = icon ? pluginIconHtml(icon, name, { emojiClass: "market-emoji" }) : "";
      return `<span class="market-hero-glyph" data-i="${i}">${html || `${lucideIcon(pads[i])}`}</span>`;
    }).join("");
    return `<div class="market-hero">
      <div class="market-hero-title">${t("market.discover")} <span class="market-hero-brand" style="color:${brand.color}">${brand.label}</span></div>
      <div class="market-hero-art" aria-hidden="true">${art}</div>
    </div>`;
  }

  /**
   * Tag chips: All plus the tags the catalogue actually repeats most (the
   * curated index declares them), so the filter row describes the shelf
   * rather than a taxonomy the store invented.
   */
  private renderChips(base: MarketItem[]): string {
    const freq = new Map<string, number>();
    for (const a of base) {
      for (const raw of a.tags || []) {
        const tag = String(raw || "").trim();
        if (tag.length < 2 || tag.length > 18) continue;
        if (GENERIC_TAGS.has(tag.toLowerCase())) continue;
        freq.set(tag, (freq.get(tag) || 0) + 1);
      }
    }
    const tags = [...freq.entries()]
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      .slice(0, 8)
      .map((e) => e[0]);
    if (!tags.length) return "";
    const chip = (label: string, value: string) => `
      <button type="button" class="market-chip${this.tagFilter === value ? " active" : ""}"
        data-action="tag" data-tag="${esc(value)}">${esc(label)}</button>`;
    return `<div class="market-chips">${chip(t("market.chipAll"), "")}${tags.map((tg) => chip(tg, tg)).join("")}</div>`;
  }

  /** One store row: the plugin's own tile, its name, one line of what it does.
   *  The row is a link into the detail page only — installing, updating and
   *  enabling live there, so a plugin never has two places to act on it. */
  /** Demo-mode display name for a plugin card/detail (stable per package). */
  private displayNameOf(a: MarketItem): string {
    return isDemoMode() ? demoItemName("Plugin", a.name) : (a.displayName || a.name);
  }

  /** Demo-mode masked description for a plugin card/detail. */
  private descriptionOf(a: MarketItem): string {
    return isDemoMode() ? demoDescText(a.name) : (a.description || "");
  }

  private renderCard(a: MarketItem): string {
    const off = a.local !== undefined && !a.local.enabled;
    return `
      <div class="market-app" data-action="detail" data-name="${esc(a.name)}">
        ${a.updatable ? `<span class="market-badge">${t("market.updatable")}</span>` : ""}
        <span class="market-tile market-tile-sm${off ? " market-tile-off" : ""}">${itemIconHtml(a)}${off ? this.offBadgeHtml() : ""}</span>
        <span class="market-app-text">
          <span class="market-app-name">${esc(this.displayNameOf(a))}</span>
          <span class="market-app-desc">${esc(this.descriptionOf(a))}</span>
        </span>
        ${this.renderCardAction(a)}
      </div>`;
  }

  /**
   * The one marker that says a plugin was switched off: a badge pinned to the
   * bottom-right corner of the plugin's own icon — the tile is only the plate
   * the icon sits on, so the state rides on the icon itself and the row keeps
   * no slot of its own for it.  The badge is a glyph, not a label; the tooltip
   * carries the word itself.
   */
  private offBadgeHtml(): string {
    const label = t("market.disabled");
    return `<span class="market-off-badge" data-tooltip="${esc(label)}" aria-label="${esc(label)}">
        ${lucideIcon("power-off")}
      </span>`;
  }

  /**
   * The card's trailing action, in the project's own `.btn` system (the one
   * standard button every settings page uses): an uninstalled plugin shows
   * Install (the real remote-install pipeline), an installed one shows Use
   * (a rendered button whose click is currently a no-op), an updatable one
   * shows Update.  The settings-embedded (Installed) shelf shows no row
   * action at all.  While an operation is in flight the control gives way
   * to the progress bar.
   */
  private renderCardAction(a: MarketItem): string {
    if (this.mode !== "remote") return "";
    if (this.pending.has(a.name)) return progressBar("completing");
    if (a.installed && !a.updatable) {
      return `<button type="button" class="btn" data-action="use" data-name="${esc(a.name)}">${t("market.use")}</button>`;
    }
    if (a.updatable) {
      // Same `market_install` frame: the backend sees the index pins a
      // newer version and pulls the pinned wheel instead of re-activating.
      return `<button type="button" class="btn" data-action="install" data-name="${esc(a.name)}">${t("market.updatable")}</button>`;
    }
    return `<button type="button" class="btn" data-action="install" data-name="${esc(a.name)}">${t("market.install")}</button>`;
  }

  /** The store-front (Discover) header's install / update control, in the
   *  project's `.btn` system.  A plugin that is already current gets no
   *  button at all — its installed state says everything. */
  private renderActionPill(a: MarketItem): string {
    if (a.updatable) {
      // Same `market_install` frame: the backend sees the index pins a
      // newer version and pulls the pinned wheel instead of re-activating.
      return `<button type="button" class="btn" data-action="install" data-name="${esc(a.name)}">${t("market.updatable")}</button>`;
    }
    return `<button type="button" class="btn" data-action="install" data-name="${esc(a.name)}">${t("market.install")}</button>`;
  }

  /**
   * The plugin's page: a breadcrumb that doubles as the single way back, a
   * header carrying its identity plus the one action column, then the
   * capabilities it declares — skills, tools, connectors — and its permission
   * list.  Every string on it is the plugin's declaration or a file it ships —
   * the store writes no copy of its own.
   */
  private renderDetail(a: MarketItem): string {
    const local = a.local;
    const version = (local ? local.version : a.central?.version) || a.version;
    const skills = a.provides.skills || [];
    const tools = a.provides.tools || [];
    const mcp = a.provides.mcp || [];
    // The declared `permissions` list is one field carrying two vocabularies:
    // registration surfaces (``tools:register``, ``loop:intercept``) and
    // resource grants (``filesystem:write``, ``network``).  Filing them by
    // MEANING — not by which manifest field they came from — is what makes
    // the page honest: a reader sees what may be touched, and separately what
    // the plugin may register into the app.
    const declared = a.permissions || [];
    const isResourceToken = (p: string) =>
      /^(filesystem|network|process|shell|clipboard|screen|memory|session|config|environment|system_info|llm_call)/.test(p.trim().toLowerCase());
    const surfaceTokens = declared.filter((p) => !isResourceToken(p));
    const resourceStrings = declared.filter(isResourceToken);
    const resourceKeys = [...new Set([...Object.keys(a.resources || {}), ...resourceStrings])];
    const otherProvides = Object.entries(a.provides)
      .filter(([surface, values]) => !["skills", "tools", "mcp"].includes(surface) && (values || []).length > 0)
      .flatMap(([surface, values]) => (values || []).map((v) => `${surface}: ${v}`));
    // The header column holds only what you can still do to the plugin:
    // Install / Update in the store, and on the settings-embedded shelf the
    // lifecycle pair — enable/disable plus uninstall, each asked through the
    // same Dialog.confirm gate (core/mandatory plugins carry no lifecycle,
    // so they get no buttons).  Every control rides the project's own `.btn`
    // system — the same standard button every settings page uses, not a
    // bespoke one.  While any operation is in flight the column shows the
    // progress bar.
    const lifecycle = local && local.tier !== "mandatory";
    const toggleBtn = this.mode === "installed" && lifecycle
      ? `<button type="button" class="btn" data-action="toggle" data-name="${esc(a.name)}">${local.enabled ? t("market.actionDisable") : t("market.actionEnable")}</button>`
      : "";
    const uninstallBtn = this.mode === "installed" && lifecycle
      ? `<button type="button" class="btn btn--danger" data-action="uninstall" data-name="${esc(a.name)}">${t("market.uninstall")}</button>`
      : "";
    const action = this.pending.has(a.name)
      ? progressBar("completing")
      : this.mode === "installed"
        ? `${toggleBtn}${uninstallBtn}`
        : (!a.installed || a.updatable ? this.renderActionPill(a) : "");
    // Two lines and nothing else: the name with its version, then who made it
    // and one line of what it does, the two held apart by the line's own gap.
    // The author's e-mail is the tooltip on the name, not a second word.
    const summary = a.description ? `<span class="market-summary">${esc(a.description)}</span>` : "";
    if (!this.embedded) this.ensureReadme(a.name);
    // The About sheet: the package's own README, or an honest quiet note when
    // the package ships none.
    const aboutBody = this.readmes.has(a.name)
      ? (this.readmes.get(a.name) || "").trim() && !isDemoMode()
        ? `<div class="msg-text md-reader-content">${renderMarkdown(this.readmes.get(a.name) || "")}</div>`
        : `<div class="market-file-quiet">${esc(t("market.readmeMissing"))}</div>`
      : `<div class="market-loader-mount" data-loader-mount></div>`;
    // Skill sheets introduce themselves: installed skills carry the local
    // registry's description, catalogue-only ones fall back to the front
    // matter the index pinned at publish time.
    const centralSkillDesc = new Map(
      (a.central?.skill_details || []).map((d) => [d.name, d.description || ""]),
    );
    const detailsSections = `
        ${skills.length ? `
          <div class="market-sec-title">${t("market.surfaceSkills")}<span class="market-sec-count">${skills.length}</span></div>
          ${skills.map((s) => this.skillOffer(s, centralSkillDesc.get(s) || "")).join("")}
          ${this.skillFileOffers(skills)}` : ""}
        ${tools.length && !isToolOnlyPackage(a) ? `
          <div class="market-sec-title">${t("market.surfaceTools")}<span class="market-sec-count">${tools.length}</span></div>
          ${tools.map((s) => this.toolOffer(a.name, s)).join("")}` : ""}
        ${mcp.length ? `
          <div class="market-sec-title">${t("market.surfaceMcp")}<span class="market-sec-count">${mcp.length}</span></div>
          ${mcp.map((s) => this.mcpOffer(s)).join("")}` : ""}
        ${otherProvides.length ? `
          <div class="market-sec-title">${t("market.capabilities")}<span class="market-sec-count">${otherProvides.length}</span></div>
          <div class="market-cap-grid">${otherProvides.map((p) => `<span class="market-cap">${esc(p)}</span>`).join("")}</div>` : ""}
        ${surfaceTokens.length ? `
          <div class="market-sec-title">${t("market.detailPermissions")}<span class="market-sec-count">${surfaceTokens.length}</span></div>
          ${surfaceTokens.map((p) => this.permRow(p)).join("")}` : ""}
        ${resourceKeys.length ? `
          <div class="market-sec-title">${t("market.detailResourcePerms")}<span class="market-sec-count">${resourceKeys.length}</span></div>
          ${resourceKeys.map((k) => (k in (a.resources || {})
            ? this.grantRows({ [k]: (a.resources || {})[k] })
            : this.permRow(k))).join("")}` : ""}
        ${Object.keys(a.uiPermissions).length ? `
          <div class="market-sec-title">${t("market.detailUiPerms")}<span class="market-sec-count">${Object.keys(a.uiPermissions).length}</span></div>
          ${this.grantRows(a.uiPermissions)}` : ""}`;
    const head = `
      <div class="market-detail-head">
        <span class="market-tile${local && !local.enabled ? " market-tile-off" : ""}">${itemIconHtml(a)}${local && !local.enabled ? this.offBadgeHtml() : ""}</span>
        <div class="market-detail-heading">
          <div class="market-detail-name">${esc(this.displayNameOf(a))}<span class="market-version">${esc(version)}</span></div>
          <div class="market-detail-author">${this.authorHtml(a.author)}${isDemoMode() ? esc(demoDescText(a.name)) : summary}</div>
        </div>
        <div class="market-detail-actions">${action}</div>
      </div>`;
    // The settings-embedded plugin page is a REAL settings sheet: one toggle
    // per capability — this skill may run, this tool may be used, this
    // connector may connect, and each declared grant (registration surface,
    // engine resource, UI surface) may be exercised.  No README, no store
    // chrome — settings answer "what may this plugin do", not "what is it".
    if (this.embedded) {
      const grantRow = (kind: string, key: string) => {
        const meta = grantMeta(key);
        const labelKey = GRANT_LABELS[(key || "").trim().toLowerCase()];
        return this.settingRow(
          lucideIcon(meta.icon),
          labelKey ? t(labelKey) : key,
          a.name, kind, key,
        );
      };
      const body = `
        ${skills.length ? `
          <div class="market-sec-title">${t("market.surfaceSkills")}<span class="market-sec-count">${skills.length}</span></div>
          ${skills.map((s) => this.settingRow(lucideIcon("wand-2"), s, a.name, "skill", s)).join("")}` : ""}
        ${tools.length ? `
          <div class="market-sec-title">${t("market.surfaceTools")}<span class="market-sec-count">${tools.length}</span></div>
          ${tools.map((s) => this.settingRow(toolIconHtml(s), s, a.name, "tool", s)).join("")}` : ""}
        ${mcp.length ? `
          <div class="market-sec-title">${t("market.surfaceMcp")}<span class="market-sec-count">${mcp.length}</span></div>
          ${mcp.map((s) => this.settingRow(lucideIcon("plug"), s, a.name, "mcp", s)).join("")}` : ""}
        ${surfaceTokens.length ? `
          <div class="market-sec-title">${t("market.detailPermissions")}<span class="market-sec-count">${surfaceTokens.length}</span></div>
          ${surfaceTokens.map((p) => {
            const meta = permMeta(p);
            return this.settingRow(lucideIcon(meta.icon), t(meta.labelKey), a.name, "surface", p);
          }).join("")}` : ""}
        ${resourceKeys.length ? `
          <div class="market-sec-title">${t("market.detailResourcePerms")}<span class="market-sec-count">${resourceKeys.length}</span></div>
          ${resourceKeys.map((k) => grantRow("resource", k)).join("")}` : ""}
        ${Object.keys(a.uiPermissions).length ? `
          <div class="market-sec-title">${t("market.detailUiPerms")}<span class="market-sec-count">${Object.keys(a.uiPermissions).length}</span></div>
          ${Object.keys(a.uiPermissions).map((k) => grantRow("ui", k)).join("")}` : ""}`;
      return `
      <div class="market-detail">
      ${head}
      <div class="market-detail-body">${body}</div>
      </div>`;
    }
    // Two tabs under the header, the same tab strip the market's category row
    // uses: About carries the package's own README, Details the contribution
    // catalogue below.
    const tabBtn = (id: "about" | "details", label: string) => `
      <button type="button" class="automation-tab${this.detailTab === id ? " active" : ""}" data-action="detail-tab" data-tab="${id}">${esc(label)}</button>`;
    return `
      <div class="market-detail">
      ${head}
      <div class="automation-tabs market-detail-tabs">${tabBtn("about", t("market.tabAbout"))}${tabBtn("details", t("market.tabDetails"))}</div>
      <div class="market-detail-body">
        ${this.detailTab === "about" ? aboutBody : detailsSections}
        ${this.detailTab === "details" ? this.versionsSection(a) : ""}
      </div>
      </div>`;
  }

  /** Ask for the open plugin's package README once — the About tab's sheet. */
  private ensureReadme(name: string): void {
    if (this.readmes.has(name) || this.readmePending.has(name) || !name) return;
    this.readmePending.add(name);
    send({ type: "get_plugin_readme", name });
  }

  /**
   * The index's version history, one row per published release: version,
   * publish date, and the install action for any version that is not the
   * one on disk — installing a past release rides the exact same
   * digest-verified path as the newest one.
   */
  private versionsSection(a: MarketItem): string {
    const releases = a.central?.releases || [];
    if (!releases.length) return "";
    return `
          <div class="market-sec-title">${t("market.versionHistory")}<span class="market-sec-count">${releases.length}</span></div>
          ${releases.slice(0, 20).map((rel) => this.releaseRow(a, rel)).join("")}`;
  }

  private releaseRow(a: MarketItem, rel: { version: string; published_at?: string }): string {
    const date = (rel.published_at || "").slice(0, 10);
    const current = (a.local?.version || "") === rel.version;
    const side = current
      ? `<span class="market-rel-current">${esc(t("market.versionCurrent"))}</span>`
      : this.pending.has(a.name)
        ? ""
        : `<button type="button" class="btn" data-action="install-version" data-name="${esc(a.name)}" data-version="${esc(rel.version)}">${esc(t("market.install"))}</button>`;
    return `
          ${settingsCard(" market-offer-row")}
            <span class="market-offer-icon">${lucideIcon("package")}</span>
            <span class="market-offer-text">
              <span class="market-offer-title">${esc(rel.version)}</span>
              ${date ? `<span class="market-offer-desc">${esc(date)}</span>` : ""}
            </span>
            ${side}
          </div>`;
  }

  /**
   * One grant, stated in ONE line: the capability's glyph (the risk tier
   * colours it) and the plain-language label — nothing else.  The raw
   * engine id rides the row's tooltip for the auditor.  Display only: a
   * plugin's permissions are read from the manifest here, never edited from
   * this page.
   */
  private permRow(id: string): string {
    const meta = permMeta(id);
    const riskKey = meta.risk === "low"
      ? "market.riskLow"
      : meta.risk === "high" ? "market.riskHigh" : "market.riskMid";
    return this.grantCard(meta.icon, t(meta.labelKey), meta.risk, `${id.trim()} · ${t(riskKey)}`);
  }

  /** The engine's grant layers, one line per key: the translated label on
   *  the face, the raw engine id in the tooltip.  A key missing from the
   *  label map (an unmapped grant) falls back to the raw id. */
  private grantRows(grants: Record<string, unknown>): string {
    return Object.keys(grants).map((key) => {
      const meta = grantMeta(key);
      const riskKey = meta.risk === "low"
        ? "market.riskLow"
        : meta.risk === "high" ? "market.riskHigh" : "market.riskMid";
      const labelKey = GRANT_LABELS[(key || "").trim().toLowerCase()];
      return this.grantCard(meta.icon, labelKey ? t(labelKey) : esc(key), meta.risk, `${key} · ${t(riskKey)}`);
    }).join("");
  }

  /** One permission, drawn as the SAME row a skill / tool / connector uses:
   *  glyph, one plain line, risk tier colouring the glyph. */
  private grantCard(icon: string, title: string, risk: string, tooltip: string): string {
    return `
      ${settingsCard(` data-tooltip="${esc(tooltip)}"`, " market-offer-row market-grant-row")}
        <span class="market-offer-icon market-grant-icon-${risk}">${lucideIcon(icon)}</span>
        <span class="market-offer-text">
          <span class="market-offer-title">${title}</span>
        </span>
      </div>`;
  }

  // ── Per-plugin option switches (settings page) ─────────────────────

  /** Optimistic switch state per plugin capability, keyed
   *  ``plugin\0kind\0key``; absent = allowed (the manifest default).  Each
   *  flip is mirrored to the backend through the ``plugin_configure`` frame
   *  — the backend owns enforcement, the map only keeps the UI honest
   *  between flips. */
  private configureState = new Map<string, boolean>();

  private optionKey(plugin: string, kind: string, key: string): string {
    return `${plugin}\u0000${kind}\u0000${key}`;
  }

  private optionEnabled(plugin: string, kind: string, key: string): boolean {
    return this.configureState.get(this.optionKey(plugin, kind, key)) ?? true;
  }

  private setPluginOption(plugin: string, kind: string, key: string, enabled: boolean): void {
    const k = this.optionKey(plugin, kind, key);
    if (this.configureState.get(k) === enabled) return;
    this.configureState.set(k, enabled);
    send({ type: "plugin_configure", name: plugin, kind, key, enabled });
    this.renderBody();
  }

  /** One toggle row of the settings page: the capability's glyph and name on
   *  the left, the project's standard switch on the right. */
  private settingRow(iconHtml: string, title: string, plugin: string, kind: string, key: string): string {
    const on = this.optionEnabled(plugin, kind, key);
    return `
      ${settingsCard("", " market-offer-row")}
        <span class="market-offer-icon">${iconHtml}</span>
        <span class="market-offer-text">
          <span class="market-offer-title">${esc(title)}</span>
        </span>
        <label class="toggle-switch toggle-sm" data-action="configure" data-name="${esc(plugin)}" data-kind="${esc(kind)}" data-key="${esc(key)}">
          <input type="checkbox" ${on ? "checked" : ""} /><span class="toggle-slider"></span>
        </label>
      </div>`;
  }

  /** The declared author, split into the name shown and the e-mail tooltip. */
  private authorHtml(author: string): string {
    const raw = (author || "").trim();
    if (!raw) return "";
    const m = raw.match(/^(.*?)\s*<([^<>@]+@[^<>]+)>$/);
    const name = (m ? m[1] : raw).trim();
    const email = m ? m[2].trim() : "";
    const tip = email ? ` data-tooltip="${esc(email)}"` : "";
    return `<span class="market-author"${tip}>@${esc(name || email)}</span>`;
  }

  /**
   * One skill the plugin provides: a card with its name and description, and
   * the launcher's corner ↗ that opens the skill's own SKILL.md in the reader
   * card.
   *
   * The text is the skill registry's — the same ``SkillInfo`` the settings
   * skills page and the chat command palette read — so the market never
   * paraphrases a plugin's skill.  A declared skill whose body the registry has
   * not answered (a disabled plugin, for instance) gets no arrow: there is
   * nothing there to read, so the card claims no way in.
   */
  private skillOffer(name: string, centralDesc = ""): string {
    const known = this.skillDetails.get(name);
    const desc = known?.description || centralDesc;
    return `
      ${settingsCard(` data-skill="${esc(name)}"`, " market-offer-row")}
        <span class="market-offer-icon">${lucideIcon("wand-2")}</span>
        <span class="market-offer-text">
          <span class="market-offer-title">${esc(name)}</span>
          ${desc ? `<span class="market-offer-desc">${esc(desc)}</span>` : ""}
        </span>
        ${known?.body ? `
        <button type="button" class="btn-icon" data-action="skill" data-skill="${esc(name)}" data-tooltip="${esc(t("market.viewSkill"))}">
          ${lucideIcon("arrow-up-right")}
        </button>` : ""}
      </div>`;
  }

  /** Ask for the skills of the page just rendered that we do not have yet. */
  private requestSkills(names: string[]): void {
    for (const name of names) {
      if (this.skillDetails.has(name) || this.skillDetailPending.has(name)) continue;
      this.skillDetailPending.add(name);
      send({ type: "get_skill_detail", name });
    }
  }

  /**
   * Every markdown sheet a skill package ships under its skills directory,
   * drawn as the EXACT same card the declared skills use — wand glyph, name,
   * corner ↗ into the reader — never as a markdown attachment.  Each file is
   * one card (keyed by path, so two files sharing a stem never swallow each
   * other), labelled by its skill-relative path minus the extension; the
   * top-level SKILL.md stays out because it IS the page the skill's own card
   * already opens.
   */
  private skillFileOffers(skillNames: string[]): string {
    const seen = new Set<string>();
    const rows: string[] = [];
    for (const skill of skillNames) {
      for (const file of this.skillDetails.get(skill)?.files || []) {
        if (!/\.(md|markdown)$/i.test(file)) continue;
        const base = file.split("/").pop() || "";
        if (!file.includes("/") && /^SKILL\.md$/i.test(base)) continue;
        if (seen.has(file)) continue;
        seen.add(file);
        const label = file.replace(/\.(md|markdown)$/i, "");
        rows.push(`
          ${settingsCard(` data-skill="${esc(skill)}" data-path="${esc(file)}"`, " market-offer-row")}
            <span class="market-offer-icon">${lucideIcon("wand-2")}</span>
            <span class="market-offer-text">
              <span class="market-offer-title">${esc(label)}</span>
            </span>
            <button type="button" class="btn-icon" data-action="skill-doc" data-skill="${esc(skill)}" data-path="${esc(file)}" data-tooltip="${esc(t("market.viewSkill"))}">
              ${lucideIcon("arrow-up-right")}
            </button>
          </div>`);
      }
    }
    return rows.join("");
  }

  /** One tool the plugin provides, drawn with the tool's own declared label
   *  and glyph — this app has no tool description to show, so none is invented. */
  private toolOffer(plugin: string, name: string): string {
    const meta = metaFor(name);
    const label = meta.label && meta.label !== name ? meta.label : "";
    return `
      ${settingsCard(" market-offer-row")}
        <span class="market-offer-icon">${toolIconHtml(name)}</span>
        <span class="market-offer-text">
          <span class="market-offer-title">${esc(name)}</span>
          ${label ? `<span class="market-offer-desc">${esc(label)}</span>` : ""}
        </span>
      </div>`;
  }

  /** One MCP server the plugin contributes: transport and endpoint, the way
   *  the MCP settings list describes it. */
  private mcpOffer(name: string): string {
    const srv = getState().mcpServers.find((s) => s.name === name);
    let detail = "";
    if (srv) {
      detail = srv.type === "http"
        ? `HTTP · ${srv.url || ""}`
        : `stdio · ${[srv.command || "", ...(srv.args || [])].join(" ").trim()}`;
    }
    return `
      ${settingsCard(" market-offer-row")}
        <span class="market-offer-icon">${lucideIcon("plug")}</span>
        <span class="market-offer-text">
          <span class="market-offer-title">${esc(name)}${srv?.disabled ? ` · ${t("market.disabled")}` : ""}</span>
          ${detail ? `<span class="market-offer-desc">${esc(detail)}</span>` : ""}
        </span>
      </div>`;
  }

  /**
   * Read a skill in the app's floating reader card — the same shell and rules
   * as the memory reader and the settings skill view: the card mounts on
   * `#main-content`, the document owns the whole body, and there is exactly ONE
   * exit, the header's back arrow (no footer row, so no second exit competing
   * with it).
   *
   * A skill is a tree, not a page: its `SKILL.md` cites `references/…`,
   * templates and scripts that live beside it.  The reader therefore lists the
   * package's own files under the entry document and follows both a list entry
   * and a link inside a document.  The back arrow walks up one level and closes
   * the card at the top of the trail.
   *
   * The page holds its repaints while this is open, so closing never reveals a
   * list that was rebuilt underneath the reader.
   */
  private openSkillReader(name: string, entry?: string): void {
    if (!this.skillDetails.get(name)?.body) return;
    // The trail's bottom is what the back arrow lands on: the entry sheet by
    // default, or the document the reader was opened on directly (a sub-skill
    // card) — one back press then returns to the plugin page.
    this.readerView = { skill: name, trail: [entry ?? ""] };
    this.mountSkillReader();
    this.renderBody();
  }

  /** Put the reader card on the page once; navigation only rewrites its body. */
  private mountSkillReader(): void {
    if (this.skillReader) return;
    const host = document.getElementById("main-content");
    if (!host) return;
    // Sub-page-like reading card: no footer, the arrow is mandatory, and the
    // SAME mark grammar/chrome the settings model-config editor uses (one
    // contract everywhere).  The card's own click delegation drives the file
    // trail through the [data-action=reader-back] delegation, so the shell
    // must not rewire the arrow.
    const handle = mountPanelEditor(host, {
      title: "",
      bodyHtml: "",
      wide: true,
      bodyStyle: "",
      chrome: { footer: "none", subPage: true },
      wireBack: false,
      onClose: () => this.closeSkillReader(),
    });
    const card = handle.editor;
    card.dataset.panel = "market-skill";
    // Unified markdown reader kit: no frame on the body, the content element
    // is the card's single scroll track.
    card.querySelector(".dialog-body")?.classList.add("md-reader");
    this.skillReader = card;
    card.addEventListener("click", (e) => this.onSkillReaderClick(e));
    this.renderSkillReader();
  }

  /** Draw the file the reader is on, asking the backend for it when it is not
   *  in the cache yet — the waiting state is the looping bar, not a fake fill. */
  private renderSkillReader(): void {
    const card = this.skillReader;
    const view = this.readerView;
    if (!card || !view) return;
    const path = view.trail[view.trail.length - 1];
    const title = card.querySelector(".panel-editor-title-text") as HTMLElement | null;
    if (title) title.textContent = path ? path : `Skill : ${view.skill}`;
    const body = card.querySelector(".dialog-body") as HTMLElement | null;
    if (!body) return;
    if (path) {
      const key = `${view.skill}::${path}`;
      const cached = this.skillFiles.get(key);
      if (cached !== undefined) {
        body.innerHTML = this.skillFileHtml(path, cached);
        this.refreshIcons(body);
      } else if (this.skillFileErrors.has(key)) {
        body.innerHTML = `<div class="market-file-quiet">${esc(t("market.skillFileUnreadable"))}</div>`;
      } else {
        body.innerHTML = progressBar("indeterminate");
        if (!this.skillFilePending.has(key)) {
          this.skillFilePending.add(key);
          send({ type: "get_skill_file", name: view.skill, path });
        }
      }
      this.refreshIcons(body);
      return;
    }
    // The reader is a PLAIN document: no attachment list under the entry
    // sheet.  The package's markdown documents surface on the plugin detail
    // page as offer cards instead (see :meth:`skillFileOffers`), and links
    // inside a document still walk the package's own tree via the trail.
    body.innerHTML = `
      <div class="msg-text md-reader-content">${renderMarkdown(isDemoMode() ? demoPreviewText("skill:" + view.skill) : (this.skillDetails.get(view.skill)?.body || ""))}</div>`;
    this.refreshIcons(body);
  }

  /** A package file as readable text: markdown for the sheets that are prose,
   *  a monospace block for everything else the skill ships — both inside the
   *  card's single scroll track. */
  private skillFileHtml(path: string, content: string): string {
    if (isDemoMode()) {
      // Demo mode: skill file bodies are third-party documents — mask them.
      return `<div class="msg-text md-reader-content"><pre class="market-file-code">${esc(demoPreviewText("skill-file:" + path))}</pre></div>`;
    }
    return /\.(md|markdown)$/i.test(path)
      ? `<div class="msg-text md-reader-content">${renderMarkdown(content)}</div>`
      : `<div class="msg-text md-reader-content"><pre class="market-file-code">${esc(content)}</pre></div>`;
  }

  /** One delegated listener for the whole card: list entries, links inside a
   *  document, and the back arrow that owns the trail. */
  private onSkillReaderClick(e: MouseEvent): void {
    const view = this.readerView;
    if (!view) return;
    const row = (e.target as HTMLElement).closest<HTMLElement>("[data-action='skill-file']");
    if (row) {
      this.enterSkillFile(row.dataset.path || "");
      return;
    }
    if ((e.target as HTMLElement).closest(".panel-editor-back")) {
      if (view.trail.length > 1) {
        view.trail.pop();
        this.renderSkillReader();
      } else {
        this.closeSkillReader();
      }
      return;
    }
    const md = (e.target as HTMLElement).closest(".md-reader-content");
    if (md) {
      handleMarkdownContentClick(md as HTMLElement, e, {
        onOpenFile: (href) => this.followSkillLink(view, href),
      });
    }
  }

  /** Follow a link inside a skill document to another file of the same skill.
   *  Links that point at nothing the package actually carries are dropped: the
   *  reader never pretends a document exists. */
  private followSkillLink(view: { skill: string; trail: string[] }, href: string): void {
    const here = view.trail[view.trail.length - 1];
    const dir = here.includes("/") ? here.slice(0, here.lastIndexOf("/")) : "";
    const target = resolveSkillPath(dir ? `${dir}/${href}` : href);
    const files = this.skillDetails.get(view.skill)?.files || [];
    if (files.includes(target)) this.enterSkillFile(target);
  }

  /** Walk one level deeper into the skill's files. */
  private enterSkillFile(path: string): void {
    if (!this.readerView || !path) return;
    this.readerView.trail.push(path);
    this.renderSkillReader();
  }

  /** Take the reader card away and release the held repaint. */
  private closeSkillReader(): void {
    if (!this.skillReader) return;
    this.skillReader.remove();
    this.skillReader = null;
    this.readerView = null;
    this.renderBody();
  }

  // ── Events (delegated once in the constructor) ────────────────────

  private onClick(e: MouseEvent): void {
    const target = (e.target as HTMLElement).closest("[data-action]") as HTMLElement | null;
    if (!target) return;
    const name = target.dataset.name || "";
    switch (target.dataset.action) {
      case "skill":
        this.openSkillReader(target.dataset.skill || "");
        break;
      case "skill-doc": {
        // A sub-skill sheet of a skill package, listed on the detail page with
        // the same card the declared skills use: the reader opens straight on
        // it (it IS the bottom of the trail), so ONE back press returns to
        // the plugin page — no intermediate entry-sheet hop.
        const skill = target.dataset.skill || "";
        const path = target.dataset.path || "";
        if (skill && path && this.skillDetails.get(skill)?.body) {
          this.openSkillReader(skill, path);
        }
        break;
      }
      case "plugin-settings": {
        // The settings page of an installed plugin lives in settings'
        // plugins panel: hand over there, then land on that plugin's
        // settings page.
        (window as any).__encreOpenSettings?.("plugins");
        (window as any).__encreOpenInstalledPlugin?.(name);
        break;
      }
      case "configure": {
        // One capability switch of the settings page.  The click has already
        // flipped the checkbox; read it and mirror the new state.
        const kind = target.dataset.kind || "";
        const key = target.dataset.key || "";
        const input = target.querySelector("input[type=checkbox]") as HTMLInputElement | null;
        if (name && kind && key && input) {
          this.setPluginOption(name, kind, key, input.checked);
        }
        break;
      }
      case "toggle": {
        const app = name ? this.find(name) : undefined;
        if (app?.local) this.setPluginEnabled(name, !app.local.enabled);
        break;
      }
      case "uninstall": {
        // Asked first (Dialog.confirm inside), so a stray click cannot tear
        // a plugin out of the registry without the user's confirmation.
        const app = name ? this.find(name) : undefined;
        if (app?.local) this.uninstall(name);
        break;
      }
      case "use":
        // The Use button is rendered on the card but its click is currently
        // a no-op: the launch flow is not implemented.
        break;

      case "category": {
        const key = (target.dataset.group || "") as MarketGroup;
        if (key && key !== this.category) {
          this.category = key;
          this.renderBody();
        }
        break;
      }
      case "detail-tab": {
        const tab = target.dataset.tab as "about" | "details" | undefined;
        if ((tab === "about" || tab === "details") && tab !== this.detailTab) {
          this.detailTab = tab;
          this.renderBody();
        }
        break;
      }
      case "tag": {
        const tag = target.dataset.tag || "";
        if (tag !== this.tagFilter) {
          this.tagFilter = tag;
          this.renderBody();
        }
        break;
      }
      // Installed management lives in settings (plugins panel): the market
      // only sells the remote catalogue, so its button hands over to that
      // panel instead of growing a second installed list with its own rules.
      case "open-installed": {
        (window as any).__encreOpenSettings?.("plugins");
        break;
      }
      case "add-plugin": {
        this.openAddPanel();
        break;
      }
      case "detail":
        this.detailName = name;
        this.detailTab = "about"; // each entry opens on the About sheet
        this.renderBody();
        break;
      case "install": {
        if (!name || this.pending.has(name)) return;
        this.beginOp(name, "install");
        send({ type: "market_install", name });
        break;
      }
      case "install-version": {
        const version = (target.dataset.version || "").trim();
        if (!name || !version || this.pending.has(name)) return;
        this.beginOp(name, "install");
        send({ type: "market_install", name, version });
        break;
      }
    }
  }

  private onInput(e: Event): void {
    const input = e.target as HTMLElement;
    if (!input.classList.contains("market-search-input")) return;
    // Debounced: every keystroke rebuilds the whole filtered grid, so a
    // fast typist must not queue dozens of full re-renders.
    if (this.searchTimer !== null) window.clearTimeout(this.searchTimer);
    this.searchTimer = window.setTimeout(() => {
      this.searchTimer = null;
      this.query = (input as HTMLInputElement).value.trim().toLowerCase();
      if (this.detailName) this.detailName = null;
      this.renderBody();
    }, 150);
  }

  private refreshIcons(root: HTMLElement): void {
    safeCreateIcons(root);
  }
}
