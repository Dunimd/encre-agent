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
 * Structural PresentationML (.pptx) operations for the Office viewer's Slides
 * app: duplicate / delete / reorder slides and insert a text box.
 *
 * Like `pptx_text.ts`, every operation opens the original package with JSZip
 * and touches only the parts it must (`presentation.xml` + its rels,
 * `[Content_Types].xml`, and the affected slide part), copying theme, masters,
 * layouts, notes and media through untouched.
 */

import JSZip from "jszip";

const P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main";
const A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main";
const R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships";
const CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types";
const REL_TYPE_SLIDE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide";
const CT_SLIDE = "application/vnd.openxmlformats-officedocument.presentationml.slide+xml";
const P14_NS = "http://schemas.microsoft.com/office/powerpoint/2010/main";
const SECTION_EXT_URI = "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}";

export interface DeckSection {
  name: string;
  /** Zero-based index of the first slide in this section. */
  start: number;
}

function sectionGuid(): string {
  const c = (globalThis as { crypto?: Crypto }).crypto;
  if (c?.randomUUID) return `{${c.randomUUID().toUpperCase()}}`;
  const hex = "0123456789ABCDEF";
  let out = "";
  for (let i = 0; i < 32; i++) out += hex[Math.floor(Math.random() * 16)];
  return `{${out.slice(0, 8)}-${out.slice(8, 12)}-${out.slice(12, 16)}-${out.slice(16, 20)}-${out.slice(20)}}`;
}

function slideIdOrder(presDoc: Document): number[] {
  return Array.from(sldIdLst(presDoc).getElementsByTagName("p:sldId"))
    .map((s) => parseInt(s.getAttribute("id") || "0", 10) || 0);
}

/** Real PowerPoint sections (`p14:sectionLst` in `p:extLst`), mapped back to
 *  their starting slide index in the current `p:sldIdLst` order. */
export function readSectionList(presDoc: Document): DeckSection[] {
  const idToIndex = new Map<number, number>();
  slideIdOrder(presDoc).forEach((id, i) => idToIndex.set(id, i));
  const lists = Array.from(presDoc.getElementsByTagNameNS(P14_NS, "sectionLst"));
  if (!lists.length) {
    const fallback = Array.from(presDoc.getElementsByTagName("sectionLst"));
    for (const el of fallback) if (!lists.includes(el)) lists.push(el);
  }
  const out: DeckSection[] = [];
  for (const list of lists) {
    for (const section of Array.from(list.getElementsByTagNameNS(P14_NS, "section"))) {
      const name = section.getAttribute("name") || "Section";
      const ids = Array.from(section.getElementsByTagNameNS(P14_NS, "sldId"));
      const starts = ids
        .map((s) => idToIndex.get(parseInt(s.getAttribute("id") || "0", 10) || 0))
        .filter((v): v is number => typeof v === "number");
      if (starts.length) out.push({ name, start: Math.min(...starts) });
    }
  }
  out.sort((a, b) => a.start - b.start);
  const unique: DeckSection[] = [];
  for (const s of out) {
    if (unique.length && unique[unique.length - 1].start === s.start) continue;
    unique.push({ name: s.name || "Section", start: s.start });
  }
  return unique;
}

/** Write real PowerPoint sections into `p:extLst` (each section owns the
 *  contiguous slide range until the next section start). Passing an empty list
 *  removes the section extension entirely. */
export function writeSectionList(presDoc: Document, sections: DeckSection[]): void {
  const ids = slideIdOrder(presDoc);
  const root = presDoc.documentElement;
  let existingExt: Element | null = null;
  const extLst = Array.from(root.childNodes).find((n) => n.nodeType === 1 && (n as Element).localName === "extLst") as Element | undefined;
  if (extLst) {
    for (const ext of Array.from(extLst.children)) {
      if (ext.localName === "ext" && ext.getAttribute("uri") === SECTION_EXT_URI) {
        existingExt = ext;
        break;
      }
    }
  }
  // Preserve existing section GUIDs by start index when rewriting.
  const guidByStart = new Map<number, string>();
  if (existingExt) {
    const old = readSectionList(presDoc);
    const oldSections = Array.from(existingExt.getElementsByTagNameNS(P14_NS, "section"));
    old.forEach((s, i) => {
      const id = oldSections[i]?.getAttribute("id");
      if (id) guidByStart.set(s.start, id);
    });
  }
  if (existingExt) existingExt.parentNode?.removeChild(existingExt);

  const normalized: DeckSection[] = [];
  for (const s of sections) {
    const start = Math.floor(Number(s.start));
    if (!Number.isFinite(start) || start < 0 || start >= ids.length) continue;
    normalized.push({ name: s.name || "Section", start });
  }
  normalized.sort((a, b) => a.start - b.start);
  const deduped: DeckSection[] = [];
  for (const s of normalized) {
    if (deduped.length && deduped[deduped.length - 1].start === s.start) continue;
    deduped.push(s);
  }
  if (deduped.length && deduped[0].start > 0) {
    // Callers normally keep a leading section; if none exists leave the first
    // slides unsectioned rather than inventing an unexpected section.
    deduped[0].start = 0;
  }
  if (!deduped.length) {
    // Clean up an empty extLst if it has no remaining children.
    const listEl = Array.from(root.childNodes).find((n) => n.nodeType === 1 && (n as Element).localName === "extLst") as Element | undefined;
    if (listEl && !listEl.children.length) root.removeChild(listEl);
    return;
  }
  let extParent = Array.from(root.childNodes).find((n) => n.nodeType === 1 && (n as Element).localName === "extLst") as Element | null;
  if (!extParent) {
    extParent = presDoc.createElementNS(P_NS, "p:extLst");
    root.appendChild(extParent);
  }
  const ext = presDoc.createElementNS(P_NS, "p:ext");
  ext.setAttribute("uri", SECTION_EXT_URI);
  const sectionLst = presDoc.createElementNS(P14_NS, "p14:sectionLst");
  deduped.forEach((section, i) => {
    const end = deduped[i + 1]?.start ?? ids.length;
    const secEl = presDoc.createElementNS(P14_NS, "p14:section");
    secEl.setAttribute("name", section.name || "Section");
    secEl.setAttribute("id", guidByStart.get(section.start) ?? sectionGuid());
    const sldLst = presDoc.createElementNS(P14_NS, "p14:sldIdLst");
    for (let j = section.start; j < end; j++) {
      const sld = presDoc.createElementNS(P14_NS, "p14:sldId");
      sld.setAttribute("id", String(ids[j]));
      sldLst.appendChild(sld);
    }
    secEl.appendChild(sldLst);
    sectionLst.appendChild(secEl);
  });
  ext.appendChild(sectionLst);
  extParent.appendChild(ext);
}

