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
 * Word app for the Office viewer: a real WYSIWYG .docx editor.
 *
 * Reading goes through mammoth's semantic HTML; the rendered page itself is
 * the editing surface (`contenteditable`), so every ribbon command acts on
 * the live document exactly like the desktop app:
 *
 *   Home    — font family / size, bold, italic, underline, strike, subscript,
 *             superscript, font colour, highlight, clear formatting, bullets,
 *             numbering, indent, alignment, line spacing, styles (Normal /
 *             Heading 1-3) and find;
 *   Insert  — table (size picker), hyperlink, horizontal line;
 *   Layout  — page margins (Normal / Narrow / Wide);
 *   View    — outline rail, reading/editing toggle, zoom.
 *
 * Saving serialises the edited DOM back into a valid .docx package
 * (`docx_writer.ts`) and writes it over the opened file through the preload
 * bridge, so edits survive reopening in Word — no throwaway preview state.
 */

import { t } from "../../features/i18n.js";
import { smoothScrollBehavior } from "../../core/motion.js";
import {
  bytesToBase64,
  closeActivePopover,
  createTextFinder,
  Dialog,
  el,
  fitPctFor,
  clampZoom,
  openPopover,
  shellBridge,
  type OfficeAppEnv,
  type OfficeAppHandle,
  type RibbonBig,
  type RibbonColumn,
  type RibbonController,
  type RibbonPageSpec,
  type RibbonSmall,
} from "./chrome.js";
import { buildDocx, type DocBlock, type DocMargins, type DocParagraph, type DocRun, type DocStyle, type DocTableCell } from "./docx_writer.js";

const MAMMOTH_STYLE_MAP = [
  "p[style-name='Title'] => h1.doc-title:fresh",
  "p[style-name='List Bullet'] => ul > li:fresh",
  "p[style-name='List Number'] => ol > li:fresh",
];

const FONT_FAMILIES = [
  { value: "Aptos, Calibri, sans-serif", label: "Aptos" },
  { value: "Calibri, sans-serif", label: "Calibri" },
  { value: "Times New Roman, serif", label: "Times New Roman" },
  { value: "Arial, sans-serif", label: "Arial" },
  { value: "Georgia, serif", label: "Georgia" },
  { value: "'Microsoft YaHei', sans-serif", label: "微软雅黑" },
  { value: "SimSun, serif", label: "宋体" },
  { value: "SimHei, sans-serif", label: "黑体" },
  { value: "KaiTi, serif", label: "楷体" },
];

const FONT_SIZES_PT = [8, 9, 10, 10.5, 11, 12, 14, 16, 18, 20, 22, 24, 28, 32, 36, 48, 72];

const TEXT_COLORS = [
  "", "000000", "404040", "595959", "7F7F7F", "A6A6A6", "BFBFBF", "D9D9D9", "F2F2F2", "FFFFFF",
  "C00000", "FF0000", "FFC000", "FFFF00", "92D050", "00B050", "00B0F0", "0070C0", "002060", "7030A0",
];

const HIGHLIGHT_COLORS = [
  "", "FFFF00", "00FF00", "00FFFF", "FF00FF", "0000FF", "FF0000", "000080", "008080", "C0C0C0", "808080", "000000",
];

const MARGIN_PRESETS: Record<string, DocMargins> = {
  normal: { topPx: 96, rightPx: 96, bottomPx: 96, leftPx: 96 },
  narrow: { topPx: 48, rightPx: 48, bottomPx: 48, leftPx: 48 },
  wide: { topPx: 144, rightPx: 144, bottomPx: 144, leftPx: 144 },
};

const LINE_SPACINGS = [
  { value: "1", label: "1.0" },
  { value: "1.15", label: "1.15" },
  { value: "1.5", label: "1.5" },
  { value: "2", label: "2.0" },
];

/* ── DOM → document model (save path) ─────────────────────────────── */

interface RunFormat {
  bold?: boolean;
  italic?: boolean;
  underline?: boolean;
  strike?: boolean;
  sub?: boolean;
  sup?: boolean;
  color?: string;
  highlight?: string;
  sizePx?: number;
  font?: string;
  href?: string;
}

function rgbToHex(value: string): string | undefined {
  const m = /^rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)/.exec(value.trim());
  if (!m) return undefined;
  if (/rgba\([^)]*,\s*0\s*\)/.test(value)) return undefined;
  return [m[1], m[2], m[3]].map((n) => Math.max(0, Math.min(255, parseInt(n, 10))).toString(16).padStart(2, "0")).join("").toUpperCase();
}

