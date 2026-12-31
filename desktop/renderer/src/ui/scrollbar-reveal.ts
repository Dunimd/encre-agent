/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
 * The Encre Agent project belongs to the Dunimd Team.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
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
 * Zero-layout-cost overlay scrollbars (app-wide, one listener).
 *
 * Native scrollbars are removed from layout entirely (width/height 0 in the
 * global Scrollbar block), so they never squeeze controls, switches or list
 * columns and never reserve a gutter.  A single rAF-throttled pointer listener
 * walks up from the event target and picks the nearest scrollable ancestor
 * whose right (vertical) or bottom (horizontal) edge the pointer is within
 * REVEAL_DISTANCE of.  For that scroller we paint one fixed-position thumb
 * appended to <body>; it floats ABOVE the container's own content, has
 * opacity 0 / pointer-events none while hidden, and only becomes visible
 * (and draggable / wheel-scrollable) while hovered near its edge.
 *
 * Containers that intentionally opt out of scrollbars (`scrollbar-width:
 * none` — e.g. the chat view with its own ChatScrollIndicator, the summary
 * popover, the header tab strip and the time-picker columns) are left alone,
 * as are elements marked `data-native-scrollbar` that paint their own slim
 * native scrollbar (e.g. the review change list).
 */

/** Pointer distance from the scrollbar edge that reveals the bar. */
const REVEAL_DISTANCE = 28;

/** A little tolerance past the outer edge so the bar doesn't blink off
 *  the moment the cursor crosses the container boundary. */
const EDGE_TOLERANCE = 6;

/** Ancestor walk depth cap — scroll containers are never deeper than this. */
const MAX_ANCESTORS = 12;

/** Visible thickness of the floating thumb. */
const THICKNESS = 4;

/** Inset from the container edge so the thumb sits inside rounded corners. */
const EDGE_INSET = 2;

/** Padding at each end of the thumb track (keeps thumbs clear of rounded corners). */
const TRACK_PAD = 6;

/** Smallest thumb length so short tracks remain grabbable. */
const MIN_THUMB = 24;

type Axis = "v" | "h";

interface BarState {
  axis: Axis;
  thumb: HTMLDivElement | null;
  host: HTMLElement | null;
  visible: boolean;
  dragging: boolean;
  pointerId: number;
  dragStartPos: number;
  dragStartScroll: number;
  trackStart: number;
  trackSize: number;
  thumbSize: number;
  maxScroll: number;
}

const bars: Record<Axis, BarState> = {
  v: {
    axis: "v",
    thumb: null,
    host: null,
    visible: false,
    dragging: false,
    pointerId: -1,
    dragStartPos: 0,
    dragStartScroll: 0,
    trackStart: 0,
    trackSize: 0,
    thumbSize: 0,
    maxScroll: 0,
  },
  h: {
    axis: "h",
    thumb: null,
    host: null,
    visible: false,
    dragging: false,
    pointerId: -1,
    dragStartPos: 0,
    dragStartScroll: 0,
    trackStart: 0,
    trackSize: 0,
    thumbSize: 0,
    maxScroll: 0,
  },
};

let resizeObserver: ResizeObserver | null = null;
let frame = 0;
let lastX = -1;
let lastY = -1;
let lastTarget: Element | null = null;

function canReveal(style: CSSStyleDeclaration, overflowProp: "overflowY" | "overflowX"): boolean {
  if (style.getPropertyValue("scrollbar-width") === "none") return false;
  const overflow = style.getPropertyValue(overflowProp === "overflowY" ? "overflow-y" : "overflow-x");
  return overflow === "auto" || overflow === "scroll" || overflow === "overlay";
}

function isVerticallyScrollable(el: HTMLElement): boolean {
  if (el.scrollHeight <= el.clientHeight + 1) return false;
  return canReveal(getComputedStyle(el), "overflowY");
}

function isHorizontallyScrollable(el: HTMLElement): boolean {
  if (el.scrollWidth <= el.clientWidth + 1) return false;
  return canReveal(getComputedStyle(el), "overflowX");
}

