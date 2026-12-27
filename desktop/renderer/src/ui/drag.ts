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
 * One shared drag-and-drop system for the whole renderer.
 *
 * Every draggable surface (tabs, dock rows, model/hook rows, pool cycle
 * rows, Assist tiles, library nodes, file-tree entries, plugin cards) uses
 * the same visual grammar defined here and in `styles/255-drag-system.css`:
 *
 *   - `.ea-drag-source`  — the in-place item while it is in flight
 *   - `.ea-drag-ghost`   — one floating lifted card that follows the pointer
 *                          (a live clone of the dragged item, fixed-positioned
 *                          with transform-only movement)
 *   - `.ea-drop-marker`  — the exact insertion slot (capsule line) for
 *                          sortable lists and tab strips
 *   - `.ea-drop-target`  — the shared plate for drop zones (folders, cells,
 *                          page dots, archive zones)
 *   - `body.ea-dragging` — global drag cursor + selection lock
 *
 * Pointer drags (tabs) and HTML5 drags (rows / tiles / edges) share the same
 * ghost, marker and settle animation. Settling flies the ghost to the target
 * rect and fades it while the target is revealed underneath; reflowed
 * siblings run a WAAPI FLIP using the project's emphasized easing. All motion
 * honours `prefers-reduced-motion` and the renderer's `motion-off` level.
 */

export interface DragVisualOptions {
  /** Short tag written to `data-drag-kind` on the ghost (tab / row / tile / …). */
  kind?: string;
  /** Optional border-radius override for the cloned card. */
  radius?: string;
}

export interface DropIndicatorRect {
  left: number;
  top: number;
  width: number;
  height: number;
  orientation?: "horizontal" | "vertical";
}

export interface ListReorderOptions {
  /** Direct child selector for the sortable rows. */
  itemSelector: string;
  /** Grip selector when only a handle starts a drag (recommended). */
  handleSelector?: string;
  /** Visual tag for the ghost (defaults to "row"). */
  dragKind?: string;
  /**
   * `dom` (default): the helper moves the row in the DOM and runs the FLIP
   * reflow before calling `onReorder`.
   * `external`: the owner re-renders asynchronously (dock rows rebuilt from
   * state); the helper only computes the final index and calls `onReorder`.
   */
  mode?: "dom" | "external";
  /** Side-effect hook fired after the reorder (renumbering, persistence, …). */
  onReorder?: (from: number, to: number) => void;
}

interface DragVisualState {
  mode: "pointer" | "html5";
  source: HTMLElement;
  sourceRect: DOMRect;
  wrapper: HTMLElement;
  inner: HTMLElement;
  offsetX: number;
  offsetY: number;
  padX: number;
  padY: number;
  x: number;
  y: number;
  docOverHandler: ((e: DragEvent) => void) | null;
}

interface ReflowEntry {
  el: HTMLElement;
  rect: DOMRect;
}

interface ActiveList {
  container: HTMLElement;
  options: ListReorderOptions;
  source: HTMLElement;
  from: number;
  slot: number;
}

let state: DragVisualState | null = null;
let markerEl: HTMLElement | null = null;
let activeList: ActiveList | null = null;
let globalCleanupBound = false;
const settling = new Set<HTMLElement>();
const boundContainers = new WeakSet<HTMLElement>();

