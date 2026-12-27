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
 * PresentationML (.pptx) text editing for the Office viewer's Slides app.
 *
 * The viewer renders slides through pptx-to-html, which is lossy in the
 * reverse direction. Instead of rebuilding the deck (and losing its theme,
 * masters and layout), this module maps each rendered text block back to its
 * `<a:p>` paragraph in the original slide XML and, on save, rewrites only the
 * text runs (`<a:t>`) of the paragraphs the user actually edited. Everything
 * else in the package is copied through untouched.
 *
 * A paragraph is editable only when it is plain runs — no soft line breaks
 * (`<a:br/>`) and no fields (`<a:fld>`) — so replacing its runs never drops
 * slide numbers or dates.
 */

import JSZip from "jszip";

const R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main";

export interface SlideParagraph {
  /** Plain text of the paragraph (all `<a:t>` runs joined). */
  text: string;
  /** True when the paragraph can be rewritten without losing content. */
  editable: boolean;
  /** Direct formatting read from the paragraph's first run / pPr. */
  format?: ParagraphFormat;
}

export interface SlideTextEdit {
  /** Slide index in presentation order (0-based). */
  slide: number;
  /** Paragraph index in slide XML document order. */
  paragraph: number;
  text: string;
}

/** Direct character / paragraph formatting patch (all values optional). */
export interface ParagraphFormat {
  /** Font family (`a:latin` / `a:ea` typeface). */
  typeface?: string | null;
  /** Font size in hundredths of a point (2400 = 24 pt). */
  sz?: number | null;
  bold?: boolean | null;
  italic?: boolean | null;
  underline?: boolean | null;
  strike?: boolean | null;
  /** Text colour, hex without '#'. */
  color?: string | null;
  /** Highlight colour, hex without '#'. */
  highlight?: string | null;
  /** Paragraph alignment: l / ctr / r / just. */
  align?: "l" | "ctr" | "r" | "just" | null;
  /** Bullet style: bullet (char •), number (arabicPeriod) or null to remove. */
  list?: "bullet" | "number" | null;
  /** Line spacing as percentage (100 = single). */
  lineSpacing?: number | null;
  /** Baseline offset: 0 normal, >0 superscript (e.g. 30000), <0 subscript. */
  baseline?: number | null;
  /** Left indent in EMU (`a:pPr/@marL`). */
  indent?: number | null;
  /** Reset all character and paragraph formatting on the paragraph. */
  clear?: boolean;
}

export interface SlideFormatEdit {
  slide: number;
  paragraph: number;
  format: ParagraphFormat;
}

function parseXml(text: string): Document {
  return new DOMParser().parseFromString(text, "application/xml");
}

function serializeXml(doc: Document): string {
  return new XMLSerializer().serializeToString(doc);
}

function normalizeTarget(target: string): string {
  let t = target.replace(/\\/g, "/");
  if (t.startsWith("/")) return t.slice(1);
  if (!t.startsWith("ppt/")) t = `ppt/${t}`;
  return t;
}

/** Resolve slide XML paths in presentation order. */
export async function listSlidePaths(bytes: Uint8Array): Promise<string[]> {
  const zip = await JSZip.loadAsync(bytes);
  const presFile = zip.file("ppt/presentation.xml");
  const relsFile = zip.file("ppt/_rels/presentation.xml.rels");
  if (!presFile || !relsFile) throw new Error("Not a valid .pptx presentation");
  const pres = parseXml(await presFile.async("string"));
  const rels = parseXml(await relsFile.async("string"));
  const targets = new Map<string, string>();
  for (const rel of Array.from(rels.getElementsByTagName("Relationship"))) {
    const id = rel.getAttribute("Id") || "";
    const target = rel.getAttribute("Target") || "";
    if (id && target) targets.set(id, normalizeTarget(target));
  }
  const out: string[] = [];
  for (const sld of Array.from(pres.getElementsByTagName("p:sldId"))) {
    const rid = sld.getAttributeNS(R_NS, "id") || sld.getAttribute("r:id") || "";
    const path = targets.get(rid);
    if (path) out.push(path);
  }
  return out;
}

