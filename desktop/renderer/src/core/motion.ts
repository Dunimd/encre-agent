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
 * One animation policy for the whole renderer.
 *
 * The Unified Motion block in styles.css owns *how* things move (every
 * animation is declared there, driven by tokens, started by JS toggling a
 * class). This module owns *whether* things move: one runtime level that
 * every surface inherits, so animation behaviour can never fork per view.
 *
 * Levels, exposed as classes on <html>:
 *
 *   - `motion-full` — everything animates (default).
 *   - `motion-lite` — functional feedback (spinners, loaders, progress,
 *     state pulses) keeps running; purely decorative loops (about banner
 *     gradient drifts, glow pulses) stop. Entered on weak hardware and
 *     under sustained main-thread saturation.
 *   - `motion-off`  — every animation and transition collapses to a
 *     near-zero duration (state still updates instantly). Entered ONLY on
 *     the user's `prefers-reduced-motion` setting: runtime load never
 *     reaches it (see `loadCeilingIdx`), because collapsing every
 *     transition under transient boot/stream load made one-shot motions
 *     land as an instant jump — the "everything snapped" glitch.
 *
 * Two orthogonal signals feed the level:
 *
 *   - Static device signals at init (reduced-motion preference, CPU core
 *     count, device memory).
 *   - Runtime load samples pushed by the perf surfaces that already exist:
 *     the long-task observer (app.ts) and the render scheduler's slow-flush
 *     warning. Sustained saturation downgrades one level at a time and
 *     holds the downgrade before re-evaluating, so a single heavy render
 *     never flickers the whole UI into static mode.
 *
 * `setRunningMotion` toggles the separate `streaming` class while a turn is
 * streaming, which gates the chat's decorative loops in CSS without
 * downgrading the rest of the app.
 */

type MotionLevel = "full" | "lite" | "off";

const LEVEL_CLASS: Record<MotionLevel, string> = {
  full: "motion-full",
  lite: "motion-lite",
  off: "motion-off",
};

const LEVEL_ORDER: MotionLevel[] = ["full", "lite", "off"];

/** Load fraction above which the level degrades one step. */
const SATURATED_LOAD = 0.5;
/** Load fraction below which a held downgrade may be released. */
const QUIET_LOAD = 0.1;
/** How long a runtime downgrade stays in force before load is re-read. */
const DOWNGRADE_HOLD_MS = 8_000;
/** Rolling window over which load samples are averaged. */
const WINDOW_MS = 10_000;
/** Re-evaluation cadence while downgrade hold is pending. */
const REEVALUATE_MS = 2_000;

let _baseLevel: MotionLevel = "full";
let _level: MotionLevel = "full";
let _runtimeLevel: MotionLevel = "full";
let _holdUntil = 0;
let _reevaluateTimer = 0;
/** (timestamp, capped ms) samples of main-thread saturation. */
const _samples: Array<[number, number]> = [];
let _streaming = false;

function clampLevel(level: MotionLevel): MotionLevel {
  return LEVEL_ORDER[Math.min(LEVEL_ORDER.indexOf(level), LEVEL_ORDER.indexOf(_baseLevel))];
}

/**
 * Deepest level runtime load may degrade to.
 *
 * `off` is reserved for the user's explicit reduced-motion preference. When
 * load alone drove the level into `off`, every transition in the app —
 * including one-shot folds, panels and the splash — landed as a 0.01ms jump,
 * which reads as a rendering glitch rather than a performance win. Heavy
 * boot or stream load therefore bottoms out at `lite`: decorative loops stop,
 * while functional feedback and layout transitions keep their timing.
 */
function loadCeilingIdx(): number {
  return _baseLevel === "off" ? LEVEL_ORDER.indexOf("off") : LEVEL_ORDER.indexOf("lite");
}

function applyLevel(): void {
  const root = document.documentElement;
  for (const name of Object.values(LEVEL_CLASS)) root.classList.remove(name);
  root.classList.add(LEVEL_CLASS[_level]);
}

function baseLevelFromDevice(): MotionLevel {
  if (typeof window === "undefined" || !window.matchMedia) return "full";
  try {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return "off";
  } catch {
    /* matchMedia unavailable */
  }
  const nav = navigator as Navigator & { deviceMemory?: number };
  const cores = nav.hardwareConcurrency || 0;
  const memory = nav.deviceMemory || 0;
  if ((cores > 0 && cores <= 4) || (memory > 0 && memory <= 4)) return "lite";
  return "full";
}

function loadFraction(now: number): number {
  while (_samples.length > 0 && now - _samples[0][0] > WINDOW_MS) _samples.shift();
  let busy = 0;
  for (const [, ms] of _samples) busy += ms;
  return busy / WINDOW_MS;
}