function sectionsAfterInsert(presDoc: Document, insertPos: number): void {
  const secs = readSectionList(presDoc);
  if (!secs.length) return;
  writeSectionList(presDoc, secs.map((s) => ({ ...s, start: s.start >= insertPos ? s.start + 1 : s.start })));
}

function sectionsAfterDelete(presDoc: Document, index: number, oldCount: number): void {
  const secs = readSectionList(presDoc);
  if (!secs.length) return;
  const newCount = oldCount - 1;
  const out: DeckSection[] = [];
  secs.forEach((s, i) => {
    const start = s.start;
    const end = secs[i + 1]?.start ?? oldCount;
    if (index < start) {
      out.push({ ...s, start: start - 1 });
    } else if (index >= end) {
      out.push(s);
    } else if (end - start > 1) {
      // Section still has slides; when its first slide was deleted its new
      // first slide is still at the same index.
      out.push({ ...s, start: start === index ? index : start });
    }
    // else: the section contained only the deleted slide → drop it.
  });
  writeSectionList(presDoc, out.filter((s) => s.start >= 0 && s.start < newCount));
}

function sectionsAfterMove(presDoc: Document, from: number, to: number, count: number): void {
  const secs = readSectionList(presDoc);
  if (!secs.length) return;
  const mapIndex = (i: number): number => {
    if (i === from) return to;
    if (from < to) return i > from && i <= to ? i - 1 : i;
    return i >= to && i < from ? i + 1 : i;
  };
  const out: DeckSection[] = [];
  secs.forEach((s, i) => {
    const start = s.start;
    const end = secs[i + 1]?.start ?? count;
    const mapped: number[] = [];
    for (let j = start; j < end; j++) {
      if (j === from) continue;
      mapped.push(mapIndex(j));
    }
    if (mapped.length) out.push({ ...s, start: Math.min(...mapped) });
  });
  out.sort((a, b) => a.start - b.start);
  writeSectionList(presDoc, out);
}

export function parseXml(text: string): Document {
  const doc = new DOMParser().parseFromString(text, "application/xml");
  const err = doc.getElementsByTagName("parsererror");
  if (err.length) throw new Error("Invalid XML in presentation package");
  return doc;
}

export function serializeXml(doc: Document): string {
  return new XMLSerializer().serializeToString(doc);
}

export function normalizePart(target: string): string {
  let t = target.replace(/\\/g, "/");
  if (t.startsWith("/")) return t.slice(1);
  if (t.startsWith("../")) t = t.slice(3);
  if (!t.startsWith("ppt/")) t = `ppt/${t}`;
  return t;
}

export interface SlideRef {
  /** `r:id` in `p:sldIdLst`. */
  rid: string;
  /** Numeric slide id attribute. */
  id: number;
  /** Part path, e.g. `ppt/slides/slide3.xml`. */
  path: string;
}

/** Ordered slides of the deck (presentation order). */
export async function readSlides(zip: JSZip, presDoc: Document, relsDoc: Document): Promise<SlideRef[]> {
  const relTargets = new Map<string, string>();
  for (const rel of Array.from(relsDoc.getElementsByTagName("Relationship"))) {
    const id = rel.getAttribute("Id") || "";
    const target = rel.getAttribute("Target") || "";
    if (id && target) relTargets.set(id, normalizePart(target));
  }
  const out: SlideRef[] = [];
  for (const sld of Array.from(presDoc.getElementsByTagName("p:sldId"))) {
    const rid = sld.getAttributeNS(R_NS, "id") || sld.getAttribute("r:id") || "";
    const path = relTargets.get(rid);
    if (!path || !zip.file(path)) continue;
    out.push({ rid, id: parseInt(sld.getAttribute("id") || "0", 10) || 0, path });
  }
  return out;
}

export async function openDeck(bytes: Uint8Array) {
  const zip = await JSZip.loadAsync(bytes);
  const presFile = zip.file("ppt/presentation.xml");
  const relsFile = zip.file("ppt/_rels/presentation.xml.rels");
  const ctFile = zip.file("[Content_Types].xml");
  if (!presFile || !relsFile || !ctFile) throw new Error("Not a valid .pptx package");
  const presDoc = parseXml(await presFile.async("string"));
  const relsDoc = parseXml(await relsFile.async("string"));
  const ctDoc = parseXml(await ctFile.async("string"));
  return { zip, presDoc, relsDoc, ctDoc };
}

export async function commitDeck(deck: Awaited<ReturnType<typeof openDeck>>): Promise<Uint8Array> {
  const { zip, presDoc, relsDoc, ctDoc } = deck;
  zip.file("ppt/presentation.xml", serializeXml(presDoc));
  zip.file("ppt/_rels/presentation.xml.rels", serializeXml(relsDoc));
  zip.file("[Content_Types].xml", serializeXml(ctDoc));
  return zip.generateAsync({ type: "uint8array", compression: "DEFLATE" });
}

export function sldIdLst(presDoc: Document): Element {
  const lst = presDoc.getElementsByTagName("p:sldIdLst")[0];
  if (!lst) throw new Error("Presentation has no slide list");
  return lst;
}

