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
 * Dynamic glass material.
 *
 * Glass is never a frozen colour: every floating surface samples the real
 * backdrop underneath it, then publishes the rgba colour (`--g-surface`) that
 * makes that surface land on the ONE canonical material colour for the active
 * theme. The canonical colour is the skin tint composited over the page plate
 * (with coverage raised until the theme's primary ink keeps readable contrast);
 * each surface solves its own tint against its local backdrop so that a
 * dropdown over the composer and a dock panel over chat render the same shade
 * instead of drifting with whatever sits behind them. The CSS rule
 * `[data-glass]` only consumes that variable; text and border colours are
 * never touched, so the material never repaints the skin's cascade.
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
  /* Modal SCRIMS are dimming layers styled in 000-foundation.css, NOT painted
     with the menu skin tint; dialog cards themselves stay opaque surfaces. */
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
  { selector: ".si-office-popover", kind: "panel" },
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
  /* Agent control status/request pill. Floats over the embedded browser
     webview or the app window; like the media toolbar its painted backdrop is
     blurred by the compositor even though the sampler reads the host surface. */
  { selector: ".agent-control-pill", kind: "panel" },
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
];

/**
 * Elements that only *publish* the sampled material for a pseudo-element
 * scrim. They must never receive the `data-glass` marker: the marker applies
 * the whole glass rule set, and on the composer that would replace its own
 * border — including the focus ring — with the glass rim.
 */
const PSEUDO_TARGETS = [".input-wrapper"] as const;

/** Menus and dropdowns use the slightly lighter --glass-tint-menu dye. */
const MENU_GLASS_SELECTOR = ".context-menu, .encre-menu-dropdown, .settings-dropdown, .mention-dropdown, .dock-panel, .tab-add-dropdown, .history-calendar-dropdown, .time-picker-dropdown, .settings-color-picker-panel, .mem-graph-popover, .browser-bookmarks-menu, .browser-downloads-menu, .browser-bookmarks-ctx, .si-office-popover";

let started = false;
let rafId = 0;
let timerId = 0;
let lastRefresh = 0;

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
  canonical: CanonicalMaterial | null;
  menuCanonical: CanonicalMaterial | null;
};

