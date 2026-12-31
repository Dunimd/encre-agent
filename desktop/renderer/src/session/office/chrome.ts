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
 * Shared Fluent 2 / Office 2026 chrome primitives for the three Office apps.
 *
 * Every app (Word / Excel / Slides) composes the same building blocks defined
 * here, so the three windows read as one product family:
 *
 *   - `buildQuickActions` — undo / redo / save / reveal buttons docked at the
 *                        right end of the ribbon tab row (there is no separate
 *                        title bar: the session tab strip already owns the
 *                        file name);
 *   - `buildRibbon`    — a tab strip with collapsible command pages. Controls
 *                        are declarative (big button, compact button, icon
 *                        toggle, select, colour palette, dropdown menu) and
 *                        their enabled/active state is re-evaluated through
 *                        `refresh()` after every command;
 *   - `buildStatusBar` — stats + selection readout on the left, zoom group on
 *                        the right, optional slide pager first;
 *   - `buildFindBar`   — shared search field with match counter and stepper;
 *   - `createTextFinder` / `createHighlightFinder` — non-destructive find
 *                        built on the CSS Custom Highlight API, so searching
 *                        never mutates editable DOM;
 *   - `openPopover`    — anchored floating panel (colour palettes, dropdown
 *                        menus, table pickers) using the shared motion tokens;
 *   - base64 helpers and the preload bridge slice used for saving.
 */

import { lucideIcon } from "../../ui/primitives.js";
import { safeCreateIcons } from "../../core/ui_boundary.js";
import { bindDropdownImpl, renderDropdownImpl } from "../../ui/dropdown.js";
import { DEFAULT_COLOR, bindColorPickerImpl, normalizeHex, renderColorPickerImpl } from "../../ui/color-picker.js";
import { t } from "../../features/i18n.js";

/* ── Shell bridge slice ───────────────────────────────────────────── */

/**
 * The slice of the preload bridge the Office apps use. Declared locally so
 * the viewer keeps working where the bridge is absent (saving then reports a
 * failure instead of throwing).
 */
export interface OfficeShellBridge {
  readFileBase64?: (path: string) => Promise<{ data?: string } | null>;
  writeFileBase64?: (path: string, data: string) => Promise<boolean>;
  writeFile?: (path: string, data: string) => Promise<boolean>;
  revealPath?: (path: string) => Promise<unknown>;
}

export function shellBridge(): OfficeShellBridge | null {
  return (window as unknown as { electronAPI?: OfficeShellBridge }).electronAPI ?? null;
}

/** Base64 of a byte array, chunked so large packages never blow the stack. */
export function bytesToBase64(bytes: Uint8Array): string {
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode.apply(null, Array.from(bytes.subarray(i, i + chunk)) as unknown as number[]);
  }
  return btoa(binary);
}

/* ── Small DOM helpers ────────────────────────────────────────────── */

export function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className?: string,
  text?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

export function iconBtn(icon: string, title: string, className = "si-office-tbtn"): HTMLButtonElement {
  const b = el("button", className);
  b.type = "button";
  b.title = title;
  b.setAttribute("aria-label", title);
  b.innerHTML = lucideIcon(icon);
  return b;
}

/* ── Popover (anchored floating panel) ────────────────────────────── */

let activePopoverClose: (() => void) | null = null;

export function closeActivePopover(): void {
  activePopoverClose?.();
}

/**
 * Open a floating panel anchored below `anchor`. Only one popover exists at
 * a time; outside pointer-down, Escape, resize and scroll all dismiss it.
 */
export function openPopover(
  anchor: HTMLElement,
  build: (close: () => void) => HTMLElement,
  className = "",
): () => void {
  closeActivePopover();
  const pop = el("div", `si-office-popover${className ? ` ${className}` : ""}`);
  const close = () => {
    if (!pop.isConnected) return;
    document.removeEventListener("pointerdown", onDown, true);
    document.removeEventListener("keydown", onKey, true);
    window.removeEventListener("resize", close);
    document.removeEventListener("scroll", onScroll, true);
    pop.remove();
    if (activePopoverClose === close) activePopoverClose = null;
  };
  const onDown = (e: PointerEvent) => {
    const target = e.target as Node | null;
    if (target && (pop.contains(target) || anchor.contains(target))) return;
    close();
  };
  const onKey = (e: KeyboardEvent) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      close();
    }
  };
  const onScroll = (e: Event) => {
    if (e.target instanceof Node && pop.contains(e.target)) return;
    close();
  };
  pop.appendChild(build(close));
  document.body.appendChild(pop);
  safeCreateIcons(pop);
  const rect = anchor.getBoundingClientRect();
  const pw = pop.offsetWidth;
  const ph = pop.offsetHeight;
  let left = rect.left;
  if (left + pw > window.innerWidth - 8) left = Math.max(8, rect.right - pw);
  let top = rect.bottom + 4;
  if (top + ph > window.innerHeight - 8) top = Math.max(8, rect.top - ph - 4);
  pop.style.left = `${Math.round(left)}px`;
  pop.style.top = `${Math.round(top)}px`;
  document.addEventListener("pointerdown", onDown, true);
  document.addEventListener("keydown", onKey, true);
  window.addEventListener("resize", close);
  document.addEventListener("scroll", onScroll, true);
  activePopoverClose = close;
  return close;
}

