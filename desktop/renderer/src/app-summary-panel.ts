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
 * Context summary panel: opening/closing and rendering, the token-usage and
 * context-occupancy ring plus its composition segments bar, and the
 * artifacts and references lists.
 *
 * Every function receives the app instance as `this` and reads its summary
 * state fields (`_summaryDoneCollapsed`, `_summarySessionId`,
 * `_summaryCtxDetail`) plus its shared helpers (escaping) from it.
 */
import { getState, subscribe, openRoutedLink } from "./core/state.js";
import { t, onLocaleChange } from "./features/i18n.js";
import { CONNECTOR_ICON, lucideIcon, emptyState, spinnerHtml } from "./ui/primitives.js";
import { getFileIcon } from "./features/files.js";
import { refDedupeKey, stripRefTypePrefix, truncateRefText, extractRefUrl } from "./app.js";
import { isOrchestrationToolCall } from "./chat/chat_tool_display.js";

export function bindSummaryPanelImpl(this: any): void {
  const panel = document.getElementById("summary-panel");
  if (!panel) return;

  // Document-level DELEGATED handling instead of per-element listeners: the
  // toggle button and the panel are looked up on every click, so neither can
  // go stale between bind time and user input. A captured node that gets
  // re-created in that window silently swallows clicks -- the toggle looks
  // painted but the first click does nothing and a second one is required.
  document.addEventListener("click", (e) => {
    const btn = document.getElementById("btn-summary-panel");
    const target = e.target as Node | null;
    if (!btn || !target) return;

    // "View all" link → open review tab in sidebar
    if ((target as HTMLElement).closest?.("#summary-view-all")) {
      e.preventDefault();
      this.closeSummaryPanel();
      const st = getState();
      const first = st.artifacts?.[0];
      if (st.workspaceMode === "workspace") {
        this.sessionInner.showReviewTab("", undefined);
      } else {
        this.sessionInner.showReviewTab(first?.path || "", first || undefined);
      }
      return;
    }

    // Context ring button: opens the panel straight into the context
    // detail page; clicking
    // again folds it away. The ring itself is a live usage dial — see
    // renderContextRing.
    const ring = document.getElementById("btn-context-ring");
    if (ring?.contains(target)) {
      e.stopPropagation();
      if (this.isSummaryPanelOpen() && this._summaryCtxDetail) {
        this.closeSummaryPanel();
      } else {
        this.showSummaryPanel();
        // The ring, not the summary button, owns the context page: flip
        // the detail flag after showSummaryPanel's reset and re-render.
        this._summaryCtxDetail = true;
        document.getElementById("btn-summary-panel")?.classList.remove("active");
        this.renderSummaryPanel();
      }
      return;
    }

    if (btn.contains(target)) {
      e.stopPropagation();
      // Stacked view open → close. Context page open → drop back to the
      // stacked view (the ring owns closing the context page).
      if (this.isSummaryPanelOpen() && !this._summaryCtxDetail) this.closeSummaryPanel();
      else this.showSummaryPanel();
      return;
    }

    // Close panel on outside click
    if (this.isSummaryPanelOpen() && !panel.contains(target)) {
      this.closeSummaryPanel();
    }
  });

  document.addEventListener("keydown", (e) => {
    if ((e as KeyboardEvent).key !== "Escape") return;
    if (this.isSummaryPanelOpen()) this.closeSummaryPanel();
  });

  // Re-render when state changes
  onLocaleChange(() => {
    if (this.isSummaryPanelOpen()) this.renderSummaryPanel();
  });

  subscribe(() => {
    const st = getState();
    // The session-bar ring is always live — even with the panel closed.
    this.renderContextRing(st);
    // Session switched: the open panel belongs to the previous session's
    // context — close it instead of showing stale content. Reopening it
    // re-renders from the active session's snapshot.
    if (st.sessionId !== this._summarySessionId) {
      this._summarySessionId = st.sessionId;
      this._summaryCtxDetail = false;
      this.closeSummaryPanel();
      return;
    }
    if (this.isSummaryPanelOpen()) this.renderSummaryPanel();
  }, ["sessionId", "messages", "contextTokens", "contextWindow", "contextUsageBreakdown"]);
  // First paint of the ring for whatever state existed before binding.
  this.renderContextRing(getState());

  // Single delegated listener for the done-section collapse toggle.
  // Set up once during binding so re-renders (which overwrite innerHTML)
  // never accumulate duplicate handlers.
  const progressEl = document.getElementById("summary-progress-items");
  if (progressEl) {
    progressEl.addEventListener("click", (e) => {
      const header = (e.target as HTMLElement).closest(".sp-todo-done-header");
      if (!header) return;
      e.stopPropagation();
      const section = header.parentElement as HTMLElement | null;
      if (!section) return;
      const nowCollapsed = section.classList.toggle("collapsed");
      this._summaryDoneCollapsed = nowCollapsed;
    });
  }
}