function setHost(bar: BarState, host: HTMLElement | null): void {
  if (bar.host === host) return;
  if (bar.host && resizeObserver) {
    try { resizeObserver.unobserve(bar.host); } catch {}
  }
  bar.host = host;
  if (host && resizeObserver) {
    try { resizeObserver.observe(host); } catch {}
  }
}

/** Compute geometry and paint the thumb. Returns false when nothing should be shown. */
function layoutBar(bar: BarState): boolean {
  const host = bar.host;
  const thumb = bar.thumb;
  if (!host || !thumb) return false;
  if (!host.isConnected) return false;

  const rect = host.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return false;

  const vw = window.innerWidth;
  const vh = window.innerHeight;

  if (bar.axis === "v") {
    const maxScroll = host.scrollHeight - host.clientHeight;
    if (maxScroll <= 1) return false;
    const trackTop = Math.max(rect.top, 0) + TRACK_PAD;
    const trackBottom = Math.min(rect.bottom, vh) - TRACK_PAD;
    const trackSize = trackBottom - trackTop;
    if (trackSize <= 8) return false;

    const thumbSize = Math.min(
      trackSize,
      Math.max(MIN_THUMB, (trackSize * host.clientHeight) / Math.max(1, host.scrollHeight))
    );
    const ratio = Math.min(1, Math.max(0, host.scrollTop / maxScroll));
    const x = Math.min(
      Math.max(rect.right - THICKNESS - EDGE_INSET, 0),
      Math.max(0, vw - THICKNESS)
    );
    const y = trackTop + ratio * (trackSize - thumbSize);

    bar.trackStart = trackTop;
    bar.trackSize = trackSize;
    bar.thumbSize = thumbSize;
    bar.maxScroll = maxScroll;
    thumb.style.width = `${THICKNESS}px`;
    thumb.style.height = `${thumbSize}px`;
    thumb.style.transform = `translate3d(${x}px, ${y}px, 0)`;
    return true;
  }

  const maxScroll = host.scrollWidth - host.clientWidth;
  if (maxScroll <= 1) return false;
  const trackLeft = Math.max(rect.left, 0) + TRACK_PAD;
  const trackRight = Math.min(rect.right, vw) - TRACK_PAD;
  const trackSize = trackRight - trackLeft;
  if (trackSize <= 8) return false;

  const thumbSize = Math.min(
    trackSize,
    Math.max(MIN_THUMB, (trackSize * host.clientWidth) / Math.max(1, host.scrollWidth))
  );
  const ratio = Math.min(1, Math.max(0, host.scrollLeft / maxScroll));
  const y = Math.min(
    Math.max(rect.bottom - THICKNESS - EDGE_INSET, 0),
    Math.max(0, vh - THICKNESS)
  );
  const x = trackLeft + ratio * (trackSize - thumbSize);

  bar.trackStart = trackLeft;
  bar.trackSize = trackSize;
  bar.thumbSize = thumbSize;
  bar.maxScroll = maxScroll;
  thumb.style.width = `${thumbSize}px`;
  thumb.style.height = `${THICKNESS}px`;
  thumb.style.transform = `translate3d(${x}px, ${y}px, 0)`;
  return true;
}

function refreshBar(bar: BarState): boolean {
  if (!bar.host) {
    hideBar(bar);
    return false;
  }
  if (!layoutBar(bar)) {
    hideBar(bar);
    return false;
  }
  if (!bar.visible) {
    bar.visible = true;
    bar.thumb?.classList.add("visible");
  }
  return true;
}

function hideBar(bar: BarState, force = false): void {
  if (bar.dragging && !force) return;
  if (!bar.host && !bar.visible && !bar.dragging) return;
  if (bar.dragging) {
    bar.dragging = false;
    bar.thumb?.classList.remove("dragging");
    if (bar.thumb && bar.pointerId >= 0) {
      try {
        if (bar.thumb.hasPointerCapture(bar.pointerId)) {
          bar.thumb.releasePointerCapture(bar.pointerId);
        }
      } catch {}
    }
    bar.pointerId = -1;
  }
  bar.visible = false;
  bar.thumb?.classList.remove("visible");
  setHost(bar, null);
}

