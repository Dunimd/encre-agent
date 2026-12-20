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
 * The run-log viewer: the table the Encre Agent Desktop `logs` page renders,
 * extracted so the data center's run-log module can show the *same* view
 * instead of a second copy of it.
 *
 * It owns its subtree inside the host element and hands back `destroy()`,
 * because a data-center module page mounts and tears this down on every
 * navigation — the document-level listeners and the refresh poll must not
 * outlive the view they belong to.
 *
 * Log lines come from the main process (`electronAPI.getLogs`), which reads
 * and parses `encre.log` itself; batches of 500 are appended as the body
 * scrolls, and a 5s size poll reloads from the top when the file changes.
 */

import { t } from "../features/i18n.js";
import { EALoader } from "../features/ealoader.js";
import { pluginMenuSpecs } from "../features/plugin_contributions.js";
import {
  clearContextTargets,
  renderContextMenuItems,
  showContextMenu,
} from "./context-menu.js";
import { hideAnimated } from "./animate.js";
import { escapeAttr as esc } from "../core/text.js";
import { emptyState as emptyStateHtml } from "./primitives.js";
import { renderDropdownImpl, bindDropdownImpl, type DropdownOption } from "./dropdown.js";
import { mountDateRange, type DateRange, type DateRangeHandle } from "./date_range.js";

/** One parsed log line, as the main process returns it. */
interface LogEntry {
  timestamp: string;
  level: string;
  source: string;
  message: string;
}

const BATCH = 500;
const REFRESH_MS = 5000;

function paintIcons(root: HTMLElement): void {
  const lucide = (window as unknown as { lucide?: { createIcons?: (o: { root: HTMLElement }) => void } }).lucide;
  lucide?.createIcons?.({ root });
}

export interface LogViewHandle {
  destroy(): void;
}

/** Mount options. */
export interface LogViewOptions {
  /**
   * Draw the filter toolbar above the table: a level dropdown, a source
   * dropdown and the shared date range. The data center's run-log module
   * turns it on -- the Settings logs page shows the raw file and keeps the
   * table alone.
   */
  toolbar?: boolean;
}

/** The three dropdown ids the toolbar owns (one instance per mount). */
const LEVEL_ID = "log-filter-level";
const SOURCE_ID = "log-filter-source";
const RANGE_ID = "log-filter-range";

