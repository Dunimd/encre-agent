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
 * In-place .xlsx package surgery for the Office viewer's Excel app.
 *
 * Saving an edited workbook must not strip the formatting, charts, images,
 * merged cells or theme the original file carried — a full SheetJS rewrite
 * would drop everything the community build cannot serialise. Instead this
 * module opens the original package with JSZip and edits only the parts that
 * changed: individual `<c>` cells of the touched worksheets (value, formula,
 * cached result), `<dimension>`, row insertion, and — for sheet management —
 * `workbook.xml`, its relationships and `[Content_Types].xml`.
 *
 * Everything else in the archive is copied through untouched.
 */

import JSZip from "jszip";

const XML_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const DOC_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const REL_TYPE_WS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet";
const CT_WS = "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml";

/** Final state of one edited cell. */
export interface CellWrite {
  addr: string;
  /** Cell type: number, inline string, formula string result, boolean, error, or clear. */
  t: "n" | "inlineStr" | "str" | "b" | "e" | "empty";
  /** Serialised cached value (`"1"`, `"text"`, `"1"`/`"0"`, `"#DIV/0!"`). */
  v?: string;
  /** Formula text without the leading `=`. */
  f?: string;
}

export interface SheetCellEdits {
  name: string;
  cells: CellWrite[];
}

export interface SheetManageOps {
  /** New sheets appended in order. */
  add?: string[];
  /** Rename existing sheets, in order (each rom is the on-disk name). */
  renames?: Array<{ from: string; to: string }>;
  /** Delete existing sheets (never the last one — the caller guards). */
  remove?: string[];
}

interface SheetEntry {
  name: string;
  path: string;
  xml: string;
}

function parseXml(text: string, mime = "application/xml"): Document {
  const doc = new DOMParser().parseFromString(text, mime as DOMParserSupportedType);
  const err = (doc as unknown as { getElementsByTagName(tag: string): ArrayLike<unknown> }).getElementsByTagName("parsererror");
  if (err && err.length > 0) throw new Error("Invalid XML in workbook package");
  return doc;
}

function serializeXml(doc: Document): string {
  return new XMLSerializer().serializeToString(doc);
}

function normalizeTarget(target: string): string {
  let t = target.replace(/\\/g, "/");
  if (t.startsWith("/")) return t.slice(1);
  if (!t.startsWith("xl/")) t = `xl/${t}`;
  return t;
}

/** Resolve the worksheets of a package: name → zip path + XML text. */
async function readSheets(zip: JSZip): Promise<{ entries: SheetEntry[]; workbookXml: string; workbookPath: string }> {
  const workbookFile = zip.file("xl/workbook.xml");
  const relsFile = zip.file("xl/_rels/workbook.xml.rels");
  if (!workbookFile || !relsFile) throw new Error("Not a valid .xlsx workbook");
  const workbookXml = await workbookFile.async("string");
  const relsXml = await relsFile.async("string");
  const wbDoc = parseXml(workbookXml);
  const relDoc = parseXml(relsXml);
  const relTargets = new Map<string, string>();
  for (const rel of Array.from(relDoc.getElementsByTagName("Relationship"))) {
    const id = rel.getAttribute("Id") || "";
    const target = rel.getAttribute("Target") || "";
    if (id && target) relTargets.set(id, normalizeTarget(target));
  }
  const entries: SheetEntry[] = [];
  for (const sheet of Array.from(wbDoc.getElementsByTagName("sheet"))) {
    const name = sheet.getAttribute("name") || "";
    const rid = sheet.getAttributeNS(DOC_REL_NS, "id") || sheet.getAttribute("r:id") || "";
    const path = relTargets.get(rid);
    if (!name || !path) continue;
    const file = zip.file(path);
    if (!file) continue;
    entries.push({ name, path, xml: await file.async("string") });
  }
  return { entries, workbookXml, workbookPath: "xl/workbook.xml" };
}

function colIndex(letters: string): number {
  let n = 0;
  for (const ch of letters.toUpperCase()) n = n * 26 + (ch.charCodeAt(0) - 64);
  return n - 1;
}