/** Next free slide part number, presentation relationship id and sldId. */
export function nextIds(deck: Awaited<ReturnType<typeof openDeck>>) {
  let maxPart = 0;
  for (const name of Object.keys(deck.zip.files)) {
    const m = /^ppt\/slides\/slide(\d+)\.xml$/.exec(name);
    if (m) maxPart = Math.max(maxPart, parseInt(m[1], 10));
  }
  let maxRid = 0;
  for (const rel of Array.from(deck.relsDoc.getElementsByTagName("Relationship"))) {
    const m = /^rId(\d+)$/.exec(rel.getAttribute("Id") || "");
    if (m) maxRid = Math.max(maxRid, parseInt(m[1], 10));
  }
  let maxId = 0;
  for (const sld of Array.from(sldIdLst(deck.presDoc).getElementsByTagName("p:sldId"))) {
    maxId = Math.max(maxId, parseInt(sld.getAttribute("id") || "0", 10) || 0);
  }
  return { part: maxPart + 1, rid: `rId${maxRid + 1}`, id: maxId + 1 };
}

/** Register a new slide part: content-type override, presentation rel, sldId after `anchorRid` (or at the end). */
function registerSlidePart(
  deck: Awaited<ReturnType<typeof openDeck>>,
  path: string,
  rid: string,
  id: number,
  anchorRid: string | null,
): void {
  const rel = deck.relsDoc.createElementNS(REL_NS, "Relationship");
  rel.setAttribute("Id", rid);
  rel.setAttribute("Type", REL_TYPE_SLIDE);
  rel.setAttribute("Target", path.replace(/^ppt\//, ""));
  deck.relsDoc.documentElement.appendChild(rel);

  const ov = deck.ctDoc.createElementNS(CT_NS, "Override");
  ov.setAttribute("PartName", `/${path}`);
  ov.setAttribute("ContentType", CT_SLIDE);
  deck.ctDoc.documentElement.appendChild(ov);

  const lst = sldIdLst(deck.presDoc);
  const newSld = deck.presDoc.createElementNS(P_NS, "p:sldId");
  newSld.setAttribute("id", String(id));
  newSld.setAttributeNS(R_NS, "r:id", rid);
  const anchor = anchorRid
    ? Array.from(lst.getElementsByTagName("p:sldId")).find((s) => (s.getAttributeNS(R_NS, "id") || s.getAttribute("r:id") || "") === anchorRid)
    : undefined;
  if (anchor && anchor.nextSibling) lst.insertBefore(newSld, anchor.nextSibling);
  else lst.appendChild(newSld);
}

/** Insert an empty (blank layout) slide right after `afterIndex` (or at the end when -1). */
export async function addBlankSlide(bytes: Uint8Array, afterIndex: number): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const anchor = slides[afterIndex];

  /* Reuse the slideLayout relationship of an existing slide (blank layout). */
  let layoutTarget = "../slideLayouts/slideLayout1.xml";
  const sample = anchor ?? slides[0];
  if (sample) {
    const relsFile = deck.zip.file(sample.path.replace(/([^/]+)$/, "_rels/$1.rels"));
    if (relsFile) {
      const relDoc = parseXml(await relsFile.async("string"));
      for (const rel of Array.from(relDoc.getElementsByTagName("Relationship"))) {
        if ((rel.getAttribute("Type") || "").endsWith("/slideLayout") && rel.getAttribute("Target")) {
          layoutTarget = rel.getAttribute("Target") as string;
          break;
        }
      }
    }
  }

  const ids = nextIds(deck);
  const path = `ppt/slides/slide${ids.part}.xml`;
  const slideXml =
    `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n` +
    `<p:sld xmlns:a="${A_NS}" xmlns:r="${R_NS}" xmlns:p="${P_NS}"><p:cSld><p:spTree>` +
    `<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>` +
    `<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>` +
    `</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>`;
  const relsXml =
    `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n` +
    `<Relationships xmlns="${REL_NS}"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="${escapeXml(layoutTarget)}"/></Relationships>`;
  deck.zip.file(path, slideXml);
  deck.zip.file(`ppt/slides/_rels/slide${ids.part}.xml.rels`, relsXml);
  registerSlidePart(deck, path, ids.rid, ids.id, anchor ? anchor.rid : null);
  sectionsAfterInsert(deck.presDoc, anchor ? Math.min(afterIndex + 1, slides.length) : slides.length);
  return commitDeck(deck);
}

/** Delete the slide at `index` (0-based). The last slide cannot be removed. */
export async function deleteSlide(bytes: Uint8Array, index: number): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  if (slides.length <= 1) throw new Error("Cannot delete the only slide");
  const target = slides[index];
  if (!target) throw new Error("Slide index out of range");

  const lst = sldIdLst(deck.presDoc);
  for (const sld of Array.from(lst.getElementsByTagName("p:sldId"))) {
    const rid = sld.getAttributeNS(R_NS, "id") || sld.getAttribute("r:id") || "";
    if (rid === target.rid) {
      lst.removeChild(sld);
      break;
    }
  }
  for (const rel of Array.from(deck.relsDoc.getElementsByTagName("Relationship"))) {
    if (rel.getAttribute("Id") === target.rid) {
      rel.parentNode?.removeChild(rel);
      break;
    }
  }
  const relPath = target.path.replace(/([^/]+)$/, "_rels/$1.rels");
  deck.zip.remove(target.path);
  deck.zip.remove(relPath);
  for (const ov of Array.from(deck.ctDoc.getElementsByTagName("Override"))) {
    if (ov.getAttribute("PartName") === `/${target.path}`) {
      ov.parentNode?.removeChild(ov);
      break;
    }
  }
  sectionsAfterDelete(deck.presDoc, index, slides.length);
  return commitDeck(deck);
}

