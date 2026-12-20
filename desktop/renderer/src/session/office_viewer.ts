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
 * Office document viewer with a Fluent 2 / Office 2026-style chrome.
 *
 * Hosts one of three app views (Word / Excel / PowerPoint) picked by file
 * extension, each inside one shared chrome built from the same three bands
 * the real apps use:
 *
 *   - title bar  — app tile, file name, read-only badge, and the two file
 *                  actions (show in folder, edit in the real Office app);
 *   - ribbon     — a tab strip (Home / View / File) whose pages hold
 *                  icon-over-label command groups, so every command that
 *                  exists is visible instead of hidden in a glyph toolbar;
 *   - status bar — document stats on the left, zoom slider + percentage on
 *                  the right.
 *
 * The chrome is neutral (surface colours + one hairline); the per-app brand
 * colour only tints the tile, the active ribbon tab and the one primary
 * button, which is how Office 2026 reads. A solid brand-coloured bar across
 * the top is what this replaced.
 *
 *   - Word  (.doc/.docx): mammoth HTML, outline navigation, find, zoom,
 *     word/paragraph stats.
 *   - Excel (.xls/.xlsx): SheetJS workbook with a bottom sheet-tab bar,
 *     sticky first row/column, find-in-cells, zoom and CSV export.
 *   - PPT   (.ppt): pptx-to-html slides with thumbnail rail, keyboard paging,
 *     zoom, grid overview and a full-screen present mode.
 *
 * All heavy libraries are imported lazily; the caller owns the loading state.
 */

import { lucideIcon } from "../ui/primitives.js";
import { safeCreateIcons } from "../core/ui_boundary.js";
import { t } from "../features/i18n.js";
import { getFileIcon } from "../features/files.js";
import { smoothScrollBehavior } from "../core/motion.js";
import { sendDocumentEdit } from "../core/ws.js";
import { showToast } from "../core/state.js";
import type { DocumentEditResult } from "../core/types.js";

/**
 * The slice of the preload bridge this viewer needs. Declared locally rather
 * than importing the global typing, so the viewer keeps working where the
 * bridge is absent (both file actions then stay disabled instead of throwing).
 */
interface OfficeShellBridge {
  revealPath?: (path: string) => Promise<unknown>;
  openPath?: (path: string) => Promise<unknown>;
}

function shellBridge(): OfficeShellBridge | null {
  return (window as unknown as { electronAPI?: OfficeShellBridge }).electronAPI ?? null;
}

export interface OfficeViewerOptions {
  /** Lowercased extension: doc/docx/xls/xlsx/ppt/pptx. */
  ext: string;
  buffer: ArrayBuffer;
  fileName: string;
  /** Re-read the file bytes from disk and re-mount the viewer, returning the
   *  fresh handle.  Provided by `session_inner.ts` (which owns the container
   *  and the cleanup handle); used to reflect plugin edits immediately. */
  reload?: () => Promise<void>;
  /** Absolute path on disk. The caller knows it; without it the viewer cannot
   *  offer "show in folder" / "edit in the real app", so those two commands
   *  stay disabled rather than lying about what they can do. */
  filePath?: string;
  /** Re-read the file from disk and re-mount the viewer in place.  Called
   *  after a plugin edit succeeds.  Provided by `session_inner.ts`; without it
   *  the editing ribbon is hidden (there is nothing to reload into). */
  onReload?: () => void;
}

/** The three bundled Office plugin tools that own document edits. */
type OfficeEditTool = "document" | "spreadsheet" | "presentation";

export interface OfficeViewerHandle {
  root: HTMLElement;
  destroy: () => void;
  /** Re-read the file from disk and re-mount the viewer in place. */
  reload: () => Promise<void>;
}

interface AppMeta {
  label: string;
}

const APPS: Record<"word" | "excel" | "ppt", AppMeta> = {
  word: { label: "Word" },
  excel: { label: "Excel" },
  ppt: { label: "PowerPoint" },
};

function appForExt(ext: string): "word" | "excel" | "ppt" {
  if (ext === "doc" || ext === "docx") return "word";
  if (ext === "xls" || ext === "xlsx") return "excel";
  return "ppt";
}

const ZOOM_MIN = 30;
const ZOOM_MAX = 300;
// Largest sheet window rendered as a DOM table. A full sheet can hold a
// million rows; one <td> per cell stalls the renderer for seconds. The CSV
// export still covers the whole sheet.
const MAX_SHEET_ROWS = 2000;
const MAX_SHEET_COLS = 100;

function clampZoom(pct: number): number {
  return Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, Math.round(pct)));
}

/** Percentage that scales `el` so its natural (unzoomed) width fills the
 *  scroll container. CSS `zoom` scales `offsetWidth`, hence the division. */
function fitPctFor(el: HTMLElement, currentZoom: number): number {
  const parent = el.parentElement;
  if (!parent || currentZoom <= 0) return 100;
  const natural = el.offsetWidth / currentZoom;
  if (natural <= 0) return 100;
  return clampZoom((parent.clientWidth / natural) * 100);
}

/** Toolbar button in the app-colored top bar. */
function toolBtn(icon: string, title: string): HTMLButtonElement {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "si-office-tbtn";
  b.title = title;
  b.setAttribute("aria-label", title);
  b.innerHTML = lucideIcon(icon);
  return b;
}

/**
 * Ribbon command: icon over label, the shape every Office ribbon uses. The
 * label is the command's name, so the ribbon is readable without hovering —
 * the old glyph-only toolbar was not.
 */
function ribbonBtn(icon: string, label: string, hint?: string): HTMLButtonElement {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "si-office-rbtn";
  b.title = hint ?? label;
  b.setAttribute("aria-label", label);
  const ic = document.createElement("span");
  ic.className = "si-office-rbtn-ic";
  ic.innerHTML = lucideIcon(icon);
  const lb = document.createElement("span");
  lb.className = "si-office-rbtn-lb";
  lb.textContent = label;
  b.appendChild(ic);
  b.appendChild(lb);
  return b;
}

/** One labelled ribbon group (commands + the small caption underneath). */
function ribbonGroup(label: string): { el: HTMLElement; row: HTMLElement } {
  const el = document.createElement("div");
  el.className = "si-office-rgroup";
  const row = document.createElement("div");
  row.className = "si-office-rgroup-row";
  const cap = document.createElement("span");
  cap.className = "si-office-rgroup-label";
  cap.textContent = label;
  el.appendChild(row);
  el.appendChild(cap);
  return { el, row };
}

/** Ribbon tab in the tab strip. */
function ribbonTab(label: string): HTMLButtonElement {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "si-office-rtab";
  b.textContent = label;
  b.setAttribute("aria-label", label);
  return b;
}

/** Shared bottom find bar: input + match count + prev/next + close. */
interface FindBarController {
  bar: HTMLElement;
  open: () => void;
  close: () => void;
  setCount: (current: number, total: number) => void;
  isOpen: () => boolean;
}