function childByLocal(parent: Element | null, local: string): Element | null {
  if (!parent) return null;
  for (const n of Array.from(parent.childNodes)) {
    if (n.nodeType !== 1) continue;
    const el = n as Element;
    if ((el.localName || el.nodeName).replace(/^.*:/, "") === local) return el;
  }
  return null;
}

function removeChildren(parent: Element, local: string): void {
  for (const n of Array.from(parent.childNodes)) {
    if (n.nodeType !== 1) continue;
    const el = n as Element;
    if ((el.localName || el.nodeName).replace(/^.*:/, "") === local) parent.removeChild(el);
  }
}

/** Direct formatting read from a paragraph (first run rPr + pPr). */
export function readParagraphFormat(p: Element): ParagraphFormat {
  const f: ParagraphFormat = {};
  const pPr = childByLocal(p, "pPr");
  if (pPr) {
    const algn = pPr.getAttribute("algn");
    if (algn === "l" || algn === "ctr" || algn === "r" || algn === "just") f.align = algn;
    if (childByLocal(pPr, "buChar")) f.list = "bullet";
    else if (childByLocal(pPr, "buAutoNum")) f.list = "number";
    const marL = parseInt(pPr.getAttribute("marL") || "", 10);
    if (!Number.isNaN(marL) && marL !== 0) f.indent = marL;
    const spc = childByLocal(childByLocal(pPr, "lnSpc"), "spcPct");
    const val = spc ? parseInt(spc.getAttribute("val") || "", 10) : NaN;
    if (!Number.isNaN(val)) f.lineSpacing = Math.round(val / 1000);
  }
  const run = childByLocal(p, "r");
  const rPr = childByLocal(run, "rPr");
  if (rPr) {
    if (rPr.getAttribute("b") === "1") f.bold = true;
    if (rPr.getAttribute("i") === "1") f.italic = true;
    if (rPr.getAttribute("u") && rPr.getAttribute("u") !== "none") f.underline = true;
    if (rPr.getAttribute("strike") && rPr.getAttribute("strike") !== "noStrike") f.strike = true;
    const base = parseInt(rPr.getAttribute("baseline") || "", 10);
    if (!Number.isNaN(base) && base !== 0) f.baseline = base;
    const sz = parseInt(rPr.getAttribute("sz") || "", 10);
    if (!Number.isNaN(sz)) f.sz = sz;
    const latin = childByLocal(rPr, "latin") || childByLocal(rPr, "ea");
    const tf = latin?.getAttribute("typeface");
    if (tf) f.typeface = tf;
    const fill = childByLocal(rPr, "solidFill");
    const srgb = fill ? fill.getElementsByTagNameNS(A_NS, "*")[0] || fill.getElementsByTagName("a:srgbClr")[0] : null;
    const cv = srgb?.getAttribute("val");
    if (cv) f.color = cv;
    const hl = childByLocal(rPr, "highlight");
    const hc = hl ? hl.getElementsByTagNameNS(A_NS, "*")[0] || hl.getElementsByTagName("a:srgbClr")[0] : null;
    const hv = hc?.getAttribute("val");
    if (hv) f.highlight = hv;
  }
  return f;
}

/** Paragraph list of one slide XML, in document order. */
export function slideParagraphs(slideXml: string): SlideParagraph[] {
  const doc = parseXml(slideXml);
  const out: SlideParagraph[] = [];
  for (const p of Array.from(doc.getElementsByTagName("a:p"))) {
    const runs = Array.from(p.getElementsByTagName("a:t"));
    const text = runs.map((t) => t.textContent || "").join("");
    const breaks = p.getElementsByTagName("a:br").length + p.getElementsByTagName("a:fld").length;
    out.push({ text, editable: runs.length > 0 && breaks === 0, format: readParagraphFormat(p) });
  }
  return out;
}

/** Read all slides' paragraph lists (aligned with `listSlidePaths`). */
export async function readSlideParagraphs(bytes: Uint8Array): Promise<SlideParagraph[][]> {
  const zip = await JSZip.loadAsync(bytes);
  const paths = await listSlidePaths(bytes);
  const out: SlideParagraph[][] = [];
  for (const path of paths) {
    const file = zip.file(path);
    out.push(file ? slideParagraphs(await file.async("string")) : []);
  }
  return out;
}