function showBar(bar: BarState, host: HTMLElement): void {
  setHost(bar, host);
  refreshBar(bar);
}

function findUnderPointer(
  start: Element | null,
  x: number,
  y: number
): { v: HTMLElement | null; h: HTMLElement | null } {
  let vertical: HTMLElement | null = null;
  let horizontal: HTMLElement | null = null;
  let el: Element | null = start;
  let depth = 0;

  while (el && depth < MAX_ANCESTORS) {
    if (el instanceof HTMLElement && el !== document.documentElement && el !== document.body && !el.hasAttribute("data-native-scrollbar")) {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        const insideY = y >= rect.top && y <= rect.bottom;
        const insideX = x >= rect.left && x <= rect.right;

        const nearRight =
          insideY &&
          x >= rect.right - REVEAL_DISTANCE &&
          x <= rect.right + EDGE_TOLERANCE;
        const nearBottom =
          insideX &&
          y >= rect.bottom - REVEAL_DISTANCE &&
          y <= rect.bottom + EDGE_TOLERANCE;

        if (!vertical && nearRight && isVerticallyScrollable(el)) {
          vertical = el;
        }
        if (!horizontal && nearBottom && isHorizontallyScrollable(el)) {
          horizontal = el;
        }
        if (vertical && horizontal) break;
      }
    }
    el = el.parentElement;
    depth++;
  }

  return { v: vertical, h: horizontal };
}

function update(x: number, y: number, start: Element | null): void {
  if (bars.v.dragging || bars.h.dragging) {
    if (bars.v.host) refreshBar(bars.v);
    if (bars.h.host) refreshBar(bars.h);
    return;
  }

  // While the pointer sits over a floating thumb, keep that axis anchored to
  // its host instead of walking the DOM (the thumb lives on <body>, not inside
  // the scroll container, so the ancestor walk would otherwise hide the bar).
  const thumbTarget = start?.closest(".encre-overlay-scrollbar-thumb");
  if (thumbTarget instanceof HTMLElement) {
    const axis: Axis = thumbTarget.classList.contains("encre-overlay-scrollbar-thumb--h") ? "h" : "v";
    const bar = bars[axis];
    const other = axis === "v" ? bars.h : bars.v;
    if (bar.host && bar.host.isConnected) {
      refreshBar(bar);
      hideBar(other);
      return;
    }
  }

  const { v, h } = findUnderPointer(start, x, y);
  if (v) showBar(bars.v, v);
  else hideBar(bars.v);
  if (h) showBar(bars.h, h);
  else hideBar(bars.h);
}

function onThumbPointerDown(bar: BarState, ev: PointerEvent): void {
  if (ev.button !== 0 || !bar.host || !bar.thumb) return;
  ev.preventDefault();
  ev.stopPropagation();
  bar.dragging = true;
  bar.pointerId = ev.pointerId;
  lastX = ev.clientX;
  lastY = ev.clientY;
  bar.dragStartPos = bar.axis === "v" ? ev.clientY : ev.clientX;
  bar.dragStartScroll = bar.axis === "v" ? bar.host.scrollTop : bar.host.scrollLeft;
  bar.visible = true;
  bar.thumb.classList.add("visible");
  bar.thumb.classList.add("dragging");
  try { bar.thumb.setPointerCapture(ev.pointerId); } catch {}
}

function onThumbPointerMove(bar: BarState, ev: PointerEvent): void {
  if (!bar.dragging || ev.pointerId !== bar.pointerId || !bar.host) return;
  ev.preventDefault();
  lastX = ev.clientX;
  lastY = ev.clientY;
  const travel = bar.trackSize - bar.thumbSize;
  if (travel <= 0) return;
  const pos = bar.axis === "v" ? ev.clientY : ev.clientX;
  const delta = pos - bar.dragStartPos;
  const next = bar.dragStartScroll + (delta / travel) * bar.maxScroll;
  if (bar.axis === "v") bar.host.scrollTop = next;
  else bar.host.scrollLeft = next;
  layoutBar(bar);
}

