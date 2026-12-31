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
 * Container markup helpers — the TS-side counterpart of `styles.css`.
 *
 * Every helper returns the exact HTML fragment for one container type,
 * including its class and attribute variants. No helper introduces a new
 * class, wrapper element, whitespace or DOM node. The fragment (string) API
 * matches the renderer's keyed-list HTML diffing. First-party views and the
 * plugin SDK share these definitions through `ui/widgets.ts` (the templates
 * live in `plugin_sdk/contract.ts`), so a plugin calling the same control
 * gets byte-for-byte the same markup.
 */

import { renderWidget } from "./widgets.js";

/**
 * Mode glyphs drawn in-house because the bundled Lucide set has no matching
 * geometry.  Both follow Lucide's drawing language (24×24 viewBox, 2px round
 * stroke, `currentColor`) so they sit unchanged beside real icons, and the
 * colour still comes from the caller (`.mention-icon-*`, `--chip-accent`,
 * `--mode-accent`): the glyph only decides the shape.
 *
 * - `mode-plan`  — a checklist sheet: one check leading the top line, then
 *   two full-width lines (the "Plan" entry).
 * - `mode-goal`  — a crosshair: circle with four inward ticks crossing the
 *   ring (the "Goal" entry).
 */
/**
 * Canonical connector glyph name (`CUSTOM_ICON_SVGS`). Every connector surface
 * in the app — settings nav/title/cards, MCP rows, marketplace connector
 * entries/offers, search results, summaries, chips and the More panel — uses
 * this one icon so IM and MCP no longer carry competing marks.
 */
export const CONNECTOR_ICON = "connector";

export const CUSTOM_ICON_SVGS: Record<string, string> = {
  "mode-plan":
    '<path d="M3 4.5l2.6 2.6L11 2"/><path d="M13 6h8"/><path d="M3 12h18"/><path d="M3 18h18"/>',
  "mode-goal":
    '<circle cx="12" cy="12" r="8"/><path d="M12 2v7.5"/><path d="M12 14.5V22"/><path d="M2 12h7.5"/><path d="M14.5 12H22"/>',
  // Unified connector glyph: the official MCP mark geometry scaled into the
  // 24×24 custom-icon box (180 → 24). Explicit path stroke-width preserves the
  // official proportion; currentColor + inherited round caps match Lucide.
  [CONNECTOR_ICON]:
    '<g transform="scale(0.1333333333)"><path d="M23.5996 85.2532L86.2021 22.6507C94.8457 14.0071 108.86 14.0071 117.503 22.6507C126.147 31.2942 126.147 45.3083 117.503 53.9519L70.2254 101.23" stroke-width="11.0667"/><path d="M70.8789 100.578L117.504 53.952C126.148 45.3083 140.163 45.3083 148.806 53.952L149.132 54.278C157.776 62.9216 157.776 76.9357 149.132 85.5792L92.5139 142.198C89.6327 145.079 89.6327 149.75 92.5139 152.631L104.14 164.257" stroke-width="11.0667"/><path d="M101.853 38.3013L55.553 84.6011C46.9094 93.2447 46.9094 107.258 55.553 115.902C64.1966 124.546 78.2106 124.546 86.8543 115.902L133.154 69.6025" stroke-width="11.0667"/></g>',
};

/** True when `name` is served by `CUSTOM_ICON_SVGS` instead of Lucide. */
export function isCustomIcon(name: string): boolean {
  return Object.prototype.hasOwnProperty.call(CUSTOM_ICON_SVGS, name);
}

const CUSTOM_ICON_ATTRS =
  'xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"';

/** A lucide icon placeholder. `extra` is appended verbatim to the class list.
 *  Custom in-house glyphs (`isCustomIcon`) render as final inline `<svg>` so
 *  every surface — chips, dock, pickers, transcript badges — shares the same
 *  pipeline without asking Lucide for a name it does not ship. */
