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

import { TransitionHelper } from "./transition-helper.js";

/** Per-element show/hide sequence for whole-slot sub-views. */
const _viewSeq = new WeakMap<Element, number>();
/** Cancel handles for in-flight view exit/enter watches. */
const _viewExitCancel = new WeakMap<Element, () => void>();
const _viewEnterCancel = new WeakMap<Element, () => void>();
/** Views whose enter fade is running; the swap backdrop stays up until it ends. */
const _viewEntering = new Set<Element>();
let _viewBaseEnterTimer = 0;

// ─────────────────────────────────────────────────────────────────────────────
// Surface lifecycle — one JS entry point for UI motion.
//
// The renderer owns one motion scale (`design-system.css`) and one pair of
// keyframes (`ea-motion-in` / `ea-motion-out`). This module only orchestrates
// the show/hide *sequence* and the live-width sampling for folding panels
// (`animateWidthPanelState`); it never defines a duration, curve or keyframe:
//
//   hideAnimated   surface is `.hidden`-toggled  (menus, dropdowns, panels)
//   showAnimated   …and has to come back later
//   removeAnimated surface is detached instead  (dialogs, toast overlays)
//
// Keeping all three together matters: the show path has to cancel an exit that
// is still running, otherwise a surface that is closed and immediately
// re-opened finishes fading *out* at the new position before the enter motion
// replays — it reads as the menu sticking or flashing.
//
// The fallback timer is the longest motion token plus a small margin. Events
// normally finish the exit first; the timer only covers detached nodes and
// interrupted animations, so it must never cut a longer transition short.
// ─────────────────────────────────────────────────────────────────────────────

/** Per-element hide sequence, so a stale `finish()` from an interrupted exit
 * can never strip the `.closing` marker belonging to a newer one. */
const _hideSeq = new WeakMap<Element, number>();

/** True only when CSS actually runs an animation on this element right now.
 *  When exit animation is disabled (`animation: none`), waiting on the 360ms
 *  timer (or transitionend from child hover) leaves ghost surfaces painted
 *  and causes close-click stalls. Microtask cleanup runs before next paint. */
function hasRunningAnimation(el: Element): boolean {
  try { return el.getAnimations().length > 0; } catch { return false; }
}

/** Fallback for a missing exit event (reduced-motion, detached nodes). */
function exitFallbackMs(): number {
  if (document.documentElement.classList.contains("motion-off")) return 0;
  return Math.max(
    TransitionHelper.step("--motion-exit", 120),
    TransitionHelper.step("--duration-slow", 280),
  ) + 80;
}

/**
 * Wait for the exit scene already applied to `el` to finish. Falls back to the
 * shared token-based timer, and resolves in a microtask when no CSS animation
 * is actually running (reduced motion / display-only surfaces). The returned
 * cancel handle detaches listeners and the timer without invoking `done`.
 */
function awaitExitMotion(el: Element, done: () => void): () => void {
  let finished = false;
  const finish = (ev?: Event): void => {
    if (finished) return;
    if (ev && ev.target !== el) return; // a child element's event bubbled up
    finished = true;
    el.removeEventListener("animationend", finish);
    el.removeEventListener("transitionend", finish);
    window.clearTimeout(timer);
    done();
  };
  const timer = window.setTimeout(() => finish(), exitFallbackMs());
  el.addEventListener("animationend", finish);
  el.addEventListener("transitionend", finish);
  if (!hasRunningAnimation(el)) queueMicrotask(() => finish());
  return () => {
    if (finished) return;
    finished = true;
    el.removeEventListener("animationend", finish);
    el.removeEventListener("transitionend", finish);
    window.clearTimeout(timer);
  };
}

/**
 * Run one exit scene on a mounted element using a caller-supplied surface class
 * (`cls`, e.g. the shared `.ea-pop-exit`) and clean the class up afterwards.
 * `onSettled` runs once when the animation ends (or immediately under reduced
 * motion); the returned cancel handle aborts the sequence, drops the class and
 * never calls `onSettled`. Reuses the same timing/fallback path as
 * `hideAnimated` / `removeAnimated` instead of a private listener/timer copy.
 */
