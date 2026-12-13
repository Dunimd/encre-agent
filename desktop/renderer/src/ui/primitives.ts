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

/** A lucide icon placeholder. `extra` is appended verbatim to the class list. */
export function lucideIcon(name: string, extra = "lucide", style = ""): string {
  return renderWidget("lucide-icon", {
    name,
    cls: extra ? ` class="${extra}"` : "",
    st: style ? ` style="${style}"` : "",
  });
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
 *  `attrs` carries extra row attributes verbatim (e.g. data-adapter-toggle);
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