/** Single source of truth for "is the panel showing" — the `.hidden` class
 *  on the live node. Every call site reads it through here so no path can
 *  disagree with another about the panel's visibility. */
export function isSummaryPanelOpenImpl(this: any): boolean {
  const panel = this.summaryPanel;
  return !!panel && !panel.classList.contains("hidden");
}

/** Reveal the panel and (re)render its content. Opening always lands on
 *  the stacked view: the context page is reached only through the
 *  session-bar ring, which re-asserts the detail flag right after this
 *  call — so no entry path can ever strand the panel on the context page. */
export function showSummaryPanelImpl(this: any): void {
  const panel = this.summaryPanel;
  if (!panel) return;
  panel.classList.remove("hidden");
  this._summaryCtxDetail = false;
  const btn = document.getElementById("btn-summary-panel");
  if (btn) btn.classList.add("active");
  this.renderSummaryPanel();
}

/** Force-open the summary panel (used when the model first creates todos). */
export function openSummaryPanelImpl(this: any): void {
  if (this.isSummaryPanelOpen()) return;
  this.showSummaryPanel();
}

/** Hide the summary panel. Called when the active session changes or the
 *  settings overlay opens — the panel must never outlive its session's
 *  context and keep showing stale content. */
export function closeSummaryPanelImpl(this: any): void {
  this.summaryPanel.classList.add("hidden");
  const btn = document.getElementById("btn-summary-panel");
  if (btn) btn.classList.remove("active");
}

export function renderSummaryPanelImpl(this: any): void {
  const st = getState();
  // Context detail mode: the context section takes over the whole card and
  // the stacked sections hide; the session-bar ring owns opening/closing.
  this.summaryPanel.classList.toggle("ctx-detail-mode", this._summaryCtxDetail);
  this.renderContextRing(st);
  this.renderSummaryContext(st);
  this.renderSummaryProgress(st);
  this.renderSummaryArtifacts(st);
  this.renderSummaryReferences(st);
  if (typeof (window as any).lucide !== "undefined") {
    // Scoped to the panel on purpose. An unscoped createIcons() re-creates
    // every [data-lucide] node in the document, including the toggle
    // button's own icon -- and lucide does that by replacing the node. This
    // render runs on every state change while the panel is open, so a
    // re-render landing between a mousedown and its mouseup swapped the icon
    // node out from under the pointer: the browser then dispatched `click`
    // on the icons' common ancestor instead of the button, so the button's
    // listener never ran and the first click did nothing. A second click
    // was needed because by then no re-render intervened. Never re-create
    // nodes outside the panel that owns them.
    (window as any).lucide.createIcons({ root: this.summaryPanel });
  }
}

/* ── Summary panel: context usage (section header + detail subpage) ── */