export function runExitMotion(el: HTMLElement, cls: string, onSettled: () => void): () => void {
  el.classList.add(cls);
  let cancelled = false;
  const cancel = awaitExitMotion(el, () => {
    if (cancelled) return;
    el.classList.remove(cls);
    onSettled();
  });
  return () => {
    cancelled = true;
    cancel();
    el.classList.remove(cls);
  };
}

/**
 * Hide a floating surface with the unified exit animation.
 *
 * `.closing` is applied together with `.hidden`: the surface becomes logically
 * hidden at once (every caller — including a re-open — sees it as closed)
 * while the `.closing` `display` override in styles.css keeps it painted so
 * the keyframes can actually run. When the animation ends (or the fallback
 * fires) `.closing` is dropped and `.hidden` stays, i.e. `display: none`.
 *
 * Re-opening has to go through {@link showAnimated}, which drops both markers
 * so the enter motion replays instead of leaving the surface blank.
 */
export function hideAnimated(el: Element | null | undefined): void {
  if (!el || el.classList.contains("hidden")) return;
  if (el.classList.contains("closing")) {
    // Shown again mid-exit and now being hidden: the in-flight finish() from
    // that exit still owns `.closing`, so only the logical state has to be
    // restored — it will clean the marker up when it runs.
    el.classList.add("hidden");
    return;
  }
  const seq = (_hideSeq.get(el) ?? 0) + 1;
  _hideSeq.set(el, seq);
  el.classList.add("closing");
  el.classList.add("hidden");
  awaitExitMotion(el, () => {
    if ((_hideSeq.get(el) ?? 0) !== seq) return; // a newer hide took over
    el.classList.remove("closing");
  });
}

/**
 * Show a floating surface, cancelling any exit that is still in flight.
 *
 * Drop-in replacement for `el.classList.remove("hidden")` at every show site
 * of an animated surface.
 */
export function showAnimated(el: Element | null | undefined): void {
  if (!el) return;
  el.classList.remove("closing");
  el.classList.remove("hidden");
}

/**
 * Detach a surface from the DOM *after* the exit animation instead of yanking
 * it out mid-frame (dialogs and toast overlays are removed, not `.hidden`-
 * toggled). `onRemoved` runs exactly once, once the node is gone.
 *
 * `cls` names the class whose CSS rule plays the exit — most surfaces use the
 * shared `.closing`; `.encre-dialog-overlay` keeps its pre-existing
 * `.encre-dialog-dismissing` rule. Calling this twice for the same element is
 * a no-op, so the first dismissal wins and a later one cannot double-resolve.
 */
export function removeAnimated(
  el: HTMLElement | null | undefined,
  onRemoved?: () => void,
  cls = "closing",
): void {
  if (!el || el.classList.contains(cls)) return;
  el.classList.add(cls);
  awaitExitMotion(el, () => {
    el.remove();
    onRemoved?.();
  });
}

function hasLeavingViews(): boolean {
  return !!document.querySelector(".view-leaving");
}

function cancelViewEnterWatch(el: Element): void {
  const cancel = _viewEnterCancel.get(el);
  if (cancel) {
    cancel();
    _viewEnterCancel.delete(el);
  }
  _viewEntering.delete(el);
}

/** Keep the solid swap backdrop behind every page transition until both the
 *  outgoing fade and the incoming fade have completely finished. */
function syncViewSwapState(): void {
  const body = document.getElementById("main-body");
  if (!body) return;
  const pending = !!document.querySelector(".view-enter-pending");
  body.classList.toggle(
    "view-swapping",
    hasLeavingViews() || pending || _viewEntering.size > 0,
  );
}