/** Deep-copy the slide at `index`; the copy is inserted right after it. */
export async function duplicateSlide(bytes: Uint8Array, index: number): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const src = slides[index];
  if (!src) throw new Error("Slide index out of range");

  const ids = nextIds(deck);
  const nextPath = `ppt/slides/slide${ids.part}.xml`;

  const srcXml = await deck.zip.file(src.path)!.async("string");
  deck.zip.file(nextPath, srcXml);
  const srcRelsPath = src.path.replace(/([^/]+)$/, "_rels/$1.rels");
  const srcRels = deck.zip.file(srcRelsPath);
  if (srcRels) {
    /* Drop the notesSlide link from the copy: a notes part belongs to exactly
       one slide, so the duplicate simply starts without notes. */
    const relDoc = parseXml(await srcRels.async("string"));
    for (const r of Array.from(relDoc.getElementsByTagName("Relationship"))) {
      if ((r.getAttribute("Type") || "").endsWith("/notesSlide")) r.parentNode?.removeChild(r);
    }
    deck.zip.file(nextPath.replace(/([^/]+)$/, "_rels/$1.rels"), serializeXml(relDoc));
  }

  registerSlidePart(deck, nextPath, ids.rid, ids.id, src.rid);
  sectionsAfterInsert(deck.presDoc, index + 1);
  return commitDeck(deck);
}

/** Move the slide at `from` so it lands at `to` (both 0-based, after removal semantics kept simple: absolute target index). */
export async function moveSlide(bytes: Uint8Array, from: number, to: number): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  if (from < 0 || from >= slides.length || to < 0 || to >= slides.length || from === to) return bytes;
  const lst = sldIdLst(deck.presDoc);
  const nodes = Array.from(lst.getElementsByTagName("p:sldId"));
  const order = slides.map((s) => nodes.find((n) => (n.getAttributeNS(R_NS, "id") || n.getAttribute("r:id") || "") === s.rid)!);
  const [moved] = order.splice(from, 1);
  order.splice(to, 0, moved);
  for (const n of order) lst.appendChild(n);
  sectionsAfterMove(deck.presDoc, from, to, slides.length);
  return commitDeck(deck);
}

export function escapeXml(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

export function nextShapeId(doc: Document): number {
  let maxId = 1;
  for (const nv of Array.from(doc.getElementsByTagName("p:cNvPr"))) {
    maxId = Math.max(maxId, parseInt(nv.getAttribute("id") || "0", 10) || 0);
  }
  return maxId + 1;
}

/** Import a `<p:sp>` fragment and append it before any extLst in the shape tree. */
export function insertSpFragment(doc: Document, spTree: Element, xml: string): void {
  const parsedRoot = parseXml(xml).documentElement;
  let sp: Element | null = null;
  for (let n: ChildNode | null = parsedRoot.firstChild; n; n = n.nextSibling) {
    if (n.nodeType === 1) {
      sp = n as Element;
      break;
    }
  }
  if (!sp) throw new Error("Failed to build shape");
  const imported = doc.importNode(sp, true);
  const extLst = Array.from(Array.from(spTree.childNodes)).find(
    (c) => c.nodeType === 1 && ((c as Element).localName || c.nodeName).endsWith("extLst"),
  );
  if (extLst) spTree.insertBefore(imported, extLst);
  else spTree.appendChild(imported);
}

/** Insert a text box carrying `text` (multi-line → several paragraphs) into the slide. */
export async function addTextBox(bytes: Uint8Array, slideIndex: number, text: string): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const slide = slides[slideIndex];
  if (!slide) throw new Error("Slide index out of range");
  const file = deck.zip.file(slide.path);
  if (!file) throw new Error("Slide part missing");
  const doc = parseXml(await file.async("string"));
  const spTree = doc.getElementsByTagName("p:spTree")[0];
  if (!spTree) throw new Error("Slide has no shape tree");

  const sz = deck.presDoc.getElementsByTagName("p:sldSz")[0];
  const cx = parseInt(sz?.getAttribute("cx") || "9144000", 10);
  const cy = parseInt(sz?.getAttribute("cy") || "6858000", 10);
  const boxW = Math.round(cx * 0.6);
  const boxH = Math.round(Math.min(cy * 0.3, 1400000));
  const offX = Math.round((cx - boxW) / 2);
  const offY = Math.round(cy * 0.36);

  const shapeId = nextShapeId(doc);
  const lines = text.replace(/\r/g, "").split("\n");
  const paras = lines
    .map(
      (line) =>
        `<a:p><a:r><a:rPr lang="zh-CN" sz="2400" dirty="0"/><a:t>${escapeXml(line)}</a:t></a:r></a:p>`,
    )
    .join("");
  const xml =
    `<root xmlns:p="${P_NS}" xmlns:a="${A_NS}"><p:sp>` +
    `<p:nvSpPr><p:cNvPr id="${shapeId}" name="TextBox ${shapeId}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>` +
    `<p:spPr><a:xfrm><a:off x="${offX}" y="${offY}"/><a:ext cx="${boxW}" cy="${boxH}"/></a:xfrm>` +
    `<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>` +
    `<p:txBody><a:bodyPr wrap="square"><a:normAutofit/></a:bodyPr><a:lstStyle/>${paras}</p:txBody></p:sp></root>`;
  insertSpFragment(doc, spTree, xml);

  deck.zip.file(slide.path, serializeXml(doc));
  return commitDeck(deck);
}