export function lucideIcon(name: string, extra = "lucide", style = ""): string {
  if (isCustomIcon(name)) {
    const cls = extra ? ` class="${extra}"` : "";
    const st = style ? ` style="${style}"` : "";
    return `<svg ${CUSTOM_ICON_ATTRS}${cls}${st}>${CUSTOM_ICON_SVGS[name]}</svg>`;
  }
  return renderWidget("lucide-icon", {
    name,
    cls: extra ? ` class="${extra}"` : "",
    st: style ? ` style="${style}"` : "",
  });
}

/**
 * The single loading indicator: the unified `.ea-spinner` ring defined in
 * design-system.css. Every loader in the renderer — EALoader, inline text
 * rows, busy buttons, search, automation, in-progress status icons — builds
 * its markup through this helper (or EALoader, which calls it). `extra` appends
 * context classes (layout/size only, e.g. `btn-loading-icon`, `si-todo-icon`).
 */
export function spinnerHtml(extra = ""): string {
  return `<span class="ea-spinner${extra ? ` ${extra}` : ""}" aria-hidden="true"></span>`;
}

/**
 * Sub-agent glyph: a square whose top-right and bottom-left corners are left
 * open, with the other two corners closed into rounds. The bundled lucide set
 * has no such icon (`crop` is the closest, but its two lines run past the
 * corners), so the geometry is drawn here once: 24×24, stroke 2, round caps —
 * the same drawing language as the real icons, so it sits beside them
 * unchanged in either theme (stroke is `currentColor`).
 *
 * Deliberately static: a settled agent must never animate, and the run state
 * is already carried by the strip's status slot.
 */
export const SUBAGENT_GLYPH_SVG =
  '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 3H5a2 2 0 0 0-2 2v10"/><path d="M9 21h10a2 2 0 0 0 2-2V9"/></svg>';

/** The sub-agent glyph inside its icon slot (`span.sa-agent-mark`). */
export function subagentGlyph(): string {
  return `<span class="sa-agent-mark">${SUBAGENT_GLYPH_SVG}</span>`;
}

/** The shared status light: one standard 8px SVG circle (`.status-dot`).
 *  `cls` carries the semantic modifier (`--active` / `--done` /
 *  `--selected` / `--attention`); `attrs` is inserted verbatim
 *  (data-tooltip, aria, data-state-dot, ...).  The circle is inset 0.4px
 *  inside the viewBox: an edge-exact circle (r=4) has its anti-aliased
 *  border pixels clipped by the SVG viewport whenever the element lands
 *  on fractional device pixels (display scaling), which reads as a
 *  truncated dot. */
export function statusDot(cls = "", attrs = ""): string {
  return `<svg class="status-dot${cls ? ` ${cls}` : ""}" viewBox="0 0 8 8"${attrs ? ` ${attrs}` : ""}><circle cx="4" cy="4" r="3.6"/></svg>`;
}

/** `<span class="si-empty-title">…</span>` — pass already-escaped text. */
export function emptyTitle(text: string): string {
  return renderWidget("empty-title", { text });
}

/** Secondary line of an empty state (block variant used by automation views). */
export function emptySub(text: string): string {
  return renderWidget("empty-sub", { text });
}

/** Secondary line of an empty state (inline variant used by workspace views). */
export function emptySubSpan(text: string): string {
  return renderWidget("empty-sub-span", { text });
}

/** Empty-state wrapper. `attrs` is inserted verbatim (e.g. `style="flex:1"`). */
export function emptyCenter(inner: string, attrs = ""): string {
  return renderWidget("empty-center", { inner, a: attrs ? ` ${attrs}` : "" });
}

/** Centered loading state built from the single shared `.ea-spinner` ring. */
export function loadingCenter(attrs = ""): string {
  return emptyCenter(spinnerHtml(), attrs);
}

/**
 * The ubiquitous one-line empty state:
 * `<div class="si-empty-center"><i data-lucide="X" class="lucide"></i><span
 * class="si-empty-title">TEXT</span></div>`
 */