function reevaluate(): void {
  const now = performance.now();
  const load = loadFraction(now);
  const currentIdx = LEVEL_ORDER.indexOf(_runtimeLevel);
  if (load >= SATURATED_LOAD) {
    // Saturated: drop one step (never below the load ceiling) and hold it, so
    // recovery waits for real quiet instead of thrashing between levels.
    _runtimeLevel = LEVEL_ORDER[Math.min(currentIdx + 1, loadCeilingIdx())];
    _holdUntil = now + DOWNGRADE_HOLD_MS;
  } else if (now >= _holdUntil && load <= QUIET_LOAD && currentIdx > 0) {
    _runtimeLevel = LEVEL_ORDER[currentIdx - 1];
  }
  const next = clampLevel(_runtimeLevel);
  if (next !== _level) {
    _level = next;
    applyLevel();
  }
  if (_holdUntil > now) {
    if (!_reevaluateTimer) {
      _reevaluateTimer = window.setTimeout(() => {
        _reevaluateTimer = 0;
        reevaluate();
      }, REEVALUATE_MS);
    }
  }
}

/**
 * Record main-thread saturation (call from the long-task observer).
 * @param blockedMs Milliseconds the main thread was blocked by the task.
 */
export function noteMotionLoad(blockedMs: number): void {
  if (blockedMs <= 0) return;
  const now = performance.now();
  _samples.push([now, Math.min(blockedMs, 200)]);
  reevaluate();
}

/** Initialise the policy once at boot; safe to call again (no-op). */
export function initMotionPolicy(): void {
  if (document.documentElement.classList.contains("motion-full")
    || document.documentElement.classList.contains("motion-lite")
    || document.documentElement.classList.contains("motion-off")) {
    return;
  }
  _baseLevel = baseLevelFromDevice();
  _runtimeLevel = _baseLevel;
  _level = _baseLevel;
  applyLevel();
}

/**
 * Toggle the streaming gate. Cheap: the class only flips when the value
 * actually changes, so calling it from every chat render costs nothing.
 */
export function setRunningMotion(running: boolean): void {
  if (running === _streaming) return;
  _streaming = running;
  document.documentElement.classList.toggle("streaming", running);
}

/** Shared scroll behavior. `motion-off` users get the native instant jump. */
export function smoothScrollBehavior(): ScrollBehavior {
  return _level === "off" ? "auto" : "smooth";
}

/**
 * Replay the unified content-enter motion on an element that is already
 * visible (the session switch swaps innerHTML in place, so the `:not(.hidden)`
 * CSS rule never fires). Suppressed entirely at `motion-off` — the tape then
 * snaps, which is what a reduced-motion user asked for.
 */
export function playEnterAnim(el: HTMLElement | null | undefined): void {
  if (!el || _level === "off") return;
  el.classList.remove("session-enter");
  void el.offsetWidth;
  el.classList.add("session-enter");
}

/** Read the shared `--motion-enter` (duration + easing) token pair. */
function motionEnterTiming(): { duration: number; easing: string } {
  try {
    const raw = getComputedStyle(document.documentElement)
      .getPropertyValue("--motion-enter").trim();
    const match = raw.match(/^([\d.]+)(ms|s)\s+(.+)$/);
    if (match) {
      const value = Number(match[1]);
      return {
        duration: match[2] === "ms" ? value : value * 1000,
        easing: match[3].trim(),
      };
    }
  } catch {
    /* fall through to the design-system defaults */
  }
  return { duration: 180, easing: "cubic-bezier(0.2, 0.8, 0.2, 1)" };
}

/**
 * FLIP reflow for incrementally inserted list/grid items.
 *
 * Callers record element rects before DOM changes, then call this after the
 * new layout is in place. Existing siblings glide to the space their new slot
 * opened with the same `--motion-enter` curve/duration used everywhere else;
 * entering nodes themselves carry the shared `.ea-list-enter` slide-in class.
 */
export function animateListReflow(before: Map<HTMLElement, { left: number; top: number }>): void {
  if (_level === "off" || before.size === 0) return;
  const timing = motionEnterTiming();
  const moved: Array<{ el: HTMLElement; dx: number; dy: number }> = [];
  for (const [el, prev] of before) {
    if (!el.isConnected) continue;
    // Use layout offsets (transform-independent): a previous slide may still
    // be in flight when the next card arrives, and getBoundingClientRect()
    // would report the mid-animation transformed position as the baseline.
    const dx = prev.left - el.offsetLeft;
    const dy = prev.top - el.offsetTop;
    if (Math.abs(dx) < 0.5 && Math.abs(dy) < 0.5) continue;
    moved.push({ el, dx, dy });
  }
  for (const { el, dx, dy } of moved) {
    for (const running of el.getAnimations()) running.cancel();
    el.animate(
      [
        { transform: `translate3d(${dx}px, ${dy}px, 0)` },
        { transform: "translate3d(0, 0, 0)" },
      ],
      { duration: timing.duration, easing: timing.easing },
    );
  }
}
