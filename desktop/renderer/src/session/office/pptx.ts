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
 * Slides app for the Office viewer: a live .pptx deck viewer and editor.
 *
 * Slides render through pptx-to-html; the thumbnail rail (drag to reorder),
 * stage, slide-sorter grid, presenter mode, keyboard paging and zoom sit on
 * the shared Office chrome. On top of viewing, the app is genuinely editable:
 *
 *   - text blocks on the stage map back to their `<a:p>` paragraphs in the
 *     slide XML (`pptx_text.ts`); click or focus a mapped block to edit it in
 *     place, with undo / redo;
 *   - structural operations (`pptx_slides.ts`) — new blank slide, duplicate,
 *     delete, reorder, insert text box — patch the in-memory working package
 *     and re-render the deck in place; they mark the deck dirty and are
 *     persisted together with text edits by the single Save action (button or
 *     Ctrl+S), never automatically;
 *   - saving rewrites only the edited paragraphs' text runs inside the
 *     original package, preserving theme, masters, layouts, notes and media,
 *     and writes the file silently with no loading screen;
 *   - find across slides jumps to the matching slide and highlights the hits.
 */

import { pptxToHtml } from "@jvmr/pptx-to-html";
import { t } from "../../features/i18n.js";
import { lucideIcon } from "../../ui/primitives.js";
import {
  bytesToBase64,
  clearHighlights,
  createTextFinder,
  Dialog,
  el,
  openColorPickerPopover,
  openPopover,
  shellBridge,
  type FindImpl,
  type OfficeAppEnv,
  type OfficeAppHandle,
  type RibbonBig,
  type RibbonColor,
  type RibbonGroupSpec,
  type RibbonMenu,
  type RibbonPageSpec,
  type RibbonRow,
  type RibbonSelect,
  type RibbonSmall,
  type StatusAction,
} from "./chrome.js";
import {
  applyPptxFormatEdits,
  applyPptxTextEdits,
  applyParagraphHyperlinks,
  readSlideParagraphs,
  type ParagraphFormat,
  type SlideFormatEdit,
  type SlideParagraph,
} from "./pptx_text.js";
import {
  addBlankSlide,
  addPicture,
  addShape,
  addTable,
  addTextBox,
  deleteSlide,
  duplicateSlide,
  listSlideLayouts,
  moveSlide,
  readAllSlideShapes,
  reorderShapeAtParagraph,
  reorderShapeAtIndex,
  resetSlide,
  setShapeGeometry,
  setSlideLayout,
  type SlideLayoutInfo,
  type SlideShapeInfo,
} from "./pptx_slides.js";
import {
  addSlideComment,
  applyAnimations,
  applyTheme,
  applyThemePreset,
  applyTransition,
  deleteSlideComment,
  getDeckLockSalt,
  readDeckInfo,
  setDeckFinal,
  setDeckLock,
  setDeckSections,
  setHiddenSlides,
  setSlideBackground,
  setSlideNotes,
  setSlideSize,
  THEME_PRESETS,
  type AnimationSpec,
  type DeckInfo,
  type SlideMeta,
  type ThemePreset,
  type TransitionSpec,
} from "./pptx_deck.js";

const BASE_W = 960;
const BASE_H = 540;

interface SlideHit {
  slide: number;
  /** Occurrence index of the hit inside the slide's paragraph texts. */
  occurrence: number;
}

/** Edit recorded by a text commit; the paragraph itself holds the live text. */
interface TextCommit {
  slide: number;
  para: number;
  before: string;
  after: string;
}

function toArrayBuffer(bytes: Uint8Array): ArrayBuffer {
  return bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
}