function colLetters(idx: number): string {
  let n = idx + 1;
  let s = "";
  while (n > 0) {
    const r = (n - 1) % 26;
    s = String.fromCharCode(65 + r) + s;
    n = Math.floor((n - 1) / 26);
  }
  return s;
}

function decodeRef(ref: string): { c1: number; r1: number; c2: number; r2: number } | null {
  const m = /^([A-Za-z]+)(\d+)(?::([A-Za-z]+)(\d+))?$/.exec(ref.trim());
  if (!m) return null;
  const c1 = colIndex(m[1]);
  const r1 = parseInt(m[2], 10) - 1;
  const c2 = m[3] ? colIndex(m[3]) : c1;
  const r2 = m[4] ? parseInt(m[4], 10) - 1 : r1;
  return { c1: Math.min(c1, c2), r1: Math.min(r1, r2), c2: Math.max(c1, c2), r2: Math.max(r1, r2) };
}

function computeCells(addr: string): { c: number; r: number } | null {
  const m = /^([A-Za-z]+)(\d+)$/.exec(addr);
  if (!m) return null;
  return { c: colIndex(m[1]), r: parseInt(m[2], 10) - 1 };
}

/** Ensure a `<row r="N">` element exists in sheet order; returns it. */
function ensureRow(doc: Document, sheetData: Element, rowNum: number): Element {
  const rows = Array.from(sheetData.getElementsByTagName("row"));
  for (const row of rows) {
    if (parseInt(row.getAttribute("r") || "0", 10) === rowNum) return row;
  }
  const row = doc.createElement("row");
  row.setAttribute("r", String(rowNum));
  for (const existing of rows) {
    const r = parseInt(existing.getAttribute("r") || "0", 10);
    if (r > rowNum) {
      sheetData.insertBefore(row, existing);
      return row;
    }
  }
  sheetData.appendChild(row);
  return row;
}

function applyCell(doc: Document, sheetData: Element, edit: CellWrite): { c: number; r: number } | null {
  const pos = computeCells(edit.addr.toUpperCase());
  if (!pos) return null;
  const addr = edit.addr.toUpperCase();
  const cells = Array.from(sheetData.getElementsByTagName("c"));
  let cell: Element | null = null;
  for (const c of cells) {
    if ((c.getAttribute("r") || "").toUpperCase() === addr) {
      cell = c;
      break;
    }
  }
  if (edit.t === "empty") {
    if (cell && cell.parentNode) cell.parentNode.removeChild(cell);
    return pos;
  }
  if (!cell) {
    // Cells live inside a <row>; create the row at its sorted position if
    // the sheet has no row element for this address yet.
    const targetRow = ensureRow(doc, sheetData, pos.r + 1);
    cell = doc.createElement("c");
    cell.setAttribute("r", addr);
    const rowCells = Array.from(targetRow.getElementsByTagName("c"));
    let inserted = false;
    for (const existing of rowCells) {
      const ep = computeCells((existing.getAttribute("r") || "").toUpperCase());
      if (ep && ep.c > pos.c) {
        targetRow.insertBefore(cell, existing);
        inserted = true;
        break;
      }
    }
    if (!inserted) targetRow.appendChild(cell);
  }
  // Clear children and type attribute before writing the new state.
  while (cell.firstChild) cell.removeChild(cell.firstChild);
  cell.removeAttribute("t");
  cell.removeAttribute("cm");
  cell.removeAttribute("vm");
  if (edit.f !== undefined) {
    const f = doc.createElement("f");
    f.appendChild(doc.createTextNode(edit.f));
    cell.appendChild(f);
  }
  if (edit.t === "inlineStr") {
    cell.setAttribute("t", "inlineStr");
    const is = doc.createElement("is");
    const t = doc.createElement("t");
    t.setAttribute("xml:space", "preserve");
    t.appendChild(doc.createTextNode(edit.v ?? ""));
    is.appendChild(t);
    cell.appendChild(is);
  } else {
    const v = doc.createElement("v");
    if (edit.t === "str") cell.setAttribute("t", "str");
    else if (edit.t === "b") cell.setAttribute("t", "b");
    else if (edit.t === "e") cell.setAttribute("t", "e");
    v.appendChild(doc.createTextNode(edit.v ?? ""));
    cell.appendChild(v);
  }
  return pos;
}

