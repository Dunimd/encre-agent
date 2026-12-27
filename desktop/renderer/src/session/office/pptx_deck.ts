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
 * Deck-level PresentationML operations for the Slides app: slide transitions,
 * object animations, hidden slides, notes, theme colours / fonts, slide
 * background, slide size, sections, final flag and review comments.
 *
 * Standard OOXML (`p:transition`, `p:sld/@show`, notes parts, theme part,
 * `p:bg`, `p:sldSz`) is written where PowerPoint understands it; editor-only
 * state (animation presets, sections, comments, transition sound, final flag)
 * lives in an `p:extLst` extension (`urn:encre:pptx`) that PowerPoint ignores.
 */

import JSZip from "jszip";
import {
  commitDeck,
  normalizePart,
  openDeck,
  parseXml,
  readSlides,
  serializeXml,
} from "./pptx_slides.js";

const P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main";
const A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main";
const R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships";
const REL_NOTES = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide";
const CT_NOTES = "application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml";
const EP_NS = "urn:encre:pptx";
const URI_SLIDE = "{6C1A9E4B-2F7D-4B8A-9C3E-5A1D7F2B8E61}";
const URI_DECK = "{B7E2C4D9-81A3-4F6C-A2D5-9E0B3C7F1A48}";

export interface TransitionSpec {
  effect: string;
  speed: "slow" | "med" | "fast";
  advanceClick: boolean;
  /** 0 = manual advance only. */
  advanceAfterMs: number;
  sound: string;
  /** Optional direction for push / wipe / blinds / comb / strips. */
  direction?: string;
}

export interface AnimationSpec {
  effect: string;
  /** milliseconds */
  duration: number;
  delay: number;
  start: "click" | "withPrev" | "afterPrev";
  /** object slot on the slide (0 = first top-level shape, -1 = all text blocks) */
  target: number;
}

export interface SlideComment {
  id: number;
  author: string;
  text: string;
  slide: number;
}

export interface SlideCustomMeta {
  transition?: TransitionSpec | null;
  animations?: AnimationSpec[];
  comments?: Array<{ id: number; author: string; text: string }>;
}

export interface DeckCustomMeta {
  theme?: string;
  sections?: Array<{ name: string; start: number }>;
  final?: boolean;
  comments?: SlideComment[];
  lock?: { salt: string; hash: string };
}

export interface SlideMeta {
  hidden: boolean;
  transition: TransitionSpec | null;
  animations: AnimationSpec[];
  notes: string;
  layout: string;
  background: string;
  comments: Array<{ id: number; author: string; text: string }>;
}

export interface DeckInfo {
  cx: number;
  cy: number;
  theme: string;
  final: boolean;
  locked: boolean;
  sections: Array<{ name: string; start: number }>;
  slides: SlideMeta[];
}

export interface ThemePreset {
  id: string;
  /** Localized display name falls back to this label. */
  label: string;
  dk1: string;
  lt1: string;
  dk2: string;
  lt2: string;
  accent1: string;
  accent2: string;
  accent3: string;
  accent4: string;
  accent5: string;
  accent6: string;
  hlink: string;
  folHlink: string;
  majorFont: string;
  minorFont: string;
  background: string;
  titleColor: string;
  textColor: string;
  accent: string;
}

