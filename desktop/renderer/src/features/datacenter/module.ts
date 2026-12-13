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
 * A module's page. Two shapes:
 *
 * - Run log is the run-log table itself — the same view the Encre Agent
 *   Desktop `logs` page mounts (`ui/log_view.ts`), embedded here rather than
 *   reimplemented, so both surfaces stay one component.
 * - every other module is a record table built by `list.ts::buildList` from
 *   the rows core sends, paged, and narrowed by the filter dropdown below.
 *
 * Narrowing is a match, not a search: the automation history's "All tasks"
 * pattern. The registry names one column per module (`ModuleMeta.filter`),
 * its distinct values become the options, and picking one keeps the rows
 * whose value equals it. There is no free-text box, and the dropdown is the
 * app's shared control (`ui/dropdown.ts`) rather than a data-center copy.
 *
 * When there is nothing to show, the page renders the app's centered empty
 * state and no table at all — a header over nothing is not an empty state.
 *
 * The breadcrumb is three levels deep (Data Center / Browser / Cookies) and every
 * level is clickable.
 */

import { t } from "../i18n.js";
import { emptyState, lucideIcon } from "../../ui/primitives.js";
import { renderCrumbs } from "../../ui/crumbs.js";
import { bindDropdownImpl, renderDropdownImpl, type DropdownOption } from "../../ui/dropdown.js";
import { mountLogView, type LogViewHandle } from "../../ui/log_view.js";
import { buildList, buildPager, escapeAttr, escapeHtml } from "./list.js";
import { buildSessionList, channelLabel } from "./sessions.js";
import { MODULES, categoryById } from "./registry.js";
import type { ColumnDef, DataProvider, ModuleRows, Row } from "./types.js";

export interface ModulePageOptions {
  provider: DataProvider;
  categoryId: string;
  moduleId: string;
  /** Breadcrumb category level — back to the module list. */
  onBack(): void;
  /** Breadcrumb root — back to the home page. */
  onRoot(): void;
  /** Open one record's detail page — the sessions module's trace view.
   *  Other modules have no drill-in yet and never call it. */
  onOpenSession(sid: string): void;
  /** Open a workspace's conversation in the SESSIONS module's trace view.
   *  Only the workspaces module calls it: its second level lists that
   *  workspace's conversations, and clicking one must land in the same
   *  trace page the sessions module opens, with the sessions breadcrumb. */
  onOpenWorkspaceSession?(sid: string): void;
}

/** Records shown per page. */
const PAGE_SIZE = 50;

/** DOM ids of this page's filter dropdown, per `renderDropdownImpl`'s scheme. */
const FILTER_ID = "datacenter-filter";

/** Trailing action column a URL-bearing table gets, appended at render time
 *  so the record shape core sends stays the single source of truth. */
const urlActionCol: ColumnDef = {
  k: "__action",
  labelKey: "settings.actions",
  t: "html",
  w: "action",
};

/** The registry's columns, plus the open-in-window cell URL tables need. */
function columnsFor(metaColumns: ColumnDef[]): ColumnDef[] {
  return metaColumns.some((c) => c.k === "url") ? [...metaColumns, urlActionCol] : metaColumns;
}

export class ModulePage {
  readonly root: HTMLElement;
  readonly categoryId: string;
  readonly moduleId: string;
  private readonly opts: ModulePageOptions;
  private data: ModuleRows | null = null;
  /** Selected filter value; "" means All. */
  private filter = "";
  private page = 1;
  private logView: LogViewHandle | null = null;
  /** The workspace currently drilled into (workspaces module only). When
   *  set, the page shows that workspace's conversations as its second
   *  level; the first level is the workspace list itself. */
  private wsDrill: Row | null = null;

  constructor(parent: HTMLElement, opts: ModulePageOptions) {
    this.opts = opts;
    this.categoryId = opts.categoryId;
    this.moduleId = opts.moduleId;
    this.root = document.createElement("div");
    this.root.className = "dc-page";
    parent.appendChild(this.root);
    this.renderSkeleton();

    // Session rows drill into the read-only trace page. One delegated
    // listener on the persistent shell: the list's innerHTML swaps below
    // never remove it, so no repaint can accumulate duplicates.
    if (opts.moduleId === "sessions") {
      this.root.addEventListener("click", (e) => {
        const row = (e.target as HTMLElement).closest(".dc-sess-row") as HTMLElement | null;
        const sid = row?.dataset.sid;
        if (sid) this.opts.onOpenSession(sid);
      });
    }

    // Workspaces drill twice: a workspace row expands into the second level
    // (that workspace's conversations, matched by exact workspace path),
    // and a conversation row there jumps into the sessions module's trace
    // page -- the same surface, not a third copy of it.
    if (opts.moduleId === "workspaces") {
      this.root.addEventListener("click", (e) => {
        const row = (e.target as HTMLElement).closest(".dc-sess-row") as HTMLElement | null;
        if (!row) return;
        if (this.wsDrill) {
          const sid = row.dataset.sid;
          if (sid) this.opts.onOpenWorkspaceSession?.(sid);
          return;
        }
        const ws = this.data?.rows.find((r) => String(r.id ?? "") === row.dataset.sid) ?? null;
        if (ws) void this.enterWorkspace(ws);
      });
    }

    // The run log is a live file the main process already parses and polls;
    // there is no record reader for it and there never needs to be one.
    if (opts.moduleId === "runlog") {
      this.logView = mountLogView(this.slot());
      return;
    }

    void this.opts.provider.fetchRows(opts.moduleId).then((data) => {
      this.data = data;
      this.renderFilter();
      this.renderBody();
    });
  }

