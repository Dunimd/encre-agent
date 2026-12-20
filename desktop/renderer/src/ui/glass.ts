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
 * Dynamic glass material.
 *
 * Glass is never a frozen colour: every floating surface samples the real
 * backdrop underneath it, composites that stack with its own translucent
 * tint, then publishes the material as a local custom property
 * (`--g-surface`). The CSS rule `[data-glass]` only consumes that variable,
 * so the material stays correct while the window scrolls, resizes, switches
 * skin or repaints. Text and border colours are never touched: the material
 * must not repaint the skin's cascade.
 *
 * Sampling is rAF-throttled and driven by pointer movement, scrolling,
 * resizing and DOM/theme mutations rather than a fixed polling timer. One
 * pass never runs past a small per-frame time budget: on a slow CPU the
 * remaining surfaces are carried over to the next frame instead of blocking
 * the current one. When the compositor has no hardware GL, `backdrop-filter`
 * would run on the CPU for every surface, so the document is marked
 * `data-glass-tier="flat"` and the CSS drops the blur while keeping the
 * sampled tint.
 */

export type GlassKind = "chrome" | "panel" | "sheet";

type RGBA = [number, number, number, number];

/**
 * Floating and chrome surfaces that become glass, with the material weight
 * they use. Every surface that visually floats above the content paper is
 * listed here: leaving one out is what makes a UI read as "some controls have
 * glass, some do not".
 */
const GLASS_TARGETS: ReadonlyArray<{ selector: string; kind: GlassKind }> = [
  /* Modal SCRIMS are the glass (diffusion + the skin tint); every dialog CARD
     itself is opaque — `surface-secondary` for confirm/prompt sheets, content
     paper for editor forms — so a form never sits on a tinted pane
     (styled in `styles.css`). */
  { selector: ".encre-dialog-overlay", kind: "sheet" },
  { selector: ".toast-overlay", kind: "sheet" },
  { selector: ".panel-editor", kind: "sheet" },
  { selector: ".summary-panel", kind: "sheet" },
  { selector: ".notification-panel", kind: "sheet" },
  /* Menus, dropdowns and anchored panels. */
  { selector: ".context-menu", kind: "panel" },
  { selector: ".encre-menu-dropdown", kind: "panel" },
  /* NOTE: `.encre-menu-sub` is deliberately absent — it is the scroll body
     INSIDE `.encre-menu-dropdown`, which is already a glass target. Marking
     both stacked a second tint and blur over the notifications view, so the
     sub area read as a darker pane inside the same menu (same class of bug
     as `.model-picker-list`). */
  { selector: ".settings-dropdown", kind: "panel" },
  { selector: ".mention-dropdown", kind: "panel" },
  { selector: ".dock-panel", kind: "panel" },
  { selector: ".tab-add-dropdown", kind: "panel" },
  { selector: ".history-calendar-dropdown", kind: "panel" },
  { selector: ".time-picker-dropdown", kind: "panel" },
  /* NOTE: `.model-picker-list` is deliberately absent — it is the scroll body
     INSIDE `#input-model-dropdown` (`.mention-dropdown`), which is already a
     glass target. Marking both stacked two materials, two blurs and two
     specular hairlines on one surface. */
  { selector: ".settings-color-picker-panel", kind: "panel" },
  { selector: ".browser-bookmarks-menu", kind: "panel" },
  { selector: ".browser-downloads-menu", kind: "panel" },
  { selector: ".browser-bookmarks-ctx", kind: "panel" },
  { selector: ".mem-graph-popover", kind: "panel" },
  /* Persistent chrome is NOT glass. #app-shell, #header-bar and #sidebar are
     transparent containers sitting directly on the chassis; a tint over the
     same chassis only produces a second shade — the visible band between the
     header bar and the content paper. The chassis shows through untouched. */
  /* Small floating controls. */
  { selector: ".notification-toast", kind: "chrome" },
  { selector: ".selection-action-bar", kind: "chrome" },
  /* Media overlay chrome — image and video share the same toolbar class.
     These float over PAINTED media, which this sampler cannot read: an `<img>`
     or `<video>` contributes no background colour to the stack, so the
     published tint is the surface behind the media while the diffusion blurs
     the real pixels. That is the intended material — sampling the media's own
     average would repaint the toolbar with every photo. */
  { selector: ".media-viewer-toolbar", kind: "chrome" },
  { selector: ".media-volume-slider", kind: "chrome" },
  { selector: ".si-editor-head-actions", kind: "chrome" },
  { selector: ".encre-tooltip", kind: "chrome" },
  /* Data-center cards. They are content surfaces rather than overlays, but an
     opaque fill was what made them read as foreign boxes next to the rest of
     the UI: listed here they take the same sampled tint and diffusion as every
     other surface, and `--glass-tint` is only the first-frame fallback. */
  { selector: ".dc-cat", kind: "chrome" },
  { selector: ".dc-mod-row", kind: "chrome" },
];