/** Built-in theme presets used by the Design tab and template gallery. */
export const THEME_PRESETS: ThemePreset[] = [
  { id: "office-blue", label: "Office Blue", dk1: "1F2937", lt1: "FFFFFF", dk2: "374151", lt2: "F3F4F6", accent1: "2F5597", accent2: "4472C4", accent3: "5B9BD5", accent4: "ED7D31", accent5: "70AD47", accent6: "FFC000", hlink: "0563C1", folHlink: "954F72", majorFont: "Calibri", minorFont: "Calibri", background: "FFFFFF", titleColor: "1F2937", textColor: "374151", accent: "2F5597" },
  { id: "wps-red", label: "WPS Red", dk1: "2B1B1B", lt1: "FFFFFF", dk2: "4A2E2E", lt2: "FAF3F2", accent1: "C0392B", accent2: "E05A47", accent3: "F0A35E", accent4: "7A9E9F", accent5: "8E6C88", accent6: "D9A441", hlink: "B03A2E", folHlink: "7D3C98", majorFont: "Microsoft YaHei", minorFont: "Microsoft YaHei", background: "FFFFFF", titleColor: "2B1B1B", textColor: "4A2E2E", accent: "C0392B" },
  { id: "forest", label: "Forest", dk1: "1E3229", lt1: "FFFFFF", dk2: "2F4F3E", lt2: "F1F6F2", accent1: "2E6B4F", accent2: "5D9C76", accent3: "A3C9A8", accent4: "C7A76C", accent5: "7C9EB2", accent6: "D98E73", hlink: "2E6B4F", folHlink: "6B4F7A", majorFont: "Georgia", minorFont: "Georgia", background: "FFFFFF", titleColor: "1E3229", textColor: "2F4F3E", accent: "2E6B4F" },
  { id: "ocean", label: "Ocean", dk1: "13293D", lt1: "FFFFFF", dk2: "24435F", lt2: "EDF4FA", accent1: "1F6F8B", accent2: "3E9EB5", accent3: "7FC8D8", accent4: "E3B23C", accent5: "6C8EAD", accent6: "D97B66", hlink: "1565C0", folHlink: "7B4B94", majorFont: "Segoe UI", minorFont: "Segoe UI", background: "FFFFFF", titleColor: "13293D", textColor: "24435F", accent: "1F6F8B" },
  { id: "sunset", label: "Sunset", dk1: "3B2A26", lt1: "FFFFFF", dk2: "5A3E36", lt2: "FBF3EE", accent1: "B85C38", accent2: "E08E45", accent3: "F2C078", accent4: "A44A3F", accent5: "6D6875", accent6: "8A9A5B", hlink: "B85C38", folHlink: "8A4F7D", majorFont: "Georgia", minorFont: "Calibri", background: "FFFFFF", titleColor: "3B2A26", textColor: "5A3E36", accent: "B85C38" },
  { id: "mono", label: "Monochrome", dk1: "111111", lt1: "FFFFFF", dk2: "333333", lt2: "F2F2F2", accent1: "222222", accent2: "4A4A4A", accent3: "777777", accent4: "9E9E9E", accent5: "BDBDBD", accent6: "555555", hlink: "222222", folHlink: "555555", majorFont: "Arial", minorFont: "Arial", background: "FFFFFF", titleColor: "111111", textColor: "333333", accent: "222222" },
];

function local(el: Element): string {
  return (el.localName || el.nodeName).replace(/^.*:/, "");
}

function directChild(parent: Element, name: string): Element | null {
  for (const n of Array.from(parent.childNodes)) {
    if (n.nodeType !== 1) continue;
    const e = n as Element;
    if (local(e) === name) return e;
  }
  return null;
}

function removeDirect(parent: Element, name: string): void {
  for (const n of Array.from(parent.childNodes)) {
    if (n.nodeType === 1 && local(n as Element) === name) parent.removeChild(n);
  }
}

function readCustomMeta<T>(root: Element, uri: string): T | null {
  const extLst = directChild(root, "extLst");
  if (!extLst) return null;
  for (const n of Array.from(extLst.childNodes)) {
    if (n.nodeType !== 1) continue;
    const ext = n as Element;
    if (ext.getAttribute("uri") !== uri) continue;
    const meta = directChild(ext, "meta");
    if (!meta) continue;
    try {
      return JSON.parse(meta.textContent || "{}") as T;
    } catch {
      return null;
    }
  }
  return null;
}

function writeCustomMeta(doc: Document, root: Element, uri: string, value: unknown): void {
  let extLst = directChild(root, "extLst");
  if (!extLst) {
    extLst = doc.createElementNS(P_NS, "p:extLst");
    root.appendChild(extLst);
  }
  for (const n of Array.from(extLst.childNodes)) {
    if (n.nodeType !== 1) continue;
    const ext = n as Element;
    if (ext.getAttribute("uri") === uri) extLst.removeChild(ext);
  }
  const ext = doc.createElementNS(P_NS, "p:ext");
  ext.setAttribute("uri", uri);
  const meta = doc.createElementNS(EP_NS, "ep:meta");
  meta.textContent = JSON.stringify(value);
  ext.appendChild(meta);
  extLst.appendChild(ext);
}

/* ── Transition XML mapping ───────────────────────────────────────── */