/** Insert a preset autoshape (rect, roundRect, ellipse, triangle, rightArrow, line) at the slide centre. */
export async function addShape(bytes: Uint8Array, slideIndex: number, prst: string, color = "4472C4"): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const slide = slides[slideIndex];
  if (!slide) throw new Error("Slide index out of range");
  const file = deck.zip.file(slide.path);
  if (!file) throw new Error("Slide part missing");
  const doc = parseXml(await file.async("string"));
  const spTree = doc.getElementsByTagName("p:spTree")[0];
  if (!spTree) throw new Error("Slide has no shape tree");

  const sz = deck.presDoc.getElementsByTagName("p:sldSz")[0];
  const cx = parseInt(sz?.getAttribute("cx") || "9144000", 10);
  const cy = parseInt(sz?.getAttribute("cy") || "6858000", 10);
  const isLine = prst === "line";
  const shapeW = Math.round(cx * (isLine ? 0.4 : 0.28));
  const shapeH = isLine ? 0 : Math.round(cy * 0.22);
  const offX = Math.round((cx - shapeW) / 2);
  const offY = Math.round((cy - shapeH) / 2);
  const shapeId = nextShapeId(doc);
  const fill = isLine
    ? `<a:ln w="28575"><a:solidFill><a:srgbClr val="${color}"/></a:solidFill></a:ln>`
    : `<a:solidFill><a:srgbClr val="${color}"/></a:solidFill><a:ln><a:noFill/></a:ln>`;
  const geometry =
    prst === "line"
      ? `<a:prstGeom prst="line"><a:avLst/></a:prstGeom>`
      : `<a:prstGeom prst="${prst}"><a:avLst/></a:prstGeom>`;
  const xml =
    `<root xmlns:p="${P_NS}" xmlns:a="${A_NS}"><p:sp>` +
    `<p:nvSpPr><p:cNvPr id="${shapeId}" name="Shape ${shapeId}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>` +
    `<p:spPr><a:xfrm><a:off x="${offX}" y="${offY}"/><a:ext cx="${shapeW}" cy="${shapeH}"/></a:xfrm>` +
    `${geometry}${fill}</p:spPr>` +
    `<p:txBody><a:bodyPr rtlCol="0" anchor="ctr"/><a:lstStyle/><a:p><a:endParaRPr lang="zh-CN"/></a:p></p:txBody></p:sp></root>`;
  insertSpFragment(doc, spTree, xml);

  deck.zip.file(slide.path, serializeXml(doc));
  return commitDeck(deck);
}
/* ── Layouts ──────────────────────────────────────────────────────── */

export interface SlideLayoutInfo {
  /** Path inside package, e.g. `ppt/slideLayouts/slideLayout1.xml`. */
  path: string;
  /** Name from `p:cSld/@name` (fallback: file stem). */
  name: string;
  /** Relative target from a slide part (`../slideLayouts/slideLayout1.xml`). */
  target: string;
}

/** List every slide layout in the deck, in part-number order. */
export async function listSlideLayouts(bytes: Uint8Array): Promise<SlideLayoutInfo[]> {
  const zip = await JSZip.loadAsync(bytes);
  const names = Object.keys(zip.files).filter((n) => /^ppt\/slideLayouts\/slideLayout\d+\.xml$/.test(n));
  names.sort((a, b) => parseInt(a.match(/(\d+)\.xml$/)![1], 10) - parseInt(b.match(/(\d+)\.xml$/)![1], 10));
  const out: SlideLayoutInfo[] = [];
  for (const path of names) {
    let name = path.replace(/^.*\/|\.xml$/g, "");
    try {
      const doc = parseXml(await zip.file(path)!.async("string"));
      const csld = doc.getElementsByTagName("p:cSld")[0];
      const n = csld?.getAttribute("name");
      if (n) name = n;
    } catch { /* keep stem */ }
    out.push({ path, name, target: `../slideLayouts/${path.split("/").pop()}` });
  }
  return out;
}

/** Re-point the slide's slideLayout relationship to another layout part. */
export async function setSlideLayout(bytes: Uint8Array, slideIndex: number, layout: SlideLayoutInfo): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const slide = slides[slideIndex];
  if (!slide) throw new Error("Slide index out of range");
  const relsPath = slide.path.replace(/([^/]+)$/, "_rels/$1.rels");
  const relsFile = deck.zip.file(relsPath);
  if (!relsFile) throw new Error("Slide relationships missing");
  const relDoc = parseXml(await relsFile.async("string"));
  let done = false;
  for (const rel of Array.from(relDoc.getElementsByTagName("Relationship"))) {
    if ((rel.getAttribute("Type") || "").endsWith("/slideLayout")) {
      rel.setAttribute("Target", layout.target);
      done = true;
      break;
    }
  }
  if (!done) {
    let max = 0;
    for (const rel of Array.from(relDoc.getElementsByTagName("Relationship"))) {
      const m = /^rId(\d+)$/.exec(rel.getAttribute("Id") || "");
      if (m) max = Math.max(max, parseInt(m[1], 10));
    }
    const rel = relDoc.createElementNS(REL_NS, "Relationship");
    rel.setAttribute("Id", `rId${max + 1}`);
    rel.setAttribute("Type", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout");
    rel.setAttribute("Target", layout.target);
    relDoc.documentElement.appendChild(rel);
  }
  deck.zip.file(relsPath, serializeXml(relDoc));
  return deck.zip.generateAsync({ type: "uint8array", compression: "DEFLATE" });
}

/* ── Tables and pictures ─────────────────────────────────────────── */

function slideSize(deck: Awaited<ReturnType<typeof openDeck>>): { cx: number; cy: number } {
  const sz = deck.presDoc.getElementsByTagName("p:sldSz")[0];
  return {
    cx: parseInt(sz?.getAttribute("cx") || "9144000", 10),
    cy: parseInt(sz?.getAttribute("cy") || "6858000", 10),
  };
}