/* ── Quick actions (right end of the ribbon tab row) ──────────────── */

export interface QuickActionsController {
  el: HTMLElement;
  setDirty(dirty: boolean): void;
  /** Show/hide save/undo/redo (read-only formats keep only reveal). */
  setEditable(editable: boolean): void;
  bind(opts: {
    undo?: () => void;
    redo?: () => void;
    save?: () => void | Promise<void>;
    reveal?: () => void;
  }): void;
  /** Register the undo/redo availability predicates. */
  setHistory(canUndo?: () => boolean, canRedo?: () => boolean): void;
  /** Re-evaluate undo/redo availability. */
  refresh(): void;
}

/**
 * Office-style quick access actions: no separate title bar, the buttons sit
 * at the right end of the tab row (undo · redo · save · reveal in folder).
 */
export function buildQuickActions(opts: { hasReveal?: boolean } = {}): QuickActionsController {
  const bar = el("div", "si-office-quick");
  const undo = iconBtn("undo-2", t("sessionInner.office.undo"), "si-office-tbtn si-office-quick-btn");
  const redo = iconBtn("redo-2", t("sessionInner.office.redo"), "si-office-tbtn si-office-quick-btn");
  const save = iconBtn("save", t("sessionInner.office.save"), "si-office-tbtn si-office-quick-btn si-office-quick-save");
  const sep = el("span", "si-office-quick-sep");
  const reveal = iconBtn("folder-open", t("sessionInner.office.reveal"), "si-office-tbtn si-office-quick-btn");
  reveal.hidden = !opts.hasReveal;
  bar.appendChild(undo);
  bar.appendChild(redo);
  bar.appendChild(save);
  bar.appendChild(sep);
  bar.appendChild(reveal);

  let dirty = false;
  let editable = true;
  let undoFn: (() => void) | undefined;
  let redoFn: (() => void) | undefined;
  let saveFn: (() => void | Promise<void>) | undefined;
  let revealFn: (() => void) | undefined;
  let canUndoFn: (() => boolean) | undefined;
  let canRedoFn: (() => boolean) | undefined;

  const sync = () => {
    save.classList.toggle("is-dirty", dirty);
    save.hidden = !editable;
    sep.hidden = !editable || reveal.hidden;
    undo.hidden = !editable;
    redo.hidden = !editable;
    undo.disabled = !editable || !(canUndoFn ? canUndoFn() : !!undoFn);
    redo.disabled = !editable || !(canRedoFn ? canRedoFn() : !!redoFn);
  };

  undo.addEventListener("click", () => undoFn?.());
  redo.addEventListener("click", () => redoFn?.());
  save.addEventListener("click", () => void saveFn?.());
  reveal.addEventListener("click", () => revealFn?.());

  const ctrl: QuickActionsController = {
    el: bar,
    setDirty: (v) => {
      dirty = v;
      sync();
    },
    setEditable: (v) => {
      editable = v;
      if (!v) dirty = false;
      sync();
    },
    bind: (b) => {
      undoFn = b.undo;
      redoFn = b.redo;
      saveFn = b.save;
      revealFn = b.reveal;
      sync();
    },
    setHistory: (canUndo, canRedo) => {
      canUndoFn = canUndo;
      canRedoFn = canRedo;
      sync();
    },
    refresh: sync,
  };
  sync();
  return ctrl;
}
/* ── Ribbon ───────────────────────────────────────────────────────── */

interface ControlBase {
  /** Stable key used by `refresh()` to look up a control. */
  key?: string;
  title?: string;
}

export interface RibbonBig extends ControlBase {
  type: "big";
  icon: string;
  label: string;
  onClick: (ev: MouseEvent) => void;
  active?: () => boolean;
  disabled?: () => boolean;
}

export interface RibbonSmall extends ControlBase {
  type: "small";
  icon: string;
  /** Visible label; omit for an icon-only compact toggle inside a row. */
  label?: string;
  onClick: (ev: MouseEvent) => void;
  active?: () => boolean;
  disabled?: () => boolean;
}

export interface RibbonSelect extends ControlBase {
  type: "select";
  width?: number;
  value: () => string;
  options: Array<{ value: string; label: string }>;
  onChange: (value: string) => void;
  disabled?: () => boolean;
}