function buildFindBar(
  onSearch: (q: string) => void,
  onStep: (dir: number) => void,
  onClear: () => void,
): FindBarController {
  const bar = document.createElement("div");
  bar.className = "si-office-findbar hidden";

  const input = document.createElement("input");
  input.type = "text";
  input.className = "si-office-find-input";
  input.placeholder = t("sessionInner.office.findPlaceholder");
  input.spellcheck = false;

  const count = document.createElement("span");
  count.className = "si-office-find-count";

  const prev = toolBtn("chevron-up", t("sessionInner.office.findPrev"));
  const next = toolBtn("chevron-down", t("sessionInner.office.findNext"));
  const close = toolBtn("x", t("sessionInner.office.find"));

  input.addEventListener("input", () => onSearch(input.value.trim()));
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      onStep(e.shiftKey ? -1 : 1);
    } else if (e.key === "Escape") {
      e.preventDefault();
      ctrl.close();
    }
  });
  prev.addEventListener("click", () => onStep(-1));
  next.addEventListener("click", () => onStep(1));
  close.addEventListener("click", () => ctrl.close());

  bar.appendChild(input);
  bar.appendChild(count);
  bar.appendChild(prev);
  bar.appendChild(next);
  bar.appendChild(close);

  const ctrl: FindBarController = {
    bar,
    open: () => {
      bar.classList.remove("hidden");
      input.focus();
      input.select();
    },
    close: () => {
      bar.classList.add("hidden");
      input.value = "";
      count.textContent = "";
      onClear();
    },
    setCount: (current, total) => {
      count.textContent = total > 0
        ? `${current + 1} / ${total}`
        : total === 0 && input.value.trim() ? t("sessionInner.office.noMatch") : "";
    },
    isOpen: () => !bar.classList.contains("hidden"),
  };
  return ctrl;
}

/**
 * Status bar: document stats on the left, zoom slider + percentage on the
 * right (the same place Word puts them). The slider drives the exact zoom
 * level; the buttons step it.
 */
interface ZoomBarController {
  el: HTMLElement;
  setLabel: (pct: number) => void;
  setStats: (text: string) => void;
}

function buildZoomBar(
  onDelta: (dir: number) => void,
  onFit: () => void,
  onSet: (pct: number) => void,
): { el: HTMLElement; setLabel: (pct: number) => void; setStats: (text: string) => void } {
  const el = document.createElement("div");
  el.className = "si-office-statusbar";

  const stats = document.createElement("span");
  stats.className = "si-office-stats";

  const grp = document.createElement("div");
  grp.className = "si-office-zoomgrp";
  const out = toolBtn("zoom-out", t("sessionInner.office.zoomOut"));
  const slider = document.createElement("input");
  slider.type = "range";
  slider.className = "si-office-zoomslider";
  slider.min = String(ZOOM_MIN);
  slider.max = String(ZOOM_MAX);
  slider.step = "5";
  slider.value = "100";
  slider.setAttribute("aria-label", t("sessionInner.office.zoom"));
  slider.title = t("sessionInner.office.zoom");
  const zoomIn = toolBtn("zoom-in", t("sessionInner.office.zoomIn"));
  const label = document.createElement("button");
  label.type = "button";
  label.className = "si-office-zoomlabel";
  label.textContent = "100%";
  label.title = t("sessionInner.office.fitWidth");
  const fit = toolBtn("move-horizontal", t("sessionInner.office.fitWidth"));
  out.addEventListener("click", () => onDelta(-1));
  zoomIn.addEventListener("click", () => onDelta(1));
  slider.addEventListener("input", () => onSet(Number(slider.value)));
  label.addEventListener("click", onFit);
  fit.addEventListener("click", onFit);
  grp.appendChild(out);
  grp.appendChild(slider);
  grp.appendChild(zoomIn);
  grp.appendChild(label);
  grp.appendChild(fit);

  el.appendChild(stats);
  el.appendChild(grp);

  return {
    el,
    setLabel: (pct) => {
      const shown = Math.round(pct);
      label.textContent = `${shown}%`;
      if (slider.value !== String(shown)) slider.value = String(shown);
    },
    setStats: (text) => {
      stats.textContent = text;
    },
  };
}

/* ── Shared text-node find engine (Word) ──────────────────────────── */

function clearFindMarks(page: HTMLElement): void {
  page.querySelectorAll("mark.si-find-hit").forEach((m) => {
    const parent = m.parentNode;
    if (!parent) return;
    parent.replaceChild(document.createTextNode(m.textContent ?? ""), m);
    parent.normalize();
  });
}

function collectFindMarks(page: HTMLElement, query: string): HTMLElement[] {
  const q = query.toLowerCase();
  if (!q) return [];
  const nodes: Text[] = [];
  const walker = document.createTreeWalker(page, NodeFilter.SHOW_TEXT);
  let n = walker.nextNode();
  while (n) {
    const value = n.nodeValue ?? "";
    const inMark = n.parentElement && n.parentElement.closest("mark.si-find-hit");
    if (value && !inMark && value.toLowerCase().includes(q)) nodes.push(n as Text);
    n = walker.nextNode();
  }
  const hits: HTMLElement[] = [];
  for (const node of nodes) {
    const text = node.nodeValue ?? "";
    const lower = text.toLowerCase();
    const frag = document.createDocumentFragment();
    let last = 0;
    let idx = lower.indexOf(q);
    while (idx !== -1) {
      if (idx > last) frag.appendChild(document.createTextNode(text.slice(last, idx)));
      const mark = document.createElement("mark");
      mark.className = "si-find-hit";
      mark.textContent = text.slice(idx, idx + q.length);
      frag.appendChild(mark);
      hits.push(mark);
      last = idx + q.length;
      idx = lower.indexOf(q, last);
    }
    if (last < text.length) frag.appendChild(document.createTextNode(text.slice(last)));
    if (node.parentNode) node.parentNode.replaceChild(frag, node);
  }
  return hits;
}

interface FindImpl {
  search: (q: string) => number;
  step: (dir: number) => void;
  clear: () => void;
}

interface OfficeChrome {
  root: HTMLElement;
  side: HTMLElement;
  outlineBtn: HTMLButtonElement;
  presentBtn: HTMLButtonElement;
  pptCounter: HTMLElement;
  pptNavBind: (fn: (dir: number) => void) => void;
  find: FindBarController & { bind: (impl: FindImpl) => void };
  zoom: { el: HTMLElement; setLabel: (pct: number) => void; setStats: (text: string) => void };
  zoomDeltaBind: (fn: (dir: number) => void) => void;
  zoomFitBind: (fn: () => void) => void;
  zoomSetBind: (fn: (pct: number) => void) => void;
  extraBtn: (icon: string, title: string, onClick: () => void, hint?: string) => HTMLButtonElement;
  /** Run one Office plugin tool (`document` / `spreadsheet` / `presentation`)
   *  against `opts.filePath`; resolves with the tool's own result string.
   *  Wired by `mountOfficeViewer`; the renderers only call it. */
  runEdit?: (tool: OfficeEditTool, action: string, params: Record<string, unknown>, prompt: string) => Promise<{ ok: boolean; result: string }>;
  /** Prefill state for the current sheet (Excel): header row for "append rows". */
  sheetHeader?: () => string[];
  onDestroy: Array<() => void>;
}

