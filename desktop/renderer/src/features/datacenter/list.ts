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
 * The data center's single list renderer.
 *
 * It emits the settings panels' list verbatim: the `.settings-card` frame
 * around a `.model-table`, whose cells are `.model-cell-name`,
 * `.model-cell-provider` and `.model-cell-actions` — the same three cells the
 * model configuration, skill, command and MCP lists build. Column proportions
 * and typography are therefore shared, not re-derived: the leading cell is
 * 200px at the inherited 14px, the flexible cell is 13px secondary text, and a
 * trailing action cell is 120px right-aligned.
 *
 * Only the middle of a wide record table needs sizes the settings lists never
 * use, and those are classes (`dc--mid`, `dc--date`, `dc--flag`) — never an
 * inline width.
 */

import { t } from "../i18n.js";
import type { ColumnDef, ColumnType, Row } from "./types.js";
import { escapeHtml } from "../../core/text.js";
import { formatDateMs as formatDate } from "../../core/format.js";
import { settingsCard, lucideIcon } from "../../ui/primitives.js";

export interface ListInput {
  columns: ColumnDef[];
  /** The rows for the current page. An empty selection is the caller's
   *  empty state, not this renderer's — it never draws a header over nothing. */
  rows: Row[];
  /** Written onto every row as `data-<rowKeyAttr>` so the caller can bind clicks. */
  rowKeyAttr?: string;
  /** Which row property feeds that attribute. Defaults to the row's `id`. */
  rowKeyProp?: string;
}

/** Columns whose value is a Unix timestamp, keyed by column id. */
const EPOCH_SECONDS = new Set(["expires", "time", "updated"]);
const EPOCH_MILLISECONDS = new Set(["visitTime", "dateAdded"]);

// One shared implementation (core/text.ts); the attribute form is identical
// because the canonical escape already covers double quotes.
export { escapeHtml };
export const escapeAttr = escapeHtml;

/** Format class for a cell whose rendering differs from plain text. */
function formatClass(type: ColumnType | undefined): string {
  return type && type !== "text" ? ` dc--${type}` : "";
}

/**
 * A cell's classes, by position: the shared name cell leads every row, a
 * `w: "action"` cell trails it as the shared actions cell, and anything in
 * between is the shared flexible cell unless it declares a fixed track.
 *
 * A header's leading cell also carries `model-table-cell`, exactly as the
 * settings lists do — that pins the header to the shared 13px label size while
 * the row's own name cell keeps the inherited 14px.
 */
function cellClasses(col: ColumnDef, first: boolean, header: boolean): string {
  const fmt = header ? "" : formatClass(col.t);
  if (first) return header ? "model-table-cell model-cell-name" : `model-cell-name${fmt}`;
  if (col.w === "action") return `model-table-cell model-cell-actions${fmt}`;
  if (col.w) return `model-table-cell dc--${col.w}${fmt}`;
  return `model-table-cell model-cell-provider${fmt}`;
}

/** Cells whose text may be clipped, and so are worth a hover tooltip. */
function carriesLongText(col: ColumnDef): boolean {
  if (col.t === "html" || col.t === "bool" || col.t === "num") return false;
  return !EPOCH_SECONDS.has(col.k) && !EPOCH_MILLISECONDS.has(col.k);
}

function formatCell(row: Row, col: ColumnDef): string {
  const v = row[col.k];
  if (col.t === "html") return String(v ?? "");
  if (col.t === "bool") {
    return v ? lucideIcon("check", "lucide lucide-sm dc-bool-on") : "—";
  }
  if (EPOCH_SECONDS.has(col.k)) return Number(v) ? formatDate(Number(v) * 1000) : "—";
  if (EPOCH_MILLISECONDS.has(col.k)) return Number(v) ? formatDate(Number(v)) : "—";
  return escapeHtml(v);
}

export function buildList(input: ListInput): string {
  const cols = input.columns;
  const head = cols.map((c, i) => cellClasses(c, i === 0, true));
  const cellCls = cols.map((c, i) => cellClasses(c, i === 0, false));

  const header = cols
    .map((c, i) => `<div class="${head[i]}">${escapeHtml(t(c.labelKey))}</div>`)
    .join("");

  const body = input.rows
    .map((row) => {
      const cells = cols
        .map((c, i) => {
          // A clipped cell stays readable in full through the app's own
          // tooltip — `data-tooltip`, never the native `title`, which the
          // global tooltip would otherwise have to strip and re-attach.
          const tip = carriesLongText(c) ? ` data-tooltip="${escapeAttr(String(row[c.k] ?? ""))}"` : "";
          let content = formatCell(row, c);
          // The name cell is a flex row (glyph + label), and `text-overflow`
          // only works on a box — so a plain-text label is wrapped.
          if (i === 0 && c.t !== "html") content = `<span>${content}</span>`;
          return `<div class="${cellCls[i]}"${tip}>${content}</div>`;
        })
        .join("");
      const keyAttr = input.rowKeyAttr
        ? ` data-${input.rowKeyAttr}="${escapeAttr(row[input.rowKeyProp ?? "id"] ?? "")}"`
        : "";
      return `<div class="model-table-row"${keyAttr}>${cells}</div>`;
    })
    .join("");

  return `${settingsCard()}<div class="model-table dc-list"><div class="model-table-header">${header}</div>${body}</div></div>`;
}

/**
 * The pager under a record table: previous, `Page x / y`, next. It renders
 * nothing for a single page; `module.ts` owns the current page number and
 * re-renders on click.
 */
export function buildPager(page: number, pages: number): string {
  if (pages <= 1) return "";
  const btn = (target: string, icon: string, labelKey: string, enabled: boolean): string =>
    `<button class="btn-icon" data-page="${target}"${enabled ? "" : " disabled"} data-tooltip="${escapeAttr(t(labelKey))}">${lucideIcon(icon)}</button>`;
  return `<div class="dc-pager">
    ${btn("prev", "chevron-left", "datacenter.prevPage", page > 1)}
    <span class="dc-pager-label">${escapeHtml(t("datacenter.page", { p: String(page), n: String(pages) }))}</span>
    ${btn("next", "chevron-right", "datacenter.nextPage", page < pages)}
  </div>`;
}