export function emptyState(icon: string, title: string): string {
  return emptyCenter(lucideIcon(icon) + emptyTitle(title));
}

/** Empty state with a secondary explanatory line. */
export function emptyStateWithSub(icon: string, title: string, sub: string): string {
  return emptyCenter(emptyStateInner(icon, title, sub));
}

export function emptyStateInner(icon: string, title: string, sub: string): string {
  return lucideIcon(icon) + emptyTitle(title) + emptySub(sub);
}

/** Settings/model list empty placeholder (`model-empty` variant). */
export function modelEmpty(text: string): string {
  return renderWidget("model-empty", { text });
}

/** A generic labelled chip/badge span. */
export function chip(className: string, text: string): string {
  return renderWidget("chip", { className, text });
}

/** Section header used by panels and settings groups. */
export function sectionHeader(className: string, text: string): string {
  return renderWidget("section-header", { className, text });
}

/** Opening tag of a `.settings-card` container; close with a literal `</div>`.
 *  `extra` carries additional attributes verbatim — every value MUST be
 *  fully quoted (the helper only appends the final `>`); `extraCls` appends
 *  variant classes (e.g. " market-offer-row"). */
export function settingsCard(extra = "", extraCls = ""): string {
  return renderWidget("card", { extra, extraCls });
}

/** Horizontal rule between settings rows. */
export function settingsItemDivider(): string {
  return renderWidget("divider");
}

/** Info column of a settings row: title + optional description.
 *  Both are interpolated verbatim — escape/call t() at the call site. */
export function settingsItemInfo(title: string, desc = ""): string {
  return renderWidget("row-info", {
    title,
    descHtml: desc ? renderWidget("row-desc", { text: desc }) : "",
  });
}

/** A settings row: info column followed by trailing control markup.
 *  `attrs` carries extra row attributes verbatim (e.g. data-row-id);
 *  `extraCls` appends variant classes (e.g. " assist-tile-cmd-row"). */
export function settingsItemRow(info: string, control = "", attrs = "", extraCls = ""): string {
  return renderWidget("row", { info, control, attrs, extraCls });
}

/** Opening tag of a `.model-form-row` container; close with a literal `</div>`. */
export function modelFormRow(inner: string, attrs = ""): string {
  return renderWidget("form-row", { inner, attrs });
}

/** Opening tag of a `.model-form-label`; close with a literal `</label>`.
 *  `forId` empty → no `for` attribute; `variant` appends extra classes
 *  (e.g. " model-form-label--inline"); `extra` carries additional attributes. */
export function modelFormLabel(forId = "", extra = "", variant = ""): string {
  return renderWidget("form-label", {
    forAttr: forId ? ` for="${forId}"` : "",
    extra,
    variant,
  });
}

/** The `?` hint button parked inside a form label for non-obvious fields.
 *  `tooltip` is interpolated verbatim into `data-tooltip` — escape at the
 *  call site when the text is user-derived.  Every model/provider/pool form
 *  renders its hints through this one builder. */
export function modelFormHelpButton(tooltip: string): string {
  return `<button type="button" class="model-form-help-btn" data-tooltip="${tooltip}" tabindex="-1">${lucideIcon("circle-help", "lucide lucide-sm")}</button>`;
}

/** Opening tag of a `.settings-item-control` column; close with a literal `</div>`.
 *  `extraCls` appends variant classes (e.g. " settings-item-control--wide");
 *  `attrs` carries extra attributes verbatim (e.g. style overrides). */
export function settingsItemControl(attrs = "", extraCls = ""): string {
  return renderWidget("row-control", { attrs, extraCls });
}

/** Opening tag of a data-table cell (`name` / `provider` / `actions` / …);
 *  close with a literal `</div>`. */
export function modelTableCell(kind: string): string {
  return renderWidget("table-cell", { kind });
}

/** Collapsible side-panel skeleton: header + collapsible body + inner.
 *  `header` comes from the caller's header renderer; `collapsed` toggles
 *  the body's `hidden` class. */
