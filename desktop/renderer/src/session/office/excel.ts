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
 * Excel app for the Office viewer: a live spreadsheet editor.
 *
 * SheetJS parses the workbook into an editable cell model; the formula
 * engine (`formula.ts`) evaluates every formula cell; the grid is a real
 * spreadsheet surface:
 *
 *   - click / drag / Shift-click / header-click / Ctrl+A selection with the
 *     range readout in the name box and Sum · Average · Count in the status
 *     bar (Excel's own selection statistics);
 *   - in-cell editing (double-click, F2 or just typing), Enter / Tab commit
 *     with movement, Esc cancels, Delete clears the selection;
 *   - editable formula bar bound to the active cell;
 *   - AutoSum (Σ) over the contiguous numbers above / left like Excel;
 *   - sheet tabs with New / Rename / Delete, CSV export, find across cells,
 *     undo / redo and zoom.
 *
 * Saving (`xlsx_writer.ts`) patches only the touched cells and sheet records
 * inside the original .xlsx package, so formatting, charts, images, merged
 * cells and theme survive an edit. Legacy .xls opens read-only.
 */

import { t } from "../../features/i18n.js";
import {
  bytesToBase64,
  Dialog,
  el,
  clampZoom,
  shellBridge,
  type FindImpl,
  type OfficeAppEnv,
  type OfficeAppHandle,
  type RibbonPageSpec,
} from "./chrome.js";
import { addrOf, colToIndex, formatNumber, formulaOfRaw, indexToCol, recalcSheet, type Scalar } from "./formula.js";
import { applyWorkbookEdits, type CellWrite, type SheetCellEdits } from "./xlsx_writer.js";

interface XCell {
  /** Text shown in the formula bar (formula text with `=` or the literal). */
  raw: string;
  formula?: string;
  value: Scalar;
  err?: string;
  /** Original display text from the workbook (kept until the cell changes). */
  text?: string;
}

interface SheetModel {
  name: string;
  cells: Map<string, XCell>;
  usedRows: number;
  usedCols: number;
}

interface UndoOp {
  sheet: string;
  addr: string;
  beforeRaw: string;
  afterRaw: string;
}

interface CellCoord {
  r: number;
  c: number;
}

const MAX_ROWS = 2000;
const MAX_COLS = 100;
const MIN_ROWS = 40;
const MIN_COLS = 12;

function coordOf(addr: string): CellCoord {
  const m = /^([A-Z]+)(\d+)$/i.exec(addr);
  if (!m) return { r: 0, c: 0 };
  return { c: colToIndex(m[1]), r: parseInt(m[2], 10) - 1 };
}

function formatScalar(v: Scalar): string {
  if (v === null) return "";
  if (typeof v === "number") return formatNumber(v);
  if (typeof v === "boolean") return v ? "TRUE" : "FALSE";
  return v;
}

function displayText(cell: XCell | undefined): string {
  if (!cell) return "";
  if (cell.err) return cell.err;
  if (cell.text !== undefined && cell.formula === undefined) return cell.text;
  return formatScalar(cell.value);
}

function parseInput(raw: string): XCell | null {
  if (raw === "") return null;
  const formula = formulaOfRaw(raw);
  if (formula !== undefined) return { formula, raw, value: null };
  const trimmed = raw.trim();
  const pct = /^([+-]?(?:\d+\.?\d*|\.\d+))%$/.exec(trimmed);
  if (pct) return { raw, value: parseFloat(pct[1]) / 100 };
  if (/^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/.test(trimmed)) {
    return { raw, value: Number(trimmed) };
  }
  if (/^(true|false)$/i.test(trimmed)) return { raw, value: trimmed.toLowerCase() === "true" };
  return { raw, value: raw };
}

function toWrite(addr: string, cell: XCell | undefined): CellWrite {
  if (!cell) return { addr, t: "empty" };
  if (cell.formula !== undefined) {
    if (cell.err) return { addr, t: "e", v: cell.err, f: cell.formula };
    const v = cell.value;
    if (typeof v === "number") return { addr, t: "n", v: String(v), f: cell.formula };
    if (typeof v === "boolean") return { addr, t: "b", v: v ? "1" : "0", f: cell.formula };
    return { addr, t: "str", v: v === null ? "" : String(v), f: cell.formula };
  }
  const v = cell.value;
  if (typeof v === "number") return { addr, t: "n", v: String(v) };
  if (typeof v === "boolean") return { addr, t: "b", v: v ? "1" : "0" };
  return { addr, t: "inlineStr", v: String(v ?? "") };
}

/** Excel's own sheet-name rule: 1-31 chars, none of : \ / ? * [ ]. */
function validSheetName(name: string, existing: Iterable<string>): boolean {
  if (!name || name.length > 31) return false;
  if (/[:\\/?*\[\]]/.test(name)) return false;
  for (const n of existing) if (n.toLowerCase() === name.toLowerCase()) return false;
  return true;
}

export async function mountExcel(env: OfficeAppEnv): Promise<OfficeAppHandle> {
  const XLSX = await import("xlsx");
  const wb = XLSX.read(env.buffer, { type: "array", cellFormula: true, cellNF: true });

  const sheets = new Map<string, SheetModel>();
  const order: string[] = [];
  for (const name of wb.SheetNames) {
    const ws = wb.Sheets[name] as Record<string, unknown> | undefined;
    const cells = new Map<string, XCell>();
    let usedRows = 0;
    let usedCols = 0;
    if (ws) {
      for (const key of Object.keys(ws)) {
        if (key.startsWith("!")) continue;
        const c = ws[key] as { t?: string; v?: unknown; w?: string; f?: string };
        if (c === null || typeof c !== "object") continue;
        const addr = key.toUpperCase();
        const { r, c: col } = coordOf(addr);
        if (r + 1 > usedRows) usedRows = r + 1;
        if (col + 1 > usedCols) usedCols = col + 1;
        if (typeof c.f === "string") {
          cells.set(addr, { formula: c.f, raw: `=${c.f}`, value: null });
        } else if (c.t === "b") {
          const b = !!c.v;
          cells.set(addr, { raw: b ? "TRUE" : "FALSE", value: b, text: c.w ?? (b ? "TRUE" : "FALSE") });
        } else if (typeof c.v === "number") {
          cells.set(addr, { raw: formatNumber(c.v), value: c.v, text: c.w });
        } else if (c.v !== undefined && c.v !== null) {
          const s = String(c.v);
          cells.set(addr, { raw: s, value: s, text: c.w ?? s });
        }
      }
    }
    sheets.set(name, { name, cells, usedRows, usedCols });
    order.push(name);
  }

  const editable = env.ext === "xlsx" && !!env.filePath && !!shellBridge()?.writeFileBase64;
  const cleanups: Array<() => void> = [];
  const onDestroy = (fn: () => void) => cleanups.push(fn);

  const recalc = (sheet: SheetModel) => {
    const formulas: string[] = [];
    for (const [addr, cell] of sheet.cells) if (cell.formula !== undefined) formulas.push(addr);
    if (!formulas.length) return;
    recalcSheet(
      formulas,
      {
        formulaOf: (addr) => sheet.cells.get(addr)?.formula,
        literalOf: (addr) => {
          const c = sheet.cells.get(addr);
          return c && c.formula === undefined ? c.value : null;
        },
      },
      (addr, value, error) => {
        const cell = sheet.cells.get(addr);
        if (!cell) return;
        cell.value = value;
        cell.err = error;
        cell.text = undefined;
      },
    );
  };
  for (const model of sheets.values()) recalc(model);

  /* ── Shell DOM ─────────────────────────────────────────────────── */
  if (!editable) {
    env.content.appendChild(
      el("div", "si-office-readonly-note", t(env.ext === "xls" ? "sessionInner.office.legacyXls" : "sessionInner.office.readOnlyNote")),
    );
  }

  const formulabar = el("div", "si-office-formulabar");
  const namebox = el("div", "si-office-namebox", "A1");
  const fx = el("span", "si-office-fx", "fx");
  const formulaInput = el("input", "si-office-formulainput");
  formulaInput.type = "text";
  formulaInput.spellcheck = false;
  formulaInput.setAttribute("aria-label", t("sessionInner.office.formulaBar"));
  if (!editable) formulaInput.readOnly = true;
  formulabar.appendChild(namebox);
  formulabar.appendChild(fx);
  formulabar.appendChild(formulaInput);
  env.content.appendChild(formulabar);

  const gridWrap = el("div", "si-office-gridwrap");
  gridWrap.tabIndex = 0;
  const page = el("div", "si-office-page xlsx-page");
  page.innerHTML = `<table id="si-office-xlsx-table"></table>`;
  gridWrap.appendChild(page);
  env.content.appendChild(gridWrap);
  const table = page.querySelector("table") as HTMLTableElement;

  const sheetbar = el("div", "si-office-sheetbar");
  env.root.insertBefore(sheetbar, env.content.nextSibling);

  let activeName = order[0] ?? "Sheet1";
  let dirty = false;
  const dirtyCells = new Map<string, Set<string>>();
  const pendingAdded: string[] = [];
  const pendingRemoved: string[] = [];
  const pendingRenames: Array<{ from: string; to: string }> = [];
  const undoStack: UndoOp[] = [];
  const redoStack: UndoOp[] = [];

  const activeSheet = (): SheetModel => {
    const s = sheets.get(activeName);
    if (!s) throw new Error("Workbook has no sheet");
    return s;
  };

  /* Grid window state */
  let rows = MIN_ROWS;
  let cols = MIN_COLS;
  const tdMap = new Map<string, HTMLTableCellElement>();
  const colHdr = new Map<number, HTMLTableCellElement>();
  const rowHdr = new Map<number, HTMLTableCellElement>();
  let selR = 0;
  let selC = 0;
  let selR2 = 0;
  let selC2 = 0;
  let dragging = false;
  let markedCells: HTMLElement[] = [];
  let markedHdrs: HTMLElement[] = [];

  const markDirty = () => {
    if (!dirty) {
      dirty = true;
      env.setDirty(true);
    }
  };
  const markDirtyCell = (sheetName: string, addr: string) => {
    let set = dirtyCells.get(sheetName);
    if (!set) {
      set = new Set();
      dirtyCells.set(sheetName, set);
    }
    set.add(addr);
  };

  /* ── Grid rendering ────────────────────────────────────────────── */
  const paintCell = (addr: string) => {
    const td = tdMap.get(addr);
    if (!td) return;
    const cell = activeSheet().cells.get(addr);
    const text = displayText(cell);
    td.textContent = text;
    td.classList.toggle("num", !!cell && cell.formula === undefined && typeof cell.value === "number");
    td.classList.toggle("boolean", !!cell && cell.formula === undefined && typeof cell.value === "boolean");
    td.classList.toggle("err", !!cell?.err);
  };
  const repaintAll = () => {
    for (const addr of tdMap.keys()) paintCell(addr);
  };

  const buildGrid = () => {
    const sheet = activeSheet();
    rows = Math.min(MAX_ROWS, Math.max(sheet.usedRows + 12, MIN_ROWS));
    cols = Math.min(MAX_COLS, Math.max(sheet.usedCols + 4, MIN_COLS));
    const parts: string[] = ['<thead><tr><th class="si-xlsx-corner"></th>'];
    for (let c = 0; c < cols; c++) parts.push(`<th class="si-xlsx-colhdr" data-col="${c}">${indexToCol(c)}</th>`);
    parts.push("</tr></thead><tbody>");
    for (let r = 0; r < rows; r++) {
      parts.push(`<tr><th class="si-xlsx-rowhdr" data-row="${r}">${r + 1}</th>`);
      for (let c = 0; c < cols; c++) parts.push(`<td data-r="${r}" data-c="${c}"></td>`);
      parts.push("</tr>");
    }
    parts.push("</tbody>");
    table.innerHTML = parts.join("");
    tdMap.clear();
    colHdr.clear();
    rowHdr.clear();
    table.querySelectorAll<HTMLTableCellElement>("td[data-r]").forEach((td) => {
      tdMap.set(addrOf(Number(td.dataset.r), Number(td.dataset.c)), td);
    });
    table.querySelectorAll<HTMLTableCellElement>("th[data-col]").forEach((th) => colHdr.set(Number(th.dataset.col), th));
    table.querySelectorAll<HTMLTableCellElement>("th[data-row]").forEach((th) => rowHdr.set(Number(th.dataset.row), th));
    repaintAll();
    markedCells = [];
    markedHdrs = [];
    paintSelection();
    applyZoom(zoomPct);
  };

  const rect = () => ({
    r1: Math.min(selR, selR2),
    r2: Math.max(selR, selR2),
    c1: Math.min(selC, selC2),
    c2: Math.max(selC, selC2),
  });

  const selectionStats = () => {
    const { r1, r2, c1, c2 } = rect();
    const sheet = activeSheet();
    let sum = 0;
    let count = 0;
    for (let r = r1; r <= r2; r++) {
      for (let c = c1; c <= c2; c++) {
        const cell = sheet.cells.get(addrOf(r, c));
        if (!cell) continue;
        if (typeof cell.value === "number" && !cell.err) {
          sum += cell.value;
          count++;
        }
      }
    }
    if (!count || (r1 === r2 && c1 === c2)) {
      env.status.setSelection("");
      return;
    }
    env.status.setSelection(
      `${t("sessionInner.office.sum")}: ${formatNumber(sum)} · ${t("sessionInner.office.average")}: ${formatNumber(sum / count)} · ${t("sessionInner.office.count")}: ${count}`,
    );
  };

  const syncFormulaBar = () => {
    const cell = activeSheet().cells.get(addrOf(selR, selC));
    const raw = cell ? cell.raw : "";
    if (document.activeElement !== formulaInput) formulaInput.value = raw;
  };

  const paintSelection = () => {
    for (const n of markedCells) n.classList.remove("sel", "active");
    for (const n of markedHdrs) n.classList.remove("si-xlsx-col-active", "si-xlsx-row-active");
    markedCells = [];
    markedHdrs = [];
    const { r1, r2, c1, c2 } = rect();
    for (let r = r1; r <= r2; r++) {
      for (let c = c1; c <= c2; c++) {
        const td = tdMap.get(addrOf(r, c));
        if (!td) continue;
        td.classList.add("sel");
        if (r === selR && c === selC) td.classList.add("active");
        markedCells.push(td);
      }
    }
    for (let c = c1; c <= c2; c++) {
      const th = colHdr.get(c);
      if (th) {
        th.classList.add("si-xlsx-col-active");
        markedHdrs.push(th);
      }
    }
    for (let r = r1; r <= r2; r++) {
      const th = rowHdr.get(r);
      if (th) {
        th.classList.add("si-xlsx-row-active");
        markedHdrs.push(th);
      }
    }
    const multi = r1 !== r2 || c1 !== c2;
    namebox.textContent = multi ? `${addrOf(r1, c1)}:${addrOf(r2, c2)}` : addrOf(selR, selC);
    syncFormulaBar();
    selectionStats();
  };

  const scrollActiveIntoView = () => {
    tdMap.get(addrOf(selR, selC))?.scrollIntoView({ block: "nearest", inline: "nearest" });
  };

  const setSelection = (r: number, c: number, r2 = r, c2 = c) => {
    selR = Math.max(0, Math.min(rows - 1, r));
    selC = Math.max(0, Math.min(cols - 1, c));
    selR2 = Math.max(0, Math.min(rows - 1, r2));
    selC2 = Math.max(0, Math.min(cols - 1, c2));
    paintSelection();
    scrollActiveIntoView();
  };

  const moveActive = (dr: number, dc: number, extend = false) => {
    const nr = selR + dr;
    const nc = selC + dc;
    const sheet = activeSheet();
    // Grow the window when moving past a window edge that still has room.
    let need = false;
    if (nr >= rows && rows < MAX_ROWS) {
      rows = Math.min(MAX_ROWS, Math.max(rows + 20, sheet.usedRows + 12));
      need = true;
    }
    if (nc >= cols && cols < MAX_COLS) {
      cols = Math.min(MAX_COLS, Math.max(cols + 6, sheet.usedCols + 4));
      need = true;
    }
    if (need) {
      const keepR = selR;
      const keepC = selC;
      const keepR2 = selR2;
      const keepC2 = selC2;
      buildGrid();
      selR = keepR;
      selC = keepC;
      selR2 = keepR2;
      selC2 = keepC2;
    }
    if (nr < 0 || nc < 0 || nr >= rows || nc >= cols) return;
    if (extend) {
      selR2 = nr;
      selC2 = nc;
    } else {
      selR = selR2 = nr;
      selC = selC2 = nc;
    }
    paintSelection();
    scrollActiveIntoView();
  };

  /* ── Editing model ─────────────────────────────────────────────── */
  const applyRaw = (sheet: SheetModel, addr: string, raw: string) => {
    const cell = parseInput(raw);
    if (cell) {
      sheet.cells.set(addr, cell);
      const { r, c } = coordOf(addr);
      if (r + 1 > sheet.usedRows) sheet.usedRows = r + 1;
      if (c + 1 > sheet.usedCols) sheet.usedCols = c + 1;
    } else {
      sheet.cells.delete(addr);
    }
  };

  const refreshHistory = () => env.quick.refresh();

  const editCell = (sheet: SheetModel, addr: string, raw: string, record = true): boolean => {
    if (!editable) return false;
    const current = sheet.cells.get(addr);
    const beforeRaw = current ? current.raw : "";
    if (beforeRaw === raw) return false;
    if (record) {
      undoStack.push({ sheet: sheet.name, addr, beforeRaw, afterRaw: raw });
      if (undoStack.length > 300) undoStack.shift();
      redoStack.length = 0;
    }
    applyRaw(sheet, addr, raw);
    recalc(sheet);
    markDirtyCell(sheet.name, addr);
    repaintAfterChange();
    markDirty();
    refreshHistory();
    return true;
  };

  const repaintAfterChange = () => {
    for (const addr of tdMap.keys()) {
      const cell = activeSheet().cells.get(addr);
      if (cell && cell.formula !== undefined) paintCell(addr);
    }
    paintCell(addrOf(selR, selC));
    paintCell(addrOf(selR2, selC2));
    updateStats();
    selectionStats();
    syncFormulaBar();
  };

  const undo = () => {
    const op = undoStack.pop();
    if (!op) return;
    const sheet = sheets.get(op.sheet);
    if (!sheet) return;
    redoStack.push(op);
    applyRaw(sheet, op.addr, op.beforeRaw);
    recalc(sheet);
    markDirtyCell(op.sheet, op.addr);
    repaintAfterChange();
    markDirty();
    refreshHistory();
  };

  const redo = () => {
    const op = redoStack.pop();
    if (!op) return;
    const sheet = sheets.get(op.sheet);
    if (!sheet) return;
    undoStack.push(op);
    applyRaw(sheet, op.addr, op.afterRaw);
    recalc(sheet);
    markDirtyCell(op.sheet, op.addr);
    repaintAfterChange();
    markDirty();
    refreshHistory();
  };

  /* ── In-cell editor ────────────────────────────────────────────── */
  let editor: HTMLInputElement | null = null;
  let editingAddr = "";

  const closeEditorEl = () => {
    const node = gridWrap.querySelector(".si-office-cell-editor");
    node?.remove();
  };

  const commitEdit = (move: "down" | "up" | "right" | "left" | null) => {
    if (!editor) return;
    const target = editor;
    const raw = target.value;
    const addr = editingAddr;
    editor = null;
    editingAddr = "";
    closeEditorEl();
    const sheet = activeSheet();
    const { r, c } = coordOf(addr);
    selR = selR2 = Math.min(rows - 1, r);
    selC = selC2 = Math.min(cols - 1, c);
    editCell(sheet, addr, raw);
    paintSelection();
    if (move === "down") moveActive(1, 0);
    else if (move === "up") moveActive(-1, 0);
    else if (move === "right") moveActive(0, 1);
    else if (move === "left") moveActive(0, -1);
    gridWrap.focus({ preventScroll: true });
  };

  const cancelEdit = () => {
    if (!editor) return;
    editor = null;
    editingAddr = "";
    closeEditorEl();
    gridWrap.focus({ preventScroll: true });
    paintSelection();
  };

  const startEdit = (initial?: string) => {
    if (!editable) return;
    if (editor) commitEdit(null);
    const addr = addrOf(selR, selC);
    const td = tdMap.get(addr);
    if (!td) return;
    const cell = activeSheet().cells.get(addr);
    const value = initial !== undefined ? initial : cell ? cell.raw : "";
    const input = el("input", "si-office-cell-editor");
    input.type = "text";
    input.spellcheck = false;
    input.value = value;
    input.style.left = `${td.offsetLeft}px`;
    input.style.top = `${td.offsetTop}px`;
    input.style.width = `${Math.max(td.offsetWidth, 120)}px`;
    input.style.height = `${td.offsetHeight}px`;
    editingAddr = addr;
    editor = input;
    gridWrap.appendChild(input);
    input.focus();
    input.setSelectionRange(value.length, value.length);
    input.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Enter") {
        e.preventDefault();
        commitEdit(e.shiftKey ? "up" : "down");
      } else if (e.key === "Tab") {
        e.preventDefault();
        commitEdit(e.shiftKey ? "left" : "right");
      } else if (e.key === "Escape") {
        e.preventDefault();
        cancelEdit();
      }
    });
    input.addEventListener("blur", () => {
      if (editor === input) commitEdit(null);
    });
  };

  /* ── Selection events ──────────────────────────────────────────── */
  const onMouseDown = (e: MouseEvent) => {
    const target = e.target as HTMLElement;
    if (target.classList.contains("si-office-cell-editor")) return;
    if (editor) {
      commitEdit(null);
      return;
    }
    if (target.tagName.toLowerCase() === "th") {
      const colAttr = target.dataset.col;
      const rowAttr = target.dataset.row;
      if (target.classList.contains("si-xlsx-corner")) {
        setSelection(0, 0, rows - 1, cols - 1);
      } else if (colAttr !== undefined) {
        const c = Number(colAttr);
        setSelection(0, c, rows - 1, c);
      } else if (rowAttr !== undefined) {
        const r = Number(rowAttr);
        setSelection(r, 0, r, cols - 1);
      }
      gridWrap.focus({ preventScroll: true });
      e.preventDefault();
      return;
    }
    const td = target.closest("td[data-r]") as HTMLTableCellElement | null;
    if (!td) return;
    const r = Number(td.dataset.r);
    const c = Number(td.dataset.c);
    if (e.shiftKey) {
      selR2 = r;
      selC2 = c;
      paintSelection();
    } else {
      setSelection(r, c);
      dragging = true;
    }
    gridWrap.focus({ preventScroll: true });
    e.preventDefault();
  };

  const onMouseOver = (e: MouseEvent) => {
    if (!dragging) return;
    const td = (e.target as HTMLElement).closest("td[data-r]") as HTMLTableCellElement | null;
    if (!td) return;
    const r = Number(td.dataset.r);
    const c = Number(td.dataset.c);
    if (r === selR2 && c === selC2) return;
    selR2 = r;
    selC2 = c;
    paintSelection();
  };

  const endDrag = () => {
    dragging = false;
  };

  gridWrap.addEventListener("mousedown", onMouseDown);
  gridWrap.addEventListener("mouseover", onMouseOver);
  window.addEventListener("mouseup", endDrag);
  onDestroy(() => window.removeEventListener("mouseup", endDrag));

  page.addEventListener("dblclick", (e) => {
    const td = (e.target as HTMLElement).closest("td[data-r]");
    if (!td) return;
    startEdit();
  });

  /* ── Grid keyboard ─────────────────────────────────────────────── */
  gridWrap.addEventListener("keydown", (e) => {
    if (e.target !== gridWrap) return;
    const mod = e.ctrlKey || e.metaKey;
    if (mod && e.key.toLowerCase() === "a") {
      e.preventDefault();
      setSelection(0, 0, rows - 1, cols - 1);
      return;
    }
    if (mod && e.key.toLowerCase() === "z" && !e.shiftKey) {
      e.preventDefault();
      undo();
      return;
    }
    if (mod && (e.key.toLowerCase() === "y" || (e.key.toLowerCase() === "z" && e.shiftKey))) {
      e.preventDefault();
      redo();
      return;
    }
    if (mod && e.key.toLowerCase() === "s") {
      e.preventDefault();
      void save();
      return;
    }
    if (mod && e.key.toLowerCase() === "f") {
      e.preventDefault();
      env.findbar.open();
      return;
    }
    const extend = e.shiftKey;
    switch (e.key) {
      case "ArrowUp":
        e.preventDefault();
        moveActive(-1, 0, extend);
        return;
      case "ArrowDown":
        e.preventDefault();
        moveActive(1, 0, extend);
        return;
      case "ArrowLeft":
        e.preventDefault();
        moveActive(0, -1, extend);
        return;
      case "ArrowRight":
        e.preventDefault();
        moveActive(0, 1, extend);
        return;
      case "Tab":
        e.preventDefault();
        moveActive(0, e.shiftKey ? -1 : 1);
        return;
      case "Enter":
        e.preventDefault();
        moveActive(e.shiftKey ? -1 : 1, 0);
        return;
      case "PageDown":
        e.preventDefault();
        moveActive(15, 0, extend);
        return;
      case "PageUp":
        e.preventDefault();
        moveActive(-15, 0, extend);
        return;
      case "F2":
        e.preventDefault();
        startEdit();
        return;
      case "Delete":
      case "Backspace": {
        e.preventDefault();
        if (!editable) return;
        const { r1, r2, c1, c2 } = rect();
        const sheet = activeSheet();
        for (let r = r1; r <= r2; r++) {
          for (let c = c1; c <= c2; c++) {
            const addr = addrOf(r, c);
            if (sheet.cells.has(addr)) editCell(sheet, addr, "");
          }
        }
        return;
      }
      case "Escape":
        return;
      default:
        break;
    }
    if (!mod && !e.altKey && e.key.length === 1) {
      e.preventDefault();
      startEdit(e.key);
    }
  });

  /* ── Formula bar ───────────────────────────────────────────────── */
  const commitFormulaBar = (moveDown: boolean) => {
    if (!editable) return;
    const sheet = activeSheet();
    const raw = formulaInput.value;
    editCell(sheet, addrOf(selR, selC), raw);
    formulaInput.blur();
    if (moveDown) moveActive(1, 0);
    gridWrap.focus({ preventScroll: true });
  };

  formulaInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      commitFormulaBar(true);
    } else if (e.key === "Escape") {
      e.preventDefault();
      const cell = activeSheet().cells.get(addrOf(selR, selC));
      formulaInput.value = cell ? cell.raw : "";
      formulaInput.blur();
      gridWrap.focus({ preventScroll: true });
    }
  });
  formulaInput.addEventListener("blur", () => {
    if (!editable) return;
    const sheet = activeSheet();
    const cell = sheet.cells.get(addrOf(selR, selC));
    const raw = cell ? cell.raw : "";
    if (formulaInput.value !== raw) editCell(sheet, addrOf(selR, selC), formulaInput.value);
  });

  /* ── Stats / zoom ──────────────────────────────────────────────── */
  const updateStats = () => {
    const sheet = activeSheet();
    const clipped = sheet.usedRows > MAX_ROWS || sheet.usedCols > MAX_COLS;
    const dims = clipped ? `${MAX_ROWS}+ × ${MAX_COLS}+` : `${Math.max(sheet.usedRows, 1)} × ${Math.max(sheet.usedCols, 1)}`;
    env.status.setStats(`${sheet.name} · ${dims}`);
  };

  let zoomPct = 100;
  const applyZoom = (pct: number) => {
    zoomPct = clampZoom(pct);
    (page.style as unknown as { zoom: string }).zoom = String(zoomPct / 100);
    env.status.setLabel(zoomPct);
  };
  env.status.bind(
    (dir) => applyZoom(zoomPct + dir * 10),
    () => applyZoom((gridWrap.clientWidth / Math.max(1, table.offsetWidth)) * 100),
  );

  /* ── Sheet management ──────────────────────────────────────────── */
  const renderSheetTabs = () => {
    sheetbar.innerHTML = "";
    order.forEach((name) => {
      const tab = el("button", "si-office-sheet-tab" + (name === activeName ? " active" : ""), name);
      tab.type = "button";
      tab.title = name;
      tab.addEventListener("click", () => switchSheet(name));
      tab.addEventListener("dblclick", () => void renameSheet());
      sheetbar.appendChild(tab);
    });
    if (editable) {
      const add = el("button", "si-office-sheet-add", "+");
      add.type = "button";
      add.title = t("sessionInner.office.newSheet");
      add.setAttribute("aria-label", t("sessionInner.office.newSheet"));
      add.addEventListener("click", () => addSheet());
      sheetbar.appendChild(add);
    }
  };

  const switchSheet = (name: string) => {
    if (name === activeName || !sheets.has(name)) return;
    if (editor) commitEdit(null);
    activeName = name;
    selR = selC = selR2 = selC2 = 0;
    clearFindMarks();
    renderSheetTabs();
    buildGrid();
    updateStats();
    ribbon.refresh();
    if (editable) gridWrap.focus({ preventScroll: true });
  };

  const nextSheetName = (): string => {
    for (let n = 1; n < 10000; n++) {
      const candidate = `Sheet${n}`;
      if (!sheets.has(candidate)) return candidate;
    }
    return `Sheet${Date.now()}`;
  };

  const addSheet = () => {
    if (!editable) return;
    const name = nextSheetName();
    sheets.set(name, { name, cells: new Map(), usedRows: 0, usedCols: 0 });
    order.push(name);
    pendingAdded.push(name);
    markDirty();
    switchSheet(name);
  };

  const renameSheet = async () => {
    if (!editable) return;
    const current = activeName;
    const next = await Dialog.promptIn(
      env.root,
      t("sessionInner.office.renameSheet"),
      t("sessionInner.office.sheetNamePrompt"),
      current,
      { primary: t("dialog.save") },
    );
    if (next === null) return;
    const name = next.trim();
    if (name === current) return;
    const others = order.filter((n) => n !== current);
    if (!validSheetName(name, others)) {
      env.toast(t("sessionInner.office.sheetNameInvalid"), "error");
      return;
    }
    const model = sheets.get(current);
    if (!model) return;
    sheets.delete(current);
    model.name = name;
    sheets.set(name, model);
    order[order.indexOf(current)] = name;
    if (dirtyCells.has(current)) {
      const set = dirtyCells.get(current) as Set<string>;
      dirtyCells.delete(current);
      dirtyCells.set(name, set);
    }
    if (pendingAdded.includes(current)) {
      pendingAdded[pendingAdded.indexOf(current)] = name;
    } else if (pendingRenames.some((r) => r.to === current)) {
      const rn = pendingRenames.find((r) => r.to === current) as { from: string; to: string };
      rn.to = name;
    } else {
      pendingRenames.push({ from: current, to: name });
    }
    activeName = name;
    markDirty();
    renderSheetTabs();
    updateStats();
    ribbon.refresh();
  };

  const deleteSheet = async () => {
    if (!editable) return;
    if (order.length <= 1) {
      env.toast(t("sessionInner.office.sheetLastDelete"), "info");
      return;
    }
    const current = activeName;
    const ok = await Dialog.confirmIn(
      env.root,
      t("sessionInner.office.deleteSheet"),
      t("sessionInner.office.deleteSheetConfirm", { name: current }),
      { primary: t("sessionInner.office.deleteBtn") },
    );
    if (!ok) return;
    const idx = order.indexOf(current);
    order.splice(idx, 1);
    sheets.delete(current);
    dirtyCells.delete(current);
    if (pendingAdded.includes(current)) {
      pendingAdded.splice(pendingAdded.indexOf(current), 1);
    } else {
      const rnIdx = pendingRenames.findIndex((r) => r.to === current);
      if (rnIdx >= 0) {
        pendingRemoved.push(pendingRenames[rnIdx].from);
        pendingRenames.splice(rnIdx, 1);
      } else {
        pendingRemoved.push(current);
      }
    }
    markDirty();
    activeName = order[Math.min(idx, order.length - 1)];
    selR = selC = selR2 = selC2 = 0;
    clearFindMarks();
    renderSheetTabs();
    buildGrid();
    updateStats();
    ribbon.refresh();
  };

  /* ── AutoSum / clear / export ──────────────────────────────────── */
  const autoSum = () => {
    if (!editable) return;
    const sheet = activeSheet();
    let range: string | null = null;
    let start = -1;
    for (let r = selR - 1; r >= 0; r--) {
      const cell = sheet.cells.get(addrOf(r, selC));
      if (cell && typeof cell.value === "number" && !cell.err) start = r;
      else break;
    }
    if (start >= 0) range = `${addrOf(start, selC)}:${addrOf(selR - 1, selC)}`;
    else {
      let cStart = -1;
      for (let c = selC - 1; c >= 0; c--) {
        const cell = sheet.cells.get(addrOf(selR, c));
        if (cell && typeof cell.value === "number" && !cell.err) cStart = c;
        else break;
      }
      if (cStart >= 0) range = `${addrOf(selR, cStart)}:${addrOf(selR, selC - 1)}`;
    }
    if (!range) {
      startEdit("=SUM()");
      return;
    }
    editCell(sheet, addrOf(selR, selC), `=SUM(${range})`);
  };

  const clearSelection = () => {
    if (!editable) return;
    const { r1, r2, c1, c2 } = rect();
    const sheet = activeSheet();
    for (let r = r1; r <= r2; r++) {
      for (let c = c1; c <= c2; c++) {
        const addr = addrOf(r, c);
        if (sheet.cells.has(addr)) editCell(sheet, addr, "");
      }
    }
  };

  const exportCsv = () => {
    const sheet = activeSheet();
    const s = XLSX.utils.aoa_to_sheet(
      Array.from({ length: sheet.usedRows }, (_, r) =>
        Array.from({ length: sheet.usedCols }, (_, c) => {
          const cell = sheet.cells.get(addrOf(r, c));
          if (!cell) return undefined;
          return cell.err ? cell.err : cell.value;
        }),
      ),
    );
    const csv = XLSX.utils.sheet_to_csv(s);
    const blob = new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    const stem = env.fileName.replace(/\.[^.]+$/, "") || "sheet";
    a.download = `${stem} - ${sheet.name.replace(/[\\/:*?"<>|]/g, "_")}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  /* ── Batch commands: sort, insert / delete rows & columns, freeze ── */
  /**
   * Apply a map of addr → new raw through the same per-cell path as typing,
   * recording each changed address on the undo stack so Ctrl+Z reverts the
   * whole batch one cell at a time.
   */
  const applyChanges = (sheet: SheetModel, changes: Map<string, string>): boolean => {
    let changed = false;
    for (const [addr, raw] of changes) {
      const cur = sheet.cells.get(addr);
      const before = cur ? cur.raw : "";
      if (before === raw) continue;
      undoStack.push({ sheet: sheet.name, addr, beforeRaw: before, afterRaw: raw });
      if (undoStack.length > 300) undoStack.shift();
      applyRaw(sheet, addr, raw);
      markDirtyCell(sheet.name, addr);
      changed = true;
    }
    if (!changed) return false;
    redoStack.length = 0;
    recalc(sheet);
    repaintAfterChange();
    markDirty();
    refreshHistory();
    return true;
  };

  const recomputeUsed = (sheet: SheetModel) => {
    let mr = 0;
    let mc = 0;
    for (const addr of sheet.cells.keys()) {
      const { r, c } = coordOf(addr);
      if (r + 1 > mr) mr = r + 1;
      if (c + 1 > mc) mc = c + 1;
    }
    sheet.usedRows = mr;
    sheet.usedCols = mc;
  };

  /** Insert or delete the row band of the selection top / the column band of its left edge. */
  const shiftBand = (axis: "row" | "col", mode: "insert" | "delete") => {
    if (!editable) return;
    const sheet = activeSheet();
    const { r1, c1 } = rect();
    const at = axis === "row" ? r1 : c1;
    const limit = axis === "row" ? MAX_ROWS : MAX_COLS;
    const used = axis === "row" ? sheet.usedRows : sheet.usedCols;
    if (mode === "delete" && at >= used) return;
    if (mode === "insert" && used + 1 > limit) return;
    const changes = new Map<string, string>();
    /* Destinations of the shifted band are rows/cols [at .. used] — only those can differ. */
    const scanR = axis === "row" ? used : Math.max(used, 1);
    const scanC = axis === "row" ? Math.max(sheet.usedCols, 1) : used;
    for (let r = 0; r < Math.min(scanR + (axis === "row" ? 1 : 0), MAX_ROWS); r++) {
      for (let c = 0; c < Math.min(scanC + (axis === "col" ? 1 : 0), MAX_COLS); c++) {
        if (axis === "row" ? r < at : c < at) continue;
        const idx = axis === "row" ? r : c;
        let srcIdx: number | null = idx;
        if (mode === "insert") srcIdx = idx === at ? null : idx - 1;
        else srcIdx = idx + 1;
        const dest = axis === "row" ? addrOf(r, c) : addrOf(r, c);
        let raw = "";
        if (srcIdx !== null) {
          if (srcIdx < 0 || srcIdx >= limit) raw = "";
          else {
            const srcAddr = axis === "row" ? addrOf(srcIdx, c) : addrOf(r, srcIdx);
            raw = sheet.cells.get(srcAddr)?.raw ?? "";
          }
        }
        const curRaw = sheet.cells.get(dest)?.raw ?? "";
        if (raw !== curRaw) changes.set(dest, raw);
      }
    }
    if (changes.size === 0) return;
    applyChanges(sheet, changes);
    recomputeUsed(sheet);
    repaintAll();
    paintSelection();
    updateStats();
  };

  const sortSelection = (dir: 1 | -1) => {
    if (!editable) return;
    const sheet = activeSheet();
    const { r1, c1, r2, c2 } = rect();
    if (r1 === r2) return;
    /* Excel sorts the selection by the active cell's column (within the band). */
    const keyCol = Math.min(Math.max(selC, c1), c2);
    const keyOf = (r: number): Scalar => {
      const cell = sheet.cells.get(addrOf(r, keyCol));
      if (!cell || cell.err) return null;
      return cell.value;
    };
    const rowOrder: number[] = [];
    for (let r = r1; r <= r2; r++) rowOrder.push(r);
    rowOrder.sort((a, b) => {
      const va = keyOf(a);
      const vb = keyOf(b);
      if (va === null && vb === null) return dir * (a - b);
      if (va === null) return 1;
      if (vb === null) return -1;
      if (typeof va === "number" && typeof vb === "number") return dir * (va - vb) || dir * (a - b);
      const sa = String(va).toLowerCase();
      const sb = String(vb).toLowerCase();
      return dir * sa.localeCompare(sb, undefined, { numeric: true }) || dir * (a - b);
    });
    const changes = new Map<string, string>();
    for (let i = 0; i < rowOrder.length; i++) {
      const srcRow = rowOrder[i];
      const destRow = r1 + i;
      if (srcRow === destRow) continue;
      for (let c = c1; c <= c2; c++) {
        changes.set(addrOf(destRow, c), sheet.cells.get(addrOf(srcRow, c))?.raw ?? "");
      }
    }
    applyChanges(sheet, changes);
    repaintAll();
    paintSelection();
    updateStats();
  };

  let freezeTop = false;
  const toggleFreezeTop = () => {
    freezeTop = !freezeTop;
    page.classList.toggle("freeze-top", freezeTop);
    ribbon.refresh();
  };

  /* ── Find across cells ─────────────────────────────────────────── */
  let findAddrs: string[] = [];
  let findIdx = -1;
  let findQuery = "";

  const clearFindMarks = () => {
    tdMap.forEach((td) => td.classList.remove("si-xlsx-hit", "si-xlsx-hit-current"));
    findAddrs = [];
    findIdx = -1;
    findQuery = "";
  };

  const focusFindHit = () => {
    tdMap.forEach((td) => td.classList.remove("si-xlsx-hit-current"));
    if (findIdx < 0 || findIdx >= findAddrs.length) return;
    const addr = findAddrs[findIdx];
    const { r, c } = coordOf(addr);
    selR = selR2 = Math.min(rows - 1, r);
    selC = selC2 = Math.min(cols - 1, c);
    paintSelection();
    scrollActiveIntoView();
    tdMap.get(addr)?.classList.add("si-xlsx-hit-current");
    env.findbar.setCount(findIdx, findAddrs.length);
  };

  const finder: FindImpl = {
    search: (q) => {
      tdMap.forEach((td) => td.classList.remove("si-xlsx-hit", "si-xlsx-hit-current"));
      findAddrs = [];
      findIdx = -1;
      findQuery = q.toLowerCase();
      if (!findQuery) return 0;
      const sheet = activeSheet();
      const hits: Array<{ addr: string; r: number; c: number }> = [];
      for (const [addr, cell] of sheet.cells) {
        if (displayText(cell).toLowerCase().includes(findQuery)) {
          const { r, c } = coordOf(addr);
          hits.push({ addr, r, c });
        }
      }
      hits.sort((a, b) => a.r - b.r || a.c - b.c);
      findAddrs = hits.map((h) => h.addr);
      for (const h of hits) tdMap.get(h.addr)?.classList.add("si-xlsx-hit");
      if (findAddrs.length) {
        findIdx = 0;
        focusFindHit();
      }
      return findAddrs.length;
    },
    step: (dir) => {
      if (!findAddrs.length) return;
      findIdx = (findIdx + dir + findAddrs.length) % findAddrs.length;
      focusFindHit();
    },
    clear: () => {
      tdMap.forEach((td) => td.classList.remove("si-xlsx-hit", "si-xlsx-hit-current"));
      findAddrs = [];
      findIdx = -1;
      findQuery = "";
    },
  };
  env.bindFind(finder);

  /* ── Save ──────────────────────────────────────────────────────── */
  const normalizedOps = () => {
    const renames: Array<{ from: string; to: string }> = [];
    for (const rn of pendingRenames) {
      const prev = renames.find((x) => x.to === rn.from);
      if (prev) prev.to = rn.to;
      else renames.push({ ...rn });
    }
    const removed = pendingRemoved.map((name) => renames.find((x) => x.to === name)?.from ?? name);
    return { add: [...pendingAdded], renames: renames.filter((r) => !removed.includes(r.to)), remove: removed };
  };

  const save = async (): Promise<boolean> => {
    if (!editable) return false;
    const bridge = shellBridge();
    if (!env.filePath || !bridge?.writeFileBase64) {
      env.toast(t("sessionInner.office.saveFailed"), "error");
      return false;
    }
    try {
      const edits: SheetCellEdits[] = [];
      for (const [sheetName, addrs] of dirtyCells) {
        const sheet = sheets.get(sheetName);
        if (!sheet) continue;
        const cells: CellWrite[] = [...addrs].map((addr) => toWrite(addr, sheet.cells.get(addr)));
        if (cells.length) edits.push({ name: sheetName, cells });
      }
      const ops = normalizedOps();
      const bytes = await applyWorkbookEdits(env.bytes, edits, ops);
      const ok = await bridge.writeFileBase64(env.filePath, bytesToBase64(bytes));
      if (!ok) {
        env.toast(t("sessionInner.office.saveFailed"), "error");
        return false;
      }
      env.bytes = bytes;
      dirtyCells.clear();
      pendingAdded.length = 0;
      pendingRemoved.length = 0;
      pendingRenames.length = 0;
      dirty = false;
      env.setDirty(false);
      env.quick.refresh();
      env.toast(t("sessionInner.office.savedToast"), "success");
      return true;
    } catch (err) {
      env.toast(`${t("sessionInner.office.saveFailed")} · ${err instanceof Error ? err.message : String(err)}`, "error");
      return false;
    }
  };

  /* ── Ribbon ────────────────────────────────────────────────────── */
  const pages: RibbonPageSpec[] = [
    {
      id: "home",
      label: t("sessionInner.office.home"),
      groups: [
        {
          caption: t("sessionInner.office.editing"),
          items: [
            { type: "big", icon: "sigma", label: t("sessionInner.office.autoSum"), disabled: () => !editable, onClick: autoSum },
            {
              type: "column",
              items: [
                {
                  type: "row",
                  items: [
                    {
                      type: "small",
                      icon: "undo-2",
                      title: t("sessionInner.office.undo"),
                      disabled: () => !editable || undoStack.length === 0,
                      onClick: undo,
                    },
                    {
                      type: "small",
                      icon: "redo-2",
                      title: t("sessionInner.office.redo"),
                      disabled: () => !editable || redoStack.length === 0,
                      onClick: redo,
                    },
                  ],
                },
                {
                  type: "small",
                  icon: "eraser",
                  label: t("sessionInner.office.clearContents"),
                  disabled: () => !editable,
                  onClick: clearSelection,
                },
                { type: "small", icon: "search", label: t("sessionInner.office.find"), onClick: () => env.findbar.open() },
              ],
            },
          ],
        },
        {
          caption: t("sessionInner.office.sheet"),
          items: [
            {
              type: "column",
              items: [
                { type: "small", icon: "plus", label: t("sessionInner.office.newSheet"), disabled: () => !editable, onClick: addSheet },
                {
                  type: "small",
                  icon: "pencil",
                  label: t("sessionInner.office.renameSheet"),
                  disabled: () => !editable,
                  onClick: () => void renameSheet(),
                },
                {
                  type: "small",
                  icon: "trash-2",
                  label: t("sessionInner.office.deleteSheet"),
                  disabled: () => !editable || order.length <= 1,
                  onClick: () => void deleteSheet(),
                },
              ],
            },
          ],
        },
        {
          caption: t("sessionInner.office.cellsGroup"),
          items: [
            {
              type: "column",
              items: [
                {
                  type: "row",
                  items: [
                    {
                      type: "small",
                      icon: "arrow-up-narrow-wide",
                      label: t("sessionInner.office.sortAsc"),
                      disabled: () => !editable,
                      onClick: () => sortSelection(1),
                    },
                    {
                      type: "small",
                      icon: "arrow-down-wide-narrow",
                      label: t("sessionInner.office.sortDesc"),
                      disabled: () => !editable,
                      onClick: () => sortSelection(-1),
                    },
                  ],
                },
                {
                  type: "row",
                  items: [
                    {
                      type: "small",
                      icon: "between-horizontal-start",
                      title: t("sessionInner.office.insertRow"),
                      disabled: () => !editable,
                      onClick: () => shiftBand("row", "insert"),
                    },
                    {
                      type: "small",
                      icon: "between-horizontal-end",
                      title: t("sessionInner.office.deleteRow"),
                      disabled: () => !editable,
                      onClick: () => shiftBand("row", "delete"),
                    },
                    {
                      type: "small",
                      icon: "between-vertical-start",
                      title: t("sessionInner.office.insertCol"),
                      disabled: () => !editable,
                      onClick: () => shiftBand("col", "insert"),
                    },
                    {
                      type: "small",
                      icon: "between-vertical-end",
                      title: t("sessionInner.office.deleteCol"),
                      disabled: () => !editable,
                      onClick: () => shiftBand("col", "delete"),
                    },
                  ],
                },
              ],
            },
          ],
        },
        {
          caption: t("sessionInner.office.export"),
          items: [{ type: "big", icon: "download", label: t("sessionInner.office.exportCsv"), onClick: exportCsv }],
        },
      ],
    },
    {
      id: "view",
      label: t("sessionInner.office.view"),
      groups: [
        {
          caption: t("sessionInner.office.window"),
          items: [
            {
              type: "big",
              icon: "rows-3",
              label: t("sessionInner.office.freezeTop"),
              disabled: () => !editable,
              onClick: toggleFreezeTop,
              active: () => freezeTop,
            },
          ],
        },
        {
          caption: t("sessionInner.office.zoom"),
          items: [
            { type: "big", icon: "zoom-out", label: t("sessionInner.office.zoomOut"), onClick: () => applyZoom(zoomPct - 10) },
            { type: "big", icon: "zoom-in", label: t("sessionInner.office.zoomIn"), onClick: () => applyZoom(zoomPct + 10) },
            { type: "big", icon: "move-horizontal", label: t("sessionInner.office.fitWidth"), onClick: () => applyZoom((gridWrap.clientWidth / Math.max(1, table.offsetWidth)) * 100) },
          ],
        },
      ],
    },
  ];

  const ribbon = env.installRibbon(pages);

  /* ── Title bar / keys ──────────────────────────────────────────── */
  env.quick.bind({
    undo,
    redo,
    save: () => {
      void save();
    },
    reveal: () => {
      if (env.filePath) void shellBridge()?.revealPath?.(env.filePath);
    },
  });
  env.setHistory(() => undoStack.length > 0, () => redoStack.length > 0);
  env.quick.setEditable(editable);

  const onKeyDown = (e: KeyboardEvent) => {
    if (!env.root.isConnected || env.root.getClientRects().length === 0) return;
    const mod = e.ctrlKey || e.metaKey;
    if (mod && e.key.toLowerCase() === "s") {
      e.preventDefault();
      void save();
    } else if (mod && e.key.toLowerCase() === "f") {
      e.preventDefault();
      env.findbar.open();
    }
  };
  document.addEventListener("keydown", onKeyDown);
  onDestroy(() => document.removeEventListener("keydown", onKeyDown));

  /* Initial paint */
  renderSheetTabs();
  buildGrid();
  updateStats();
  env.quick.setDirty(false);
  ribbon.refresh();
  if (editable) gridWrap.focus({ preventScroll: true });

  return {
    destroy: () => {
      cleanups.forEach((fn) => fn());
    },
  };
}