/** Word app view: mammoth HTML + outline + find + zoom + stats. */
async function renderWord(content: HTMLElement, buffer: ArrayBuffer, chrome: OfficeChrome): Promise<void> {
  const mammoth = (await import("mammoth")).default;
  const result = await mammoth.convertToHtml({ arrayBuffer: buffer });
  content.innerHTML = `<div class="si-office-page docx">${result.value}</div>`;
  const page = content.querySelector(".si-office-page.docx") as HTMLElement;

  /* Word count: CJK characters count individually, latin runs as words. */
  const text = page.textContent ?? "";
  const cjk = (text.match(/[\u2E80-\u9FFF\u3040-\u30FF\uAC00-\uD7AF\uF900-\uFAFF]/g) ?? []).length;
  const latin = (text.match(/[A-Za-z0-9]+/g) ?? []).length;
  const paras = Array.from(page.querySelectorAll("p, li, h1, h2, h3, h4, h5, h6, blockquote")).filter((el) => (el.textContent ?? "").trim()).length;
  chrome.zoom.setStats(`${(cjk + latin).toLocaleString()} ${t("sessionInner.office.words")} · ${paras.toLocaleString()} ${t("sessionInner.office.paragraphs")}`);

  /* Zoom applies to the paper page itself. */
  let zoomPct = 100;
  const applyZoom = (pct: number) => {
    zoomPct = clampZoom(pct);
    (page.style as unknown as { zoom: string }).zoom = String(zoomPct / 100);
    chrome.zoom.setLabel(zoomPct);
  };
  chrome.zoomDeltaBind((dir) => applyZoom(zoomPct + dir * 10));
  chrome.zoomFitBind(() => applyZoom(fitPctFor(page, zoomPct / 100)));
  chrome.zoomSetBind((pct) => applyZoom(pct));

  /* Editing commands: thin clients of the `document` plugin tool
     (ea-tool-document). "Append text" and "append table" are its add_text /
     add_table actions -- the same call the agent makes -- so a ribbon click
     writes the file exactly like an agent turn would. */
  if (chrome.runEdit) {
    chrome.extraBtn("file-plus", t("sessionInner.office.editText"), () => {
      const text = window.prompt(t("sessionInner.office.editTextPrompt"), "");
      if (!text) return;
      void chrome.runEdit?.("document", "add_text", { text }, t("sessionInner.office.editText"));
    }, t("sessionInner.office.editTextHint"));
    chrome.extraBtn("table", t("sessionInner.office.editTable"), () => {
      const raw = window.prompt(t("sessionInner.office.editTablePrompt"), "");
      if (!raw) return;
      const rows = raw
        .split(/\n+/)
        .map((line) => line.split(/\t|\s*,\s*|\s*\|\s*/).map((c) => c.trim()).filter(Boolean))
        .filter((r) => r.length > 0);
      if (!rows.length) return;
      const width = Math.max(...rows.map((r) => r.length));
      const data = rows.map((r) => [...r, ...Array(Math.max(0, width - r.length)).fill("")]);
      void chrome.runEdit?.("document", "add_table", { data }, t("sessionInner.office.editTable"));
    }, t("sessionInner.office.editTableHint"));
  }

  /* Outline side rail from headings. */
  const headings = Array.from(page.querySelectorAll("h1, h2, h3")) as HTMLElement[];
  const side = chrome.side;
  if (headings.length === 0) {
    chrome.outlineBtn.disabled = true;
  } else {
    headings.forEach((h, i) => {
      h.dataset.officeHeading = String(i);
      const item = document.createElement("button");
      item.type = "button";
      item.className = `si-office-outline-item lvl-${h.tagName.toLowerCase()}`;
      item.textContent = (h.textContent ?? "").trim() || `#${i + 1}`;
      item.addEventListener("click", () => h.scrollIntoView({ block: "start", behavior: smoothScrollBehavior() }));
      side.appendChild(item);
    });
    chrome.outlineBtn.disabled = false;
    chrome.outlineBtn.addEventListener("click", () => {
      chrome.root.classList.toggle("outline-open");
      chrome.outlineBtn.classList.toggle("active", chrome.root.classList.contains("outline-open"));
    });
    /* Scroll spy: last heading above the viewport top is active. */
    let spyRaf = 0;
    content.addEventListener(
      "scroll",
      () => {
        if (spyRaf) return;
        spyRaf = requestAnimationFrame(() => {
          spyRaf = 0;
          if (!chrome.root.classList.contains("outline-open")) return;
          const top = content.getBoundingClientRect().top + 8;
          let active = -1;
          headings.forEach((h, i) => {
            if (h.getBoundingClientRect().top <= top) active = i;
          });
          Array.from(side.children).forEach((el, i) => el.classList.toggle("active", i === active));
        });
      },
      { passive: true },
    );
  }

  /* Find over the rendered text. */
  let hits: HTMLElement[] = [];
  let hitIdx = -1;
  const focusHit = () => {
    if (hitIdx < 0 || hitIdx >= hits.length) return;
    hits.forEach((h, i) => h.classList.toggle("si-find-current", i === hitIdx));
    hits[hitIdx].scrollIntoView({ block: "center" });
    chrome.find.setCount(hitIdx, hits.length);
  };
  chrome.find.bind({
    search: (q) => {
      clearFindMarks(page);
      hits = q ? collectFindMarks(page, q) : [];
      hitIdx = hits.length ? 0 : -1;
      if (hits.length) focusHit();
      return hits.length;
    },
    step: (dir) => {
      if (!hits.length) return;
      hitIdx = (hitIdx + dir + hits.length) % hits.length;
      focusHit();
    },
    clear: () => {
      clearFindMarks(page);
      hits = [];
      hitIdx = -1;
    },
  });
}