export function siPanel(header: string, content: string, collapsed: boolean): string {
  return renderWidget("si-panel", {
    header,
    content,
    hiddenCls: collapsed ? " hidden" : "",
  });
}

/** Drop-target artwork variant: composer file drops vs plugin packages. */
export type DropHintVariant = "files" | "plugin";

/**
 * Drop-target artwork: three folded cards — two hairline ghost cards fanned
 * behind one black rounded tile carrying a light glyph. The tile stays black
 * in both light and dark modes (monochrome, never skin-tinted), and every
 * glyph is set through `--icon-color` so the global `.lucide` ink rule cannot
 * wash it out.
 *
 * The two variants use different glyphs on that shared card fan:
 *   files  — `image` tile over `file-text` + `folder` ghost cards
 *   plugin — `layout-grid` tile (the plugin system's four-square default
 *            icon) over `puzzle` + `layers` ghost cards
 */
export function dropHintArtHtml(variant: DropHintVariant = "files"): string {
  const glyphs = variant === "plugin"
    ? { main: "layout-grid", back: "puzzle", front: "layers" }
    : { main: "image", back: "file-text", front: "folder" };
  return (
    `<span class="ea-drop-hint-ghost ea-drop-hint-ghost--back" aria-hidden="true">${lucideIcon(glyphs.back)}</span>` +
    `<span class="ea-drop-hint-ghost ea-drop-hint-ghost--front" aria-hidden="true">${lucideIcon(glyphs.front)}</span>` +
    `<span class="ea-drop-hint-tile" aria-hidden="true">${lucideIcon(glyphs.main)}</span>`
  );
}

export interface DropHintOptions {
  variant?: DropHintVariant;
  title: string;
  subtitle?: string;
  extra?: string;
  titleClass?: string;
  subClass?: string;
}

/**
 * The ONE drop-hint block: artwork + title + optional subtitle.
 * Shared by the composer's file-drop overlay/hint and the market add-plugin
 * dropzone so every drop surface speaks the same visual language.
 */
export function dropHintHtml(opts: DropHintOptions): string {
  const variant = opts.variant ?? "files";
  const extra = opts.extra ? ` ${opts.extra}` : "";
  const titleClass = opts.titleClass ? ` ${opts.titleClass}` : "";
  const subClass = opts.subClass ? ` ${opts.subClass}` : "";
  return (
    `<div class="ea-drop-hint${extra}">` +
    `<div class="ea-drop-hint-art">${dropHintArtHtml(variant)}</div>` +
    `<div class="ea-drop-hint-title${titleClass}">${opts.title}</div>` +
    `<div class="ea-drop-hint-sub${subClass}">${opts.subtitle ?? ""}</div>` +
    `</div>`
  );
}

/**
 * Bind every `.model-form-eye-btn` inside `root` to its `data-eye-target`
 * password input. The canonical reveal toggle shared by settings dialogs and
 * the plugin-auth form; callers that need extra behaviour on reveal (e.g. the
 * WeChat token secure mode) pass `onReveal`.
 */
export function bindModelFormEyeToggles(
  root: HTMLElement,
  onReveal?: (input: HTMLInputElement) => void,
): void {
  root.querySelectorAll<HTMLButtonElement>(".model-form-eye-btn").forEach((btn) => {
    const targetId = btn.getAttribute("data-eye-target");
    if (!targetId) return;
    const input = root.querySelector<HTMLInputElement>(`#${CSS.escape(targetId)}`);
    if (!input) return;
    let visible = false;
    btn.addEventListener("click", () => {
      visible = !visible;
      input.type = visible ? "text" : "password";
      // Lucide replaces the <i> with an SVG, so recreate it on each toggle.
      btn.innerHTML = `<i data-lucide="${visible ? "eye-off" : "eye"}"></i>`;
      const lucide = (window as any).lucide;
      if (lucide) lucide.createIcons({ root: btn });
      if (visible) onReveal?.(input);
    });
  });
}