/** Start the opacity entrance for a view that has been held at opacity 0. */
function releaseViewEnter(el: Element): void {
  if (!el.classList.contains("view-enter-pending")) return;
  cancelViewEnterWatch(el);
  el.classList.remove("view-enter-pending");
  _viewEntering.add(el);
  const finish = (ev?: Event): void => {
    if (ev) {
      if (ev.target !== el) return;
      const prop = (ev as TransitionEvent).propertyName;
      if (prop && prop !== "opacity") return;
    }
    cancelViewEnterWatch(el);
    syncViewSwapState();
  };
  const ms = TransitionHelper.step("--motion-enter", 180);
  const timer = window.setTimeout(() => finish(), ms > 0 ? ms + 40 : 0);
  const onEnd = (ev: Event): void => finish(ev);
  el.addEventListener("transitionend", onEnd);
  _viewEnterCancel.set(el, () => {
    window.clearTimeout(timer);
    el.removeEventListener("transitionend", onEnd);
  });
  syncViewSwapState();
}

/** Release every view held behind the outgoing page, in DOM order. */
function releasePendingViewEnters(): void {
  if (hasLeavingViews()) return;
  document.querySelectorAll(".view-enter-pending").forEach((el) => releaseViewEnter(el));
}

/** Clean fade-in of the base chat chrome once the last page has left. */
function replayBaseContentEnter(el: Element): void {
  if (!["settings-view", "automation-view", "market-view", "agents-view", "search-view", "child-view"].includes(el.id)) return;
  const main = document.getElementById("main-content");
  if (!main) return;
  const app = document.getElementById("app");
  if (app?.classList.contains("settings-mode") || app?.classList.contains("child-mode") || main.classList.contains("agents-mode")) return;
  for (const id of ["search-view", "agents-view", "automation-view", "market-view"]) {
    const view = document.getElementById(id);
    if (view && !view.classList.contains("hidden")) return;
  }
  window.clearTimeout(_viewBaseEnterTimer);
  main.classList.remove("view-base-enter");
  void main.getBoundingClientRect();
  main.classList.add("view-base-enter");
  const ms = TransitionHelper.step("--motion-enter", 180);
  _viewBaseEnterTimer = window.setTimeout(() => {
    main.classList.remove("view-base-enter");
  }, ms > 0 ? ms + 40 : 0);
}

function afterViewHidden(el: Element): void {
  if (!hasLeavingViews()) {
    const pending = document.querySelector(".view-enter-pending");
    if (pending) {
      releasePendingViewEnters();
    } else if (_viewEntering.size === 0) {
      replayBaseContentEnter(el);
    }
  }
  syncViewSwapState();
}

/**
 * Show/hide a whole-slot sub-view (`#settings-view`, `#child-view`, …).
 *
 * Every full-page switch is strictly sequential: the outgoing view fades to a
 * solid content backdrop, `.hidden` lands, and only then is the incoming
 * view released from `.view-enter-pending` to fade in. The two pages never
 * overlap and no transform or inline opacity is written, so rapid or
 * interrupted switches leave no residue behind.
 *
 * `#settings-view` keeps `.hidden` permanently and is displayed purely by
 * `#app.settings-mode`, so `showViewAnimated(…, false)` there only drops the
 * marker without clearing `.hidden`.
 */