/** Insert a native DrawingML table (`a:tbl`) centred on the slide. */
export async function addTable(
  bytes: Uint8Array,
  slideIndex: number,
  rows: number,
  cols: number,
  data?: string[][],
): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const slide = slides[slideIndex];
  if (!slide) throw new Error("Slide index out of range");
  const file = deck.zip.file(slide.path);
  if (!file) throw new Error("Slide part missing");
  const doc = parseXml(await file.async("string"));
  const spTree = doc.getElementsByTagName("p:spTree")[0];
  if (!spTree) throw new Error("Slide has no shape tree");
  const r = Math.max(1, Math.min(30, Math.floor(rows)));
  const c = Math.max(1, Math.min(12, Math.floor(cols)));
  const { cx, cy } = slideSize(deck);
  const tableW = Math.round(cx * 0.72);
  const tableH = Math.round(Math.min(cy * 0.72, Math.max(cy * 0.28, r * 430000)));
  const offX = Math.round((cx - tableW) / 2);
  const offY = Math.round((cy - tableH) / 2);
  const colW = Math.round(tableW / c);
  const rowH = Math.round(tableH / r);
  const shapeId = nextShapeId(doc);
  const gridCols = Array.from({ length: c }, () => `<a:gridCol w="${colW}"/>`).join("");
  const trs: string[] = [];
  for (let ri = 0; ri < r; ri++) {
    const tcs: string[] = [];
    for (let ci = 0; ci < c; ci++) {
      const raw = data?.[ri]?.[ci] ?? (ri === 0 ? `Header ${ci + 1}` : ` `);
      const text = escapeXml(raw);
      tcs.push(
        `<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="zh-CN" sz="1400" dirty="0"${ri === 0 ? ' b="1"' : ""}/><a:t>${text}</a:t></a:r></a:p></a:txBody>` +
          `<a:tcPr marL="91440" marR="91440" marT="45720" marB="45720" anchor="ctr"><a:solidFill><a:srgbClr val="${ri === 0 ? "4472C4" : (ri % 2 ? "FFFFFF" : "F2F5FA")}"/></a:solidFill>` +
          `<a:lnL w="6350"><a:solidFill><a:srgbClr val="BFC9D9"/></a:solidFill></a:lnL><a:lnR w="6350"><a:solidFill><a:srgbClr val="BFC9D9"/></a:solidFill></a:lnR>` +
          `<a:lnT w="6350"><a:solidFill><a:srgbClr val="BFC9D9"/></a:solidFill></a:lnT><a:lnB w="6350"><a:solidFill><a:srgbClr val="BFC9D9"/></a:solidFill></a:lnB></a:tcPr></a:tc>`,
      );
    }
    trs.push(`<a:tr h="${rowH}">${tcs.join("")}</a:tr>`);
  }
  const xml =
    `<root xmlns:p="${P_NS}" xmlns:a="${A_NS}"><p:graphicFrame>` +
    `<p:nvGraphicFramePr><p:cNvPr id="${shapeId}" name="Table ${shapeId}"/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>` +
    `<p:xfrm><a:off x="${offX}" y="${offY}"/><a:ext cx="${tableW}" cy="${tableH}"/></p:xfrm>` +
    `<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl><a:tblPr firstRow="1" bandRow="1"/><a:tblGrid>${gridCols}</a:tblGrid>${trs.join("")}</a:tbl></a:graphicData></a:graphic>` +
    `</p:graphicFrame></root>`;
  insertSpFragment(doc, spTree, xml);
  deck.zip.file(slide.path, serializeXml(doc));
  return commitDeck(deck);
}

export interface PictureOptions {
  x?: number;
  y?: number;
  w?: number;
  h?: number;
}

/** Insert a raster image (PNG/JPEG/GIF data URL) as a `p:pic` on the slide. */
export async function addPicture(
  bytes: Uint8Array,
  slideIndex: number,
  dataUrl: string,
  opts: PictureOptions = {},
): Promise<Uint8Array> {
  const m = /^data:image\/(png|jpeg|jpg|gif|webp);base64,(.+)$/i.exec(dataUrl);
  if (!m) throw new Error("Unsupported image data");
  const ext = m[1].toLowerCase() === "jpeg" ? "jpg" : m[1].toLowerCase();
  const b64 = m[2].replace(/\s+/g, "");
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const slide = slides[slideIndex];
  if (!slide) throw new Error("Slide index out of range");
  const file = deck.zip.file(slide.path);
  if (!file) throw new Error("Slide part missing");
  const doc = parseXml(await file.async("string"));
  const spTree = doc.getElementsByTagName("p:spTree")[0];
  if (!spTree) throw new Error("Slide has no shape tree");

  let maxMedia = 0;
  for (const name of Object.keys(deck.zip.files)) {
    const mm = /^ppt\/media\/image(\d+)\./.exec(name);
    if (mm) maxMedia = Math.max(maxMedia, parseInt(mm[1], 10));
  }
  const mediaPath = `ppt/media/image${maxMedia + 1}.${ext}`;
  deck.zip.file(mediaPath, b64, { base64: true });

  const relsPath = slide.path.replace(/([^/]+)$/, "_rels/$1.rels");
  const relsFile = deck.zip.file(relsPath);
  let relDoc: Document;
  if (relsFile) relDoc = parseXml(await relsFile.async("string"));
  else {
    relDoc = parseXml(`<Relationships xmlns="${REL_NS}"/>`);
  }
  let maxRid = 0;
  for (const rel of Array.from(relDoc.getElementsByTagName("Relationship"))) {
    const mm = /^rId(\d+)$/.exec(rel.getAttribute("Id") || "");
    if (mm) maxRid = Math.max(maxRid, parseInt(mm[1], 10));
  }
  const rid = `rId${maxRid + 1}`;
  const rel = relDoc.createElementNS(REL_NS, "Relationship");
  rel.setAttribute("Id", rid);
  rel.setAttribute("Type", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image");
  rel.setAttribute("Target", `../media/image${maxMedia + 1}.${ext}`);
  relDoc.documentElement.appendChild(rel);
  deck.zip.file(relsPath, serializeXml(relDoc));

  let hasDefault = false;
  for (const d of Array.from(deck.ctDoc.getElementsByTagName("Default"))) {
    if ((d.getAttribute("Extension") || "").toLowerCase() === ext) hasDefault = true;
  }
  if (!hasDefault) {
    const d = deck.ctDoc.createElementNS(CT_NS, "Default");
    d.setAttribute("Extension", ext);
    d.setAttribute("ContentType", `image/${ext === "jpg" ? "jpeg" : ext}`);
    deck.ctDoc.documentElement.insertBefore(d, deck.ctDoc.documentElement.firstChild);
  }

  const { cx, cy } = slideSize(deck);
  const shapeId = nextShapeId(doc);
  const w = Math.max(1, Math.round(opts.w ?? cx * 0.5));
  const h = Math.max(1, Math.round(opts.h ?? cy * 0.5));
  const x = Math.round(opts.x ?? (cx - w) / 2);
  const y = Math.round(opts.y ?? (cy - h) / 2);
  const xml =
    `<root xmlns:p="${P_NS}" xmlns:a="${A_NS}" xmlns:r="${R_NS}"><p:pic>` +
    `<p:nvPicPr><p:cNvPr id="${shapeId}" name="Picture ${shapeId}"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>` +
    `<p:blipFill><a:blip r:embed="${rid}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>` +
    `<p:spPr><a:xfrm><a:off x="${x}" y="${y}"/><a:ext cx="${w}" cy="${h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>` +
    `</p:pic></root>`;
  insertSpFragment(doc, spTree, xml);
  deck.zip.file(slide.path, serializeXml(doc));
  return commitDeck(deck);
}

/** Clear every shape on the slide (reset to a blank slide using the same layout). */
export async function resetSlide(bytes: Uint8Array, slideIndex: number): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const slide = slides[slideIndex];
  if (!slide) throw new Error("Slide index out of range");
  const file = deck.zip.file(slide.path);
  if (!file) throw new Error("Slide part missing");
  const doc = parseXml(await file.async("string"));
  const spTree = doc.getElementsByTagName("p:spTree")[0];
  if (!spTree) throw new Error("Slide has no shape tree");
  for (const child of Array.from(Array.from(spTree.childNodes))) {
    if (child.nodeType !== 1) continue;
    const local = ((child as Element).localName || child.nodeName).replace(/^.*:/, "");
    if (local === "nvGrpSpPr" || local === "grpSpPr" || local === "extLst") continue;
    spTree.removeChild(child);
  }
  deck.zip.file(slide.path, serializeXml(doc));
  return commitDeck(deck);
}

