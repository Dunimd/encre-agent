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
 * WordprocessingML (.docx) package writer for the Office viewer's Word app.
 *
 * Turns the viewer's neutral document model (paragraphs with inline runs,
 * list items, tables) into a valid .docx Open Packaging Convention archive:
 * document.xml, styles.xml, numbering.xml, core properties and hyperlink
 * relationships. Pure string building plus JSZip, so the same code runs in
 * the renderer and in a plain Node process.
 *
 * Styles shipped: Normal, Title, Heading 1-3 (outline levels so the Word
 * navigation pane and mammoth both see the outline), List Bullet,
 * List Number and Table Grid. A4 page with configurable margins.
 */

import JSZip from "jszip";

export type DocAlign = "left" | "center" | "right" | "both";

export interface DocRun {
  text: string;
  bold?: boolean;
  italic?: boolean;
  underline?: boolean;
  strike?: boolean;
  sub?: boolean;
  sup?: boolean;
  /** Hex RGB without `#`. */
  color?: string;
  /** Hex RGB background fill (highlight). */
  highlight?: string;
  /** Font size in px (CSS pixels); written as half-points. */
  sizePx?: number;
  font?: string;
  href?: string;
}

export type DocStyle = "Normal" | "Title" | "Heading1" | "Heading2" | "Heading3" | "ListBullet" | "ListNumber";

export interface DocParagraph {
  kind: "p";
  style?: DocStyle;
  align?: DocAlign;
  /** Multiple of single line spacing (1, 1.15, 1.5, 2 ...). */
  lineHeight?: number;
  /** Left indent in px. */
  indentPx?: number;
  runs: DocRun[];
}

export interface DocTableCell {
  paragraphs: DocRun[][];
}

export interface DocTable {
  kind: "tbl";
  rows: DocTableCell[][];
}

export type DocBlock = DocParagraph | DocTable;

export interface DocMargins {
  topPx: number;
  rightPx: number;
  bottomPx: number;
  leftPx: number;
}

export interface DocModel {
  blocks: DocBlock[];
  margins?: DocMargins;
}

export interface DocMeta {
  title?: string;
  author?: string;
}

/** A4 portrait, in twentieths of a point (twips). */
const PAGE_W = 11906;
const PAGE_H = 16838;
const DEFAULT_MARGINS: DocMargins = { topPx: 96, rightPx: 96, bottomPx: 96, leftPx: 96 };
const PX_TO_TWIPS = 15;

const XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';
const W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main";
const R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";