function expandDimension(doc: Document, points: Array<{ c: number; r: number }>): void {
  if (!points.length) return;
  const dim = doc.getElementsByTagName("dimension")[0];
  if (!dim) return;
  const cur = decodeRef(dim.getAttribute("ref") || "A1");
  let c1 = cur ? cur.c1 : Infinity;
  let r1 = cur ? cur.r1 : Infinity;
  let c2 = cur ? cur.c2 : -1;
  let r2 = cur ? cur.r2 : -1;
  for (const p of points) {
    c1 = Math.min(c1, p.c);
    r1 = Math.min(r1, p.r);
    c2 = Math.max(c2, p.c);
    r2 = Math.max(r2, p.r);
  }
  if (!Number.isFinite(c1) || c2 < 0) return;
  dim.setAttribute("ref", `${colLetters(c1)}${r1 + 1}:${colLetters(c2)}${r2 + 1}`);
}

/** Find the `<sheet>` element of workbook.xml by name. */
function findSheetNode(wbDoc: Document, name: string): Element | null {
  for (const s of Array.from(wbDoc.getElementsByTagName("sheet"))) {
    if ((s.getAttribute("name") || "") === name) return s;
  }
  return null;
}

/**
 * Apply cell edits and optional sheet management to an .xlsx package.
 *
 * @param bytes Original package bytes.
 * @param edits Per-sheet final cell states.
 * @param ops   Optional sheet add / rename / remove operations.
 * @returns The new package bytes.
 */