/** Move the shape that owns `paragraphIndex` in z-order inside the slide's shape tree. */
export async function reorderShapeAtParagraph(
  bytes: Uint8Array,
  slideIndex: number,
  paragraphIndex: number,
  op: "front" | "back" | "forward" | "backward",
): Promise<Uint8Array> {
  const shapes = await readSlideShapes(bytes, slideIndex);
  const hit = shapes.find((s) => paragraphIndex >= s.paraStart && paragraphIndex < s.paraStart + s.paraCount);
  if (!hit) return bytes;
  return reorderShapeAtIndex(bytes, slideIndex, hit.index, op);
}

/** Move the top-level shape at `shapeIndex` (spTree order) in z-order. */
export async function reorderShapeAtIndex(
  bytes: Uint8Array,
  slideIndex: number,
  shapeIndex: number,
  op: "front" | "back" | "forward" | "backward",
): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const slide = slides[slideIndex];
  if (!slide) throw new Error("Slide index out of range");
  const file = deck.zip.file(slide.path);
  if (!file) throw new Error("Slide part missing");
  const doc = parseXml(await file.async("string"));
  const spTree = Array.from(doc.getElementsByTagName("p:spTree"))[0];
  if (!spTree) throw new Error("Slide has no shape tree");
  const shapes = topLevelShapeElements(spTree);
  if (shapeIndex < 0 || shapeIndex >= shapes.length) return bytes;
  const target = shapes[shapeIndex];
  const from = shapeIndex;
  let to = from;
  if (op === "front") to = shapes.length - 1;
  else if (op === "back") to = 0;
  else if (op === "forward") to = Math.min(shapes.length - 1, from + 1);
  else to = Math.max(0, from - 1);
  if (to === from) return bytes;
  const extLst = Array.from(Array.from(spTree.childNodes)).find(
    (c) => c.nodeType === 1 && ((c as Element).localName || c.nodeName).replace(/^.*:/, "") === "extLst",
  );
  spTree.removeChild(target);
  const ordered = shapes.filter((s) => s !== target);
  if (to >= ordered.length) {
    if (extLst) spTree.insertBefore(target, extLst);
    else spTree.appendChild(target);
  } else {
    spTree.insertBefore(target, ordered[to]);
  }
  deck.zip.file(slide.path, serializeXml(doc));
  return commitDeck(deck);
}
/** Geometry + paragraph range of a top-level shape on one slide. */
export interface SlideShapeInfo {
  index: number;
  kind: string;
  name: string;
  /** EMU geometry from the shape's own xfrm (0 when inherited from a layout). */
  x: number;
  y: number;
  cx: number;
  cy: number;
  /** First `a:p` index owned by this shape in slide document order. */
  paraStart: number;
  /** Number of `a:p` paragraphs owned by this shape. */
  paraCount: number;
}

function localNameOf(el: Element): string {
  return (el.localName || el.nodeName).replace(/^.*:/, "");
}

function topLevelShapeElements(spTree: Element): Element[] {
  const out: Element[] = [];
  for (const n of Array.from(spTree.childNodes)) {
    if (n.nodeType !== 1) continue;
    const el = n as Element;
    const name = localNameOf(el);
    if (name === "nvGrpSpPr" || name === "grpSpPr" || name === "extLst") continue;
    out.push(el);
  }
  return out;
}

function findShapeXfrm(shape: Element): Element | null {
  const name = localNameOf(shape);
  const findXfrm = (parent: Element | null): Element | null => {
    if (!parent) return null;
    for (const n of Array.from(parent.childNodes)) {
      if (n.nodeType !== 1) continue;
      const el = n as Element;
      if (localNameOf(el) === "xfrm") return el;
    }
    return null;
  };
  const child = (local: string): Element | null => {
    for (const n of Array.from(shape.childNodes)) {
      if (n.nodeType !== 1) continue;
      const el = n as Element;
      if (localNameOf(el) === local) return el;
    }
    return null;
  };
  if (name === "graphicFrame") return findXfrm(shape);
  if (name === "grpSp") return findXfrm(child("grpSpPr"));
  return findXfrm(child("spPr"));
}