  /** Release the page's listeners, timer and DOM. */
  destroy(): void {
    this.logView?.destroy();
    this.logView = null;
    this.root.remove();
  }

  private slot(): HTMLElement {
    return this.root.querySelector<HTMLElement>(".dc-mod-content") as HTMLElement;
  }

  private get meta() {
    return MODULES[this.opts.moduleId];
  }

  /** The column the filter matches on, when the module declares one. */
  private get filterKey(): string | null {
    const key = this.meta?.filter;
    if (!key || !this.meta?.columns?.some((c) => c.k === key)) return null;
    return key;
  }

  /** Static shell: breadcrumb bar (+ count and filter) + body slot. */
  private renderSkeleton(): void {
    const cat = categoryById(this.opts.categoryId);
    const meta = this.meta;
    // The run-log view brings its own header, batching and refresh, so the
    // table's count and filter would only sit there doing nothing.
    const isLog = this.opts.moduleId === "runlog";
    const bar = isLog
      ? ""
      : (this.filterKey ? `<span class="dc-filter-slot" id="${FILTER_ID}-slot"></span>` : "");
    this.root.innerHTML = `
      <div class="dc-page-bar">
        <div class="dc-crumb-slot"></div>
        ${bar}
      </div>
      <div class="dc-page-body">
        <div class="dc-mod-content"></div>
      </div>`;

    this.renderTrail();

  }

  /** The breadcrumb trail. Three levels for a plain module; the workspaces
   *  module gains a fourth (the drilled-into workspace) whose parent level
   *  walks back to the workspace list. */
  private crumbTrail(): { label: string; onActivate?: () => void }[] {
    const cat = categoryById(this.opts.categoryId);
    const meta = this.meta;
    const trail = [
      { label: t("settings.dataCenter"), onActivate: () => this.opts.onRoot() },
      { label: cat ? t(cat.nameKey) : "", onActivate: () => this.opts.onBack() },
      { label: meta ? t(meta.labelKey) : "", onActivate: this.wsDrill ? () => this.exitWorkspace() : undefined },
    ];
    if (this.wsDrill) {
      trail.push({ label: String(this.wsDrill.name ?? ""), onActivate: undefined });
    }
    return trail;
  }

  private renderTrail(): void {
    renderCrumbs(this.root.querySelector(".dc-crumb-slot") as HTMLElement, this.crumbTrail());
  }

  /** Second level of the workspaces module: that workspace's conversations.
   *  Matched by the registry's exact workspace path -- display names can
   *  repeat, paths cannot. */
  private async enterWorkspace(ws: Row): Promise<void> {
    this.wsDrill = ws;
    this.renderTrail();
    const slot = this.slot();
    const sessions = await this.opts.provider.fetchRows("sessions");
    // The drill-in can be exited while the fetch is in flight; only paint
    // if this workspace is still the one on screen.
    if (!this.wsDrill || this.wsDrill !== ws) return;
    const path = String(ws.path ?? "");
    const mine = sessions.rows.filter((r) => String(r.ws_path ?? "") === path);
    if (!mine.length) {
      slot.innerHTML = emptyState("inbox", escapeHtml(t("datacenter.statEmpty")));
      this.refreshIcons();
      return;
    }
    slot.innerHTML = buildSessionList(mine, "message-square");
    this.refreshIcons();
  }

  /** Back from the drill-in to the workspace list, crumbs included. */
  private exitWorkspace(): void {
    this.wsDrill = null;
    this.renderTrail();
    this.renderBody();
  }

  /**
   * Build the filter from the values the store actually holds, through the
   * app's shared dropdown. A column with one distinct value has nothing to
   * choose between, so the control is left out rather than shown disabled.
   */
  private renderFilter(): void {
    const key = this.filterKey;
    const slot = this.root.querySelector<HTMLElement>(".dc-filter-slot");
    if (!key || !slot || !this.data) return;

    const counts = new Map<string, number>();
    for (const row of this.data.rows) {
      const value = String(row[key] ?? "").trim();
      if (!value) continue;
      counts.set(value, (counts.get(value) ?? 0) + 1);
    }
    if (counts.size <= 1) {
      slot.innerHTML = "";
      return;
    }

    const options: DropdownOption[] = [
      { id: "", label: t("datacenter.filterAll") },
      ...[...counts.keys()]
        .sort((a, b) => (counts.get(b)! - counts.get(a)!) || a.localeCompare(b))
        .map((value) => ({ id: value, label: key === "channel" ? channelLabel(value) : value })),
    ];

    const onChange = (val: string): void => {
      this.filter = val;
      this.page = 1;
      this.renderBody();
    };

    slot.innerHTML = renderDropdownImpl(FILTER_ID, options, this.filter, onChange);
    bindDropdownImpl(FILTER_ID, onChange);
    this.refreshIcons();
  }

