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
 * Unified icon button primitive.
 *
 * Every destructive / delete button in the app renders through this single
 * function instead of re-writing the `<button class="btn-icon btn-icon--danger">
 * <i data-lucide="trash-2">` markup inline.  The hover/danger styling therefore
 * lives in exactly one place (`.btn-icon` + `.btn-icon--danger` in styles.css),
 * and any future change to the destructive button look lands everywhere at once.
 *
 * Callers pass only what differs per button: the tooltip and any `data-*` or
 * `id` attributes.  The default is already the common delete case (trash icon +
 * danger hover), so a plain delete button is one short call.
 */

import { t } from "../features/i18n.js";
import { escapeAttr, escapeHtml } from "../core/text.js";

/**
 * Shared external-documentation text link for cards and detail headers.
 * Uses the same accent text-link dialect as the provider API-key link
 * (`.docs-link`, grouped with `.model-get-apikey-link` in 160-models.css):
 * localized "View docs" label, safe new-tab attributes, and the app's global
 * external-link router.
 */
export function docsLinkHtml(
  url: string,
  opts: { tooltip?: string; extraClass?: string; attrs?: Record<string, string> } = {},
): string {
  const href = (url || "").trim();
  if (!/^https?:\/\//i.test(href)) return "";
  const label = t("settings.viewDocs");
  const attrMap: Record<string, string> = {
    class: ["docs-link", opts.extraClass || ""].filter(Boolean).join(" "),
    href,
    target: "_blank",
    rel: "noopener noreferrer",
    ...(opts.tooltip ? { "data-tooltip": opts.tooltip } : {}),
    ...(opts.attrs || {}),
  };
  const attrStr = Object.entries(attrMap)
    .map(([k, v]) => `${k}="${escapeAttr(v)}"`)
    .join(" ");
  return `<a ${attrStr}>${escapeHtml(label)}</a>`;
}

export interface IconButtonOpts {
  /** Lucide icon name. Defaults to "trash-2". */
  icon?: string;
  /** Tooltip text → `data-tooltip` (the app's tooltip system). */
  tooltip?: string;
  /** Native `title` attribute, for the few views not using `data-tooltip`. */
  title?: string;
  /** Extra classes appended after `btn-icon` (e.g. `btn-icon--msg`, `mcp-env-remove`). */
  extraClass?: string;
  /** Danger hover variant (red on hover). Defaults to true. */
  danger?: boolean;
  /** Extra attributes verbatim — `data-action`, `data-name`, `data-idx`, `id`, etc.
   *  Values are injected as-is (callers pre-escape any user data). */
  attrs?: Record<string, string>;
  /** Icon element class. Defaults to "lucide". */
  iconClass?: string;
}

export function iconButton(opts: IconButtonOpts = {}): string {
  const classes = ["btn-icon", opts.danger === false ? "" : "btn-icon--danger", opts.extraClass || ""]
    .filter(Boolean)
    .join(" ");
  const attrs: Record<string, string> = { type: "button", class: classes };
  if (opts.tooltip != null) attrs["data-tooltip"] = opts.tooltip;
  if (opts.title != null) attrs.title = opts.title;
  if (opts.attrs) {
    for (const [k, v] of Object.entries(opts.attrs)) attrs[k] = v;
  }
  const attrStr = Object.entries(attrs)
    .map(([k, v]) => `${k}="${v}"`)
    .join(" ");
  return `<button ${attrStr}><i data-lucide="${opts.icon || "trash-2"}" class="${opts.iconClass || "lucide"}"></i></button>`;
}