/** Opaque colour every pane should display, plus the tint coverage used to get it. */
type CanonicalMaterial = {
  rgb: [number, number, number];
  alpha: number;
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

/** WCAG relative luminance of an sRGB colour, ignoring alpha. */
function relativeLuminance(c: RGBA): number {
  const channel = (v: number) => {
    const s = Math.min(255, Math.max(0, v)) / 255;
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(c[0]) + 0.7152 * channel(c[1]) + 0.0722 * channel(c[2]);
}

/** WCAG contrast ratio between two opaque colours. */
function contrastRatio(a: RGBA, b: RGBA): number {
  const la = relativeLuminance(a);
  const lb = relativeLuminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

/** Minimum primary-text contrast a published glass material must keep. The
 *  translucent tint alone can wash out over a white/black backdrop (e.g. a
 *  dark-theme menu opening over a white document became near-white with white
 *  text); when the sampled composite falls below this the material deepens
 *  toward the themed tint until the theme's ink is readable again. */
const MIN_GLASS_CONTRAST = 6;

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

/**
 * The one material every glass pane must show, resolved once per pass from
 * the skin tint composited over the page plate. Individual panes sit over
 * different underlays (a dock panel over chat, the model dropdown over the
 * composer, a menu over a dialog) — resolving per-underlay was what made two
 * panes show two shades. Instead this canonical colour is the target every
 * surface is fitted to; contrast against the theme ink is settled here once,
 * independent of whatever happens to lie underneath the pane.
 */
function canonicalMaterial(fill: RGBA, ink: RGBA, page: RGBA, cache: PassCache, menu = false): CanonicalMaterial {
  const cached = menu ? cache.menuCanonical : cache.canonical;
  if (cached) return cached;
  const material = compositeOver(fill, page);
  let alpha = fill[3];
  let displayed = compositeOver([material[0], material[1], material[2], alpha], page);
  if (contrastRatio(displayed, ink) < MIN_GLASS_CONTRAST) {
    let lo = alpha;
    let hi = 1;
    for (let i = 0; i < 18; i++) {
      const mid = (lo + hi) / 2;
      const probe = compositeOver([fill[0], fill[1], fill[2], mid], page);
      if (contrastRatio(probe, ink) >= MIN_GLASS_CONTRAST) hi = mid;
      else lo = mid;
    }
    alpha = hi;
    displayed = compositeOver([fill[0], fill[1], fill[2], alpha], page);
  }
  const value: CanonicalMaterial = {
    rgb: [displayed[0], displayed[1], displayed[2]],
    alpha,
  };
  if (menu) cache.menuCanonical = value;
  else cache.canonical = value;
  return value;
}

/**
 * Solve for the rgba colour a pane must publish so that, painted over its own
 * local backdrop, it lands on the canonical material colour. When the local
 * backdrop sits too far from the target for the tint alpha to reproduce it
 * (e.g. a dark dropdown over the lighter composer plate), coverage is raised
 * just enough for the solve to fit — the visible colour still lands on the
 * same target, so every dropdown/dock/menu reads as one material.
 */
function fitMaterial(
  target: [number, number, number],
  alpha: number,
  backdrop: RGBA,
): { rgb: [number, number, number]; alpha: number } {
  const fits = (a: number): boolean =>
    target.every((f, i) => {
      const s = (f - (1 - a) * backdrop[i]) / a;
      return s >= -0.01 && s <= 255.01;
    });
  let a = alpha;
  if (!fits(a)) {
    let lo = a;
    let hi = 1;
    for (let i = 0; i < 18; i++) {
      const mid = (lo + hi) / 2;
      if (fits(mid)) hi = mid;
      else lo = mid;
    }
    a = hi;
  }
  const rgb = target.map((f, i) =>
    Math.max(0, Math.min(255, (f - (1 - a) * backdrop[i]) / a))) as [number, number, number];
  return { rgb, alpha: a };
}

/**
 * Surfaces that are currently laid out and have a painted material.
 *
 * A class / aria toggle on an already-visible pane (open state, enter/exit
 * animation classes, selection state) is not a material change: sampling
 * ignores every glass layer, so opening or closing a pane ABOVE another one
 * can never change the lower pane's material. Only a real hidden → visible
 * transition invalidates a surface and schedules a fresh sample; a visible
 * pane stays untouched, which stops exit/enter animation classes from making
 * the same pane repaint over and over. Hidden panes are dropped from this set
 * so the next show repaints them once, immediately (not after the mutation
 * rate-limit window, which used to leave a just-shown menu on the fallback
 * tint for 300 ms).
 */
const shownTargets = new WeakSet<HTMLElement>();

/** True when the surface is actually laid out and not display/visibility hidden. */
function isSurfaceVisible(el: HTMLElement): boolean {
  if (!el.isConnected || el.hidden) return false;
  const cs = getComputedStyle(el);
  if (cs.display === "none" || cs.visibility === "hidden" || cs.visibility === "collapse") return false;
  const rect = el.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0;
}

function paint(target: HTMLElement, kind: GlassKind, cache: PassCache, mark = true): void {
  if (mark && target.getAttribute("data-glass") !== kind) target.setAttribute("data-glass", kind);
  if (!isSurfaceVisible(target)) {
    shownTargets.delete(target);
    published.delete(target);
    return;
  }
  /* One tint for every pane. `kind` only records what the surface IS (kept for
     the attribute and for diagnostics); it no longer picks a density, because
     tiered densities are exactly what made neighbouring panes differ in shade. */
  const softMenu = target.matches(MENU_GLASS_SELECTOR);
  const fill = tokenColor(softMenu ? "--glass-tint-menu" : "--glass-tint", "rgba(252,252,252,.45)", cache);
  const page = pageColor(cache);
  const ink = tokenColor("--text-primary", "#1c1c1c", cache);
  const canonical = canonicalMaterial(fill, ink, page, cache, softMenu);
  /* A surface without a measurable backdrop still gets a concrete material on
     the theme's own page colour, so no pane can sit on the bare CSS fallback
     with unreadable ink (the old early return left it half-transparent). */
  const backdrop = sampleBackdrop(target, cache) ?? page;
  const fitted = fitMaterial(canonical.rgb, canonical.alpha, backdrop);
  const surface = `rgba(${Math.round(fitted.rgb[0])}, ${Math.round(fitted.rgb[1])}, ${Math.round(fitted.rgb[2])}, ${fitted.alpha.toFixed(3)})`;
  shownTargets.add(target);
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
  const seen = new Set<HTMLElement>();
  for (const { selector, kind } of GLASS_TARGETS) {
    for (const el of document.querySelectorAll<HTMLElement>(selector)) {
      // One element can carry two glass-target classes (the More panel is
      // both `.dock-panel` and `.mention-dropdown`); never sample it twice.
      if (seen.has(el)) continue;
      seen.add(el);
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
    pendingCache = { tokens: new Map(), bodyBg: null, layers: new WeakMap(), canonical: null, menuCanonical: null };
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
function scheduleLimited(minGap: number): void {
  const now = performance.now();
  if (now - lastRefresh < minGap) {
    if (!timerId) {
      timerId = window.setTimeout(() => {
        timerId = 0;
        schedule();
      }, minGap);
    }
    return;
  }
  lastRefresh = now;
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

/** True when `node` is itself or contains a surface that can carry glass. */
function relatesToGlass(node: Node | null): boolean {
  if (!node || node.nodeType !== 1) return false;
  const el = node as Element;
  if (el.hasAttribute("data-glass")) return true;
  try {
    if (el.matches(glassSelectorValue())) return true;
    return el.childElementCount > 0 && !!el.querySelector(glassSelectorValue());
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
 * material, so only mutations on a glass surface itself, or an insert/removal
 * of one, arm a pass. Added/removed glass layers schedule an immediate pass
 * (fresh-first ordering paints them on the next frame) instead of going
 * through the 300 ms mutation limiter — a freshly opened menu must never sit
 * on the fallback tint waiting for the limiter.
 *
 * Visibility transitions are tracked explicitly via `shownTargets`: while a
 * pane stays laid out, class / aria / animation-class toggles are ignored;
 * only hidden → visible invalidates its material. Because sampling skips
 * glass layers, an upper pane opening or closing leaves the backdrop of every
 * lower pane unchanged, so those lower panes short-circuit in `paint` and are
 * never re-painted when the upper layer ends.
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
      if (!relatesToGlass(record.target)) continue;
      const el = record.target as HTMLElement;
      if (!(el instanceof HTMLElement) || !el.hasAttribute("data-glass")) continue;
      const visible = isSurfaceVisible(el);
      if (!visible) {
        if (shownTargets.has(el)) {
          shownTargets.delete(el);
          published.delete(el);
        }
      } else if (!shownTargets.has(el)) {
        /* Hidden → visible: paint it fresh on the next frame. */
        published.delete(el);
        schedule();
      }
      /* Visible → visible (open state, closing class, hover, aria-expanded):
         the material is unchanged; touching it here is what caused repeated
         repaints during/after layer animations. */
      continue;
    }
    for (const node of Array.from(record.addedNodes)) {
      if (relatesToGlass(node)) {
        schedule();
        return;
      }
    }
    for (const node of Array.from(record.removedNodes)) {
      if (relatesToGlass(node)) {
        const removed = node as HTMLElement;
        if (removed.hasAttribute && removed.hasAttribute("data-glass")) {
          shownTargets.delete(removed);
          published.delete(removed);
        }
        for (const el of Array.from(removed.querySelectorAll<HTMLElement>("[data-glass]"))) {
          shownTargets.delete(el);
          published.delete(el);
        }
        schedule();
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
  // Pointer movement alone never changes what sits under a surface: the probe
  // points are fixed inside each target, so a `pointermove` refresh only
  // re-runs layout reads + `elementsFromPoint` on every surface (including
  // `.input-wrapper`) while the cursor is merely near it. Surfaces that DO
  // change under the cursor repaint through the mutation / transition / click /
  // focus hooks below.
  window.addEventListener("scroll", () => scheduleLimited(SCROLL_GAP_MS), { passive: true, capture: true });
  window.addEventListener("resize", () => scheduleLimited(SCROLL_GAP_MS), { passive: true });
  document.addEventListener("wheel", () => scheduleLimited(SCROLL_GAP_MS), { passive: true, capture: true });
  document.addEventListener("keyup", schedule);
  // A floating layer appears through a class / inline-style toggle, not through
  // inserted nodes, so click, focus and transition events must repaint too.
  document.addEventListener("pointerdown", schedule, { passive: true, capture: true });
  document.addEventListener("click", schedule, { passive: true, capture: true });
  document.addEventListener("focusin", schedule, { passive: true, capture: true });
  document.addEventListener("transitionend", (event) => {
    const el = event.target;
    if (!(el instanceof Element)) return;
    /* Transitions inside a pane's children (rows, chips, buttons) do not move
       or resize the pane itself, so they cannot change its glass material.
       Only a transition on the surface itself (or on non-glass chrome above
       it) warrants a resample — otherwise every hover/animation transition in
       an open menu fires an extra sampling pass. */
    const glassHost = el.closest("[data-glass]");
    if (glassHost && glassHost !== el) return;
    scheduleLimited(120);
  }, { passive: true, capture: true });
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
