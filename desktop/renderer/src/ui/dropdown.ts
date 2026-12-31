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
 * The app's shared "pick one" dropdown.
 *
 * Every dropdown in the desktop UI is built here: `renderDropdownImpl` returns
 * the markup (`.settings-dropdown-wrap` / `-trigger` / `.settings-dropdown` /
 * `.settings-dropdown-item`) and `bindDropdownImpl` wires it after the markup
 * is in the DOM. A feature that needs a dropdown calls these two -- it does
 * not copy the pattern, so every dropdown stays visually and behaviorally
 * identical to the rest of the app.
 *
 * An open menu is registered with the scope host as an EPHEMERAL surface, so
 * switching conversation or panel closes it through the same door as every
 * other popup instead of relying on a caller to remember to sweep `.open`.
 */

import { registerSurface, unregisterSurface } from "../core/scope.js";
import { escapeAttr as esc } from "../core/text.js";
import { DROPDOWN_MAX_H, capDropdownHeight } from "./context-menu.js";

export interface DropdownOption {
  id: string;
  label: string;
  /** Icon URL, shown before the label. */
  icon?: string;
  /** Inline SVG / lucide placeholder icon (trusted internal callers), used
   *  when the caller already owns a vector icon instead of an image URL. */
  iconHtml?: string;
  /** Short explanation shown to the right of the label, dimmed — the same
   *  slot the automation model picker uses for the provider name. */
  hint?: string;
}

const iconImg = (src: string): string =>
  `<img class="settings-dropdown-item-icon" src="${esc(src)}" alt="" draggable="false" />`;

/**
 * Inner markup of one dropdown option: optional icon, the main label, and an
 * optional trailing hint.  Both the menu rows and the closed trigger render
 * through this single shape, so every hint-bearing dropdown — a model name
 * with its provider, a workspace name with its directory — reads identically
 * in either place: label on the left, dimmed hint pushed to the right and
 * ellipsized when it runs out of room.  (The composer's model switcher does
 * not use this dropdown; it keeps its own mention-dropdown markup.)
 */
function optionContentHtml(o: Pick<DropdownOption, "label" | "icon" | "iconHtml" | "hint">): string {
  const icon = o.iconHtml
    ? `<span class="settings-dropdown-item-glyph">${o.iconHtml}</span>`
    : o.icon ? iconImg(o.icon) : "";
  return `${icon}<span class="settings-dropdown-item-label">${esc(o.label)}</span>${o.hint ? `<span class="settings-dropdown-item-hint">${esc(o.hint)}</span>` : ""}`;
}

/**
 * Visual variant of a dropdown trigger.
 *
 * - `default` — the boxed settings dropdown surface with its up/down chevron.
 * - `input-selector` — the borderless, chevron-less fork used for compact
 *   inline pickers (the composer's model switcher, the settings → Worktrees
 *   workspace picker).  It shares the dropdown's markup / binding / placement
 *   pipeline and only swaps the trigger surface via this variant, so every
 *   use of the fork renders the exact same classes and structure instead of a
 *   caller patching a rendered trigger or styling its container.
 * - `ribbon` — compact toolbar variant for the Office ribbon (same markup,
 *   binding, placement and Fluent Acrylic menu; only the trigger is sized down).
 */
export type DropdownVariant = "default" | "input-selector" | "ribbon";

/** The trigger's class list for a variant — single source for the variant hook. */
function triggerClass(variant: DropdownVariant): string {
  if (variant === "input-selector") return "settings-dropdown-trigger input-selector";
  if (variant === "ribbon") return "settings-dropdown-trigger ribbon";
  return "settings-dropdown-trigger";
}