/**
 * Rewrite edited paragraph texts inside the original deck.
 *
 * @param bytes Original .pptx bytes.
 * @param edits Paragraph rewrites; each targets `slide` (index in
 *              presentation order) and `paragraph` (index in slide XML order).
 * @returns The new package bytes (edits with no actual change are skipped).
 */
export async function applyPptxTextEdits(bytes: Uint8Array, edits: SlideTextEdit[]): Promise<Uint8Array> {
  if (!edits.length) return bytes;
  const zip = await JSZip.loadAsync(bytes);
  const paths = await listSlidePaths(bytes);
  const bySlide = new Map<number, Map<number, string>>();
  for (const e of edits) {
    let m = bySlide.get(e.slide);
    if (!m) {
      m = new Map();
      bySlide.set(e.slide, m);
    }
    m.set(e.paragraph, e.text);
  }
  for (const [slideIdx, changes] of bySlide) {
    const path = paths[slideIdx];
    if (!path) continue;
    const file = zip.file(path);
    if (!file) continue;
    const doc = parseXml(await file.async("string"));
    const paras = Array.from(doc.getElementsByTagName("a:p"));
    let changed = false;
    for (const [paraIdx, newText] of changes) {
      const p = paras[paraIdx];
      if (!p) continue;
      if (p.getElementsByTagName("a:br").length + p.getElementsByTagName("a:fld").length > 0) continue;
      const runs = Array.from(p.getElementsByTagName("a:t"));
      if (!runs.length) continue;
      const current = runs.map((t) => t.textContent || "").join("");
      if (current === newText) continue;
      runs[0].setAttribute("xml:space", "preserve");
      runs[0].textContent = newText;
      for (let i = 1; i < runs.length; i++) runs[i].textContent = "";
      changed = true;
    }
    if (changed) zip.file(path, serializeXml(doc));
  }
  return zip.generateAsync({ type: "uint8array", compression: "DEFLATE" });
}

function ensurePPr(doc: Document, p: Element): Element {
  let pPr = childByLocal(p, "pPr");
  if (!pPr) {
    pPr = doc.createElementNS(A_NS, "a:pPr");
    p.insertBefore(pPr, p.firstChild);
  }
  return pPr;
}

function ensureRPr(doc: Document, run: Element): Element {
  let rPr = childByLocal(run, "rPr");
  if (!rPr) {
    rPr = doc.createElementNS(A_NS, "a:rPr");
    run.insertBefore(rPr, run.firstChild);
  }
  return rPr;
}

function clearRunFormat(rPr: Element): void {
  for (const a of ["sz", "b", "i", "u", "strike", "baseline"]) rPr.removeAttribute(a);
  for (const tag of ["solidFill", "highlight", "latin", "ea"]) removeChildren(rPr, tag);
}