export async function applyWorkbookEdits(
  bytes: Uint8Array,
  edits: SheetCellEdits[],
  ops: SheetManageOps = {},
): Promise<Uint8Array> {
  const zip = await JSZip.loadAsync(bytes);
  const { entries, workbookXml } = await readSheets(zip);
  const wbDoc = parseXml(workbookXml);
  const relsDoc = parseXml(await zip.file("xl/_rels/workbook.xml.rels")!.async("string"));
  const ctDoc = parseXml(await zip.file("[Content_Types].xml")!.async("string"));
  let wbDirty = false;
  let relsDirty = false;
  let ctDirty = false;

  const pathOfSheet = new Map<string, string>();
  for (const e of entries) pathOfSheet.set(e.name, e.path);

  /* ── Sheet management (ran before cell edits so renames apply to edits) ── */
  for (const rn of ops.renames ?? []) {
    if (rn.from === rn.to) continue;
    const node = findSheetNode(wbDoc, rn.from);
    if (!node) throw new Error(`Sheet not found: ${rn.from}`);
    node.setAttribute("name", rn.to);
    wbDirty = true;
    for (const e of entries) if (e.name === rn.from) e.name = rn.to;
    for (const ed of edits) if (ed.name === rn.from) ed.name = rn.to;
    pathOfSheet.delete(rn.from);
    pathOfSheet.set(rn.to, entries.find((e) => e.name === rn.to)?.path || "");
  }

  if (ops.remove?.length) {
    for (const name of ops.remove) {
      const node = findSheetNode(wbDoc, name);
      if (!node) continue;
      const rid = node.getAttributeNS(DOC_REL_NS, "id") || node.getAttribute("r:id") || "";
      let targetPath = "";
      const relNodes = Array.from(relsDoc.getElementsByTagName("Relationship"));
      for (const rel of relNodes) {
        if ((rel.getAttribute("Id") || "") === rid) {
          targetPath = normalizeTarget(rel.getAttribute("Target") || "");
          rel.parentNode?.removeChild(rel);
          relsDirty = true;
          break;
        }
      }
      node.parentNode?.removeChild(node);
      wbDirty = true;
      if (targetPath) {
        zip.remove(targetPath);
        for (const ov of Array.from(ctDoc.getElementsByTagName("Override"))) {
          if ((ov.getAttribute("PartName") || "") === `/${targetPath}`) {
            ov.parentNode?.removeChild(ov);
            ctDirty = true;
            break;
          }
        }
      }
      const i = entries.findIndex((e) => e.name === name);
      if (i >= 0) entries.splice(i, 1);
      pathOfSheet.delete(name);
    }
  }

  if (ops.add?.length) {
    const sheetsEl = wbDoc.getElementsByTagName("sheets")[0];
    if (!sheetsEl) throw new Error("Workbook has no <sheets> element");
    let maxSheetId = 0;
    for (const s of Array.from(wbDoc.getElementsByTagName("sheet"))) {
      maxSheetId = Math.max(maxSheetId, parseInt(s.getAttribute("sheetId") || "0", 10));
    }
    const relsEl = relsDoc.documentElement;
    let maxRel = 0;
    for (const rel of Array.from(relsDoc.getElementsByTagName("Relationship"))) {
      const m = /^rId(\d+)$/.exec(rel.getAttribute("Id") || "");
      if (m) maxRel = Math.max(maxRel, parseInt(m[1], 10));
    }
    let sheetNum = 1;
    for (const name of ops.add) {
      while (zip.file(`xl/worksheets/sheet${sheetNum}.xml`)) sheetNum++;
      const path = `xl/worksheets/sheet${sheetNum}.xml`;
      const xml = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="${XML_NS}"><dimension ref="A1"/><sheetViews><sheetView workbookViewId="0"/></sheetViews><sheetFormatPr defaultRowHeight="15"/><sheetData/></worksheet>`;
      zip.file(path, xml);
      const rid = `rId${++maxRel}`;
      const rel = relsDoc.createElement("Relationship");
      rel.setAttribute("Id", rid);
      rel.setAttribute("Type", REL_TYPE_WS);
      rel.setAttribute("Target", `worksheets/sheet${sheetNum}.xml`);
      relsEl.appendChild(rel);
      const sheet = wbDoc.createElement("sheet");
      sheet.setAttribute("name", name);
      sheet.setAttribute("sheetId", String(++maxSheetId));
      sheet.setAttribute("r:id", rid);
      sheetsEl.appendChild(sheet);
      const ov = ctDoc.createElement("Override");
      ov.setAttribute("PartName", `/${path}`);
      ov.setAttribute("ContentType", CT_WS);
      ctDoc.documentElement.appendChild(ov);
      entries.push({ name, path, xml });
      pathOfSheet.set(name, path);
      wbDirty = true;
      relsDirty = true;
      ctDirty = true;
      sheetNum++;
    }
  }

  /* ── Cell edits per worksheet ─────────────────────────────────────── */
  for (const edit of edits) {
    if (!edit.cells.length) continue;
    const path = pathOfSheet.get(edit.name) || `xl/worksheets/sheet.xml`;
    const entry = entries.find((e) => e.name === edit.name);
    if (!entry) throw new Error(`Sheet not found: ${edit.name}`);
    const doc = parseXml(entry.xml);
    const sheetData = doc.getElementsByTagName("sheetData")[0];
    if (!sheetData) continue;
    const touched: Array<{ c: number; r: number }> = [];
    for (const cell of edit.cells) {
      const pos = applyCell(doc, sheetData, cell);
      if (pos) touched.push(pos);
    }
    expandDimension(doc, touched);
    entry.xml = serializeXml(doc);
    zip.file(path, entry.xml);
  }

  if (wbDirty) zip.file("xl/workbook.xml", serializeXml(wbDoc));
  if (relsDirty) zip.file("xl/_rels/workbook.xml.rels", serializeXml(relsDoc));
  if (ctDirty) zip.file("[Content_Types].xml", serializeXml(ctDoc));

  return zip.generateAsync({ type: "uint8array", compression: "DEFLATE" });
}