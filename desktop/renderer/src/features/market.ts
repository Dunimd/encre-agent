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
import { isDemoMode, demoItemName, demoDescText, demoPreviewText } from "./demo_mode.js";
import { send } from "../core/ws.js";
import { animateListReflow } from "../core/motion.js";
import { pluginStatesSettled } from "../core/plugin_info.js";
import { getState, showToast } from "../core/state.js";
import { scheduleRender } from "../core/render_scheduler.js";
import { escapeAttr as esc } from "../core/text.js";
import { CONNECTOR_ICON, emptyCenter, emptyTitle, emptyState, settingsCard, lucideIcon, subagentGlyph } from "../ui/primitives.js";
import { guardHtml, safeCreateIcons } from "../core/ui_boundary.js";
import { renderPluginSlot, PLUGIN_SLOTS } from "../plugin_sdk/slots.js";
import { runScheduledRenderNow } from "../core/render_scheduler.js";
import { activeContentRoot, registerSurface, unregisterSurface } from "../core/scope.js";
import { hideViewAnimated, showViewAnimated } from "../ui/animate.js";
import { renderCrumbs } from "../ui/crumbs.js";
import { mountPanelEditor, registerPanelEditorSurface } from "../ui/panel_editor.js";
import { openPluginAddEditor, closePluginAddEditor } from "./plugin_add.js";
import { renderMarketHeroBackdrop } from "./market-hero-art.js";
import { Dialog } from "../ui/dialog.js";
import { PROGRESS_HOLD_MS, PROGRESS_WATCHDOG_MS, progressBar } from "../ui/progress.js";
import { metaFor, toolIconHtml } from "../chat/tool_meta.js";
import { pluginIconHtml } from "../ui/plugin_assets.js";
import { openConnectorAuth } from "../ui/connector_auth.js";
import { openPluginAuthCard } from "./plugin_auth.js";
import { platformIconHtml } from "../ui/icons.js";
import { GRANT_LABELS, canonicalResourceKey, grantMeta, isResourceToken, permIconHtml, permMeta, pluginPermissionItems } from "../ui/plugin_permissions.js";
import { handleMarkdownContentClick, renderMarkdown } from "../chat/chat_markdown.js";
import { pluginStates } from "../core/plugin_info.js";
import { marketIndex } from "../core/market_index.js";
import type { ConnectorDescriptor, MarketCatalogEntry, PluginAuthDeclaration, PluginAuthStatus, PluginBinStatus, PluginProvides, PluginStateEntry } from "../core/types.js";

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
  coAuthors: string[];
  icon: string;
  tags: string[];
  permissions: string[];
  /** Engine-level resource grants (the fail-closed layer). */
  resources: Record<string, unknown>;
  /** Renderer surfaces the plugin may reach. */
  uiPermissions: Record<string, unknown>;
  provides: Record<string, string[]>;
  /** Unified connector descriptors (`im` / `mcp` subtypes). */
  connectorRefs: ConnectorDescriptor[];
  /** External CLIs the plugin drives; shown in the tools section. */
  requiresBins: string[];
  /** Live installation status + version per required CLI, keyed by bin name. */
  binStatus: Record<string, PluginBinStatus>;
  /** Declarative login contract (`auth` block) when the plugin has one. */
  auth?: PluginAuthDeclaration;
  /** Masked live login state paired with `auth`. */
  authStatus?: PluginAuthStatus;
  /** Persisted capability switches (`plugin_configure`); absent = allowed. */
  options: Record<string, Record<string, boolean>>;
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

/** One shelf of the store: the four canonical plugin kinds. */
type MarketGroup = "skill" | "connector" | "tool" | "core";

/** Tags every package carries (packaging metadata, not a shelf topic). */
const GENERIC_TAGS = new Set(["encre", "ea", "official", "plugin", "plugins", "system", "system-default"]);

/** The word the hero sets after Discover — always English, like the brand word
 *  itself, in every locale, and each shelf gets its own colour so the
 *  headline says which store you are in before you read the word. */
const HERO_BRAND: Record<MarketGroup, { label: string; color: string }> = {
  skill: { label: "Skills", color: "#059669" },
  connector: { label: "Connectors", color: "#0891b2" },
  tool: { label: "Tools", color: "#ea580c" },
  core: { label: "Core", color: "#475569" },
};



/**
 * The shelf a plugin belongs on.  The package-name prefix encodes the
 * canonical plugin kind (``ea-skill-*``, ``ea-connector-*``, ``ea-tool-*``,
 * ``ea-plugin-*``), so it decides first.  For entries whose declaration has
 * not published a prefixed name, the declared surfaces decide: an MCP server,
 * gateway or sub-agent provider is a connector, a plugin that exposes tools
 * is a tool, a plugin that ships skills is a skill, and anything else is a
 * core plugin.
 */
/**
 * Normalise one plugin's declared capability lists to display names.
 *
 * `tools` / `skills` / `hooks` / `backends` / ... arrive as plain strings.
 * Connector descriptors (`provides.connectors`, both `im` and `mcp` subtypes)
 * are normalised separately by `normalizeConnectors`, keeping their subtype.
 */
function normalizeProvides(raw: PluginProvides | Record<string, unknown> | undefined): Record<string, string[]> {
  const out: Record<string, string[]> = {};
  for (const [surface, values] of Object.entries(raw || {})) {
    if (surface === "connectors" || !Array.isArray(values)) continue;
    const names = values
      .map((v) => {
        if (typeof v === "string") return v;
        if (v && typeof v === "object") return String((v as { name?: unknown }).name ?? "");
        return String(v ?? "");
      })
      .filter((v) => v.length > 0);
    if (names.length) out[surface] = names;
  }
  return out;
}