  private filtered(): Row[] {
    if (!this.data) return [];
    const key = this.filterKey;
    if (!key || !this.filter) return this.data.rows;
    return this.data.rows.filter((r) => String(r[key] ?? "").trim() === this.filter);
  }

  /** Table, or the centered empty state when there are no rows to show. */
  private renderBody(): void {
    const meta = this.meta;
    const data = this.data;
    if (!meta?.columns || !data) {
      this.paintEmpty();
      return;
    }

    const rows = this.filtered();
    if (!rows.length) {
      this.paintEmpty();
      return;
    }
    // Conversations and workspaces are both records-with-identity, not
    // key/value rows: both render the same single-line list (`sessions.ts`),
    // workspaces with a folder glyph. Only the channel filter stays from the
    // generic table path.
    if (this.opts.moduleId === "sessions" || this.opts.moduleId === "workspaces") {
      const icon = this.opts.moduleId === "workspaces" ? "folder" : "message-square";
      this.renderPaged(rows, (rs) => buildSessionList(rs, icon));
      return;
    }
    this.renderPaged(rows, (rs) => this.tableHtml(rs));
  }

  /**
   * The app's shared centered empty state (`market`, `agents`, `search` all
   * use it): one icon, one line, and no table underneath -- a header over
   * nothing is not an empty state. Every module shows the same one.
   */
  private paintEmpty(): void {
    this.slot().innerHTML = emptyState("inbox", escapeHtml(t("datacenter.statEmpty")));
    this.refreshIcons();
  }

  /** The generic record table's body: the shared list plus the URL action
   *  cells URL-bearing tables need. */
  private tableHtml(rows: Row[]): string {
    const meta = this.meta;
    if (!meta?.columns) return "";
    const columns = columnsFor(meta.columns);
    const withActions = columns.some((c) => c.k === "__action");
    return buildList({
      columns,
      rows: rows.map((row) => {
        if (!withActions) return row;
        const url = String(row.url ?? "");
        const cell = url
          ? `<button class="btn-icon" data-action="open-url" data-url="${escapeAttr(url)}" data-tooltip="${escapeAttr(t("settings.openInBrowser"))}">${lucideIcon("arrow-up-right")}</button>`
          : "";
        return { ...row, __action: cell };
      }),
    });
  }

  /** Shared paging shell: slices one page, wraps the caller's body html,
   *  appends the pager and the truncation note. Page over everything core
   *  sent -- a long store is read a page at a time, not cut off after an
   *  arbitrary number of rows. */
  private renderPaged(rows: Row[], body: (pageRows: Row[]) => string): void {
    const data = this.data;
    if (!data) return;

    const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
    if (this.page > pages) this.page = pages;
    if (this.page < 1) this.page = 1;
    const start = (this.page - 1) * PAGE_SIZE;

    // Core caps what it sends (_MAX_ROWS); say so rather than let the last
    // page look short for no reason.
    const omitted = data.truncated ? data.total - data.rows.length : 0;
    const note = omitted > 0
      ? `<div class="dc-grid-note">${escapeHtml(t("datacenter.statMore", { n: String(omitted) }))}</div>`
      : "";

    this.slot().innerHTML = `<div class="dc-list-wrap">${body(rows.slice(start, start + PAGE_SIZE))}${buildPager(this.page, pages)}${note}</div>`;

    this.refreshIcons();
    this.bindUrlActions(this.slot());
    this.bindPager(this.slot());
  }

  /** Pager clicks change the page and repaint the table in place. */
  private bindPager(scope: HTMLElement): void {
    scope.querySelectorAll<HTMLElement>("[data-page]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-page");
        const rows = this.filtered();
        const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
        const next = target === "prev" ? this.page - 1 : target === "next" ? this.page + 1 : this.page;
        if (next < 1 || next > pages || next === this.page) return;
        this.page = next;
        this.renderBody();
        this.root.querySelector(".dc-page-body")?.scrollTo({ top: 0 });
      });
    });
  }

  /** Re-render lucide icons added by this page's render pass. */
  private refreshIcons(): void {
    const lucide = (window as unknown as { lucide?: { createIcons?: (o: { root: HTMLElement }) => void } }).lucide;
    lucide?.createIcons?.({ root: this.root });
  }

  /** Delegate clicks on the `arrow-up-right` cells to the ESD child window. */
  private bindUrlActions(scope: HTMLElement): void {
    scope.querySelectorAll<HTMLElement>("[data-action='open-url']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const url = btn.getAttribute("data-url") || "";
        if (!url) return;
        const api = (window as unknown as { electronAPI?: { openChildWindow?: (u: string, label: string) => void } }).electronAPI;
        void api?.openChildWindow?.(url, url);
      });
    });
  }
}