export interface RibbonColor extends ControlBase {
  type: "color";
  icon: string;
  label: string;
  /** Icon-only compact button (swatch bar + caret, tooltip carries the name). */
  compact?: boolean;
  /** Current colour (hex or "" for automatic); shown on the swatch bar. */
  value?: () => string;
  /** Swatches; an entry with value "" clears the colour. */
  colors: Array<{ value: string; label: string }>;
  onPick: (value: string) => void;
  disabled?: () => boolean;
}

export interface RibbonMenu extends ControlBase {
  type: "menu";
  icon: string;
  label: string;
  /** Current value; its item label is shown on the face of the button. */
  value: () => string;
  items: Array<{ value: string; label: string }>;
  onPick: (value: string) => void;
  disabled?: () => boolean;
}

export interface RibbonRow {
  type: "row";
  items: Array<RibbonSmall | RibbonSelect | RibbonColor | RibbonMenu>;
}

export interface RibbonColumn {
  type: "column";
  items: Array<RibbonSmall | RibbonRow | RibbonSelect | RibbonColor | RibbonMenu>;
}

export interface RibbonGroupSpec {
  caption: string;
  /** Optional lucide icon for the compact (narrow-ribbon) group face. */
  icon?: string;
  /** Optional face label for the compact group when the group has no big
   *  command (e.g. the Editing group shows its first command "查找"). */
  compactLabel?: string;
  items: Array<RibbonBig | RibbonColumn>;
}

export interface RibbonPageSpec {
  id: string;
  label: string;
  groups: RibbonGroupSpec[];
}

export interface RibbonController {
  el: HTMLElement;
  select(id: string): void;
  activeId(): string;
  refresh(): void;
  toggleCollapse(): void;
}

let officeDropdownSeq = 0;

/**
 * Ribbon select / menu controls reuse the app's shared dropdown (markup,
 * binding, placement, Fluent Acrylic menu) through its `ribbon` trigger variant.
 */
function buildRibbonDropdown(opts: {
  title?: string;
  width?: number;
  options: Array<{ value: string; label: string; iconHtml?: string }>;
  current: () => string;
  onPick: (value: string) => void;
  /** Shared dropdown trigger variant; compact ribbon groups use the
   *  model-selector (`input-selector`) variant instead of the boxed trigger. */
  variant?: "ribbon" | "input-selector";
  /** Fixed face (compact group dropdowns show a representative command with
   *  its icon instead of the last picked action); the menu still lists all
   *  actions. */
  faceLabel?: string;
  faceIconHtml?: string;
}): { wrap: HTMLElement; syncValue: (value: string) => void } {
  const id = `si-office-dd-${++officeDropdownSeq}`;
  const holder = el("div");
  holder.innerHTML = renderDropdownImpl(
    id,
    opts.options.map((o) => ({ id: o.value, label: o.label, iconHtml: o.iconHtml })),
    opts.current(),
    () => {},
    undefined,
    opts.variant ?? "ribbon",
  );
  const wrap = holder.firstElementChild as HTMLElement;
  wrap.classList.add("si-office-rdd");
  if (opts.width) wrap.style.width = `${opts.width}px`;
  const trigger = wrap.querySelector(".settings-dropdown-trigger") as HTMLButtonElement;
  if (opts.title) {
    trigger.title = opts.title;
    trigger.setAttribute("aria-label", opts.title);
  }
  safeCreateIcons(trigger);
  const faceSpan = trigger.querySelector(":scope > span") as HTMLElement | null;
  const labelSpan = trigger.querySelector(".settings-dropdown-item-label");
  const dropdown = wrap.querySelector(`#${id}-dropdown`) as HTMLElement | null;
  safeCreateIcons(dropdown);
  const setFaceLabel = (label: string) => {
    if (!faceSpan) return;
    const iconHtml = opts.faceIconHtml ?? opts.options[0]?.iconHtml ?? "";
    faceSpan.innerHTML = `<span class="si-office-face-icon">${iconHtml}</span><span class="si-office-face-label"><span class="settings-dropdown-item-label"></span></span>`;
    const inner = faceSpan.querySelector(".settings-dropdown-item-label") as HTMLElement | null;
    if (inner) inner.textContent = label;
    safeCreateIcons(faceSpan);
  };
  const syncValue = (value: string) => {
    if (opts.faceLabel !== undefined) {
      setFaceLabel(opts.faceLabel);
      dropdown?.querySelectorAll<HTMLElement>(".settings-dropdown-item").forEach((item) => {
        item.classList.remove("selected");
      });
      return;
    }
    const cur = opts.options.find((o) => o.value === value) ?? opts.options[0];
    if (!cur) return;
    if (labelSpan && labelSpan.textContent !== cur.label) labelSpan.textContent = cur.label;
    dropdown?.querySelectorAll<HTMLElement>(".settings-dropdown-item").forEach((item) => {
      item.classList.toggle("selected", item.dataset.value === cur.value);
    });
  };
  if (opts.faceLabel !== undefined) syncValue(opts.current());
  // After an action runs, restore a fixed face (and the picked label for
  // normal selects/menus is kept by bindDropdownImpl).
  const onPick = opts.onPick;
  bindDropdownImpl(id, (value) => {
    onPick(value);
    if (opts.faceLabel !== undefined) syncValue(opts.current());
  }, holder);
  return { wrap, syncValue };
}