export function mountLogView(host: HTMLElement, opts: LogViewOptions = {}): LogViewHandle {
  const toolbar = opts.toolbar === true;
  host.innerHTML = `
    <div class="log-view">
      ${toolbar ? `<div class="log-toolbar">
        <span class="log-toolbar-slot" id="${LEVEL_ID}-slot"></span>
        <span class="log-toolbar-slot" id="${SOURCE_ID}-slot"></span>
        <span class="log-toolbar-slot" id="${RANGE_ID}-slot"></span>
      </div>` : ""}
      <div class="log-table">
        <div class="log-table-body">
          <div class="log-table-header">
            <div class="log-cell log-cell-ts">${t("settings.aboutLogTimestamp")}</div>
            <div class="log-cell log-cell-lvl">${t("settings.aboutLogLevel")}</div>
            <div class="log-cell log-cell-src">${t("settings.aboutLogSource")}</div>
            <div class="log-cell log-cell-msg">${t("settings.aboutLogMessage")}</div>
          </div>
          <div class="log-rows"></div>
        </div>
      </div>
    </div>
    <div class="context-menu hidden"></div>`;
  paintIcons(host);

  const tableEl = host.querySelector<HTMLElement>(".log-table");
  const scrollEl = host.querySelector<HTMLElement>(".log-table-body");
  const bodyEl = host.querySelector<HTMLElement>(".log-rows");
  const ctxMenu = host.querySelector<HTMLElement>(".context-menu");
  if (!tableEl || !scrollEl || !bodyEl || !ctxMenu) return { destroy(): void {} };
  // Branded loading state while the first batch is read.
  EALoader.mountCentered(bodyEl);

  let allEntries: LogEntry[] = [];
  let destroyed = false;

  // ── Filters (toolbar only) ─────────────────────────────────────────
  // The table is the raw batch; the toolbar narrows what is painted without
  // touching what was loaded, so clearing a filter never costs a reload.
  let levelFilter = "";
  let sourceFilter = "";
  let range: DateRange = { from: "", to: "" };
  let optionKey = "";

  /** The entries the table shows right now. */
  const visible = (): LogEntry[] => allEntries.filter((e) => {
    if (levelFilter && e.level !== levelFilter) return false;
    if (sourceFilter && e.source !== sourceFilter) return false;
    // Timestamps arrive as local `YYYY-MM-DD HH:MM:SS,mmm`, so the day key is
    // the first ten characters -- no parsing, no timezone drift.
    const day = e.timestamp.slice(0, 10);
    if (range.from && day < range.from) return false;
    if (range.to && day > range.to) return false;
    return true;
  });

  const emptyState = (): void => {
    tableEl!.classList.add("is-empty");
    bodyEl!.innerHTML = emptyStateHtml("scroll-text", t("settings.aboutLogNoLogs"));
    paintIcons(bodyEl!);
  };

  const render = (): void => {
    hideAnimated(ctxMenu);
    // The first render replaces the initial loading state.
    EALoader.destroyMounted(bodyEl!);
    if (allEntries.length === 0) {
      emptyState();
      return;
    }
    const shown = visible();
    if (shown.length === 0) {
      // Lines were loaded, the filters hide them all: say so rather than
      // claim the file is empty.
      tableEl!.classList.add("is-empty");
      bodyEl!.innerHTML = emptyStateHtml("filter", t("datacenter.statEmpty"));
      paintIcons(bodyEl!);
      return;
    }
    tableEl!.classList.remove("is-empty");
    bodyEl!.innerHTML = shown.map((e) => {
      const levelClass = "log-lvl-" + e.level.toLowerCase();
      const ts = e.timestamp.replace(/,\d{3}$/, "");
      return `<div class="log-row">
        <div class="log-cell log-cell-ts">${ts}</div>
        <div class="log-cell log-cell-lvl"><span class="log-level-badge ${levelClass}">${e.level}</span></div>
        <div class="log-cell log-cell-src">${esc(e.source)}</div>
        <div class="log-cell log-cell-msg"><span class="log-msg-text">${esc(e.message)}</span></div>
      </div>`;
    }).join("");
  };

  /**
   * Rebuild the toolbar from what has been loaded so far. The option sets only
   * change when the file does, so the dropdowns are rebuilt only then -- an
   * open dropdown must survive a background reload.
   */
  let dateRange: DateRangeHandle | null = null;
  const syncToolbar = (): void => {
    if (!toolbar) return;
    const levels = [...new Set(allEntries.map((e) => e.level).filter(Boolean))].sort();
    const sources = [...new Set(allEntries.map((e) => e.source).filter(Boolean))].sort((a, b) => a.localeCompare(b));
    const key = `${levels.join("|")}::${sources.join("|")}`;
    if (key !== optionKey) {
      optionKey = key;
      const levelSlot = host.querySelector<HTMLElement>(`#${LEVEL_ID}-slot`);
      const sourceSlot = host.querySelector<HTMLElement>(`#${SOURCE_ID}-slot`);
      const levelOptions: DropdownOption[] = [
        { id: "", label: t("datacenter.filterAll") },
        ...levels.map((lv) => ({ id: lv, label: lv })),
      ];
      const sourceOptions: DropdownOption[] = [
        { id: "", label: t("datacenter.filterAll") },
        ...sources.map((s) => ({ id: s, label: s })),
      ];
      const onLevel = (val: string): void => {
        levelFilter = val;
        render();
      };
      const onSource = (val: string): void => {
        sourceFilter = val;
        render();
      };
      if (levelSlot) {
        levelSlot.innerHTML = renderDropdownImpl(LEVEL_ID, levelOptions, levelFilter, onLevel);
        bindDropdownImpl(LEVEL_ID, onLevel);
        paintIcons(levelSlot);
      }
      if (sourceSlot) {
        sourceSlot.innerHTML = renderDropdownImpl(SOURCE_ID, sourceOptions, sourceFilter, onSource);
        bindDropdownImpl(SOURCE_ID, onSource);
        paintIcons(sourceSlot);
      }
    }
    const rangeSlot = host.querySelector<HTMLElement>(`#${RANGE_ID}-slot`);
    if (rangeSlot && !dateRange) {
      dateRange = mountDateRange(rangeSlot, RANGE_ID, (next) => {
        range = next;
        render();
      });
    }
  };

  // ── Right-click: copy this row / copy everything ───────────────────
  const onCtx = (ev: MouseEvent): void => {
    if (destroyed) return;
    const row = (ev.target as HTMLElement).closest(".log-row");
    if (!row || !bodyEl!.contains(row)) return;
    const idx = Array.from(bodyEl!.querySelectorAll(".log-row")).indexOf(row);
    const entry = visible()[idx];
    if (!entry) return;
    const line = (e: LogEntry): string => `[${e.timestamp}] [${e.level}] ${e.source}: ${e.message}`;
    renderContextMenuItems(
      [
        {
          action: "copy-row",
          icon: "copy",
          label: t("settings.aboutLogCopyRow"),
          onClick: () => void navigator.clipboard.writeText(line(entry)).catch(() => {}),
        },
        {
          action: "copy-all",
          icon: "files",
          label: t("settings.aboutLogCopyAll"),
          onClick: () => void navigator.clipboard.writeText(visible().map(line).join("\n")).catch(() => {}),
        },
        ...pluginMenuSpecs("logs"),
      ],
      { container: ctxMenu },
    );
    // Keep the right-clicked row highlighted while the menu is open — hover
    // alone fades out as soon as the pointer moves onto the menu.
    showContextMenu(ctxMenu, ev.clientX, ev.clientY, { target: row as HTMLElement });
    ev.preventDefault();
  };
  const onDocClick = (): void => {
    if (destroyed) return;
    hideAnimated(ctxMenu);
    clearContextTargets();
  };
  document.addEventListener("contextmenu", onCtx);
  document.addEventListener("click", onDocClick, false);

  // ── Windowed loading + refresh poll ────────────────────────────────
  let loadedCount = 0;
  let total = 0;
  let loading = false;
  let poll: number | undefined;

  const api = (window as unknown as {
    electronAPI?: {
      getLogs?: (q: { offset: number; limit: number }) => Promise<{ entries: LogEntry[]; total: number }>;
      getLogFileInfo?: () => Promise<{ exists: boolean; size: number }>;
    };
  }).electronAPI;

  const loadMore = async (): Promise<void> => {
    if (!api?.getLogs || loading) return;
    if (total > 0 && loadedCount >= total) return;
    loading = true;
    try {
      const result = await api.getLogs({ offset: loadedCount, limit: BATCH });
      if (result.entries && result.entries.length > 0) {
        allEntries.push(...result.entries);
        loadedCount += result.entries.length;
        total = result.total;
        syncToolbar();
        render();
      }
    } catch {
      if (loadedCount === 0) emptyState();
    }
    loading = false;
  };

  void loadMore();

  const onScroll = (): void => {
    const scrollBottom = scrollEl!.scrollTop + scrollEl!.clientHeight;
    if (scrollBottom >= scrollEl!.scrollHeight - 200) void loadMore();
  };
  scrollEl.addEventListener("scroll", onScroll);

  if (api?.getLogFileInfo) {
    let lastSize = -1;
    poll = window.setInterval(async () => {
      if (destroyed) return;
      if (!document.body.contains(bodyEl)) {
        if (poll !== undefined) window.clearInterval(poll);
        return;
      }
      if (document.hidden || loading) return;
      try {
        const info = await api.getLogFileInfo!();
        if (!info.exists) return;
        if (lastSize >= 0 && info.size === lastSize) return;
        lastSize = info.size;
        // The file changed — reload from the top.
        loading = true;
        const result = await api.getLogs!({ offset: 0, limit: BATCH });
        if (result && result.entries) {
          allEntries = result.entries;
          loadedCount = result.entries.length;
          total = result.total;
          syncToolbar();
          render();
        }
        loading = false;
      } catch {
        loading = false;
      }
    }, REFRESH_MS);
  }

  return {
    destroy(): void {
      destroyed = true;
      document.removeEventListener("contextmenu", onCtx);
      document.removeEventListener("click", onDocClick, false);
      scrollEl.removeEventListener("scroll", onScroll);
      dateRange?.destroy();
      if (poll !== undefined) window.clearInterval(poll);
      host.textContent = "";
    },
  };
}