export function renderDropdownImpl(this: any, id: string, options: DropdownOption[], currentId: string, onChange: (val: string) => void, data?: Record<string, string>, variant: DropdownVariant = "default"): string {
  void onChange;
  const isInputVariant = variant === "input-selector";
  // Extra data-* attributes on the wrap (the plugin settings rows hang their
  // storage key there so bindRows can wire the widget after insertion).
  const attrs = data
    ? Object.entries(data).map(([k, v]) => ` data-${k}="${esc(v)}"`).join("")
    : "";
  const current = options.find(o => o.id === currentId);
  // The trailing hint is a `span` (never textContent) so a caller repainting
  // the trigger with `textContent = label` cannot wipe it.
  const items = options.map(o =>
    `<div class="settings-dropdown-item${o.id === currentId ? " selected" : ""}" data-value="${esc(o.id)}" data-label="${esc(o.label)}"${o.icon ? ` data-icon="${esc(o.icon)}"` : ""}>${optionContentHtml(o)}</div>`
  ).join("");
  if (!current) {
    return `
      <div class="settings-dropdown-wrap" id="${id}-wrap"${attrs}>
        <button class="${triggerClass(variant)}" id="${id}-trigger" type="button" disabled>
          <span${isInputVariant ? ' class="input-selector-label"' : ""}>—</span>
        </button>
        <div class="settings-dropdown" id="${id}-dropdown"></div>
      </div>`;
  }
  const curHtml = optionContentHtml(current);
  // The input-selector variant carries no chevron: the up/down arrow belongs
  // to the default dropdown trigger only, and the variant's outer label span
  // uses the shared `.input-selector-label` class.  Only the trailing hint
  // truncates; the primary label always renders in full.
  const chevron = isInputVariant
    ? ""
    : `\n        <i data-lucide="chevron-down" class="lucide settings-dropdown-chevron"></i>`;
  return `
    <div class="settings-dropdown-wrap" id="${id}-wrap"${attrs}>
      <button class="${triggerClass(variant)}" id="${id}-trigger" type="button">
        <span${isInputVariant ? ' class="input-selector-label"' : ""}>${curHtml}</span>${chevron}
      </button>
      <div class="settings-dropdown" id="${id}-dropdown">${items}</div>
    </div>`;
}

/** Show one menu and hand it to the scope host as an ephemeral popup. */
function openMenu(menu: HTMLElement): void {
  menu.classList.add("open");
  registerSurface(menu, {
    scope: "ephemeral",
    onClose: () => menu.classList.remove("open"),
  });
}

/** Hide a menu and release it from the host. */
function closeMenu(menu: HTMLElement): void {
  unregisterSurface(menu);
  menu.classList.remove("open");
}

/** Hide every open menu (only one is ever open, but re-renders can strand one). */
function closeAllMenus(): void {
  document.querySelectorAll<HTMLElement>(".settings-dropdown.open").forEach(closeMenu);
}

// One capture-phase listener for the whole app: a click anywhere outside the
// open option list closes it. Installed on the first bound dropdown, so a
// re-render never stacks listeners.
let outsideClickBound = false;
function bindOutsideClickClose(): void {
  if (outsideClickBound) return;
  outsideClickBound = true;
  document.addEventListener("click", (e) => {
    const target = e.target as HTMLElement | null;
    // A body-portaled menu (review "..." menu / submenu flyout) no longer has
    // a `.settings-dropdown-wrap` ancestor; clicks inside the menu surface
    // itself are handled by its own item listeners, never an outside click.
    if (target?.closest(".settings-dropdown-wrap, .settings-dropdown, .settings-color-picker-panel")) return;
    closeAllMenus();
  }, true);
}

/** The box a menu may actually paint into: the window, narrowed by every
 *  clipping ancestor between the menu and the root.  A panel editor's dialog
 *  body is a scroll track, and the menu is an in-wrap absolute child of it --
 *  measuring the window alone would "place" the menu into a region that never
 *  gets painted, which is what made the bottom rows of the assist cards look
 *  like their dropdowns had left the app.  Both axes are narrowed so a menu
 *  centred on its trigger can still be kept inside the visible band. */