export function spFmtTokensImpl(this: any, n: number): string {
  if (n >= 1000000) return (n / 1000000).toFixed(1) + "M";
  if (n >= 1000) return (n / 1000).toFixed(1) + "K";
  return String(n);
}

/** The four display segments of the context composition, in order.
 *  Numbers come exclusively from the backend's per-request breakdown —
 *  the char-based gauge estimate is never shown as category data. */
export function spCtxSegmentsImpl(this: any, st: ReturnType<typeof getState>): Array<{ tokens: number; cls: string }> {
  const bd = st.contextUsageBreakdown;
  const tools = bd?.tools_tokens;
  return [
    { tokens: Math.max(0, bd?.system_prompt_tokens ?? 0), cls: "si-ctx-seg-system" },
    { tokens: Math.max(0, bd?.messages_tokens ?? 0), cls: "si-ctx-seg-messages" },
    { tokens: Math.max(0, tools?.total ?? 0), cls: "si-ctx-seg-tools" },
    { tokens: Math.max(0, bd?.skills_tokens ?? 0), cls: "si-ctx-seg-skills" },
  ];
}

export function spCtxBarHtmlImpl(this: any, st: ReturnType<typeof getState>): string {
  const segs = this.spCtxSegments(st);
  const base = st.contextWindow > 0
    ? st.contextWindow
    : (segs.reduce((s: number, x: { tokens: number }) => s + x.tokens, 0) || 1);
  return segs.map((seg: { tokens: number; cls: string }) => {
    const w = Math.max(0, Math.min(100, Math.round((seg.tokens / base) * 100)));
    return w > 0 ? `<span class="si-ctx-seg ${seg.cls}" style="width:${w}%"></span>` : "";
  }).join("");
}

/** The session-bar context ring: a real-time usage dial drawn in plain
 *  CSS (conic gradient disc + paper-colored hole). This method only feeds
 *  it the live fraction — `--ring-pct` 0..100. The dial updates on every
 *  context change, panel open or not. */
export function renderContextRingImpl(this: any, st: ReturnType<typeof getState>): void {
  const ring = document.querySelector<HTMLElement>("#btn-context-ring .ctx-ring");
  if (!ring) return;
  const bd = st.contextUsageBreakdown;
  // Prefer the backend breakdown, but a zero-total/absent breakdown must never
  // hide a counted usage fallback (otherwise the gauge looks empty while the
  // conversation plainly occupies context).
  const used = (bd && bd.total_tokens > 0 ? Math.max(0, bd.total_tokens) : 0)
    || Math.max(0, st.contextTokens || 0);
  const win = bd?.context_window && bd.context_window > 0 ? bd.context_window : (st.contextWindow || 0);
  const pct = win > 0 ? Math.max(0, Math.min(1, used / win)) : 0;
  ring.style.setProperty("--ring-pct", (pct * 100).toFixed(1));
  // Hover tooltip: "Context · 89.1K · 34%" — a live summary of the same
  // numbers the detail page shows, written to `data-tooltip` on every
  // update so the custom tooltip picks up the freshest value on hover.
  const btn = document.getElementById("btn-context-ring");
  if (btn) {
    const label = t("summary.context");
    const pctText = win > 0 ? ` · ${Math.round(pct * 100)}%` : "";
    btn.setAttribute("data-tooltip", used > 0 ? `${label} · ${this.spFmtTokens(used)}${pctText}` : label);
  }
}

/** Context section of the summary panel. The section header follows the
 *  exact progress/artifacts/references pattern (static in index.html,
 *  i18n-driven); the usage figure sits at its right end. The items area
 *  holds either the composition bar or the full detail subpage. */