function readXfrmGeometry(shape: Element): { x: number; y: number; cx: number; cy: number } {
  const xfrm = findShapeXfrm(shape);
  let x = 0;
  let y = 0;
  let cx = 0;
  let cy = 0;
  if (xfrm) {
    const off = Array.from(xfrm.getElementsByTagName("a:off"))[0] || Array.from(xfrm.getElementsByTagNameNS(A_NS, "off"))[0];
    const ext = Array.from(xfrm.getElementsByTagName("a:ext"))[0] || Array.from(xfrm.getElementsByTagNameNS(A_NS, "ext"))[0];
    x = parseInt(off?.getAttribute("x") || "0", 10) || 0;
    y = parseInt(off?.getAttribute("y") || "0", 10) || 0;
    cx = parseInt(ext?.getAttribute("cx") || "0", 10) || 0;
    cy = parseInt(ext?.getAttribute("cy") || "0", 10) || 0;
  }
  return { x, y, cx, cy };
}

/** Top-level shape list of a slide with geometry and paragraph ranges. */
function parseSlideShapesXml(xml: string): SlideShapeInfo[] {
  const doc = parseXml(xml);
  const spTree = Array.from(doc.getElementsByTagName("p:spTree"))[0];
  if (!spTree) return [];
  const shapes = topLevelShapeElements(spTree);
  const out: SlideShapeInfo[] = [];
  let paraCursor = 0;
  shapes.forEach((shape, index) => {
    const kind = localNameOf(shape);
    const cNvPr = Array.from(shape.getElementsByTagName("p:cNvPr"))[0];
    const name = cNvPr?.getAttribute("name") || "";
    const geo = readXfrmGeometry(shape);
    const paraCount = shape.getElementsByTagName("a:p").length;
    out.push({ index, kind, name, ...geo, paraStart: paraCursor, paraCount });
    paraCursor += paraCount;
  });
  return out;
}

export async function readSlideShapes(bytes: Uint8Array, slideIndex: number): Promise<SlideShapeInfo[]> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const slide = slides[slideIndex];
  if (!slide) return [];
  const file = deck.zip.file(slide.path);
  if (!file) return [];
  return parseSlideShapesXml(await file.async("string"));
}

/** Read shape metadata for every slide with a single package open (the
 *  per-slide `readSlideShapes` loop re-inflated the whole zip each time). */
export async function readAllSlideShapes(bytes: Uint8Array, count?: number): Promise<SlideShapeInfo[][]> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const n = count ?? slides.length;
  const out: SlideShapeInfo[][] = [];
  for (let i = 0; i < n; i++) {
    const slide = slides[i];
    const file = slide ? deck.zip.file(slide.path) : null;
    if (!file) {
      out.push([]);
      continue;
    }
    try {
      out.push(parseSlideShapesXml(await file.async("string")));
    } catch {
      out.push([]);
    }
  }
  return out;
}

/** Write a shape's position / size (`a:off` / `a:ext`) into the slide part. */
export async function setShapeGeometry(
  bytes: Uint8Array,
  slideIndex: number,
  shapeIndex: number,
  geom: { x?: number; y?: number; cx?: number; cy?: number },
): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const slide = slides[slideIndex];
  if (!slide) throw new Error("Slide index out of range");
  const file = deck.zip.file(slide.path);
  if (!file) throw new Error("Slide part missing");
  const doc = parseXml(await file.async("string"));
  const spTree = Array.from(doc.getElementsByTagName("p:spTree"))[0];
  if (!spTree) throw new Error("Slide has no shape tree");
  const shape = topLevelShapeElements(spTree)[shapeIndex];
  if (!shape) throw new Error("Shape index out of range");
  const kind = localNameOf(shape);
  const child = (parent: Element, local: string): Element | null => {
    for (const n of Array.from(parent.childNodes)) {
      if (n.nodeType !== 1) continue;
      const el = n as Element;
      if (localNameOf(el) === local) return el;
    }
    return null;
  };
  const findXfrm = (parent: Element | null): Element | null => (parent ? child(parent, "xfrm") : null);
  let xfrm: Element | null;
  if (kind === "graphicFrame") {
    xfrm = findXfrm(shape);
    if (!xfrm) {
      xfrm = doc.createElementNS(P_NS, "p:xfrm");
      const extLst = child(shape, "extLst");
      if (extLst) shape.insertBefore(xfrm, extLst);
      else shape.appendChild(xfrm);
    }
  } else {
    const holderName = kind === "grpSp" ? "grpSpPr" : "spPr";
    let holder = child(shape, holderName);
    if (!holder) {
      holder = doc.createElementNS(P_NS, `p:${holderName}`);
      const nv = child(shape, kind === "grpSp" ? "nvGrpSpPr" : "nvSpPr");
      if (nv && nv.nextSibling) shape.insertBefore(holder, nv.nextSibling);
      else shape.appendChild(holder);
    }
    xfrm = findXfrm(holder);
    if (!xfrm) {
      xfrm = doc.createElementNS(A_NS, "a:xfrm");
      holder.insertBefore(xfrm, holder.firstChild);
    }
  }
  let off = child(xfrm, "off");
  if (!off) {
    off = doc.createElementNS(A_NS, "a:off");
    xfrm.insertBefore(off, xfrm.firstChild);
  }
  let ext = child(xfrm, "ext");
  if (!ext) {
    ext = doc.createElementNS(A_NS, "a:ext");
    const afterOff = off.nextSibling;
    if (afterOff) xfrm.insertBefore(ext, afterOff);
    else xfrm.appendChild(ext);
  }
  if (typeof geom.x === "number" && Number.isFinite(geom.x)) off.setAttribute("x", String(Math.round(geom.x)));
  if (typeof geom.y === "number" && Number.isFinite(geom.y)) off.setAttribute("y", String(Math.round(geom.y)));
  if (typeof geom.cx === "number" && Number.isFinite(geom.cx)) ext.setAttribute("cx", String(Math.max(1, Math.round(geom.cx))));
  if (typeof geom.cy === "number" && Number.isFinite(geom.cy)) ext.setAttribute("cy", String(Math.max(1, Math.round(geom.cy))));
  deck.zip.file(slide.path, serializeXml(doc));
  return commitDeck(deck);
}