export function hideViewAnimated(
  el: Element | null | undefined,
  options: { force?: boolean; immediate?: boolean; onHidden?: () => void } = {},
): void {
  if (!el) return;
  if (!options.force && el.classList.contains("hidden")) return;
  const seq = (_viewSeq.get(el) ?? 0) + 1;
  _viewSeq.set(el, seq);
  _viewExitCancel.get(el)?.();
  _viewExitCancel.delete(el);
  const wasPending = el.classList.contains("view-enter-pending");
  cancelViewEnterWatch(el);
  el.classList.remove("view-enter-pending");

  if (options.immediate || wasPending) {
    // Handing the slot to another view (or hiding a page that never finished
    // becoming visible): drop it in the same tick instead of fading nothing.
    el.classList.remove("view-leaving");
    el.classList.add("hidden");
    options.onHidden?.();
    if (options.immediate) {
      if (!hasLeavingViews()) releasePendingViewEnters();
      syncViewSwapState();
    } else {
      afterViewHidden(el);
    }
    return;
  }

  el.classList.add("view-leaving");
  syncViewSwapState();
  let done = false;
  const finish = (ev?: Event): void => {
    if (done) return;
    if (ev) {
      if (ev.target !== el) return;
      const prop = (ev as TransitionEvent).propertyName;
      if (prop && prop !== "opacity") return;
    }
    if ((_viewSeq.get(el) ?? 0) !== seq) return;
    done = true;
    _viewExitCancel.get(el)?.();
    _viewExitCancel.delete(el);
    el.classList.remove("view-leaving");
    el.classList.add("hidden");
    options.onHidden?.();
    afterViewHidden(el);
  };
  const ms = TransitionHelper.step("--motion-exit", 120);
  const timer = window.setTimeout(() => finish(), ms > 0 ? ms + 40 : 0);
  const onEnd = (ev: Event): void => finish(ev);
  el.addEventListener("transitionend", onEnd);
  _viewExitCancel.set(el, () => {
    window.clearTimeout(timer);
    el.removeEventListener("transitionend", onEnd);
  });
}

export function showViewAnimated(el: Element | null | undefined, removeHidden = true): void {
  if (!el) return;
  const seq = (_viewSeq.get(el) ?? 0) + 1;
  _viewSeq.set(el, seq);
  _viewExitCancel.get(el)?.();
  _viewExitCancel.delete(el);
  cancelViewEnterWatch(el);
  el.classList.remove("view-leaving");
  if (removeHidden) el.classList.remove("hidden");
  el.classList.remove("view-enter-pending");
  if (!el.isConnected) {
    syncViewSwapState();
    return;
  }
  // Hold at opacity 0, flush the style once, and only then fade in. This works
  // for pre-existing views (`#settings-view`) where @starting-style never fires.
  el.classList.add("view-enter-pending");
  void (el as HTMLElement).getBoundingClientRect();
  if (hasLeavingViews()) {
    // The outgoing page's finish() will release this pending entrance.
    syncViewSwapState();
    return;
  }
  window.requestAnimationFrame(() => {
    if ((_viewSeq.get(el) ?? 0) !== seq) return;
    if (!el.classList.contains("view-enter-pending")) return;
    if (hasLeavingViews()) {
      syncViewSwapState();
      return;
    }
    releaseViewEnter(el);
  });
  syncViewSwapState();
}

/** Axis a collapse surface folds along: rows (default) or columns. */
export type CollapseAxis = "block" | "inline";

function prepareCollapse(host: HTMLElement, axis: CollapseAxis): void {
  if (!host.querySelector(":scope > .ea-collapse-inner")) {
    const inner = document.createElement("div");
    inner.className = "ea-collapse-inner";
    while (host.firstChild) inner.appendChild(host.firstChild);
    host.appendChild(inner);
  }
  host.classList.add(axis === "inline" ? "ea-collapse--inline" : "ea-collapse");
}

/** Fold/unfold an expandable surface through the shared `.ea-collapse` scene. */
export function setCollapsed(host: HTMLElement, collapsed: boolean, axis: CollapseAxis = "block"): void {
  if (!host) return;
  prepareCollapse(host, axis);
  host.classList.toggle("is-collapsed", collapsed);
  host.setAttribute("aria-hidden", String(collapsed));
}

/** One value channel kept in lockstep with a width-folding panel (opacity,
 *  horizontal slide distance, or any numeric custom property). */
export interface WidthPanelChannel {
  el: HTMLElement;
  /** CSS property (`opacity` or a custom property consumed by children). */
  property: string;
  /** Optional CSS unit appended to each written value (e.g. `px`). */
  unit?: string;
  /** Destination value for the panel state after the mutation. */
  target: () => number;
}