export function renderSummaryContextImpl(this: any, st: ReturnType<typeof getState>): void {
  const el = document.getElementById("summary-context-items");
  const usageEl = document.getElementById("summary-context-usage");
  if (!el) return;
  const bd = st.contextUsageBreakdown;
  const used = (bd && bd.total_tokens > 0 ? Math.max(0, bd.total_tokens) : 0)
    || Math.max(0, st.contextTokens || 0);
  const win = bd?.context_window && bd.context_window > 0 ? bd.context_window : (st.contextWindow || 0);

  if (usageEl) {
    if (used > 0) {
      usageEl.classList.remove("is-empty");
      usageEl.innerHTML = `${this.esc(this.spFmtTokens(used))}${win > 0 ? " / " + this.esc(this.spFmtTokens(win)) : ""}${lucideIcon("chevron-right", "lucide lucide-xs")}`;
    } else {
      usageEl.classList.add("is-empty");
      usageEl.innerHTML = `${lucideIcon("chevron-right", "lucide lucide-xs")}`;
    }
  }

  if (this._summaryCtxDetail) {
    el.innerHTML = this.renderSummaryContextDetail(st, used, win);
    return;
  }

  // Collapsed section view: the header line alone (title left, usage +
  // chevron right). The composition bar belongs to the detail page only.
  el.innerHTML = "";
}

/** Full context-usage composition page shown inside the summary card. */
export function renderSummaryContextDetailImpl(this: any, st: ReturnType<typeof getState>, used: number, win: number): string {
  // No back arrow: the context page is reached through the session-bar
  // ring button, and clicking the ring again folds the panel away.
  const header = `<div class="si-ctx-detail-header">
      <span class="si-ctx-detail-title">${t("summary.context")}</span>
    </div>`;

  const bd = st.contextUsageBreakdown;
  if (Math.max(0, used) <= 0) {
    // Without any counted usage there is nothing honest to draw: no bar,
    // no rows — the header plus a muted hint about when the composition
    // will appear (after the model has actually run a turn).
    return `${header}${emptyState("pie-chart", t("summary.contextEmpty"))}`;
  }
  // Stats line between the header and the composition bar: total
  // percentage on the left, exact usage on the right — never on the
  // title row itself.
  const pctTotal = win > 0 ? Math.round((Math.max(0, used) / win) * 100) : null;
  const stats = (pctTotal !== null && used > 0)
    ? `<div class="si-ctx-stats">
        <span class="si-ctx-stats-pct">${pctTotal}%</span>
        <span class="si-ctx-stats-usage">${this.esc(`${this.spFmtTokens(used)}${win > 0 ? " / " + this.spFmtTokens(win) : ""}`)}</span>
      </div>`
    : "";
  if (!bd) {
    // Usage is counted but no composition breakdown was reported. Show the
    // real total instead of the "nothing here" hint, and never draw invented
    // category rows.
    const usageOnlyStats = stats || `<div class="si-ctx-stats">
        <span class="si-ctx-stats-usage">${this.esc(this.spFmtTokens(used))}</span>
      </div>`;
    return `${header}${usageOnlyStats}`;
  }
  const barWrap = `<div class="si-ctx-bar-wrap si-ctx-bar-lg"><div class="si-ctx-bar">${this.spCtxBarHtml(st)}</div></div>`;

  const denom = win > 0 ? win : Math.max(1, bd.total_tokens);
  const pct = (n: number) => `${Math.round((Math.max(0, n) / denom) * 100)}%`;
  // Detail lines reuse the summary-panel row recipe verbatim (the
  // sp-artifact-item flex row): colour chip, plain label left, small
  // right-aligned percentage. Tools is a single row — its children
  // (builtin / sub-agents / MCP / plugins) are not shown at all.
  const row = (label: string, tokens: number, cls: string): string => `
    <div class="sp-artifact-item">
      <span class="si-ctx-dot ${cls}"></span>
      <span class="sp-artifact-name">${label}</span>
      <span class="sp-artifact-stats">
        <span class="si-ctx-pct">${pct(tokens)}</span>
      </span>
    </div>`;

  const tools = bd.tools_tokens || { total: 0, builtin: 0, mcp: 0, plugin: 0, subagents: 0 };
  const body = [
    row(t("sessionInner.ctxSystemPrompt"), bd.system_prompt_tokens, "si-ctx-seg-system"),
    row(t("sessionInner.ctxMessages"), bd.messages_tokens, "si-ctx-seg-messages"),
    row(t("sessionInner.ctxTools"), tools.total, "si-ctx-seg-tools"),
    row(t("sessionInner.ctxSkills"), bd.skills_tokens, "si-ctx-seg-skills"),
  ].join("");
  return `${header}${stats}${barWrap}<div class="si-ctx-rows">${body}</div>`;
}