function finishDrag(bar: BarState, ev?: PointerEvent): void {
  if (!bar.dragging) return;
  if (ev) {
    lastX = ev.clientX;
    lastY = ev.clientY;
  }
  bar.dragging = false;
  bar.pointerId = -1;
  if (bar.thumb) {
    bar.thumb.classList.remove("dragging");
    if (ev) {
      try {
        if (bar.thumb.hasPointerCapture(ev.pointerId)) {
          bar.thumb.releasePointerCapture(ev.pointerId);
        }
      } catch {}
    }
  }
  // Visibility is evaluated again at the pointer's release position: staying
  // on the thumb keeps it visible, releasing away hides it immediately.
  if (lastX < 0 || lastY < 0) {
    hideBar(bar, true);
    return;
  }
  const under = document.elementFromPoint(lastX, lastY);
  update(lastX, lastY, under instanceof Element ? under : null);
}

function onThumbWheel(bar: BarState, ev: WheelEvent): void {
  if (!bar.host) return;
  ev.preventDefault();
  if (bar.axis === "v") {
    bar.host.scrollTop += ev.deltaY;
  } else {
    bar.host.scrollLeft += ev.deltaX || ev.deltaY;
  }
  refreshBar(bar);
}

function createThumb(axis: Axis): HTMLDivElement {
  const bar = bars[axis];
  const thumb = document.createElement("div");
  thumb.className = `encre-overlay-scrollbar-thumb encre-overlay-scrollbar-thumb--${axis}`;
  thumb.setAttribute("aria-hidden", "true");
  thumb.addEventListener("pointerdown", (ev) => onThumbPointerDown(bar, ev));
  thumb.addEventListener("pointermove", (ev) => onThumbPointerMove(bar, ev));
  thumb.addEventListener("pointerup", (ev) => finishDrag(bar, ev));
  thumb.addEventListener("pointercancel", (ev) => finishDrag(bar, ev));
  thumb.addEventListener("lostpointercapture", (ev) => finishDrag(bar, ev));
  thumb.addEventListener("wheel", (ev) => onThumbWheel(bar, ev), { passive: false });
  (document.body || document.documentElement).appendChild(thumb);
  return thumb;
}

/** Module-level idempotence guard (the renderer bundle is a single module
 *  instance, so a boolean here is enough). */
let installed = false;

/**
 * Install the global listeners and floating overlay thumbs.  Idempotent;
 * called once from the app bootstrap next to `initTooltip()`.
 */
export function initScrollbarReveal(): void {
  if (installed) return;
  installed = true;

  bars.v.thumb = createThumb("v");
  bars.h.thumb = createThumb("h");

  if (typeof ResizeObserver !== "undefined") {
    resizeObserver = new ResizeObserver(() => {
      if (bars.v.host) refreshBar(bars.v);
      if (bars.h.host) refreshBar(bars.h);
    });
  }

  window.addEventListener(
    "mousemove",
    (ev: MouseEvent) => {
      lastX = ev.clientX;
      lastY = ev.clientY;
      lastTarget = ev.target instanceof Element ? ev.target : null;
      if (frame) return;
      frame = window.requestAnimationFrame(() => {
        frame = 0;
        update(lastX, lastY, lastTarget);
      });
    },
    { passive: true }
  );

  // Any scroll on the active host (wheel, keyboard, programmatic, drag) must
  // reposition the thumb even while the pointer stays still.
  document.addEventListener(
    "scroll",
    (ev: Event) => {
      const target = ev.target;
      if (bars.v.host && target === bars.v.host) refreshBar(bars.v);
      if (bars.h.host && target === bars.h.host) refreshBar(bars.h);
    },
    true
  );

  window.addEventListener("resize", () => {
    if (bars.v.host) refreshBar(bars.v);
    if (bars.h.host) refreshBar(bars.h);
  });

  // Leaving the window or losing focus must not leave bars dangling.
  const clear = () => {
    if (frame) {
      window.cancelAnimationFrame(frame);
      frame = 0;
    }
    hideBar(bars.v, true);
    hideBar(bars.h, true);
  };
  document.documentElement.addEventListener("mouseleave", clear);
  window.addEventListener("blur", clear);
  window.addEventListener("mouseout", (ev: MouseEvent) => {
    if (!ev.relatedTarget) clear();
  });
}