function paintBand(el: HTMLElement): { left: number; right: number; top: number; bottom: number } {
  let left = 0;
  let right = window.innerWidth;
  let top = 0;
  let bottom = window.innerHeight;
  // A viewport-fixed menu paints outside every scroll container (the Office
  // ribbon uses this so its toolbars can keep horizontal scrolling without
  // clipping the menus): the window is the true band.
  if (getComputedStyle(el).position === "fixed") return { left, right, top, bottom };
  let node: HTMLElement | null = el.parentElement;
  while (node && node !== document.documentElement) {
    const cs = getComputedStyle(node);
    const clipX = cs.overflowX !== "visible";
    const clipY = cs.overflowY !== "visible";
    if (clipX || clipY) {
      const r = node.getBoundingClientRect();
      if (clipX) {
        if (r.left > left) left = r.left;
        if (r.right < right) right = r.right;
      }
      if (clipY) {
        if (r.top > top) top = r.top;
        if (r.bottom < bottom) bottom = r.bottom;
      }
    }
    node = node.parentElement;
  }
  return { left, right, top, bottom };
}

/**
 * Real-time placement for every menu — the shared dropdown, the input-area
 * model-picker variant, the color picker panel and plugin dropdowns alike.
 *
 * Horizontally the menu is CENTRED on its trigger (never aligned to the
 * trigger's left/right edge) and clamped into the paint band, so a menu that
 * is wider than the space beside the trigger slides inward instead of being
 * cut off at the window or a clipping ancestor.  Vertically it keeps the
 * unified anchor: grow downward unless the room under the trigger cannot hold
 * it and the space above is larger, then flip above; the height is capped to
 * the chosen side so a long list scrolls instead of painting off-screen.
 *
 * Call it whenever the menu opens, its content changes size, or the window
 * resizes / a container scrolls (open `.settings-dropdown` menus are
 * re-placed automatically by the observer at the bottom of this module). */
export function placeDropdown(dropdown: HTMLElement, trigger: HTMLElement): void {
  const gap = 4;
  const edge = 8;
  dropdown.classList.remove("settings-dropdown--up");
  dropdown.style.removeProperty("--dd-max-h");
  // Every menu reuses the one shared capacity (8 rows = 280px) from
  // capDropdownHeight; custom CSS may override --dd-cap-h when needed.
  const computedCap = parseFloat(getComputedStyle(dropdown).getPropertyValue("--dd-cap-h"));
  const cap = Number.isFinite(computedCap) && computedCap > 0 ? computedCap : DROPDOWN_MAX_H;
  if (!dropdown.style.getPropertyValue("--dd-cap-h")) capDropdownHeight(dropdown);

  const rect = trigger.getBoundingClientRect();
  const band = paintBand(dropdown);
  const below = band.bottom - rect.bottom - gap - edge;
  const above = rect.top - band.top - gap - edge;
  // Measured now that the menu is displayed: its natural (capped) height.
  const wanted = Math.min(cap, dropdown.offsetHeight);

  const up = !(below >= wanted || above <= below);
  const room = up ? above : below;
  const limit = Math.max(80, Math.min(cap, Math.floor(room)));
  dropdown.style.setProperty("--dd-max-h", `${limit}px`);
  if (up) dropdown.classList.add("settings-dropdown--up");

  // Horizontal axis: centre on the trigger, then clamp to the band.
  const menuW = dropdown.offsetWidth;
  const menuH = dropdown.offsetHeight;
  const centered = rect.left + rect.width / 2 - menuW / 2;
  const minLeft = band.left + edge;
  const maxLeft = band.right - menuW - edge;
  const left = maxLeft <= minLeft ? minLeft : Math.min(Math.max(centered, minLeft), maxLeft);

  // Vertical axis: unified anchor below/above, plus a final safety clamp for
  // menus whose height is content-driven (the model picker caps its list, not
  // the menu itself), so they can never land outside the band.
  const anchoredTop = up ? rect.top - gap - menuH : rect.bottom + gap;
  const targetTop = Math.max(band.top + edge, Math.min(anchoredTop, band.bottom - menuH - edge));

  // Write the result in the offsetParent's coordinate space.  offsetParent is
  // the element's containing block (positioned wrap, transformed panel,
  // body), and explicit left/top override any stylesheet inset-inline-* /
  // top / bottom fallback anchors.  Reading offsetParent's padding-box origin
  // (not the menu's own rect) keeps the math independent of the enter
  // animation's transform on the menu.
  const cb = dropdown.offsetParent as HTMLElement | null;
  const cbRect = cb ? cb.getBoundingClientRect() : { left: 0, top: 0 };
  const cbLeft = cbRect.left + (cb ? cb.clientLeft : 0);
  const cbTop = cbRect.top + (cb ? cb.clientTop : 0);
  const s = dropdown.style;
  s.right = "auto";
  s.bottom = "auto";
  s.left = `${Math.round(left - cbLeft)}px`;
  s.top = `${Math.round(targetTop - cbTop)}px`;
}