/**
 * Elements that only *publish* the sampled material for a pseudo-element
 * scrim. They must never receive the `data-glass` marker: the marker applies
 * the whole glass rule set, and on the composer that would replace its own
 * border — including the focus ring — with the glass rim.
 */
const PSEUDO_TARGETS = [".input-wrapper"] as const;

let started = false;
let rafId = 0;
let timerId = 0;
let lastRefresh = 0;
let lastMutationRefresh = 0;

/**
 * Values resolved once per refresh pass.
 *
 * Every `getComputedStyle` read forces a style recalc, and the skin tokens and
 * the page background are identical for all surfaces in a pass, so they are
 * resolved once instead of once per target per probe point.
 */
type PassCache = {
  tokens: Map<string, RGBA>;
  bodyBg: RGBA | null;
  layers: WeakMap<Element, RGBA>;
};

/** Probe grid per axis. Six points describe the stack under a surface closely
 *  enough; the former 15-point grid tripled the `elementsFromPoint` and
 *  `getComputedStyle` cost for no visible gain. */
const SAMPLE_COLS = 3;
const SAMPLE_ROWS = 2;

/** Deepest slice of a hit-test stack that is composited at one probe point.
 *  Real stacks under a floating surface are shallow, so this only guards
 *  against pathological nesting. */
const SAMPLE_DEPTH = 8;

/** Wall-clock budget one frame may spend sampling before yielding. */
const PASS_BUDGET_MS = 6;

/** Smallest gap between two passes driven by structural mutations. */
const MUTATION_GAP_MS = 300;

/** Smallest gap between two passes driven by scrolling / resizing. */
const SCROLL_GAP_MS = 100;

function parseColor(value: string): RGBA {
  const s = String(value || "").trim();
  if (!s || s === "transparent" || s === "none") return [0, 0, 0, 0];
  if (s.startsWith("#")) {
    let h = s.slice(1);
    if (h.length === 3 || h.length === 4) h = h.split("").map((c) => c + c).join("");
    const a = h.length === 8 ? parseInt(h.slice(6, 8), 16) / 255 : 1;
    return [
      parseInt(h.slice(0, 2), 16),
      parseInt(h.slice(2, 4), 16),
      parseInt(h.slice(4, 6), 16),
      a,
    ];
  }
  const rgb = s.match(/rgba?\(([^)]+)\)/i);
  if (rgb) {
    const parts = rgb[1].split(/[,\s/]+/).filter(Boolean).map(parseFloat);
    return [parts[0] || 0, parts[1] || 0, parts[2] || 0, parts.length > 3 ? parts[3] : 1];
  }
  const srgb = s.match(/color\(srgb\s+([^)]+)\)/i);
  if (srgb) {
    const parts = srgb[1].split(/[\s/]+/).filter(Boolean).map(parseFloat);
    return [
      (parts[0] || 0) * 255,
      (parts[1] || 0) * 255,
      (parts[2] || 0) * 255,
      parts.length > 3 ? parts[3] : 1,
    ];
  }
  return [0, 0, 0, 0];
}

function compositeOver(top: RGBA, bottom: RGBA): RGBA {
  const a = top[3] + bottom[3] * (1 - top[3]);
  if (a <= 0) return [0, 0, 0, 0];
  return [
    (top[0] * top[3] + bottom[0] * bottom[3] * (1 - top[3])) / a,
    (top[1] * top[3] + bottom[1] * bottom[3] * (1 - top[3])) / a,
    (top[2] * top[3] + bottom[2] * bottom[3] * (1 - top[3])) / a,
    a,
  ];
}

function tokenColor(name: string, fallback: string, cache: PassCache): RGBA {
  const hit = cache.tokens.get(name);
  if (hit) return hit;
  const raw = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const parsed = parseColor(raw || fallback);
  cache.tokens.set(name, parsed);
  return parsed;
}