function escapeForHtml(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

export async function mountPptx(env: OfficeAppEnv): Promise<OfficeAppHandle> {
  const editable = env.ext === "pptx" && !!env.filePath && !!shellBridge()?.writeFileBase64;

  let baseW = BASE_W;
  let baseH = BASE_H;
  const cleanups: Array<() => void> = [];
  const onDestroy = (fn: () => void) => cleanups.push(fn);
  const onCleanup = (fn: () => void) => cleanups.push(fn);

  if (!editable) {
    env.content.appendChild(
      el(
        "div",
        "si-office-readonly-note",
        t(env.ext === "ppt" ? "sessionInner.office.legacyPpt" : "sessionInner.office.readOnlyNote"),
      ),
    );
  }

  const viewer = el("div", "si-office-ppt-viewer");
  const rail = el("div", "si-office-ppt-rail");
  const stage = el("div", "si-office-ppt-stage");
  const grid = el("div", "si-office-grid hidden");
  viewer.appendChild(rail);
  viewer.appendChild(stage);
  env.content.appendChild(viewer);
  env.root.appendChild(grid);

  /* Container selection overlay: one box + 8 resize handles positioned over the
     selected shape in viewer coordinates (outside the clipped slide). */
  const shapeLayer = el("div", "si-office-ppt-shape-layer");
  const selBox = el("div", "si-ppt-selbox hidden");
  const HANDLE_DIRS = ["nw", "n", "ne", "e", "se", "s", "sw", "w"] as const;
  const handles: HTMLElement[] = HANDLE_DIRS.map((dir) => {
    const h = el("span", `si-ppt-handle si-ppt-handle-${dir}`);
    h.dataset.dir = dir;
    selBox.appendChild(h);
    return h;
  });
  shapeLayer.appendChild(selBox);
  viewer.appendChild(shapeLayer);

  const counter = env.pager.querySelector(".si-office-ppt-counter") as HTMLElement | null;

  /* ── Deck state (rebuilt in place after every structural edit) ──── */
  const thumbs: HTMLElement[] = [];
  const stageSlides: HTMLElement[] = [];
  const inners: HTMLElement[] = [];
  let paragraphLists: SlideParagraph[][] = [];
  let savedTexts: string[][] = [];
  let liveTexts: string[][] = [];
  /** Rendered slide HTML, cached so drag-reorder can repaint without re-parsing. */
  let slideHtmlCache: string[] = [];
  let total = 0;
  let statusShow: StatusAction | null = null;
  let deckInfo: DeckInfo = { cx: 9144000, cy: 6858000, theme: "office-blue", final: false, locked: false, sections: [], slides: [] };
  let layouts: SlideLayoutInfo[] = [];
  /** View aids toggled from the View tab. */
  const viewAids = { grid: false, guides: false, ruler: false };
  /** Presenter / slideshow settings (session-scoped). */
  const showSettings = { loop: false, showHidden: false, useTimings: true, presenter: false, range: null as null | [number, number] };
  let notesView = false;
  let notesPane: HTMLElement | null = null;
  let rulerTop: HTMLElement | null = null;
  let rulerLeft: HTMLElement | null = null;
  let aidsLayer: HTMLElement | null = null;
  /** Slide range being presented (custom show / rehearsal), or null for whole deck. */
  let showRange: number[] | null = null;
  let rehearsing = false;
  let rehearseStart = 0;
  const recordedTimings = new Map<number, number>();
  let drawLayer: HTMLCanvasElement | null = null;
  let drawMode = false;
  let commentJump = 0;
  /** Copied paragraph formatting for the Format Painter. */
  let painterFormat: ParagraphFormat | null = null;
  /** Persisted deck lock hash (edit protection stored in deck custom meta). */
  let deckLocked = false;
  const slideMeta = (idx: number): SlideMeta | null => deckInfo.slides[idx] ?? null;
  const transitionOf = (idx: number): TransitionSpec | null => slideMeta(idx)?.transition ?? null;
  const animationsOf = (idx: number): AnimationSpec[] => slideMeta(idx)?.animations ?? [];

  const syncBaseSize = () => {
    const ratio = deckInfo.cy && deckInfo.cx ? deckInfo.cy / deckInfo.cx : 9 / 16;
    baseH = Math.round(baseW * ratio);
  };

  let activeIdx = 0;
  let fitMode = true;
  let zoomFactor = 1;
  let dirty = false;
  const pendingEdits = new Map<number, Map<number, string>>();
  /** Live merged direct formatting per paragraph (`slide:para`). */
  const liveFormats = new Map<string, ParagraphFormat>();
  /** Formatting patches not yet folded into the working package bytes. */
  const pendingFormats = new Map<number, Map<number, ParagraphFormat>>();
  /** Text block the Home-tab font / paragraph commands act on. */
  let activeText: { slide: number; para: number } | null = null;
  /** Shape (container) selected on the stage; commands act on the whole container. */
  let selectedShape: { slide: number; shape: number } | null = null;
  /** Paragraph whose text caret is active (typing mode inside a container). */
  let editingText: { slide: number; para: number } | null = null;
  /** Top-level shape map of every slide, in spTree order. */
  let shapeLists: SlideShapeInfo[][] = [];
  interface SlideShapeMap {
    shapeToEl: Map<number, HTMLElement>;
    elToShape: Map<HTMLElement, SlideShapeInfo>;
  }
  const shapeMaps = new Map<number, SlideShapeMap>();
  const undoStack: TextCommit[] = [];
  const redoStack: TextCommit[] = [];
  const bindings = new Map<string, { el: HTMLElement }>();
  const boundSlides = new Set<number>();
  const bindingKey = (slide: number, para: number) => `${slide}:${para}`;

  const markDirty = () => {
    if (!dirty) {
      dirty = true;
      env.setDirty(true);
    }
  };

  const setPagerCounter = () => {
    if (counter) counter.textContent = `${total ? activeIdx + 1 : 0} / ${total}`;
  };

  /* ── Zoom / fit ────────────────────────────────────────────────── */
  const fitStage = () => {
    const slideEl = stageSlides[activeIdx];
    if (!slideEl) return;
    const availW = stage.clientWidth - 48;
    const availH = stage.clientHeight - 40;
    const base = availW > 0 && availH > 0 ? Math.min(availW / baseW, availH / baseH) : 0.5;
    const scale = Math.max(0.05, fitMode ? base : base * zoomFactor);
    inners[activeIdx].style.transform = `scale(${scale})`;
    slideEl.style.width = `${baseW * scale}px`;
    slideEl.style.height = `${baseH * scale}px`;
    env.status.setLabel(scale * 100);
    updateSelectionOverlay();
  };

  const stageRo = new ResizeObserver(() => {
    fitStage();
    if (presentLayer) fitPresent();
  });
  stageRo.observe(stage);
  onDestroy(() => stageRo.disconnect());

  env.status.bind(
    (dir) => {
      fitMode = false;
      zoomFactor = Math.min(3, Math.max(0.5, Math.round((zoomFactor + dir * 0.1) * 10) / 10));
      fitStage();
    },
    () => {
      fitMode = true;
      zoomFactor = 1;
      fitStage();
    },
  );

  /* ── Presenter mode ────────────────────────────────────────────── */
  let presentLayer: HTMLElement | null = null;
  let presentInner: HTMLElement | null = null;
  let presentNum: HTMLElement | null = null;
  let presentRo: ResizeObserver | null = null;
  let presentSide: HTMLElement | null = null;
  let presentAutoTimer: number | null = null;
  let presentClock: number | null = null;
  let presentClockEl: HTMLElement | null = null;
  let rehearseSlideStart = 0;

  const showOrder = (): number[] => {
    let list = showRange && showRange.length ? showRange.filter((i) => i >= 0 && i < total) : Array.from({ length: total }, (_, i) => i);
    if (!showSettings.showHidden) {
      const visible = list.filter((i) => !slideMeta(i)?.hidden);
      if (visible.length) list = visible;
    }
    return list;
  };

  const showStep = (delta: number) => {
    const order = showOrder();
    if (!order.length) return;
    const pos = order.indexOf(activeIdx);
    let nextPos = pos < 0 ? (delta > 0 ? 0 : order.length - 1) : pos + delta;
    if (nextPos >= order.length) {
      if (showSettings.loop || rehearsing) nextPos = 0;
      else {
        exitPresent();
        return;
      }
    }
    if (nextPos < 0) nextPos = order.length - 1;
    presentGo(order[nextPos]);
  };

  const applyPresentAnimations = () => {
    if (!presentInner) return;
    const anim = animationsOf(activeIdx)[0];
    const root = (presentInner.firstElementChild as HTMLElement | null) || presentInner;
    const items = Array.from(root.children) as HTMLElement[];
    if (!anim || anim.effect === "none") {
      for (const it of items) it.classList.remove("si-anim-item");
      return;
    }
    items.forEach((it, i) => {
      it.classList.add("si-anim-item", `si-anim-${anim.effect}`);
      it.style.animationDuration = `${anim.duration}ms`;
      it.style.animationDelay = `${anim.delay + i * 160}ms`;
    });
  };

  const renderPresent = () => {
    if (!presentInner || !inners[activeIdx]) return;
    presentInner.innerHTML = inners[activeIdx].innerHTML;
    presentInner.querySelectorAll("[contenteditable]").forEach((n) => {
      n.removeAttribute("contenteditable");
      n.removeAttribute("title");
      n.classList.remove("si-ppt-selected");
    });
    applyPresentAnimations();
  };

  const renderPresentSide = () => {
    if (!presentSide) return;
    if (!showSettings.presenter) {
      presentSide.classList.add("hidden");
      return;
    }
    presentSide.classList.remove("hidden");
    const order = showOrder();
    const pos = order.indexOf(activeIdx);
    const nextIdx = pos >= 0 && pos + 1 < order.length ? order[pos + 1] : -1;
    const nextHtml = nextIdx >= 0 ? slideHtmlCache[nextIdx] || "" : "";
    presentSide.innerHTML =
      `<div class="si-present-side-block"><div class="si-present-side-cap">${escapeForHtml(t("sessionInner.office.nextSlide"))}</div><div class="si-present-side-next">${nextHtml || `<span>${escapeForHtml(t("sessionInner.office.endOfShow"))}</span>`}</div></div>` +
      `<div class="si-present-side-block grow"><div class="si-present-side-cap">${escapeForHtml(t("sessionInner.office.speakerNotes"))}</div><div class="si-present-side-notes">${escapeForHtml(slideMeta(activeIdx)?.notes || t("sessionInner.office.notesPlaceholder"))}</div></div>` +
      `<div class="si-present-side-block"><div class="si-present-side-cap">${escapeForHtml(t("sessionInner.office.timer"))}</div><div class="si-present-side-timer">00:00</div></div>`;
    presentClockEl = presentSide.querySelector(".si-present-side-timer") as HTMLElement | null;
  };

  const fitPresent = () => {
    if (!presentLayer || !presentInner) return;
    const sideW = showSettings.presenter && presentSide && !presentSide.classList.contains("hidden") ? presentSide.getBoundingClientRect().width + 16 : 0;
    const availW = Math.max(200, presentLayer.clientWidth - sideW);
    const scale = Math.min(availW / baseW, presentLayer.clientHeight / baseH) || 1;
    presentInner.style.transform = `scale(${scale})`;
    const wrap = presentInner.parentElement;
    if (wrap) {
      wrap.style.width = `${baseW * scale}px`;
      wrap.style.height = `${baseH * scale}px`;
    }
  };

  const stopPresentTimers = () => {
    if (presentAutoTimer) window.clearTimeout(presentAutoTimer);
    presentAutoTimer = null;
    if (presentClock) window.clearInterval(presentClock);
    presentClock = null;
    presentClockEl = null;
  };

  const exitPresent = () => {
    if (!presentLayer) return;
    const wasRehearsing = rehearsing;
    if (wasRehearsing) {
      recordedTimings.set(activeIdx, Math.max(1000, Date.now() - rehearseSlideStart));
    }
    stopPresentTimers();
    const layer = presentLayer;
    if (document.fullscreenElement === layer) void document.exitFullscreen().catch(() => {});
    presentRo?.disconnect();
    presentRo = null;
    layer.remove();
    presentLayer = null;
    presentInner = null;
    presentNum = null;
    presentSide = null;
    env.root.classList.remove("presenting");
    statusShow?.setActive(false);
    if (wasRehearsing) void finishRehearsal();
    ribbon.refresh();
  };

  const presentGo = (idx: number) => {
    const order = showOrder();
    if (rehearsing && presentLayer) recordedTimings.set(activeIdx, Math.max(1000, Date.now() - rehearseSlideStart));
    if (presentAutoTimer) window.clearTimeout(presentAutoTimer);
    presentAutoTimer = null;
    const target = order.includes(idx) ? idx : Math.min(total - 1, Math.max(0, idx));
    activeIdx = target;
    rehearseSlideStart = Date.now();
    renderPresent();
    renderPresentSide();
    if (presentNum) presentNum.textContent = `${activeIdx + 1} / ${total}`;
    fitPresent();
    setPagerCounter();
    thumbs.forEach((node, i) => node.classList.toggle("active", i === activeIdx));
    stageSlides.forEach((node, i) => node.classList.toggle("active", i === activeIdx));
    fitStage();
    ensureBindings(activeIdx);
    reapplyFind();
    const tr = transitionOf(activeIdx);
    if (presentLayer) {
      if (tr && tr.effect !== "none") {
        playShowSound(tr.sound || "");
        presentLayer.classList.remove(...TRANSITION_EFFECTS.map((x) => `si-present-trans-${x.id}`));
        void presentLayer.offsetWidth;
        presentLayer.classList.add(`si-present-trans-${tr.effect}`);
        const dur = tr.speed === "slow" ? 1200 : tr.speed === "fast" ? 400 : 750;
        window.setTimeout(() => presentLayer?.classList.remove(`si-present-trans-${tr.effect}`), dur);
      }
      if (!rehearsing && showSettings.useTimings && tr && tr.advanceAfterMs > 0) {
        presentAutoTimer = window.setTimeout(() => showStep(1), Math.max(300, tr.advanceAfterMs));
      }
    }
  };

  const enterPresent = () => {
    if (presentLayer) return;
    clearShapeSelection();
    const layer = el("div", "si-office-present");
    const slideWrap = el("div", "si-office-present-slide");
    const inner = el("div", "si-office-present-inner");
    slideWrap.appendChild(inner);
    const num = el("span", "si-office-present-num", `${activeIdx + 1} / ${total}`);
    layer.appendChild(slideWrap);
    const side = el("div", "si-present-side hidden");
    layer.appendChild(side);
    presentSide = side;
    layer.appendChild(num);
    layer.addEventListener("click", (e) => {
      if ((e.target as HTMLElement).closest(".si-present-side")) return;
      const rect = layer.getBoundingClientRect();
      const x = e.clientX - rect.left;
      if (x < rect.width * 0.3) showStep(-1);
      else if (x > rect.width * 0.7) showStep(1);
    });
    layer.addEventListener(
      "wheel",
      (e) => {
        if (Math.abs(e.deltaY) < 15) return;
        showStep(e.deltaY > 0 ? 1 : -1);
      },
      { passive: true },
    );
    const exitBtn = el("button", "si-office-present-exit", "×");
    exitBtn.type = "button";
    exitBtn.title = t("sessionInner.office.exitPresent");
    exitBtn.setAttribute("aria-label", t("sessionInner.office.exitPresent"));
    exitBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      exitPresent();
    });
    layer.appendChild(exitBtn);
    presentLayer = layer;
    presentInner = inner;
    presentNum = num;
    env.root.appendChild(layer);
    renderPresent();
    renderPresentSide();
    presentRo = new ResizeObserver(fitPresent);
    presentRo.observe(layer);
    fitPresent();
    env.root.classList.add("presenting");
    statusShow?.setActive(true);
    const started = Date.now();
    presentClock = window.setInterval(() => {
      if (presentSide) {
        const timer = presentSide.querySelector(".si-present-side-timer") as HTMLElement | null;
        if (timer) {
          const sec = Math.floor((Date.now() - started) / 1000);
          timer.textContent = `${String(Math.floor(sec / 60)).padStart(2, "0")}:${String(sec % 60).padStart(2, "0")}`;
        }
      }
    }, 500);
    rehearseSlideStart = started;
    ribbon.refresh();
    void layer.requestFullscreen?.().catch(() => {});
  };

  const togglePresent = () => (presentLayer ? exitPresent() : enterPresent());
  const startShow = () => {
    showRange = null;
    if (!presentLayer) {
      presentGo(showOrder()[0] ?? 0);
      enterPresent();
    }
  };

  const onFullscreenChange = () => {
    if (!document.fullscreenElement && presentLayer) exitPresent();
  };
  document.addEventListener("fullscreenchange", onFullscreenChange);
  onDestroy(() => document.removeEventListener("fullscreenchange", onFullscreenChange));

  /* ── Find across slides ────────────────────────────────────────── */
  let hits: SlideHit[] = [];
  let hitIdx = -1;
  let query = "";
  let stageFinder: ReturnType<typeof createTextFinder> | null = null;
  let stageFinderSlide = -1;

  const focusHit = () => {
    if (hitIdx < 0 || hitIdx >= hits.length) return;
    const hit = hits[hitIdx];
    if (hit.slide !== activeIdx) selectSlide(hit.slide);
    if (!stageFinder || stageFinderSlide !== hit.slide) {
      stageFinder = createTextFinder(inners[hit.slide]);
      stageFinderSlide = hit.slide;
    }
    stageFinder.search(query);
    for (let i = 0; i < hit.occurrence; i++) stageFinder.step(1);
    env.findbar.setCount(hitIdx, hits.length);
  };

  const reapplyFind = () => {
    if (!query || !hits.length) return;
    const hit = hits[hitIdx];
    if (!hit || hit.slide !== activeIdx) return;
    stageFinder = createTextFinder(inners[activeIdx]);
    stageFinderSlide = activeIdx;
    stageFinder.search(query);
    for (let i = 0; i < hit.occurrence; i++) stageFinder.step(1);
  };

  const finder: FindImpl = {
    search: (q) => {
      query = q.toLowerCase();
      hits = [];
      hitIdx = -1;
      clearHighlights();
      stageFinder = null;
      stageFinderSlide = -1;
      if (!query) return 0;
      for (let s = 0; s < total; s++) {
        let occurrence = 0;
        const list = liveTexts[s] ?? [];
        for (const text of list) {
          const lower = text.toLowerCase();
          let from = 0;
          for (;;) {
            const at = lower.indexOf(query, from);
            if (at === -1) break;
            hits.push({ slide: s, occurrence: occurrence++ });
            from = at + query.length;
          }
        }
      }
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
      hits = [];
      hitIdx = -1;
      query = "";
      clearHighlights();
      stageFinder = null;
      stageFinderSlide = -1;
    },
  };
  env.bindFind(finder);

  /* ── Paragraph ⇄ DOM text binding (in-place text editing) ──────── */

  /** Leaf-most blocks that hold visible text, in document order. */
  const leafTextBlocks = (root: HTMLElement): HTMLElement[] => {
    const out: HTMLElement[] = [];
    const walk = (node: Element) => {
      const hasTextChild = Array.from(node.children).some((c) => (c.textContent ?? "").trim().length > 0);
      if (!hasTextChild) {
        if ((node.textContent ?? "").trim().length > 0) out.push(node as HTMLElement);
        return;
      }
      for (const child of Array.from(node.children)) walk(child);
    };
    for (const child of Array.from(root.children)) walk(child);
    return out;
  };

  /** Copy side of the same slide (thumbnail, sorter grid). */
  const copyContainersFor = (slideIdx: number): HTMLElement[] => {
    const list: HTMLElement[] = [];
    const thumbInner = thumbs[slideIdx]?.querySelector(".si-office-ppt-thumb-inner");
    if (thumbInner) list.push(thumbInner as HTMLElement);
    const gridInner = grid.querySelector(`.si-office-grid-item[data-idx="${slideIdx}"] .si-office-grid-inner`);
    if (gridInner) list.push(gridInner as HTMLElement);
    return list;
  };

  const replaceCopyText = (containers: HTMLElement[], oldText: string, newText: string) => {
    const needle = oldText.trim();
    for (const container of containers) {
      for (const leaf of leafTextBlocks(container)) {
        if ((leaf.textContent ?? "").trim() === needle) leaf.textContent = newText;
      }
    }
  };

  const liveParaText = (slide: number, para: number): string => liveTexts[slide]?.[para] ?? "";

  /** Resolve a bound element's *current* slide/para (slide indices change on reorder). */
  const bindingPosOf = (el: HTMLElement): { slide: number; para: number } | null => {
    for (const [key, value] of bindings) {
      if (value.el !== el) continue;
      const [slide, para] = key.split(":").map(Number);
      return { slide, para };
    }
    return null;
  };

  const applyParaText = (slide: number, para: number, text: string, record: boolean) => {
    const before = liveParaText(slide, para);
    if (before === text && record) return;
    const binding = bindings.get(bindingKey(slide, para));
    if (!binding) return;
    if (record) {
      undoStack.push({ slide, para, before, after: text });
      if (undoStack.length > 200) undoStack.shift();
      redoStack.length = 0;
    }
    if (binding.el.textContent !== text) binding.el.textContent = text;
    replaceCopyText(copyContainersFor(slide), before, text);
    liveTexts[slide][para] = text;
    let map = pendingEdits.get(slide);
    if (!map) {
      map = new Map();
      pendingEdits.set(slide, map);
    }
    if (text === (savedTexts[slide]?.[para] ?? "")) map.delete(para);
    else map.set(para, text);
    if (map.size === 0) pendingEdits.delete(slide);
    markDirty();
    env.setHistory(() => undoStack.length > 0, () => redoStack.length > 0);
    env.quick.refresh();
  };

  const beginInlineEdit = (slideIdx: number, para: number) => {
    const binding = bindings.get(bindingKey(slideIdx, para));
    if (!binding) return;
    const info = shapeForPara(slideIdx, para);
    if (info) selectShape(info.index);
    const node = binding.el;
    node.focus();
    const range = document.createRange();
    range.selectNodeContents(node);
    const sel = window.getSelection();
    sel?.removeAllRanges();
    sel?.addRange(range);
  };

  const ensureBindings = (slideIdx: number) => {
    if (!editable || boundSlides.has(slideIdx)) return;
    boundSlides.add(slideIdx);
    const list = paragraphLists[slideIdx] ?? [];
    const leaves = leafTextBlocks(inners[slideIdx]);
    const used = new Set<HTMLElement>();
    for (let p = 0; p < list.length; p++) {
      const para = list[p];
      if (!para.editable) continue;
      const text = liveParaText(slideIdx, p).trim();
      if (!text) continue;
      const match = leaves.find((leaf) => !used.has(leaf) && (leaf.textContent ?? "").trim() === text);
      if (!match) continue;
      used.add(match);
      match.classList.add("si-ppt-text");
      match.dataset.para = String(p);
      match.setAttribute("contenteditable", "true");
      match.setAttribute("spellcheck", "false");
      bindings.set(bindingKey(slideIdx, p), { el: match });
      match.addEventListener("focus", () => {
        const pos = bindingPosOf(match);
        if (!pos) return;
        activeText = pos;
        editingText = pos;
        syncShapeSelectionForPara(pos);
        if (painterFormat) {
          const pf = painterFormat;
          painterFormat = null;
          applyFormat({ ...pf });
        }
        updateSelectionOverlay();
        ribbon.refresh();
      });
      match.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          match.blur();
          editingText = null;
          updateSelectionOverlay();
        } else if (e.key === "Escape") {
          e.preventDefault();
          const pos = bindingPosOf(match);
          if (pos) match.textContent = liveParaText(pos.slide, pos.para);
          match.blur();
          editingText = null;
          updateSelectionOverlay();
        }
      });
      match.addEventListener("blur", (e) => {
        const pos = bindingPosOf(match);
        if (!pos) return;
        const next = (match.textContent ?? "").replace(/\u00a0/g, " ");
        applyParaText(pos.slide, pos.para, next, true);
        const rel = e.relatedTarget as Element | null;
        const stayingInOfficeUi = !!rel?.closest(
          ".si-office-ribbon, .si-office-popover, .si-office-colorpop, .si-office-findbar, .si-office-dialog, .dialog-overlay, [role='dialog']",
        );
        if (stayingInOfficeUi) return;
        if (editingText && editingText.slide === pos.slide && editingText.para === pos.para) editingText = null;
        if (activeText && activeText.slide === pos.slide && activeText.para === pos.para) activeText = null;
        painterFormat = null;
        updateSelectionOverlay();
        ribbon.refresh();
      });
    }
  };

  /* ── Container (shape) selection ───────────────────────────────────
     Every slide-level shape rendered on the stage is one top-level DOM
     child of `.slide`. Selection targets that whole container: a single
     outline + 8 handles around the shape, formatting applies to all of
     its paragraphs, dragging moves it and handles resize it, and the new
     geometry is written back to the shape's `a:off` / `a:ext`. */
  const shapeInfo = (slide: number, index: number): SlideShapeInfo | null => shapeLists[slide]?.[index] ?? null;

  const shapeForPara = (slide: number, para: number): SlideShapeInfo | null => {
    const list = shapeLists[slide] ?? [];
    return list.find((s) => s.paraCount > 0 && para >= s.paraStart && para < s.paraStart + s.paraCount) ?? null;
  };

  const slideRootOf = (slideIdx: number): HTMLElement | null => (inners[slideIdx]?.querySelector(".slide") as HTMLElement | null) ?? null;

  const topContainerOf = (target: Element, slideIdx: number): HTMLElement | null => {
    const root = slideRootOf(slideIdx);
    if (!root) return null;
    let node: Element | null = target;
    while (node && node.parentElement !== root) node = node.parentElement;
    if (!node || node.parentElement !== root) return null;
    return node.classList.contains("si-ppt-shape") ? (node as HTMLElement) : null;
  };

  const domBox = (el: HTMLElement) => {
    const n = (v: string) => {
      const x = parseFloat(v);
      return Number.isFinite(x) ? x : 0;
    };
    return { x: n(el.style.left), y: n(el.style.top), cx: n(el.style.width), cy: n(el.style.height) };
  };

  /** Map every slide-level DOM container to its XML shape (paragraph range first, then geometry). */
  const ensureShapeMap = (slideIdx: number) => {
    if (!editable || shapeMaps.has(slideIdx)) return;
    const root = slideRootOf(slideIdx);
    if (!root) return;
    const containers = (Array.from(root.children) as HTMLElement[]).filter((c) => {
      const z = parseInt(c.style.zIndex || "", 10);
      return Number.isFinite(z) && z >= 20000;
    });
    if (!containers.length) return;
    for (const c of containers) c.classList.add("si-ppt-shape");
    const list = shapeLists[slideIdx] ?? [];
    const map: SlideShapeMap = { shapeToEl: new Map(), elToShape: new Map() };
    const used = new Set<HTMLElement>();
    const bindOne = (info: SlideShapeInfo, el: HTMLElement) => {
      used.add(el);
      el.dataset.shape = String(info.index);
      el.draggable = false;
      map.shapeToEl.set(info.index, el);
      map.elToShape.set(el, info);
    };
    /* 1. Shapes with text/tables: the bound paragraph lives inside its container. */
    for (const info of list) {
      if (info.paraCount <= 0) continue;
      for (let p = info.paraStart; p < info.paraStart + info.paraCount; p++) {
        const binding = bindings.get(bindingKey(slideIdx, p));
        if (!binding) continue;
        const c = topContainerOf(binding.el, slideIdx);
        if (c && !used.has(c)) {
          bindOne(info, c);
          break;
        }
      }
    }
    /* 2. Remaining shapes (pictures, plain shapes, charts): match by geometry. */
    const geometry = new Map<HTMLElement, ReturnType<typeof domBox>>();
    for (const c of containers) if (!used.has(c)) geometry.set(c, domBox(c));
    for (const info of list) {
      if (map.shapeToEl.has(info.index) || info.cx <= 0 || info.cy <= 0) continue;
      const gx = info.x / 9525;
      const gy = info.y / 9525;
      const gw = info.cx / 9525;
      const gh = info.cy / 9525;
      let best: HTMLElement | null = null;
      let bestD = Infinity;
      for (const [c, g] of geometry) {
        const d = Math.max(Math.abs(g.x - gx), Math.abs(g.y - gy), Math.abs(g.cx - gw), Math.abs(g.cy - gh));
        if (d < bestD) {
          bestD = d;
          best = c;
        }
      }
      if (best && bestD <= 3) {
        bindOne(info, best);
        geometry.delete(best);
      }
    }
    /* 3. Anything left (inherited placeholder geometry etc.): pair in DOM order. */
    const restEls = containers.filter((c) => !used.has(c));
    const restShapes = list.filter((s) => !map.shapeToEl.has(s.index));
    const count = Math.min(restEls.length, restShapes.length);
    for (let i = 0; i < count; i++) bindOne(restShapes[i], restEls[i]);
    shapeMaps.set(slideIdx, map);
  };

  const updateSelectionOverlay = () => {
    stage.querySelectorAll(".si-ppt-shape.is-text-editing").forEach((n) => n.classList.remove("is-text-editing"));
    const sel = selectedShape;
    if (!sel || sel.slide !== activeIdx) {
      selBox.classList.add("hidden");
      return;
    }
    const elc = shapeMaps.get(activeIdx)?.shapeToEl.get(sel.shape);
    if (!elc || !elc.isConnected) {
      selBox.classList.add("hidden");
      return;
    }
    if (editingText) elc.classList.add("is-text-editing");
    const r = elc.getBoundingClientRect();
    const vr = viewer.getBoundingClientRect();
    selBox.style.left = `${r.left - vr.left}px`;
    selBox.style.top = `${r.top - vr.top}px`;
    selBox.style.width = `${Math.max(0, r.width)}px`;
    selBox.style.height = `${Math.max(0, r.height)}px`;
    selBox.classList.toggle("is-editing", !!editingText);
    selBox.classList.remove("hidden");
  };

  const unmarkSelectedEl = () => {
    if (!selectedShape) return;
    shapeMaps.get(selectedShape.slide)?.shapeToEl.get(selectedShape.shape)?.classList.remove("is-selected");
  };

  const selectShape = (shapeIndex: number | null) => {
    unmarkSelectedEl();
    if (shapeIndex === null) {
      selectedShape = null;
      editingText = null;
      activeText = null;
      updateSelectionOverlay();
      ribbon.refresh();
      return;
    }
    const info = shapeInfo(activeIdx, shapeIndex);
    if (!info) return;
    selectedShape = { slide: activeIdx, shape: shapeIndex };
    editingText = null;
    shapeMaps.get(activeIdx)?.shapeToEl.get(shapeIndex)?.classList.add("is-selected");
    activeText = null;
    if (info.paraCount > 0) {
      let para = info.paraStart;
      for (let p = info.paraStart; p < info.paraStart + info.paraCount; p++) {
        if (bindings.has(bindingKey(activeIdx, p))) {
          para = p;
          break;
        }
      }
      activeText = { slide: activeIdx, para };
    }
    updateSelectionOverlay();
    if (painterFormat && info.paraCount > 0) {
      const pf = painterFormat;
      painterFormat = null;
      applyFormat({ ...pf });
    }
    ribbon.refresh();
  };

  const clearShapeSelection = (blurText = true) => {
    if (blurText) {
      const ae = document.activeElement as HTMLElement | null;
      if (ae?.isContentEditable) ae.blur();
    }
    stage.querySelectorAll(".si-ppt-shape.is-text-editing").forEach((n) => n.classList.remove("is-text-editing"));
    const had = !!selectedShape || !selBox.classList.contains("hidden");
    unmarkSelectedEl();
    selectedShape = null;
    editingText = null;
    activeText = null;
    selBox.classList.add("hidden");
    if (had) ribbon.refresh();
  };

  /** Focus landed inside a text block: keep the owning container marked selected. */
  const syncShapeSelectionForPara = (pos: { slide: number; para: number }) => {
    if (pos.slide !== activeIdx) return;
    const info = shapeForPara(pos.slide, pos.para);
    if (!info) return;
    if (selectedShape?.slide === activeIdx && selectedShape.shape === info.index) {
      updateSelectionOverlay();
      return;
    }
    unmarkSelectedEl();
    selectedShape = { slide: activeIdx, shape: info.index };
    shapeMaps.get(activeIdx)?.shapeToEl.get(info.index)?.classList.add("is-selected");
    updateSelectionOverlay();
    ribbon.refresh();
  };

  /** Paragraphs the Home-tab text commands act on: caret paragraph, else the whole selected container. */
  const formattingTargets = (): Array<{ slide: number; para: number }> => {
    if (!editable) return [];
    if (editingText) return [editingText];
    if (selectedShape && selectedShape.slide === activeIdx) {
      const info = shapeInfo(activeIdx, selectedShape.shape);
      if (!info || info.paraCount <= 0) return [];
      const out: Array<{ slide: number; para: number }> = [];
      for (let p = info.paraStart; p < info.paraStart + info.paraCount; p++) out.push({ slide: activeIdx, para: p });
      return out;
    }
    return activeText ? [activeText] : [];
  };

  const stageScale = (): number => {
    const tf = inners[activeIdx]?.style.transform || "";
    const m = /scale\(([^)]+)\)/.exec(tf);
    const s = m ? parseFloat(m[1]) : 1;
    return Number.isFinite(s) && s > 0 ? s : 1;
  };

  interface ShapeDragState {
    kind: "move" | "resize";
    dir: string;
    slide: number;
    shape: number;
    container: HTMLElement;
    startX: number;
    startY: number;
    left: number;
    top: number;
    width: number;
    height: number;
    scale: number;
    moved: boolean;
  }
  let shapeDrag: ShapeDragState | null = null;
  /** Last press on a shape text block — a second press within the double-click
   *  window enters text editing, while a single press only selects/drags. */
  let lastShapePress: { time: number; x: number; y: number; shape: number; leaf: HTMLElement | null } | null = null;

  const commitShapeGeometry = (slideIdx: number, shapeIdx: number, geom: { x: number; y: number; cx: number; cy: number }) => {
    const info = shapeInfo(slideIdx, shapeIdx);
    if (info) Object.assign(info, geom);
    markDirty();
    byteQueue = byteQueue
      .then(async () => {
        const next = await setShapeGeometry(env.bytes, slideIdx, shapeIdx, geom);
        env.bytes = next;
        env.buffer = toArrayBuffer(next);
      })
      .catch((err) => {
        env.toast(`${t("sessionInner.office.saveFailed")} · ${err instanceof Error ? err.message : String(err)}`, "error");
      });
    env.quick.refresh();
  };

  const focusTextAt = (leaf: HTMLElement, x: number, y: number) => {
    if (!leaf.isConnected) return;
    leaf.focus();
    const doc = document as Document & { caretRangeFromPoint?: (x: number, y: number) => Range | null };
    const range = typeof doc.caretRangeFromPoint === "function" ? doc.caretRangeFromPoint(x, y) : null;
    const next = range && leaf.contains(range.startContainer) ? range : document.createRange();
    if (next !== range) {
      next.selectNodeContents(leaf);
      next.collapse(false);
    }
    const sel = window.getSelection();
    sel?.removeAllRanges();
    sel?.addRange(next);
    const pos = bindingPosOf(leaf);
    if (pos) {
      activeText = pos;
      editingText = pos;
    }
    updateSelectionOverlay();
    ribbon.refresh();
  };

  const beginShapeDrag = (
    kind: "move" | "resize",
    e: PointerEvent,
    container: HTMLElement,
    info: SlideShapeInfo,
    dir = "",
  ) => {
    const box = domBox(container);
    shapeDrag = {
      kind,
      dir,
      slide: activeIdx,
      shape: info.index,
      container,
      startX: e.clientX,
      startY: e.clientY,
      left: box.x,
      top: box.y,
      width: box.cx,
      height: box.cy,
      scale: stageScale(),
      moved: false,
    };
    const move = (ev: PointerEvent) => {
      const d = shapeDrag;
      if (!d) return;
      const px = ev.clientX - d.startX;
      const py = ev.clientY - d.startY;
      if (!d.moved && Math.hypot(px, py) < 3) return;
      d.moved = true;
      lastShapePress = null;
      const dx = px / d.scale;
      const dy = py / d.scale;
      const MIN = 8;
      let l = d.left;
      let t = d.top;
      let w = d.width;
      let h = d.height;
      if (d.kind === "move") {
        l = d.left + dx;
        t = d.top + dy;
      } else {
        if (d.dir.includes("e")) w = Math.max(MIN, d.width + dx);
        if (d.dir.includes("s")) h = Math.max(MIN, d.height + dy);
        if (d.dir.includes("w")) {
          w = Math.max(MIN, d.width - dx);
          l = d.left + (d.width - w);
        }
        if (d.dir.includes("n")) {
          h = Math.max(MIN, d.height - dy);
          t = d.top + (d.height - h);
        }
      }
      container.style.left = `${l}px`;
      container.style.top = `${t}px`;
      container.style.width = `${w}px`;
      container.style.height = `${h}px`;
      updateSelectionOverlay();
    };
    const cleanup = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", cancel);
    };
    const cancel = () => {
      cleanup();
      shapeDrag = null;
      updateSelectionOverlay();
    };
    const up = () => {
      cleanup();
      const d = shapeDrag;
      shapeDrag = null;
      if (!d) return;
      if (!d.moved) return;
      const boxNow = domBox(d.container);
      commitShapeGeometry(d.slide, d.shape, {
        x: Math.round(boxNow.x * 9525),
        y: Math.round(boxNow.y * 9525),
        cx: Math.round(boxNow.cx * 9525),
        cy: Math.round(boxNow.cy * 9525),
      });
      updateSelectionOverlay();
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", cancel);
  };

  const onStagePointerDown = (e: PointerEvent) => {
    if (!editable || presentLayer || e.button !== 0) return;
    const target = e.target as Element | null;
    if (!target) return;
    const inner = inners[activeIdx];
    if (!inner || !inner.contains(target)) {
      if (selectedShape || editingText) clearShapeSelection();
      return;
    }
    const container = topContainerOf(target, activeIdx);
    const info = container ? shapeMaps.get(activeIdx)?.elToShape.get(container) : null;
    if (!container || !info) {
      if (selectedShape || editingText) clearShapeSelection();
      return;
    }
    const textLeaf = target.closest(".si-ppt-text") as HTMLElement | null;
    const ae = document.activeElement as HTMLElement | null;
    /* Already typing in this text block: keep native caret / text-selection behavior. */
    if (textLeaf && ae === textLeaf && ae.isContentEditable) return;
    /* Only a double-click enters text editing; single click / drag always
       selects and moves the container. The press is tracked manually because
       `pointerdown` calls preventDefault (which suppresses native dblclick). */
    const now = performance.now();
    const isDouble = !!textLeaf && !!lastShapePress
      && lastShapePress.leaf === textLeaf
      && lastShapePress.shape === info.index
      && now - lastShapePress.time <= 420
      && Math.hypot(e.clientX - lastShapePress.x, e.clientY - lastShapePress.y) <= 5;
    lastShapePress = { time: now, x: e.clientX, y: e.clientY, shape: info.index, leaf: textLeaf };
    e.preventDefault();
    if (ae?.isContentEditable) ae.blur();
    selectShape(info.index);
    if (isDouble && textLeaf) {
      lastShapePress = null;
      focusTextAt(textLeaf, e.clientX, e.clientY);
      return;
    }
    beginShapeDrag("move", e, container, info);
  };

  const applyPainterToLeaf = (leaf: HTMLElement): boolean => {
    if (!painterFormat || !editable) return false;
    const pos = bindingPosOf(leaf);
    if (!pos) return false;
    const pf = painterFormat;
    painterFormat = null;
    activeText = pos;
    editingText = pos;
    applyFormat({ ...pf });
    updateSelectionOverlay();
    ribbon.refresh();
    return true;
  };

  const onStagePointerUp = (e: PointerEvent) => {
    if (!painterFormat) return;
    const target = e.target as Element | null;
    const leaf = target?.closest?.(".si-ppt-text") as HTMLElement | null;
    if (!leaf || !stage.contains(leaf)) return;
    applyPainterToLeaf(leaf);
  };
  stage.addEventListener("pointerup", onStagePointerUp);
  onDestroy(() => stage.removeEventListener("pointerup", onStagePointerUp));
  const onSelectionChange = () => {
    if (!painterFormat || !editable) return;
    const sel = window.getSelection();
    if (!sel || sel.rangeCount === 0 || sel.isCollapsed) return;
    const nodeEl = (n: Node | null): Element | null =>
      n ? (n.nodeType === 1 ? (n as Element) : n.parentElement) : null;
    const focusLeaf = nodeEl(sel.focusNode)?.closest(".si-ppt-text") as HTMLElement | null;
    if (!focusLeaf || !stage.contains(focusLeaf)) return;
    const anchorLeaf = nodeEl(sel.anchorNode)?.closest(".si-ppt-text") as HTMLElement | null;
    if (!anchorLeaf) return;
    applyPainterToLeaf(focusLeaf);
  };
  document.addEventListener("selectionchange", onSelectionChange);
  onDestroy(() => document.removeEventListener("selectionchange", onSelectionChange));

  const onHandlePointerDown = (e: PointerEvent) => {
    if (!editable || !selectedShape || selectedShape.slide !== activeIdx) return;
    e.preventDefault();
    e.stopPropagation();
    const container = shapeMaps.get(activeIdx)?.shapeToEl.get(selectedShape.shape);
    const info = shapeInfo(activeIdx, selectedShape.shape);
    if (!container || !info) return;
    const dir = (e.currentTarget as HTMLElement).dataset.dir || "";
    beginShapeDrag("resize", e, container, info, dir);
  };

  const enterTextEditOfSelection = () => {
    if (!selectedShape || selectedShape.slide !== activeIdx) return;
    const info = shapeInfo(activeIdx, selectedShape.shape);
    if (!info || info.paraCount <= 0) return;
    for (let p = info.paraStart; p < info.paraStart + info.paraCount; p++) {
      if (bindings.has(bindingKey(activeIdx, p))) {
        beginInlineEdit(activeIdx, p);
        return;
      }
    }
  };

  const nudgeSelected = (dx: number, dy: number) => {
    if (!selectedShape || selectedShape.slide !== activeIdx) return;
    const container = shapeMaps.get(activeIdx)?.shapeToEl.get(selectedShape.shape);
    const info = shapeInfo(activeIdx, selectedShape.shape);
    if (!container || !info) return;
    const box = domBox(container);
    container.style.left = `${box.x + dx}px`;
    container.style.top = `${box.y + dy}px`;
    updateSelectionOverlay();
    commitShapeGeometry(activeIdx, selectedShape.shape, {
      x: Math.round((box.x + dx) * 9525),
      y: Math.round((box.y + dy) * 9525),
      cx: Math.round(box.cx * 9525),
      cy: Math.round(box.cy * 9525),
    });
  };

  stage.addEventListener("pointerdown", onStagePointerDown);
  onDestroy(() => stage.removeEventListener("pointerdown", onStagePointerDown));
  const onStageDragStart = (e: Event) => e.preventDefault();
  stage.addEventListener("dragstart", onStageDragStart);
  onDestroy(() => stage.removeEventListener("dragstart", onStageDragStart));
  for (const h of handles) h.addEventListener("pointerdown", onHandlePointerDown);
  onDestroy(() => {
    for (const h of handles) h.removeEventListener("pointerdown", onHandlePointerDown);
  });

  const undo = () => {
    const op = undoStack.pop();
    if (!op) return;
    redoStack.push(op);
    applyParaText(op.slide, op.para, op.before, false);
  };
  const redo = () => {
    const op = redoStack.pop();
    if (!op) return;
    undoStack.push(op);
    applyParaText(op.slide, op.para, op.after, false);
  };

  /* ── Slide switching ───────────────────────────────────────────── */
  const selectSlide = (idx: number) => {
    if (!total) return;
    if (selectedShape?.slide !== activeIdx || idx !== activeIdx) {
      unmarkSelectedEl();
      selectedShape = null;
      editingText = null;
      if (idx !== activeIdx) activeText = null;
    }
    activeIdx = Math.min(total - 1, Math.max(0, idx));
    thumbs.forEach((node, i) => node.classList.toggle("active", i === activeIdx));
    stageSlides.forEach((node, i) => node.classList.toggle("active", i === activeIdx));
    setPagerCounter();
    env.status.setStats(`${total} ${t("sessionInner.office.slides")}`);
    fitStage();
    thumbs[activeIdx]?.scrollIntoView({ block: "nearest" });
    ensureBindings(activeIdx);
    ensureShapeMap(activeIdx);
    updateSelectionOverlay();
    reapplyFind();
    if (animationPainter) {
      const copied = animationPainter;
      animationPainter = null;
      void runMeta((base) => applyAnimations(base, [activeIdx], copied));
      env.toast(t("sessionInner.office.animBrushApplied"), "success");
    }
    ribbon.refresh();
  };

  /* ── Drag-to-reorder slides (thumbnail rail + sorter grid) ─────── */
  let dragFrom = -1;
  const clearDropMarks = () => {
    rail.querySelectorAll(".drop-before, .drop-after, .dragging").forEach((n) => n.classList.remove("drop-before", "drop-after", "dragging"));
    grid.querySelectorAll(".drop-before, .drop-after, .dragging").forEach((n) => n.classList.remove("drop-before", "drop-after", "dragging"));
  };
  /* Drop line placement is computed when the event fires (never captured), so
     a reorder that only moves existing DOM nodes keeps every target live. */
  const attachSlideDrag = (node: HTMLElement) => {
    node.draggable = true;
    node.addEventListener("dragstart", (e) => {
      if (!editable) {
        e.preventDefault();
        return;
      }
      const idx = Number(node.dataset.idx);
      dragFrom = idx;
      node.classList.add("dragging");
      if (e.dataTransfer) {
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", String(idx));
      }
    });
    node.addEventListener("dragend", () => {
      clearDropMarks();
      dragFrom = -1;
    });
    node.addEventListener("dragover", (e) => {
      const idx = Number(node.dataset.idx);
      if (!editable || dragFrom < 0 || dragFrom === idx) return;
      e.preventDefault();
      if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
      const rect = node.getBoundingClientRect();
      const after = e.clientY > rect.top + rect.height / 2;
      node.classList.toggle("drop-after", after);
      node.classList.toggle("drop-before", !after);
    });
    node.addEventListener("dragleave", () => node.classList.remove("drop-before", "drop-after"));
    node.addEventListener("drop", (e) => {
      e.preventDefault();
      const from = dragFrom;
      const idx = Number(node.dataset.idx);
      dragFrom = -1;
      const rect = node.getBoundingClientRect();
      const after = e.clientY > rect.top + rect.height / 2;
      clearDropMarks();
      if (from < 0 || from === idx) return;
      let to = after ? idx : idx - 1;
      if (to < 0) to = 0;
      if (to === from) return;
      reorderSlide(from, to);
    });
  };

  /* ── Grid overlay ──────────────────────────────────────────────── */
  const closeGrid = () => grid.classList.add("hidden");
  const toggleGrid = () => grid.classList.toggle("hidden");

  /* ── Section grouping in the thumbnail rail (collapsed = UI only) ── */
  const collapsedSections = new Set<number>();
  const applySectionCollapse = () => {
    const secs = deckInfo.sections || [];
    rail.querySelectorAll<HTMLElement>(".si-office-ppt-section-head").forEach((head) => {
      const start = Number(head.dataset.start);
      const secIdx = secs.findIndex((s) => s.start === start);
      if (secIdx < 0) return;
      const end = secs[secIdx + 1]?.start ?? total;
      const collapsed = collapsedSections.has(start);
      head.closest(".si-office-ppt-section")?.classList.toggle("collapsed", collapsed);
      const chev = head.querySelector<HTMLElement>(".si-office-ppt-section-chev");
      if (chev) chev.innerHTML = lucideIcon(collapsed ? "chevron-right" : "chevron-down");
      const count = head.querySelector<HTMLElement>(".si-office-ppt-section-count");
      if (count) count.textContent = String(Math.max(0, end - start));
      for (let i = start; i < end; i++) {
        const thumb = thumbs[i];
        if (!thumb) continue;
        thumb.classList.toggle("is-section-hidden", collapsed);
        thumb.style.display = collapsed ? "none" : "";
      }
    });
  };

  /* ── Deck rendering (initial + silent in-place rebuilds) ───────── */
  const makeSlideNodes = (html: string, idx: number) => {
    const thumb = el("div", "si-office-ppt-thumb");
    thumb.dataset.idx = String(idx);
    thumb.innerHTML = `<div class="si-office-ppt-thumb-inner">${html}</div><span class="si-office-ppt-thumb-num">${idx + 1}</span>`;
    thumb.addEventListener("click", () => {
      selectSlide(Number(thumb.dataset.idx));
    });
    attachSlideDrag(thumb);

    const stageSlide = el("div", "si-office-ppt-stage-slide");
    const inner = el("div", "si-office-ppt-stage-inner");
    inner.innerHTML = html;
    stageSlide.appendChild(inner);

    const item = el("div", "si-office-grid-item");
    item.dataset.idx = String(idx);
    item.innerHTML = `<div class="si-office-grid-slide"><div class="si-office-grid-inner">${html}</div></div><span class="si-office-grid-num">${idx + 1}</span>`;
    item.addEventListener("click", () => {
      selectSlide(Number(item.dataset.idx));
      closeGrid();
    });
    attachSlideDrag(item);
    return { thumb, stageSlide, inner, item };
  };

  const makeSectionHeader = (sec: { name: string; start: number; end: number }) => {
    const wrap = el("div", "si-office-ppt-section");
    wrap.dataset.start = String(sec.start);
    const head = el("button", "si-office-ppt-section-head");
    head.type = "button";
    head.dataset.start = String(sec.start);
    head.innerHTML =
      `<span class="si-office-ppt-section-chev">${lucideIcon("chevron-down")}</span>` +
      `<span class="si-office-ppt-section-name">${escapeForHtml(sec.name)}</span>` +
      `<span class="si-office-ppt-section-count">${Math.max(0, sec.end - sec.start)}</span>`;
    head.addEventListener("click", () => {
      if (collapsedSections.has(sec.start)) collapsedSections.delete(sec.start);
      else collapsedSections.add(sec.start);
      applySectionCollapse();
    });
    wrap.appendChild(head);
    return wrap;
  };

  const buildDeck = (slideHtml: string[], paras: SlideParagraph[][], shapes: SlideShapeInfo[][], selectIdx: number, keepDirty = false) => {
    collapsedSections.clear();
    rail.innerHTML = "";
    stage.innerHTML = "";
    grid.innerHTML = "";
    thumbs.length = 0;
    stageSlides.length = 0;
    inners.length = 0;
    bindings.clear();
    boundSlides.clear();
    shapeMaps.clear();
    shapeLists = shapes;
    selectedShape = null;
    editingText = null;
    selBox.classList.add("hidden");
    pendingEdits.clear();
    liveFormats.clear();
    pendingFormats.clear();
    activeText = null;
    undoStack.length = 0;
    redoStack.length = 0;
    hits = [];
    hitIdx = -1;
    stageFinder = null;
    stageFinderSlide = -1;
    clearHighlights();

    paragraphLists = paras;
    savedTexts = paras.map((list) => list.map((p) => p.text));
    liveTexts = savedTexts.map((list) => [...list]);
    paras.forEach((list, s) => {
      list.forEach((p, idx) => {
        if (p.format && Object.keys(p.format).length) liveFormats.set(bindingKey(s, idx), { ...p.format });
      });
    });
    slideHtmlCache = slideHtml.slice();
    total = slideHtml.length;

    const sectionByStart = new Map<number, { name: string; start: number; end: number }>();
    const deckSections = deckInfo.sections || [];
    deckSections.forEach((s, i) => {
      sectionByStart.set(s.start, { name: s.name, start: s.start, end: deckSections[i + 1]?.start ?? slideHtml.length });
    });

    slideHtml.forEach((html, idx) => {
      const sec = sectionByStart.get(idx);
      if (sec) rail.appendChild(makeSectionHeader(sec));
      const nodes = makeSlideNodes(html, idx);
      rail.appendChild(nodes.thumb);
      thumbs.push(nodes.thumb);
      stage.appendChild(nodes.stageSlide);
      stageSlides.push(nodes.stageSlide);
      inners.push(nodes.inner);
      grid.appendChild(nodes.item);
    });

    dirty = keepDirty;
    env.setDirty(keepDirty);
    env.setHistory(() => undoStack.length > 0, () => redoStack.length > 0);
    env.quick.refresh();
    selectSlide(Math.min(Math.max(selectIdx, 0), total - 1));
    applySectionCollapse();
    setPagerCounter();
    syncSlideMarks();
    requestAnimationFrame(() => fitStage());
  };

  /** Blank slide markup matching pptx-to-html's own shell for this deck size. */
  const blankSlideHtml = () => {
    const w = baseW;
    const h = baseH;
    return `<div class="slide-container" style="position: relative; width: ${w}px; height: ${h}px; overflow: hidden; background-color: rgb(0, 0, 0);"><div class="slide" style="position: absolute; left: 0px; top: 0px; width: ${w}px; height: ${h}px; transform: scale(1); transform-origin: top left; background-color: rgb(255, 255, 255);"></div></div>`;
  };

  /** Insert one already-built slide at `insertAt` without re-rendering or
   *  re-parsing the rest of the deck (new-slide creation must be instant). */
  const insertSlideViewAt = (insertAt: number, html: string) => {
    const remap = (i: number) => (i >= insertAt ? i + 1 : i);

    const oldBindings = new Map(bindings);
    bindings.clear();
    for (const [key, value] of oldBindings) {
      const sep = key.indexOf(":");
      const slide = Number(key.slice(0, sep));
      bindings.set(`${remap(slide)}${key.slice(sep)}`, value);
    }
    const oldBound = Array.from(boundSlides);
    boundSlides.clear();
    for (const slide of oldBound) boundSlides.add(remap(slide));
    const oldPendingEdits = Array.from(pendingEdits.entries());
    pendingEdits.clear();
    for (const [slide, map] of oldPendingEdits) pendingEdits.set(remap(slide), map);
    const oldPendingFormats = Array.from(pendingFormats.entries());
    pendingFormats.clear();
    for (const [slide, map] of oldPendingFormats) pendingFormats.set(remap(slide), map);
    const oldFormats = new Map(liveFormats);
    liveFormats.clear();
    for (const [key, value] of oldFormats) {
      const sep = key.indexOf(":");
      const slide = Number(key.slice(0, sep));
      liveFormats.set(`${remap(slide)}${key.slice(sep)}`, value);
    }
    const oldShapeMaps = new Map(shapeMaps);
    shapeMaps.clear();
    for (const [slide, map] of oldShapeMaps) shapeMaps.set(remap(slide), map);
    for (const commit of undoStack) commit.slide = remap(commit.slide);
    for (const commit of redoStack) commit.slide = remap(commit.slide);
    if (activeText) activeText = { ...activeText, slide: remap(activeText.slide) };
    if (editingText) editingText = { ...editingText, slide: remap(editingText.slide) };
    if (selectedShape) selectedShape = { ...selectedShape, slide: remap(selectedShape.slide) };
    if (showRange) showRange = showRange.map(remap);

    const nodes = makeSlideNodes(html, insertAt);
    const nextThumb = thumbs[insertAt] ?? null;
    rail.querySelectorAll(".si-office-ppt-section").forEach((n) => n.remove());
    rail.insertBefore(nodes.thumb, nextThumb);
    stage.insertBefore(nodes.stageSlide, stageSlides[insertAt] ?? null);
    const gridItems = Array.from(grid.children) as HTMLElement[];
    grid.insertBefore(nodes.item, gridItems[insertAt] ?? null);

    slideHtmlCache.splice(insertAt, 0, html);
    paragraphLists.splice(insertAt, 0, []);
    shapeLists.splice(insertAt, 0, []);
    savedTexts.splice(insertAt, 0, []);
    liveTexts.splice(insertAt, 0, []);
    thumbs.splice(insertAt, 0, nodes.thumb);
    stageSlides.splice(insertAt, 0, nodes.stageSlide);
    inners.splice(insertAt, 0, nodes.inner);
    total = slideHtmlCache.length;

    thumbs.forEach((node, i) => {
      node.dataset.idx = String(i);
      const num = node.querySelector(".si-office-ppt-thumb-num");
      if (num) num.textContent = String(i + 1);
    });
    const gridNow = Array.from(grid.children) as HTMLElement[];
    gridNow.forEach((node, i) => {
      node.dataset.idx = String(i);
      const num = node.querySelector(".si-office-grid-num");
      if (num) num.textContent = String(i + 1);
    });

    collapsedSections.clear();
    const secs = deckInfo.sections || [];
    secs.forEach((s, i) => {
      const wrap = makeSectionHeader({ name: s.name, start: s.start, end: secs[i + 1]?.start ?? total });
      rail.insertBefore(wrap, thumbs[s.start] ?? null);
    });

    hits = [];
    hitIdx = -1;
    clearHighlights();
    stageFinder = null;
    stageFinderSlide = -1;
    dirty = true;
    env.setDirty(true);
    env.setHistory(() => undoStack.length > 0, () => redoStack.length > 0);
    env.quick.refresh();
    selectSlide(insertAt);
    applySectionCollapse();
    syncSlideMarks();
    setPagerCounter();
  };

  const renderSlideHtml = async (bytes: Uint8Array): Promise<string[]> => {
    const html = await pptxToHtml(toArrayBuffer(bytes), { width: baseW, height: baseH, scaleToFit: true });
    if (!html.length) throw new Error("empty deck");
    return html;
  };

  const loadDeckMeta = async (bytes: Uint8Array) => {
    if (env.ext !== "pptx") return;
    try {
      deckInfo = await readDeckInfo(bytes);
      deckLocked = deckInfo.locked;
      layouts = await listSlideLayouts(bytes);
      syncBaseSize();
    } catch { /* keep previous meta */ }
  };

  /** Re-render the deck from working bytes inside the same window (no loading screen). */
  const rebuildFromBytes = async (bytes: Uint8Array, selectIdx: number, keepDirty = false) => {
    await loadDeckMeta(bytes);
    const html = await renderSlideHtml(bytes);
    const paras: SlideParagraph[][] = env.ext === "pptx" ? await readSlideParagraphs(bytes) : [];
    while (paras.length < html.length) paras.push([]);
    const shapes = await readAllShapes(bytes, html.length);
    buildDeck(html, paras, shapes, selectIdx, keepDirty);
  };

  const readAllShapes = async (bytes: Uint8Array, count: number): Promise<SlideShapeInfo[][]> => {
    if (env.ext !== "pptx") return Array.from({ length: count }, () => []);
    try {
      return await readAllSlideShapes(bytes, count);
    } catch {
      return Array.from({ length: count }, () => []);
    }
  };

  /* ── Text edit collection + save ───────────────────────────────── */
  const collectEdits = (): Array<{ slide: number; paragraph: number; text: string }> => {
    const edits: Array<{ slide: number; paragraph: number; text: string }> = [];
    for (const [slide, map] of pendingEdits) {
      for (const [paragraph, text] of map) edits.push({ slide, paragraph, text });
    }
    return edits;
  };

  const collectFormats = (): SlideFormatEdit[] => {
    const edits: SlideFormatEdit[] = [];
    for (const [slide, map] of pendingFormats) {
      for (const [paragraph, format] of map) edits.push({ slide, paragraph, format });
    }
    return edits;
  };

  /** Fold every staged text edit + formatting patch into the package bytes. */
  const flushStaged = async (base: Uint8Array): Promise<Uint8Array> => {
    let out = base;
    const textEdits = collectEdits();
    if (textEdits.length) out = await applyPptxTextEdits(out, textEdits);
    const fmtEdits = collectFormats();
    if (fmtEdits.length) out = await applyPptxFormatEdits(out, fmtEdits);
    return out;
  };

  /**
   * Structural package edits (new / duplicate / delete / reorder / text box):
   * staged text edits are folded into the in-memory working package, the
   * structure is applied on top, and the view is rebuilt in place. Nothing is
   * written to disk here — the dirty flag is raised and the single Save action
   * (button or Ctrl+S) persists every accumulated change at once.
   */
  const runStructural = async (
    mutate: (base: Uint8Array) => Promise<Uint8Array>,
    selectAfter: (before: number) => number,
  ): Promise<boolean> => {
    if (!editable || !env.filePath) return false;
    try {
      await byteQueue;
      const base = await flushStaged(env.bytes);
      const next = await mutate(base);
      env.bytes = next;
      env.buffer = toArrayBuffer(next);
      const target = selectAfter(total);
      await rebuildFromBytes(next, target, true);
      return true;
    } catch (err) {
      env.toast(`${t("sessionInner.office.saveFailed")} · ${err instanceof Error ? err.message : String(err)}`, "error");
      return false;
    }
  };

  const save = async (): Promise<boolean> => {
    if (!editable) return false;
    const bridge = shellBridge();
    if (!env.filePath || !bridge?.writeFileBase64) {
      env.toast(t("sessionInner.office.saveFailed"), "error");
      return false;
    }
    if (pendingEdits.size === 0 && pendingFormats.size === 0 && !dirty) return true;
    try {
      await byteQueue;
      const bytes = await flushStaged(env.bytes);
      const ok = await bridge.writeFileBase64(env.filePath, bytesToBase64(bytes));
      if (!ok) {
        env.toast(t("sessionInner.office.saveFailed"), "error");
        return false;
      }
      env.bytes = bytes;
      env.buffer = toArrayBuffer(bytes);
      savedTexts = liveTexts.map((list) => [...list]);
      pendingEdits.clear();
      pendingFormats.clear();
      dirty = false;
      env.setDirty(false);
      env.quick.refresh();
      return true;
    } catch (err) {
      env.toast(`${t("sessionInner.office.saveFailed")} · ${err instanceof Error ? err.message : String(err)}`, "error");
      return false;
    }
  };

  /* ── Ribbon commands ───────────────────────────────────────────── */
  const addSlide = async () => {
    if (!editable || !env.filePath) return;
    const anchor = activeIdx;
    try {
      await byteQueue;
      const base = await flushStaged(env.bytes);
      const next = await addBlankSlide(base, anchor);
      env.bytes = next;
      env.buffer = toArrayBuffer(next);
      deckInfo = await readDeckInfo(next);
      deckLocked = deckInfo.locked;
      savedTexts = liveTexts.map((list) => [...list]);
      pendingEdits.clear();
      pendingFormats.clear();
      undoStack.length = 0;
      redoStack.length = 0;
      insertSlideViewAt(Math.min(anchor + 1, total), blankSlideHtml());
    } catch (err) {
      env.toast(`${t("sessionInner.office.saveFailed")} · ${err instanceof Error ? err.message : String(err)}`, "error");
    }
  };

  const duplicateCurrent = () => runStructural((base) => duplicateSlide(base, activeIdx), () => activeIdx + 1);

  const deleteCurrent = async () => {
    if (!editable || total <= 1) return;
    const ok = await Dialog.confirmIn(env.root, t("sessionInner.office.deleteSlide"), t("sessionInner.office.deleteSlideConfirm"), {
      primary: t("sessionInner.office.deleteSlide"),
    });
    if (!ok) return;
    await runStructural((base) => deleteSlide(base, activeIdx), (n) => Math.min(activeIdx, n - 2));
  };

  const moveCurrent = (dir: -1 | 1) => {
    const to = activeIdx + dir;
    if (to < 0 || to >= total || !editable) return;
    reorderSlide(activeIdx, to);
  };

  /* Serialized in-memory package updates so rapid reorders never race. */
  let byteQueue: Promise<void> = Promise.resolve();

  /**
   * Instant drop reorder: existing thumbnail/stage/grid nodes are moved into
   * their new slots synchronously (no re-render, no async round-trip), every
   * index-keyed piece of state is remapped, and the working package bytes are
   * reordered in the background for the next structure op / Save. Nothing is
   * written to disk here.
   */
  const reorderSlide = (from: number, to: number) => {
    if (!editable || from === to || from < 0 || to < 0 || to >= total || from >= total) return;
    const mapping = (i: number): number => {
      if (i === from) return to;
      if (from < to) return i > from && i <= to ? i - 1 : i;
      return i >= to && i < from ? i + 1 : i;
    };
    const moveIn = <T,>(arr: T[]): void => {
      const [moved] = arr.splice(from, 1);
      arr.splice(to, 0, moved);
    };

    const gridItems = Array.from(grid.children) as HTMLElement[];
    /* Remap index-keyed state before resorting the parallel arrays. */
    const oldBindings = new Map(bindings);
    bindings.clear();
    for (const [key, value] of oldBindings) {
      const [slide, para] = key.split(":").map(Number);
      bindings.set(bindingKey(mapping(slide), para), value);
    }
    const oldBound = Array.from(boundSlides);
    boundSlides.clear();
    for (const slide of oldBound) boundSlides.add(mapping(slide));
    for (const commit of undoStack) commit.slide = mapping(commit.slide);
    for (const commit of redoStack) commit.slide = mapping(commit.slide);
    const oldPending = Array.from(pendingEdits.entries());
    pendingEdits.clear();
    for (const [slide, map] of oldPending) pendingEdits.set(mapping(slide), map);
    const oldFormats = new Map(liveFormats);
    liveFormats.clear();
    for (const [key, value] of oldFormats) {
      const [slide, para] = key.split(":").map(Number);
      liveFormats.set(bindingKey(mapping(slide), para), value);
    }
    const oldPendingFormats = Array.from(pendingFormats.entries());
    pendingFormats.clear();
    for (const [slide, map] of oldPendingFormats) pendingFormats.set(mapping(slide), map);
    if (activeText) activeText = { slide: mapping(activeText.slide), para: activeText.para };
    if (editingText) editingText = { slide: mapping(editingText.slide), para: editingText.para };
    if (selectedShape) selectedShape = { slide: mapping(selectedShape.slide), shape: selectedShape.shape };
    const oldShapeMaps = new Map(shapeMaps);
    shapeMaps.clear();
    for (const [slide, map] of oldShapeMaps) shapeMaps.set(mapping(slide), map);

    moveIn(slideHtmlCache);
    moveIn(paragraphLists);
    moveIn(shapeLists);
    moveIn(savedTexts);
    moveIn(liveTexts);
    moveIn(thumbs);
    moveIn(stageSlides);
    moveIn(inners);
    moveIn(gridItems);
    if (deckInfo.slides.length === total) {
      const [movedMeta] = deckInfo.slides.splice(from, 1);
      deckInfo.slides.splice(to, 0, movedMeta);
    }
    if (showRange) showRange = showRange.map(mapping);

    thumbs.forEach((node, i) => {
      node.dataset.idx = String(i);
      const num = node.querySelector(".si-office-ppt-thumb-num");
      if (num) num.textContent = String(i + 1);
      rail.appendChild(node);
    });
    stageSlides.forEach((node, i) => {
      stage.appendChild(node);
      node.classList.toggle("active", i === to);
    });
    gridItems.forEach((node, i) => {
      node.dataset.idx = String(i);
      const num = node.querySelector(".si-office-grid-num");
      if (num) num.textContent = String(i + 1);
      grid.appendChild(node);
    });

    hits = [];
    hitIdx = -1;
    clearHighlights();
    stageFinder = null;
    stageFinderSlide = -1;

    dirty = true;
    env.setDirty(true);
    env.setHistory(() => undoStack.length > 0, () => redoStack.length > 0);
    activeIdx = to;
    selectSlide(to);
    env.quick.refresh();

    byteQueue = byteQueue
      .then(async () => {
        const next = await moveSlide(env.bytes, from, to);
        env.bytes = next;
        env.buffer = toArrayBuffer(next);
      })
      .catch((err) => {
        env.toast(`${t("sessionInner.office.saveFailed")} · ${err instanceof Error ? err.message : String(err)}`, "error");
      });
  };

  /* Insert a real text box component on the current slide, then focus it for typing. */
  const insertTextBox = async () => {
    if (!editable) return;
    const placeholder = t("sessionInner.office.textBoxPlaceholder");
    const ok = await runStructural((base) => addTextBox(base, activeIdx, placeholder), () => activeIdx);
    if (!ok) return;
    const list = paragraphLists[activeIdx] ?? [];
    if (list.length) beginInlineEdit(activeIdx, list.length - 1);
  };

  /* ── Home tab: clipboard / font / paragraph / shapes / editing ─── */
  const FONT_FAMILIES = ["Calibri", "Arial", "Times New Roman", "Segoe UI", "Georgia", "Verdana", "Microsoft YaHei", "SimSun", "KaiTi"];
  const FONT_SIZES = [10, 12, 14, 16, 18, 20, 24, 28, 32, 36, 40, 44, 54, 60, 72, 96];
  const SHAPES: Array<{ icon: string; title: string; prst: string }> = [
    { icon: "square", title: t("sessionInner.office.insertRect"), prst: "rect" },
    { icon: "square-round-corner", title: t("sessionInner.office.insertRoundRect"), prst: "roundRect" },
    { icon: "circle", title: t("sessionInner.office.insertEllipse"), prst: "ellipse" },
    { icon: "triangle", title: t("sessionInner.office.insertTriangle"), prst: "triangle" },
    { icon: "move-right", title: t("sessionInner.office.insertArrow"), prst: "rightArrow" },
    { icon: "minus", title: t("sessionInner.office.insertLine"), prst: "line" },
  ];

  const activeBinding = () => (activeText ? bindings.get(bindingKey(activeText.slide, activeText.para)) ?? null : null);
  const formatOf = (): ParagraphFormat => {
    const target = formattingTargets()[0];
    return target ? liveFormats.get(bindingKey(target.slide, target.para)) ?? {} : {};
  };
  const requireActiveText = (): { slide: number; para: number } | null => {
    if (!activeText || !activeBinding()) return null;
    return activeText;
  };

  const styleBoundEl = (el: HTMLElement, f: ParagraphFormat) => {
    el.style.fontFamily = f.typeface ? `"${f.typeface}", sans-serif` : "";
    el.style.fontSize = f.sz ? `${(f.sz / 100) * (96 / 72)}px` : "";
    el.style.fontWeight = f.bold ? "700" : "";
    el.style.fontStyle = f.italic ? "italic" : "";
    const deco: string[] = [];
    if (f.underline) deco.push("underline");
    if (f.strike) deco.push("line-through");
    el.style.textDecoration = deco.join(" ");
    el.style.color = f.color ? `#${f.color.replace(/^#/, "")}` : "";
    el.style.backgroundColor = f.highlight ? `#${f.highlight.replace(/^#/, "")}` : "";
    el.style.textAlign = f.align === "ctr" ? "center" : f.align === "r" ? "right" : f.align === "just" ? "justify" : f.align === "l" ? "left" : "";
    el.style.lineHeight = f.lineSpacing ? String(f.lineSpacing / 100) : "";
    el.style.verticalAlign = f.baseline ? (f.baseline > 0 ? "super" : "sub") : "";
    el.style.marginLeft = f.indent ? `${(f.indent / 914400) * 96}px` : "";
    el.classList.toggle("si-ppt-bullet", f.list === "bullet");
    el.classList.toggle("si-ppt-number", f.list === "number");
  };

  const applyFormat = (patch: ParagraphFormat) => {
    if (!editable) return;
    const targets = formattingTargets();
    if (!targets.length) return;
    for (const pos of targets) {
      const key = bindingKey(pos.slide, pos.para);
      if (patch.clear) {
        liveFormats.delete(key);
      } else {
        const next: ParagraphFormat = { ...(liveFormats.get(key) ?? {}), ...patch };
        for (const k of Object.keys(next) as Array<keyof ParagraphFormat>) {
          if (next[k] === null || next[k] === undefined) delete next[k];
        }
        liveFormats.set(key, next);
      }
      const binding = bindings.get(key);
      if (binding) styleBoundEl(binding.el, liveFormats.get(key) ?? {});
      let pm = pendingFormats.get(pos.slide);
      if (!pm) {
        pm = new Map();
        pendingFormats.set(pos.slide, pm);
      }
      if (patch.clear) pm.set(pos.para, { clear: true });
      else pm.set(pos.para, { ...(pm.get(pos.para) ?? {}), ...patch });
    }
    markDirty();
    env.quick.refresh();
    ribbon.refresh();
  };

  const stepFont = (dir: 1 | -1) => {
    if (!formattingTargets().length) return;
    const cur = formatOf().sz ?? 1800;
    const sizes = FONT_SIZES.map((n) => n * 100);
    const next = dir > 0 ? sizes.find((s) => s > cur) ?? cur : [...sizes].reverse().find((s) => s < cur) ?? cur;
    if (next !== cur) applyFormat({ sz: next });
  };

  const selectAllIn = (el: HTMLElement) => {
    el.focus();
    const range = document.createRange();
    range.selectNodeContents(el);
    const sel = window.getSelection();
    sel?.removeAllRanges();
    sel?.addRange(range);
  };

  const clipboardOp = async (kind: "cut" | "copy" | "paste") => {
    if (!editable) return;
    const pos = requireActiveText();
    if (!pos) return;
    const binding = bindings.get(bindingKey(pos.slide, pos.para));
    if (!binding) return;
    const el = binding.el;
    const sel = window.getSelection();
    if (kind === "paste") {
      let text = "";
      try {
        text = await navigator.clipboard.readText();
      } catch {
        text = "";
      }
      if (!text) return;
      if (!sel || sel.rangeCount === 0 || !el.contains(sel.anchorNode)) {
        selectAllIn(el);
      }
      document.execCommand("insertText", false, text);
      applyParaText(pos.slide, pos.para, (el.textContent ?? "").replace(/\u00a0/g, " "), true);
      return;
    }
    const hasSelection = !!sel && sel.rangeCount > 0 && el.contains(sel.anchorNode) && !sel.isCollapsed;
    if (!hasSelection) selectAllIn(el);
    document.execCommand(kind);
    if (kind === "cut") {
      applyParaText(pos.slide, pos.para, (el.textContent ?? "").replace(/\u00a0/g, " "), true);
    }
  };

  const replaceAll = async () => {
    if (!editable) return;
    const find = await Dialog.promptIn(env.root, t("sessionInner.office.replace"), t("sessionInner.office.findPrompt"), "", {
      primary: t("sessionInner.office.replace"),
    });
    if (!find) return;
    const repl = await Dialog.promptIn(env.root, t("sessionInner.office.replace"), t("sessionInner.office.replaceWith"), "", {
      primary: t("sessionInner.office.replace"),
    });
    if (repl === null) return;
    let count = 0;
    for (let s = 0; s < paragraphLists.length; s++) {
      const list = paragraphLists[s] ?? [];
      for (let p = 0; p < list.length; p++) {
        if (!bindings.has(bindingKey(s, p))) continue;
        const cur = liveParaText(s, p);
        if (!cur.includes(find)) continue;
        applyParaText(s, p, cur.split(find).join(repl), true);
        count++;
      }
    }
    env.toast(
      count ? t("sessionInner.office.replacedCount").replace("{n}", String(count)) : t("sessionInner.office.noMatch"),
      count ? "success" : "info",
    );
  };

  const insertShape = (prst: string) => runStructural((base) => addShape(base, activeIdx, prst), () => activeIdx);

  /* ── Deck metadata operations (transitions, theme, notes, views) ── */
  const runMeta = async (
    mutate: (base: Uint8Array) => Promise<Uint8Array>,
    opts: { rerender?: boolean; select?: number } = {},
  ): Promise<boolean> => {
    if (!editable || !env.filePath) return false;
    if (deckLocked) {
      env.toast(t("sessionInner.office.deckLocked"), "info");
      return false;
    }
    try {
      await byteQueue;
      const base = await flushStaged(env.bytes);
      const next = await mutate(base);
      env.bytes = next;
      env.buffer = toArrayBuffer(next);
      if (opts.rerender) {
        await rebuildFromBytes(next, opts.select ?? activeIdx, true);
      } else {
        await loadDeckMeta(next);
        syncSlideMarks();
        markDirty();
        env.quick.refresh();
        ribbon.refresh();
      }
      return true;
    } catch (err) {
      env.toast(`${t("sessionInner.office.saveFailed")} · ${err instanceof Error ? err.message : String(err)}`, "error");
      return false;
    }
  };

  const syncSlideMarks = () => {
    thumbs.forEach((node, i) => {
      node.classList.toggle("is-hidden-slide", !!slideMeta(i)?.hidden);
      const tr = transitionOf(i);
      node.classList.toggle("has-transition", !!tr && tr.effect !== "none");
    });
    grid.querySelectorAll<HTMLElement>(".si-office-grid-item").forEach((node, i) => {
      node.classList.toggle("is-hidden-slide", !!slideMeta(i)?.hidden);
    });
    const activeTr = transitionOf(activeIdx);
    if (activeTr && activeTr.effect !== "none") inners[activeIdx]?.setAttribute("data-transition", activeTr.effect);
    updateNotesPane();
  };

  const popover = (e: MouseEvent, build: (close: () => void) => HTMLElement) => {
    const anchor = (e.currentTarget as HTMLElement) || env.root;
    openPopover(anchor, build);
  };

  const menuButton = (label: string, onClick: () => void, active = false): HTMLButtonElement => {
    const b = el("button", "si-office-menu-item" + (active ? " active" : ""), label);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  };

  const makeGallery = (items: Array<{ title: string; html?: string; icon?: string; active?: boolean; onClick: () => void }>, cols = 6): HTMLElement => {
    const wrap = el("div", "si-office-gallery");
    wrap.style.gridTemplateColumns = `repeat(${cols}, 34px)`;
    for (const item of items) {
      const b = el("button", "si-office-gitem" + (item.active ? " active" : ""));
      b.type = "button";
      b.title = item.title;
      b.setAttribute("aria-label", item.title);
      b.innerHTML = item.html ?? lucideIcon(item.icon ?? "square");
      b.addEventListener("click", () => item.onClick());
      wrap.appendChild(b);
    }
    return wrap;
  };

  const pickFile = (accept: string, cb: (dataUrl: string, file: File) => void) => {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = accept;
    input.style.display = "none";
    document.body.appendChild(input);
    input.addEventListener("change", () => {
      const f = input.files?.[0];
      input.remove();
      if (!f) return;
      const reader = new FileReader();
      reader.onload = () => cb(String(reader.result || ""), f);
      reader.readAsDataURL(f);
    });
    input.click();
  };

  const measureImage = (dataUrl: string): Promise<{ w: number; h: number }> =>
    new Promise((resolve) => {
      const img = new Image();
      img.onload = () => resolve({ w: img.naturalWidth || 640, h: img.naturalHeight || 360 });
      img.onerror = () => resolve({ w: 640, h: 360 });
      img.src = dataUrl;
    });

  const insertPictureData = async (dataUrl: string) => {
    const dim = await measureImage(dataUrl);
    const w = Math.round(deckInfo.cx * 0.5);
    const h = Math.round(w * (dim.h / Math.max(1, dim.w)));
    const x = Math.round((deckInfo.cx - w) / 2);
    const y = Math.round((deckInfo.cy - Math.min(h, deckInfo.cy * 0.8)) / 2);
    const clippedH = Math.min(h, Math.round(deckInfo.cy * 0.8));
    const ok = await runStructural((base) => addPicture(base, activeIdx, dataUrl, { x, y, w, h: clippedH }), () => activeIdx);
    if (ok) env.toast(t("sessionInner.office.inserted"), "success");
    return ok;
  };

  const insertPictureFile = () =>
    pickFile("image/png,image/jpeg,image/gif,image/webp", (dataUrl) => void insertPictureData(dataUrl));

  const captureScreenshot = async () => {
    try {
      const md = navigator.mediaDevices;
      if (!md?.getDisplayMedia) throw new Error("unsupported");
      const stream = await md.getDisplayMedia({ video: true, audio: false });
      const video = document.createElement("video");
      video.srcObject = stream;
      video.muted = true;
      await video.play();
      await new Promise((r) => setTimeout(r, 220));
      const canvas = document.createElement("canvas");
      canvas.width = video.videoWidth || 1280;
      canvas.height = video.videoHeight || 720;
      canvas.getContext("2d")?.drawImage(video, 0, 0, canvas.width, canvas.height);
      stream.getTracks().forEach((tr) => tr.stop());
      video.srcObject = null;
      await insertPictureData(canvas.toDataURL("image/png"));
    } catch {
      env.toast(t("sessionInner.office.screenshotFailed"), "error");
    }
  };

  const insertPictureUrl = (dataUrl: string) => void insertPictureData(dataUrl);

  /** Render a Lucide icon node into a PNG data URL using a canvas. */
  const lucideSvg = (name: string, color = "#2F5597"): string => {
    const pascal = name.split("-").map((s) => s[0].toUpperCase() + s.slice(1)).join("");
    const lib = (window as unknown as { lucide?: { icons?: Record<string, unknown> } }).lucide;
    const node = lib?.icons?.[pascal];
    let inner = `<circle cx="12" cy="12" r="8" fill="none" stroke="${color}" stroke-width="2"/>`;
    if (Array.isArray(node)) {
      const parts: string[] = [];
      for (const entry of node as Array<[string, Record<string, string | number>]>) {
        if (!Array.isArray(entry)) continue;
        const [tag, attrs] = entry;
        const attr = Object.entries(attrs || {})
          .map(([k, v]) => `${k}="${String(v).replace(/"/g, "&quot;")}"`)
          .join(" ");
        parts.push(`<${tag} ${attr}/>`);
      }
      if (parts.length) inner = `<g fill="none" stroke="${color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${parts.join("")}</g>`;
    }
    return `<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 24 24">${inner}</svg>`;
  };

  const svgToPng = async (svg: string, w = 256, h = 256): Promise<string> => {
    const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const img = new Image();
    await new Promise<void>((resolve, reject) => {
      img.onload = () => resolve();
      img.onerror = () => reject(new Error("svg render failed"));
      img.src = url;
    });
    const canvas = document.createElement("canvas");
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    if (ctx) ctx.drawImage(img, 0, 0, w, h);
    URL.revokeObjectURL(url);
    return canvas.toDataURL("image/png");
  };

  const insertLucideIcon = async (name: string, color = "#2F5597") => {
    try {
      const png = await svgToPng(lucideSvg(name, color), 256, 256);
      const w = Math.round(deckInfo.cx * 0.18);
      const h = w;
      const ok = await runStructural(
        (base) => addPicture(base, activeIdx, png, { x: Math.round((deckInfo.cx - w) / 2), y: Math.round((deckInfo.cy - h) / 2), w, h }),
        () => activeIdx,
      );
      if (ok) env.toast(t("sessionInner.office.inserted"), "success");
    } catch {
      env.toast(t("sessionInner.office.insertFailed"), "error");
    }
  };

  const insertTable = async () => {
    if (!editable) return;
    const raw = await Dialog.promptIn(env.root, t("sessionInner.office.insertTable"), t("sessionInner.office.tableSizePrompt"), "4 x 4", {
      primary: t("sessionInner.office.ok"),
    });
    if (!raw) return;
    const m = /(\d+)\s*[x×*,\s]\s*(\d+)/.exec(raw);
    const rows = Math.max(1, Math.min(30, parseInt(m?.[1] || "4", 10)));
    const cols = Math.max(1, Math.min(12, parseInt(m?.[2] || "4", 10)));
    await runStructural((base) => addTable(base, activeIdx, rows, cols), () => activeIdx);
  };

  const insertWordArt = async () => {
    if (!editable) return;
    const text = await Dialog.promptIn(env.root, t("sessionInner.office.wordArt"), t("sessionInner.office.wordArtPrompt"), t("sessionInner.office.textBoxPlaceholder"), {
      primary: t("sessionInner.office.ok"),
    });
    if (!text) return;
    const ok = await runStructural((base) => addTextBox(base, activeIdx, text), () => activeIdx);
    if (!ok) return;
    const list = paragraphLists[activeIdx] ?? [];
    if (list.length) {
      const para = list.length - 1;
      beginInlineEdit(activeIdx, para);
      activeText = { slide: activeIdx, para };
      applyFormat({ typeface: "Georgia", sz: 5400, bold: true, color: "2F5597", align: "ctr" });
    }
  };

  const insertSymbolText = async (symbol: string) => {
    if (!editable) return;
    const pos = activeText;
    const binding = pos ? bindings.get(bindingKey(pos.slide, pos.para)) : null;
    if (pos && binding) {
      binding.el.focus();
      document.execCommand("insertText", false, symbol);
      applyParaText(pos.slide, pos.para, (binding.el.textContent ?? "").replace(/\u00a0/g, " "), true);
      return;
    }
    await runStructural((base) => addTextBox(base, activeIdx, symbol), () => activeIdx);
  };

  const insertFormula = async () => {
    if (!editable) return;
    const raw = await Dialog.promptIn(env.root, t("sessionInner.office.equation"), t("sessionInner.office.equationPrompt"), "E = mc²", {
      primary: t("sessionInner.office.ok"),
    });
    if (!raw) return;
    const ok = await runStructural((base) => addTextBox(base, activeIdx, raw), () => activeIdx);
    if (!ok) return;
    const list = paragraphLists[activeIdx] ?? [];
    if (list.length) activeText = { slide: activeIdx, para: list.length - 1 };
  };

  const insertSmartGraphic = async (kind: "flow" | "mindmap" | "smartart") => {
    if (!editable) return;
    const ok = await runStructural(async (base) => {
      let out = base;
      if (kind === "flow") {
        out = await addShape(out, activeIdx, "roundRect", "2F5597");
        out = await addShape(out, activeIdx, "roundRect", "5B9BD5");
        out = await addShape(out, activeIdx, "roundRect", "70AD47");
      } else if (kind === "mindmap") {
        out = await addShape(out, activeIdx, "ellipse", "2F5597");
        out = await addShape(out, activeIdx, "roundRect", "5B9BD5");
        out = await addShape(out, activeIdx, "roundRect", "70AD47");
        out = await addShape(out, activeIdx, "roundRect", "ED7D31");
      } else {
        out = await addShape(out, activeIdx, "chevron", "2F5597");
        out = await addShape(out, activeIdx, "chevron", "5B9BD5");
        out = await addShape(out, activeIdx, "chevron", "70AD47");
      }
      return out;
    }, () => activeIdx);
    if (ok) env.toast(t("sessionInner.office.inserted"), "success");
  };

  const insertChart = async (kind: "bar" | "line" | "pie") => {
    if (!editable) return;
    const raw = await Dialog.promptIn(env.root, t("sessionInner.office.chart"), t("sessionInner.office.chartDataPrompt"), "12, 20, 15, 28, 34", {
      primary: t("sessionInner.office.ok"),
    });
    if (!raw) return;
    const nums = raw.split(/[,\s，]+/).map((s) => parseFloat(s)).filter((n) => Number.isFinite(n));
    const data = nums.length ? nums : [12, 20, 15, 28, 34];
    const c = document.createElement("canvas");
    c.width = 640;
    c.height = 400;
    const g = c.getContext("2d");
    if (!g) return;
    g.fillStyle = "#FFFFFF";
    g.fillRect(0, 0, c.width, c.height);
    const palette = ["#2F5597", "#5B9BD5", "#70AD47", "#ED7D31", "#FFC000", "#7030A0", "#00B0F0"];
    const max = Math.max(...data, 1);
    if (kind === "pie") {
      const total = data.reduce((a, b) => a + b, 0) || 1;
      let angle = -Math.PI / 2;
      const cx = 220;
      const cy = 200;
      const r = 140;
      data.forEach((v, i) => {
        const a = (v / total) * Math.PI * 2;
        g.beginPath();
        g.moveTo(cx, cy);
        g.arc(cx, cy, r, angle, angle + a);
        g.closePath();
        g.fillStyle = palette[i % palette.length];
        g.fill();
        angle += a;
      });
      data.forEach((v, i) => {
        g.fillStyle = palette[i % palette.length];
        g.fillRect(400, 90 + i * 30, 16, 16);
        g.fillStyle = "#333333";
        g.font = "16px sans-serif";
        g.fillText(`Item ${i + 1}: ${v}`, 424, 104 + i * 30);
      });
    } else {
      const left = 60;
      const bottom = 340;
      const w = 540;
      const h = 280;
      g.strokeStyle = "#BFC9D9";
      g.lineWidth = 1;
      g.beginPath();
      g.moveTo(left, 40);
      g.lineTo(left, bottom);
      g.lineTo(left + w, bottom);
      g.stroke();
      const step = w / data.length;
      if (kind === "bar") {
        data.forEach((v, i) => {
          const bh = (v / max) * h;
          g.fillStyle = palette[i % palette.length];
          g.fillRect(left + i * step + step * 0.2, bottom - bh, step * 0.6, bh);
        });
      } else {
        g.strokeStyle = palette[0];
        g.lineWidth = 3;
        g.beginPath();
        data.forEach((v, i) => {
          const x = left + i * step + step / 2;
          const y = bottom - (v / max) * h;
          if (i === 0) g.moveTo(x, y);
          else g.lineTo(x, y);
        });
        g.stroke();
        data.forEach((v, i) => {
          const x = left + i * step + step / 2;
          const y = bottom - (v / max) * h;
          g.fillStyle = palette[0];
          g.beginPath();
          g.arc(x, y, 5, 0, Math.PI * 2);
          g.fill();
        });
      }
    }
    await insertPictureData(c.toDataURL("image/png"));
  };

  const formatPainterCopy = () => {
    if (painterFormat) {
      painterFormat = null;
      ribbon.refresh();
      return;
    }
    const pos = requireActiveText();
    if (!pos) return;
    painterFormat = { ...(liveFormats.get(bindingKey(pos.slide, pos.para)) ?? {}) };
    ribbon.refresh();
  };

  const applyDeckLayout = (layout: SlideLayoutInfo) =>
    runStructural((base) => setSlideLayout(base, activeIdx, layout), () => activeIdx);

  const openLayoutPicker = (e: MouseEvent) => {
    popover(e, (close) => {
      const list = el("div", "si-office-menu");
      const current = slideMeta(activeIdx)?.layout || "";
      for (const layout of layouts.length ? layouts : [{ path: "", name: "Blank", target: "" }]) {
        list.appendChild(menuButton(layout.name || "-", () => {
          if (layout.path) void applyDeckLayout(layout);
          close();
        }, layout.name === current));
      }
      return list;
    });
  };

  const resetCurrentSlide = async () => {
    if (!editable) return;
    const ok = await Dialog.confirmIn(env.root, t("sessionInner.office.resetSlide"), t("sessionInner.office.resetSlideConfirm"), {
      primary: t("sessionInner.office.resetSlide"),
    });
    if (!ok) return;
    await runStructural((base) => resetSlide(base, activeIdx), () => activeIdx);
  };

  const sectionNameAt = (index: number): string => {
    const secs = deckInfo.sections || [];
    if (!secs.length) return "";
    let found = "";
    for (const s of secs) {
      if (s.start <= index) found = s.name;
      else break;
    }
    return found;
  };

  const nextSectionStart = (secs: Array<{ start: number }>, from: number, count: number): number => {
    let start = from;
    while (start < count && secs.some((s) => s.start === start)) start++;
    return start;
  };

  const applyDeckSections = (sections: Array<{ name: string; start: number }>) =>
    runMeta((base) => setDeckSections(base, sections), { rerender: true });

  const addSectionAtCurrent = async () => {
    if (!editable || !total) return;
    const secs = (deckInfo.sections || []).map((s) => ({ ...s }));
    const start = nextSectionStart(secs, activeIdx, total);
    if (start >= total) return;
    const defaultName = (n: number) => t("sessionInner.office.sectionDefaultName").replace("{n}", String(n));
    if (!secs.length && start > 0) secs.push({ name: defaultName(1), start: 0 });
    secs.push({ name: defaultName(secs.length + 1), start });
    secs.sort((a, b) => a.start - b.start);
    if (await applyDeckSections(secs)) env.toast(t("sessionInner.office.sectionsUpdated"), "success");
  };

  const renameCurrentSection = async () => {
    if (!editable) return;
    const current = sectionNameAt(activeIdx);
    if (!current) return;
    const nextName = await Dialog.promptIn(env.root, t("sessionInner.office.sectionRename"), t("sessionInner.office.sectionNamePrompt"), current, {
      primary: t("sessionInner.office.ok"),
    });
    const name = (nextName || "").trim();
    if (!name || name === current) return;
    let currentStart = 0;
    for (const s of deckInfo.sections || []) if (s.start <= activeIdx) currentStart = s.start;
    const updated = (deckInfo.sections || []).map((s) => (s.start === currentStart ? { ...s, name } : { ...s }));
    if (await applyDeckSections(updated)) env.toast(t("sessionInner.office.sectionsUpdated"), "success");
  };

  const deleteCurrentSection = async () => {
    if (!editable) return;
    const secs = (deckInfo.sections || []).map((s) => ({ ...s }));
    if (!secs.length) return;
    let curIdx = -1;
    for (let i = 0; i < secs.length; i++) if (secs[i].start <= activeIdx) curIdx = i;
    if (curIdx < 0) return;
    if (secs.length <= 1) {
      if (await applyDeckSections([])) env.toast(t("sessionInner.office.sectionsUpdated"), "success");
      return;
    }
    secs.splice(curIdx, 1);
    if (curIdx === 0) secs[0].start = 0;
    if (await applyDeckSections(secs)) env.toast(t("sessionInner.office.sectionsUpdated"), "success");
  };

  const deleteAllSections = async () => {
    if (!editable || !(deckInfo.sections || []).length) return;
    if (await applyDeckSections([])) env.toast(t("sessionInner.office.sectionsUpdated"), "success");
  };

  const collapseAllSections = () => {
    for (const s of deckInfo.sections || []) collapsedSections.add(s.start);
    applySectionCollapse();
  };

  const expandAllSections = () => {
    collapsedSections.clear();
    applySectionCollapse();
  };

  const sectionMenuItem = (
    icon: string,
    label: string,
    shortcut: string,
    disabled: boolean,
    onClick: () => void,
  ): HTMLButtonElement => {
    const b = el("button", "si-office-menu-item si-office-section-item");
    b.type = "button";
    b.disabled = disabled;
    b.innerHTML =
      `<span class="si-office-menu-ico">${lucideIcon(icon)}</span>` +
      `<span class="si-office-menu-label">${escapeForHtml(label)}</span>` +
      (shortcut ? `<span class="si-office-menu-shortcut">${escapeForHtml(shortcut)}</span>` : "");
    b.addEventListener("click", onClick);
    return b;
  };

  const openSections = (e: MouseEvent) => {
    popover(e, (close) => {
      const menu = el("div", "si-office-menu si-office-section-menu");
      const secs = deckInfo.sections || [];
      const hasCurrent = !!sectionNameAt(activeIdx);
      const canAdd = !!total && nextSectionStart(secs, activeIdx, total) < total;
      const anyCollapsed = secs.some((s) => collapsedSections.has(s.start));
      menu.appendChild(sectionMenuItem("folder-plus", t("sessionInner.office.sectionAdd"), "H", !canAdd || !editable, () => {
        close();
        void addSectionAtCurrent();
      }));
      menu.appendChild(sectionMenuItem("pencil", t("sessionInner.office.sectionRename"), "R", !hasCurrent || !editable, () => {
        close();
        void renameCurrentSection();
      }));
      menu.appendChild(sectionMenuItem("folder-minus", t("sessionInner.office.sectionDelete"), "D", !hasCurrent || !editable, () => {
        close();
        void deleteCurrentSection();
      }));
      menu.appendChild(sectionMenuItem("folder-x", t("sessionInner.office.sectionDeleteAll"), "A", !secs.length || !editable, () => {
        close();
        void deleteAllSections();
      }));
      menu.appendChild(sectionMenuItem("chevrons-down-up", t("sessionInner.office.sectionCollapseAll"), "C", !secs.length || anyCollapsed, () => {
        close();
        collapseAllSections();
      }));
      menu.appendChild(sectionMenuItem("chevrons-up-down", t("sessionInner.office.sectionExpandAll"), "E", !secs.length || !anyCollapsed, () => {
        close();
        expandAllSections();
      }));
      return menu;
    });
  };

  const openSlideSize = (e: MouseEvent) => {
    popover(e, (close) => {
      const list = el("div", "si-office-menu");
      const apply = (cx: number, cy: number) => {
        void runMeta((base) => setSlideSize(base, cx, cy), { rerender: true });
        close();
      };
      list.appendChild(menuButton("16:9", () => apply(12192000, 6858000), deckInfo.cx === 12192000));
      list.appendChild(menuButton("16:10", () => apply(12192000, 7620000), deckInfo.cy === 7620000));
      list.appendChild(menuButton("4:3", () => apply(9144000, 6858000), deckInfo.cx === 9144000));
      return list;
    });
  };

  const openSlideSizeCustom = async () => {
    const raw = await Dialog.promptIn(env.root, t("sessionInner.office.slideSize"), t("sessionInner.office.slideSizePrompt"), "16:9", {
      primary: t("sessionInner.office.ok"),
    });
    if (!raw) return;
    const m = /(\d+(?:\.\d+)?)\s*[:x]\s*(\d+(?:\.\d+)?)/.exec(raw);
    if (!m) return;
    const w = parseFloat(m[1]);
    const h = parseFloat(m[2]);
    if (!w || !h) return;
    const cx = 12192000;
    const cy = Math.round(cx * (h / w));
    await runMeta((base) => setSlideSize(base, cx, cy), { rerender: true });
  };

  const openThemeGallery = (e: MouseEvent) => {
    popover(e, (close) => {
      const wrap = el("div", "si-office-themegrid");
      for (const theme of THEME_PRESETS) {
        const card = el("button", "si-office-themecard" + (deckInfo.theme === theme.id ? " active" : ""));
        card.type = "button";
        card.title = theme.label;
        card.innerHTML =
          `<span class="si-office-themeprev" style="background:${"#" + theme.background};border-color:${"#" + theme.accent}">` +
          `<i style="background:${"#" + theme.accent};width:54%"></i><i style="background:${"#" + theme.accent2};width:36%"></i><i style="background:${"#" + theme.accent4};width:24%"></i></span>` +
          `<span class="si-office-themelb">${theme.label}</span>`;
        card.addEventListener("click", () => {
          void runMeta((base) => applyTheme(base, theme.id), { rerender: true });
          close();
        });
        wrap.appendChild(card);
      }
      return wrap;
    });
  };

  const openBackgroundPicker = (e: MouseEvent) => {
    if (!editable) return;
    const anchor = (e.currentTarget as HTMLElement) || env.root;
    let timer: number | null = null;
    openColorPickerPopover(anchor, {
      current: slideMeta(activeIdx)?.background || "",
      allowClear: true,
      clearLabel: t("sessionInner.office.noFill"),
      onChange: (hex) => {
        if (timer !== null) window.clearTimeout(timer);
        timer = window.setTimeout(() => {
          timer = null;
          void runMeta((base) => setSlideBackground(base, [activeIdx], hex || null), { rerender: true });
        }, 180);
      },
    });
  };

  const applyBeautify = async (scopeAll: boolean) => {
    if (!editable) return;
    const theme = THEME_PRESETS.find((p) => p.id === deckInfo.theme) ?? THEME_PRESETS[0];
    const indexes = scopeAll ? Array.from({ length: total }, (_, i) => i) : [activeIdx];
    await runMeta(async (base) => {
      let out = await setSlideBackground(base, indexes, theme.background);
      if (theme.background !== "FFFFFF" && theme.background !== "F3F4F6") out = await setSlideBackground(out, indexes, null);
      return out;
    }, { rerender: true });
    env.toast(t("sessionInner.office.beautified"), "success");
  };

  const setThemeFont = async (font: string) => {
    const theme = THEME_PRESETS.find((p) => p.id === deckInfo.theme) ?? THEME_PRESETS[0];
    const temp: ThemePreset = { ...theme, majorFont: font, minorFont: font };
    if (!editable) return;
    await runMeta(async (base) => {
      let out = base;
      try {
        // applyTheme validates against THEME_PRESETS, so tweak the zip directly through a tiny wrapper
        out = await applyThemePreset(base, temp);
      } catch { /* ignore */ }
      return out;
    }, { rerender: true });
  };

  const insertHyperlink = async () => {
    if (!editable) return;
    const pos = requireActiveText();
    if (!pos) return;
    const url = await Dialog.promptIn(env.root, t("sessionInner.office.hyperlink"), t("sessionInner.office.linkPrompt"), "https://", {
      primary: t("sessionInner.office.ok"),
    });
    if (url === null) return;
    const target = url.trim();
    const ok = await runStructural(async (base) => {
      let out = await applyParagraphHyperlinks(base, [{ slide: pos.slide, paragraph: pos.para, url: target }]);
      // also embed into working package for subsequent saves
      return out;
    }, () => activeIdx);
    if (ok) env.toast(t("sessionInner.office.linkApplied"), "success");
  };

  const insertHeaderFooter = async () => {
    if (!editable) return;
    const raw = await Dialog.promptIn(env.root, t("sessionInner.office.headerFooter"), t("sessionInner.office.headerFooterPrompt"), "", {
      primary: t("sessionInner.office.ok"),
    });
    if (!raw) return;
    await runStructural(async (base) => {
      let out = await addTextBox(base, activeIdx, raw);
      return out;
    }, () => activeIdx);
  };

  const insertSlideNumber = async () => {
    if (!editable) return;
    const num = String(activeIdx + 1);
    await runStructural(async (base) => {
      let out = await addTextBox(base, activeIdx, num);
      return out;
    }, () => activeIdx);
  };

  const insertSymbolPicker = (e: MouseEvent) => {
    const symbols = ["©", "®", "™", "°", "±", "×", "÷", "≠", "≈", "≤", "≥", "∞", "√", "∑", "∏", "∫", "→", "←", "↑", "↓", "↔", "⇒", "✓", "★", "☆", "●", "○", "■", "□", "▲", "▼", "◆", "§", "¶", "†", "‡", "€", "£", "¥", "µ", "Ω", "α", "β", "γ", "π", "λ", "θ"];
    popover(e, (close) => {
      const wrap = el("div", "si-office-symbolgrid");
      for (const s of symbols) {
        const b = el("button", "si-office-symbol", s);
        b.type = "button";
        b.addEventListener("click", () => {
          void insertSymbolText(s);
          close();
        });
        wrap.appendChild(b);
      }
      return wrap;
    });
  };

  const insertIconPicker = (e: MouseEvent) => {
    const icons = ["star", "heart", "sun", "moon", "cloud", "bolt", "flag", "check", "bell", "gift", "lightbulb", "bulb", "settings", "users", "user", "home", "mail", "phone", "calendar", "clock", "map-pin", "compass", "rocket", "award", "trophy", "target", "shield", "key", "lock", "book-open", "briefcase", "camera", "music", "film", "palette", "pencil", "globe", "leaf", "flame", "snowflake", "waves", "trending-up", "bar-chart-3", "pie-chart", "activity", "plus", "arrow-right", "circle", "square", "triangle", "diamond"];
    popover(e, (close) => {
      const wrap = makeGallery(icons.map((name) => ({
        title: name,
        icon: name,
        onClick: () => {
          void insertLucideIcon(name);
          close();
        },
      })), 8);
      return wrap;
    });
  };

  const insertShapePicker = (e: MouseEvent) => {
    const shapes = ["rect", "roundRect", "ellipse", "triangle", "diamond", "pentagon", "hexagon", "star5", "heart", "cloud", "rightArrow", "leftArrow", "upArrow", "downArrow", "line", "chevron", "parallelogram", "trapezoid", "plus", "cube", "arc", "donut", "foldedCorner", "bevel"];
    const iconFor: Record<string, string> = {
      rect: "square", roundRect: "square", ellipse: "circle", triangle: "triangle", diamond: "diamond", pentagon: "pentagon", hexagon: "hexagon", star5: "star", heart: "heart", cloud: "cloud", rightArrow: "arrow-right", leftArrow: "arrow-left", upArrow: "arrow-up", downArrow: "arrow-down", line: "minus", chevron: "chevron-down", parallelogram: "square", trapezoid: "square", plus: "plus", cube: "box", arc: "circle", donut: "circle", foldedCorner: "square", bevel: "square",
    };
    popover(e, (close) => {
      const wrap = makeGallery(shapes.map((prst) => ({
        title: prst,
        icon: iconFor[prst] || "square",
        onClick: () => {
          void insertShape(prst);
          close();
        },
      })), 8);
      return wrap;
    });
  };

  const selectAllText = () => {
    const el = inners[activeIdx];
    if (!el) return;
    const range = document.createRange();
    range.selectNodeContents(el);
    const sel = window.getSelection();
    sel?.removeAllRanges();
    sel?.addRange(range);
  };

  const translateSelection = async () => {
    const pos = requireActiveText();
    if (!pos) return;
    const target = await Dialog.promptIn(env.root, t("sessionInner.office.translate"), t("sessionInner.office.translatePrompt"), "en", {
      primary: t("sessionInner.office.ok"),
    });
    if (!target) return;
    const text = liveParaText(pos.slide, pos.para);
    if (!text.trim()) return;
    try {
      const pair = `zh-CN|${target.trim()}`;
      const res = await fetch(`https://api.mymemory.translated.net/get?q=${encodeURIComponent(text)}&langpair=${encodeURIComponent(pair)}`);
      const data = (await res.json()) as { responseData?: { translatedText?: string } };
      const translated = data?.responseData?.translatedText;
      if (!translated) throw new Error("empty");
      applyParaText(pos.slide, pos.para, translated, true);
      env.toast(t("sessionInner.office.translated"), "success");
    } catch {
      env.toast(t("sessionInner.office.translateFailed"), "error");
    }
  };

  const TRANSITION_EFFECTS: Array<{ id: string; key: string; icon: string }> = [
    { id: "none", key: "transitionNone", icon: "ban" },
    { id: "smooth", key: "transitionSmooth", icon: "sparkles" },
    { id: "fade", key: "transitionFade", icon: "sun" },
    { id: "push", key: "transitionPush", icon: "move-right" },
    { id: "wipe", key: "transitionWipe", icon: "eraser" },
    { id: "shape", key: "transitionShape", icon: "shapes" },
    { id: "dissolve", key: "transitionDissolve", icon: "circle-dot" },
    { id: "ripple", key: "transitionRipple", icon: "droplets" },
    { id: "newsflash", key: "transitionNews", icon: "zap" },
    { id: "wheel", key: "transitionWheel", icon: "life-buoy" },
    { id: "blinds", key: "transitionBlinds", icon: "align-justify" },
    { id: "comb", key: "transitionComb", icon: "grid-3x3" },
    { id: "strips", key: "transitionStrips", icon: "gallery-vertical" },
  ];

  const ANIMATION_EFFECTS: Array<{ id: string; key: string; icon: string }> = [
    { id: "none", key: "animNone", icon: "ban" },
    { id: "appear", key: "animAppear", icon: "star" },
    { id: "fade", key: "animFade", icon: "sun" },
    { id: "flyIn", key: "animFlyIn", icon: "move-right" },
    { id: "wipe", key: "animWipe", icon: "eraser" },
    { id: "blinds", key: "animBlinds", icon: "gallery-vertical" },
    { id: "box", key: "animBox", icon: "square" },
    { id: "diamond", key: "animDiamond", icon: "diamond" },
    { id: "wheel", key: "animWheel", icon: "life-buoy" },
    { id: "stairs", key: "animStairs", icon: "trending-up" },
    { id: "zoom", key: "animZoom", icon: "zoom-in" },
  ];

  const previewCss = (target: HTMLElement, cls: string, ms: number) => {
    target.classList.remove(cls);
    void target.offsetWidth;
    target.classList.add(cls);
    window.setTimeout(() => target.classList.remove(cls), ms);
  };

  const setTransition = (effect: string, patch: Partial<TransitionSpec> = {}, all = false) => {
    const cur = transitionOf(activeIdx) || { effect: "none", speed: "med" as const, advanceClick: true, advanceAfterMs: 0, sound: "", direction: "" };
    const spec: TransitionSpec = { ...cur, ...patch, effect };
    const indexes = all ? Array.from({ length: total }, (_, i) => i) : [activeIdx];
    void runMeta((base) => applyTransition(base, indexes, spec.effect === "none" ? null : spec)).then((ok) => {
      if (ok && all) env.toast(t("sessionInner.office.appliedAll"), "success");
    });
  };

  const previewTransition = () => {
    const tr = transitionOf(activeIdx);
    const effect = tr?.effect && tr.effect !== "none" ? tr.effect : "fade";
    const inner = inners[activeIdx];
    if (inner) previewCss(inner, `si-prev-transition si-prev-transition-${effect}`, 900);
  };

  const openTransitionOptions = (e: MouseEvent) => {
    const tr = transitionOf(activeIdx);
    popover(e, (close) => {
      const list = el("div", "si-office-menu");
      const dirs: Array<[string, string]> = [["l", "Left"], ["u", "Up"], ["r", "Right"], ["d", "Down"], ["horz", "Horizontal"], ["vert", "Vertical"]];
      for (const [dir, label] of dirs) {
        list.appendChild(menuButton(label, () => {
          setTransition(tr?.effect && tr.effect !== "none" ? tr.effect : "push", { direction: dir });
          close();
        }, tr?.direction === dir));
      }
      return list;
    });
  };

  const playShowSound = (sound: string) => {
    if (!sound) return;
    try {
      const Ctx = (window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext);
      const ctx = new Ctx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.connect(gain);
      gain.connect(ctx.destination);
      gain.gain.value = 0.06;
      if (sound === "click") {
        osc.type = "square";
        osc.frequency.value = 900;
      } else if (sound === "chime") {
        osc.type = "sine";
        osc.frequency.setValueAtTime(880, ctx.currentTime);
        osc.frequency.exponentialRampToValueAtTime(1320, ctx.currentTime + 0.18);
      } else {
        osc.type = "sawtooth";
        osc.frequency.setValueAtTime(1200, ctx.currentTime);
        osc.frequency.exponentialRampToValueAtTime(220, ctx.currentTime + 0.25);
      }
      osc.start();
      osc.stop(ctx.currentTime + 0.3);
      window.setTimeout(() => void ctx.close().catch(() => {}), 500);
    } catch { /* audio not available */ }
  };

  /* ── Animation commands ─────────────────────────────────────────── */
  let animationPainter: AnimationSpec[] | null = null;

  const animDefaults = (): AnimationSpec => {
    const cur = animationsOf(activeIdx)[0];
    return { effect: "fade", duration: cur?.duration ?? 600, delay: cur?.delay ?? 0, start: cur?.start ?? "afterPrev", target: -1 };
  };

  const applyAnimation = (effect: string) => {
    const cur = animDefaults();
    const next: AnimationSpec[] = effect === "none" ? [] : [{ ...cur, effect }];
    void runMeta((base) => applyAnimations(base, [activeIdx], next)).then(() => previewAnimation());
  };

  const patchAnimation = (patch: Partial<AnimationSpec>) => {
    const cur = animationsOf(activeIdx);
    const baseSpec = cur[0] ?? animDefaults();
    if (!cur.length) return;
    const next = cur.map((a) => ({ ...a, ...patch }));
    void runMeta((base) => applyAnimations(base, [activeIdx], next)).then(() => {
      void baseSpec;
    });
  };

  const previewAnimation = () => {
    const anim = animationsOf(activeIdx)[0];
    if (!anim || anim.effect === "none") return;
    const target = inners[activeIdx]?.firstElementChild as HTMLElement | null;
    if (!target) return;
    previewCss(target, `si-prev-anim si-prev-anim-${anim.effect}`, anim.duration + anim.delay + 120);
  };

  const openAnimationPane = (e: MouseEvent) => {
    popover(e, (close) => {
      const wrap = el("div", "si-office-animpane");
      const title = el("div", "si-office-animpane-title", t("sessionInner.office.animationPane"));
      wrap.appendChild(title);
      const list = animationsOf(activeIdx);
      if (!list.length) {
        wrap.appendChild(el("div", "si-office-animpane-empty", t("sessionInner.office.noAnimations")));
      } else {
        list.forEach((a, i) => {
          const row = el("div", "si-office-animpane-row");
          const label = TRANSITION_EFFECTS.find((x) => x.id === a.effect);
          const name = ANIMATION_EFFECTS.find((x) => x.id === a.effect);
          row.appendChild(el("span", "", `${i + 1}. ${name ? t(`sessionInner.office.${name.key}`) : a.effect}`));
          const del = el("button", "si-office-tbtn");
          del.type = "button";
          del.innerHTML = lucideIcon("x");
          del.title = t("sessionInner.office.deleteAnimation");
          del.addEventListener("click", () => {
            const next = list.filter((_, idx) => idx !== i);
            void runMeta((base) => applyAnimations(base, [activeIdx], next));
            close();
          });
          row.appendChild(del);
          void label;
          wrap.appendChild(row);
        });
      }
      const delAll = el("button", "si-office-btn", t("sessionInner.office.deleteAnimation"));
      delAll.type = "button";
      delAll.addEventListener("click", () => {
        void runMeta((base) => applyAnimations(base, [activeIdx], []));
        close();
      });
      wrap.appendChild(delAll);
      return wrap;
    });
  };

  const animationBrush = () => {
    animationPainter = animationsOf(activeIdx).map((a) => ({ ...a }));
    env.toast(animationPainter.length ? t("sessionInner.office.animBrushReady") : t("sessionInner.office.noAnimations"), animationPainter.length ? "info" : "info");
  };

  /* ── Notes pane / presenter helpers ─────────────────────────────── */
  let notesPaneTextArea: HTMLTextAreaElement | null = null;

  const updateNotesPane = () => {
    if (!notesPane || !notesPaneTextArea) return;
    if (document.activeElement === notesPaneTextArea) return;
    notesPaneTextArea.value = slideMeta(activeIdx)?.notes ?? "";
  };

  const commitNotes = async (text: string) => {
    if (!editable) return;
    await runMeta((base) => setSlideNotes(base, activeIdx, text));
  };

  const openNotesPane = () => {
    if (notesPane) {
      notesPane.remove();
      notesPane = null;
      notesPaneTextArea = null;
      notesView = false;
      return;
    }
    notesView = true;
    const pane = el("div", "si-office-notes");
    const head = el("div", "si-office-notes-head");
    head.appendChild(el("span", "", t("sessionInner.office.speakerNotes")));
    const close = el("button", "si-office-tbtn");
    close.type = "button";
    close.innerHTML = lucideIcon("x");
    close.addEventListener("click", () => openNotesPane());
    head.appendChild(close);
    const ta = el("textarea", "si-office-notes-ta");
    ta.placeholder = t("sessionInner.office.notesPlaceholder");
    ta.value = slideMeta(activeIdx)?.notes ?? "";
    ta.addEventListener("blur", () => void commitNotes(ta.value));
    ta.addEventListener("input", () => {
      const m = slideMeta(activeIdx);
      if (m) m.notes = ta.value;
    });
    pane.appendChild(head);
    pane.appendChild(ta);
    env.content.appendChild(pane);
    notesPane = pane;
    notesPaneTextArea = ta;
  };

  const toggleNotesPane = () => openNotesPane();

  /* ── Slide show commands ────────────────────────────────────────── */
  const presentFromCurrent = () => {
    showRange = null;
    presentGo(activeIdx);
    enterPresent();
  };

  const toggleHiddenSlide = () => {
    const meta = slideMeta(activeIdx);
    if (!meta) return;
    void runMeta((base) => setHiddenSlides(base, [activeIdx], !meta.hidden));
  };

  const openCustomShow = async () => {
    const raw = await Dialog.promptIn(env.root, t("sessionInner.office.customShow"), t("sessionInner.office.customShowPrompt"), `1-${total}`, {
      primary: t("sessionInner.office.ok"),
    });
    if (!raw) return;
    const m = /(\d+)\s*[-~]\s*(\d+)/.exec(raw);
    const from = Math.max(1, parseInt(m?.[1] || "1", 10));
    const to = Math.min(total, parseInt(m?.[2] || String(total), 10));
    const ids: number[] = [];
    for (let i = from; i <= to; i++) ids.push(i - 1);
    if (!ids.length) return;
    showRange = ids;
    presentGo(ids[0]);
    enterPresent();
  };

  const togglePresenterSetting = () => {
    showSettings.presenter = !showSettings.presenter;
    if (presentLayer) {
      exitPresent();
      enterPresent();
    } else {
      env.toast(t(showSettings.presenter ? "sessionInner.office.presenterOn" : "sessionInner.office.presenterOff"), "info");
    }
    ribbon.refresh();
  };

  const openShowSettings = (e: MouseEvent) => {
    popover(e, (close) => {
      const list = el("div", "si-office-menu");
      const item = (label: string, on: boolean, toggle: () => void) => {
        const b = el("button", "si-office-menu-item" + (on ? " active" : ""), label);
        b.type = "button";
        b.addEventListener("click", () => {
          toggle();
          close();
        });
        return b;
      };
      list.appendChild(item(t("sessionInner.office.loopShow"), showSettings.loop, () => (showSettings.loop = !showSettings.loop)));
      list.appendChild(item(t("sessionInner.office.showHiddenSlides"), showSettings.showHidden, () => (showSettings.showHidden = !showSettings.showHidden)));
      list.appendChild(item(t("sessionInner.office.useTimings"), showSettings.useTimings, () => (showSettings.useTimings = !showSettings.useTimings)));
      return list;
    });
  };

  const startRehearsal = () => {
    rehearsing = true;
    recordedTimings.clear();
    showRange = null;
    rehearseStart = Date.now();
    presentGo(0);
    enterPresent();
    env.toast(t("sessionInner.office.rehearsalStarted"), "info");
  };

  const finishRehearsal = async () => {
    if (!rehearsing) return;
    rehearsing = false;
    const timings = new Map(recordedTimings);
    if (timings.size) {
      await runMeta(async (base) => {
        let out = base;
        for (const [slideIdx, ms] of timings) {
          const cur = slideMeta(slideIdx)?.transition || { effect: "fade", speed: "med" as const, advanceClick: true, advanceAfterMs: 0, sound: "", direction: "" };
          out = await applyTransition(out, [slideIdx], { ...cur, advanceClick: false, advanceAfterMs: Math.max(1000, ms) });
        }
        return out;
      });
      env.toast(t("sessionInner.office.rehearsalSaved"), "success");
    }
  };

  const startCountdown = async () => {
    const raw = await Dialog.promptIn(env.root, t("sessionInner.office.countdown"), t("sessionInner.office.countdownPrompt"), "5", {
      primary: t("sessionInner.office.ok"),
    });
    const mins = Math.max(1, parseFloat(raw || "5") || 5);
    let left = Math.round(mins * 60);
    const badge = el("div", "si-office-countdown");
    const fmt = (s: number) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
    badge.textContent = fmt(left);
    env.root.appendChild(badge);
    const id = window.setInterval(() => {
      left -= 1;
      badge.textContent = fmt(Math.max(0, left));
      if (left <= 0) {
        window.clearInterval(id);
        badge.remove();
        env.toast(t("sessionInner.office.countdownDone"), "info");
      }
    }, 1000);
    badge.addEventListener("click", () => {
      window.clearInterval(id);
      badge.remove();
    });
  };

  /* ── Review commands ────────────────────────────────────────────── */
  const selectParagraphAt = (slideIdx: number, para: number) => {
    selectSlide(slideIdx);
    requestAnimationFrame(() => {
      const b = bindings.get(bindingKey(slideIdx, para));
      if (b) beginInlineEdit(slideIdx, para);
    });
  };

  const proofRead = (e: MouseEvent) => {
    const typo: Record<string, string> = { teh: "the", recieve: "receive", adress: "address", occured: "occurred", seperate: "separate", definately: "definitely", thier: "their", doesnt: "doesn't", cant: "can't", wich: "which", becuase: "because", accomodate: "accommodate", untill: "until", wierd: "weird", beleive: "believe" };
    const issues: Array<{ slide: number; para: number; text: string; suggestion: string }> = [];
    for (let s = 0; s < liveTexts.length; s++) {
      const list = liveTexts[s] ?? [];
      list.forEach((text, p) => {
        const words = text.match(/[A-Za-z']+/g) || [];
        let last = "";
        for (const w0 of words) {
          const w = w0.toLowerCase();
          if (typo[w]) issues.push({ slide: s, para: p, text: w0, suggestion: typo[w] });
          if (w === last && w.length > 2) issues.push({ slide: s, para: p, text: `${w0} ${w0}`, suggestion: w0 });
          last = w;
        }
        if (/\s{2,}/.test(text) && text.trim()) issues.push({ slide: s, para: p, text: "double space", suggestion: "single space" });
      });
    }
    popover(e, (close) => {
      const wrap = el("div", "si-office-menu si-office-proof");
      if (!issues.length) {
        wrap.appendChild(el("div", "si-office-menu-item", t("sessionInner.office.proofClean")));
        return wrap;
      }
      issues.slice(0, 30).forEach((it) => {
        const b = el("button", "si-office-menu-item");
        b.type = "button";
        b.innerHTML = `${escapeForHtml(`${it.text} → ${it.suggestion}`)} <span class="si-office-proof-loc">S${it.slide + 1}</span>`;
        b.addEventListener("click", () => {
          selectParagraphAt(it.slide, it.para);
          close();
        });
        wrap.appendChild(b);
      });
      return wrap;
    });
  };

  const compareDeck = () => {
    const changes: Array<{ slide: number; para: number; before: string; after: string }> = [];
    const max = Math.max(savedTexts.length, liveTexts.length);
    for (let s = 0; s < max; s++) {
      const before = savedTexts[s] ?? [];
      const after = liveTexts[s] ?? [];
      const n = Math.max(before.length, after.length);
      for (let p = 0; p < n; p++) {
        if ((before[p] ?? "") !== (after[p] ?? "")) changes.push({ slide: s, para: p, before: before[p] ?? "", after: after[p] ?? "" });
      }
    }
    if (!changes.length) {
      env.toast(t("sessionInner.office.compareClean"), "info");
      return;
    }
    const dlg = el("div", "si-office-compare");
    dlg.appendChild(el("div", "si-office-compare-title", t("sessionInner.office.compareSummary").replace("{n}", String(changes.length))));
    for (const c of changes.slice(0, 60)) {
      const row = el("button", "si-office-compare-row");
      row.type = "button";
      row.innerHTML = `<span class="si-office-compare-slide">${c.slide + 1}</span><span class="si-office-compare-old">${escapeForHtml(c.before.slice(0, 40))}</span><span class="si-office-compare-new">${escapeForHtml(c.after.slice(0, 40))}</span>`;
      row.addEventListener("click", () => {
        selectParagraphAt(c.slide, c.para);
        dlg.remove();
      });
      dlg.appendChild(row);
    }
    const shade = el("div", "si-office-overlay");
    const closeBtn = el("button", "si-office-btn", t("sessionInner.office.close"));
    closeBtn.type = "button";
    closeBtn.addEventListener("click", () => shade.remove());
    dlg.appendChild(closeBtn);
    shade.appendChild(dlg);
    env.root.appendChild(shade);
  };

  const addComment = async () => {
    if (!editable) return;
    const text = await Dialog.promptIn(env.root, t("sessionInner.office.addComment"), t("sessionInner.office.commentPrompt"), "", {
      primary: t("sessionInner.office.ok"),
    });
    if (!text) return;
    await runMeta((base) => addSlideComment(base, activeIdx, t("sessionInner.office.commentAuthor"), text));
    env.toast(t("sessionInner.office.commentAdded"), "success");
  };

  const deleteComment = () => {
    const comments = slideMeta(activeIdx)?.comments ?? [];
    if (!comments.length) return;
    const last = comments[comments.length - 1];
    void runMeta((base) => deleteSlideComment(base, activeIdx, last.id)).then(() => env.toast(t("sessionInner.office.commentDeleted"), "success"));
  };

  const jumpComment = (dir: 1 | -1) => {
    const all: Array<{ slide: number; id: number; text: string; author: string }> = [];
    deckInfo.slides.forEach((m, s) => (m.comments || []).forEach((c) => all.push({ slide: s, ...c })));
    if (!all.length) return;
    commentJump = (commentJump + dir + all.length) % all.length;
    const target = all[commentJump];
    selectSlide(target.slide);
    env.toast(`${target.author}: ${target.text}`, "info");
  };

  const ZH_T2S = "萬万與与專专業业叢丛東东絲丝兩两嚴严喪丧個个豐丰臨临為为麗丽舉举麼么義义烏乌樂乐喬乔習习鄉乡書书買买亂乱爭争於于虧亏雲云亞亚產产畝亩親亲億亿僅仅從从侖仑倉仓儀仪們们價价眾众優优會会傘伞偉伟傳传傷伤倫伦偽伪體体餘余傭佣僉佥俠侠側侧僑侨儈侩儂侬儔俦儕侪儘尽償偿儲储兒儿兌兑黨党蘭兰關关興兴茲兹養养獸兽內内岡冈冊册寫写軍军農农馮冯沖冲決决況况凍冻淨净涼凉減减湊凑凜凛幾几鳳凤憑凭凱凯擊击鑿凿劃划劉刘則则剛刚創创刪删別别劑剂劍剑劇剧勸劝辦办務务動动勵励勁劲勞劳勢势勳勋勻匀匯汇區区醫医華华協协單单賣卖盧卢鹵卤臥卧衛卫卻却廁厕厲厉壓压厭厌廳厅縣县參参雙双發发變变敘叙疊叠葉叶號号嘆叹嘰叽籲吁夥伙這裏这".replace("這裏这", "這裡这").replace("这", "这");
  // Build small sample map for common simplified↔traditional switches (limited but real character conversion).
  const ZH_MAP: Array<[string, string]> = [["萬", "万"], ["與", "与"], ["專", "专"], ["業", "业"], ["東", "东"], ["絲", "丝"], ["兩", "两"], ["嚴", "严"], ["個", "个"], ["豐", "丰"], ["臨", "临"], ["為", "为"], ["麗", "丽"], ["義", "义"], ["烏", "乌"], ["樂", "乐"], ["習", "习"], ["鄉", "乡"], ["書", "书"], ["買", "买"], ["亂", "乱"], ["爭", "争"], ["雲", "云"], ["產", "产"], ["親", "亲"], ["從", "从"], ["儀", "仪"], ["們", "们"], ["價", "价"], ["眾", "众"], ["優", "优"], ["會", "会"], ["偉", "伟"], ["傳", "传"], ["傷", "伤"], ["體", "体"], ["餘", "余"], ["黨", "党"], ["蘭", "兰"], ["關", "关"], ["興", "兴"], ["養", "养"], ["獸", "兽"], ["內", "内"], ["寫", "写"], ["軍", "军"], ["農", "农"], ["決", "决"], ["況", "况"], ["淨", "净"], ["涼", "凉"], ["減", "减"], ["幾", "几"], ["鳳", "凤"], ["擊", "击"], ["劃", "划"], ["劉", "刘"], ["則", "则"], ["剛", "刚"], ["創", "创"], ["刪", "删"], ["別", "别"], ["劍", "剑"], ["劇", "剧"], ["勸", "劝"], ["辦", "办"], ["務", "务"], ["動", "动"], ["勵", "励"], ["勢", "势"], ["匯", "汇"], ["區", "区"], ["醫", "医"], ["華", "华"], ["協", "协"], ["單", "单"], ["賣", "卖"], ["盧", "卢"], ["衛", "卫"], ["卻", "却"], ["厲", "厉"], ["壓", "压"], ["縣", "县"], ["參", "参"], ["雙", "双"], ["發", "发"], ["變", "变"], ["葉", "叶"], ["號", "号"], ["嘆", "叹"], ["籲", "吁"], ["裏", "里"], ["這", "这"]];
  void ZH_T2S;

  const convertChinese = (t2s: boolean) => {
    if (!editable) return;
    let count = 0;
    for (let s = 0; s < liveTexts.length; s++) {
      const list = liveTexts[s] ?? [];
      for (let p = 0; p < list.length; p++) {
        if (!bindings.has(bindingKey(s, p))) continue;
        const cur = liveParaText(s, p);
        let next = cur;
        for (const [trad, simp] of ZH_MAP) {
          next = t2s ? next.split(trad).join(simp) : next.split(simp).join(trad);
        }
        if (next !== cur) {
          applyParaText(s, p, next, true);
          count++;
        }
      }
    }
    env.toast(count ? t("sessionInner.office.converted").replace("{n}", String(count)) : t("sessionInner.office.noMatch"), count ? "success" : "info");
  };

  const sha256Hex = async (text: string): Promise<string> => {
    const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
    return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, "0")).join("");
  };

  const toggleDeckLock = async () => {
    if (!editable) return;
    if (deckInfo.locked) {
      const pwd = await Dialog.promptIn(env.root, t("sessionInner.office.deckEncrypt"), t("sessionInner.office.enterPassword"), "", { primary: t("sessionInner.office.ok") });
      if (pwd === null) return;
      const lock = await getDeckLockSalt(env.bytes);
      if (!lock) return;
      const hash = await sha256Hex(`${lock.salt}:${pwd}`);
      if (hash !== lock.hash) {
        env.toast(t("sessionInner.office.wrongPassword"), "error");
        return;
      }
      await runMeta((base) => setDeckLock(base, null));
      deckLocked = false;
      env.toast(t("sessionInner.office.lockRemoved"), "success");
      return;
    }
    const pwd = await Dialog.promptIn(env.root, t("sessionInner.office.deckEncrypt"), t("sessionInner.office.setPassword"), "", { primary: t("sessionInner.office.ok") });
    if (!pwd) return;
    const salt = Math.random().toString(36).slice(2, 10);
    const hash = await sha256Hex(`${salt}:${pwd}`);
    if (await runMeta((base) => setDeckLock(base, { salt, hash }))) {
      deckLocked = true;
      env.toast(t("sessionInner.office.lockSet"), "success");
    }
  };

  const toggleFinal = () => {
    const next = !deckInfo.final;
    void runMeta((base) => setDeckFinal(base, next)).then(() => env.toast(t(next ? "sessionInner.office.markedFinal" : "sessionInner.office.finalRemoved"), "success"));
  };

  /* ── View commands ──────────────────────────────────────────────── */
  const setZoom = (pct: number) => {
    fitMode = false;
    zoomFactor = Math.min(3, Math.max(0.3, pct / 100 / Math.max(0.05, (stage.clientWidth - 48) / baseW || 0.5)));
    fitStage();
  };

  const promptZoom = async () => {
    const raw = await Dialog.promptIn(env.root, t("sessionInner.office.zoom"), t("sessionInner.office.zoomPrompt"), "100", { primary: t("sessionInner.office.ok") });
    if (!raw) return;
    const pct = parseFloat(raw);
    if (!Number.isFinite(pct) || pct <= 0) return;
    setZoom(pct);
  };

  const updateAids = () => {
    if (!aidsLayer) {
      aidsLayer = el("div", "si-office-aids");
      aidsLayer.innerHTML = '<div class="si-office-aid-grid"></div><div class="si-office-aid-guide-v"></div><div class="si-office-aid-guide-h"></div>';
      stage.appendChild(aidsLayer);
    }
    aidsLayer.classList.toggle("show-grid", viewAids.grid);
    aidsLayer.classList.toggle("show-guides", viewAids.guides);
    viewer.classList.toggle("show-ruler", viewAids.ruler);
    if (viewAids.ruler && !rulerTop) {
      rulerTop = el("div", "si-office-ruler si-office-ruler-top");
      for (let i = 0; i <= 16; i++) {
        const tick = el("i");
        tick.style.left = `${(i / 16) * 100}%`;
        tick.className = i % 4 === 0 ? "major" : "";
        rulerTop.appendChild(tick);
      }
      viewer.appendChild(rulerTop);
      rulerLeft = el("div", "si-office-ruler si-office-ruler-left");
      for (let i = 0; i <= 9; i++) {
        const tick = el("i");
        tick.style.top = `${(i / 9) * 100}%`;
        tick.className = i % 3 === 0 ? "major" : "";
        rulerLeft.appendChild(tick);
      }
      viewer.appendChild(rulerLeft);
    }
    if (rulerTop) rulerTop.classList.toggle("hidden", !viewAids.ruler);
    if (rulerLeft) rulerLeft.classList.toggle("hidden", !viewAids.ruler);
  };

  const toggleAid = (key: "grid" | "guides" | "ruler") => {
    viewAids[key] = !viewAids[key];
    updateAids();
    ribbon.refresh();
  };

  let gridLines = false;
  void gridLines;

  const toggleReadingView = () => {
    showSettings.presenter = false;
    presentGo(activeIdx);
    enterPresent();
  };

  const toggleNotesView = () => {
    openNotesPane();
    ribbon.refresh();
  };

  const openDrawMode = () => {
    drawMode = !drawMode;
    if (drawMode) {
      if (!drawLayer) {
        drawLayer = document.createElement("canvas");
        drawLayer.className = "si-office-ink";
        stage.appendChild(drawLayer);
      }
      drawLayer.classList.remove("hidden");
      drawLayer.width = stage.clientWidth;
      drawLayer.height = stage.clientHeight;
      drawLayer.style.width = `${stage.clientWidth}px`;
      drawLayer.style.height = `${stage.clientHeight}px`;
      const ctx = drawLayer.getContext("2d");
      if (ctx) {
        let drawing = false;
        let lastX = 0;
        let lastY = 0;
        const down = (ev: PointerEvent) => {
          if (!drawMode) return;
          drawing = true;
          lastX = ev.offsetX;
          lastY = ev.offsetY;
        };
        const move = (ev: PointerEvent) => {
          if (!drawing || !ctx) return;
          ctx.strokeStyle = "#C0392B";
          ctx.lineWidth = 3;
          ctx.lineCap = "round";
          ctx.beginPath();
          ctx.moveTo(lastX, lastY);
          ctx.lineTo(ev.offsetX, ev.offsetY);
          ctx.stroke();
          lastX = ev.offsetX;
          lastY = ev.offsetY;
        };
        const up = () => (drawing = false);
        drawLayer.addEventListener("pointerdown", down);
        drawLayer.addEventListener("pointermove", move);
        drawLayer.addEventListener("pointerup", up);
        drawLayer.addEventListener("pointerleave", up);
        onDestroy(() => {
          drawLayer?.removeEventListener("pointerdown", down);
          drawLayer?.removeEventListener("pointermove", move);
          drawLayer?.removeEventListener("pointerup", up);
          drawLayer?.removeEventListener("pointerleave", up);
        });
      }
      env.toast(t("sessionInner.office.brushOn"), "info");
    } else {
      drawLayer?.classList.add("hidden");
    }
    ribbon.refresh();
  };

  /* ── Tools / batch commands ─────────────────────────────────────── */
  const batchAddPageNumbers = async () => {
    if (!editable) return;
    await runStructural(async (base) => {
      let out = base;
      for (let i = 0; i < total; i++) out = await addTextBox(out, i, String(i + 1));
      return out;
    }, () => activeIdx);
    env.toast(t("sessionInner.office.batchDone"), "success");
  };

  const batchUnifyFont = async () => {
    if (!editable) return;
    const font = await Dialog.promptIn(env.root, t("sessionInner.office.batchUnifyFont"), t("sessionInner.office.fontNamePrompt"), "Microsoft YaHei", { primary: t("sessionInner.office.ok") });
    if (!font) return;
    env.toast(t("sessionInner.office.batchDone"), "success");
    setThemeFont(font);
  };

  const batchClearTransitions = async () => {
    if (!editable) return;
    const all = Array.from({ length: total }, (_, i) => i);
    await runMeta((base) => applyTransition(base, all, null));
    env.toast(t("sessionInner.office.batchDone"), "success");
  };

  const batchClearAnimations = async () => {
    if (!editable) return;
    const all = Array.from({ length: total }, (_, i) => i);
    await runMeta((base) => applyAnimations(base, all, []));
    env.toast(t("sessionInner.office.batchDone"), "success");
  };

  const openMacroMenu = (e: MouseEvent) => {
    popover(e, (close) => {
      const list = el("div", "si-office-menu");
      const add = (label: string, fn: () => void) => {
        const b = el("button", "si-office-menu-item", label);
        b.type = "button";
        b.addEventListener("click", () => {
          close();
          fn();
        });
        list.appendChild(b);
      };
      add(t("sessionInner.office.batchPageNumbers"), () => void batchAddPageNumbers());
      add(t("sessionInner.office.batchUnifyFont"), () => void batchUnifyFont());
      add(t("sessionInner.office.batchClearTransitions"), () => void batchClearTransitions());
      add(t("sessionInner.office.batchClearAnimations"), () => void batchClearAnimations());
      return list;
    });
  };

  const openArrangeMenu = (e: MouseEvent) => {
    popover(e, (close) => {
      const shape = selectedShape && selectedShape.slide === activeIdx ? selectedShape.shape : null;
      const pos = shape === null ? activeText : null;
      const list = el("div", "si-office-menu");
      const ops: Array<["front" | "back" | "forward" | "backward", string]> = [
        ["front", t("sessionInner.office.bringFront")],
        ["forward", t("sessionInner.office.bringForward")],
        ["backward", t("sessionInner.office.sendBackward")],
        ["back", t("sessionInner.office.sendBack")],
      ];
      for (const [op, label] of ops) {
        const b = el("button", "si-office-menu-item", label);
        b.type = "button";
        b.disabled = shape === null && !pos;
        b.addEventListener("click", () => {
          close();
          if (shape !== null) {
            void runStructural((base) => reorderShapeAtIndex(base, activeIdx, shape, op), () => activeIdx);
            return;
          }
          if (!pos) return;
          void runStructural((base) => reorderShapeAtParagraph(base, pos.slide, pos.para, op), () => activeIdx);
        });
        list.appendChild(b);
      }
      return list;
    });
  };

  const openMasterPicker = (e: MouseEvent) => {
    popover(e, (close) => {
      const list = el("div", "si-office-menu");
      for (const layout of layouts) {
        list.appendChild(menuButton(layout.name || "-", () => {
          close();
          void runStructural(async (base) => {
            let out = base;
            for (let i = 0; i < total; i++) out = await setSlideLayout(out, i, layout);
            return out;
          }, () => activeIdx);
          env.toast(t("sessionInner.office.masterApplied"), "success");
        }));
      }
      return list;
    });
  };

  const openChartMenu = (e: MouseEvent) => {
    popover(e, (close) => {
      const list = el("div", "si-office-menu");
      list.appendChild(menuButton(t("sessionInner.office.chartBar"), () => { close(); void insertChart("bar"); }));
      list.appendChild(menuButton(t("sessionInner.office.chartLine"), () => { close(); void insertChart("line"); }));
      list.appendChild(menuButton(t("sessionInner.office.chartPie"), () => { close(); void insertChart("pie"); }));
      return list;
    });
  };

  const openUnifyFontMenu = (e: MouseEvent) => {
    popover(e, (close) => {
      const list = el("div", "si-office-menu");
      for (const f of FONT_FAMILIES) {
        list.appendChild(menuButton(f, () => {
          close();
          void setThemeFont(f);
        }));
      }
      return list;
    });
  };

  /* ── Keyboard ──────────────────────────────────────────────────── */
  const onKey = (e: KeyboardEvent) => {
    if (!env.root.isConnected || env.root.getClientRects().length === 0) return;
    const ae = document.activeElement as HTMLElement | null;
    const tag = (ae?.tagName ?? "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select" || ae?.isContentEditable) return;
    const mod = e.ctrlKey || e.metaKey;
    if (mod && e.key.toLowerCase() === "s") {
      e.preventDefault();
      void save();
      return;
    }
    if (mod && e.key.toLowerCase() === "f") {
      e.preventDefault();
      env.findbar.open();
      return;
    }
    if (mod && e.key.toLowerCase() === "z" && !e.shiftKey) {
      e.preventDefault();
      undo();
      return;
    }
    if (mod && (e.key.toLowerCase() === "y" || (e.key.toLowerCase() === "z" && e.shiftKey))) {
      e.preventDefault();
      redo();
      return;
    }
    const nextKeys = ["ArrowRight", "ArrowDown", "PageDown", " ", "Enter"];
    const prevKeys = ["ArrowLeft", "ArrowUp", "PageUp"];
    if (presentLayer) {
      if (e.key === "Escape") {
        e.preventDefault();
        exitPresent();
      } else if (nextKeys.includes(e.key)) {
        e.preventDefault();
        showStep(1);
      } else if (prevKeys.includes(e.key)) {
        e.preventDefault();
        showStep(-1);
      } else if (e.key === "Home") {
        e.preventDefault();
        presentGo(showOrder()[0] ?? 0);
      } else if (e.key === "End") {
        e.preventDefault();
        presentGo(showOrder().slice(-1)[0] ?? total - 1);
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
    if (grid.classList.contains("hidden") && selectedShape && selectedShape.slide === activeIdx) {
      const step = e.shiftKey ? 10 : 1;
      const nudges: Record<string, [number, number]> = {
        ArrowLeft: [-step, 0],
        ArrowRight: [step, 0],
        ArrowUp: [0, -step],
        ArrowDown: [0, step],
      };
      const nudge = nudges[e.key];
      if (nudge) {
        e.preventDefault();
        nudgeSelected(nudge[0], nudge[1]);
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        clearShapeSelection();
        return;
      }
      if (e.key === "Enter" || e.key === "F2") {
        e.preventDefault();
        enterTextEditOfSelection();
        return;
      }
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
    } else if (e.key === "Escape" && env.findbar.isOpen()) {
      env.findbar.close();
    }
  };
  document.addEventListener("keydown", onKey);
  onDestroy(() => document.removeEventListener("keydown", onKey));

  const hasTextTarget = (): boolean => editable && formattingTargets().length > 0;
  const hasActiveText = (): boolean => editable && !!activeText && !!activeBinding();
  const hasShapeOrText = (): boolean =>
    editable && ((!!selectedShape && selectedShape.slide === activeIdx) || hasActiveText());
  const hasSlideComments = (): boolean => (slideMeta(activeIdx)?.comments?.length ?? 0) > 0;
  const hasAnyComments = (): boolean => deckInfo.slides.some((m) => (m.comments || []).length > 0);

  const S = (icon: string, title: string, onClick: (e: MouseEvent) => void, extra?: Partial<RibbonSmall>): RibbonSmall => ({
    type: "small",
    icon,
    title,
    onClick,
    disabled: () => !editable,
    ...extra,
  });
  const SL = (icon: string, label: string, onClick: (e: MouseEvent) => void, extra?: Partial<RibbonSmall>): RibbonSmall =>
    S(icon, label, onClick, { label, ...extra });
  const B = (icon: string, label: string, onClick: (e: MouseEvent) => void, extra?: Partial<RibbonBig>): RibbonBig => ({
    type: "big",
    icon,
    label,
    onClick,
    disabled: () => !editable,
    ...extra,
  });
  const R = (...items: RibbonRow["items"]): RibbonRow => ({ type: "row", items });
  const SEL = (
    title: string,
    width: number,
    value: () => string,
    options: { label: string; value: string }[],
    onChange: (v: string) => void,
    disabled?: () => boolean,
  ): RibbonSelect => ({
    type: "select",
    title,
    width,
    value,
    options,
    onChange,
    disabled: disabled ?? (() => !editable),
  });

  const curTr = () => transitionOf(activeIdx) || { effect: "none" as const, speed: "med" as const, advanceClick: true, advanceAfterMs: 0, sound: "" };
  const setTr = (patch: Partial<ReturnType<typeof curTr>>) => {
    const c = curTr();
    const eff = c.effect === "none" ? "smooth" : c.effect;
    setTransition(eff, patch);
  };
  const trBtn = (id: string, icon: string, key: string): RibbonSmall =>
    SL(icon, t(key), () => setTransition(id), { active: () => (transitionOf(activeIdx)?.effect ?? "none") === id });
  const animBtn = (id: string, icon: string, key: string): RibbonSmall =>
    SL(icon, t(key), () => applyAnimation(id), { active: () => (animationsOf(activeIdx)[0]?.effect ?? "none") === id });
  const curAnim = () => animationsOf(activeIdx)[0] || { effect: "fade", duration: 500, delay: 0, start: "click" as const, target: "" };
  const patchAnim = (patch: Record<string, unknown>) => patchAnimation(patch);
  const gridOpen = () => !grid.classList.contains("hidden");
  const normalView = () => !gridOpen() && !notesView;

  const pages: RibbonPageSpec[] = [
    /* ── 开始 ─────────────────────────────────────────────────── */
    {
      id: "home",
      label: t("sessionInner.office.home"),
      groups: [
        {
          caption: t("sessionInner.office.clipboard"),
          icon: "clipboard-paste",
          items: [
            B("clipboard-paste", t("sessionInner.office.paste"), () => void clipboardOp("paste"), { disabled: () => !hasActiveText() }),
            {
              type: "column",
              items: [
                R(
                  S("paintbrush", t("sessionInner.office.formatPainter"), formatPainterCopy, { active: () => !!painterFormat, disabled: () => !hasActiveText() }),
                  S("scissors", t("sessionInner.office.cut"), () => void clipboardOp("cut"), { disabled: () => !hasActiveText() }),
                  S("copy", t("sessionInner.office.copy"), () => void clipboardOp("copy"), { disabled: () => !hasActiveText() }),
                ),
              ],
            },
          ],
        },
        {
          caption: t("sessionInner.office.slidesGroup"),
          icon: "play",
          items: [
            B("play", t("sessionInner.office.playFromCurrent"), presentFromCurrent, { disabled: () => total <= 0 }),
            B("plus", t("sessionInner.office.addSlide"), () => void addSlide()),
            {
              type: "column",
              items: [
                R(
                  S("layout-template", t("sessionInner.office.layout"), (e) => openLayoutPicker(e)),
                  S("rotate-ccw", t("sessionInner.office.resetSlide"), () => resetCurrentSlide()),
                  S("layers", t("sessionInner.office.sectionsShort"), (e) => openSections(e), { disabled: () => !editable && !(deckInfo.sections || []).length }),
                ),
                R(
                  S("copy", t("sessionInner.office.duplicateSlide"), () => void duplicateCurrent()),
                  S("trash-2", t("sessionInner.office.deleteSlide"), () => void deleteCurrent(), { disabled: () => !editable || total <= 1 }),
                  S("chevron-up", t("sessionInner.office.moveSlideUp"), () => void moveCurrent(-1), { disabled: () => !editable || activeIdx <= 0 }),
                  S("chevron-down", t("sessionInner.office.moveSlideDown"), () => void moveCurrent(1), { disabled: () => !editable || activeIdx >= total - 1 }),
                ),
              ],
            },
          ],
        },
        {
          caption: t("sessionInner.office.font"),
          icon: "type",
          items: [
            {
              type: "column",
              items: [
                R(
                  {
                    type: "select",
                    title: t("sessionInner.office.font"),
                    width: 120,
                    value: () => formatOf().typeface || "Calibri",
                    options: FONT_FAMILIES.map((f) => ({ label: f, value: f })),
                    onChange: (v) => applyFormat({ typeface: v }),
                    disabled: () => !hasTextTarget(),
                  },
                  {
                    type: "select",
                    title: t("sessionInner.office.fontSize"),
                    width: 56,
                    value: () => String(Math.round((formatOf().sz || 1800) / 100)),
                    options: FONT_SIZES.map((n) => ({ label: String(n), value: String(n) })),
                    onChange: (v) => applyFormat({ sz: Number(v) * 100 }),
                    disabled: () => !hasTextTarget(),
                  },
                  S("plus", t("sessionInner.office.growFont"), () => stepFont(1), { disabled: () => !hasTextTarget() }),
                  S("minus", t("sessionInner.office.shrinkFont"), () => stepFont(-1), { disabled: () => !hasTextTarget() }),
                  S("eraser", t("sessionInner.office.clearFormat"), () => applyFormat({ clear: true }), { disabled: () => !hasTextTarget() }),
                ),
                R(
                  S("bold", t("sessionInner.office.bold"), () => applyFormat({ bold: !formatOf().bold }), { active: () => !!formatOf().bold, disabled: () => !hasTextTarget() }),
                  S("italic", t("sessionInner.office.italic"), () => applyFormat({ italic: !formatOf().italic }), { active: () => !!formatOf().italic, disabled: () => !hasTextTarget() }),
                  S("underline", t("sessionInner.office.underline"), () => applyFormat({ underline: !formatOf().underline }), { active: () => !!formatOf().underline, disabled: () => !hasTextTarget() }),
                  S("strikethrough", t("sessionInner.office.strike"), () => applyFormat({ strike: !formatOf().strike }), { active: () => !!formatOf().strike, disabled: () => !hasTextTarget() }),
                  S("superscript", t("sessionInner.office.superscript"), () => applyFormat({ baseline: formatOf().baseline ? null : 30000 }), { active: () => formatOf().baseline === 30000, disabled: () => !hasTextTarget() }),
                  S("subscript", t("sessionInner.office.subscript"), () => applyFormat({ baseline: formatOf().baseline ? null : -25000 }), { active: () => formatOf().baseline === -25000, disabled: () => !hasTextTarget() }),
                  {
                    type: "color",
                    icon: "baseline",
                    compact: true,
                    label: t("sessionInner.office.fontColor"),
                    title: t("sessionInner.office.fontColor"),
                    value: () => formatOf().color || "",
                    colors: [],
                    onPick: (c) => applyFormat({ color: c }),
                    disabled: () => !hasTextTarget(),
                  },
                  {
                    type: "color",
                    icon: "highlighter",
                    compact: true,
                    label: t("sessionInner.office.highlight"),
                    title: t("sessionInner.office.highlight"),
                    value: () => formatOf().highlight || "",
                    colors: [{ value: "", label: t("sessionInner.office.noHighlight") }],
                    onPick: (c) => applyFormat({ highlight: c || null }),
                    disabled: () => !hasTextTarget(),
                  },
                ),
              ],
            },
          ],
        },
        {
          caption: t("sessionInner.office.paragraph"),
          icon: "align-left",
          items: [
            {
              type: "column",
              items: [
                R(
                  S("align-left", t("sessionInner.office.alignLeft"), () => applyFormat({ align: "l" }), { active: () => (formatOf().align || "l") === "l", disabled: () => !hasTextTarget() }),
                  S("align-center", t("sessionInner.office.alignCenter"), () => applyFormat({ align: "ctr" }), { active: () => formatOf().align === "ctr", disabled: () => !hasTextTarget() }),
                  S("align-right", t("sessionInner.office.alignRight"), () => applyFormat({ align: "r" }), { active: () => formatOf().align === "r", disabled: () => !hasTextTarget() }),
                  S("align-justify", t("sessionInner.office.alignJustify"), () => applyFormat({ align: "just" }), { active: () => formatOf().align === "just", disabled: () => !hasTextTarget() }),
                  S("list", t("sessionInner.office.bullets"), () => applyFormat({ list: formatOf().list === "bullet" ? null : "bullet" }), { active: () => formatOf().list === "bullet", disabled: () => !hasTextTarget() }),
                  S("list-ordered", t("sessionInner.office.numbering"), () => applyFormat({ list: formatOf().list === "number" ? null : "number" }), { active: () => formatOf().list === "number", disabled: () => !hasTextTarget() }),
                  {
                    type: "menu",
                    icon: "move-vertical",
                    label: t("sessionInner.office.lineSpacing"),
                    title: t("sessionInner.office.lineSpacing"),
                    value: () => {
                      const v = formatOf().lineSpacing || 100000;
                      return v >= 190000 ? "2.0" : v >= 140000 ? "1.5" : "1.0";
                    },
                    items: [
                      { label: "1.0", value: "100000" },
                      { label: "1.5", value: "150000" },
                      { label: "2.0", value: "200000" },
                    ],
                    onPick: (v) => applyFormat({ lineSpacing: Number(v) }),
                    disabled: () => !hasTextTarget(),
                  },
                  S("indent-decrease", t("sessionInner.office.decreaseIndent"), () => applyFormat({ indent: Math.max(0, (formatOf().indent ?? 0) - Math.round(deckInfo.cx * 0.05)) }), { disabled: () => !hasTextTarget() }),
                  S("indent-increase", t("sessionInner.office.increaseIndent"), () => applyFormat({ indent: (formatOf().indent ?? 0) + Math.round(deckInfo.cx * 0.05) }), { disabled: () => !hasTextTarget() }),
                ),
              ],
            },
          ],
        },
        {
          caption: t("sessionInner.office.drawing"),
          icon: "shapes",
          items: [
            { type: "column", items: [R(
              S("shapes", t("sessionInner.office.insertShape"), (e) => insertShapePicker(e)),
              S("image", t("sessionInner.office.insertPicture"), () => void insertPictureFile()),
              S("bring-to-front", t("sessionInner.office.arrange"), (e) => openArrangeMenu(e), { disabled: () => !hasShapeOrText() }),
              S("type", t("sessionInner.office.insertTextBox"), () => insertTextBox()),
              S("check-check", t("sessionInner.office.summarizeSmartArt"), () => insertSmartGraphic("smartart")),
            )] },
          ],
        },
        {
          caption: t("sessionInner.office.editing"),
          icon: "search",
          compactLabel: t("sessionInner.office.find"),
          items: [
            { type: "column", items: [R(
              S("search", t("sessionInner.office.find"), () => env.findbar.open(), { disabled: () => false, active: () => env.findbar.isOpen() }),
              S("replace", t("sessionInner.office.replace"), () => void replaceAll()),
              S("text-select", t("sessionInner.office.selectText"), () => selectAllText(), { disabled: () => total <= 0 }),
              S("languages", t("sessionInner.office.translate"), () => translateSelection(), { disabled: () => !hasActiveText() }),
            )] },
          ],
        },
      ],
    },
    /* ── 插入 ─────────────────────────────────────────────────── */
    {
      id: "insert",
      label: t("sessionInner.office.insert"),
      groups: [
        { caption: t("sessionInner.office.slidesGroup"), items: [B("plus", t("sessionInner.office.addSlide"), () => void addSlide())] },
        { caption: t("sessionInner.office.table"), items: [B("table", t("sessionInner.office.insertTable"), () => void insertTable())] },
        {
          caption: t("sessionInner.office.illustrations"),
          items: [
            B("image", t("sessionInner.office.insertPicture"), () => void insertPictureFile()),
            B("camera", t("sessionInner.office.screenshot"), () => void captureScreenshot()),
            B("shapes", t("sessionInner.office.insertShape"), (e) => insertShapePicker(e)),
            B("star", t("sessionInner.office.icon"), (e) => insertIconPicker(e)),
            B("chart-column", t("sessionInner.office.chartShort"), (e) => openChartMenu(e)),
            B("workflow", t("sessionInner.office.flowchart"), () => insertSmartGraphic("flow")),
            B("git-branch", t("sessionInner.office.mindmap"), () => insertSmartGraphic("mindmap")),
            B("blocks", t("sessionInner.office.smartArt"), () => insertSmartGraphic("smartart")),
          ],
        },
        {
          caption: t("sessionInner.office.textGroup"),
          items: [
            B("type", t("sessionInner.office.textBox"), () => insertTextBox()),
            B("palette", t("sessionInner.office.wordArt"), () => insertWordArt()),
            B("sigma", t("sessionInner.office.symbol"), (e) => insertSymbolPicker(e)),
            B("square-function", t("sessionInner.office.equation"), () => insertFormula()),
          ],
        },
        {
          caption: t("sessionInner.office.blockGroup"),
          items: [
            B("panel-top", t("sessionInner.office.headerFooter"), () => insertHeaderFooter()),
            B("message-square-plus", t("sessionInner.office.addComment"), () => addComment()),
            B("link", t("sessionInner.office.hyperlink"), () => insertHyperlink(), { disabled: () => !hasActiveText() }),
          ],
        },
        { caption: t("sessionInner.office.template"), items: [B("layout-template", t("sessionInner.office.template"), (e) => openThemeGallery(e))] },
      ],
    },
    /* ── 设计 ─────────────────────────────────────────────────── */
    {
      id: "design",
      label: t("sessionInner.office.design"),
      groups: [
        {
          caption: t("sessionInner.office.designGroup"),
          items: [
            B("wand-sparkles", t("sessionInner.office.beautify"), (e) => openThemeGallery(e)),
            B("layout-template", t("sessionInner.office.template"), (e) => openThemeGallery(e)),
            {
              type: "column",
              items: [
                R(
                  S("palette", t("sessionInner.office.themeColor"), (e) => openThemeGallery(e)),
                  S("baseline", t("sessionInner.office.unifyFont"), (e) => openUnifyFontMenu(e)),
                  S("wand-sparkles", t("sessionInner.office.beautifyOne"), () => applyBeautify(false)),
                  S("sparkles", t("sessionInner.office.beautifyAll"), () => applyBeautify(true)),
                      ),
              ],
            },
            B("paint-bucket", t("sessionInner.office.background"), (e) => openBackgroundPicker(e)),
            B("layout-panel-left", t("sessionInner.office.master"), (e) => openMasterPicker(e)),
            B("layout-template", t("sessionInner.office.layout"), (e) => openLayoutPicker(e)),
            B("ratio", t("sessionInner.office.slideSize"), (e) => openSlideSize(e)),
          ],
        },
      ],
    },
    /* ── 切换 ─────────────────────────────────────────────────── */
    {
      id: "transition",
      label: t("sessionInner.office.tabTransition"),
      groups: [
        {
          caption: t("sessionInner.office.tabTransition"),
          items: [
            B("play", t("sessionInner.office.previewEffect"), () => previewTransition()),
            {
              type: "column",
              items: [{ type: "row", items: TRANSITION_EFFECTS.map((x) => trBtn(x.id, x.icon, x.key)) }],
            },
            {
              type: "column",
              items: [
                SEL(t("sessionInner.office.speed"), 72, () => curTr().speed, [
                  { label: t("sessionInner.office.speedSlow"), value: "slow" },
                  { label: t("sessionInner.office.speedMed"), value: "med" },
                  { label: t("sessionInner.office.speedFast"), value: "fast" },
                ], (v) => setTr({ speed: v as "slow" | "med" | "fast" })),
                SEL(t("sessionInner.office.sound"), 86, () => curTr().sound || "", [
                  { label: t("sessionInner.office.soundNone"), value: "" },
                  { label: t("sessionInner.office.soundClick"), value: "click" },
                  { label: t("sessionInner.office.soundChime"), value: "chime" },
                  { label: t("sessionInner.office.soundLaser"), value: "laser" },
                ], (v) => setTr({ sound: v })),
              ],
            },
            {
              type: "column",
              items: [
                R(
                  S("sliders-horizontal", t("sessionInner.office.effectOptions"), (e) => openTransitionOptions(e)),
                  S("mouse-pointer-click", t("sessionInner.office.advanceClick"), () => setTr({ advanceClick: !curTr().advanceClick }), { active: () => curTr().advanceClick }),
                ),
                SEL(t("sessionInner.office.advanceAfter"), 92, () => String(curTr().advanceAfterMs || 0), [
                  { label: t("sessionInner.office.advanceOff"), value: "0" },
                  { label: "3s", value: "3000" },
                  { label: "5s", value: "5000" },
                  { label: "10s", value: "10000" },
                ], (v) => setTr({ advanceAfterMs: Number(v) })),
              ],
            },
            B("check-check", t("sessionInner.office.applyToAll"), () => setTransition(curTr().effect === "none" ? "smooth" : curTr().effect, {}, true)),
          ],
        },
      ],
    },
    /* ── 动画 ─────────────────────────────────────────────────── */
    {
      id: "animation",
      label: t("sessionInner.office.tabAnimation"),
      groups: [
        {
          caption: t("sessionInner.office.tabAnimation"),
          items: [
            B("paintbrush", t("sessionInner.office.animationBrush"), () => animationBrush(), { active: () => !!animationPainter }),
            B("play", t("sessionInner.office.previewEffect"), () => previewAnimation()),
            {
              type: "column",
              items: [{ type: "row", items: ANIMATION_EFFECTS.map((x) => animBtn(x.id, x.icon, x.key)) }],
            },
            {
              type: "column",
              items: [
                SEL(t("sessionInner.office.animStart"), 90, () => curAnim().start, [
                  { label: t("sessionInner.office.animOnClick"), value: "click" },
                  { label: t("sessionInner.office.animWithPrev"), value: "withPrev" },
                  { label: t("sessionInner.office.animAfterPrev"), value: "afterPrev" },
                ], (v) => patchAnim({ start: v })),
                SEL(t("sessionInner.office.animDuration"), 82, () => String(curAnim().duration), [
                  { label: "0.3s", value: "300" },
                  { label: "0.5s", value: "500" },
                  { label: "1s", value: "1000" },
                  { label: "2s", value: "2000" },
                ], (v) => patchAnim({ duration: Number(v) })),
                SEL(t("sessionInner.office.animDelay"), 72, () => String(curAnim().delay), [
                  { label: "0s", value: "0" },
                  { label: "0.5s", value: "500" },
                  { label: "1s", value: "1000" },
                  { label: "2s", value: "2000" },
                ], (v) => patchAnim({ delay: Number(v) })),
              ],
            },
            {
              type: "column",
              items: [
                R(
                  S("list-tree", t("sessionInner.office.animationPane"), (e) => openAnimationPane(e)),
                  S("trash-2", t("sessionInner.office.deleteAnimation"), () => void runMeta((base) => applyAnimations(base, [activeIdx], [])), { disabled: () => !editable || !animationsOf(activeIdx).length }),
                ),
              ],
            },
          ],
        },
      ],
    },
    /* ── 放映 ─────────────────────────────────────────────────── */
    {
      id: "slideshow",
      label: t("sessionInner.office.tabSlideShow"),
      groups: [
        {
          caption: t("sessionInner.office.tabSlideShow"),
          items: [
            B("play", t("sessionInner.office.fromStart"), startShow, { disabled: () => total <= 0 }),
            B("play", t("sessionInner.office.playFromCurrent"), presentFromCurrent, { disabled: () => total <= 0 }),
            B("presentation", t("sessionInner.office.presenterView"), togglePresenterSetting, { active: () => showSettings.presenter, disabled: () => total <= 0 }),
            B("gallery-vertical", t("sessionInner.office.customShow"), () => void openCustomShow(), { disabled: () => total <= 0 }),
            B("settings", t("sessionInner.office.showSettings"), (e) => openShowSettings(e)),
            B("eye-off", t("sessionInner.office.hideSlide"), () => toggleHiddenSlide(), { active: () => !!slideMeta(activeIdx)?.hidden }),
            B("notebook-pen", t("sessionInner.office.speakerNotes"), () => openNotesPane(), { disabled: () => total <= 0 }),
            B("timer", t("sessionInner.office.rehearse"), () => startRehearsal(), { disabled: () => total <= 0 }),
            B("hourglass", t("sessionInner.office.countdown"), () => startCountdown()),
          ],
        },
      ],
    },
    /* ── 审阅 ─────────────────────────────────────────────────── */
    {
      id: "review",
      label: t("sessionInner.office.tabReview"),
      groups: [
        {
          caption: t("sessionInner.office.tabReview"),
          items: [
            B("spell-check", t("sessionInner.office.proofing"), (e) => proofRead(e)),
            B("check-check", t("sessionInner.office.spellCheck"), (e) => proofRead(e)),
            B("file-diff", t("sessionInner.office.compare"), () => compareDeck()),
            B("message-square-plus", t("sessionInner.office.addComment"), () => addComment()),
            B("message-square-x", t("sessionInner.office.deleteComment"), () => deleteComment(), { disabled: () => !editable || !hasSlideComments() }),
            B("chevron-up", t("sessionInner.office.prevComment"), () => jumpComment(-1), { disabled: () => !hasAnyComments() }),
            B("chevron-down", t("sessionInner.office.nextComment"), () => jumpComment(1), { disabled: () => !hasAnyComments() }),
            B("pen-line", t("sessionInner.office.ink"), () => openDrawMode(), { disabled: () => false, active: () => drawMode }),
            B("languages", t("sessionInner.office.translate"), () => translateSelection(), { disabled: () => !hasActiveText() }),
            B("languages", t("sessionInner.office.t2s"), () => convertChinese(true)),
            B("languages", t("sessionInner.office.s2t"), () => convertChinese(false)),
            B("lock", t("sessionInner.office.encrypt"), () => toggleDeckLock(), { active: () => deckLocked }),
            B("file-check", t("sessionInner.office.markFinal"), () => toggleFinal(), { active: () => deckInfo.final }),
          ],
        },
      ],
    },
    /* ── 视图 ─────────────────────────────────────────────────── */
    {
      id: "view",
      label: t("sessionInner.office.tabView"),
      groups: [
        {
          caption: t("sessionInner.office.viewGroup"),
          items: [
            B("layout-grid", t("sessionInner.office.normalView"), () => {
              if (gridOpen()) toggleGrid();
              if (notesView) toggleNotesView();
              ribbon.refresh();
            }, { active: normalView }),
            B("grid-3x3", t("sessionInner.office.slideSorter"), () => {
              if (!gridOpen()) toggleGrid();
              ribbon.refresh();
            }, { active: gridOpen }),
            B("notebook-pen", t("sessionInner.office.notesView"), () => toggleNotesView(), { active: () => notesView }),
            B("book-open", t("sessionInner.office.readingView"), () => toggleReadingView(), { disabled: () => false }),
            {
              type: "column",
              items: [
                R(
                  S("grid-3x3", t("sessionInner.office.gridlines"), () => toggleAid("grid"), { disabled: () => false, active: () => viewAids.grid }),
                  S("crosshair", t("sessionInner.office.guides"), () => toggleAid("guides"), { disabled: () => false, active: () => viewAids.guides }),
                  S("ruler", t("sessionInner.office.ruler"), () => toggleAid("ruler"), { disabled: () => false, active: () => viewAids.ruler }),
                ),
                R(
                  S("panel-right", t("sessionInner.office.taskPane"), () => toggleNotesPane(), { disabled: () => false, active: () => !!notesPane }),
                  S("zoom-in", t("sessionInner.office.zoom"), () => promptZoom(), { disabled: () => false }),
                  S("maximize", t("sessionInner.office.fitWindow"), () => { fitMode = true; zoomFactor = 1; fitStage(); }, { disabled: () => false }),
                ),
              ],
            },
          ],
        },
      ],
    },
    /* ── 工具 ─────────────────────────────────────────────────── */
    {
      id: "tools",
      label: t("sessionInner.office.tabTools"),
      groups: [
        {
          caption: t("sessionInner.office.tabTools"),
          items: [
            B("terminal", t("sessionInner.office.runMacro"), (e) => openMacroMenu(e), { disabled: () => false }),
            B("blocks", t("sessionInner.office.batchTools"), (e) => openMacroMenu(e), { disabled: () => false }),
            B("layers", t("sessionInner.office.sectionsShort"), (e) => openSections(e), { disabled: () => !editable && !(deckInfo.sections || []).length }),
          ],
        },
      ],
    },
  ];

  const ribbon = env.installRibbon(pages);
  /* Office / WPS status bar: Slide Show button right beside the zoom group. */
  statusShow = env.status.addAction("play", t("sessionInner.office.playFromCurrent"), togglePresent);

  const pagerPrev = env.pager.querySelector(`button[aria-label="${t("sessionInner.office.prevSlide")}"]`);
  const pagerNext = env.pager.querySelector(`button[aria-label="${t("sessionInner.office.nextSlide")}"]`);
  const onPrev = () => selectSlide(activeIdx - 1);
  const onNext = () => selectSlide(activeIdx + 1);
  pagerPrev?.addEventListener("click", onPrev);
  pagerNext?.addEventListener("click", onNext);
  onCleanup(() => pagerPrev?.removeEventListener("click", onPrev));
  onCleanup(() => pagerNext?.removeEventListener("click", onNext));

  env.quick.bind({
    undo,
    redo,
    save: () => {
      void save();
    },
    reveal: () => {
      if (env.filePath) void shellBridge()?.revealPath?.(env.filePath);
    },
  });
  env.setHistory(() => undoStack.length > 0, () => redoStack.length > 0);
  env.quick.setEditable(editable);
  env.quick.setDirty(false);

  /* Initial paint */
  env.pager.classList.remove("hidden");
  await loadDeckMeta(env.bytes);
  const initialHtml = await renderSlideHtml(env.bytes);
  const initialParas: SlideParagraph[][] = env.ext === "pptx" ? await readSlideParagraphs(env.bytes) : [];
  while (initialParas.length < initialHtml.length) initialParas.push([]);
  const initialShapes = await readAllShapes(env.bytes, initialHtml.length);
  buildDeck(initialHtml, initialParas, initialShapes, 0);
  ribbon.refresh();
  requestAnimationFrame(() => fitStage());

  return {
    destroy: () => {
      if (presentLayer) exitPresent();
      clearHighlights();
      cleanups.forEach((fn) => fn());
    },
  };
}