export function bindDropdownImpl(this: any, id: string, onChange: (val: string) => void, root?: ParentNode): void {
  // `root` lets a caller bind a fresh, not-yet-mounted dropdown (its ids are
  // not reachable via document.getElementById until it is appended).
  const scope: ParentNode = root ?? document;
  const find = (suffix: string) =>
    scope.querySelector<HTMLElement>(`#${id}-${suffix}`) ?? document.getElementById(`${id}-${suffix}`);
  const wrap = find("wrap");
  const trigger = find("trigger");
  const dropdown = find("dropdown");
  if (!wrap || !trigger || !dropdown) return;
  if (wrap.classList.contains("is-disabled")) return;
  bindOutsideClickClose();

  // Inside a panel editor the menu is still an in-wrap absolute child (same
  // unified anchoring as everywhere else: directly BELOW the trigger, aligned
  // to it).  The scroll track just closes the menu, mirroring the menu
  // moving with its content; closing also works via item clicks and the
  // global click-outside handler (the menu stays a DOM child of the wrap).
  const editorBody = wrap.closest(".panel-editor .dialog-body");
  if (editorBody) {
    editorBody.addEventListener("scroll", () => closeMenu(dropdown), { passive: true });
  }

  trigger.addEventListener("click", (e) => {
    e.stopPropagation();
    const isOpen = dropdown.classList.contains("open");
    // Close all other dropdowns
    closeAllMenus();
    if (!isOpen) {
      // Open first, then measure: the menu has to be displayed for its real
      // height to be known, and the flip happens in the same frame as the
      // enter animation starts, so there is no visible jump.
      openMenu(dropdown);
      placeDropdown(dropdown, trigger);
    }
  });

  dropdown.querySelectorAll(".settings-dropdown-item").forEach((item) => {
    item.addEventListener("click", (e) => {
      e.stopPropagation();
      const el = item as HTMLElement;
      const val = el.getAttribute("data-value") || "";
      // The option's own label, not the row's text: a row may carry markup
      // (an icon) that must not end up inside the closed trigger.
      const label = el.getAttribute("data-label") ?? el.textContent ?? "";
      const icon = el.getAttribute("data-icon") || "";
      // The hint is a real span (not textContent), so copying it keeps the
      // dimmed explanation readable in the closed trigger too.
      const hintEl = el.querySelector(".settings-dropdown-item-hint");
      const span = trigger.querySelector("span");
      if (span) {
        span.innerHTML = (icon ? iconImg(icon) : "")
          + `<span class="settings-dropdown-item-label">${esc(label)}</span>`
          + (hintEl ? hintEl.outerHTML : "");
      }
      closeMenu(dropdown);
      dropdown.querySelectorAll(".settings-dropdown-item").forEach((other) => other.classList.remove("selected"));
      el.classList.add("selected");
      // A native <select> raises `change`; this control only called the
      // callback, so every ancestor that listens for `change` (an instant-save
      // editor card re-snapshots its dirty baseline on it) stayed blind and
      // the card asked about changes that were already persisted.
      wrap.dispatchEvent(new CustomEvent("change", { bubbles: true }));
      onChange(val);
    });
  });
}