export interface WidthPanelMotion {
  /** Destination border-box width for the panel state after the mutation. */
  targetWidth: () => number;
  channels: WidthPanelChannel[];
  /** Optional cleanup run when this motion reaches/needs no animation.
   *  Not called when a newer motion cancels it mid-flight. */
  onSettled?: () => void;
}

interface ActiveWidthMotion {
  raf: number;
  channels: WidthPanelChannel[];
}

/** One live width sampler per panel: a newer state change cancels the older
 *  frame loop and hands off from the current frame's channel values. */
const _widthMotions = new WeakMap<HTMLElement, ActiveWidthMotion>();

function readChannel(el: HTMLElement, property: string): number {
  const raw = getComputedStyle(el).getPropertyValue(property);
  const value = parseFloat(raw);
  if (Number.isFinite(value)) return value;
  return property === "opacity" ? 1 : 0;
}

/** Resolve a folding panel's expanded width from its CSS `--panel-expanded-w`
 *  token so layout dimensions stay declared only in the stylesheet. */
export function readPanelExpandedWidth(panel: HTMLElement): number {
  const raw = getComputedStyle(panel).getPropertyValue("--panel-expanded-w");
  const value = parseFloat(raw);
  return Number.isFinite(value) ? value : panel.getBoundingClientRect().width;
}

/**
 * Run one width-folding panel state change while keeping every fade derived
 * from the panel's LIVE measured width on each animation frame.
 *
 * The width itself still travels through the shared CSS transition; opacity and
 * slide channels are never separate transitions. Each frame reads the real
 * rendered width and writes the corresponding value to every channel in the
 * same frame, so a layout/compositor hiccup can never finish the fade/slide
 * before the panel edge arrives. Inline values are removed once the panel
 * reaches its destination, leaving the stylesheet's state rules in charge when
 * idle.
 */
export function animateWidthPanelState(
  panel: HTMLElement,
  mutate: () => void,
  motion: WidthPanelMotion,
): void {
  const { channels } = motion;
  const beforeValues = channels.map((channel) => readChannel(channel.el, channel.property));
  const previous = _widthMotions.get(panel);
  if (previous) {
    cancelAnimationFrame(previous.raf);
    for (const channel of previous.channels) channel.el.style.removeProperty(channel.property);
  }
  const beforeW = panel.getBoundingClientRect().width;
  channels.forEach((channel, i) => {
    channel.el.style.setProperty(channel.property, `${beforeValues[i]}${channel.unit ?? ""}`);
  });
  mutate();

  const targets = channels.map((channel) => channel.target());
  const state: ActiveWidthMotion = { raf: 0, channels };
  const cleanup = (): void => {
    if (_widthMotions.get(panel) === state) _widthMotions.delete(panel);
    for (const channel of channels) channel.el.style.removeProperty(channel.property);
  };

  const targetW = motion.targetWidth();
  if (
    Math.abs(targetW - beforeW) < 0.5
    && targets.every((target, i) => Math.abs(target - beforeValues[i]) < 0.001)
  ) {
    cleanup();
    motion.onSettled?.();
    return;
  }

  const startedAt = performance.now();
  const tick = (): void => {
    if (_widthMotions.get(panel) !== state) return;
    const width = panel.getBoundingClientRect().width;
    const destination = motion.targetWidth();
    const span = destination - beforeW;
    const progress = Math.abs(span) < 0.5
      ? 1
      : Math.max(0, Math.min(1, (width - beforeW) / span));
    channels.forEach((channel, i) => {
      const value = beforeValues[i] + (targets[i] - beforeValues[i]) * progress;
      channel.el.style.setProperty(channel.property, `${value}${channel.unit ?? ""}`);
    });
    const done = Math.abs(width - destination) <= 0.25 || performance.now() - startedAt > 800;
    if (done) {
      cleanup();
      motion.onSettled?.();
      return;
    }
    state.raf = requestAnimationFrame(tick);
  };
  state.raf = requestAnimationFrame(tick);
  _widthMotions.set(panel, state);
}