function transitionChild(effect: string, dir = ""): string {
  switch (effect) {
    case "smooth": return "<p:fade/>";
    case "fade": return "<p:fade/>";
    case "push": return `<p:push dir="${dir || "u"}"/>`;
    case "wipe": return `<p:wipe dir="${dir || "l"}"/>`;
    case "shape": return '<p:split orient="horz" dir="out"/>';
    case "dissolve": return "<p:dissolve/>";
    case "ripple": return "<p:circle/>";
    case "newsflash": return "<p:newsflash/>";
    case "wheel": return '<p:wheel spokes="4"/>';
    case "blinds": return `<p:blinds dir="${dir || "horz"}"/>`;
    case "comb": return `<p:comb dir="${dir || "horz"}"/>`;
    case "strips": return `<p:strips dir="${dir || "lu"}"/>`;
    default: return "";
  }
}

const TRANSITION_TAG_EFFECT: Record<string, string> = {
  fade: "fade",
  push: "push",
  wipe: "wipe",
  split: "shape",
  dissolve: "dissolve",
  circle: "ripple",
  newsflash: "newsflash",
  wheel: "wheel",
  blinds: "blinds",
  comb: "comb",
  strips: "strips",
};

function parseTransition(root: Element, custom: SlideCustomMeta | null): TransitionSpec | null {
  if (custom?.transition) return { ...custom.transition };
  const tr = directChild(root, "transition");
  if (!tr) return null;
  let effect = "fade";
  for (const n of Array.from(tr.childNodes)) {
    if (n.nodeType !== 1) continue;
    const name = local(n as Element);
    if (TRANSITION_TAG_EFFECT[name]) {
      effect = TRANSITION_TAG_EFFECT[name];
      break;
    }
  }
  const spd = tr.getAttribute("spd");
  const advTm = parseInt(tr.getAttribute("advTm") || "0", 10) || 0;
  return {
    effect,
    speed: spd === "slow" || spd === "fast" ? spd : "med",
    advanceClick: tr.getAttribute("advClick") !== "0",
    advanceAfterMs: advTm,
    sound: "",
  };
}

/* ── Reading deck info ────────────────────────────────────────────── */

async function readNotesForSlide(zip: JSZip, slidePath: string): Promise<string> {
  const rels = zip.file(slidePath.replace(/([^/]+)$/, "_rels/$1.rels"));
  if (!rels) return "";
  const relDoc = parseXml(await rels.async("string"));
  for (const rel of Array.from(relDoc.getElementsByTagName("Relationship"))) {
    if (!(rel.getAttribute("Type") || "").endsWith("/notesSlide")) continue;
    const target = normalizePart(rel.getAttribute("Target") || "");
    const file = zip.file(target);
    if (!file) continue;
    const doc = parseXml(await file.async("string"));
    for (const sp of Array.from(doc.getElementsByTagName("p:sp"))) {
      const ph = sp.getElementsByTagName("p:ph")[0];
      if (!ph || (ph.getAttribute("type") || "") !== "body") continue;
      const lines: string[] = [];
      for (const p of Array.from(sp.getElementsByTagName("a:p"))) {
        lines.push(Array.from(p.getElementsByTagName("a:t")).map((t) => t.textContent || "").join(""));
      }
      return lines.join("\n").replace(/\n+$/, "");
    }
  }
  return "";
}

async function readLayoutName(zip: JSZip, slidePath: string): Promise<string> {
  const rels = zip.file(slidePath.replace(/([^/]+)$/, "_rels/$1.rels"));
  if (!rels) return "";
  const relDoc = parseXml(await rels.async("string"));
  for (const rel of Array.from(relDoc.getElementsByTagName("Relationship"))) {
    if (!(rel.getAttribute("Type") || "").endsWith("/slideLayout")) continue;
    const target = normalizePart(rel.getAttribute("Target") || "");
    const file = zip.file(target);
    if (!file) return "";
    try {
      const doc = parseXml(await file.async("string"));
      return doc.getElementsByTagName("p:cSld")[0]?.getAttribute("name") || target.split("/").pop() || "";
    } catch {
      return target.split("/").pop() || "";
    }
  }
  return "";
}

function readBackground(root: Element): string {
  const cSld = directChild(root, "cSld");
  const bg = cSld ? directChild(cSld, "bg") : null;
  if (!bg) return "";
  const clr = bg.getElementsByTagName("a:srgbClr")[0];
  return clr?.getAttribute("val") || "";
}