// ── Real-time placement for every dropdown ──────────────────────────────────
// Not every `.settings-dropdown` opens through bindDropdownImpl: the session
// panel menus, the automation pickers, the permission picker and plugin
// dropdowns toggle `.open` themselves.  One observer watches that class so
// ALL of them — plus the color picker panel — go through the same real-time
// centring in placeDropdown, and a resize / scroll recomputes every open menu
// so it follows its trigger and stays inside the paint band.

/** Locate the trigger that owns an open menu. */
function findTrigger(menu: HTMLElement): HTMLElement | null {
  const wrap = menu.closest<HTMLElement>(
    ".settings-dropdown-wrap, .settings-color-picker-wrap, .automation-create-wrap",
  );
  if (!wrap) return null;
  const explicit = wrap.querySelector<HTMLElement>(
    ".settings-dropdown-trigger, .settings-color-picker-trigger, #automation-create-btn",
  );
  if (explicit) return explicit;
  // Custom triggers inside the wrap (icon buttons in the library panel): the
  // menu's `-dropdown` id names its trigger (`-trigger`), or the wrap's first
  // button is the trigger.
  const named = menu.id.replace(/-dropdown$/, "-trigger");
  if (named && named !== menu.id) {
    const byId = document.getElementById(named);
    if (byId && wrap.contains(byId)) return byId;
  }
  return wrap.querySelector<HTMLElement>("button");
}

const MENU_SELECTOR = ".settings-dropdown, .settings-color-picker-panel";
const OPEN_MENU_SELECTOR = ".settings-dropdown.open, .settings-color-picker-panel.open";
let _placing = false;
let _placementObserver: MutationObserver | null = null;

function placeOpenMenu(menu: HTMLElement): void {
  if (_placing) return;
  const trigger = findTrigger(menu);
  if (!trigger) return;
  _placing = true;
  try {
    placeDropdown(menu, trigger);
  } finally {
    _placing = false;
  }
}

/** Re-place every open menu on the next animation frame. */
let _replaceRaf = 0;
function scheduleReplaceOpenMenus(): void {
  if (_replaceRaf) return;
  if (!document.querySelector(OPEN_MENU_SELECTOR)) return;
  _replaceRaf = requestAnimationFrame(() => {
    _replaceRaf = 0;
    document.querySelectorAll<HTMLElement>(OPEN_MENU_SELECTOR).forEach(placeOpenMenu);
  });
}

function installAutoPlacement(): void {
  if (_placementObserver || typeof MutationObserver === "undefined") return;
  _placementObserver = new MutationObserver((records) => {
    for (const rec of records) {
      if (rec.type !== "attributes" || rec.attributeName !== "class") continue;
      const el = rec.target;
      if (!(el instanceof HTMLElement)) continue;
      if (!el.matches(MENU_SELECTOR) || !el.classList.contains("open")) continue;
      // Only the closed → open edge places the menu: placeDropdown itself
      // toggles `settings-dropdown--up`, which must not re-enter this handler.
      if ((rec.oldValue || "").split(/\s+/).includes("open")) continue;
      placeOpenMenu(el);
    }
  });
  _placementObserver.observe(document.documentElement, {
    subtree: true,
    attributes: true,
    attributeFilter: ["class"],
    attributeOldValue: true,
  });
  window.addEventListener("resize", scheduleReplaceOpenMenus);
  document.addEventListener("scroll", scheduleReplaceOpenMenus, true);
}

if (typeof document !== "undefined") installAutoPlacement();