/** Effective layer colour of one element, resolved once per pass. */
function layerColor(el: Element, cache: PassCache): RGBA {
  const hit = cache.layers.get(el);
  if (hit) return hit;
  const cs = getComputedStyle(el);
  const c = parseColor(cs.backgroundColor);
  const op = parseFloat(cs.opacity) || 1;
  const value: RGBA = [c[0], c[1], c[2], c[3] * op];
  cache.layers.set(el, value);
  return value;
}

/** The page plate every stack is composited onto. */
function pageColor(cache: PassCache): RGBA {
  if (cache.bodyBg) return cache.bodyBg;
  const page = parseColor(getComputedStyle(document.body).backgroundColor);
  const value: RGBA = page[3] > 0 ? [page[0], page[1], page[2], 1] : [255, 255, 255, 1];
  cache.bodyBg = value;
  return value;
}

/** Average the real layer stack under `target`, ignoring glass surfaces. */
function sampleBackdrop(target: Element, cache: PassCache): RGBA | null {
  if (!document.elementsFromPoint) return null;
  const rect = target.getBoundingClientRect();
  if (rect.width < 8 || rect.height < 8) return null;
  // A surface outside the viewport (collapsed dock page, stacked panel, sheet
  // scrolled away) cannot be seen, so probing it is pure cost. The scroll and
  // resize passes repaint it the moment it comes back into view.
  if (rect.bottom <= 0 || rect.right <= 0
    || rect.top >= window.innerHeight || rect.left >= window.innerWidth) return null;
  let sr = 0;
  let sg = 0;
  let sb = 0;
  let n = 0;
  for (let iy = 1; iy <= SAMPLE_ROWS; iy++) {
    for (let ix = 1; ix <= SAMPLE_COLS; ix++) {
      const stack = document.elementsFromPoint(
        rect.left + (rect.width * ix) / (SAMPLE_COLS + 1),
        rect.top + (rect.height * iy) / (SAMPLE_ROWS + 1),
      );
      const layers: RGBA[] = [];
      for (const el of stack) {
        if (el === target || target.contains(el)) continue;
        if (el.hasAttribute("data-glass") || el.closest("[data-glass]")) continue;
        const c = layerColor(el, cache);
        if (c[3] > 0.002) layers.push(c);
        if (layers.length >= SAMPLE_DEPTH) break;
      }
      if (!layers.length) continue;
      let base: RGBA = [...pageColor(cache)];
      for (let i = layers.length - 1; i >= 0; i--) base = compositeOver(layers[i], base);
      sr += base[0];
      sg += base[1];
      sb += base[2];
      n++;
    }
  }
  if (!n) return null;
  return [sr / n, sg / n, sb / n, 1];
}

/**
 * Publish material + contrast variables on one surface.
 *
 * The `data-glass` marker is set unconditionally: a surface that cannot be
 * sampled yet (still hidden, zero rect, no backdrop under it) still becomes
 * glass through the skin's `--glass-*` fallback, and the next refresh swaps in
 * the measured material. Skipping the marker was what left whole layers
 * without any glass at all.
 */
/**
 * Last published variable signature per surface.
 *
 * Writing a custom property dirties the element's style even when the value is
 * identical, and the mutation observer then sees our own write. Comparing the
 * material first keeps a settled surface completely out of the style system.
 */
const published = new WeakMap<HTMLElement, string>();

/**
 * Drop every published material.
 *
 * A theme or skin switch swaps all tokens at once, but a published
 * `--g-surface` is a concrete rgba computed from the PREVIOUS theme's
 * backdrop, and no generic mutation resamples it promptly — surfaces kept
 * wearing the old theme's material until some unrelated event happened to
 * arm a pass. Removing the property lets the CSS fallback `var(--glass-tint)`
 * — already the new theme's value — take over on the same frame, and the
 * measured material lands on the following passes. The WeakMap entry is
 * deleted too, so `paint`'s "unchanged" short-circuit cannot skip the
 * re-publish of a surface whose material happens to be identical.
 */
function invalidateMaterials(): void {
  for (const el of document.querySelectorAll<HTMLElement>("[data-glass]")) {
    el.style.removeProperty("--g-surface");
    published.delete(el);
  }
}