export async function readDeckInfo(bytes: Uint8Array): Promise<DeckInfo> {
  const zip = await JSZip.loadAsync(bytes);
  const presDoc = parseXml(await zip.file("ppt/presentation.xml")!.async("string"));
  const relsDoc = parseXml(await zip.file("ppt/_rels/presentation.xml.rels")!.async("string"));
  const slidesRef = await readSlides(zip, presDoc, relsDoc);
  const deckMeta = readCustomMeta<DeckCustomMeta>(presDoc.documentElement, URI_DECK) || {};
  const sz = presDoc.getElementsByTagName("p:sldSz")[0];
  const slides: SlideMeta[] = [];
  for (const ref of slidesRef) {
    const file = zip.file(ref.path);
    if (!file) continue;
    const doc = parseXml(await file.async("string"));
    const root = doc.documentElement;
    const cm = readCustomMeta<SlideCustomMeta>(root, URI_SLIDE) || {};
    slides.push({
      hidden: root.getAttribute("show") === "0",
      transition: parseTransition(root, cm),
      animations: Array.isArray(cm.animations) ? cm.animations : [],
      notes: await readNotesForSlide(zip, ref.path),
      layout: await readLayoutName(zip, ref.path),
      background: readBackground(root),
      comments: Array.isArray(cm.comments) ? cm.comments : [],
    });
  }
  return {
    cx: parseInt(sz?.getAttribute("cx") || "9144000", 10),
    cy: parseInt(sz?.getAttribute("cy") || "6858000", 10),
    theme: deckMeta.theme || "office-blue",
    final: !!deckMeta.final,
    locked: !!deckMeta.lock?.hash,
    sections: Array.isArray(deckMeta.sections) ? deckMeta.sections : [],
    slides,
  };
}

async function mutateSlide(
  bytes: Uint8Array,
  index: number,
  fn: (doc: Document, root: Element, cm: SlideCustomMeta) => void,
): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const slide = slides[index];
  if (!slide) throw new Error("Slide index out of range");
  const file = deck.zip.file(slide.path);
  if (!file) throw new Error("Slide part missing");
  const doc = parseXml(await file.async("string"));
  const root = doc.documentElement;
  const cm = readCustomMeta<SlideCustomMeta>(root, URI_SLIDE) || {};
  fn(doc, root, cm);
  writeCustomMeta(doc, root, URI_SLIDE, cm);
  deck.zip.file(slide.path, serializeXml(doc));
  return commitDeck(deck);
}

async function mutatePresentation(
  bytes: Uint8Array,
  fn: (deck: Awaited<ReturnType<typeof openDeck>>, meta: DeckCustomMeta) => void,
): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const meta = readCustomMeta<DeckCustomMeta>(deck.presDoc.documentElement, URI_DECK) || {};
  fn(deck, meta);
  writeCustomMeta(deck.presDoc, deck.presDoc.documentElement, URI_DECK, meta);
  return commitDeck(deck);
}

/* ── Transitions / animations / hidden / background ───────────────── */

export async function applyTransition(
  bytes: Uint8Array,
  indexes: number[],
  spec: TransitionSpec | null,
): Promise<Uint8Array> {
  let out = bytes;
  for (const index of indexes) {
    out = await mutateSlide(out, index, (doc, root, cm) => {
      removeDirect(root, "transition");
      if (!spec || spec.effect === "none") {
        cm.transition = null;
        return;
      }
      cm.transition = { ...spec };
      let xml = `<root xmlns:p="${P_NS}"><p:transition spd="${spec.speed}" advClick="${spec.advanceClick ? "1" : "0"}"${spec.advanceAfterMs > 0 ? ` advTm="${Math.round(spec.advanceAfterMs)}"` : ""}>${transitionChild(spec.effect, spec.direction)}</p:transition></root>`;
      const parsed = parseXml(xml).documentElement;
      let el: Element | null = null;
      for (const n of Array.from(parsed.childNodes)) if (n.nodeType === 1) { el = n as Element; break; }
      if (!el) return;
      const imported = doc.importNode(el, true);
      const timing = directChild(root, "timing");
      const extLst = directChild(root, "extLst");
      const anchor = timing || extLst;
      if (anchor) root.insertBefore(imported, anchor);
      else root.appendChild(imported);
    });
  }
  return out;
}

export async function applyAnimations(
  bytes: Uint8Array,
  indexes: number[],
  animations: AnimationSpec[],
): Promise<Uint8Array> {
  let out = bytes;
  for (const index of indexes) {
    out = await mutateSlide(out, index, (_doc, _root, cm) => {
      cm.animations = animations.map((a) => ({ ...a }));
    });
  }
  return out;
}