function esc(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function hex6(v: string | undefined): string | undefined {
  if (!v) return undefined;
  const m = /^#?([0-9a-fA-F]{6})$/.exec(v.trim());
  return m ? m[1].toUpperCase() : undefined;
}

function runXml(run: DocRun): string {
  const rPr: string[] = [];
  if (run.font) {
    const f = esc(run.font);
    rPr.push(`<w:rFonts w:ascii="${f}" w:hAnsi="${f}" w:eastAsia="${f}" w:cs="${f}"/>`);
  }
  if (run.bold) rPr.push("<w:b/>");
  if (run.italic) rPr.push("<w:i/>");
  if (run.strike) rPr.push("<w:strike/>");
  const color = hex6(run.color);
  if (color) rPr.push(`<w:color w:val="${color}"/>`);
  if (run.sizePx && run.sizePx > 0) {
    const hp = Math.max(2, Math.round(run.sizePx * 1.5));
    rPr.push(`<w:sz w:val="${hp}"/><w:szCs w:val="${hp}"/>`);
  }
  const hl = hex6(run.highlight);
  if (hl) rPr.push(`<w:shd w:val="clear" w:color="auto" w:fill="${hl}"/>`);
  if (run.underline) rPr.push('<w:u w:val="single"/>');
  if (run.sub) rPr.push('<w:vertAlign w:val="subscript"/>');
  if (run.sup) rPr.push('<w:vertAlign w:val="superscript"/>');
  const rPrXml = rPr.length ? `<w:rPr>${rPr.join("")}</w:rPr>` : "";
  const parts = run.text.split("\n");
  const body = parts
    .map((line) => `<w:t xml:space="preserve">${esc(line)}</w:t>`)
    .join("<w:br/>");
  return `<w:r>${rPrXml}${body}</w:r>`;
}

function paragraphXml(p: DocParagraph, links: Map<string, string>): string {
  const pPr: string[] = [];
  const style = p.style && p.style !== "Normal" ? p.style : "";
  if (style) pPr.push(`<w:pStyle w:val="${style}"/>`);
  if (p.lineHeight && p.lineHeight !== 1) {
    pPr.push(`<w:spacing w:line="${Math.round(p.lineHeight * 240)}" w:lineRule="auto"/>`);
  }
  if (p.indentPx && p.indentPx > 0) {
    const tw = Math.round(p.indentPx * PX_TO_TWIPS);
    pPr.push(`<w:ind w:left="${tw}"/>`);
  }
  if (p.align && p.align !== "left" && p.align !== "both") pPr.push(`<w:jc w:val="${p.align}"/>`);
  if (p.align === "both") pPr.push('<w:jc w:val="both"/>');

  const runs: string[] = [];
  let buf: DocRun[] = [];
  const flush = () => {
    for (const r of buf) if (r.text) runs.push(runXml(r));
    buf = [];
  };
  for (const r of p.runs) {
    if (r.href) {
      flush();
      let id = links.get(r.href);
      if (!id) {
        id = `rId${links.size + 3}`;
        links.set(r.href, id);
      }
      const linkRpr = `<w:rPr><w:color w:val="0563C1"/><w:u w:val="single"/></w:rPr>`;
      const text = r.text
        .split("\n")
        .map((l) => `<w:t xml:space="preserve">${esc(l)}</w:t>`)
        .join("<w:br/>");
      runs.push(`<w:hyperlink r:id="${id}" w:history="1"><w:r>${linkRpr}${text}</w:r></w:hyperlink>`);
      continue;
    }
    buf.push(r);
  }
  flush();
  const pPrXml = pPr.length ? `<w:pPr>${pPr.join("")}</w:pPr>` : "";
  return `<w:p>${pPrXml}${runs.join("")}</w:p>`;
}

function tableXml(tbl: DocTable, links: Map<string, string>, contentWidth: number): string {
  const cols = tbl.rows.reduce((m, r) => Math.max(m, r.length), 0) || 1;
  const colW = Math.max(480, Math.floor(contentWidth / cols));
  const grid = Array.from({ length: cols }, () => `<w:gridCol w:w="${colW}"/>`).join("");
  const borders =
    "<w:tblBorders>" +
    ["top", "left", "bottom", "right", "insideH", "insideV"]
      .map((side) => `<w:${side} w:val="single" w:sz="4" w:space="0" w:color="A6A6A6"/>`)
      .join("") +
    "</w:tblBorders>";
  const rows = tbl.rows
    .map((row) => {
      const cells: string[] = [];
      for (let c = 0; c < cols; c++) {
        const cell = row[c] ?? { paragraphs: [] };
        const paras = cell.paragraphs.length ? cell.paragraphs : [[]];
        const body = paras.map((runs) => paragraphXml({ kind: "p", runs }, links)).join("");
        cells.push(`<w:tc><w:tcPr><w:tcW w:w="${colW}" w:type="dxa"/></w:tcPr>${body}</w:tc>`);
      }
      return `<w:tr>${cells.join("")}</w:tr>`;
    })
    .join("");
  return (
    "<w:tbl><w:tblPr>" +
    '<w:tblStyle w:val="TableGrid"/>' +
    `<w:tblW w:w="${colW * cols}" w:type="dxa"/>` +
    borders +
    '<w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="1" w:lastColumn="0" w:noHBand="0" w:noVBand="1"/>' +
    `</w:tblPr><w:tblGrid>${grid}</w:tblGrid>${rows}</w:tbl>`
  );
}

const STYLES_XML =
  XML_HEAD +
  `<w:styles xmlns:w="${W_NS}">` +
  "<w:docDefaults>" +
  '<w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="DengXian" w:cs="Calibri"/><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr></w:rPrDefault>' +
  '<w:pPrDefault><w:pPr><w:spacing w:after="160" w:line="259" w:lineRule="auto"/></w:pPr></w:pPrDefault>' +
  "</w:docDefaults>" +
  '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>' +
  '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:spacing w:before="240" w:after="120"/></w:pPr><w:rPr><w:b/><w:sz w:val="56"/><w:szCs w:val="56"/></w:rPr></w:style>' +
  '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:uiPriority w:val="9"/><w:pPr><w:keepNext/><w:spacing w:before="360" w:after="160"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:color w:val="2F5496"/><w:sz w:val="32"/><w:szCs w:val="32"/></w:rPr></w:style>' +
  '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:uiPriority w:val="9"/><w:pPr><w:keepNext/><w:spacing w:before="300" w:after="120"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:color w:val="2F5496"/><w:sz w:val="26"/><w:szCs w:val="26"/></w:rPr></w:style>' +
  '<w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:uiPriority w:val="9"/><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="80"/><w:outlineLvl w:val="2"/></w:pPr><w:rPr><w:b/><w:color w:val="1F3763"/><w:sz w:val="24"/><w:szCs w:val="24"/></w:rPr></w:style>' +
  '<w:style w:type="paragraph" w:styleId="ListBullet"><w:name w:val="List Bullet"/><w:basedOn w:val="Normal"/><w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr></w:style>' +
  '<w:style w:type="paragraph" w:styleId="ListNumber"><w:name w:val="List Number"/><w:basedOn w:val="Normal"/><w:pPr><w:numPr><w:numId w:val="2"/></w:numPr></w:pPr></w:style>' +
  '<w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/><w:tblPr><w:tblBorders>' +
  ["top", "left", "bottom", "right", "insideH", "insideV"]
    .map((side) => `<w:${side} w:val="single" w:sz="4" w:space="0" w:color="A6A6A6"/>`)
    .join("") +
  "</w:tblBorders></w:tblPr></w:style>" +
  "</w:styles>";

const NUMBERING_XML =
  XML_HEAD +
  `<w:numbering xmlns:w="${W_NS}">` +
  '<w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="&#8226;"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr><w:rPr><w:rFonts w:ascii="Symbol" w:hAnsi="Symbol" w:hint="default"/></w:rPr></w:lvl></w:abstractNum>' +
  '<w:abstractNum w:abstractNumId="1"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr></w:lvl></w:abstractNum>' +
  '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>' +
  '<w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>' +
  "</w:numbering>";

/**
 * Build a .docx archive from the neutral document model.
 *
 * @param model Blocks + optional page margins.
 * @param meta  Optional title/author written to docProps/core.xml.
 * @returns The compressed package bytes.
 */
export async function buildDocx(model: DocModel, meta: DocMeta = {}): Promise<Uint8Array> {
  const margins = model.margins ?? DEFAULT_MARGINS;
  const marginTw = {
    top: Math.round(margins.topPx * PX_TO_TWIPS),
    right: Math.round(margins.rightPx * PX_TO_TWIPS),
    bottom: Math.round(margins.bottomPx * PX_TO_TWIPS),
    left: Math.round(margins.leftPx * PX_TO_TWIPS),
  };
  const contentWidth = Math.max(2400, PAGE_W - marginTw.left - marginTw.right);

  const links = new Map<string, string>();
  const bodyParts: string[] = [];
  for (const block of model.blocks) {
    if (block.kind === "tbl") {
      bodyParts.push(tableXml(block, links, contentWidth));
    } else {
      bodyParts.push(paragraphXml(block, links));
    }
  }
  if (bodyParts.length === 0) bodyParts.push("<w:p/>");
  // Word wants a paragraph after a trailing table so the caret can leave it.
  if (model.blocks.length && model.blocks[model.blocks.length - 1].kind === "tbl") bodyParts.push("<w:p/>");

  const documentXml =
    XML_HEAD +
    `<w:document xmlns:w="${W_NS}" xmlns:r="${R_NS}"><w:body>` +
    bodyParts.join("") +
    `<w:sectPr><w:pgSz w:w="${PAGE_W}" w:h="${PAGE_H}"/>` +
    `<w:pgMar w:top="${marginTw.top}" w:right="${marginTw.right}" w:bottom="${marginTw.bottom}" w:left="${marginTw.left}" w:header="708" w:footer="708" w:gutter="0"/>` +
    '<w:cols w:space="708"/><w:docGrid w:linePitch="360"/></w:sectPr>' +
    "</w:body></w:document>";

  const rels: string[] = [
    `<Relationship Id="rId1" Type="${REL_TYPE}/styles" Target="styles.xml"/>`,
    `<Relationship Id="rId2" Type="${REL_TYPE}/numbering" Target="numbering.xml"/>`,
  ];
  for (const [href, id] of links) {
    links.set(href, id);
    rels.push(`<Relationship Id="${id}" Type="${REL_TYPE}/hyperlink" Target="${esc(href)}" TargetMode="External"/>`);
  }
  const documentRelsXml =
    XML_HEAD + `<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${rels.join("")}</Relationships>`;

  const contentTypes =
    XML_HEAD +
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' +
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' +
    '<Default Extension="xml" ContentType="application/xml"/>' +
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>' +
    '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>' +
    '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>' +
    '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>' +
    "</Types>";

  const rootRels =
    XML_HEAD +
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
    `<Relationship Id="rId1" Type="${REL_TYPE}/officeDocument" Target="word/document.xml"/>` +
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>' +
    "</Relationships>";

  const now = new Date().toISOString().replace(/\.\d+Z$/, "Z");
  const coreXml =
    XML_HEAD +
    '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">' +
    `<dc:title>${esc(meta.title ?? "")}</dc:title>` +
    `<dc:creator>${esc(meta.author ?? "Encre Agent")}</dc:creator>` +
    `<cp:lastModifiedBy>${esc(meta.author ?? "Encre Agent")}</cp:lastModifiedBy>` +
    `<dcterms:created xsi:type="dcterms:W3CDTF">${now}</dcterms:created>` +
    `<dcterms:modified xsi:type="dcterms:W3CDTF">${now}</dcterms:modified>` +
    "</cp:coreProperties>";

  const zip = new JSZip();
  zip.file("[Content_Types].xml", contentTypes);
  zip.file("_rels/.rels", rootRels);
  zip.file("docProps/core.xml", coreXml);
  zip.file("word/document.xml", documentXml);
  zip.file("word/styles.xml", STYLES_XML);
  zip.file("word/numbering.xml", NUMBERING_XML);
  zip.file("word/_rels/document.xml.rels", documentRelsXml);
  return zip.generateAsync({ type: "uint8array", compression: "DEFLATE" });
}