export function renderSummaryProgressImpl(this: any, st: ReturnType<typeof getState>): void {
  const el = document.getElementById("summary-progress-items");
  if (!el) return;
  const items = st.planItems;
  if (!items || items.length === 0) {
    el.innerHTML = `<div style="padding:6px 0;font-size:12px;color:var(--text-muted)">${t("sessionInner.noProgress")}</div>`;
    return;
  }
  const active = items.filter((i: any) => i.status !== "done");
  const done = items.filter((i: any) => i.status === "done");
  const parts: string[] = [];
  const renderItem = (item: any) => {
    let cls = "sp-todo-item";
    let iconHtml = lucideIcon("circle", "lucide lucide-sm sp-todo-icon");
    if (item.status === "done") { cls += " sp-todo-done"; iconHtml = lucideIcon("check-circle-2", "lucide lucide-sm sp-todo-icon"); }
    else if (item.status === "active") { iconHtml = spinnerHtml("sp-todo-icon"); }
    else { cls += " sp-todo-pending"; }
    return `<div class="${cls}">
      ${iconHtml}
      <span class="sp-todo-text">${this.esc(item.text)}</span>
    </div>`;
  };
  active.slice(0, 8).forEach((i: any) => parts.push(renderItem(i)));
  if (done.length > 0) {
    // Auto-collapse once there are a few items, but remember the user's
    // own toggle so a later completion re-render does not re-collapse a
    // section the user just expanded.
    const collapsed = this._summaryDoneCollapsed ?? done.length > 2;
    parts.push(`<div class="sp-todo-done-section${collapsed ? " collapsed" : ""}">
      <div class="sp-todo-done-header">
        ${lucideIcon("check-circle-2", "lucide lucide-sm sp-todo-done-icon")}
        <span class="sp-todo-done-label">${t("sessionInner.doneItems", { count: done.length })}</span>
        ${lucideIcon("chevron-down", "lucide lucide-sm sp-todo-chevron")}
      </div>
      <div class="sp-todo-done-body"><div class="ea-collapse-inner">${done.slice(0, 8).map(renderItem).join("")}</div></div>
    </div>`);
  }
  el.innerHTML = parts.join("");
  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: el });
  }
}

export function renderSummaryArtifactsImpl(this: any, st: ReturnType<typeof getState>): void {
  const el = document.getElementById("summary-artifacts-items");
  if (!el) return;
  const viewAll = document.getElementById("summary-view-all");
  const artifacts = st.artifacts;
  if (!artifacts || artifacts.length === 0) {
    if (viewAll) viewAll.classList.add("hidden");
    el.innerHTML = `<div style="padding:6px 0;font-size:12px;color:var(--text-muted)">${t("sessionInner.noArtifacts")}</div>`;
    return;
  }
  if (viewAll) viewAll.classList.remove("hidden");
  el.innerHTML = artifacts.slice(0, 6).map((a: any) => {
    const iconSrc = getFileIcon(a.name);
    const adds = a.diff_text ? (a.diff_text.match(/^\+/gm) || []).length : 0;
    const dels = a.diff_text ? (a.diff_text.match(/^-/gm) || []).length : 0;
    return `<div class="sp-artifact-item">
      <img src="${iconSrc}" class="sp-artifact-icon icon" style="width:14px;height:14px">
      <span class="sp-artifact-name">${this.esc(a.name)}</span>
      <span class="sp-artifact-stats">
        <span class="si-diff-add">+${adds}</span>
        <span class="si-diff-remove">-${dels}</span>
      </span>
      <a class="sp-artifact-review" href="#" data-path="${this.esc(a.path)}">
        ${lucideIcon("eye", "lucide lucide-xs")}
      </a>
    </div>`;
  }).join("");
  el.querySelectorAll(".sp-artifact-review").forEach((link) => {
    link.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const path = (link as HTMLElement).dataset.path!;
      this.closeSummaryPanel();
      if (this.chat.onViewChanges) this.chat.onViewChanges(path);
    });
  });
}