let officeColorSeq = 0;

/**
 * Office ribbon colour entry: reuses the app's shared colour picker
 * (`ui/color-picker.ts`) inside a floating popover, so every colour command in
 * Word / Excel / Slides gets the same HSV plane, hue strip and HEX/RGB inputs.
 */
export function openColorPickerPopover(
  anchor: HTMLElement,
  opts: {
    current?: string;
    allowClear?: boolean;
    clearLabel?: string;
    onChange: (value: string) => void;
  },
): void {
  const raw = (opts.current ?? "").trim();
  const current = normalizeHex(raw.startsWith("#") ? raw : `#${raw}`) || DEFAULT_COLOR;
  const id = `si-office-cp-${++officeColorSeq}`;
  openPopover(anchor, () => {
    const holder = el("div", "si-office-colorpop");
    holder.innerHTML = renderColorPickerImpl(id, current, () => {}, {});
    holder.querySelector(".settings-color-picker-panel")?.classList.add("open");
    if (opts.allowClear) {
      const clear = el("button", "si-office-colorclear", opts.clearLabel ?? "");
      clear.type = "button";
      clear.addEventListener("click", () => {
        opts.onChange("");
        closeActivePopover();
      });
      holder.appendChild(clear);
    }
    queueMicrotask(() => {
      bindColorPickerImpl(id, (hex: string) => opts.onChange(hex.replace(/^#/, "").toUpperCase()));
    });
    return holder;
  }, "si-office-popover-color");
}

/**
 * Build the ribbon: tab strip (project `.tab-bar` control) + collapsible
 * command pages. Only pages with real commands are passed in.
 */
export function buildRibbon(pages: RibbonPageSpec[], appRoot: HTMLElement, trailing?: HTMLElement): RibbonController {
  const ribbon = el("div", "si-office-ribbon");
  /* Keep the caret / text selection in the Office editor when a ribbon
     button is pressed — otherwise mousedown steals focus, blur ends the
     edit session and font/format commands lose their target. */
  ribbon.addEventListener("mousedown", (e) => {
    const target = e.target as Element | null;
    if (target?.closest("input, textarea, [contenteditable='true']")) return;
    e.preventDefault();
  });
  const tabRow = el("div", "si-office-rtabrow");
  const tabs = el("div", "tab-bar si-office-tabs");
  tabs.setAttribute("role", "tablist");
  const collapseBtn = iconBtn("chevron-up", t("sessionInner.office.ribbonCollapse"), "si-office-tbtn si-office-rcollapse");
  tabRow.appendChild(tabs);
  // Undo / redo / save / collapse sit in one right-docked rail so the tab
  // strip can be centred on the ribbon's real midpoint (not offset by them).
  const trail = el("div", "si-office-rtrail");
  if (trailing) trail.appendChild(trailing);
  trail.appendChild(collapseBtn);
  tabRow.appendChild(trail);
  ribbon.appendChild(tabRow);

  const pagesEl = el("div", "si-office-rpages");
  ribbon.appendChild(pagesEl);

  const refreshers: Array<() => void> = [];
  const tabButtons: HTMLButtonElement[] = [];
  const pageEls: HTMLElement[] = [];

  const register = (btn: HTMLElement, src: { active?: () => boolean; disabled?: () => boolean }) => {
    if (!src.active && !src.disabled) return;
    refreshers.push(() => {
      if (src.active) btn.classList.toggle("active", !!src.active());
      if (src.disabled) {
        const dis = !!src.disabled();
        (btn as HTMLButtonElement).disabled = dis;
      }
    });
  };

  const buildInline = (src: RibbonSmall | RibbonRow): HTMLElement => {
    if (src.type === "row") {
      const row = el("div", "si-office-rrow");
      for (const item of src.items) row.appendChild(item.type === "small" ? buildInline(item) : buildControl(item));
      return row;
    }
    const b = el("button", src.label ? "si-office-rbtn-sm" : "si-office-rico");
    b.type = "button";
    const title = src.title ?? src.label ?? "";
    b.title = title;
    b.setAttribute("aria-label", title);
    b.innerHTML = src.label
      ? `${lucideIcon(src.icon)}<span class="si-office-rbtn-sm-lb">${escapeHtmlText(src.label)}</span>`
      : lucideIcon(src.icon);
    b.addEventListener("click", (e) => src.onClick(e as MouseEvent));
    register(b, src);
    return b;
  };

  const buildControl = (src: RibbonSmall | RibbonRow | RibbonSelect | RibbonColor | RibbonMenu): HTMLElement => {
    if (src.type === "small" || src.type === "row") return buildInline(src);
    if (src.type === "select") {
      const control = buildRibbonDropdown({
        title: src.title,
        width: src.width,
        options: src.options,
        current: () => src.value(),
        onPick: src.onChange,
      });
      const trigger = control.wrap.querySelector<HTMLButtonElement>(".settings-dropdown-trigger");
      refreshers.push(() => {
        control.syncValue(src.value());
        const dis = !!src.disabled?.();
        control.wrap.classList.toggle("is-disabled", dis);
        if (trigger) trigger.disabled = dis;
      });
      return control.wrap;
    }
    if (src.type === "color") {
      const b = el("button", "si-office-rcolor");
      b.type = "button";
      b.title = src.title ?? src.label;
      b.setAttribute("aria-label", src.title ?? src.label);
      b.innerHTML = `${lucideIcon(src.icon)}${src.compact ? "" : `<span class="si-office-rbtn-sm-lb">${escapeHtmlText(src.label)}</span>`}<span class="si-office-rcolor-bar"></span>${lucideIcon("chevron-down", "si-office-rcolor-caret")}`;
      const bar = b.querySelector(".si-office-rcolor-bar") as HTMLElement;
      refreshers.push(() => {
        const v = src.value?.() ?? "";
        bar.style.background = v ? (v.startsWith("#") ? v : `#${v}`) : "var(--text-primary)";
        const dis = !!src.disabled?.();
        b.disabled = dis;
        b.classList.toggle("is-disabled", dis);
      });
      b.addEventListener("click", (e) => {
        e.stopPropagation();
        if (b.disabled) return;
        const clear = src.colors.find((c) => c.value === "");
        openColorPickerPopover(b, {
          current: src.value?.() ?? "",
          allowClear: !!clear,
          clearLabel: clear?.label,
          onChange: (value) => src.onPick(value),
        });
      });
      return b;
    }
    // menu — same shared dropdown as selects, with the value shown on the face
    const menuControl = buildRibbonDropdown({
      title: src.title ?? src.label,
      options: src.items,
      current: () => src.value(),
      onPick: src.onPick,
    });
    const b = menuControl.wrap.querySelector(".settings-dropdown-trigger") as HTMLButtonElement;
    b.classList.add("si-office-rdd-menu");
    refreshers.push(() => {
      menuControl.syncValue(src.value());
      const dis = !!src.disabled?.();
      menuControl.wrap.classList.toggle("is-disabled", dis);
      b.disabled = dis;
    });
    return menuControl.wrap;
  };

  pages.forEach((page, idx) => {
    const tab = el("button", "tab");
    tab.type = "button";
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", idx === 0 ? "true" : "false");
    tab.setAttribute("aria-label", page.label);
    const lbl = el("span", "tab-label", page.label);
    tab.appendChild(lbl);
    tab.addEventListener("click", () => select(page.id));
    tab.addEventListener("dblclick", () => toggleCollapse());
    tabs.appendChild(tab);
    tabButtons.push(tab);

    const pageEl = el("div", "si-office-rpage");
    pageEl.dataset.page = page.id;
    // Inner track keeps the group cluster centred inside the page's real
    // width while still allowing full horizontal scrolling when that width
    // drops below the cluster's natural width (sidebar resize).
    const track = el("div", "si-office-rtrack");
    for (const grp of page.groups) {
      const group = el("div", "si-office-rgroup");
      const row = el("div", "si-office-rgroup-row");
      for (const item of grp.items) {
        if (item.type === "big") {
          const b = el("button", "si-office-rbtn");
          b.type = "button";
          const title = item.title ?? item.label;
          b.title = title;
          b.setAttribute("aria-label", item.label);
          b.innerHTML = `<span class="si-office-rbtn-ic">${lucideIcon(item.icon)}</span><span class="si-office-rbtn-lb">${escapeHtmlText(item.label)}</span>`;
          b.addEventListener("click", (e) => item.onClick(e));
          register(b, item);
          row.appendChild(b);
        } else {
          const col = el("div", "si-office-rcol");
          for (const child of item.items) col.appendChild(buildControl(child));
          row.appendChild(col);
        }
      }
      const cap = el("span", "si-office-rgroup-label", grp.caption);
      group.appendChild(row);
      group.appendChild(cap);
      // Compact group face (narrow ribbon): shows the group's primary real
      // command (icon + label, e.g. "当页开始" for the Slides group) through
      // the model-selector (`input-selector`) dropdown variant; its menu
      // reaches every control of the hidden full row.
      const actions = Array.from(row.querySelectorAll<HTMLButtonElement>("button"));
      const primaryBig = row.querySelector<HTMLElement>(".si-office-rbtn");
      const primaryLabel = primaryBig
        ? (primaryBig.querySelector(".si-office-rbtn-lb")?.textContent?.trim()
          || primaryBig.getAttribute("aria-label")
          || grp.caption)
        : (grp.compactLabel ?? grp.caption);
      const primaryIconHtml = primaryBig
        ? (primaryBig.querySelector(".si-office-rbtn-ic")?.innerHTML ?? "")
        : (grp.icon
          ? lucideIcon(grp.icon)
          : (row.querySelector<HTMLElement>("i[data-lucide], svg")?.outerHTML ?? lucideIcon("square")));
      const compact = buildRibbonDropdown({
        title: grp.caption,
        variant: "input-selector",
        faceLabel: primaryLabel,
        faceIconHtml: primaryIconHtml,
        options: actions.map((btn, i) => ({
          value: String(i),
          label: (btn.getAttribute("aria-label") || btn.title || btn.textContent || "").trim() || grp.caption,
          iconHtml: btn.querySelector<HTMLElement>("i[data-lucide], svg")?.outerHTML,
        })),
        current: () => "0",
        onPick: (value) => actions[Number(value)]?.click(),
      });
      compact.wrap.classList.add("si-office-rgroup-compact");
      group.appendChild(compact.wrap);
      track.appendChild(group);
    }
    pageEl.appendChild(track);
    pagesEl.appendChild(pageEl);
    pageEls.push(pageEl);
  });

  let current = pages[0]?.id ?? "";
  let compactRibbon = false;

  /** Natural single-row width of a page's full groups (the hidden rows keep
   *  their max-content width even while the ribbon is compact). */
  const naturalPageWidth = (pageEl: HTMLElement): number => {
    let width = 0;
    pageEl.querySelectorAll<HTMLElement>(".si-office-rgroup").forEach((group) => {
      const row = group.querySelector<HTMLElement>(".si-office-rgroup-row");
      width += (row?.scrollWidth || row?.offsetWidth || 0) + 24;
    });
    return width;
  };

  /** Fit in one row: show all groups when they fit, otherwise switch every
   *  group to its single compact dropdown face (with a small hysteresis so a
   *  resize never flickers between the two modes). */
  const fitRibbon = () => {
    const pageEl = pageEls[pages.findIndex((p) => p.id === current)];
    if (!pageEl) return;
    const avail = pagesEl.clientWidth;
    if (!avail) return;
    const need = naturalPageWidth(pageEl);
    const next = compactRibbon ? need > avail - 6 : need > avail - 2;
    if (next === compactRibbon) return;
    compactRibbon = next;
    ribbon.classList.toggle("is-compact", compactRibbon);
  };

  const select = (id: string) => {
    current = id;
    // Picking a tab while the ribbon is collapsed re-opens it (Office behavior).
    if (appRoot.classList.contains("ribbon-collapsed")) {
      appRoot.classList.remove("ribbon-collapsed");
      collapseBtn.innerHTML = lucideIcon("chevron-up");
      collapseBtn.title = t("sessionInner.office.ribbonCollapse");
    }
    tabButtons.forEach((tb, i) => {
      const on = pages[i].id === id;
      tb.classList.toggle("active", on);
      tb.setAttribute("aria-selected", on ? "true" : "false");
    });
    pageEls.forEach((pg, i) => pg.classList.toggle("active", pages[i].id === id));
    fitRibbon();
    refresh();
  };

  const refresh = () => {
    for (const fn of refreshers) fn();
  };

  const toggleCollapse = () => {
    const collapsed = appRoot.classList.toggle("ribbon-collapsed");
    collapseBtn.innerHTML = lucideIcon(collapsed ? "chevron-down" : "chevron-up");
    collapseBtn.title = t(collapsed ? "sessionInner.office.ribbonExpand" : "sessionInner.office.ribbonCollapse");
  };
  collapseBtn.addEventListener("click", toggleCollapse);

  const ribbonResize = new ResizeObserver(() => fitRibbon());
  ribbonResize.observe(ribbon);
  if (pages.length) select(pages[0].id);

  return {
    el: ribbon,
    select,
    activeId: () => current,
    refresh,
    toggleCollapse,
  };
}

function escapeHtmlText(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

/* ── Find bar + non-destructive finders ───────────────────────────── */

export interface FindImpl {
  search: (q: string) => number;
  step: (dir: number) => void;
  clear: () => void;
}

/** DOM-text finder with a readable cursor, for the "n / total" counter. */
export interface TextFinder extends FindImpl {
  position: () => { index: number; total: number };
}

export interface FindBarController {
  bar: HTMLElement;
  open: () => void;
  close: () => void;
  setCount: (current: number, total: number) => void;
  isOpen: () => boolean;
}

export function buildFindBar(
  onSearch: (q: string) => void,
  onStep: (dir: number) => void,
  onClear: () => void,
): FindBarController {
  const bar = el("div", "si-office-findbar hidden");
  const input = el("input", "si-office-find-input");
  input.type = "text";
  input.placeholder = t("sessionInner.office.findPlaceholder");
  input.spellcheck = false;
  const count = el("span", "si-office-find-count");
  const prev = iconBtn("chevron-up", t("sessionInner.office.findPrev"));
  const next = iconBtn("chevron-down", t("sessionInner.office.findNext"));
  const close = iconBtn("x", t("sessionInner.office.closeFind"));

  input.addEventListener("input", () => onSearch(input.value.trim()));
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      onStep(e.shiftKey ? -1 : 1);
    } else if (e.key === "Escape") {
      e.preventDefault();
      ctrl.close();
    }
  });
  prev.addEventListener("click", () => onStep(-1));
  next.addEventListener("click", () => onStep(1));
  close.addEventListener("click", () => ctrl.close());

  bar.appendChild(input);
  bar.appendChild(count);
  bar.appendChild(prev);
  bar.appendChild(next);
  bar.appendChild(close);

  const ctrl: FindBarController = {
    bar,
    open: () => {
      bar.classList.remove("hidden");
      input.focus();
      input.select();
    },
    close: () => {
      bar.classList.add("hidden");
      input.value = "";
      count.textContent = "";
      onClear();
    },
    setCount: (current, total) => {
      count.textContent = total > 0 ? `${current + 1} / ${total}` : input.value.trim() ? t("sessionInner.office.noMatch") : "";
    },
    isOpen: () => !bar.classList.contains("hidden"),
  };
  return ctrl;
}

const HL_ALL = "si-office-find-all";
const HL_CUR = "si-office-find-current";

interface HighlightRegistry {
  set(name: string, hl: unknown): void;
  delete(name: string): void;
}

function highlightRegistry(): HighlightRegistry | null {
  const css = CSS as unknown as { highlights?: HighlightRegistry };
  if (css?.highlights && typeof (window as unknown as { Highlight?: unknown }).Highlight === "function") {
    return css.highlights;
  }
  return null;
}

function paintHighlights(ranges: Range[], current: number): void {
  const reg = highlightRegistry();
  if (!reg) return;
  const H = (window as unknown as { Highlight: new (...r: Range[]) => unknown }).Highlight;
  if (ranges.length) reg.set(HL_ALL, new H(...ranges));
  else reg.delete(HL_ALL);
  if (current >= 0 && current < ranges.length) reg.set(HL_CUR, new H(ranges[current]));
  else reg.delete(HL_CUR);
}

function clearHighlights(): void {
  const reg = highlightRegistry();
  reg?.delete(HL_ALL);
  reg?.delete(HL_CUR);
}

/**
 * Find over text nodes beneath `root` without touching the DOM. Works for
 * live `contenteditable` pages (Word) and static slide markup (Slides).
 */
export function createTextFinder(root: HTMLElement, opts: { exclude?: string } = {}): TextFinder {
  let ranges: Range[] = [];
  let idx = -1;

  const focus = () => {
    paintHighlights(ranges, idx);
    if (idx < 0 || idx >= ranges.length) return;
    const node = ranges[idx].startContainer;
    const elNode = node.nodeType === Node.TEXT_NODE ? node.parentElement : (node as HTMLElement);
    elNode?.scrollIntoView({ block: "center", inline: "nearest" });
  };

  const collect = (q: string): Range[] => {
    const needle = q.toLowerCase();
    const out: Range[] = [];
    if (!needle) return out;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let node = walker.nextNode();
    while (node) {
      const parent = node.parentElement;
      if (parent && !parent.closest(`input, textarea, select${opts.exclude ? `, ${opts.exclude}` : ""}`)) {
        const text = (node.nodeValue ?? "").toLowerCase();
        let from = 0;
        for (;;) {
          const at = text.indexOf(needle, from);
          if (at === -1) break;
          const r = document.createRange();
          r.setStart(node, at);
          r.setEnd(node, at + needle.length);
          out.push(r);
          from = at + needle.length;
        }
      }
      node = walker.nextNode();
    }
    return out;
  };

  return {
    search: (q) => {
      ranges = collect(q);
      idx = ranges.length ? 0 : -1;
      focus();
      return ranges.length;
    },
    step: (dir) => {
      if (!ranges.length) return;
      idx = (idx + dir + ranges.length) % ranges.length;
      focus();
    },
    clear: () => {
      ranges = [];
      idx = -1;
      clearHighlights();
    },
    position: () => ({ index: idx, total: ranges.length }),
  };
}

export { clearHighlights };

/* ── Status bar (stats + zoom + optional pager) ───────────────────── */

export interface StatusBarController {
  el: HTMLElement;
  setStats(text: string): void;
  setSelection(text: string): void;
  setLabel(pct: number): void;
  bind(onDelta: (dir: number) => void, onFit: () => void): void;
  /** Add an icon action at the right end, just before the zoom group
   *  (Slides uses it for the Slide Show button, like Office's status bar). */
  addAction(icon: string, title: string, onClick: () => void): StatusAction;
}

export interface StatusAction {
  el: HTMLButtonElement;
  setActive(active: boolean): void;
}

export function buildStatusBar(pager?: HTMLElement): StatusBarController {
  const bar = el("div", "si-office-statusbar");
  if (pager) bar.appendChild(pager);
  const stats = el("span", "si-office-stats");
  const selection = el("span", "si-office-selectionstats");
  const left = el("div", "si-office-statusleft");
  left.appendChild(stats);
  left.appendChild(selection);
  bar.appendChild(left);

  const right = el("div", "si-office-statusright");
  const grp = el("div", "si-office-zoomgrp");
  const actions = el("div", "si-office-statusactions");
  right.appendChild(actions);
  right.appendChild(grp);
  bar.appendChild(right);
  const out = iconBtn("zoom-out", t("sessionInner.office.zoomOut"));
  const zoomIn = iconBtn("zoom-in", t("sessionInner.office.zoomIn"));
  const label = el("button", "si-office-zoomlabel", "100%");
  label.type = "button";
  label.title = t("sessionInner.office.fitWidth");
  const fit = iconBtn("move-horizontal", t("sessionInner.office.fitWidth"));
  grp.appendChild(out);
  grp.appendChild(label);
  grp.appendChild(zoomIn);
  grp.appendChild(fit);
  bar.appendChild(right);

  let deltaFn: ((dir: number) => void) | undefined;
  let fitFn: (() => void) | undefined;
  out.addEventListener("click", () => deltaFn?.(-1));
  zoomIn.addEventListener("click", () => deltaFn?.(1));
  label.addEventListener("click", () => fitFn?.());
  fit.addEventListener("click", () => fitFn?.());

  return {
    el: bar,
    setStats: (text) => {
      stats.textContent = text;
    },
    setSelection: (text) => {
      selection.textContent = text;
      selection.hidden = !text;
    },
    setLabel: (pct) => {
      label.textContent = `${Math.round(pct)}%`;
    },
    bind: (onDelta, onFit) => {
      deltaFn = onDelta;
      fitFn = onFit;
    },
    addAction: (icon, title, onClick) => {
      const btn = iconBtn(icon, title);
      btn.addEventListener("click", onClick);
      actions.appendChild(btn);
      return {
        el: btn,
        setActive: (active) => btn.classList.toggle("active", active),
      };
    },
  };
}

/* ── Zoom math ────────────────────────────────────────────────────── */

export const ZOOM_MIN = 30;
export const ZOOM_MAX = 300;

export function clampZoom(pct: number): number {
  return Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, Math.round(pct)));
}

