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
 * Office document viewer with a Microsoft Office 365-style chrome.
 *
 * Hosts one of three app views (Word / Excel / PowerPoint) picked by file
 * extension, each inside a shared chrome: an app-colored top bar (file name
 * plus per-app toolbar), an optional find bar, the content area and a status
 * bar carrying zoom controls and document stats.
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
import { smoothScrollBehavior } from "../core/motion.js";

export interface OfficeViewerOptions {
  /** Lowercased extension: doc/docx/xls/xlsx/ppt/pptx. */
  ext: string;
  buffer: ArrayBuffer;
  fileName: string;
}

export interface OfficeViewerHandle {
  root: HTMLElement;
  destroy: () => void;
}

interface AppMeta {
  icon: string;
  label: string;
}

const APPS: Record<"word" | "excel" | "ppt", AppMeta> = {
  word: { icon: "file-text", label: "Word" },
  excel: { icon: "table-2", label: "Excel" },
  ppt: { icon: "presentation", label: "PowerPoint" },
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

/** Shared status bar: stats slot on the left, zoom group on the right. */
interface ZoomBarController {
  el: HTMLElement;
  setLabel: (pct: number) => void;
  setStats: (text: string) => void;
}

function buildZoomBar(
  onDelta: (dir: number) => void,
  onFit: () => void,
): { el: HTMLElement; setLabel: (pct: number) => void; setStats: (text: string) => void } {
  const el = document.createElement("div");
  el.className = "si-office-statusbar";

  const stats = document.createElement("span");
  stats.className = "si-office-stats";

  const grp = document.createElement("div");
  grp.className = "si-office-zoomgrp";
  const out = toolBtn("zoom-out", t("sessionInner.office.zoomOut"));
  const label = document.createElement("button");
  label.type = "button";
  label.className = "si-office-zoomlabel";
  label.textContent = "100%";
  label.title = t("sessionInner.office.fitWidth");
  const zoomIn = toolBtn("zoom-in", t("sessionInner.office.zoomIn"));
  const fit = toolBtn("move-horizontal", t("sessionInner.office.fitWidth"));
  out.addEventListener("click", () => onDelta(-1));
  zoomIn.addEventListener("click", () => onDelta(1));
  label.addEventListener("click", onFit);
  fit.addEventListener("click", onFit);
  grp.appendChild(out);
  grp.appendChild(label);
  grp.appendChild(zoomIn);
  grp.appendChild(fit);

  el.appendChild(stats);
  el.appendChild(grp);

  return {
    el,
    setLabel: (pct) => {
      label.textContent = `${Math.round(pct)}%`;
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
  extraBtn: (icon: string, title: string, onClick: () => void) => HTMLButtonElement;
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
 * Mounts an Office 365-style viewer into `host`. The caller has already
 * fetched the file bytes; all parse/render work happens here.
 */
export async function mountOfficeViewer(host: HTMLElement, opts: OfficeViewerOptions): Promise<OfficeViewerHandle> {
  const app = appForExt(opts.ext);
  const meta = APPS[app];

  const root = document.createElement("div");
  root.className = "si-office-app";
  root.dataset.app = app;

  /* Top bar: app glyph + file name + app toolbar. */
  const topbar = document.createElement("div");
  topbar.className = "si-office-topbar";
  const appIcon = document.createElement("span");
  appIcon.className = "si-office-appicon";
  appIcon.innerHTML = lucideIcon(meta.icon);
  const title = document.createElement("span");
  title.className = "si-office-title";
  title.textContent = opts.fileName;
  title.title = opts.fileName;
  const toolbar = document.createElement("div");
  toolbar.className = "si-office-toolbar";
  topbar.appendChild(appIcon);
  topbar.appendChild(title);
  topbar.appendChild(toolbar);

  /* Body: optional outline rail + scrollable content. */
  const body = document.createElement("div");
  body.className = "si-office-body";
  const side = document.createElement("aside");
  side.className = "si-office-side";
  const content = document.createElement("div");
  content.className = "si-office-content";
  body.appendChild(side);
  body.appendChild(content);

  root.appendChild(topbar);
  root.appendChild(body);

  const outlineBtn = toolBtn("list-tree", t("sessionInner.office.outline"));
  outlineBtn.disabled = true;
  if (app !== "word") outlineBtn.hidden = true;
  const presentBtn = toolBtn("play", t("sessionInner.office.present"));
  if (app !== "ppt") presentBtn.hidden = true;
  const findBtn = toolBtn("search", t("sessionInner.office.find"));
  toolbar.appendChild(outlineBtn);
  toolbar.appendChild(presentBtn);
  toolbar.appendChild(findBtn);

  const onDestroy: Array<() => void> = [];
  let findImpl: FindImpl | null = null;
  const findbar = buildFindBar(
    (q) => findImpl?.search(q),
    (dir) => findImpl?.step(dir),
    () => findImpl?.clear(),
  );
  root.appendChild(findbar.bar);
  findBtn.addEventListener("click", () => (findbar.isOpen() ? findbar.close() : findbar.open()));

  let zoomDeltaImpl: ((dir: number) => void) | null = null;
  let zoomFitImpl: (() => void) | null = null;
  const zoom = buildZoomBar(
    (dir) => zoomDeltaImpl?.(dir),
    () => zoomFitImpl?.(),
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
  let pptNavImpl: ((dir: number) => void) | null = null;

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
    extraBtn: (icon, btnTitle, onClick) => {
      const b = toolBtn(icon, btnTitle);
      b.addEventListener("click", onClick);
      toolbar.insertBefore(b, findBtn);
      return b;
    },
    onDestroy,
  };

  const destroy = () => {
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

  return { root, destroy };
}
