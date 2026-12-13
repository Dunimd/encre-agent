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

// ─────────────────────────────────────────────────────────────────────────────
// Surface lifecycle — one JS entry point for UI motion.
//
// The renderer owns one motion scale (`design-system.css`) and one pair of
// keyframes (`ea-motion-in` / `ea-motion-out`). This module only orchestrates
// the show/hide *sequence*; it never defines a duration, curve or keyframe:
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

/** Fallback for a missing exit event (reduced-motion, detached nodes). */
function exitFallbackMs(): number {
  if (document.documentElement.classList.contains("motion-off")) return 0;
  return Math.max(
    TransitionHelper.step("--motion-exit", 120),
    TransitionHelper.step("--duration-slow", 280),
  ) + 80;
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
  let done = false;
  const finish = (ev?: Event): void => {
    if (done) return;
    if (ev && ev.target !== el) return; // a child element's event bubbled up
    done = true;
    el.removeEventListener("animationend", finish);
    el.removeEventListener("transitionend", finish);
    window.clearTimeout(timer);
    if ((_hideSeq.get(el) ?? 0) !== seq) return; // a newer hide took over
    el.classList.remove("closing");
  };
  const timer = window.setTimeout(finish, exitFallbackMs());
  el.addEventListener("animationend", finish);
  el.addEventListener("transitionend", finish);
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
  let done = false;
  const finish = (ev?: Event): void => {
    if (done) return;
    if (ev && ev.target !== el) return;
    done = true;
    el.removeEventListener("animationend", finish);
    el.removeEventListener("transitionend", finish);
    window.clearTimeout(timer);
    el.remove();
    onRemoved?.();
  };
  const timer = window.setTimeout(finish, exitFallbackMs());
  el.addEventListener("animationend", finish);
  el.addEventListener("transitionend", finish);
}

/**
 * Show/hide a whole-slot sub-view (`#settings-view`, `#child-view`, …).
 *
 * Enter and exit are both one opacity-only fade owned by CSS
 * (`--motion-enter` / `--motion-exit`). `.view-leaving` lifts the outgoing
 * view out of flow for the fade, then `.hidden` is applied. No transform is
 * involved: animating a full-slot panel's geometry relayouts the shell every
 * frame, which is the visible hitch users read as "the switch stutters".
 *
 * `#settings-view` keeps `.hidden` permanently and is displayed purely by
 * `#app.settings-mode`, so `showViewAnimated(…, false)` there only drops the
 * marker without clearing `.hidden`.
 */
export function hideViewAnimated(
  el: Element | null | undefined,
  options: { force?: boolean; onHidden?: () => void } = {},
): void {
  if (!el) return;
  if (!options.force && el.classList.contains("hidden")) return;
  const seq = (_viewSeq.get(el) ?? 0) + 1;
  _viewSeq.set(el, seq);
  el.classList.add("view-leaving");
  let done = false;
  const finish = (ev?: Event): void => {
    if (done) return;
    if (ev && ev.target !== el) return;
    if ((_viewSeq.get(el) ?? 0) !== seq) return;
    done = true;
    el.removeEventListener("transitionend", finish);
    window.clearTimeout(timer);
    el.classList.remove("view-leaving");
    el.classList.add("hidden");
    options.onHidden?.();
  };
  const ms = TransitionHelper.step("--motion-exit", 120);
  const timer = window.setTimeout(finish, ms > 0 ? ms + 40 : 0);
  el.addEventListener("transitionend", finish);
}

export function showViewAnimated(el: Element | null | undefined, removeHidden = true): void {
  if (!el) return;
  _viewSeq.set(el, (_viewSeq.get(el) ?? 0) + 1);
  el.classList.remove("view-leaving");
  if (removeHidden) el.classList.remove("hidden");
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