export async function setHiddenSlides(bytes: Uint8Array, indexes: number[], hidden: boolean): Promise<Uint8Array> {
  let out = bytes;
  for (const index of indexes) {
    out = await mutateSlide(out, index, (_doc, root) => {
      if (hidden) root.setAttribute("show", "0");
      else root.removeAttribute("show");
    });
  }
  return out;
}

export async function setSlideBackground(bytes: Uint8Array, indexes: number[], color: string | null): Promise<Uint8Array> {
  let out = bytes;
  for (const index of indexes) {
    out = await mutateSlide(out, index, (doc, root) => {
      const cSld = directChild(root, "cSld");
      if (!cSld) return;
      removeDirect(cSld, "bg");
      if (!color) return;
      const hex = color.replace(/^#/, "").toUpperCase();
      const xml =
        `<root xmlns:p="${P_NS}" xmlns:a="${A_NS}"><p:bg><p:bgPr><a:solidFill><a:srgbClr val="${hex}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg></root>`;
      const parsed = parseXml(xml).documentElement;
      let bg: Element | null = null;
      for (const n of Array.from(parsed.childNodes)) if (n.nodeType === 1) { bg = n as Element; break; }
      if (!bg) return;
      const imported = doc.importNode(bg, true);
      cSld.insertBefore(imported, cSld.firstChild);
    });
  }
  return out;
}

/* ── Notes ────────────────────────────────────────────────────────── */

export async function setSlideNotes(bytes: Uint8Array, index: number, text: string): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  const slide = slides[index];
  if (!slide) throw new Error("Slide index out of range");
  const relsPath = slide.path.replace(/([^/]+)$/, "_rels/$1.rels");
  const relsFile = deck.zip.file(relsPath);
  const relDoc = relsFile ? parseXml(await relsFile.async("string")) : parseXml(`<Relationships xmlns="${REL_NS}"/>`);
  let notesTarget = "";
  for (const rel of Array.from(relDoc.getElementsByTagName("Relationship"))) {
    if ((rel.getAttribute("Type") || "").endsWith("/notesSlide")) {
      notesTarget = normalizePart(rel.getAttribute("Target") || "");
      break;
    }
  }
  const lines = text.replace(/\r/g, "").split("\n");
  const paraXml = lines
    .map((line) => `<a:p><a:r><a:rPr lang="zh-CN" sz="1200" dirty="0"/><a:t>${escapeText(line)}</a:t></a:r></a:p>`)
    .join("") || "<a:p><a:endParaRPr lang=\"zh-CN\"/></a:p>";

  if (!notesTarget || !deck.zip.file(notesTarget)) {
    let maxPart = 0;
    for (const name of Object.keys(deck.zip.files)) {
      const m = /^ppt\/notesSlides\/notesSlide(\d+)\.xml$/.exec(name);
      if (m) maxPart = Math.max(maxPart, parseInt(m[1], 10));
    }
    const n = maxPart + 1;
    notesTarget = `ppt/notesSlides/notesSlide${n}.xml`;
    const notesXml =
      `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n` +
      `<p:notes xmlns:a="${A_NS}" xmlns:r="${R_NS}" xmlns:p="${P_NS}"><p:cSld><p:spTree>` +
      `<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>` +
      `<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>` +
      `<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes Placeholder 1"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>` +
      `<p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/>${paraXml}</p:txBody></p:sp>` +
      `</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>`;
    deck.zip.file(notesTarget, notesXml);
    const relPart = notesTarget.replace(/([^/]+)$/, "_rels/$1.rels");
    const relTargetFromNotes = `../slides/${slide.path.split("/").pop()}`;
    let notesRels = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="${REL_NS}">` +
      `<Relationship Id="rId1" Type="${REL_NOTES.replace("notesSlide", "slide")}" Target="${relTargetFromNotes}"/>`;
    const masterFile = Object.keys(deck.zip.files).find((f) => /^ppt\/notesMasters\/notesMaster\d+\.xml$/.test(f));
    if (masterFile) {
      notesRels += `<Relationship Id="rId2" Type="${REL_NOTES.replace("notesSlide", "notesMaster")}" Target="../notesMasters/${masterFile.split("/").pop()}"/>`;
    }
    notesRels += `</Relationships>`;
    deck.zip.file(relPart, notesRels);

    let maxRid = 0;
    for (const rel of Array.from(relDoc.getElementsByTagName("Relationship"))) {
      const m = /^rId(\d+)$/.exec(rel.getAttribute("Id") || "");
      if (m) maxRid = Math.max(maxRid, parseInt(m[1], 10));
    }
    const rid = `rId${maxRid + 1}`;
    const rel = relDoc.createElementNS(REL_NS, "Relationship");
    rel.setAttribute("Id", rid);
    rel.setAttribute("Type", REL_NOTES);
    rel.setAttribute("Target", `../notesSlides/notesSlide${n}.xml`);
    relDoc.documentElement.appendChild(rel);
    deck.zip.file(relsPath, serializeXml(relDoc));

    let hasNotesCt = false;
    for (const ov of Array.from(deck.ctDoc.getElementsByTagName("Override"))) {
      if (ov.getAttribute("ContentType") === CT_NOTES) hasNotesCt = true;
    }
    if (!hasNotesCt) {
      const ov = deck.ctDoc.createElementNS("http://schemas.openxmlformats.org/package/2006/content-types", "Override");
      ov.setAttribute("PartName", `/${notesTarget}`);
      ov.setAttribute("ContentType", CT_NOTES);
      deck.ctDoc.documentElement.appendChild(ov);
    }
  } else {
    const doc = parseXml(await deck.zip.file(notesTarget)!.async("string"));
    let body: Element | null = null;
    for (const sp of Array.from(doc.getElementsByTagName("p:sp"))) {
      const ph = sp.getElementsByTagName("p:ph")[0];
      if (ph && (ph.getAttribute("type") || "") === "body") {
        body = sp;
        break;
      }
    }
    if (!body) throw new Error("Notes body placeholder missing");
    let txBody = directChild(body, "txBody");
    if (!txBody) {
      txBody = doc.createElementNS(P_NS, "p:txBody");
      body.appendChild(txBody);
    }
    for (const p of Array.from(Array.from(txBody.childNodes))) {
      if (p.nodeType === 1 && local(p as Element) === "p") txBody.removeChild(p);
    }
    const parsed = parseXml(`<root xmlns:a="${A_NS}">${paraXml}</root>`).documentElement;
    let anchor: ChildNode | null = null;
    for (const n of Array.from(txBody.childNodes)) {
      if (n.nodeType === 1 && local(n as Element) !== "bodyPr" && local(n as Element) !== "lstStyle") {
        anchor = n;
        break;
      }
    }
    for (const n of Array.from(parsed.childNodes)) {
      if (n.nodeType !== 1) continue;
      const imported = doc.importNode(n as Element, true);
      if (anchor) txBody.insertBefore(imported, anchor);
      else txBody.appendChild(imported);
    }
    deck.zip.file(notesTarget, serializeXml(doc));
  }
  return deck.zip.generateAsync({ type: "uint8array", compression: "DEFLATE" });
}

function escapeText(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

/* ── Slide size, theme, sections, final, comments ─────────────────── */

export async function setSlideSize(bytes: Uint8Array, cx: number, cy: number): Promise<Uint8Array> {
  const deck = await openDeck(bytes);
  const sz = deck.presDoc.getElementsByTagName("p:sldSz")[0];
  if (!sz) throw new Error("Slide size missing");
  sz.setAttribute("cx", String(Math.round(cx)));
  sz.setAttribute("cy", String(Math.round(cy)));
  sz.setAttribute("type", "custom");
  return commitDeck(deck);
}

export async function applyTheme(bytes: Uint8Array, themeId: string): Promise<Uint8Array> {
  const preset = THEME_PRESETS.find((p) => p.id === themeId);
  if (!preset) throw new Error("Unknown theme");
  return applyThemePreset(bytes, preset);
}

/** Write an arbitrary theme preset (colours + major/minor fonts) into theme1.xml. */
export async function applyThemePreset(bytes: Uint8Array, preset: ThemePreset): Promise<Uint8Array> {
  const zip = await JSZip.loadAsync(bytes);
  const themeFile = zip.file("ppt/theme/theme1.xml");
  if (!themeFile) throw new Error("Theme part missing");
  const doc = parseXml(await themeFile.async("string"));
  const root = doc.documentElement;
  root.setAttribute("name", preset.id);
  const clrScheme = Array.from(root.getElementsByTagName("a:clrScheme"))[0];
  if (clrScheme) {
    for (const n of Array.from(Array.from(clrScheme.childNodes))) clrScheme.removeChild(n);
    const entries: Array<[string, string]> = [
      ["dk1", preset.dk1], ["lt1", preset.lt1], ["dk2", preset.dk2], ["lt2", preset.lt2],
      ["accent1", preset.accent1], ["accent2", preset.accent2], ["accent3", preset.accent3],
      ["accent4", preset.accent4], ["accent5", preset.accent5], ["accent6", preset.accent6],
      ["hlink", preset.hlink], ["folHlink", preset.folHlink],
    ];
    for (const [tag, color] of entries) {
      const el = doc.createElementNS(A_NS, `a:${tag}`);
      const clr = doc.createElementNS(A_NS, "a:srgbClr");
      clr.setAttribute("val", color);
      el.appendChild(clr);
      clrScheme.appendChild(el);
    }
  }
  const fontScheme = Array.from(root.getElementsByTagName("a:fontScheme"))[0];
  if (fontScheme) {
    const applyFont = (containerName: "majorFont" | "minorFont", face: string) => {
      const container = Array.from(fontScheme.getElementsByTagName(`a:${containerName}`))[0];
      if (!container) return;
      for (const tag of ["latin", "ea", "cs"]) {
        let el = Array.from(container.childNodes).find((n) => n.nodeType === 1 && local(n as Element) === tag) as Element | undefined;
        if (!el) {
          el = doc.createElementNS(A_NS, `a:${tag}`);
          container.insertBefore(el, container.firstChild);
        }
        el.setAttribute("typeface", face);
      }
    };
    applyFont("majorFont", preset.majorFont);
    applyFont("minorFont", preset.minorFont);
  }
  zip.file("ppt/theme/theme1.xml", serializeXml(doc));
  const next = await zip.generateAsync({ type: "uint8array", compression: "DEFLATE" });
  return mutatePresentation(next, (_deck, meta) => {
    meta.theme = preset.id;
  });
}

export async function setDeckSections(bytes: Uint8Array, sections: Array<{ name: string; start: number }>): Promise<Uint8Array> {
  return mutatePresentation(bytes, (_deck, meta) => {
    meta.sections = sections
      .filter((s) => Number.isFinite(s.start) && s.start >= 0)
      .map((s) => ({ name: s.name || "Section", start: Math.floor(s.start) }))
      .sort((a, b) => a.start - b.start);
  });
}

export async function setDeckFinal(bytes: Uint8Array, final: boolean): Promise<Uint8Array> {
  return mutatePresentation(bytes, (_deck, meta) => {
    meta.final = final;
  });
}

export async function setDeckLock(bytes: Uint8Array, lock: { salt: string; hash: string } | null): Promise<Uint8Array> {
  return mutatePresentation(bytes, (_deck, meta) => {
    if (lock) meta.lock = lock;
    else delete meta.lock;
  });
}

export async function getDeckLockSalt(bytes: Uint8Array): Promise<{ salt: string; hash: string } | null> {
  const zip = await JSZip.loadAsync(bytes);
  const presFile = zip.file("ppt/presentation.xml");
  if (!presFile) return null;
  const doc = parseXml(await presFile.async("string"));
  const meta = readCustomMeta<DeckCustomMeta>(doc.documentElement, URI_DECK);
  return meta?.lock ?? null;
}

export async function addSlideComment(
  bytes: Uint8Array,
  slideIndex: number,
  author: string,
  text: string,
): Promise<Uint8Array> {
  let id = 1;
  const deck = await openDeck(bytes);
  const slides = await readSlides(deck.zip, deck.presDoc, deck.relsDoc);
  for (const ref of slides) {
    const file = deck.zip.file(ref.path);
    if (!file) continue;
    try {
      const doc = parseXml(await file.async("string"));
      const cm = readCustomMeta<SlideCustomMeta>(doc.documentElement, URI_SLIDE);
      for (const c of cm?.comments || []) id = Math.max(id, c.id + 1);
    } catch { /* skip */ }
  }
  return mutateSlide(bytes, slideIndex, (_doc, _root, cm) => {
    const list = cm.comments || [];
    list.push({ id, author, text });
    cm.comments = list;
  });
}

export async function deleteSlideComment(bytes: Uint8Array, slideIndex: number, id: number): Promise<Uint8Array> {
  return mutateSlide(bytes, slideIndex, (_doc, _root, cm) => {
    cm.comments = (cm.comments || []).filter((c) => c.id !== id);
  });
}