/** Excel app view: SheetJS workbook, sheet tabs, sticky row/col, find, CSV. */
async function renderExcel(content: HTMLElement, buffer: ArrayBuffer, fileName: string, chrome: OfficeChrome): Promise<void> {
  const XLSX = await import("xlsx");
  const wb = XLSX.read(buffer, { type: "array" });
  let active = wb.SheetNames[0] ?? "";

  const page = document.createElement("div");
  page.className = "si-office-page xlsx-page";
  content.appendChild(page);

  const sheetbar = document.createElement("div");
  sheetbar.className = "si-office-sheetbar";
  const tabs: HTMLButtonElement[] = [];
  wb.SheetNames.forEach((name) => {
    const tab = document.createElement("button");
    tab.type = "button";
    tab.className = "si-office-sheet-tab" + (name === active ? " active" : "");
    tab.textContent = name;
    tab.title = name;
    tab.addEventListener("click", () => {
      if (active === name) return;
      active = name;
      tabs.forEach((tb, j) => tb.classList.toggle("active", wb.SheetNames[j] === name));
      renderSheet();
    });
    tabs.push(tab);
    sheetbar.appendChild(tab);
  });
  chrome.root.appendChild(sheetbar);

  const renderSheet = () => {
    const sheet = wb.Sheets[active];
    if (!sheet) return;
    const range = sheet["!ref"] ?? "A1:A1";
    const decoded = XLSX.utils.decode_range(range);
    const rows = decoded.e.r - decoded.s.r + 1;
    const cols = decoded.e.c - decoded.s.c + 1;
    // A workbook sheet can hold a million rows; sheet_to_html builds a <td>
    // for every cell and the resulting table freezes the renderer for seconds.
    // Show a bounded window of the sheet instead (the CSV export still covers
    // the whole thing).
    const shown = {
      s: { r: decoded.s.r, c: decoded.s.c },
      e: {
        r: Math.min(decoded.e.r, decoded.s.r + MAX_SHEET_ROWS - 1),
        c: Math.min(decoded.e.c, decoded.s.c + MAX_SHEET_COLS - 1),
      },
    };
    // A bounded `!ref` on a shallow copy makes SheetJS walk only that window.
    const windowed = { ...sheet, "!ref": XLSX.utils.encode_range(shown) };
    page.innerHTML = XLSX.utils.sheet_to_html(windowed, {
      id: "si-office-xlsx-table", header: "", footer: "",
    });
    const table = page.querySelector("table");
    if (table) table.setAttribute("data-sheet", active);
    const clipped = shown.e.r !== decoded.e.r || shown.e.c !== decoded.e.c;
    // "+" marks a bounded window: the table shows the first rows/columns only.
    const dims = clipped
      ? `${MAX_SHEET_ROWS}+ × ${MAX_SHEET_COLS}+`
      : `${rows} × ${cols}`;
    chrome.zoom.setStats(`${active} · ${dims}`);
    applyZoom(zoomPct);
  };

  let zoomPct = 100;
  const applyZoom = (pct: number) => {
    zoomPct = clampZoom(pct);
    (page.style as unknown as { zoom: string }).zoom = String(zoomPct / 100);
    chrome.zoom.setLabel(zoomPct);
  };
  chrome.zoomDeltaBind((dir) => applyZoom(zoomPct + dir * 10));
  chrome.zoomFitBind(() => {
    const table = page.querySelector("table");
    if (table) applyZoom(fitPctFor(table as HTMLElement, zoomPct / 100));
  });
  chrome.zoomSetBind((pct) => applyZoom(pct));

  /* Write the whole active sheet via the `spreadsheet` plugin tool
     (ea-tool-spreadsheet, `action=write`).  The prompt is pre-filled with the
     current sheet as JSON rows (`[["Region","Revenue"],["East",1284000]]`) so
     the user edits in place; the tool then rewrites the .xlsx from that data
     via openpyxl.  CSV files go through the same tool's text `write`. */
  if (chrome.runEdit) {
    chrome.extraBtn("table", t("sessionInner.office.editSheet"), () => {
      const sheet = wb.Sheets[active];
      const rows = sheet
        ? (XLSX.utils.sheet_to_json(sheet, { header: 1, raw: true }) as unknown[][])
        : [];
      const initial = JSON.stringify(rows);
      const raw = window.prompt(t("sessionInner.office.editSheetPrompt"), initial);
      if (!raw) return;
      if (fileName.toLowerCase().endsWith(".csv")) {
        void chrome.runEdit?.("spreadsheet", "write", { sheet_name: active, data: raw }, t("sessionInner.office.editSheet"));
        return;
      }
      let data: unknown;
      try {
        data = JSON.parse(raw);
      } catch {
        // Tab/comma-separated lines are accepted and coerced to rows.
        data = raw
          .split(/\n+/)
          .map((line) => line.split(/\t|,/).map((c) => c.trim()).filter((c) => c !== ""))
          .filter((r) => r.length > 0)
          .map((r) => r.map((c) => (c !== "" && !Number.isNaN(Number(c)) ? Number(c) : c)));
      }
      if (!Array.isArray(data) || data.length === 0) return;
      void chrome.runEdit?.("spreadsheet", "write", { sheet_name: active, data: JSON.stringify(data) }, t("sessionInner.office.editSheet"));
    }, t("sessionInner.office.editSheetHint"));
  }

  /* CSV export of the active sheet (BOM keeps Excel UTF-8 happy). */
  chrome.extraBtn("download", t("sessionInner.office.exportCsv"), () => {
    const sheet = wb.Sheets[active];
    if (!sheet) return;
    const csv = XLSX.utils.sheet_to_csv(sheet);
    const blob = new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    const stem = fileName.replace(/\.[^.]+$/, "") || "sheet";
    a.download = `${stem} - ${active.replace(/[\\/:*?"<>|]/g, "_")}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });

  /* Find across cell text; matches highlight in place. */
  let hits: HTMLElement[] = [];
  let hitIdx = -1;
  const focusHit = () => {
    if (hitIdx < 0 || hitIdx >= hits.length) return;
    hits.forEach((h, i) => h.classList.toggle("si-xlsx-hit-current", i === hitIdx));
    hits[hitIdx].scrollIntoView({ block: "center", inline: "center" });
    chrome.find.setCount(hitIdx, hits.length);
  };
  chrome.find.bind({
    search: (q) => {
      hits.forEach((h) => h.classList.remove("si-xlsx-hit", "si-xlsx-hit-current"));
      hits = [];
      hitIdx = -1;
      if (!q) return 0;
      const lower = q.toLowerCase();
      page.querySelectorAll("td, th").forEach((cell) => {
        if ((cell.textContent ?? "").toLowerCase().includes(lower)) hits.push(cell as HTMLElement);
      });
      if (hits.length) {
        hitIdx = 0;
        focusHit();
      }
      return hits.length;
    },
    step: (dir) => {
      if (!hits.length) return;
      hitIdx = (hitIdx + dir + hits.length) % hits.length;
      focusHit();
    },
    clear: () => {
      hits.forEach((h) => h.classList.remove("si-xlsx-hit", "si-xlsx-hit-current"));
      hits = [];
      hitIdx = -1;
    },
  });

  renderSheet();
}

/** PPT app view: pptx-to-html slides, rail, keyboard paging, grid, present. */
async function renderPPT(content: HTMLElement, buffer: ArrayBuffer, chrome: OfficeChrome): Promise<void> {
  const { pptxToHtml } = await import("@jvmr/pptx-to-html");
  const slides = await pptxToHtml(buffer, { width: 960, height: 540, scaleToFit: true });
  const total = slides.length;
  if (total === 0) throw new Error("empty deck");

  const BASE_W = 960;
  const BASE_H = 540;

  const viewer = document.createElement("div");
  viewer.className = "si-office-ppt-viewer";

  const rail = document.createElement("div");
  rail.className = "si-office-ppt-rail";

  const stage = document.createElement("div");
  stage.className = "si-office-ppt-stage";

  const stageSlides: HTMLElement[] = [];
  const inners: HTMLElement[] = [];

  slides.forEach((slideHtml, idx) => {
    const thumb = document.createElement("div");
    thumb.className = "si-office-ppt-thumb" + (idx === 0 ? " active" : "");
    thumb.dataset.idx = String(idx);
    thumb.innerHTML = `<div class="si-office-ppt-thumb-inner">${slideHtml}</div><span class="si-office-ppt-thumb-num">${idx + 1}</span>`;
    rail.appendChild(thumb);

    const stageSlide = document.createElement("div");
    stageSlide.className = "si-office-ppt-stage-slide" + (idx === 0 ? " active" : "");
    const inner = document.createElement("div");
    inner.className = "si-office-ppt-stage-inner";
    inner.innerHTML = slideHtml;
    stageSlide.appendChild(inner);
    stage.appendChild(stageSlide);
    stageSlides.push(stageSlide);
    inners.push(inner);
  });

  let activeIdx = 0;
  let fitMode = true;
  let zoomFactor = 1;

  const thumbs = Array.from(rail.children) as HTMLElement[];
  const counter = chrome.pptCounter;

  const fitStage = () => {
    const slideEl = stageSlides[activeIdx];
    if (!slideEl) return;
    const availW = Math.max(0, stage.clientWidth - 32);
    const availH = Math.max(0, stage.clientHeight - 32);
    const base = Math.min(availW / BASE_W, availH / BASE_H);
    if (base <= 0) return;
    const scale = fitMode ? base : base * zoomFactor;
    inners[activeIdx].style.transform = `scale(${scale})`;
    slideEl.style.width = `${BASE_W * scale}px`;
    slideEl.style.height = `${BASE_H * scale}px`;
    chrome.zoom.setLabel(scale * 100);
  };

  const selectSlide = (idx: number) => {
    activeIdx = Math.min(total - 1, Math.max(0, idx));
    thumbs.forEach((el, i) => el.classList.toggle("active", i === activeIdx));
    stageSlides.forEach((el, i) => el.classList.toggle("active", i === activeIdx));
    counter.textContent = `${activeIdx + 1} / ${total}`;
    chrome.zoom.setStats(`${total} ${t("sessionInner.office.slides")}`);
    fitStage();
    thumbs[activeIdx]?.scrollIntoView({ block: "nearest" });
  };

  thumbs.forEach((el) => {
    el.addEventListener("click", () => selectSlide(Number(el.dataset.idx)));
  });

  viewer.appendChild(rail);
  viewer.appendChild(stage);
  content.appendChild(viewer);

  chrome.pptNavBind((dir) => selectSlide(activeIdx + dir));

  /* Zoom: manual factor on top of the base fit scale. */
  chrome.zoomDeltaBind((dir) => {
    fitMode = false;
    zoomFactor = Math.min(3, Math.max(0.5, Math.round((zoomFactor + dir * 0.1) * 10) / 10));
    fitStage();
  });
  chrome.zoomFitBind(() => {
    fitMode = true;
    zoomFactor = 1;
    fitStage();
  });
  /* The status-bar slider speaks percentages; this app stores a factor. */
  chrome.zoomSetBind((pct) => {
    fitMode = false;
    zoomFactor = Math.min(3, Math.max(0.5, pct / 100));
    fitStage();
  });

  /* Grid overview overlay: every slide in a wrap grid, click to jump. */
  const grid = document.createElement("div");
  grid.className = "si-office-grid hidden";
  slides.forEach((slideHtml, i) => {
    const item = document.createElement("div");
    item.className = "si-office-grid-item";
    item.dataset.idx = String(i);
    item.innerHTML = `<div class="si-office-grid-slide"><div class="si-office-grid-inner">${slideHtml}</div></div><span class="si-office-grid-num">${i + 1}</span>`;
    item.addEventListener("click", () => {
      selectSlide(i);
      closeGrid();
    });
    grid.appendChild(item);
  });
  const closeGrid = () => grid.classList.add("hidden");
  chrome.extraBtn("layout-grid", t("sessionInner.office.grid"), () => grid.classList.toggle("hidden"));

  /* Append one slide via the `presentation` plugin tool
     (ea-tool-presentation, `action=add_slide`): first line of the content is
     the title, the remaining lines become bullets. */
  if (chrome.runEdit) {
    chrome.extraBtn(
      "plus",
      t("sessionInner.office.addSlide"),
      () => {
        const raw = window.prompt(t("sessionInner.office.addSlidePrompt"), "");
        if (!raw) return;
        void chrome.runEdit?.(
          "presentation",
          "add_slide",
          { content: raw, slide_type: "content" },
          t("sessionInner.office.addSlide"),
        );
      },
      t("sessionInner.office.addSlideHint"),
    );
  }
  chrome.root.appendChild(grid);

  /* Present mode: single slide over everything, optional fullscreen. */
  let presentLayer: HTMLElement | null = null;
  let presentInner: HTMLElement | null = null;
  let presentRo: ResizeObserver | null = null;

  const fitPresent = () => {
    if (!presentLayer || !presentInner) return;
    const scale = Math.min(presentLayer.clientWidth / BASE_W, presentLayer.clientHeight / BASE_H) || 1;
    presentInner.style.transform = `scale(${scale})`;
    const wrap = presentInner.parentElement;
    if (wrap) {
      wrap.style.width = `${BASE_W * scale}px`;
      wrap.style.height = `${BASE_H * scale}px`;
    }
  };

  const exitPresent = () => {
    if (!presentLayer) return;
    if (document.fullscreenElement === presentLayer) void document.exitFullscreen().catch(() => {});
    presentRo?.disconnect();
    presentRo = null;
    presentLayer.remove();
    presentLayer = null;
    presentInner = null;
    chrome.presentBtn.classList.remove("active");
  };

  const presentGo = (idx: number) => {
    activeIdx = Math.min(total - 1, Math.max(0, idx));
    if (presentInner) presentInner.innerHTML = slides[activeIdx];
    if (presentLayer) {
      const num = presentLayer.querySelector(".si-office-present-num") as HTMLElement | null;
      if (num) num.textContent = `${activeIdx + 1} / ${total}`;
      fitPresent();
    }
    thumbs.forEach((el, i) => el.classList.toggle("active", i === activeIdx));
    stageSlides.forEach((el, i) => el.classList.toggle("active", i === activeIdx));
    counter.textContent = `${activeIdx + 1} / ${total}`;
  };

  const enterPresent = () => {
    if (presentLayer) return;
    const layer = document.createElement("div");
    layer.className = "si-office-present";
    const slideWrap = document.createElement("div");
    slideWrap.className = "si-office-present-slide";
    const inner = document.createElement("div");
    inner.className = "si-office-present-inner";
    inner.innerHTML = slides[activeIdx];
    slideWrap.appendChild(inner);
    const num = document.createElement("span");
    num.className = "si-office-present-num";
    num.textContent = `${activeIdx + 1} / ${total}`;
    layer.appendChild(slideWrap);
    layer.appendChild(num);
    layer.addEventListener("click", (e) => {
      const rect = layer.getBoundingClientRect();
      const x = e.clientX - rect.left;
      if (x < rect.width * 0.3) presentGo(activeIdx - 1);
      else if (x > rect.width * 0.7) presentGo(activeIdx + 1);
    });
    layer.addEventListener(
      "wheel",
      (e) => {
        if (Math.abs(e.deltaY) < 15) return;
        presentGo(activeIdx + (e.deltaY > 0 ? 1 : -1));
      },
      { passive: true },
    );
    const exitBtn = document.createElement("button");
    exitBtn.type = "button";
    exitBtn.className = "si-office-present-exit";
    exitBtn.title = t("sessionInner.office.exitPresent");
    exitBtn.textContent = "×";
    exitBtn.addEventListener("click", exitPresent);
    layer.appendChild(exitBtn);
    presentLayer = layer;
    presentInner = inner;
    chrome.root.appendChild(layer);
    presentRo = new ResizeObserver(fitPresent);
    presentRo.observe(layer);
    fitPresent();
    chrome.presentBtn.classList.add("active");
    void layer.requestFullscreen?.().catch(() => {});
  };

  chrome.presentBtn.addEventListener("click", () => (presentLayer ? exitPresent() : enterPresent()));

  const onFullscreenChange = () => {
    if (!document.fullscreenElement && presentLayer) exitPresent();
  };
  document.addEventListener("fullscreenchange", onFullscreenChange);
  chrome.onDestroy.push(() => document.removeEventListener("fullscreenchange", onFullscreenChange));

  /* Keyboard paging: document-scoped, active only while this root is visible. */
  const onKey = (e: KeyboardEvent) => {
    if (!chrome.root.isConnected) return;
    const ae = document.activeElement;
    const tag = (ae?.tagName ?? "").toLowerCase();
    if (tag === "input" || tag === "textarea" || (ae as HTMLElement | null)?.isContentEditable) return;
    if (chrome.root.getClientRects().length === 0) return;
    const nextKeys = ["ArrowRight", "ArrowDown", "PageDown", " ", "Enter"];
    const prevKeys = ["ArrowLeft", "ArrowUp", "PageUp"];
    if (presentLayer) {
      if (e.key === "Escape") {
        e.preventDefault();
        exitPresent();
      } else if (nextKeys.includes(e.key)) {
        e.preventDefault();
        presentGo(activeIdx + 1);
      } else if (prevKeys.includes(e.key)) {
        e.preventDefault();
        presentGo(activeIdx - 1);
      } else if (e.key === "Home") {
        e.preventDefault();
        presentGo(0);
      } else if (e.key === "End") {
        e.preventDefault();
        presentGo(total - 1);
      }
      return;
    }
    if (!grid.classList.contains("hidden")) {
      if (e.key === "Escape") {
        e.preventDefault();
        closeGrid();
      }
      return;
    }
    if (nextKeys.includes(e.key)) {
      e.preventDefault();
      selectSlide(activeIdx + 1);
    } else if (prevKeys.includes(e.key)) {
      e.preventDefault();
      selectSlide(activeIdx - 1);
    } else if (e.key === "Home") {
      e.preventDefault();
      selectSlide(0);
    } else if (e.key === "End") {
      e.preventDefault();
      selectSlide(total - 1);
    } else if (e.key === "Escape" && chrome.find.isOpen()) {
      chrome.find.close();
    }
  };
  document.addEventListener("keydown", onKey);
  chrome.onDestroy.push(() => document.removeEventListener("keydown", onKey));

  const ro = new ResizeObserver(() => fitStage());
  ro.observe(stage);
  chrome.onDestroy.push(() => ro.disconnect());

  selectSlide(0);
  requestAnimationFrame(() => fitStage());
}

/**
 * Mounts the Office-style viewer into `host`. The caller has already fetched
 * the file bytes; all parse/render work happens here.
 */
export async function mountOfficeViewer(host: HTMLElement, opts: OfficeViewerOptions): Promise<OfficeViewerHandle> {
  const app = appForExt(opts.ext);
  const meta = APPS[app];

  const root = document.createElement("div");
  root.className = "si-office-app";
  root.dataset.app = app;

  const onDestroy: Array<() => void> = [];
  let findImpl: FindImpl | null = null;
  let zoomDeltaImpl: ((dir: number) => void) | null = null;
  let zoomFitImpl: (() => void) | null = null;
  let zoomSetImpl: ((pct: number) => void) | null = null;
  let pptNavImpl: ((dir: number) => void) | null = null;

  /* ── Title bar ────────────────────────────────────────────────────────
     Neutral surface, like every Office 2026 title bar: the app tile, the file
     name, a read-only badge (this viewer renders, it does not save), and the
     two file-level actions on the right. The glyph is the file's own icon from
     the shared icon table, so the document looks identical here, in the tab
     strip and in the file tree. */
  const titlebar = document.createElement("header");
  titlebar.className = "si-office-titlebar";
  const appIcon = document.createElement("img");
  appIcon.className = "si-office-appicon";
  appIcon.src = getFileIcon(opts.fileName);
  appIcon.alt = "";
  appIcon.title = meta.label;
  const title = document.createElement("span");
  title.className = "si-office-title";
  title.textContent = opts.fileName;
  title.title = opts.fileName;
  const badge = document.createElement("span");
  badge.className = "si-office-badge";
  badge.textContent = t("sessionInner.office.readOnly");
  titlebar.appendChild(appIcon);
  titlebar.appendChild(title);
  titlebar.appendChild(badge);

  const canTouchDisk = !!opts.filePath;
  const revealBtn = toolBtn("folder-open", t("sessionInner.office.reveal"));
  revealBtn.disabled = !canTouchDisk;
  revealBtn.addEventListener("click", () => {
    if (opts.filePath) void shellBridge()?.revealPath?.(opts.filePath);
  });
  const openBtn = document.createElement("button");
  openBtn.type = "button";
  openBtn.className = "si-office-openbtn";
  openBtn.title = t("sessionInner.office.openExternal");
  openBtn.disabled = !canTouchDisk;
  openBtn.innerHTML = `${lucideIcon("external-link")}<span>${t("sessionInner.office.openExternal")}</span>`;
  openBtn.addEventListener("click", () => {
    if (opts.filePath) void shellBridge()?.openPath?.(opts.filePath);
  });
  titlebar.appendChild(revealBtn);
  titlebar.appendChild(openBtn);

  /* ── Ribbon ───────────────────────────────────────────────────────────
     A tab strip plus one page of labelled command groups, which is what makes
     an Office window readable: the commands are named, not guessed from a
     glyph. Only commands that exist here appear — this viewer never pretends
     to be an editor. */
  const ribbon = document.createElement("div");
  ribbon.className = "si-office-ribbon";
  const tabs = document.createElement("div");
  tabs.className = "si-office-rtabs";
  const pages = document.createElement("div");
  pages.className = "si-office-rpages";

  const tabHome = ribbonTab(t("sessionInner.office.home"));
  const tabView = ribbonTab(t("sessionInner.office.view"));
  const tabFile = ribbonTab(t("sessionInner.office.file"));
  tabs.appendChild(tabHome);
  tabs.appendChild(tabView);
  tabs.appendChild(tabFile);

  const pageHome = document.createElement("div");
  pageHome.className = "si-office-rpage";
  const pageView = document.createElement("div");
  pageView.className = "si-office-rpage";
  const pageFile = document.createElement("div");
  pageFile.className = "si-office-rpage";
  pages.appendChild(pageHome);
  pages.appendChild(pageView);
  pages.appendChild(pageFile);

  /* Home — find, and whatever this app can actually do with the document. */
  const gFind = ribbonGroup(t("sessionInner.office.find"));
  const findBtn = ribbonBtn("search", t("sessionInner.office.find"), t("sessionInner.office.find"));
  const findPrevBtn = ribbonBtn("chevron-up", t("sessionInner.office.findPrev"));
  const findNextBtn = ribbonBtn("chevron-down", t("sessionInner.office.findNext"));
  gFind.row.appendChild(findBtn);
  gFind.row.appendChild(findPrevBtn);
  gFind.row.appendChild(findNextBtn);
  pageHome.appendChild(gFind.el);

  const gApp = ribbonGroup(t("sessionInner.office.tools"));
  const outlineBtn = ribbonBtn("list-tree", t("sessionInner.office.outline"));
  outlineBtn.disabled = true;
  const presentBtn = ribbonBtn("play", t("sessionInner.office.present"));
  if (app === "word") gApp.row.appendChild(outlineBtn);
  if (app === "ppt") gApp.row.appendChild(presentBtn);
  /* Excel has no command of its own until renderExcel registers the CSV
     export, so its group stays out of the ribbon until then. */
  gApp.el.hidden = app === "excel";
  pageHome.appendChild(gApp.el);

  /* View — zoom, in the ribbon as well as in the status bar (both read the
     same handlers, so they can never disagree). */
  const gZoom = ribbonGroup(t("sessionInner.office.zoom"));
  const rZoomOut = ribbonBtn("zoom-out", t("sessionInner.office.zoomOut"));
  const rZoomIn = ribbonBtn("zoom-in", t("sessionInner.office.zoomIn"));
  const rFit = ribbonBtn("move-horizontal", t("sessionInner.office.fitWidth"));
  rZoomOut.addEventListener("click", () => zoomDeltaImpl?.(-1));
  rZoomIn.addEventListener("click", () => zoomDeltaImpl?.(1));
  rFit.addEventListener("click", () => zoomFitImpl?.());
  gZoom.row.appendChild(rZoomOut);
  gZoom.row.appendChild(rZoomIn);
  gZoom.row.appendChild(rFit);
  pageView.appendChild(gZoom.el);

  /* File — the two actions that leave the viewer. */
  const gFile = ribbonGroup(t("sessionInner.office.file"));
  const rReveal = ribbonBtn("folder-open", t("sessionInner.office.reveal"));
  rReveal.disabled = !canTouchDisk;
  rReveal.addEventListener("click", () => {
    if (opts.filePath) void shellBridge()?.revealPath?.(opts.filePath);
  });
  const rOpen = ribbonBtn("external-link", t("sessionInner.office.openExternal"));
  rOpen.disabled = !canTouchDisk;
  rOpen.addEventListener("click", () => {
    if (opts.filePath) void shellBridge()?.openPath?.(opts.filePath);
  });
  gFile.row.appendChild(rReveal);
  gFile.row.appendChild(rOpen);
  pageFile.appendChild(gFile.el);

  const ribbonPages = [pageHome, pageView, pageFile];
  const ribbonTabs = [tabHome, tabView, tabFile];
  const selectTab = (idx: number) => {
    ribbonTabs.forEach((tb, i) => {
      tb.classList.toggle("active", i === idx);
      tb.setAttribute("aria-selected", i === idx ? "true" : "false");
    });
    ribbonPages.forEach((pg, i) => pg.classList.toggle("active", i === idx));
  };
  ribbonTabs.forEach((tb, i) => tb.addEventListener("click", () => selectTab(i)));
  selectTab(0);

  ribbon.appendChild(tabs);
  ribbon.appendChild(pages);

  /* Body: optional outline rail + scrollable content. */
  const body = document.createElement("div");
  body.className = "si-office-body";
  const side = document.createElement("aside");
  side.className = "si-office-side";
  const content = document.createElement("div");
  content.className = "si-office-content";
  body.appendChild(side);
  body.appendChild(content);

  root.appendChild(titlebar);
  root.appendChild(ribbon);
  root.appendChild(body);

  const findbar = buildFindBar(
    (q) => findImpl?.search(q),
    (dir) => findImpl?.step(dir),
    () => findImpl?.clear(),
  );
  root.appendChild(findbar.bar);
  findBtn.addEventListener("click", () => (findbar.isOpen() ? findbar.close() : findbar.open()));
  findPrevBtn.addEventListener("click", () => findImpl?.step(-1));
  findNextBtn.addEventListener("click", () => findImpl?.step(1));

  const zoom = buildZoomBar(
    (dir) => zoomDeltaImpl?.(dir),
    () => zoomFitImpl?.(),
    (pct) => zoomSetImpl?.(pct),
  );
  root.appendChild(zoom.el);

  /* Floating prev/next pager (PPT only). */
  const pptNav = document.createElement("div");
  pptNav.className = "si-office-ppt-nav hidden";
  const pagerPrev = toolBtn("chevron-left", t("sessionInner.office.findPrev"));
  const pagerNext = toolBtn("chevron-right", t("sessionInner.office.findNext"));
  const pptCounter = document.createElement("span");
  pptCounter.className = "si-office-ppt-counter";
  pptCounter.textContent = "1 / 1";
  pagerPrev.addEventListener("click", () => pptNavImpl?.(-1));
  pagerNext.addEventListener("click", () => pptNavImpl?.(1));
  pptNav.appendChild(pagerPrev);
  pptNav.appendChild(pptCounter);
  pptNav.appendChild(pagerNext);
  root.appendChild(pptNav);

  const chrome: OfficeChrome = {
    root,
    side,
    outlineBtn,
    presentBtn,
    pptCounter,
    pptNavBind: (fn) => {
      pptNavImpl = fn;
    },
    find: Object.assign(findbar, {
      bind: (impl: FindImpl) => {
        findImpl = impl;
      },
    }),
    zoom,
    zoomDeltaBind: (fn) => {
      zoomDeltaImpl = fn;
    },
    zoomFitBind: (fn) => {
      zoomFitImpl = fn;
    },
    zoomSetBind: (fn) => {
      zoomSetImpl = fn;
    },
    extraBtn: (icon, btnTitle, onClick, hint) => {
      const b = ribbonBtn(icon, btnTitle, hint);
      b.addEventListener("click", onClick);
      gApp.row.appendChild(b);
      gApp.el.hidden = false;
      return b;
    },
    onDestroy,
  };

  /* ── Editing: ribbon buttons are thin clients of the three plugin tools ──
     Word -> `document` (ea-tool-document), Excel -> `spreadsheet`
     (ea-tool-spreadsheet), PowerPoint -> `presentation` (ea-tool-presentation).
     A click sends one `document_edit` frame; the server runs the real plugin
     tool on the file on disk and answers `document_edit_result`; on success we
     reload the bytes and re-mount.  No second editor implementation. */
  let editSeq = 0;

  /** Live tool feed shown in `.si-office-side`: every edit the viewer sends
   *  plus every agent tool call on the three Office tools, mirrored by
   *  `stream.ts` as `office-tool-event` (phase start / delta / end / progress /
   *  result).  Entries are grouped by tool-call id. */
  interface FeedEntry {
    phase: "pending" | "running" | "done" | "error";
    tool: string;
    action: string;
    detail: string;
    result: string;
    error: string;
    startedAt: number;
  }
  const feed = new Map<string, FeedEntry>();
  let feedOpen = false;

  const ensureFeedRail = (): HTMLElement => {
    let rail = side.querySelector(".si-office-feed-rail") as HTMLElement | null;
    if (rail) return rail;
    rail = document.createElement("div");
    rail.className = "si-office-feed-rail";
    const head = document.createElement("div");
    head.className = "si-office-feed-head";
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
      list = document.createElement("div");
      list.className = "si-office-feed-list";
      rail.appendChild(list);
    }
    if (feed.size === 0) {
      list.innerHTML = `<span class="si-office-feed-empty">${t("sessionInner.office.activityEmpty")}</span>`;
      return;
    }
    const entries = [...feed.values()].sort((a, b) => a.startedAt - b.startedAt);
    list.innerHTML = "";
    for (const e of entries) {
      const row = document.createElement("div");
      row.className = `si-office-feed-item si-office-feed-${e.phase}`;
      const dot = document.createElement("span");
      dot.className = "si-office-feed-dot";
      const body = document.createElement("div");
      body.className = "si-office-feed-body";
      const tl = document.createElement("div");
      tl.className = "si-office-feed-tool";
      tl.textContent = `${e.tool}${e.action ? " · " + e.action : ""}`;
      const sub = document.createElement("div");
      sub.className = "si-office-feed-status";
      const time = new Date(e.startedAt).toTimeString().slice(0, 8);
      sub.textContent = `${time} · ${t("sessionInner.office.feed" + (e.phase === "pending" ? "Queued" : e.phase === "running" ? "Running" : e.phase === "done" ? "Done" : "Failed"))}`;
      body.appendChild(tl);
      body.appendChild(sub);
      if (e.detail || e.result || e.error) {
        const msg = document.createElement("div");
        msg.className = "si-office-feed-msg";
        msg.textContent = (e.error || e.result || e.detail).split(/\r?\n/)[0].slice(0, 160);
        body.appendChild(msg);
      }
      row.appendChild(dot);
      row.appendChild(body);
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

  const editPending = new Map<string, { resolve: (r: { ok: boolean; result: string }) => void; timer: number }>();

  const onEditResult = (ev: Event) => {
    const detail = (ev as CustomEvent).detail as DocumentEditResult | undefined;
    if (!detail || detail.type !== "document_edit_result") return;
    const pending = editPending.get(detail.request_id);
    if (!pending) return;
    window.clearTimeout(pending.timer);
    editPending.delete(detail.request_id);
    pending.resolve({ ok: detail.ok, result: detail.ok ? detail.result : detail.error || detail.result });
  };
  window.addEventListener("document-edit-result", onEditResult);
  onDestroy.push(() => window.removeEventListener("document-edit-result", onEditResult));

  chrome.runEdit = (tool, action, params, prompt) => {
    if (!opts.filePath) {
      return Promise.resolve({ ok: false, result: "Missing file path" });
    }
    const requestId = `edit-${Date.now()}-${++editSeq}`;
    const entry: FeedEntry = {
      phase: "pending",
      tool,
      action,
      detail: "",
      result: "",
      error: "",
      startedAt: Date.now(),
    };
    feed.set(requestId, entry);
    showFeedRail();
    renderFeed();

    return new Promise((resolve) => {
      const timer = window.setTimeout(() => {
        editPending.delete(requestId);
        entry.phase = "error";
        entry.error = "timeout";
        renderFeed();
        resolve({ ok: false, result: "timeout" });
      }, 30000);
      editPending.set(requestId, {
        resolve: (r) => {
          entry.phase = r.ok ? "done" : "error";
          entry.result = r.result;
          if (!r.ok) entry.error = r.result;
          renderFeed();
          // Surface the plugin tool's own result/error briefly: the ribbon
          // button is not inside the chat transcript.
          const firstLine = (r.result || "").split(/\r?\n/)[0].slice(0, 160);
          showToast(`${prompt}${firstLine ? " · " + firstLine : ""}`, "", r.ok ? "success" : "error", tool);
          if (r.ok) {
            // The plugin tool wrote the file; ask the host (or our own
            // reload()) to re-read and re-mount so the view shows the new
            // content and can be edited again.
            if (opts.reload) void opts.reload();
            else void reload();
          }
          resolve(r);
        },
        timer,
      });
      sendDocumentEdit(requestId, tool, action, opts.filePath as string, params, prompt);
    });
  };

  /* Live feed from agent turns: `stream.ts` mirrors tool_call_start/delta/
     end/progress/result for the three Office tools as `office-tool-event`. */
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
        // Only surface calls that touch the file this viewer has open.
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
  onDestroy.push(() => window.removeEventListener("office-tool-event", onOfficeTool));

  const destroy = () => {
    for (const [, p] of editPending) window.clearTimeout(p.timer);
    editPending.clear();
    onDestroy.forEach((fn) => fn());
    root.remove();
  };

  host.appendChild(root);

  safeCreateIcons(root);

  /* Parse + render. Throws propagate to the caller's error state. */
  if (app === "word") {
    await renderWord(content, opts.buffer, chrome);
  } else if (app === "excel") {
    await renderExcel(content, opts.buffer, opts.fileName, chrome);
  } else {
    pptNav.classList.remove("hidden");
    await renderPPT(content, opts.buffer, chrome);
  }

  safeCreateIcons(root);

  /* Re-read the file from disk and re-mount in place.  Used after a plugin
     edit so the rendered view reflects the file that was just written.  The
     host (`session_inner.ts`) passes `opts.reload` (it owns the container and
     its cleanup handle); a standalone mount re-reads through the bridge. */
  const reload = async (): Promise<void> => {
    if (opts.reload) {
      await opts.reload();
      return;
    }
    const api = shellBridge() as unknown as {
      readFileBase64?: (p: string) => Promise<{ data?: string }>;
    };
    if (!opts.filePath || !api?.readFileBase64) return;
    const res = await api.readFileBase64(opts.filePath);
    if (!res?.data) return;
    const bytes = Uint8Array.from(atob(res.data), (c) => c.charCodeAt(0));
    const next = await mountOfficeViewer(host, { ...opts, buffer: bytes.buffer as ArrayBuffer });
    root.replaceWith(next.root);
    // Keep the surviving handle addressable from the host's cleanup slot.
    (host as any).__officeCleanup = next.destroy;
    destroy();
  };

  return { root, destroy, reload };
}
