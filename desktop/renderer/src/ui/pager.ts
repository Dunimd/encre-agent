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
 * Shared pagination for data-center surfaces.
 *
 * One page size and one pager renderer for every data-center list: the module
 * record tables, session/workspace lists, automation/sub-agent records, the
 * run-log viewer and the session trace event list. Pages switch by replacing
 * the visible slice; only the current page is rendered.
 */

import { t } from "../features/i18n.js";
import { escapeAttr, escapeHtml } from "../core/text.js";
import { lucideIcon } from "./primitives.js";

/** Maximum rows / blocks rendered on one data-center page. */
export const PAGE_SIZE = 50;

/** Total page count for *total* rows at *size* rows per page. */
export function pagerPages(total: number, size: number = PAGE_SIZE): number {
  return Math.max(1, Math.ceil(Math.max(0, total) / size));
}

/**
 * Pager markup: previous, `Page x / y`, next. Renders nothing for a single
 * page. The owner binds clicks on `[data-page]` and re-renders the slice.
 */
export function pagerHtml(page: number, pages: number): string {
  if (pages <= 1) return "";
  const btn = (target: string, icon: string, labelKey: string, enabled: boolean): string =>
    `<button type="button" class="btn-icon" data-page="${target}"${enabled ? "" : " disabled"} data-tooltip="${escapeAttr(t(labelKey))}">${lucideIcon(icon)}</button>`;
  return `<div class="dc-pager">
    ${btn("prev", "chevron-left", "datacenter.prevPage", page > 1)}
    <span class="dc-pager-label">${escapeHtml(t("datacenter.page", { p: String(page), n: String(pages) }))}</span>
    ${btn("next", "chevron-right", "datacenter.nextPage", page < pages)}
  </div>`;
}
