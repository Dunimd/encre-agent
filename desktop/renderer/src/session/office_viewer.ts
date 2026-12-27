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
 * Office viewer shell: one Office 2026-style window for Word, Excel and Slides.
 *
 * The shell owns the shared chrome (`office/chrome.ts`) — ribbon with quick
 * actions, collapsible side rail with the live tool activity feed, find bar,
 * status bar with slide pager — and hands the document area to one of the
 * three real editors:
 *
 *   - `office/word.ts`  — WYSIWYG .docx editor (mammoth read, OOXML write);
 *   - `office/excel.ts` — live spreadsheet (SheetJS read + formula engine +
 *     in-package .xlsx write);
 *   - `office/pptx.ts`  — slide deck viewer/editor (pptx-to-html + in-package
 *     paragraph write).
 *
 * The bundled Office plugin tools (`document` / `spreadsheet` /
 * `presentation`) still stream into the activity rail when the agent uses
 * them; all in-window editing happens directly in the editors.
 */

import { lucideIcon } from "../ui/primitives.js";
import { safeCreateIcons } from "../core/ui_boundary.js";
import { t } from "../features/i18n.js";
import { showToast } from "../core/state.js";
import {
  buildFindBar,
  buildQuickActions,
  buildRibbon,
  buildStatusBar,
  el,
  iconBtn,
  type OfficeAppEnv,
  type OfficeAppHandle,
  type RibbonController,
  type RibbonPageSpec,
} from "./office/chrome.js";
import { mountExcel } from "./office/excel.js";
import { mountPptx } from "./office/pptx.js";
import { mountWord } from "./office/word.js";

export interface OfficeViewerOptions {
  /** Lowercased extension: doc/docx/xls/xlsx/ppt/pptx. */
  ext: string;
  buffer: ArrayBuffer;
  fileName: string;
  /** Absolute path on disk. Without it the viewer stays read-only: there is
   *  nothing it could truthfully save to or reveal. */
  filePath?: string;
  /** Fired whenever the unsaved-edits state flips, so the session tab can
   *  show the dot and guard closing like it does for unsaved code tabs. */
  onDirtyChange?: (dirty: boolean) => void;
}

export interface OfficeViewerHandle {
  root: HTMLElement;
  destroy: () => void;
}

function appForExt(ext: string): "word" | "excel" | "ppt" {
  if (ext === "doc" || ext === "docx") return "word";
  if (ext === "xls" || ext === "xlsx") return "excel";
  return "ppt";
}

interface FeedEntry {
  phase: "pending" | "running" | "done" | "error";
  tool: string;
  action: string;
  detail: string;
  result: string;
  error: string;
  startedAt: number;
}