/** Percentage that scales `el` so its natural (unzoomed) width fills the
 *  scroll container. CSS `zoom` scales `offsetWidth`, hence the division. */
export function fitPctFor(el: HTMLElement, currentZoom: number): number {
  const parent = el.parentElement;
  if (!parent || currentZoom <= 0) return 100;
  const natural = el.offsetWidth / currentZoom;
  if (natural <= 0) return 100;
  return clampZoom((parent.clientWidth / natural) * 100);
}

/* ── Dialogs (reuse the project's Dialog) ─────────────────────────── */

export { Dialog } from "../../ui/dialog.js";
/* ── App contract (shared by word.ts / excel.ts / pptx.ts) ────────── */

export interface OfficeAppEnv {
  app: "word" | "excel" | "ppt";
  /** Viewer shell root (`.si-office-app`). */
  root: HTMLElement;
  /** Scrollable document area. */
  content: HTMLElement;
  /** Collapsible side rail (outline / activity feed). */
  side: HTMLElement;
  quick: QuickActionsController;
  status: StatusBarController;
  findbar: FindBarController;
  /** Slide pager shown first in the status bar (Slides app only). */
  pager: HTMLElement;
  ext: string;
  fileName: string;
  filePath?: string;
  /** Current file bytes; apps replace them after a successful save. */
  bytes: Uint8Array;
  buffer: ArrayBuffer;
  setDirty(dirty: boolean): void;
  toast(message: string, kind?: "success" | "error" | "info"): void;
  /** Build the ribbon and insert it between the shell start and the body. */
  installRibbon(pages: RibbonPageSpec[]): RibbonController;
  /** Bind the app's find implementation to the shared find bar. */
  bindFind(impl: FindImpl): void;
  /** Register undo/redo availability for the quick-access buttons. */
  setHistory(canUndo: () => boolean, canRedo: () => boolean): void;
}

export interface OfficeAppHandle {
  destroy(): void;
}