export function renderSummaryReferencesImpl(this: any, st: ReturnType<typeof getState>): void {
  const el = document.getElementById("summary-references-items");
  if (!el) return;
  const refs = st.references || [];
  const orchCount = st.messages.reduce((n: number, m: any) => n + (m.toolCalls || []).filter((tc: any) => isOrchestrationToolCall(tc)).length, 0);
  const orchEntry = `<div class="sp-ref-item sp-ref-item-action orchestration-ref-entry" data-open-orchestration>
    ${lucideIcon("workflow", "lucide lucide-xs")}
    <span class="sp-ref-item-text sp-ref-link">${this.esc(t("sessionInner.fromSubAgents") || "Sub-agents in this session")}</span>
    ${orchCount > 0 ? `<span class="orchestration-ref-count">${orchCount}</span>` : ""}
  </div>`;
  if (refs.length === 0) {
    el.innerHTML = `<div style="padding:6px 0;font-size:12px;color:var(--text-muted)">${t("sessionInner.noRefs")}</div>${orchEntry}`;
    el.querySelector<HTMLElement>("[data-open-orchestration]")?.addEventListener("click", (e) => {
      e.stopPropagation();
      this.closeSummaryPanel();
      (window as any).__openOrchestrationSidebar?.();
    });
    return;
  }

  // Low-value reference tools that should not clutter the panel:
  //  - memory_search: the summary is just a search query string; the
  //    actual results live in the chat transcript, not behind this row.
  //  - memory_delete: the target file no longer exists, so the row
  //    cannot be opened and only misleads the user.
  const LOW_VALUE_REF_TOOLS = new Set(["memory_search", "memory_delete"]);

  // De-duplicate across the ENTIRE session history (not just the last
  // 12) so that removing noise above doesn't let stale duplicates
  // slip back into the visible window.  Memory-file references
  // collapse onto their normalized file name so create/read/update on
  // the same memory all render as a single row; web-fetch URLs
  // normalize away protocol/www/trailing-slash differences; web-search
  // and memory-search queries collapse on whitespace-normalized text;
  // MCP calls collapse onto the tool name.
  const seen = new Set<string>();
  const unique: any[] = [];
  for (const r of refs) {
    const toolLc = (r.tool || "").toLowerCase();
    if (LOW_VALUE_REF_TOOLS.has(toolLc)) continue;
    const key = refDedupeKey(r);
    if (seen.has(key)) continue;
    seen.add(key);
    unique.push(r);
  }
  const shown = unique.slice(-12).reverse();

  const groups: { label: string; icon: string; refs: any[] }[] = [
    { label: t("sessionInner.referencesWeb") || "Web", icon: "globe", refs: [] },
    { label: t("sessionInner.referencesMemory") || "Memory", icon: "brain", refs: [] },
    { label: t("sessionInner.referencesMcp") || "MCP", icon: CONNECTOR_ICON, refs: [] },
  ];
  for (const r of shown) {
    const tl = (r.tool || "").toLowerCase();
    if (tl.startsWith("mcp__")) {
      groups[2].refs.push(r);
    } else if (tl.includes("memory") || tl.includes("profile")) {
      groups[1].refs.push(r);
    } else {
      groups[0].refs.push(r);
    }
  }

  const renderItem = (r: any) => {
    const text = stripRefTypePrefix(r.tool, r.summary);
    const display = truncateRefText(text);
    // No per-row icon: the leading space is reserved via CSS padding so the
    // row text aligns with the group header's label above it.
    if (refDedupeKey(r).startsWith("memory:")) {
      const rawName = text.trim();
      const fileName = rawName.toLowerCase().endsWith(".md") ? rawName : `${rawName}.md`;
      return `<div class="sp-ref-item sp-ref-item-action" data-memory="${this.esc(fileName)}" title="${this.esc(r.summary)}">
        <span class="sp-ref-item-text sp-ref-link">${this.esc(display)}</span>
      </div>`;
    }
    // Try URL extraction for ALL non-memory references, not just
    // web_* tools — an MCP result or unknown tool may legitimately
    // carry a URL in its summary, and it should be clickable.
    const url = extractRefUrl(r.summary);
    if (url) {
      return `<div class="sp-ref-item">
        <span class="sp-ref-item-text"><a class="sp-ref-link" href="${this.esc(url)}" title="${this.esc(r.summary)}">${this.esc(display)}</a></span>
      </div>`;
    }
    return `<div class="sp-ref-item">
      <span class="sp-ref-item-text" title="${this.esc(r.summary)}">${this.esc(display)}</span>
    </div>`;
  };

  const parts: string[] = [];
  for (const g of groups) {
    if (g.refs.length === 0) continue;
    const allHtml = g.refs.map(renderItem).join("");
    const groupKey = `${g.label}`;
    const isCollapsed = this._refCollapsedState.get(groupKey) !== false;

    parts.push(`<div class="${isCollapsed ? "collapsed" : ""}" data-ref-group="${groupKey}">
      <div class="sp-ref-header" data-ref-group="${groupKey}">
        ${lucideIcon(g.icon, "lucide lucide-sm sp-ref-header-icon")}
        <span class="sp-ref-header-label">${g.label}</span>
        ${lucideIcon("chevron-down", "lucide lucide-sm sp-ref-chevron")}
      </div>
      <div class="sp-ref-body"><div class="ea-collapse-inner">${allHtml}</div></div>
    </div>`);
  }

  parts.push(orchEntry);
  el.innerHTML = parts.join("");

  el.querySelector<HTMLElement>("[data-open-orchestration]")?.addEventListener("click", (e) => {
    e.stopPropagation();
    this.closeSummaryPanel();
    (window as any).__openOrchestrationSidebar?.();
  });

  // Interactive reference rows: URL links open in the external browser,
  // memory rows jump to the Firmiana settings panel with the file's detail
  // dialog open.
  el.querySelectorAll<HTMLAnchorElement>("a.sp-ref-link[href]").forEach((a) => {
    a.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const href = a.getAttribute("href") || "";
      if (href) openRoutedLink(href);
    });
  });
  el.querySelectorAll<HTMLElement>(".sp-ref-item-action[data-memory]").forEach((row) => {
    row.addEventListener("click", (e) => {
      e.stopPropagation();
      this.closeSummaryPanel();
      const mem = row.dataset.memory || "";
      if (mem) this.settings.openFirmianaMemoryDetail(mem);
    });
  });

  // Attach event listeners for toggle
  el.querySelectorAll<HTMLElement>(".sp-ref-header").forEach((header) => {
    const groupKey = header.dataset.refGroup || "";
    header.addEventListener("click", () => {
      const groupEl = header.parentElement as HTMLElement;
      if (!groupEl) return;
      const wasCollapsed = groupEl.classList.contains("collapsed");
      groupEl.classList.toggle("collapsed");
      this._refCollapsedState.set(groupKey, !wasCollapsed);
    });
  });

  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: el });
  }
}