function setRunColor(doc: Document, rPr: Element, tag: "solidFill" | "highlight", hex: string): void {
  removeChildren(rPr, tag);
  const wrapper = doc.createElementNS(A_NS, `a:${tag}`);
  const clr = doc.createElementNS(A_NS, "a:srgbClr");
  clr.setAttribute("val", hex.replace(/^#/, "").toUpperCase());
  wrapper.appendChild(clr);
  if (tag === "solidFill") {
    const anchor = childByLocal(rPr, "highlight") || childByLocal(rPr, "latin") || childByLocal(rPr, "ea");
    if (anchor) rPr.insertBefore(wrapper, anchor);
    else rPr.appendChild(wrapper);
  } else {
    const anchor = childByLocal(rPr, "latin") || childByLocal(rPr, "ea");
    if (anchor) rPr.insertBefore(wrapper, anchor);
    else rPr.appendChild(wrapper);
  }
}

function applyFormatToParagraph(doc: Document, p: Element, fmt: ParagraphFormat): void {
  const runs = Array.from(p.getElementsByTagName("a:r"));
  if (fmt.clear) {
    const pPr = childByLocal(p, "pPr");
    if (pPr) {
      for (const a of ["algn", "marL"]) pPr.removeAttribute(a);
      for (const tag of ["lnSpc", "buChar", "buAutoNum", "buNone"]) removeChildren(pPr, tag);
    }
    for (const run of runs) {
      const rPr = childByLocal(run, "rPr");
      if (rPr) clearRunFormat(rPr);
    }
  }

  const needsPPr =
    fmt.align !== undefined || fmt.list !== undefined || fmt.lineSpacing !== undefined || fmt.indent !== undefined;
  const pPr = needsPPr ? ensurePPr(doc, p) : null;
  if (pPr) {
    if (fmt.indent !== undefined) {
      if (fmt.indent) pPr.setAttribute("marL", String(Math.round(fmt.indent)));
      else pPr.removeAttribute("marL");
    }
    if (fmt.align !== undefined) {
      if (fmt.align) pPr.setAttribute("algn", fmt.align);
      else pPr.removeAttribute("algn");
    }
    if (fmt.lineSpacing !== undefined) {
      removeChildren(pPr, "lnSpc");
      if (fmt.lineSpacing) {
        const ln = doc.createElementNS(A_NS, "a:lnSpc");
        const pct = doc.createElementNS(A_NS, "a:spcPct");
        pct.setAttribute("val", String(Math.round(fmt.lineSpacing * 1000)));
        ln.appendChild(pct);
        pPr.insertBefore(ln, pPr.firstChild);
      }
    }
    if (fmt.list !== undefined) {
      for (const tag of ["buChar", "buAutoNum", "buNone"]) removeChildren(pPr, tag);
      if (fmt.list === "bullet") {
        const bu = doc.createElementNS(A_NS, "a:buChar");
        bu.setAttribute("char", "•");
        pPr.appendChild(bu);
      } else if (fmt.list === "number") {
        const bu = doc.createElementNS(A_NS, "a:buAutoNum");
        bu.setAttribute("type", "arabicPeriod");
        pPr.appendChild(bu);
      } else {
        pPr.appendChild(doc.createElementNS(A_NS, "a:buNone"));
      }
    }
  }
  const needsRun =
    fmt.typeface !== undefined ||
    fmt.sz !== undefined ||
    fmt.bold !== undefined ||
    fmt.italic !== undefined ||
    fmt.underline !== undefined ||
    fmt.strike !== undefined ||
    fmt.baseline !== undefined ||
    fmt.color !== undefined ||
    fmt.highlight !== undefined;
  if (!needsRun) return;
  for (const run of runs) {
    const rPr = ensureRPr(doc, run);
    if (fmt.sz !== undefined) {
      if (fmt.sz) rPr.setAttribute("sz", String(Math.round(fmt.sz)));
      else rPr.removeAttribute("sz");
    }
    if (fmt.bold !== undefined) {
      if (fmt.bold) rPr.setAttribute("b", "1");
      else rPr.removeAttribute("b");
    }
    if (fmt.italic !== undefined) {
      if (fmt.italic) rPr.setAttribute("i", "1");
      else rPr.removeAttribute("i");
    }
    if (fmt.underline !== undefined) {
      if (fmt.underline) rPr.setAttribute("u", "sng");
      else rPr.removeAttribute("u");
    }
    if (fmt.strike !== undefined) {
      if (fmt.strike) rPr.setAttribute("strike", "sngStrike");
      else rPr.removeAttribute("strike");
    }
    if (fmt.baseline !== undefined) {
      if (fmt.baseline) rPr.setAttribute("baseline", String(Math.round(fmt.baseline)));
      else rPr.removeAttribute("baseline");
    }
    if (fmt.typeface !== undefined) {
      removeChildren(rPr, "latin");
      removeChildren(rPr, "ea");
      const tf = (fmt.typeface || "").trim();
      if (tf) {
        const latin = doc.createElementNS(A_NS, "a:latin");
        latin.setAttribute("typeface", tf);
        const ea = doc.createElementNS(A_NS, "a:ea");
        ea.setAttribute("typeface", tf);
        rPr.appendChild(latin);
        rPr.appendChild(ea);
      }
    }
    if (fmt.color !== undefined) {
      if (fmt.color) setRunColor(doc, rPr, "solidFill", fmt.color);
      else removeChildren(rPr, "solidFill");
    }
    if (fmt.highlight !== undefined) {
      if (fmt.highlight) setRunColor(doc, rPr, "highlight", fmt.highlight);
      else removeChildren(rPr, "highlight");
    }
  }
}

/** Apply direct formatting patches to paragraphs inside the original deck. */
export async function applyPptxFormatEdits(bytes: Uint8Array, edits: SlideFormatEdit[]): Promise<Uint8Array> {
  if (!edits.length) return bytes;
  const zip = await JSZip.loadAsync(bytes);
  const paths = await listSlidePaths(bytes);
  const bySlide = new Map<number, Map<number, ParagraphFormat>>();
  for (const e of edits) {
    let m = bySlide.get(e.slide);
    if (!m) {
      m = new Map();
      bySlide.set(e.slide, m);
    }
    m.set(e.paragraph, { ...(m.get(e.paragraph) || {}), ...e.format });
  }
  for (const [slideIdx, changes] of bySlide) {
    const path = paths[slideIdx];
    if (!path) continue;
    const file = zip.file(path);
    if (!file) continue;
    const doc = parseXml(await file.async("string"));
    const paras = Array.from(doc.getElementsByTagName("a:p"));
    let changed = false;
    for (const [paraIdx, fmt] of changes) {
      const p = paras[paraIdx];
      if (!p) continue;
      applyFormatToParagraph(doc, p, fmt);
      changed = true;
    }
    if (changed) zip.file(path, serializeXml(doc));
  }
  return zip.generateAsync({ type: "uint8array", compression: "DEFLATE" });
}

/** Attach (or clear with empty url) a hyperlink to every run of the target paragraphs. */
export async function applyParagraphHyperlinks(
  bytes: Uint8Array,
  edits: Array<{ slide: number; paragraph: number; url: string }>,
): Promise<Uint8Array> {
  const zip = await JSZip.loadAsync(bytes);
  const paths = await listSlidePaths(bytes);
  const bySlide = new Map<number, Map<number, string>>();
  for (const e of edits) {
    let m = bySlide.get(e.slide);
    if (!m) { m = new Map(); bySlide.set(e.slide, m); }
    m.set(e.paragraph, e.url);
  }
  for (const [slideIdx, changes] of bySlide) {
    const path = paths[slideIdx];
    if (!path) continue;
    const file = zip.file(path);
    if (!file) continue;
    const doc = parseXml(await file.async("string"));
    const paras = Array.from(doc.getElementsByTagName("a:p"));
    const relsPath = path.replace(/([^/]+)$/, "_rels/$1.rels");
    const relsFile = zip.file(relsPath);
    const relDoc = relsFile ? parseXml(await relsFile.async("string")) : parseXml('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>');
    let maxRid = 0;
    for (const rel of Array.from(relDoc.getElementsByTagName("Relationship"))) {
      const m = /^rId(\d+)$/.exec(rel.getAttribute("Id") || "");
      if (m) maxRid = Math.max(maxRid, parseInt(m[1], 10));
    }
    let addedRel = false;
    for (const [paraIdx, url] of changes) {
      const p = paras[paraIdx];
      if (!p) continue;
      const runs = Array.from(p.getElementsByTagName("a:r"));
      for (const run of runs) {
        const rPr = ensureRPr(doc, run);
        for (const old of Array.from(rPr.childNodes)) {
          if (old.nodeType === 1 && (old as Element).localName === "hlinkClick") rPr.removeChild(old);
        }
        if (url) {
          const rid = `rId${++maxRid}`;
          const rel = relDoc.createElementNS("http://schemas.openxmlformats.org/package/2006/relationships", "Relationship");
          rel.setAttribute("Id", rid);
          rel.setAttribute("Type", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink");
          rel.setAttribute("Target", url);
          rel.setAttribute("TargetMode", "External");
          relDoc.documentElement.appendChild(rel);
          addedRel = true;
          const link = doc.createElementNS(A_NS, "a:hlinkClick");
          link.setAttributeNS(R_NS, "r:id", rid);
          link.setAttribute("tooltip", url);
          rPr.appendChild(link);
        }
      }
    }
    if (addedRel || relsFile) zip.file(relsPath, serializeXml(relDoc));
    zip.file(path, serializeXml(doc));
  }
  return zip.generateAsync({ type: "uint8array", compression: "DEFLATE" });
}