export async function mountOfficeViewer(host: HTMLElement, opts: OfficeViewerOptions): Promise<OfficeViewerHandle> {
  const app = appForExt(opts.ext);

  const root = el("div", "si-office-app");
  root.dataset.app = app;

  const cleanups: Array<() => void> = [];
  const onCleanup = (fn: () => void) => cleanups.push(fn);

  /* Quick access actions (undo / redo / save / reveal) docked at the right of
     the ribbon tab row — Office 2026 shows no separate document title bar;
     the session tab strip already owns the file name. */
  const quick = buildQuickActions({ hasReveal: !!opts.filePath });

  /* Body: collapsible side rail (outline / activity feed) + document area. */
  const body = el("div", "si-office-body");
  const side = el("aside", "si-office-side");
  const content = el("div", "si-office-content");
  body.appendChild(side);
  body.appendChild(content);
  root.appendChild(body);

  /* PPT prev/next pager sits first in the status bar (not floating over the
     stage), so it can never overlap the zoom group. */
  const pager = el("div", "si-office-ppt-nav hidden");
  const pagerPrev = iconBtn("chevron-left", t("sessionInner.office.prevSlide"));
  const pagerNext = iconBtn("chevron-right", t("sessionInner.office.nextSlide"));
  const pagerCounter = el("span", "si-office-ppt-counter", "1 / 1");
  pager.appendChild(pagerPrev);
  pager.appendChild(pagerCounter);
  pager.appendChild(pagerNext);

  const status = buildStatusBar(pager);

  /* Find bar. The active app binds its finder through `bindFind`; the wrapper
     keeps the "n / total" readout honest for every implementation. */
  let findImpl: { search: (q: string) => number; step: (dir: number) => void; clear: () => void } | null = null;
  const findbar = buildFindBar(
    (q) => {
      if (!findImpl) return;
      const n = findImpl.search(q);
      if (n <= 0) findbar.setCount(0, 0);
    },
    (dir) => findImpl?.step(dir),
    () => findImpl?.clear(),
  );
  /* Visual order: ribbon (tabs + quick actions) → body → find bar → status bar. */
  root.appendChild(findbar.bar);
  root.appendChild(status.el);

  let ribbon: RibbonController | null = null;
  const installRibbon = (pages: RibbonPageSpec[]): RibbonController => {
    ribbon?.el.remove();
    ribbon = buildRibbon(pages, root, quick.el);
    root.insertBefore(ribbon.el, body);
    safeCreateIcons(ribbon.el);
    return ribbon;
  };

  let appHandle: OfficeAppHandle | null = null;
  let lastDirty = false;

  /* ── Live tool activity rail ──────────────────────────────────────
     Agent tool calls on the three Office tools, mirrored by `stream.ts` as
     `office-tool-event`. */
  const feed = new Map<string, FeedEntry>();
  let feedOpen = false;

  const ensureFeedRail = (): HTMLElement => {
    let rail = side.querySelector(".si-office-feed-rail") as HTMLElement | null;
    if (rail) return rail;
    rail = el("div", "si-office-feed-rail");
    const head = el("div", "si-office-feed-head");
    head.innerHTML = `${lucideIcon("activity")}<span>${t("sessionInner.office.activity")}</span>`;
    rail.appendChild(head);
    side.appendChild(rail);
    side.classList.add("has-feed");
    return rail;
  };

  const renderFeed = () => {
    const rail = ensureFeedRail();
    let list = rail.querySelector(".si-office-feed-list") as HTMLElement | null;
    if (!list) {
      list = el("div", "si-office-feed-list");
      rail.appendChild(list);
    }
    if (feed.size === 0) {
      list.innerHTML = `<span class="si-office-feed-empty">${t("sessionInner.office.activityEmpty")}</span>`;
      return;
    }
    const entries = [...feed.values()].sort((a, b) => a.startedAt - b.startedAt);
    list.innerHTML = "";
    for (const e of entries) {
      const row = el("div", `si-office-feed-item si-office-feed-${e.phase}`);
      row.appendChild(el("span", "si-office-feed-dot"));
      const bodyEl = el("div", "si-office-feed-body");
      bodyEl.appendChild(el("div", "si-office-feed-tool", `${e.tool}${e.action ? " · " + e.action : ""}`));
      const time = new Date(e.startedAt).toTimeString().slice(0, 8);
      const phaseKey =
        e.phase === "pending" ? "feedQueued" : e.phase === "running" ? "feedRunning" : e.phase === "done" ? "feedDone" : "feedFailed";
      bodyEl.appendChild(el("div", "si-office-feed-status", `${time} · ${t(`sessionInner.office.${phaseKey}`)}`));
      if (e.detail || e.result || e.error) {
        bodyEl.appendChild(el("div", "si-office-feed-msg", (e.error || e.result || e.detail).split(/\r?\n/)[0].slice(0, 160)));
      }
      row.appendChild(bodyEl);
      list.appendChild(row);
    }
    if (feedOpen) rail.scrollTop = rail.scrollHeight;
  };

  const showFeedRail = () => {
    if (feedOpen) return;
    feedOpen = true;
    root.classList.add("feed-open", "outline-open");
    side.classList.add("has-feed");
    renderFeed();
    safeCreateIcons(side);
  };

  const onOfficeTool = (ev: Event) => {
    const d = (ev as CustomEvent).detail as {
      phase: string;
      id: string;
      tool: string;
      key?: string;
      value?: string;
      status?: string;
      content?: string;
      is_error?: boolean;
      params?: Record<string, unknown>;
    };
    if (!d || !d.id) return;
    const existing = feed.get(d.id);
    if (!existing) {
      feed.set(d.id, {
        phase: "running",
        tool: d.tool,
        action: "",
        detail: "",
        result: "",
        error: "",
        startedAt: Date.now(),
      });
    }
    const entry = feed.get(d.id) as FeedEntry;
    if (d.phase === "delta") {
      if (d.key === "action" && typeof d.value === "string") entry.action += d.value;
      else if (d.key === "file_path" && typeof d.value === "string") {
        // Only surface calls that touch the file this window has open.
        const base = (p: string) => p.split(/[\\/]/).pop() || p;
        if (base(d.value) !== opts.fileName && opts.filePath && !opts.filePath.endsWith(base(d.value))) {
          feed.delete(d.id);
          return;
        }
        entry.detail = base(d.value);
      }
    } else if (d.phase === "progress") {
      entry.phase = d.status === "done" ? "done" : "running";
      if (d.content) entry.detail = d.content.split(/\r?\n/)[0].slice(0, 120);
    } else if (d.phase === "result") {
      entry.phase = d.is_error ? "error" : "done";
      entry.result = d.content || "";
      if (d.is_error) entry.error = entry.result;
    }
    showFeedRail();
    renderFeed();
  };
  window.addEventListener("office-tool-event", onOfficeTool);
  onCleanup(() => window.removeEventListener("office-tool-event", onOfficeTool));

  /* ── App contract ───────────────────────────────────────────────── */
  const env: OfficeAppEnv = {
    app,
    root,
    content,
    side,
    quick,
    status,
    findbar,
    pager,
    ext: opts.ext,
    fileName: opts.fileName,
    filePath: opts.filePath,
    bytes: new Uint8Array(opts.buffer),
    buffer: opts.buffer,
    setDirty: (dirty) => {
      quick.setDirty(dirty);
      if (dirty !== lastDirty) {
        lastDirty = dirty;
        opts.onDirtyChange?.(dirty);
      }
    },
    toast: (message, kind = "info") => showToast(message, "", kind),
    installRibbon,
    bindFind: (impl) => {
      findImpl = impl;
    },
    setHistory: (canUndo, canRedo) => {
      quick.setHistory(canUndo, canRedo);
    },
  };

  const destroy = () => {
    appHandle?.destroy();
    appHandle = null;
    cleanups.forEach((fn) => fn());
    cleanups.length = 0;
    root.remove();
  };

  host.appendChild(root);
  safeCreateIcons(root);

  try {
    if (app === "word") appHandle = await mountWord(env);
    else if (app === "excel") appHandle = await mountExcel(env);
    else appHandle = await mountPptx(env);
  } catch (err) {
    destroy();
    throw err;
  }
  safeCreateIcons(root);

  return { root, destroy };
}