function firstFamily(value: string): string | undefined {
  const first = value.split(",")[0]?.trim().replace(/^['"]|['"]$/g, "");
  return first || undefined;
}

function isTransparent(value: string): boolean {
  const v = value.replace(/\s+/g, "").toLowerCase();
  return !v || v === "transparent" || v === "rgba(0,0,0,0)" || /rgba\([^)]*,0\)/.test(v);
}

function styleFormatFromElement(node: HTMLElement, format: RunFormat): RunFormat {
  const tag = node.tagName.toLowerCase();
  const next: RunFormat = { ...format };
  if (tag === "b" || tag === "strong") next.bold = true;
  else if (tag === "i" || tag === "em") next.italic = true;
  else if (tag === "u" || tag === "ins") next.underline = true;
  else if (tag === "s" || tag === "strike" || tag === "del") next.strike = true;
  else if (tag === "sub") next.sub = true;
  else if (tag === "sup") next.sup = true;
  else if (tag === "a") {
    next.href = node.getAttribute("href") || undefined;
    next.underline = true;
  } else if (tag === "font") {
    const face = node.getAttribute("face");
    if (face) next.font = firstFamily(face) ?? face;
    const color = node.getAttribute("color");
    if (color) next.color = rgbToHex(color) ?? color.replace(/^#/, "").toUpperCase();
  }
  const style = node.style;
  const color = style.color ? rgbToHex(style.color) : undefined;
  if (color) next.color = color;
  const bg = style.backgroundColor ? rgbToHex(style.backgroundColor) : undefined;
  if (bg) next.highlight = bg;
  if (style.fontSize) {
    const px = parseFloat(style.fontSize);
    if (Number.isFinite(px) && px > 0) next.sizePx = Math.round(px * 100) / 100;
  }
  if (style.fontWeight && (style.fontWeight === "bold" || parseInt(style.fontWeight, 10) >= 600)) next.bold = true;
  if (style.fontStyle === "italic") next.italic = true;
  if (style.fontFamily) next.font = firstFamily(style.fontFamily) ?? next.font;
  if (style.textDecorationLine?.includes("underline") || style.textDecoration?.includes("underline")) next.underline = true;
  if (style.textDecorationLine?.includes("line-through") || style.textDecoration?.includes("line-through")) next.strike = true;
  return next;
}

function sameFormat(a: RunFormat, b: RunFormat): boolean {
  return (
    a.bold === b.bold &&
    a.italic === b.italic &&
    a.underline === b.underline &&
    a.strike === b.strike &&
    a.sub === b.sub &&
    a.sup === b.sup &&
    a.color === b.color &&
    a.highlight === b.highlight &&
    a.sizePx === b.sizePx &&
    a.font === b.font &&
    a.href === b.href
  );
}

function formatToRun(format: RunFormat, text: string): DocRun {
  return {
    text,
    bold: format.bold,
    italic: format.italic,
    underline: format.underline,
    strike: format.strike,
    sub: format.sub,
    sup: format.sup,
    color: format.color,
    highlight: format.highlight,
    sizePx: format.sizePx,
    font: format.font,
    href: format.href,
  };
}

function pushRun(out: DocRun[], format: RunFormat, text: string): void {
  if (!text) return;
  const last = out[out.length - 1];
  if (last && sameFormat(last, format)) {
    last.text += text;
    return;
  }
  out.push(formatToRun(format, text));
}

function collectRuns(node: Node, format: RunFormat, out: DocRun[]): void {
  if (node.nodeType === Node.TEXT_NODE) {
    pushRun(out, format, (node.nodeValue ?? "").replace(/\u00a0/g, " "));
    return;
  }
  if (!(node instanceof HTMLElement)) return;
  const tag = node.tagName.toLowerCase();
  if (tag === "br") {
    pushRun(out, format, "\n");
    return;
  }
  if (tag === "img") return;
  const next = styleFormatFromElement(node, format);
  for (const child of Array.from(node.childNodes)) collectRuns(child, next, out);
}

/** Trim runs that only carry layout whitespace at paragraph edges. */
function trimRuns(runs: DocRun[]): DocRun[] {
  if (!runs.length) return runs;
  runs[0].text = runs[0].text.replace(/^[ \t\r\n]+/, "");
  const last = runs[runs.length - 1];
  last.text = last.text.replace(/[ \t\r\n]+$/, "");
  return runs.filter((r) => r.text.length > 0);
}

function paragraphFromBlock(block: HTMLElement, style: DocStyle): DocParagraph {
  const runs: DocRun[] = [];
  for (const child of Array.from(block.childNodes)) collectRuns(child, {}, runs);
  const p: DocParagraph = { kind: "p", style, runs: trimRuns(runs) };
  const align = (block.style.textAlign || "").toLowerCase();
  if (align === "center" || align === "right" || align === "justify") {
    p.align = align === "justify" ? "both" : (align as "center" | "right");
  } else if (align === "end") {
    p.align = "right";
  }
  const lh = parseFloat(block.style.lineHeight);
  if (Number.isFinite(lh) && lh > 0) p.lineHeight = lh;
  const ml = parseFloat(block.style.marginLeft || block.style.paddingLeft || "");
  if (Number.isFinite(ml) && ml > 0) p.indentPx = ml;
  return p;
}

function tableFromDom(table: HTMLTableElement): DocBlock {
  const rows: DocTableCell[][] = [];
  for (const tr of Array.from(table.querySelectorAll(":scope > tr, :scope > thead > tr, :scope > tbody > tr, :scope > tfoot > tr"))) {
    const cells: DocTableCell[] = [];
    for (const cell of Array.from(tr.children)) {
      const tag = cell.tagName.toLowerCase();
      if (tag !== "td" && tag !== "th") continue;
      const paras: DocRun[][] = [];
      const blockChildren = Array.from(cell.children).filter((c) => /^(p|div|h[1-6]|li)$/i.test(c.tagName));
      if (blockChildren.length) {
        for (const b of blockChildren) {
          const runs: DocRun[] = [];
          for (const child of Array.from(b.childNodes)) collectRuns(child, {}, runs);
          paras.push(trimRuns(runs));
        }
      } else {
        const runs: DocRun[] = [];
        for (const child of Array.from(cell.childNodes)) collectRuns(child, {}, runs);
        paras.push(trimRuns(runs));
      }
      cells.push({ paragraphs: paras });
    }
    rows.push(cells);
  }
  return { kind: "tbl", rows };
}

/** Convert the edited page back into the neutral document model. */
export function extractDocModel(page: HTMLElement): { blocks: DocBlock[]; margins: DocMargins } {
  const blocks: DocBlock[] = [];
  const walk = (parent: HTMLElement) => {
    for (const node of Array.from(parent.childNodes)) {
      if (node.nodeType === Node.TEXT_NODE) {
        const text = (node.nodeValue ?? "").replace(/\u00a0/g, " ");
        if (text.trim()) blocks.push({ kind: "p", style: "Normal", runs: [{ text: text.trim() }] });
        continue;
      }
      if (!(node instanceof HTMLElement)) continue;
      const tag = node.tagName.toLowerCase();
      if (tag === "h1" || tag === "h2" || tag === "h3") {
        const style: DocStyle =
          tag === "h1" ? (node.classList.contains("doc-title") ? "Title" : "Heading1") : tag === "h2" ? "Heading2" : "Heading3";
        blocks.push(paragraphFromBlock(node, style));
      } else if (tag === "ul" || tag === "ol") {
        const style: DocStyle = tag === "ul" ? "ListBullet" : "ListNumber";
        for (const li of Array.from(node.children)) {
          if (li.tagName.toLowerCase() !== "li") continue;
          blocks.push(paragraphFromBlock(li as HTMLElement, style));
          const nested = li.querySelector(":scope > ul, :scope > ol");
          if (nested) {
            for (const sub of Array.from(nested.children)) {
              if (sub.tagName.toLowerCase() === "li") blocks.push(paragraphFromBlock(sub as HTMLElement, style));
            }
          }
        }
      } else if (tag === "table") {
        blocks.push(tableFromDom(node as HTMLTableElement));
      } else if (tag === "hr") {
        continue;
      } else if (tag === "div" || tag === "section" || tag === "article") {
        const hasBlocks = Array.from(node.children).some((c) =>
          /^(p|div|h[1-6]|ul|ol|table|blockquote|section|article)$/i.test(c.tagName),
        );
        if (hasBlocks) walk(node);
        else blocks.push(paragraphFromBlock(node, "Normal"));
      } else {
        blocks.push(paragraphFromBlock(node, "Normal"));
      }
    }
  };
  walk(page);
  const marginKey = (["normal", "narrow", "wide"] as const).find((k) => page.classList.contains(`margins-${k}`)) || "normal";
  return { blocks, margins: MARGIN_PRESETS[marginKey] };
}

/* ── Word mount ───────────────────────────────────────────────────── */

export async function mountWord(env: OfficeAppEnv): Promise<OfficeAppHandle> {
  const mammoth = (await import("mammoth")).default;
  const result = await mammoth.convertToHtml({ arrayBuffer: env.buffer }, { styleMap: MAMMOTH_STYLE_MAP });

  const legacy = env.ext === "doc";
  let editable = !legacy && !!env.filePath && !!shellBridge()?.writeFileBase64;

  const doc = el("div", "si-office-page docx margins-normal");
  doc.innerHTML = result.value;
  env.content.appendChild(doc);

  if (!editable) {
    const note = el("div", "si-office-readonly-note", t(legacy ? "sessionInner.office.legacyDoc" : "sessionInner.office.readOnlyNote"));
    env.content.insertBefore(note, doc);
  }

  const page = doc;
  const cleanups: Array<() => void> = [];
  const onDestroy = (fn: () => void) => cleanups.push(fn);

  /* ── Editing state ─────────────────────────────────────────────── */
  const setEditing = (on: boolean) => {
    const can = on && !legacy && !!env.filePath && !!shellBridge()?.writeFileBase64;
    page.contentEditable = can ? "true" : "false";
    if (can) page.setAttribute("spellcheck", "false");
    else page.removeAttribute("spellcheck");
    env.quick.setEditable(can);
    env.root.classList.toggle("read-mode", !can);
    ribbon?.refresh();
    env.quick.refresh();
  };

  let dirty = false;
  const markDirty = () => {
    if (!page.isContentEditable) return;
    if (!dirty) {
      dirty = true;
      env.setDirty(true);
    }
    scheduleStats();
    env.quick.refresh();
  };

  /* ── Selection helpers ─────────────────────────────────────────── */
  const activeRange = (): Range | null => {
    const sel = window.getSelection();
    if (!sel || sel.rangeCount === 0) return null;
    const range = sel.getRangeAt(0);
    if (!page.contains(range.commonAncestorContainer)) return null;
    return range;
  };
  const selectionInPage = (): boolean => !!activeRange();

  const wordRange = (range: Range): Range => {
    if (!range.collapsed) return range;
    const node = range.startContainer;
    if (node.nodeType !== Node.TEXT_NODE) return range;
    const text = node.nodeValue ?? "";
    let s = range.startOffset;
    let e = range.startOffset;
    while (s > 0 && /\S/.test(text[s - 1])) s--;
    while (e < text.length && /\S/.test(text[e])) e++;
    if (s === e) return range;
    const next = document.createRange();
    next.setStart(node, s);
    next.setEnd(node, e);
    return next;
  };

  const blockAt = (node: Node | null): HTMLElement | null => {
    let cur: HTMLElement | null = node instanceof HTMLElement ? node : node?.parentElement ?? null;
    while (cur && cur !== page) {
      if (/^(p|h1|h2|h3|h4|li|div|blockquote|td|th)$/i.test(cur.tagName)) return cur;
      cur = cur.parentElement;
    }
    return null;
  };

  const applyInlineStyle = (prop: "color" | "backgroundColor" | "fontFamily" | "fontSize", value: string): boolean => {
    if (!page.isContentEditable) return false;
    const range0 = activeRange();
    if (!range0) return false;
    const range = wordRange(range0);
    if (range.collapsed) {
      env.toast(t("sessionInner.office.selectTextFirst"), "info");
      return false;
    }
    page.focus();
    const span = document.createElement("span");
    (span.style as unknown as Record<string, string>)[prop] = value;
    const frag = range.extractContents();
    span.appendChild(frag);
    range.insertNode(span);
    const next = document.createRange();
    next.selectNodeContents(span);
    const sel = window.getSelection();
    sel?.removeAllRanges();
    sel?.addRange(next);
    markDirty();
    syncUI();
    return true;
  };

  const exec = (cmd: string, value?: string) => {
    if (!page.isContentEditable) return;
    page.focus();
    document.execCommand("styleWithCSS", false, "true");
    document.execCommand(cmd, false, value);
    markDirty();
    syncUI();
  };

  /* ── Clipboard + font size stepping ───────────────────────────── */
  const copySelection = () => {
    if (!page.isContentEditable) return;
    page.focus();
    document.execCommand("copy");
  };
  const cutSelection = () => {
    if (!page.isContentEditable) return;
    page.focus();
    document.execCommand("cut");
    markDirty();
    syncUI();
  };
  const pasteClipboard = async () => {
    if (!page.isContentEditable) return;
    page.focus();
    let ok = false;
    try {
      ok = document.execCommand("paste");
    } catch {
      ok = false;
    }
    if (!ok) {
      try {
        const text = await navigator.clipboard.readText();
        if (text) {
          page.focus();
          ok = document.execCommand("insertText", false, text);
        }
      } catch {
        ok = false;
      }
    }
    if (!ok) {
      env.toast(t("sessionInner.office.pasteFailed"), "error");
      return;
    }
    markDirty();
    syncUI();
  };
  const stepFontSize = (dir: 1 | -1) => {
    if (!page.isContentEditable) return;
    const cur = parseFloat(currentFontSize()) || 11;
    const next = dir > 0 ? FONT_SIZES_PT.find((pt) => pt > cur + 0.01) : [...FONT_SIZES_PT].reverse().find((pt) => pt < cur - 0.01);
    if (next === undefined) return;
    applyInlineStyle("fontSize", `${Math.round((next * 4) / 3 * 100) / 100}px`);
  };

  /* ── Stats / outline ───────────────────────────────────────────── */
  const countStats = () => {
    const text = page.textContent ?? "";
    const cjk = (text.match(/[\u2E80-\u9FFF\u3040-\u30FF\uAC00-\uD7AF\uF900-\uFAFF]/g) ?? []).length;
    const latin = (text.match(/[A-Za-z0-9]+/g) ?? []).length;
    const paras = Array.from(page.querySelectorAll("p, li, h1, h2, h3, h4, h5, h6, blockquote, td, th")).filter(
      (n) => (n.textContent ?? "").trim().length > 0,
    ).length;
    env.status.setStats(
      `${(cjk + latin).toLocaleString()} ${t("sessionInner.office.words")} · ${paras.toLocaleString()} ${t("sessionInner.office.paragraphs")}`,
    );
  };

  const rebuildOutline = () => {
    env.side.querySelectorAll(".si-office-outline-item").forEach((n) => n.remove());
    const headings = Array.from(page.querySelectorAll("h1, h2, h3")) as HTMLElement[];
    if (!headings.length) {
      env.root.classList.remove("outline-open");
      ribbon?.refresh();
      return;
    }
    headings.forEach((h, i) => {
      h.dataset.officeHeading = String(i);
      const item = el("button", `si-office-outline-item lvl-${h.tagName.toLowerCase()}`, (h.textContent ?? "").trim() || `#${i + 1}`);
      item.type = "button";
      item.title = (h.textContent ?? "").trim();
      item.addEventListener("click", () => h.scrollIntoView({ block: "start", behavior: smoothScrollBehavior() }));
      env.side.appendChild(item);
    });
    ribbon?.refresh();
    if (env.root.classList.contains("outline-open")) syncOutlineSpy();
  };

  let spyRaf = 0;
  const syncOutlineSpy = () => {
    if (spyRaf) return;
    spyRaf = requestAnimationFrame(() => {
      spyRaf = 0;
      if (!env.root.classList.contains("outline-open")) return;
      const items = Array.from(env.side.querySelectorAll(".si-office-outline-item"));
      const headings = Array.from(page.querySelectorAll("h1, h2, h3")) as HTMLElement[];
      const top = env.content.getBoundingClientRect().top + 8;
      let active = -1;
      headings.forEach((h, i) => {
        if (h.getBoundingClientRect().top <= top) active = i;
      });
      items.forEach((item, i) => item.classList.toggle("active", i === active));
    });
  };

  let statsTimer = 0;
  const scheduleStats = () => {
    if (statsTimer) return;
    statsTimer = window.setTimeout(() => {
      statsTimer = 0;
      countStats();
      rebuildOutline();
    }, 250);
  };

  /* ── Toolbar state ─────────────────────────────────────────────── */
  const queryState = (cmd: string): boolean => {
    if (!selectionInPage()) return false;
    try {
      return document.queryCommandState(cmd);
    } catch {
      return false;
    }
  };

  const currentFontFamily = (): string => {
    const range = activeRange();
    if (!range) return "";
    const node = range.startContainer;
    const element = node instanceof HTMLElement ? node : node.parentElement;
    if (!element) return "";
    const family = firstFamily(getComputedStyle(element).fontFamily) ?? "";
    const found = FONT_FAMILIES.find((f) => (firstFamily(f.value) ?? "").toLowerCase() === family.toLowerCase());
    return found ? found.value : "";
  };

  const currentFontSize = (): string => {
    const range = activeRange();
    if (!range) return "";
    const node = range.startContainer;
    const element = node instanceof HTMLElement ? node : node.parentElement;
    if (!element) return "";
    const px = parseFloat(getComputedStyle(element).fontSize);
    if (!Number.isFinite(px)) return "";
    const pt = px * 0.75;
    let best = FONT_SIZES_PT[0];
    for (const s of FONT_SIZES_PT) if (Math.abs(s - pt) < Math.abs(best - pt)) best = s;
    return String(best);
  };

  const currentBlockTag = (): string => {
    const range = activeRange();
    const block = blockAt(range?.startContainer ?? null);
    if (!block) return "";
    const tag = block.tagName.toLowerCase();
    if (tag === "h1") return block.classList.contains("doc-title") ? "title" : "h1";
    if (tag === "h2") return "h2";
    if (tag === "h3") return "h3";
    return "p";
  };

  const currentLineSpacing = (): string => {
    const range = activeRange();
    const block = blockAt(range?.startContainer ?? null);
    const v = block ? parseFloat(block.style.lineHeight) : NaN;
    if (Number.isFinite(v) && v > 0) {
      let best = LINE_SPACINGS[0].value;
      for (const o of LINE_SPACINGS) if (Math.abs(parseFloat(o.value) - v) < Math.abs(parseFloat(best) - v)) best = o.value;
      return best;
    }
    return "1";
  };

  const currentMarginKey = (): string => (["normal", "narrow", "wide"] as const).find((k) => page.classList.contains(`margins-${k}`)) || "normal";

  let ribbon: RibbonController | null = null;
  let syncRaf = 0;
  const syncUI = () => {
    if (syncRaf) return;
    syncRaf = requestAnimationFrame(() => {
      syncRaf = 0;
      ribbon?.refresh();
      env.quick.refresh();
    });
  };

  /* ── Commands ──────────────────────────────────────────────────── */

  const applyLineSpacing = (value: string) => {
    if (!page.isContentEditable) return;
    const range = activeRange();
    if (!range) return;
    const candidates = Array.from(page.querySelectorAll("p, h1, h2, h3, li, blockquote, div")) as HTMLElement[];
    const hit = candidates.filter((b) => {
      try {
        return range.intersectsNode(b);
      } catch {
        return false;
      }
    });
    const targets = hit.filter((b) => !hit.some((other) => other !== b && b.contains(other)));
    const fallback = blockAt(range.startContainer);
    const use = targets.length ? targets : fallback ? [fallback] : [];
    for (const b of use) b.style.lineHeight = value === "1" ? "" : value;
    markDirty();
    syncUI();
  };

  const applyStyle = (value: string) => {
    if (!page.isContentEditable) return;
    page.focus();
    document.execCommand("styleWithCSS", false, "false");
    if (value === "title") {
      document.execCommand("formatBlock", false, "h1");
      const range = activeRange();
      const block = blockAt(range?.startContainer ?? null);
      if (block && block.tagName.toLowerCase() === "h1") block.classList.add("doc-title");
    } else {
      const range = activeRange();
      const block = blockAt(range?.startContainer ?? null);
      if (block) block.classList.remove("doc-title");
      document.execCommand("formatBlock", false, value);
    }
    document.execCommand("styleWithCSS", false, "true");
    markDirty();
    syncUI();
  };

  const insertTable = (rows: number, cols: number) => {
    if (!page.isContentEditable) return;
    let html = "<table><tbody>";
    for (let r = 0; r < rows; r++) {
      html += "<tr>";
      for (let c = 0; c < cols; c++) html += `<td><br></td>`;
      html += "</tr>";
    }
    html += "</tbody></table><p><br></p>";
    page.focus();
    if (!selectionInPage()) {
      const sel = window.getSelection();
      const range = document.createRange();
      range.selectNodeContents(page);
      range.collapse(false);
      sel?.removeAllRanges();
      sel?.addRange(range);
    }
    document.execCommand("insertHTML", false, html);
    markDirty();
    syncUI();
  };

  const openTablePicker = (anchor: HTMLElement) => {
    const MAX_R = 8;
    const MAX_C = 10;
    openPopover(anchor, (close) => {
      const wrap = el("div", "si-office-tablepicker");
      const label = el("div", "si-office-tablepicker-label");
      const grid = el("div", "si-office-tablepicker-grid");
      const cells: HTMLElement[] = [];
      const paint = (r: number, c: number) => {
        cells.forEach((cell, i) => {
          const cr = Math.floor(i / MAX_C);
          const cc = i % MAX_C;
          cell.classList.toggle("on", cr <= r && cc <= c);
        });
        label.textContent = `${Math.max(1, r + 1)} × ${Math.max(1, c + 1)}`;
      };
      for (let r = 0; r < MAX_R; r++) {
        for (let c = 0; c < MAX_C; c++) {
          const cell = el("span", "si-office-tablepicker-cell");
          cell.addEventListener("mouseenter", () => paint(r, c));
          cell.addEventListener("click", () => {
            insertTable(r + 1, c + 1);
            close();
          });
          cells.push(cell);
          grid.appendChild(cell);
        }
      }
      label.textContent = `1 × 1`;
      grid.addEventListener("mouseleave", () => paint(0, 0));
      const cap = el("div", "si-office-tablepicker-cap", t("sessionInner.office.table"));
      wrap.appendChild(label);
      wrap.appendChild(grid);
      wrap.appendChild(cap);
      return wrap;
    }, "si-office-popover-table");
  };

  const insertLink = async () => {
    if (!page.isContentEditable) return;
    const url = await Dialog.promptIn(
      env.root,
      t("sessionInner.office.link"),
      t("sessionInner.office.linkPrompt"),
      "https://",
      { primary: t("dialog.save") },
    );
    if (!url || url === "https://") return;
    page.focus();
    const range = activeRange();
    if (range && !range.collapsed) {
      document.execCommand("styleWithCSS", false, "false");
      document.execCommand("createLink", false, url);
    } else {
      const safe = url.replace(/"/g, "&quot;");
      document.execCommand("insertHTML", false, `<a href="${safe}">${url.replace(/</g, "&lt;")}</a>&nbsp;`);
    }
    document.execCommand("styleWithCSS", false, "true");
    markDirty();
    syncUI();
  };

  const setMargins = (key: string) => {
    page.classList.remove("margins-normal", "margins-narrow", "margins-wide");
    page.classList.add(`margins-${key}`);
    markDirty();
    syncUI();
  };

  /* ── Ribbon pages ──────────────────────────────────────────────── */
  const toggleOutline = () => {
    env.root.classList.toggle("outline-open");
    ribbon?.refresh();
    syncOutlineSpy();
  };

  const toggleEditing = () => {
    setEditing(!page.isContentEditable);
    env.toast(page.isContentEditable ? t("sessionInner.office.editingOn") : t("sessionInner.office.editingOff"), "info");
  };

  const homeFont: RibbonColumn = {
    type: "column",
    items: [
      {
        type: "select",
        title: t("sessionInner.office.font"),
        width: 128,
        options: FONT_FAMILIES,
        value: currentFontFamily,
        onChange: (v) => v && applyInlineStyle("fontFamily", v),
      },
      {
        type: "row",
        items: [
          { type: "small", icon: "bold", title: t("sessionInner.office.bold"), onClick: () => exec("bold"), active: () => queryState("bold") },
          { type: "small", icon: "italic", title: t("sessionInner.office.italic"), onClick: () => exec("italic"), active: () => queryState("italic") },
          { type: "small", icon: "underline", title: t("sessionInner.office.underline"), onClick: () => exec("underline"), active: () => queryState("underline") },
          { type: "small", icon: "strikethrough", title: t("sessionInner.office.strike"), onClick: () => exec("strikeThrough"), active: () => queryState("strikeThrough") },
        ],
      },
    ],
  };
  const homeFont2: RibbonColumn = {
    type: "column",
    items: [
      {
        type: "select",
        title: t("sessionInner.office.fontSize"),
        width: 72,
        options: FONT_SIZES_PT.map((pt) => ({ value: String(pt), label: String(pt) })),
        value: currentFontSize,
        onChange: (v) => v && applyInlineStyle("fontSize", `${Math.round(parseFloat(v) * 4 / 3 * 100) / 100}px`),
      },
      {
        type: "row",
        items: [
          { type: "small", icon: "subscript", title: t("sessionInner.office.subscript"), onClick: () => exec("subscript"), active: () => queryState("subscript") },
          { type: "small", icon: "superscript", title: t("sessionInner.office.superscript"), onClick: () => exec("superscript"), active: () => queryState("superscript") },
          { type: "small", icon: "a-large-small", title: t("sessionInner.office.growFont"), disabled: () => !page.isContentEditable, onClick: () => stepFontSize(1) },
          { type: "small", icon: "case-sensitive", title: t("sessionInner.office.shrinkFont"), disabled: () => !page.isContentEditable, onClick: () => stepFontSize(-1) },
        ],
      },
    ],
  };
  const homeFont3: RibbonColumn = {
    type: "column",
    items: [
      {
        type: "color",
        icon: "baseline",
        label: t("sessionInner.office.fontColor"),
        title: t("sessionInner.office.fontColor"),
        colors: TEXT_COLORS.map((c) => ({ value: c, label: c ? `#${c}` : t("sessionInner.office.automatic") })),
        onPick: (c) => applyInlineStyle("color", c ? `#${c}` : "inherit"),
      },
      {
        type: "color",
        icon: "highlighter",
        label: t("sessionInner.office.highlight"),
        title: t("sessionInner.office.highlight"),
        colors: HIGHLIGHT_COLORS.map((c) => ({ value: c, label: c ? `#${c}` : t("sessionInner.office.noHighlight") })),
        onPick: (c) => applyInlineStyle("backgroundColor", c ? `#${c}` : "transparent"),
      },
    ],
  };
  const homeParagraph: RibbonColumn = {
    type: "column",
    items: [
      {
        type: "row",
        items: [
          { type: "small", icon: "list", title: t("sessionInner.office.bullets"), onClick: () => exec("insertUnorderedList"), active: () => queryState("insertUnorderedList") },
          { type: "small", icon: "list-ordered", title: t("sessionInner.office.numbering"), onClick: () => exec("insertOrderedList"), active: () => queryState("insertOrderedList") },
          { type: "small", icon: "indent-decrease", title: t("sessionInner.office.decreaseIndent"), onClick: () => exec("outdent") },
          { type: "small", icon: "indent-increase", title: t("sessionInner.office.increaseIndent"), onClick: () => exec("indent") },
        ],
      },
      {
        type: "row",
        items: [
          { type: "small", icon: "align-left", title: t("sessionInner.office.alignLeft"), onClick: () => exec("justifyLeft"), active: () => queryState("justifyLeft") },
          { type: "small", icon: "align-center", title: t("sessionInner.office.alignCenter"), onClick: () => exec("justifyCenter"), active: () => queryState("justifyCenter") },
          { type: "small", icon: "align-right", title: t("sessionInner.office.alignRight"), onClick: () => exec("justifyRight"), active: () => queryState("justifyRight") },
          { type: "small", icon: "align-justify", title: t("sessionInner.office.alignJustify"), onClick: () => exec("justifyFull"), active: () => queryState("justifyFull") },
        ],
      },
    ],
  };
  const homeParagraph2: RibbonColumn = {
    type: "column",
    items: [
      {
        type: "menu",
        icon: "arrow-up-down",
        label: t("sessionInner.office.lineSpacing"),
        title: t("sessionInner.office.lineSpacing"),
        value: currentLineSpacing,
        items: LINE_SPACINGS,
        onPick: applyLineSpacing,
      },
    ],
  };
  const homeStyles: RibbonColumn = {
    type: "column",
    items: [
      { type: "small", icon: "pilcrow", label: t("sessionInner.office.styleNormal"), onClick: () => applyStyle("p"), active: () => currentBlockTag() === "p" },
      { type: "small", icon: "heading-1", label: t("sessionInner.office.styleH1"), onClick: () => applyStyle("h1"), active: () => currentBlockTag() === "h1" },
      { type: "small", icon: "heading-2", label: t("sessionInner.office.styleH2"), onClick: () => applyStyle("h2"), active: () => currentBlockTag() === "h2" },
      { type: "small", icon: "heading-3", label: t("sessionInner.office.styleH3"), onClick: () => applyStyle("h3"), active: () => currentBlockTag() === "h3" },
    ],
  };

  const bigClear: RibbonBig = {
    type: "big",
    icon: "eraser",
    label: t("sessionInner.office.clearFormat"),
    onClick: () => exec("removeFormat"),
  };

  const editToggle: RibbonSmall = {
    type: "small",
    key: "edit-toggle",
    icon: "pencil-line",
    label: t("sessionInner.office.editMode"),
    title: t("sessionInner.office.editModeHint"),
    onClick: toggleEditing,
    active: () => page.isContentEditable,
    disabled: () => legacy || !env.filePath,
  };

  const pages: RibbonPageSpec[] = [
    {
      id: "home",
      label: t("sessionInner.office.home"),
      groups: [
        {
          caption: t("sessionInner.office.clipboard"),
          items: [
            {
              type: "big",
              icon: "clipboard-paste",
              label: t("sessionInner.office.paste"),
              disabled: () => !page.isContentEditable,
              onClick: () => void pasteClipboard(),
            },
            {
              type: "column",
              items: [
                {
                  type: "small",
                  icon: "scissors",
                  label: t("sessionInner.office.cut"),
                  disabled: () => !page.isContentEditable,
                  onClick: cutSelection,
                },
                {
                  type: "small",
                  icon: "copy",
                  label: t("sessionInner.office.copy"),
                  disabled: () => !page.isContentEditable,
                  onClick: copySelection,
                },
              ],
            },
          ],
        },
        { caption: t("sessionInner.office.font"), items: [homeFont, homeFont2, homeFont3, bigClear] },
        { caption: t("sessionInner.office.paragraph"), items: [homeParagraph, homeParagraph2] },
        { caption: t("sessionInner.office.styles"), items: [homeStyles] },
        {
          caption: t("sessionInner.office.editing"),
          items: [
            {
              type: "big",
              icon: "search",
              label: t("sessionInner.office.find"),
              onClick: () => toggleFind(),
            },
          ],
        },
      ],
    },
    {
      id: "insert",
      label: t("sessionInner.office.insert"),
      groups: [
        {
          caption: t("sessionInner.office.insert"),
          items: [
            {
              type: "big",
              key: "insert-table",
              icon: "table",
              label: t("sessionInner.office.table"),
              disabled: () => !page.isContentEditable,
              onClick: (ev) => {
                const btn = ev.currentTarget as HTMLElement | null;
                if (btn) openTablePicker(btn);
              },
            },
            {
              type: "big",
              icon: "link",
              label: t("sessionInner.office.link"),
              disabled: () => !page.isContentEditable,
              onClick: () => void insertLink(),
            },
            {
              type: "big",
              icon: "minus",
              label: t("sessionInner.office.horizontalLine"),
              disabled: () => !page.isContentEditable,
              onClick: () => exec("insertHorizontalRule"),
            },
          ],
        },
      ],
    },
    {
      id: "layout",
      label: t("sessionInner.office.layout"),
      groups: [
        {
          caption: t("sessionInner.office.margins"),
          items: [
            {
              type: "column",
              items: [
                {
                  type: "select",
                  title: t("sessionInner.office.margins"),
                  width: 120,
                  value: currentMarginKey,
                  options: [
                    { value: "normal", label: t("sessionInner.office.marginNormal") },
                    { value: "narrow", label: t("sessionInner.office.marginNarrow") },
                    { value: "wide", label: t("sessionInner.office.marginWide") },
                  ],
                  onChange: setMargins,
                },
              ],
            },
          ],
        },
      ],
    },
    {
      id: "view",
      label: t("sessionInner.office.view"),
      groups: [
        {
          caption: t("sessionInner.office.outline"),
          items: [
            {
              type: "column",
              items: [
                {
                  type: "small",
                  key: "outline-toggle",
                  icon: "list-tree",
                  label: t("sessionInner.office.outline"),
                  onClick: toggleOutline,
                  active: () => env.root.classList.contains("outline-open"),
                  disabled: () => !page.querySelector("h1, h2, h3"),
                },
                editToggle,
              ],
            },
          ],
        },
      ],
    },
  ];

  ribbon = env.installRibbon(pages);

  /* ── Zoom ──────────────────────────────────────────────────────── */
  let zoomPct = 100;
  const applyZoom = (pct: number) => {
    zoomPct = clampZoom(pct);
    (page.style as unknown as { zoom: string }).zoom = String(zoomPct / 100);
    env.status.setLabel(zoomPct);
  };
  env.status.bind(
    (dir) => applyZoom(zoomPct + dir * 10),
    () => applyZoom(fitPctFor(page, zoomPct / 100)),
  );

  /* ── Find (CSS Highlight API over the live page) ──────────────── */
  const finder = createTextFinder(page);
  env.bindFind({
    search: (q) => {
      finder.search(q);
      const pos = finder.position();
      env.findbar.setCount(pos.index, pos.total);
      return pos.total;
    },
    step: (dir) => {
      finder.step(dir);
      const pos = finder.position();
      env.findbar.setCount(pos.index, pos.total);
    },
    clear: () => finder.clear(),
  });

  const toggleFind = () => {
    if (env.findbar.isOpen()) {
      env.findbar.close();
    } else {
      env.findbar.open();
    }
  };

  /* ── Events ────────────────────────────────────────────────────── */
  const onInput = () => markDirty();
  page.addEventListener("input", onInput);

  const onSelectionChange = () => {
    if (document.activeElement !== page && !selectionInPage()) return;
    syncUI();
  };
  document.addEventListener("selectionchange", onSelectionChange);
  onDestroy(() => document.removeEventListener("selectionchange", onSelectionChange));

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

  env.content.addEventListener("scroll", syncOutlineSpy, { passive: true });
  onDestroy(() => env.content.removeEventListener("scroll", syncOutlineSpy));

  /* ── Save ──────────────────────────────────────────────────────── */
  const save = async (): Promise<boolean> => {
    if (!page.isContentEditable) return false;
    const bridge = shellBridge();
    if (!env.filePath || !bridge?.writeFileBase64) {
      env.toast(t("sessionInner.office.saveFailed"), "error");
      return false;
    }
    try {
      const model = extractDocModel(page);
      const metaTitle = env.fileName.replace(/\.[^.]+$/, "");
      const bytes = await buildDocx(model, { title: metaTitle });
      const ok = await bridge.writeFileBase64(env.filePath, bytesToBase64(bytes));
      if (!ok) {
        env.toast(t("sessionInner.office.saveFailed"), "error");
        return false;
      }
      env.bytes = bytes;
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

  const reveal = () => {
    if (env.filePath) void shellBridge()?.revealPath?.(env.filePath);
  };

  env.quick.bind({
    undo: () => exec("undo"),
    redo: () => exec("redo"),
    save: () => {
      void save();
    },
    reveal,
  });
  env.quick.setEditable(editable);
  /* Word keeps its own per-document undo stack through execCommand, so the
     title-bar buttons stay live while editing and are never "empty". */
  env.setHistory(
    () => page.isContentEditable,
    () => page.isContentEditable,
  );

  if (editable) {
    page.contentEditable = "true";
    page.setAttribute("spellcheck", "false");
  }

  /* Initial paint */
  countStats();
  rebuildOutline();
  env.quick.setDirty(false);
  ribbon.refresh();

  return {
    destroy: () => {
      if (statsTimer) window.clearTimeout(statsTimer);
      if (syncRaf) cancelAnimationFrame(syncRaf);
      if (spyRaf) cancelAnimationFrame(spyRaf);
      closeActivePopover();
      cleanups.forEach((fn) => fn());
    },
  };
}