function paint(target: HTMLElement, kind: GlassKind, cache: PassCache, mark = true): void {
  if (mark && target.getAttribute("data-glass") !== kind) target.setAttribute("data-glass", kind);
  const backdrop = sampleBackdrop(target, cache);
  if (!backdrop) return;
  /* One tint for every pane. `kind` only records what the surface IS (kept for
     the attribute and for diagnostics); it no longer picks a density, because
     tiered densities are exactly what made neighbouring panes differ in shade. */
  const fill = tokenColor("--glass-tint", "rgba(252,252,252,.45)", cache);
  const material = compositeOver(fill, backdrop);
  const rgb = `${Math.round(material[0])}, ${Math.round(material[1])}, ${Math.round(material[2])}`;
  const surface = `rgba(${rgb}, ${fill[3].toFixed(3)})`;
  if (published.get(target) === surface) return;
  published.set(target, surface);
  target.style.setProperty("--g-surface", surface);
}

type GlassTarget = { el: HTMLElement; kind: GlassKind; mark: boolean };

let pending: GlassTarget[] = [];
let pendingIndex = 0;
let pendingCache: PassCache | null = null;

function collectTargets(): GlassTarget[] {
  /* Unpublished surfaces go FIRST: a menu that just opened sits at the end of
     the DOM, and under the per-frame budget it would otherwise be painted
     several frames late — long enough to show the fallback tint and then snap
     to the sampled material, which reads as a stutter. Surfaces the observer
     invalidated (reshown after being hidden) land here too, so they repaint
     with a fresh sample in the first slice instead of wearing the material
     from wherever they last were. */
  const fresh: GlassTarget[] = [];
  const rest: GlassTarget[] = [];
  for (const { selector, kind } of GLASS_TARGETS) {
    for (const el of document.querySelectorAll<HTMLElement>(selector)) {
      const target: GlassTarget = { el, kind, mark: true };
      if (published.has(el)) rest.push(target);
      else fresh.push(target);
    }
  }
  for (const selector of PSEUDO_TARGETS) {
    for (const el of document.querySelectorAll<HTMLElement>(selector)) {
      fresh.push({ el, kind: "chrome", mark: false });
    }
  }
  return fresh.concat(rest);
}

/**
 * One refresh pass, time-sliced across frames.
 *
 * Re-sampling every rendered surface in a single frame is what turns a 16ms
 * frame into a multi-hundred-millisecond stall on a slow CPU, so the pass
 * stops as soon as it has spent its budget and continues on the next frame.
 */
function runPass(): void {
  rafId = 0;
  if (!pending.length) {
    pending = collectTargets();
    pendingIndex = 0;
    pendingCache = { tokens: new Map(), bodyBg: null, layers: new WeakMap() };
  }
  const cache = pendingCache as PassCache;
  const start = performance.now();
  while (pendingIndex < pending.length) {
    const { el, kind, mark } = pending[pendingIndex++];
    if (el.isConnected) paint(el, kind, cache, mark);
    if (performance.now() - start >= PASS_BUDGET_MS) break;
  }
  if (pendingIndex < pending.length) {
    rafId = requestAnimationFrame(runPass);
    return;
  }
  pending = [];
  pendingCache = null;
}

/** Re-sample every currently rendered glass surface. */
export function refreshGlass(): void {
  schedule();
}

function schedule(): void {
  if (rafId) return;
  rafId = requestAnimationFrame(runPass);
}

/**
 * Rate-limited refresh with a trailing edge.
 *
 * A dropped event is a permanently stale surface: a layer that is rebuilt while
 * the limiter is closed would keep the plain background forever. So an event
 * that arrives inside the window still arms a timer, and the refresh always
 * runs after the last event instead of after the first one.
 */
function scheduleLimited(minGap: number, mutation: boolean): void {
  const now = performance.now();
  const last = mutation ? lastMutationRefresh : lastRefresh;
  if (now - last < minGap) {
    if (!timerId) {
      timerId = window.setTimeout(() => {
        timerId = 0;
        schedule();
      }, minGap);
    }
    return;
  }
  if (mutation) lastMutationRefresh = now;
  else lastRefresh = now;
  schedule();
}

/** Combined selector of every possible glass surface, built once. */
let glassSelector = "";

function glassSelectorValue(): string {
  if (!glassSelector) {
    glassSelector = GLASS_TARGETS.map((t) => t.selector).concat(Array.from(PSEUDO_TARGETS)).join(",");
  }
  return glassSelector;
}

/** True when `node` is itself a surface that can carry the glass material. */
function relatesToGlass(node: Node | null): boolean {
  if (!node || node.nodeType !== 1) return false;
  const el = node as Element;
  if (el.hasAttribute("data-glass")) return true;
  try {
    return el.matches(glassSelectorValue());
  } catch {
    return true;
  }
}