/** True when motion is collapsed by the OS preference or the runtime level. */
function reducedMotion(): boolean {
  if (typeof document !== "undefined" && document.documentElement.classList.contains("motion-off")) return true;
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function settleDuration(ms: number): number {
  return reducedMotion() ? 1 : ms;
}

function settleEasing(): string {
  return reducedMotion() ? "linear" : "cubic-bezier(0.16, 1, 0.3, 1)";
}

/** Keep a cloned row's live form values readable in the floating card. */
function copyFormValues(source: HTMLElement, clone: HTMLElement): void {
  const srcInputs = source.querySelectorAll<HTMLInputElement>("input");
  clone.querySelectorAll<HTMLInputElement>("input").forEach((inp, idx) => {
    const orig = srcInputs[idx];
    if (!orig) return;
    if (orig.type === "checkbox" || orig.type === "radio") {
      inp.checked = orig.checked;
      if (orig.checked) inp.setAttribute("checked", "");
      else inp.removeAttribute("checked");
    } else {
      inp.value = orig.value;
      inp.setAttribute("value", orig.value);
    }
    inp.disabled = true;
    inp.tabIndex = -1;
  });
  const srcAreas = source.querySelectorAll<HTMLTextAreaElement>("textarea");
  clone.querySelectorAll<HTMLTextAreaElement>("textarea").forEach((area, idx) => {
    const orig = srcAreas[idx];
    if (orig) area.textContent = orig.value;
    area.readOnly = true;
    area.tabIndex = -1;
  });
  const srcSelects = source.querySelectorAll<HTMLSelectElement>("select");
  clone.querySelectorAll<HTMLSelectElement>("select").forEach((sel, idx) => {
    const orig = srcSelects[idx];
    if (orig) sel.selectedIndex = orig.selectedIndex;
    sel.disabled = true;
    sel.tabIndex = -1;
  });
  clone.querySelectorAll<HTMLElement>("button, a, [tabindex]").forEach((el) => {
    el.tabIndex = -1;
  });
}

/**
 * Wrap the cloned item in display:contents mirrors of its ancestor class
 * chain. Container-scoped rules (`.header-tabs .tab`, `.assist-board
 * .assist-tile`, plugin card styles, inherited custom properties) then match
 * the ghost exactly as they matched the source, without any layout box from
 * the mirrored ancestors.
 */
function wrapWithAncestorContext(source: HTMLElement, inner: HTMLElement): HTMLElement {
  const chain: HTMLElement[] = [];
  let parent = source.parentElement;
  while (parent && parent !== document.body) {
    chain.unshift(parent);
    parent = parent.parentElement;
  }
  let outer: HTMLElement | null = null;
  let host: HTMLElement | null = null;
  for (const ancestor of chain) {
    const mirror = document.createElement("div");
    mirror.className = "ea-drag-ghost__context";
    if (ancestor.classList.length) mirror.classList.add(...Array.from(ancestor.classList));
    if (host) host.appendChild(mirror);
    else outer = mirror;
    host = mirror;
  }
  (host ?? inner.parentElement)?.appendChild(inner);
  return outer ?? inner;
}

function buildGhost(source: HTMLElement, opts: DragVisualOptions): {
  wrapper: HTMLElement;
  inner: HTMLElement;
  width: number;
  height: number;
  padX: number;
  padY: number;
} {
  const rect = source.getBoundingClientRect();
  const kind = opts.kind || "item";
  // Rows have controls flush with their bounds (the source row itself has no
  // frame); the floating card needs breathing room so nothing touches or gets
  // clipped by the rounded edge. The extra padding grows the card without
  // shrinking the cloned row's content.
  const padX = kind === "row" ? 10 : 0;
  const padY = kind === "row" ? 4 : 0;
  // Clamp the floating card to the viewport width so wide settings rows never
  // hang off screen; height always matches the source row / tile.
  const width = Math.max(1, Math.min(rect.width, Math.max(24, window.innerWidth - 16 - padX * 2)));
  const height = Math.max(1, rect.height);
  const wrapper = document.createElement("div");
  wrapper.className = "ea-drag-ghost";
  wrapper.setAttribute("data-drag-kind", kind);
  wrapper.style.width = `${width + padX * 2}px`;
  wrapper.style.height = `${height + padY * 2}px`;

  const inner = source.cloneNode(true) as HTMLElement;
  inner.classList.remove(
    "dragging",
    "ea-drag-source",
    "drop-target",
    "drop-after",
    "ea-drop-target",
    "drag-over",
    "drag-root",
    "assist-tile--dragging",
    "assist-drop-hover",
    "assist-page-dot--hover",
    "lib-drop-hover",
  );
  inner.classList.add("ea-drag-ghost__item");
  inner.removeAttribute("id");
  inner.removeAttribute("draggable");
  inner.removeAttribute("data-tooltip");
  inner.removeAttribute("aria-describedby");
  inner.querySelectorAll("[id]").forEach((node) => node.removeAttribute("id"));
  // State-only affordances that rely on the source container's scoped CSS
  // (e.g. the tab unsaved pencil icon is hidden by `.header-tabs .tab .tab-dirty-icon`;
  // outside that container it would otherwise leak as a stray icon).
  inner.querySelectorAll(".tab-dirty-icon").forEach((node) => node.remove());
  copyFormValues(source, inner);
  inner.style.width = `${width + padX * 2}px`;
  inner.style.height = `${height + padY * 2}px`;
  if (padX || padY) inner.style.setProperty("padding", `${padY}px ${padX}px`, "important");
  inner.style.margin = "0";
  inner.style.boxSizing = "border-box";
  inner.style.flex = "none";
  inner.style.position = "relative";
  inner.style.gridArea = "auto";
  inner.style.transform = "none";
  const radius = opts.radius || window.getComputedStyle(source).borderRadius;
  if (radius) inner.style.borderRadius = radius;

  const root = wrapWithAncestorContext(source, inner);
  if (root !== inner) wrapper.appendChild(root);
  else wrapper.appendChild(inner);
  return { wrapper, inner, width, height, padX, padY };
}

function setWrapperPosition(wrapper: HTMLElement, x: number, y: number): void {
  wrapper.style.transform = `translate3d(${x}px, ${y}px, 0)`;
}

/** Replace the browser's native drag snapshot with our own lifted card. */
function suppressNativeDragImage(dt: DataTransfer | null): void {
  if (!dt || typeof dt.setDragImage !== "function") return;
  try {
    const blank = document.createElement("div");
    blank.style.cssText = "position:fixed;left:-1000px;top:-1000px;width:1px;height:1px;opacity:0;pointer-events:none;";
    document.body.appendChild(blank);
    dt.setDragImage(blank, 0, 0);
    window.setTimeout(() => blank.remove(), 0);
  } catch {
    /* setDragImage is best-effort (missing in some synthetic event envs). */
  }
}

/**
 * Begin a pointer-driven drag visual (tab reorder, custom pointer sorting).
 * The source stays in place dimmed while a live clone follows the pointer.
 */
export function beginPointerDragVisual(
  source: HTMLElement,
  clientX: number,
  clientY: number,
  opts: DragVisualOptions = {},
): void {
  if (state) cancelDragVisual();
  const rect = source.getBoundingClientRect();
  const { wrapper, inner, width, height, padX, padY } = buildGhost(source, opts);
  const offsetX = Math.min(Math.max(clientX - rect.left, 0), width) + padX;
  const offsetY = Math.min(Math.max(clientY - rect.top, 0), height) + padY;
  const x = clientX - offsetX;
  const y = clientY - offsetY;
  setWrapperPosition(wrapper, x, y);
  document.body.appendChild(wrapper);
  source.classList.add("ea-drag-source");
  document.body.classList.add("ea-dragging");
  state = {
    mode: "pointer",
    source,
    sourceRect: rect,
    wrapper,
    inner,
    offsetX,
    offsetY,
    padX,
    padY,
    x,
    y,
    docOverHandler: null,
  };
}

/**
 * Begin an HTML5 drag visual. Call from a `dragstart` handler after setting
 * dataTransfer payload; the helper suppresses the native snapshot, appends
 * the shared ghost, and tracks the pointer through document-level dragover.
 */
export function beginHtml5DragVisual(event: DragEvent, source: HTMLElement, opts: DragVisualOptions = {}): void {
  if (state) cancelDragVisual();
  bindGlobalDragCleanup();
  const rect = source.getBoundingClientRect();
  const { wrapper, inner, width, height, padX, padY } = buildGhost(source, opts);
  const offsetX = Math.min(Math.max(event.clientX - rect.left, 0), width) + padX;
  const offsetY = Math.min(Math.max(event.clientY - rect.top, 0), height) + padY;
  const x = event.clientX - offsetX;
  const y = event.clientY - offsetY;
  setWrapperPosition(wrapper, x, y);
  document.body.appendChild(wrapper);
  source.classList.add("ea-drag-source");
  document.body.classList.add("ea-dragging");
  suppressNativeDragImage(event.dataTransfer ?? null);

  const docOver = (e: DragEvent): void => {
    if (!state || state.mode !== "html5") return;
    moveDragVisual(e.clientX, e.clientY);
  };
  document.addEventListener("dragover", docOver, true);
  state = {
    mode: "html5",
    source,
    sourceRect: rect,
    wrapper,
    inner,
    offsetX,
    offsetY,
    padX,
    padY,
    x,
    y,
    docOverHandler: docOver,
  };
}

/** Move the floating ghost with the pointer (transform only, per frame). */
export function moveDragVisual(clientX: number, clientY: number): void {
  if (!state) return;
  state.x = clientX - state.offsetX;
  state.y = clientY - state.offsetY;
  setWrapperPosition(state.wrapper, state.x, state.y);
}

/** Show, move or clear the shared insertion-slot marker. */
export function setDropIndicator(rect: DropIndicatorRect | null): void {
  if (!rect) {
    if (markerEl) {
      markerEl.remove();
      markerEl = null;
    }
    return;
  }
  if (!markerEl) {
    markerEl = document.createElement("div");
    markerEl.className = "ea-drop-marker";
    document.body.appendChild(markerEl);
  }
  markerEl.setAttribute("data-orient", rect.orientation || "horizontal");
  markerEl.style.left = `${rect.left}px`;
  markerEl.style.top = `${rect.top}px`;
  markerEl.style.width = `${rect.width}px`;
  markerEl.style.height = `${rect.height}px`;
}

function removeSourceDim(source: HTMLElement | null): void {
  if (source) source.classList.remove("ea-drag-source");
}

/**
 * Finish the active drag visual. When `settleRect` is supplied the ghost flies
 * onto that rect and fades there while the real item is revealed; otherwise it
 * fades out in place (cancel / dropped outside any valid target).
 */
export function finishDragVisual(settleRect: DOMRect | null = null): void {
  const s = state;
  if (!s) return;
  state = null;
  document.body.classList.remove("ea-dragging");
  if (s.docOverHandler) document.removeEventListener("dragover", s.docOverHandler, true);
  setDropIndicator(null);

  const { wrapper, inner, source } = s;
  settling.add(wrapper);
  const dur = settleDuration(settleRect ? 210 : 140);
  const ease = settleEasing();
  const currentX = s.x;
  const currentY = s.y;

  let anim: Animation;
  try {
    if (settleRect) {
      const tx = settleRect.left - s.padX;
      const ty = settleRect.top - s.padY;
      anim = wrapper.animate(
        [
          { transform: `translate3d(${currentX}px, ${currentY}px, 0)`, opacity: 1 },
          { transform: `translate3d(${tx}px, ${ty}px, 0)`, opacity: 1, offset: 0.8 },
          { transform: `translate3d(${tx}px, ${ty}px, 0)`, opacity: 0 },
        ],
        { duration: dur, easing: ease },
      );
    } else {
      anim = wrapper.animate(
        [
          { transform: `translate3d(${currentX}px, ${currentY}px, 0)`, opacity: 1 },
          { transform: `translate3d(${currentX}px, ${currentY}px, 0)`, opacity: 0 },
        ],
        { duration: dur, easing: ease },
      );
    }
  } catch {
    settling.delete(wrapper);
    wrapper.remove();
    removeSourceDim(source);
    return;
  }
  let finished = false;
  let fallback = 0;
  const done = (): void => {
    if (finished) return;
    finished = true;
    if (fallback) window.clearTimeout(fallback);
    settling.delete(wrapper);
    wrapper.remove();
    removeSourceDim(source);
  };
  // WAAPI's finished promise can stall when the window is occluded or the
  // compositor is throttled; the timeout guarantees the ghost never leaks.
  fallback = window.setTimeout(done, dur + 60);
  anim.finished.then(done, done);
}

/** Cancel the active drag visual: the ghost flies back to its origin. */
export function cancelDragVisual(): void {
  const s = state;
  if (!s) return;
  finishDragVisual(s.sourceRect);
}

/** True while a shared ghost/marker drag is active (useful for tests). */
export function isDragVisualActive(): boolean {
  return state !== null;
}

/** Capture element rects before a DOM reorder for a FLIP transition. */
export function captureReflow(elements: Iterable<HTMLElement>): Map<HTMLElement, DOMRect> {
  const rects = new Map<HTMLElement, DOMRect>();
  for (const el of elements) rects.set(el, el.getBoundingClientRect());
  return rects;
}

/** Play the FLIP animation for explicit `{ el, rect }` entries. */
export function playReflowEntries(entries: Iterable<ReflowEntry>): void {
  if (reducedMotion()) return;
  for (const entry of entries) {
    const el = entry.el;
    if (!el.isConnected) continue;
    const now = el.getBoundingClientRect();
    const dx = entry.rect.left - now.left;
    const dy = entry.rect.top - now.top;
    if (Math.abs(dx) < 0.5 && Math.abs(dy) < 0.5) continue;
    try {
      el.animate(
        [
          { transform: `translate3d(${dx}px, ${dy}px, 0)` },
          { transform: "translate3d(0, 0, 0)" },
        ],
        { duration: 220, easing: "cubic-bezier(0.16, 1, 0.3, 1)" },
      );
    } catch {
      /* WAAPI unavailable: the final layout is already in place. */
    }
  }
}

/** Play the FLIP animation for elements captured with `captureReflow`. */
export function playReflow(oldRects: Map<HTMLElement, DOMRect>): void {
  const entries: ReflowEntry[] = [];
  oldRects.forEach((rect, el) => {
    if (el.isConnected) entries.push({ el, rect });
  });
  playReflowEntries(entries);
}

function scrollParentOf(el: HTMLElement): HTMLElement | null {
  let parent = el.parentElement;
  while (parent) {
    const style = window.getComputedStyle(parent);
    if (/(auto|scroll)/.test(`${style.overflowY} ${style.overflow}`) && parent.scrollHeight > parent.clientHeight + 1) {
      return parent;
    }
    parent = parent.parentElement;
  }
  return null;
}

function bindGlobalDragCleanup(): void {
  if (globalCleanupBound) return;
  globalCleanupBound = true;
  window.addEventListener(
    "dragend",
    () => {
      if (activeList) {
        activeList = null;
        setDropIndicator(null);
      }
      if (state && state.mode === "html5") cancelDragVisual();
    },
    true,
  );
}

/**
 * Bind one sortable vertical list to the shared drag system.
 *
 * Handles dragstart on the handle (or the whole row when no handleSelector is
 * given), midpoint insert-slot calculation, the shared insertion marker,
 * optional auto-scroll, DOM reorder + FLIP (`mode: "dom"`) or external
 * re-render handoff (`mode: "external"`), and full visual cleanup on dragend.
 * Containers are bound once; rows can be added or removed freely afterwards.
 */
export function runListReorder(container: HTMLElement, options: ListReorderOptions): void {
  bindGlobalDragCleanup();
  if (boundContainers.has(container)) return;
  boundContainers.add(container);

  const items = (): HTMLElement[] =>
    Array.from(container.querySelectorAll<HTMLElement>(options.itemSelector));

  /**
   * Direction-aware midpoint: dragging upward into a row means "insert above
   * it", dragging downward into a row means "insert below it". The threshold
   * shifts to the far edge of the row in the drag direction so hovering the
   * middle of a row always resolves to the side the user is coming from,
   * instead of needing to hit the exact upper/lower half.
   */
  const slotForPointer = (rows: HTMLElement[], source: HTMLElement, clientY: number): number => {
    const sourceRect = source.getBoundingClientRect();
    const draggingUp = clientY < sourceRect.top + sourceRect.height / 2;
    const threshold = draggingUp ? 0.72 : 0.28;
    let slot = 0;
    for (const row of rows) {
      if (row === source) continue;
      const rect = row.getBoundingClientRect();
      if (clientY > rect.top + rect.height * threshold) slot += 1;
    }
    return slot;
  };

  /** Generous vertical hit zone so dropping above the first / below the last
   *  row still works even when the pointer leaves the list box. */
  const inExpandedZone = (clientX: number, clientY: number): boolean => {
    const r = container.getBoundingClientRect();
    return clientX >= r.left - 12 && clientX <= r.right + 12
      && clientY >= r.top - 32 && clientY <= r.bottom + 32;
  };

  const updateIndicator = (clientY: number): void => {
    if (!activeList || activeList.container !== container) return;
    const rows = items();
    const sourceIdx = rows.indexOf(activeList.source);
    if (sourceIdx < 0) return;
    const others = rows.filter((row) => row !== activeList!.source);
    const slot = slotForPointer(rows, activeList.source, clientY);
    activeList.slot = slot;
    if (others.length === 0 || slot === sourceIdx) {
      setDropIndicator(null);
      return;
    }
    const first = others[0].getBoundingClientRect();
    const last = others[others.length - 1].getBoundingClientRect();
    let gapY: number;
    if (slot <= 0) gapY = first.top - 4;
    else if (slot >= others.length) gapY = last.bottom + 4;
    else {
      const prev = others[slot - 1].getBoundingClientRect();
      const next = others[slot].getBoundingClientRect();
      gapY = (prev.bottom + next.top) / 2;
    }
    const cr = container.getBoundingClientRect();
    const left = Math.max(cr.left + 6, Math.min(first.left, last.left) + 2);
    const right = Math.min(cr.right - 6, Math.max(first.right, last.right) - 2);
    setDropIndicator({
      left,
      top: gapY - 1,
      width: Math.max(24, right - left),
      height: 2,
      orientation: "horizontal",
    });
  };

  const performDrop = (e: DragEvent): void => {
    if (!activeList || activeList.container !== container) return;
    e.preventDefault();
    const active = activeList;
    activeList = null;
    setDropIndicator(null);
    const rows = items();
    const sourceIdx = rows.indexOf(active.source);
    const others = rows.filter((row) => row !== active.source);
    const slot = Math.max(0, Math.min(active.slot, others.length));
    if (sourceIdx < 0) {
      finishDragVisual(null);
      return;
    }
    if (slot === sourceIdx) {
      finishDragVisual(active.source.getBoundingClientRect());
      return;
    }
    const oldRects = captureReflow(rows);
    const mode = active.options.mode ?? "dom";
    let settleRect: DOMRect | null = null;
    if (mode === "dom") {
      const ref = others[slot] ?? null;
      container.insertBefore(active.source, ref);
      oldRects.delete(active.source);
      playReflow(oldRects);
      active.options.onReorder?.(active.from, slot);
      settleRect = active.source.getBoundingClientRect();
    } else {
      active.options.onReorder?.(active.from, slot);
      const ref = rows[slot] ?? rows[rows.length - 1] ?? null;
      settleRect = ref ? ref.getBoundingClientRect() : null;
    }
    finishDragVisual(settleRect);
  };

  container.addEventListener("dragstart", (e) => {
    const target = e.target as Element | null;
    if (!target) return;
    let item: HTMLElement | null = null;
    if (options.handleSelector) {
      const handle = target.closest<HTMLElement>(options.handleSelector);
      if (!handle || !container.contains(handle)) return;
      item = handle.closest<HTMLElement>(options.itemSelector);
    } else {
      if (target.closest("input, textarea, select, button, a, [contenteditable='true']")) return;
      item = target.closest<HTMLElement>(options.itemSelector);
    }
    if (!item || !container.contains(item)) return;
    const rows = items();
    const from = rows.indexOf(item);
    if (from < 0) return;
    if (state) cancelDragVisual();
    activeList = { container, options, source: item, from, slot: from };
    const dt = (e as DragEvent).dataTransfer;
    if (dt) {
      dt.effectAllowed = "move";
      try {
        dt.setData("text/plain", String(from));
      } catch {
        /* some embedded webviews reject custom writes; reorder does not need it */
      }
    }
    const rect = item.getBoundingClientRect();
    beginHtml5DragVisual(e as DragEvent, item, {
      kind: options.dragKind || "row",
      radius: rect.height <= 34 ? "var(--radius-sm)" : "var(--radius-md)",
    });
  });

  container.addEventListener("dragover", (e) => {
    if (!activeList || activeList.container !== container) return;
    e.preventDefault();
    const dt = (e as DragEvent).dataTransfer;
    if (dt) dt.dropEffect = "move";

    // Edge auto-scroll for long lists inside a dialog / panel.
    const scroller = scrollParentOf(container);
    if (scroller) {
      const sr = scroller.getBoundingClientRect();
      if (e.clientY < sr.top + 28) scroller.scrollTop -= Math.min(18, (sr.top + 28 - e.clientY) * 0.5);
      else if (e.clientY > sr.bottom - 28) scroller.scrollTop += Math.min(18, (e.clientY - (sr.bottom - 28)) * 0.5);
    }

    updateIndicator(e.clientY);
  });

  // Pointer in the expanded band above/below the list (e.g. above the first
  // row, over the header/card padding) still targets the list's first/last slot.
  document.addEventListener("dragover", (e) => {
    if (!activeList || activeList.container !== container) return;
    const target = e.target as Node | null;
    if (target && container.contains(target)) return;
    if (!inExpandedZone(e.clientX, e.clientY)) return;
    e.preventDefault();
    const dt = (e as DragEvent).dataTransfer;
    if (dt) dt.dropEffect = "move";
    updateIndicator(e.clientY);
  }, true);

  container.addEventListener("dragleave", (e) => {
    if (!activeList || activeList.container !== container) return;
    if (inExpandedZone(e.clientX, e.clientY)) return;
    activeList.slot = activeList.from;
    setDropIndicator(null);
  });

  container.addEventListener("drop", performDrop);

  document.addEventListener("drop", (e) => {
    if (!activeList || activeList.container !== container) return;
    const target = e.target as Node | null;
    if (target && container.contains(target)) return;
    if (!inExpandedZone(e.clientX, e.clientY)) return;
    performDrop(e);
  });
}