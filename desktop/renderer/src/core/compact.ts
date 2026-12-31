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
 * Compact (phone-style) window mode.
 *
 * Single source of truth for whether the app renders its compact layout:
 * `compact_mode = "on"` forces it, `"off"` disables it, and the default
 * `"auto"` follows the window width breakpoint. The resolved state is a
 * root class (`compact-mode` on `<html>` and `<body>`) plus a module flag
 * read by `isCompactMode()`; every page/feature reads this instead of
 * testing window width on its own.
 *
 * Compact navigation is a single-column page stack: the root page is the
 * app sidebar itself (`compact-subpage-open` absent) and tapping an entry
 * pushes the main content area as a full-width subpage
 * (`compact-subpage-open` on `#app`), with `#btn-compact-back` returning
 * to the root page.
 */
import { getState, subscribe } from "./state.js";

export type CompactModeSetting = "auto" | "on" | "off";

/** Window width (CSS px) at or below which "auto" switches to compact layout. */
export const COMPACT_BREAKPOINT_PX = 720;

/** Custom event dispatched on window whenever the resolved compact state flips. */
export const COMPACT_CHANGE_EVENT = "encre-compact-change";

/** Custom event dispatched on window whenever the compact subpage opens/closes. */
export const COMPACT_SUBPAGE_EVENT = "encre-compact-subpage-change";

/** Sidebar entries that open a content subpage in the compact page stack. */
const SUBPAGE_TRIGGER_SELECTOR = [
  ".nav-item[data-view]",
  "#btn-sidebar-automation",
  "#btn-sidebar-agents",
  "#btn-sidebar-market",
  "#btn-sidebar-firmiana",
  ".settings-nav-item",
].join(", ");

let active = false;
let subpageOpen = false;
let initialized = false;
let forcedCompactWindow = false;

/** The persisted compact-mode choice (unknown/missing values fall back to "auto"). */
export function getCompactModeSetting(): CompactModeSetting {
  const raw = getState().settings.compact_mode;
  // Compact mode is paused: its settings toggle is removed, so a legacy
  // persisted "on" must not force the layout/window anymore. Auto follows
  // the window width (and the desktop minimum width keeps it dormant).
  return raw === "off" ? "off" : "auto";
}

/** Whether the app is currently rendering the compact layout. */
export function isCompactMode(): boolean {
  return active;
}

/** Pure resolution rule: explicit on/off wins, "auto" follows the width. */
export function resolveCompactMode(setting: CompactModeSetting, width: number): boolean {
  if (setting === "on") return true;
  if (setting === "off") return false;
  return width <= COMPACT_BREAKPOINT_PX;
}

function setCompactSubpage(open: boolean): void {
  const next = active && open;
  if (next === subpageOpen) return;
  subpageOpen = next;
  document.getElementById("app")?.classList.toggle("compact-subpage-open", next);
  document.getElementById("btn-compact-back")?.classList.toggle("hidden", !next);
  window.dispatchEvent(new CustomEvent(COMPACT_SUBPAGE_EVENT, { detail: { open: next } }));
}

/** Push the content area as the compact subpage (no-op in desktop layout). */
function openCompactSubpage(): void {
  setCompactSubpage(true);
}

/** Pop the compact subpage and return to the sidebar root page. */
export function showCompactRoot(): void {
  setCompactSubpage(false);
}

/**
 * Forced compact mode owns the native window geometry: turning it on resizes
 * the main window to a phone portrait viewport, turning it off restores the
 * saved desktop bounds. "auto" never resizes the window.
 */
function syncForcedCompactWindow(setting: CompactModeSetting): void {
  const want = setting === "on";
  if (want === forcedCompactWindow) return;
  forcedCompactWindow = want;
  const pending = window.electronAPI?.windowSetCompactMode?.(want);
  pending?.catch(() => {});
}

function applyCompactMode(): void {
  const setting = getCompactModeSetting();
  syncForcedCompactWindow(setting);
  const next = resolveCompactMode(setting, window.innerWidth);
  if (next === active) return;
  active = next;
  document.documentElement.classList.toggle("compact-mode", next);
  document.body.classList.toggle("compact-mode", next);
  // Entering compact starts on the sidebar root; leaving drops the page stack.
  setCompactSubpage(false);
  window.dispatchEvent(new CustomEvent(COMPACT_CHANGE_EVENT, { detail: { compact: next } }));
}

function onSidebarClick(e: MouseEvent): void {
  if (!active || subpageOpen) return;
  const target = e.target instanceof Element ? e.target : null;
  if (!target || !target.closest("#sidebar")) return;
  const row = target.closest(".ws-tree-session-item");
  if (row) {
    // Batch selection toggles checkboxes — it never opens a session.
    if ((target as HTMLElement).tagName === "INPUT" || row.querySelector(".session-checkbox")) return;
    openCompactSubpage();
    return;
  }
  // ESD launches a separate child window, not a content subpage.
  if (target.closest("#btn-sidebar-esd")) return;
  if (target.closest(SUBPAGE_TRIGGER_SELECTOR)) openCompactSubpage();
}

/** Install the single compact-mode listener (settings changes + window resize). */
export function initCompactMode(): void {
  if (initialized) return;
  initialized = true;
  applyCompactMode();
  subscribe(applyCompactMode, ["settings"]);
  window.addEventListener("resize", applyCompactMode);
  document.addEventListener("click", onSidebarClick, true);
  document.getElementById("btn-compact-back")?.addEventListener("click", () => showCompactRoot());
  document.getElementById("btn-compact-new-task")?.addEventListener("click", () => {
    // Reuse the real sidebar new-task row as the single new-session trigger;
    // its click also bubbles through onSidebarClick to push the chat subpage.
    document.querySelector<HTMLElement>('#sidebar .nav-item[data-view="chat"]')?.click();
  });
}