function normalizeConnectors(raw: PluginProvides | Record<string, unknown> | undefined): ConnectorDescriptor[] {
  const values = raw && "connectors" in raw ? raw.connectors : undefined;
  if (!Array.isArray(values)) return [];
  const seen = new Set<string>();
  const out: ConnectorDescriptor[] = [];
  for (const item of values) {
    if (!item || typeof item !== "object") continue;
    const entry = item as Record<string, unknown>;
    const kind = String(entry.kind ?? "").trim().toLowerCase();
    const name = String(entry.name ?? "").trim();
    if ((kind !== "im" && kind !== "mcp") || !name) continue;
    const key = `${kind}:${name}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ kind, name });
  }
  return out;
}

function groupOf(a: MarketItem): MarketGroup {
  if (a.name.startsWith("ea-skill-")) return "skill";
  if (a.name.startsWith("ea-connector-")) return "connector";
  if (a.name.startsWith("ea-tool-")) return "tool";
  if (a.name.startsWith("ea-plugin-")) return "core";
  const p = a.provides || {};
  if (a.connectorRefs.length || (p.agents || []).length) return "connector";
  if ((p.tools || []).length) return "tool";
  if ((p.skills || []).length) return "skill";
  return "core";
}

/** Card icon for one market item.  IM connector plugins (`provides.connectors`
 *  entries with `kind: "im"`) show the same platform icon file the connector
 *  settings panel uses (keyed by adapter id, e.g. "qqbot"), never the
 *  manifest's generic lucide fallback — the store face and the panel face
 *  must be the same glyph.  Everything else keeps its manifest icon. */
function itemIconHtml(a: MarketItem): string {
  const im = a.connectorRefs.find((c) => c.kind === "im");
  if (im) return platformIconHtml(im.name, 22);
  // MCP-only connector packages wear the unified connector mark, never a
  // manifest-specific fallback that could resurrect the old MCP icon.
  if (a.connectorRefs.some((c) => c.kind === "mcp")) return lucideIcon(CONNECTOR_ICON);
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
  private skillDetails = new Map<string, { description: string; body: string; files: string[]; error: boolean }>();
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
  /** Global auto-activation switch, pushed by the backend. */
  private systemAutoActivate = true;
  /** Checkbox of the open plugin-system settings dialog (null when closed). */
  private systemSettingsToggle: HTMLInputElement | null = null;
  /** The mounted model-config-style `.panel-editor` popup, while open. */
  private systemSettingsCard: HTMLElement | null = null;
  /** The floating SKILL.md reader, while it is open. */
  private skillReader: HTMLElement | null = null;
  /** Which skill the reader shows and the files walked into, oldest first. */
  private readerView: { skill: string; trail: string[] } | null = null;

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

  close(immediate = false): void {
    if (!this.isOpen) {
      // A previous animated close may still be fading over the slot; an
      // immediate close (view hand-off) snaps it away instead of leaving the
      // market painted above the incoming view.
      if (immediate) hideViewAnimated(this.el, { immediate: true, force: true });
      return;
    }
    this.isOpen = false;
    if (this.skillReader) {
      unregisterSurface(this.skillReader);
      this.skillReader.remove();
      this.skillReader = null;
    }
    closePluginAddEditor();
    this.pending.clear();
    this.pendingSince.clear();
    hideViewAnimated(this.el, { immediate });
  }

  toggle(): void {
    if (this.isOpen) this.close();
    else this.open();
  }

  get active(): boolean {
    return this.isOpen;
  }

  // ── Add-plugin editor (shared with the settings panels) ──

  /**
   * Open the shared add-plugin editor (see `features/plugin_add.ts`).
   * Embedded in settings → Plugins it belongs to that panel; on the
   * standalone market view it is an ephemeral surface.
   */
  openAddPanel(): void {
    openPluginAddEditor({
      panelKey: this.embedded ? "plugins" : undefined,
      onClosed: () => { if (this.embedded) this.renderBody(); },
    });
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
            ${this.embedded ? `
            <button type="button" class="market-top-btn market-top-btn-primary" data-action="add-plugin">${t("market.addPlugin")}</button>
            <button type="button" class="market-top-btn market-top-settings-btn" data-action="open-system-settings" data-tooltip="${esc(t("market.systemSettings"))}" aria-label="${esc(t("market.systemSettings"))}">${lucideIcon("settings")}</button>` : `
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
        error: !!d.error,
      });
      if (this.skillReader && this.readerView?.skill === d.name) this.renderSkillReader();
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
          const connectors = entry?.provides?.connectors || [];
          const im = connectors.find((c) => c.kind === "im");
          const item = this.find(d.name);
          openConnectorAuth({
            connectorName: displayName,
            connectorIconHtml: im
              ? platformIconHtml(im.name, 34)
              : pluginIconHtml(entry?.icon || "", d.name, { emojiClass: "market-emoji" }),
            // Mount inside the market body: repainting the detail page (plugin
            // switch) replaces the node with the page, while scope registration
            // still owns close-on-view-switch and click-away.
            host: this.body ?? undefined,
            docsUrl: this.docsOf(item || null),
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
    window.addEventListener("encre-plugin-system-settings", (ev) => {
      const d = (ev as CustomEvent<{ auto_activate: boolean }>).detail;
      this.systemAutoActivate = d?.auto_activate !== false;
      if (this.systemSettingsToggle) this.systemSettingsToggle.checked = this.systemAutoActivate;
    });
    window.addEventListener("encre-plugin-lifecycle-error", (ev) => {
      const d = (ev as CustomEvent<{ type: string; name?: string; message: string }>).detail;
      if (this.isOpen) showToast(t("market.brand"), d.message || t("market.opFailed"));
      if (d.type === "plugin_system_settings_error") send({ type: "plugin_system_get_settings" });
      if (d.name) this.endOp(d.name);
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
    this.retireSettledOps(states);
  }

  /** Retire an in-flight operation the moment the snapshot proves it landed.
   *  The lifecycle ack is the normal trigger, but it travels after the state
   *  push: if it is late or lost, the card would sit on its progress bar until
   *  the watchdog fires. The data plane already carries the answer. */
  private retireSettledOps(states: PluginStateEntry[]): void {
    if (this.pending.size === 0) return;
    for (const [name, op] of [...this.pending]) {
      const entry = states.find((s) => s.name === name);
      let settled: boolean;
      if (op === "uninstall") settled = !entry;
      else if (op === "install") settled = !!entry?.installed;
      else if (op === "enable") settled = entry?.enabled === true;
      else settled = entry?.enabled === false;
      if (settled) this.endOp(name);
    }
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
  private paintedCatsHtml = "";

  private renderCats(): void {
    if (!this.cats) return;
    // No "all" shelf: the four plugin-kind shelves ARE the store, so the
    // strip reads skills / connectors / tools / core.
    const defs = this.catDefs();
    const html = defs.map((d) => `
      <button type="button" class="automation-tab${d.key === this.category ? " active" : ""}"
        data-action="category" data-group="${d.key}">${d.label}</button>`).join("");
    // Incremental plugin arrivals repaint the page body; the category strip is
    // static markup, so swapping it on every snapshot made the whole header
    // flicker for no reason.
    if (html === this.paintedCatsHtml) return;
    this.paintedCatsHtml = html;
    this.cats.innerHTML = html;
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

  /** Official docs for a plugin: its manifest docs URL, or — for connector
   *  packages that declare their guide in the adapter ui spec — the matching
   *  gateway adapter's ui.docs.  One resolver shared by every plugin card,
   *  detail action and auth surface. */
  private docsOf(a: MarketItem | null): string {
    if (!a) return "";
    const adapters = getState().gatewayStatus?.adapters ?? [];
    for (const connector of a.connectorRefs || []) {
      const hit = adapters.find((ad) => ad.name === connector.name);
      // QR-scan connectors explain themselves with the live QR card; no
      // tutorial/docs link is needed (or wanted) anywhere for them.
      if (hit?.ui?.qr) return "";
      const url = (hit?.ui?.docs || "").trim();
      if (url) return url;
    }
    return (a.docs || "").trim();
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
   *  action uses.  Default scope keeps it docked in the active content view
   *  (market page, or the settings panel when embedded). Resolves false when
   *  the user backs out. */
  private ask(title: string, body: string): Promise<boolean> {
    return Dialog.confirm(title, body);
  }

  /** Leave the plugin page and show the list again. */
  private closeDetail(): void {
    if (!this.detailName) return;
    this.detailName = null;
    this.closeSkillReader();
    this.renderBody();
  }

  /** Open the plugin-system settings popup through `mountPanelEditor` —
   *  the exact `.panel-editor` container the model configuration screens
   *  use, mounted over the active content view. */
  private openSystemSettings(): void {
    if (this.systemSettingsCard) return;
    const host = activeContentRoot();
    if (!host) return;
    send({ type: "plugin_system_get_settings" });
    const bodyHtml = `
      <div class="model-form-thinking-card">
        <div class="model-form-thinking-info">
          <div class="model-form-thinking-title">${esc(t("market.systemAutoActivate"))}</div>
          <div class="model-form-thinking-desc">${esc(t("market.systemAutoActivateDesc"))}</div>
        </div>
        <label class="toggle-switch">
          <input type="checkbox" id="plugin-system-auto-activate" ${this.systemAutoActivate ? "checked" : ""} />
          <span class="toggle-slider"></span>
        </label>
      </div>`;
    let card: HTMLElement | null = null;
    let disposed = false;
    const dispose = () => {
      if (disposed) return;
      disposed = true;
      this.systemSettingsToggle = null;
      this.systemSettingsCard = null;
      if (card) {
        unregisterSurface(card);
        card.remove();
      }
    };
    const handle = mountPanelEditor(host, {
      title: t("market.systemSettings"),
      bodyHtml,
      wide: false,
      chrome: { back: true, footer: "none" },
      onClose: dispose,
    });
    card = handle.editor;
    card.dataset.panel = "market-system-settings";
    this.systemSettingsCard = card;
    const input = card.querySelector<HTMLInputElement>("#plugin-system-auto-activate");
    this.systemSettingsToggle = input;
    input?.addEventListener("change", () => {
      if (input) this.setSystemAutoActivate(input.checked);
    });
    const embedded = this.embedded;
    if (embedded) {
      registerPanelEditorSurface(card, "plugins", dispose);
    } else {
      registerSurface(card, { scope: "ephemeral", onClose: dispose });
    }
    input?.focus();
  }

  /** Switch the global auto-activation preference for all plugins. */
  private setSystemAutoActivate(auto: boolean): void {
    if (this.systemAutoActivate === auto) return;
    this.systemAutoActivate = auto;
    send({ type: "plugin_system_set_auto_activate", auto_activate: auto });
  }

  // ── Data helpers ──────────────────────────────────────────────────

  /** The merged store: local registry entries ∪ central index entries.
   *  Built-in core plugins (hidden / mandatory tier) never appear here — they
   *  are part of the runtime, not installable packages.  Yanked index rows stay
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
    // Hidden plugins (built-in plumbing such as memory, web search and file
    // tools) stay fully registered and active but never appear on any plugin
    // surface.  Mandatory-tier plugins are built in by definition, so they
    // are filtered even if a manifest forgot the hidden flag.
    const hiddenNames = new Set(
      this.states
        .filter((p) => p.hidden || p.tier === "mandatory" || p.source === "mandatory")
        .map((p) => p.name),
    );
    for (const p of this.states) {
      if (hiddenNames.has(p.name)) continue;
      for (const [kind, rows] of Object.entries(p.options || {})) {
        for (const [key, enabled] of Object.entries(rows || {})) {
          const mk = this.optionKey(p.name, kind, key);
          if (!this.configureState.has(mk)) this.configureState.set(mk, enabled !== false);
        }
      }
      byName.set(p.name, {
        name: p.name,
        version: p.version || "",
        description: p.description || "",
        displayName: p.display_name || "",
        author: p.author || "",
        coAuthors: p.co_authors || [],
        icon: p.icon || "",
        tags: p.tags || [],
        permissions: p.permissions || [],
        resources: p.resources || {},
        uiPermissions: p.ui_permissions || {},
        provides: normalizeProvides(p.provides),
        connectorRefs: normalizeConnectors(p.provides),
        requiresBins: p.requires_bins || [],
        binStatus: p.bin_status || {},
        auth: p.auth,
        authStatus: p.auth_status,
        options: p.options || {},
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
          coAuthors: c.co_authors || [],
          icon: c.icon || "",
          tags: c.tags || [],
          permissions: c.permissions || [],
          resources: {},
          uiPermissions: {},
          provides: normalizeProvides(c.provides),
          connectorRefs: normalizeConnectors(c.provides),
          requiresBins: [],
          binStatus: {},
          options: {},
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
      if (!it.coAuthors.length) it.coAuthors = c.co_authors || [];
      it.icon = pick(it.icon, c.icon || "");
      it.homepage = pick(it.homepage, c.homepage || "");
      it.repository = pick(it.repository, c.repository || "");
      it.docs = pick(it.docs, c.docs || "");
      it.email = pick(it.email, c.email || "");
      if (!it.tags.length) it.tags = c.tags || [];
      if (!it.permissions.length) it.permissions = c.permissions || [];
      if (!Object.keys(it.provides).length) it.provides = normalizeProvides(c.provides);
      if (!it.connectorRefs.length) it.connectorRefs = normalizeConnectors(c.provides);
      it.updatable =
        it.installed && !c.yanked && vcmp(c.version || "", it.local?.version || "") > 0;
    }
    const items = [...byName.values()];
    this.itemsByName = byName;
    this.searchTextByName = new Map(items.map((item) => [item.name,
      `${item.name} ${item.displayName} ${item.description} ${item.author} ${item.coAuthors.join(" ")} ${item.tags.join(" ")}`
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

  /** The category strip's shelves, in reading order: the four plugin kinds. */
  private catDefs(): { key: MarketGroup; label: string; icon: string }[] {
    return [
      { key: "skill", label: t("market.surfaceSkills"), icon: "sparkles" },
      { key: "connector", label: t("market.surfaceMcp"), icon: CONNECTOR_ICON },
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
    // Stable A→Z ordering: incremental snapshots insert each newly verified
    // plugin straight into its alphabetical slot without any reshuffle by
    // install/update state.
    return [...apps].sort((a, b) => a.name.localeCompare(b.name, undefined, {
      sensitivity: "base",
      numeric: true,
    }));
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
  /** One-card-at-a-time streaming insertion timer (see patchGrid). */
  private insertTickTimer = 0;
  /** Package names already painted at least once: these never replay slide-in. */
  private shownCards = new Set<string>();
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
      EALoader.mountCentered(mount);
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
    const hasItems = (this.mode === "installed" ? this.states.length : this.central.length) > 0;
    if (!hasItems && (this.mode === "installed" ? !this.statesArrived : !this.catalogArrived)) {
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
    const shelfRows = base.filter((a) => groupOf(a) === this.category);
    const chips = this.renderChips(shelfRows);
    let rows = shelfRows;
    if (this.tagFilter) rows = rows.filter((a) => (a.tags || []).includes(this.tagFilter));
    this.list = rows;
    // The store front: hero (homepage only — the settings plugins panel
    // embeds the same list without the banner), tag chips, then the grid.
    const hero = this.mode === "remote" ? this.renderHero() : "";
    const viewKey = `list:${this.mode}:${this.category}:${this.tagFilter}:${this.query}`;
    // Incremental snapshots arrive several times per second during discovery.
    // Once the list shell is painted, patch the grid in place: keep existing
    // card nodes (hover/focus/scroll untouched), insert new cards into their
    // A→Z slot and repaint only a card whose state actually changed.  A full
    // innerHTML swap here made the whole page flash on every plugin arrival.
    // Empty shelf -> first streaming batch: paint the empty grid shell once,
    // then let patchGrid cascade the cards in one at a time instead of
    // dumping a whole snapshot into innerHTML at once.
    const settled = pluginStatesSettled();
    if (!settled && rows.length && this.paintedView === viewKey && !this.body.querySelector(".market-grid[data-market-grid]")) {
      this.paintedHtml = "";
      this.body.innerHTML = `${hero}${chips}<div class="market-grid" data-market-grid></div>`;
      this.refreshIcons(this.body);
      if (this.patchGrid(rows)) return;
    }
    if (rows.length && this.paintedView === viewKey && this.patchGrid(rows, !settled)) {
      // Tag chips describe the active shelf only; refresh them in place if a
      // later snapshot brought a new tag, without touching the grid or hero.
      const chipsEl = this.body.querySelector(".market-chips") as HTMLElement | null;
      if (chipsEl) {
        const holder = document.createElement("div");
        holder.innerHTML = chips.trim();
        const next = holder.firstElementChild as HTMLElement | null;
        if (next && next.outerHTML !== chipsEl.outerHTML) chipsEl.replaceWith(next);
      }
      this.paintedHtml = "";
      return;
    }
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
      grid = `<div class="market-grid" data-market-grid>${rows.map((a) => guardHtml(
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
      viewKey,
    );
    for (const a of rows) this.shownCards.add(a.name);
  }

  /** Card identity/state signature; a card is only re-rendered when this changes. */
  private cardSignature(a: MarketItem): string {
    return [
      a.name,
      this.displayNameOf(a),
      this.descriptionOf(a),
      a.version || "",
      a.installed ? "1" : "0",
      a.updatable ? "1" : "0",
      a.local ? `${a.local.enabled ? "1" : "0"}:${a.local.version || ""}:${a.local.tier || ""}` : "-",
      a.central ? `${a.central.version || ""}:${a.central.yanked ? "1" : "0"}` : "-",
    ].join("|");
  }

  /** Build one card element (first-party card or plugin slot fallback). */
  private buildCardNode(a: MarketItem): HTMLElement {
    const html = guardHtml(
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
    ).trim();
    const holder = document.createElement("div");
    holder.innerHTML = html;
    const node = holder.firstElementChild as HTMLElement | null;
    if (!node) {
      const fallback = document.createElement("div");
      fallback.className = "market-app";
      fallback.innerHTML = `<div class="market-app-name">${esc(this.displayNameOf(a))}</div>`;
      fallback.dataset.marketCard = a.name;
      fallback.dataset.marketSig = this.cardSignature(a);
      return fallback;
    }
    node.dataset.marketCard = a.name;
    node.dataset.marketSig = this.cardSignature(a);
    return node;
  }

  /** Queue the next streaming card insert after one shared enter beat. */
  private scheduleNextInsert(): void {
    if (this.detailName || this.insertTickTimer) return;
    this.insertTickTimer = window.setTimeout(() => {
      this.insertTickTimer = 0;
      if (this.isOpen && !this.detailName) this.renderBody();
    }, 95);
  }

  /** In-place A→Z grid patch. Returns false when the shell must be repainted. */
  private patchGrid(rows: MarketItem[], animate = true): boolean {
    if (!this.body) return false;
    const gridEl = this.body.querySelector(".market-grid[data-market-grid]") as HTMLElement | null;
    if (!gridEl) return false;
    const wanted = new Map(rows.map((a) => [a.name, a]));
    // FLIP baseline: existing cards keep their DOM node; after inserting the
    // new card (its slot is laid out immediately) surviving siblings glide to
    // their shifted slots and the newcomer slides in via .ea-list-enter.
    const beforeRects = new Map<HTMLElement, { left: number; top: number }>();
    for (const child of Array.from(gridEl.children) as HTMLElement[]) {
      const name = child.dataset.marketCard || "";
      if (name && wanted.has(name)) beforeRects.set(child, { left: child.offsetLeft, top: child.offsetTop });
    }
    const existing = new Map<string, HTMLElement>();
    for (const child of Array.from(gridEl.children) as HTMLElement[]) {
      const name = child.dataset.marketCard || "";
      if (!name || !wanted.has(name)) child.remove();
      else existing.set(name, child);
    }
    let cursor = gridEl.firstElementChild as HTMLElement | null;
    let inserted = false;
    let animatedNew = false;
    let newCount = 0;
    let deferred = false;
    for (const a of rows) {
      const sig = this.cardSignature(a);
      let node = existing.get(a.name);
      if (!node) {
        // Only cards never shown before may slide in; anything already
        // painted (e.g. after opening a detail and switching back) appears
        // directly. Newly sliding cards are limited to ONE per paint so a
        // streaming snapshot cascades instead of flooding the grid.
        const firstLook = animate && !this.shownCards.has(a.name);
        if (firstLook && newCount >= 1) {
          deferred = true;
          continue;
        }
        if (firstLook) newCount += 1;
        this.shownCards.add(a.name);
        const freshNode = this.buildCardNode(a);
        if (firstLook) {
          freshNode.classList.add("ea-list-enter");
          freshNode.addEventListener("animationend", () => freshNode.classList.remove("ea-list-enter"), { once: true });
          animatedNew = true;
        }
        gridEl.insertBefore(freshNode, cursor);
        this.refreshIcons(freshNode);
        node = freshNode;
        inserted = true;
      } else if (node.dataset.marketSig !== sig) {
        const fresh = this.buildCardNode(a);
        node.replaceWith(fresh);
        node = fresh;
        this.refreshIcons(node);
        inserted = true;
      } else if (node !== cursor) {
        gridEl.insertBefore(node, cursor);
        inserted = true;
      }
      cursor = node.nextElementSibling as HTMLElement | null;
    }
    if (inserted) {
      // One icon pass for every newly inserted/rebuilt node is already done;
      // nothing else in the list is touched.
      gridEl.dataset.marketCount = String(rows.length);
      if (animatedNew) animateListReflow(beforeRects);
    }
    if (deferred) this.scheduleNextInsert();
    return true;
  }

  /**
   * The store's front page: the headline names the active shelf in its own
   * colour, over one shared backdrop picture of generic hollow/solid cells
   * rendered as a dot matrix (see features/market-hero-art.ts).  Every shelf
   * uses the exact same composition — nothing concrete is drawn into the
   * picture and nothing shifts between tabs.
   */
  private renderHero(): string {
    const brand = HERO_BRAND[this.category];
    return `<div class="market-hero">
      ${renderMarketHeroBackdrop()}
      <div class="market-hero-title">${t("market.discover")} <span class="market-hero-brand" style="--market-brand:${brand.color}">${brand.label}</span></div>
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
        ${lucideIcon("ban")}
      </span>`;
  }

  /**
   * The card's trailing action, in the project's own `.btn` system (the one
   * standard button every settings page uses): an uninstalled plugin shows
   * Install (the real remote-install pipeline), an installed one shows Use
   * (a rendered button whose click is currently a no-op), an updatable one
   * shows Update.  The settings-embedded (Installed) shelf shows no row
   * action at all.  While an operation is in flight the control gives way
   * to the progress bar — on every shelf, because enable, disable and
   * uninstall all start from the Installed list.
   */
  private renderCardAction(a: MarketItem): string {
    if (this.pending.has(a.name)) return progressBar("completing");
    if (this.mode !== "remote") return "";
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
    // Lifecycle controls belong only to installed, non-mandatory packages and
    // ride the shared `.btn` system; in-flight work shows the progress bar.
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
    const summary = a.description ? `<span class="market-summary">${esc(a.description)}</span>` : "";
    if (!this.embedded) this.ensureReadme(a.name);
    const aboutBody = this.readmes.has(a.name)
      ? (this.readmes.get(a.name) || "").trim() && !isDemoMode()
        ? `<div class="msg-text md-reader-content">${renderMarkdown(this.readmes.get(a.name) || "")}</div>`
        : `<div class="market-file-quiet">${esc(t("market.readmeMissing"))}</div>`
      : `<div class="market-loader-mount" data-loader-mount></div>`;
    const centralSkillDesc = new Map(
      (a.central?.skill_details || []).map((d) => [d.name, d.description || ""]),
    );
    const detailsSections = this.providesSections(a, false, centralSkillDesc);
    const head = `
      <div class="market-detail-head">
        <span class="market-tile${local && !local.enabled ? " market-tile-off" : ""}">${itemIconHtml(a)}${local && !local.enabled ? this.offBadgeHtml() : ""}</span>
        <div class="market-detail-heading">
          <div class="market-detail-name">${esc(this.displayNameOf(a))}<span class="market-version">${esc(version)}</span></div>
          <div class="market-detail-author">${this.authorHtml(a.author)}${this.coAuthorsHtml(a.coAuthors)}${isDemoMode() ? esc(demoDescText(a.name)) : summary}</div>
        </div>
        <div class="market-detail-actions">${action}</div>
      </div>`;
    // The settings-embedded plugin page is a REAL settings sheet: skills open
    // their SKILL.md reader through the ↗ arrow (an installed skill is already
    // usable, so a switch would claim a choice that does not exist); a tool
    // likewise belongs to its plugin — enabling the plugin is what makes it
    // callable — so tools carry no switch either.  Connectors, MCP servers and
    // every declared grant (registration surface, engine resource, UI surface)
    // keep one, because each is a decision the user can actually make.
    // No README, no store chrome — settings answer "what may this plugin do",
    // not "what is it".
    if (this.embedded) {
      const body = this.providesSections(a, true, centralSkillDesc);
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
          ${settingsCard("", " market-offer-row")}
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
    const label = meta.labelKey ? t(meta.labelKey) : esc(id.trim());
    return this.grantCard(meta.icon, label, meta.risk, `${id.trim()} · ${t(riskKey)}`);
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
      return this.grantCard(
        meta.icon,
        labelKey ? t(labelKey) : esc(key),
        meta.risk,
        `${key} · ${t(riskKey)}`,
      );
    }).join("");
  }

  /** One permission, drawn as the SAME row a skill / tool / connector uses:
   *  glyph, one plain line, risk tier colouring the glyph. */
  private grantCard(icon: string, title: string, risk: string, tooltip: string): string {
    return `
      ${settingsCard(` data-tooltip="${esc(tooltip)}"`, " market-offer-row market-grant-row")}
        <span class="market-offer-icon market-grant-icon-${risk}">${permIconHtml(icon)}</span>
        <span class="market-offer-text">
          <span class="market-offer-title">${title}</span>
        </span>
      </div>`;
  }

  // ── Per-plugin option switches (settings page) ─────────────────────

  /** Declared login row on the settings-embedded plugin page.  Capability
   *  row grammar: icon + title, a status dot whose tooltip carries the
   *  masked state (account / error), and the shared corner ↗ arrow into the
   *  connector-auth credential card.  No description line, no text button. */
  private authSection(a: MarketItem): string {
    const auth = a.auth;
    if (!auth || !Object.keys(auth).length) return "";
    const st = a.authStatus || {};
    const title = auth.title || t("pluginAuth.sectionTitle");
    const account = (st.account || "").trim();
    let statusText = st.error || t("pluginAuth.signedOut");
    let statusCls = "";
    if (st.delegated) {
      statusText = t("pluginAuth.delegated");
    } else if (st.authenticated) {
      statusText = account ? `${t("pluginAuth.signedIn")} · ${account}` : t("pluginAuth.signedIn");
      statusCls = " is-authenticated";
    } else if (st.configured) {
      statusText = t("pluginAuth.configured");
    }
    const actionLabel = st.configured || st.authenticated
      ? t("pluginAuth.manage")
      : t("pluginAuth.login");
    return `
        <div class="market-sec-title">${esc(t("pluginAuth.sectionTitle"))}</div>
        ${settingsCard("", " market-offer-row market-auth-row")}
          <span class="market-offer-icon">${lucideIcon("key-round")}</span>
          <span class="market-offer-text">
            <span class="market-offer-title">${esc(title)}</span>
          </span>
          <span class="market-auth-dot${statusCls}" data-tooltip="${esc(statusText)}" aria-label="${esc(statusText)}"></span>
          ${st.delegated ? "" : `<button type="button" class="btn-icon" data-action="plugin-auth" data-name="${esc(a.name)}" data-tooltip="${esc(actionLabel)}" aria-label="${esc(actionLabel)}">${lucideIcon("arrow-up-right")}</button>`}
        </div>`;
  }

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

  /** One row of the settings page: the capability's glyph and name on the
   *  left, the project's standard switch on the right.
   *
   *  *withSwitch* is false for capabilities that carry no separate choice: a
   *  tool is available exactly while its plugin is enabled, so offering a
   *  second switch would claim a decision the user does not actually own. */
  private settingRow(
    iconHtml: string,
    title: string,
    plugin: string,
    kind: string,
    key: string,
    withSwitch = true,
    trailingHtml = "",
    rowCls = "",
  ): string {
    const on = this.optionEnabled(plugin, kind, key);
    const control = withSwitch
      ? `<label class="toggle-switch toggle-sm" data-action="configure" data-name="${esc(plugin)}" data-kind="${esc(kind)}" data-key="${esc(key)}">
          <input type="checkbox" ${on ? "checked" : ""} /><span class="toggle-slider"></span>
        </label>`
      : "";
    return `
      ${settingsCard("", ` market-offer-row${rowCls}`)}
        <span class="market-offer-icon">${iconHtml}</span>
        <span class="market-offer-text">
          <span class="market-offer-title">${esc(title)}</span>
        </span>
        ${trailingHtml}${control}
      </div>`;
  }

  /** One contribution row that is not a skill/tool/connector/MCP entry: a
   *  settings switch on the embedded page, a plain card on the store front. */
  private provideRow(
    a: MarketItem,
    iconHtml: string,
    title: string,
    embedded: boolean,
    kind: string,
    key: string,
  ): string {
    if (embedded) return this.settingRow(iconHtml, title, a.name, kind, key);
    return `
      ${settingsCard("", " market-offer-row")}
        <span class="market-offer-icon">${iconHtml}</span>
        <span class="market-offer-text">
          <span class="market-offer-title">${esc(title)}</span>
        </span>
      </div>`;
  }

  /** Corner arrow into an MCP server's configuration editor. */
  private mcpConfigBtn(name: string): string {
    return `<button type="button" class="btn-icon" data-action="open-mcp" data-key="${esc(name)}" data-tooltip="${esc(t("market.configureMcp"))}">
          ${lucideIcon("arrow-up-right")}
        </button>`;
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

  /** Co-creators (second author onwards): shown after the first author. */
  private coAuthorsHtml(coAuthors: string[]): string {
    const items = (coAuthors || []).map((x) => (x || "").trim()).filter(Boolean);
    if (!items.length) return "";
    return `<span class="market-coauthors">${esc(t("market.coCreators"))}: ${items.map((x) => this.authorHtml(x)).join(" ")}</span>`;
  }

  /**
   * One skill the plugin provides: a card with its name and description, and
   * the launcher's corner ↗ that opens the skill's own SKILL.md in the reader
   * card.
   *
   * The text is the skill registry's — the same ``SkillInfo`` the settings
   * skills page and the chat command palette read — so the market never
   * paraphrases a plugin's skill.  Every skill row keeps its corner arrow:
   * the reader owns the pending/error state, so a skill whose detail has not
   * arrived yet (or whose plugin is disabled) still exposes the same way in.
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
        <button type="button" class="btn-icon" data-action="skill" data-skill="${esc(name)}" data-tooltip="${esc(t("market.viewSkill"))}">
          ${lucideIcon("arrow-up-right")}
        </button>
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
  private toolOffer(a: MarketItem, name: string, cli = ""): string {
    const meta = metaFor(name);
    const label = meta.label && meta.label !== name ? meta.label : "";
    const icon = toolIconHtml(name) || pluginIconHtml(a.icon, a.name, { emojiClass: "market-emoji" });
    return `
      ${settingsCard("", ` market-offer-row${cli ? " market-cli-row" : ""}`)}
        <span class="market-offer-icon">${icon}</span>
        <span class="market-offer-text">
          <span class="market-offer-title">${esc(name)}</span>
          ${label ? `<span class="market-offer-desc">${esc(label)}</span>` : ""}
        </span>
        ${cli ? this.cliStatusHtml(a, cli) : ""}
      </div>`;
  }

  /**
   * Every surface the package actually provides — one order for the store
   * detail page and the embedded settings page: skills (↗ opens the SKILL.md
   * reader), tools + CLI executables, connectors, MCP servers (↗ opens the
   * server's configuration), sub-agents, rules, hooks, model backends,
   * context providers, UI providers, memory stores — then each declared
   * permission layer.  Embedded rows carry an allow/disallow switch; the
   * store front lists what will be requested before install.
   */
  private providesSections(
    a: MarketItem,
    embedded: boolean,
    centralSkillDesc: Map<string, string>,
  ): string {
    const p = a.provides;
    const skills = p.skills || [];
    const tools = p.tools || [];
    const clis = a.requiresBins || [];
    const toolNames = new Set(tools);
    const standaloneClis = clis.filter((s) => !toolNames.has(s));
    const toolCount = tools.length + standaloneClis.length;
    const imConnectors = a.connectorRefs.filter((c) => c.kind === "im").map((c) => c.name);
    const mcp = a.connectorRefs.filter((c) => c.kind === "mcp").map((c) => c.name);
    const declared = a.permissions || [];
    /* ``skills:register`` only gates the package's own skills surface that the
       Skills section already lists — an internal registration token, not a
       user-facing capability.  CLI-backed plugins are confined by the Rust
       sandbox under their effective grants, so their rows are real switches. */
    const surfaceTokens = declared.filter(
      (token) => !isResourceToken(token) && token.trim() !== "skills:register",
    );
    const resourceKeys = [
      ...new Set([
        ...Object.keys(a.resources || {}),
        ...declared.filter(isResourceToken).map(canonicalResourceKey),
      ]),
    ];
    const named: { key: string; label: string; icon: string; kind: string }[] = [
      { key: "agents", label: "market.surfaceAgents", icon: "", kind: "agent" },
      { key: "rules", label: "market.surfaceRules", icon: "scroll-text", kind: "rule" },
      { key: "hooks", label: "market.surfaceHooks", icon: "webhook", kind: "hook" },
      { key: "backends", label: "market.surfaceBackends", icon: "cpu", kind: "backend" },
      { key: "context", label: "market.surfaceContext", icon: "layers", kind: "context" },
      { key: "ui", label: "market.surfaceUi", icon: "layout-panel-left", kind: "ui_provider" },
      { key: "memory", label: "market.surfaceMemory", icon: "database", kind: "memory" },
    ];
    const namedSections = named
      .map(({ key, label, icon, kind }) => {
        const names = p[key] || [];
        if (!names.length) return "";
        const iconHtml = key === "agents" ? subagentGlyph() : lucideIcon(icon);
        return `
          <div class="market-sec-title">${esc(t(label))}<span class="market-sec-count">${names.length}</span></div>
          ${names.map((s) => this.provideRow(a, iconHtml, s, embedded, kind, s)).join("")}`;
      })
      .join("");
    const grantRow = (kind: string, key: string) => {
      const meta = grantMeta(key);
      const labelKey = GRANT_LABELS[(key || "").trim().toLowerCase()];
      const label = labelKey ? t(labelKey) : key;
      return this.settingRow(lucideIcon(meta.icon), label, a.name, kind, key);
    };
    return `
        ${embedded ? this.authSection(a) : ""}
        ${skills.length ? `
          <div class="market-sec-title">${t("market.surfaceSkills")}<span class="market-sec-count">${skills.length}</span></div>
          ${skills.map((s) => this.skillOffer(s, centralSkillDesc.get(s) || "")).join("")}
          ${embedded ? "" : this.skillFileOffers(skills)}` : ""}
        ${toolCount ? `
          <div class="market-sec-title">${t("market.surfaceTools")}<span class="market-sec-count">${toolCount}</span></div>
          ${standaloneClis.map((s) => this.cliOffer(a, s)).join("")}
          ${tools.map((s) => {
            const cli = clis.includes(s) ? s : "";
            if (embedded) {
              return this.settingRow(
                toolIconHtml(s) || pluginIconHtml(a.icon, a.name, { emojiClass: "market-emoji" }),
                s,
                a.name,
                "tool",
                s,
                false,
                cli ? this.cliStatusHtml(a, cli) : "",
                cli ? " market-cli-row" : "",
              );
            }
            return this.toolOffer(a, s, cli);
          }).join("")}` : ""}
        ${imConnectors.length || mcp.length ? `
          <div class="market-sec-title">${t("market.surfaceMcp")}<span class="market-sec-count">${imConnectors.length + mcp.length}</span></div>
          ${embedded
            ? [
                ...imConnectors.map((g) => this.settingRow(platformIconHtml(g, 22), g, a.name, "connector", g)),
                ...mcp.map((s) => this.settingRow(lucideIcon(CONNECTOR_ICON), s, a.name, "mcp", s, true, this.mcpConfigBtn(s))),
              ].join("")
            : [...imConnectors.map((g) => this.gatewayOffer(g)), ...mcp.map((s) => this.mcpOffer(s))].join("")}` : ""}
        ${namedSections}
        ${surfaceTokens.length ? `
          <div class="market-sec-title">${t("market.detailPermissions")}<span class="market-sec-count">${surfaceTokens.length}</span></div>
          ${embedded
            ? surfaceTokens.map((token) => {
                const meta = permMeta(token);
                const label = meta.labelKey ? t(meta.labelKey) : token.trim();
                return this.settingRow(permIconHtml(meta.icon), label, a.name, "surface", token);
              }).join("")
            : surfaceTokens.map((token) => this.permRow(token)).join("")}` : ""}
        ${resourceKeys.length ? `
          <div class="market-sec-title">${t("market.detailResourcePerms")}<span class="market-sec-count">${resourceKeys.length}</span></div>
          ${embedded
            ? resourceKeys.map((k) => grantRow("resource", k)).join("")
            : resourceKeys.map((k) => this.grantRows({ [k]: true })).join("")}` : ""}
        ${Object.keys(a.uiPermissions).length ? `
          <div class="market-sec-title">${t("market.detailUiPerms")}<span class="market-sec-count">${Object.keys(a.uiPermissions).length}</span></div>
          ${embedded
            ? Object.keys(a.uiPermissions).map((k) => grantRow("ui", k)).join("")
            : this.grantRows(a.uiPermissions)}` : ""}`;
  }

  /** One CLI executable the plugin drives.  Shares the package's own icon
   *  and a green/red install indicator on the far right (green: resolved
   *  executable; red: missing); the tooltip carries the probed version (or
   *  "not installed").  No description line and no visible version text —
   *  this row is reused for every CLI-backed tool package. */
  private cliStatusHtml(a: MarketItem, name: string): string {
    const status = a.binStatus[name];
    const installed = !!status?.installed;
    const version = installed ? (status?.version || "").trim() : "";
    const tip = installed
      ? (version ? `${name} ${version}` : t("market.catInstalled"))
      : t("pluginAuth.cliMissing");
    return `<span class="market-cli-meta">
          <span class="market-cli-dot ${installed ? "is-installed" : "is-missing"}" data-tooltip="${esc(tip)}" aria-label="${esc(tip)}"></span>
        </span>`;
  }

  private cliOffer(a: MarketItem, name: string): string {
    return `
      ${settingsCard("", " market-offer-row market-cli-row")}
        <span class="market-offer-icon">${pluginIconHtml(a.icon, a.name, { emojiClass: "market-emoji" })}</span>
        <span class="market-offer-text">
          <span class="market-offer-title">${esc(name)}</span>
        </span>
        ${this.cliStatusHtml(a, name)}
      </div>`;
  }

  /** One IM connector the plugin declares (`provides.connectors` kind `im`),
   *  drawn with the same platform brand icon the connector settings panel uses. */
  private gatewayOffer(name: string): string {
    return `
      ${settingsCard("", " market-offer-row")}
        <span class="market-offer-icon">${platformIconHtml(name, 22)}</span>
        <span class="market-offer-text">
          <span class="market-offer-title">${esc(name)}</span>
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
      ${settingsCard("", " market-offer-row")}
        <span class="market-offer-icon">${lucideIcon(CONNECTOR_ICON)}</span>
        <span class="market-offer-text">
          <span class="market-offer-title">${esc(name)}${srv?.disabled ? ` · ${t("market.disabled")}` : ""}</span>
          ${detail ? `<span class="market-offer-desc">${esc(detail)}</span>` : ""}
        </span>
        ${this.mcpConfigBtn(name)}
      </div>`;
  }

  /**
   * Read a skill in the app's floating reader card — the same shell and rules
   * as the memory reader and the settings skill view: the card mounts on the
   * active content view root, the document owns the whole body, and there is exactly ONE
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
    if (!name) return;
    const known = this.skillDetails.get(name);
    if (!known && !this.skillDetailPending.has(name)) {
      this.skillDetailPending.add(name);
      send({ type: "get_skill_detail", name });
    }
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
    const host = activeContentRoot();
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
    // Same ownership rule as the add editor: panel-owned in settings (shelved
    // on panel hops, restored on return), ephemeral on the standalone view.
    const embedded = this.embedded;
    if (embedded) {
      registerPanelEditorSurface(card, "plugins", () => this.closeSkillReader());
    } else {
      registerSurface(card, { scope: "ephemeral", onClose: () => this.closeSkillReader() });
    }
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
    const known = this.skillDetails.get(view.skill);
    if (!known) {
      body.innerHTML = progressBar("indeterminate");
      if (!this.skillDetailPending.has(view.skill)) {
        this.skillDetailPending.add(view.skill);
        send({ type: "get_skill_detail", name: view.skill });
      }
      this.refreshIcons(body);
      return;
    }
    if (known.error) {
      body.innerHTML = `<div class="market-file-quiet">${esc(t("market.skillEmpty"))}</div>`;
      this.refreshIcons(body);
      return;
    }
    const entryBody = known.body || "";
    if (!entryBody.trim()) {
      body.innerHTML = `<div class="market-file-quiet">${esc(t("market.skillEmpty"))}</div>`;
      this.refreshIcons(body);
      return;
    }
    body.innerHTML = `
      <div class="msg-text md-reader-content">${renderMarkdown(isDemoMode() ? demoPreviewText("skill:" + view.skill) : entryBody)}</div>`;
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
    unregisterSurface(this.skillReader);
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
        const detail = this.skillDetails.get(skill);
        if (skill && path && detail && !detail.error) {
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
      case "plugin-auth": {
        const app = name ? this.find(name) : undefined;
        if (app) {
          const permissions = pluginPermissionItems({
            permissions: app.permissions,
            resources: app.resources,
            uiPermissions: app.uiPermissions,
          }).map((p) => ({
            icon: p.icon,
            labelKey: p.labelKey,
            label: p.labelKey ? undefined : p.id,
          }));
          void openPluginAuthCard({
            name: app.name,
            displayName: this.displayNameOf(app),
            iconHtml: pluginIconHtml(app.icon, app.name, { emojiClass: "market-emoji" }),
            permissions,
            docsUrl: this.docsOf(app),
            host: this.body ?? undefined,
          });
        }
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
      case "open-system-settings": {
        this.openSystemSettings();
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
          this.tagFilter = "";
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
        if (this.embedded) {
          this.openAddPanel();
        } else {
          // Adding a plugin belongs to settings' Plugins panel (same hand-off
          // as "Installed"): open that panel first, then bring up the add
          // editor there so it is hosted inside settings rather than floating
          // over the market view.
          (window as any).__encreOpenSettings?.("plugins");
          (window as any).__encreOpenAddPlugin?.();
        }
        break;
      }
      case "open-mcp": {
        const key = target.dataset.key || "";
        (window as any).__encreOpenMcpServer?.(key);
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