/**
 * Repaint only when a mutation can actually change a glass surface.
 *
 * The former version refreshed on *any* body mutation, so streaming an answer
 * (a DOM write per token) re-sampled every surface on a fixed cadence for the
 * whole stream. A write inside the content paper cannot move a floating
 * material, so only mutations on a glass surface itself, or a direct
 * insert/removal of one, arm a pass. Layers that appear inside a freshly built
 * wrapper are still covered by the pointer, click and transition listeners.
 */
function onMutations(records: MutationRecord[]): void {
  for (const record of records) {
    if (record.attributeName === "data-glass" || record.attributeName === "data-glass-tier") continue;
    /* A theme/skin flip invalidates every sampled material at once: resample
       immediately and unconditionally, never through the rate limiter — the
       limiter's window is exactly the "old theme, then snap" flash. */
    if (record.attributeName === "data-theme" || record.attributeName === "data-skin") {
      invalidateMaterials();
      schedule();
      return;
    }
    if (record.attributeName) {
      const el = record.target as Element;
      if (record.attributeName === "style") {
        // Our own variable writes land here; skipping them breaks the loop
        // between painting a surface and observing that paint.
        if (el.hasAttribute && el.hasAttribute("data-glass")) continue;
      } else if (el.hasAttribute("data-glass")) {
        /* A class / hidden / open toggle on a glass surface is usually a
           show/hide: the element may reappear over a different backdrop, so
           its published material is dropped and it re-enters the next pass as
           a fresh (front-of-queue) surface. Style records must NOT delete —
           republishing from a deleted entry dirties the style again and the
           observer would feed itself forever. */
        published.delete(el as HTMLElement);
      }
      if (relatesToGlass(record.target)) {
        scheduleLimited(MUTATION_GAP_MS, true);
        return;
      }
      continue;
    }
    for (const node of Array.from(record.addedNodes)) {
      if (relatesToGlass(node)) {
        scheduleLimited(MUTATION_GAP_MS, true);
        return;
      }
    }
    for (const node of Array.from(record.removedNodes)) {
      if (relatesToGlass(node)) {
        scheduleLimited(MUTATION_GAP_MS, true);
        return;
      }
    }
  }
}

/**
 * True when the compositor renders through hardware GL.
 *
 * Without it Chromium blocklists WebGL and runs every `backdrop-filter` on the
 * CPU, where a 24px blur of a whole panel costs tens of milliseconds per frame
 * and makes scrolling and token streaming stall.
 */
function hasHardwareCompositing(): boolean {
  try {
    const canvas = document.createElement("canvas");
    const gl = (canvas.getContext("webgl2") || canvas.getContext("webgl")) as WebGLRenderingContext | null;
    if (!gl) return false;
    const info = gl.getExtension("WEBGL_debug_renderer_info");
    const renderer = info
      ? String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL) || "")
      : "";
    gl.getExtension("WEBGL_lose_context")?.loseContext();
    return !/swiftshader|llvmpipe|softpipe|software|basic render/i.test(renderer);
  } catch {
    return true;
  }
}

/**
 * Start the dynamic glass engine. Idempotent: repeated calls only refresh.
 */
export function initDynamicGlass(): void {
  if (started) {
    refreshGlass();
    return;
  }
  started = true;
  if (!hasHardwareCompositing()) {
    document.documentElement.setAttribute("data-glass-tier", "flat");
  }
  window.addEventListener("pointermove", () => scheduleLimited(120, false), { passive: true });
  window.addEventListener("scroll", () => scheduleLimited(SCROLL_GAP_MS, false), { passive: true, capture: true });
  window.addEventListener("resize", () => scheduleLimited(SCROLL_GAP_MS, false), { passive: true });
  document.addEventListener("wheel", () => scheduleLimited(SCROLL_GAP_MS, false), { passive: true, capture: true });
  document.addEventListener("keyup", schedule);
  // A floating layer appears through a class / inline-style toggle, not through
  // inserted nodes, so pointer, focus and transition events must repaint too.
  document.addEventListener("pointerdown", schedule, { passive: true, capture: true });
  document.addEventListener("click", schedule, { passive: true, capture: true });
  document.addEventListener("focusin", schedule, { passive: true, capture: true });
  document.addEventListener("transitionend", () => scheduleLimited(120, false), { passive: true, capture: true });
  new MutationObserver(onMutations).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-theme", "data-skin"],
  });
  new MutationObserver(onMutations).observe(document.body, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["class", "style", "hidden", "open", "aria-expanded"],
  });
  schedule();
}
