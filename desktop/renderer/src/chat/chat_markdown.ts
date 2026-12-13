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

import MarkdownIt from "markdown-it";
// Only the "common" language set is bundled eagerly: the full build ships ~190
// language definitions (~1.1 MB) into the entry chunk, i.e. a third of the
// whole boot bundle parsed before the first frame, for grammars a chat code
// block almost never uses.  lib/common covers the 36 languages that actually
// show up (js/ts/python/rust/go/java/c/cpp/bash/sql/json/yaml/xml/markdown/…)
// and is API-compatible with the full instance (getLanguage/highlight).
import hljs from "highlight.js/lib/common";
// KaTeX typesets the `$…$` / `$$…$$` formulas models emit in chat answers.
import katex from "katex";
import { escapeHtml } from "../core/text.js";
// Re-exported so every chat-surface importer keeps one escapeHtml entry point.
export { escapeHtml };
import { t } from "../features/i18n.js";
import { getState, openRoutedLink, showToast } from "../core/state.js";
import { flashCopyButton } from "./chat_tool_display.js";
import { smoothScrollBehavior } from "../core/motion.js";

const md = new MarkdownIt({
  html: true,
  linkify: true,
  typographer: true,
  breaks: true,
});

// linkify-it treats scheme-less tokens like `refines.md` or `view-memory.md` as
// web domains because `.md` (and a few other source/doc extensions) are also
// real country-code TLDs, and non-ASCII names get punycode-encoded into
// `http://xn--.../`. Those are almost always file references the model cites
// in its answer, not URLs, so reject them from auto-linking. Real websites
// users paste normally carry an explicit scheme and stay untouched.
const FILE_LIKE_TLDS = new Set(["md", "sh", "rs", "so", "st", "json", "yaml", "yml", "txt", "log"]);
md.linkify.set({
  validate: (link: { raw?: string; text?: string }) => {
    const text = (link.text || link.raw || "").trim();
    // Non-ASCII hostnames (e.g. CJK file names) punycode into xn-- domains.
    if (/[^\x00-\x7F]/.test(text)) return false;
    const m = /^(?:[a-z0-9-]+\.)+([a-z0-9-]+)$/i.exec(text.replace(/^www\./i, ""));
    if (!m) return true;
    return !FILE_LIKE_TLDS.has(m[1].toLowerCase());
  },
});

/**
 * The info string after a fence is written by the model, not by us: it can be
 * ```Python, ```py title="x", ```{.js}, or localised (```command). Resolve it to a
 * highlight.js grammar id when one exists, otherwise keep the raw token for
 * display -- label comes from the info string, never from a generic fallback.
 */
const LANG_ALIASES: Record<string, string> = {
  js: "javascript", node: "javascript", mjs: "javascript", cjs: "javascript", jsx: "javascript",
  ts: "typescript", tsx: "typescript",
  py: "python", python3: "python", gyp: "python",
  sh: "bash", zsh: "bash", fish: "bash", console: "bash", terminal: "bash", cmd: "bash", ps1: "powershell",
  yml: "yaml", md: "markdown", mkd: "markdown",
  htm: "xml", html: "xml", svg: "xml", xhtml: "xml", vue: "xml",
  rs: "rust", golang: "go", kt: "kotlin", kts: "kotlin",
  rb: "ruby", "c++": "cpp", cc: "cpp", hpp: "cpp", hxx: "cpp",
  cs: "csharp", "c#": "csharp", objc: "objectivec", "objective-c": "objectivec",
  yamlscript: "yaml", dockerfile: "bash", make: "makefile", mk: "makefile",
  toml: "ini", conf: "ini", env: "ini", properties: "ini",
  text: "plaintext", txt: "plaintext", plain: "plaintext", none: "plaintext",
  jsonc: "json", json5: "json", jsonl: "json",
  sql: "sql", mysql: "sql", postgres: "sql", postgresql: "sql", psql: "sql",
};

function resolveFenceLang(info: string): { label: string; grammar: string } {
  // ```{.js} / ```js title="a.js" / ```JS  ->  first bare word
  const first = info
    .replace(/^\{\s*\.?/, "")
    .replace(/\}\s*$/, "")
    .trim()
    .split(/[\s,:]/)[0]
    .replace(/^language-/, "");
  if (!first) return { label: "", grammar: "" };
  const lower = first.toLowerCase();
  const grammar = LANG_ALIASES[lower] ?? lower;
  if (hljs.getLanguage(grammar)) return { label: first, grammar };
  // Unknown grammar (e.g. a localised name): still label the block with it,
  // just render it unhighlighted instead of pretending it is "code".
  return { label: first, grammar: "" };
}

md.renderer.rules.fence = (tokens: any[], idx: number) => {
  const token = tokens[idx];
  const content: string = token.content;
  const { label, grammar } = resolveFenceLang(token.info ? String(token.info) : "");
  let highlighted = "";

  if (grammar) {
    try {
      highlighted = hljs.highlight(content, { language: grammar }).value;
    } catch {
      highlighted = escapeHtml(content);
    }
  } else {
    highlighted = escapeHtml(content);
  }

  const attr = grammar ? ` class="hljs language-${grammar}"` : ' class="hljs"';
  const langLabel = label ? escapeHtml(label) : t("general.code");
  const codeAttr = `data-code="${escapeHtml(content)}"`;

  // Same copy affordance as the message action bar: a lucide icon button with
  // the shared `.copy-flash` checkmark feedback (see chat_actions.ts).
  return `<div class="code-block-wrapper">
    <div class="code-block-header">
      <span class="code-lang">${langLabel}</span>
      <button class="btn-icon btn-icon--msg code-copy" type="button" data-tooltip="${escapeHtml(t("chat.copy"))}" ${codeAttr}><i data-lucide="copy" class="lucide lucide-sm"></i></button>
    </div>
    <pre><code${attr}>${highlighted}</code></pre>
  </div>\n`;
};

md.renderer.rules.code_inline = (tokens: any[], idx: number) => {
  const content = tokens[idx].content;
  return `<code class="inline-code">${escapeHtml(content)}</code>`;
};

// ── Math (LaTeX) ───────────────────────────────────────────────────
// Models write formulas as `$…$` / `$$…$$` (sometimes the LaTeX `\(…\)` /
// `\[…\]` pair). markdown-it has no math rule of its own, so both forms are
// parsed here and typeset with KaTeX. Rendered HTML is memoised per
// (mode, tex): the streaming re-parse re-runs this renderer every ~90 ms, and
// without the cache a message holding ten formulas would re-typeset all of
// them on every tick.
const mathCache = new Map<string, string>();
const MATH_CACHE_MAX = 500;

function renderMathHtml(tex: string, displayMode: boolean): string {
  const key = (displayMode ? "D:" : "I:") + tex;
  const cached = mathCache.get(key);
  if (cached !== undefined) return cached;
  let html: string;
  try {
    html = katex.renderToString(tex, {
      displayMode,
      throwOnError: false,
      errorColor: "#e5484d",
      strict: "ignore",
      trust: false,
      output: "htmlAndMathml",
    });
  } catch (err) {
    // A malformed formula must never take the whole message down with it.
    console.warn("[markdown] katex failed:", err);
    html = `<span class="math-error">${escapeHtml(tex)}</span>`;
  }
  if (mathCache.size >= MATH_CACHE_MAX) mathCache.clear();
  mathCache.set(key, html);
  return html;
}

/**
 * Block math: `$$ … $$` or `\[ … \]`, delimiters on one line or spanning
 * several. Registered before `fence` so the opener is claimed first.
 */
md.block.ruler.before("fence", "math_block", (state: any, startLine: number, endLine: number, silent: boolean): boolean => {
  const src: string = state.src;
  const pos = state.bMarks[startLine] + state.tShift[startLine];
  const lineEnd = state.eMarks[startLine];
  let open = "";
  let close = "";
  if (src.startsWith("$$", pos)) {
    open = "$$";
    close = "$$";
  } else if (src.startsWith("\\[", pos)) {
    open = "\\[";
    close = "\\]";
  } else {
    return false;
  }
  const firstLine = src.slice(pos + open.length, lineEnd);
  let tex = "";
  let lastLine = startLine;
  const onOpenLine = firstLine.indexOf(close);
  if (onOpenLine !== -1) {
    tex = firstLine.slice(0, onOpenLine);
  } else {
    const parts = [firstLine];
    let found = false;
    for (let line = startLine + 1; line < endLine; line++) {
      const text = src.slice(state.bMarks[line] + state.tShift[line], state.eMarks[line]);
      const at = text.indexOf(close);
      lastLine = line;
      if (at !== -1) {
        parts.push(text.slice(0, at));
        tex = parts.join("\n");
        found = true;
        break;
      }
      parts.push(text);
    }
    if (!found) return false;
  }
  tex = tex.trim();
  if (!tex) return false;
  if (silent) return true;
  const token = state.push("math_block", "math", 0);
  token.block = true;
  token.content = tex;
  token.markup = open;
  token.map = [startLine, lastLine + 1];
  state.line = lastLine + 1;
  return true;
}, { alt: ["paragraph", "reference", "blockquote", "list"] });

/**
 * Inline math: `$ … $` or `\( … \)`. The `$` form keeps the usual currency
 * guards (no space just inside the delimiters, no digit right after the
 * closing `$`), so "$5 and $10" stays prose instead of becoming a formula.
 */
md.inline.ruler.before("escape", "math_inline", (state: any, silent: boolean): boolean => {
  const src: string = state.src;
  const pos = state.pos;
  let close = "";
  let openLen = 0;
  let display = false;
  if (src.charCodeAt(pos) === 0x24 && src.charCodeAt(pos + 1) === 0x24) {
    // `$$…$$` written mid-sentence: still typeset as display math, but inside
    // the paragraph's own flow (a block token cannot be split out of one).
    close = "$$";
    openLen = 2;
    display = true;
  } else if (src.charCodeAt(pos) === 0x24) {
    close = "$";
    openLen = 1;
  } else if (src.charCodeAt(pos) === 0x5c && src.charCodeAt(pos + 1) === 0x28) {
    close = "\\)";
    openLen = 2;
  } else {
    return false;
  }
  const start = pos + openLen;
  if (close === "$" || close === "$$") {
    const c = src.charCodeAt(start);
    if (c === 0x20 || c === 0x09 || c === 0x0a || (c >= 0x30 && c <= 0x39)) return false;
    if (close === "$" && c === 0x24) return false;
  }
  const lineEnd = src.indexOf("\n", start);
  let end = src.indexOf(close, start);
  while (end !== -1) {
    if (close === "$" || close === "$$") {
      const prev = src.charCodeAt(end - 1);
      if (prev === 0x20 || prev === 0x09 || prev === 0x5c) {
        end = src.indexOf(close, end + 1);
        continue;
      }
      if (close === "$" && src.charCodeAt(end + 1) >= 0x30 && src.charCodeAt(end + 1) <= 0x39) {
        end = src.indexOf(close, end + 1);
        continue;
      }
    }
    break;
  }
  if (end === -1 || (lineEnd !== -1 && end > lineEnd)) return false;
  const tex = src.slice(start, end).trim();
  if (!tex) return false;
  if (!silent) {
    const token = state.push("math_inline", "math", 0);
    token.content = tex;
    token.markup = openLen === 1 ? "$" : openLen === 2 ? "$$" : "\\(";
    token.display = display;
  }
  state.pos = end + close.length;
  return true;
});

md.renderer.rules.math_inline = (tokens: any[], idx: number) => {
  const token = tokens[idx];
  if (token.display) {
    return `<span class="math-inline math-block--inline">${renderMathHtml(token.content, true)}</span>`;
  }
  return `<span class="math-inline">${renderMathHtml(token.content, false)}</span>`;
};

md.renderer.rules.math_block = (tokens: any[], idx: number) =>
  `<div class="math-block">${renderMathHtml(tokens[idx].content, true)}</div>\n`;

// ── Reference chips ────────────────────────────────────────────────
// The model wraps anything the user may want to open (file, directory,
// image, URL, doc, commit, ...) in a single `<ref type target label />`
// tag.  It is a *user-facing hyperlink*, not a tool call.  Rendering it
// here -- in the shared MarkdownIt instance -- makes every Markdown
// surface (chat, previews, library, market, sub-agent, automation)
// treat it identically instead of showing raw markup.

/** Canonical type aliases; anything else is kept as-is and styled generic. */
const REF_TYPE_ALIASES: Record<string, string> = {
  folder: "dir",
  directory: "dir",
  img: "image",
  picture: "image",
  photo: "image",
  web: "url",
  link: "url",
  http: "url",
  https: "url",
};

const REF_ICON_PATHS: Record<string, string> = {
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>',
  dir: '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>',
  image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>',
  url: '<circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
  other: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
};

function decodeRefEntities(value: string): string {
  return value.replace(/&(amp|lt|gt|quot|apos|#39);/gi, (_m, name: string) => {
    switch (name.toLowerCase()) {
      case "amp": return "&";
      case "lt": return "<";
      case "gt": return ">";
      case "quot": return '"';
      default: return "'";
    }
  });
}

function parseRefAttrs(raw: string): Record<string, string> {
  const attrs: Record<string, string> = {};
  const re = /([A-Za-z_:][\w:.-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')/g;
  let match: RegExpExecArray | null;
  while ((match = re.exec(raw))) {
    attrs[match[1].toLowerCase()] = decodeRefEntities(match[2] ?? match[3] ?? "");
  }
  return attrs;
}

function parseRefFragment(raw: string): { attrs: Record<string, string>; label: string } | null {
  const selfClose = /^<ref\b([^<>]*?)\/>$/.exec(raw);
  if (selfClose) return { attrs: parseRefAttrs(selfClose[1]), label: "" };
  const paired = /^<ref\b([^<>]*)>([^<]*)<\/ref>$/.exec(raw);
  if (paired) return { attrs: parseRefAttrs(paired[1]), label: paired[2].trim() };
  return null;
}

/**
 * A ref tag alone on its line is a block: markdown-it's `html_block` would
 * otherwise capture it as raw HTML (visible as literal markup) before the
 * inline rule ever runs — most visibly at the start of a list item.
 */
function refBlockRule(state: any, startLine: number, endLine: number, silent: boolean): boolean {
  const start = state.bMarks[startLine] + state.tShift[startLine];
  const max = state.eMarks[startLine];
  if (state.sCount[startLine] - state.blkIndent >= 4) return false;
  const line = state.src.slice(start, max).trim();
  const parsed = parseRefFragment(line);
  if (!parsed) return false;
  if (silent) return true;
  const token = state.push("ref_chip", "", 0);
  token.meta = { attrs: parsed.attrs, label: parsed.label, raw: line };
  token.block = true;
  token.map = [startLine, startLine + 1];
  state.line = startLine + 1;
  return true;
}

function refInlineRule(state: any, silent: boolean): boolean {
  const start: number = state.pos;
  if (state.src.charCodeAt(start) !== 0x3c /* < */) return false;

  const rest: string = state.src.slice(start);
  const selfClose = /^<ref\b([^<>]*?)\/>/.exec(rest);
  let attrsRaw = "";
  let innerLabel = "";
  let consumed = 0;

  if (selfClose) {
    attrsRaw = selfClose[1];
    consumed = selfClose[0].length;
  } else {
    const open = /^<ref\b([^<>]*)>/.exec(rest);
    if (!open) return false;
    const closeAt = rest.indexOf("</ref>", open[0].length);
    if (closeAt < 0) return false;
    innerLabel = rest.slice(open[0].length, closeAt);
    // Inline content only: never swallow a second tag or a line break.
    if (innerLabel.includes("<") || innerLabel.includes("\n")) return false;
    attrsRaw = open[1];
    consumed = closeAt + "</ref>".length;
  }

  if (!silent) {
    const token = state.push("ref_chip", "", 0);
    token.meta = { attrs: parseRefAttrs(attrsRaw), label: innerLabel.trim(), raw: rest.slice(0, consumed) };
  }
  state.pos = start + consumed;
  return true;
}

function inferRefType(target: string): string {
  if (/^(?:https?:\/\/|mailto:)/i.test(target)) return "url";
  if (/\.(?:png|jpe?g|gif|webp|bmp|svg|avif|ico)(?:[?#].*)?$/i.test(target)) return "image";
  return "file";
}

function defaultRefLabel(type: string, target: string): string {
  if (type === "url") return target.replace(/^[a-z]+:\/\//i, "").replace(/\/$/, "");
  const clean = target.replace(/[\\/]+$/, "");
  return clean.split(/[/\\]/).pop() || target;
}

function renderRefChip(meta: any): string {
  const attrs: Record<string, string> = meta?.attrs ?? {};
  const target = (attrs.target || attrs.path || attrs.url || attrs.href || attrs.src || "").trim();
  const rawType = (attrs.type || "").trim().toLowerCase();
  const type = REF_TYPE_ALIASES[rawType] || rawType || inferRefType(target);
  const fallbackLabel = (meta?.label || attrs.label || attrs.name || attrs.text || "").trim();

  // A target is mandatory: without one there is nothing to open, so keep
  // the author's text instead of emitting a dead chip.
  if (!target) return escapeHtml(fallbackLabel || meta?.raw || "");

  // Only real, safe destinations become links.  `javascript:`, `data:`
  // and other schemes stay inert plain text.
  if (type === "url") {
    // Tolerate a scheme-less host (`www.example.com`); anything else that is
    // not a real http(s)/mailto destination stays inert plain text.
    if (!/^(?:https?:\/\/|mailto:)/i.test(target) && !/^www\./i.test(target)) {
      return escapeHtml(fallbackLabel || target);
    }
  } else if (/^(?:javascript|data|vbscript|blob):/i.test(target)) {
    return escapeHtml(fallbackLabel || target);
  }

  const lineNum = parseInt(attrs.line ?? attrs.lines ?? "", 10);
  const line = Number.isFinite(lineNum) && lineNum > 0 ? lineNum : 0;
  const label = fallbackLabel || defaultRefLabel(type, target);
  const typeClass = type in REF_ICON_PATHS ? type : "other";
  const href = type === "url" && /^www\./i.test(target) ? `https://${target}` : target;
  const title = line ? `${target}:${line}` : target;
  const icon = REF_ICON_PATHS[typeClass];

  const lineSuffix = line ? `<span class="ref-chip-line">:${line}</span>` : "";
  return `<a class="ref-chip ref-chip--${typeClass}" href="${escapeHtml(href)}" data-ref-type="${escapeHtml(type)}" data-ref-target="${escapeHtml(target)}"${line ? ` data-ref-line="${line}"` : ""} title="${escapeHtml(title)}"><svg class="ref-chip-icon" viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icon}</svg><span class="ref-chip-label">${escapeHtml(label)}</span>${lineSuffix}</a>`;
}

md.inline.ruler.before("html_inline", "encre_ref", refInlineRule);
md.block.ruler.before("html_block", "encre_ref_block", refBlockRule);
md.renderer.rules.ref_chip = (tokens: any[], idx: number) => renderRefChip(tokens[idx].meta);

/** Per-render counter for deduplicating heading anchor ids. */
let _slugCounts: Map<string, number> = new Map();

/**
 * GitHub-style heading slug, CJK-safe: "## 部署指南 (Deploy)" -> "部署指南-deploy".
 * CJK characters are kept as-is; only ASCII/CJK punctuation and whitespace are
 * normalized so anchors like `[x](#部署指南)` survive.
 */
export function slugifyHeading(text: string): string {
  return text
    .trim()
    .toLowerCase()
    .replace(/[\s\u3000]+/g, "-")
    .replace(/[!"#$%&'()*+,./:;<=>?@[\\\]^`{|}~，。：；！？、（）《》“”‘’【】·—…]/g, "")
    .replace(/^-+|-+$/g, "");
}

// Headings get stable `id` anchors so intra-document links can scroll to them
// (markdown-it's default renderer emits no ids at all, which is why every
// markdown view in the app silently ignored `[x](#section)` links).
const defaultHeadingOpen = md.renderer.rules.heading_open;
md.renderer.rules.heading_open = (tokens: any[], idx: number, opts: any, env: any, self: any) => {
  const inline = tokens[idx + 1];
  const base = slugifyHeading(inline?.content ?? "") || "section";
  const seen = _slugCounts.get(base) ?? 0;
  _slugCounts.set(base, seen + 1);
  tokens[idx].attrSet("id", seen > 0 ? `${base}-${seen}` : base);
  if (defaultHeadingOpen) {
    return defaultHeadingOpen(tokens, idx, opts, env, self);
  }
  return self.renderToken(tokens, idx, opts);
};

/** Renders markdown text to HTML (trimming trailing breaks/empty paragraphs). */
export function renderMarkdown(text: string): string {
  if (!text) return "";
  const trimmed = text.replace(/\n+$/, "");
  _slugCounts = new Map();
  const html = md.render(trimmed);
  return html.replace(/(?:<br\s*\/?>\s*)+$/, "").replace(/<p>\s*<\/p>\s*$/, "");
}

/**
 * Scrolls the nearest scrollable ancestor chain to the anchor target inside
 * `container` (heading id or named anchor).  Returns true when found.
 */
export function scrollToMarkdownAnchor(container: HTMLElement, anchor: string): boolean {
  if (!anchor) return false;
  let id = anchor;
  try {
    id = decodeURIComponent(anchor);
  } catch {
    // keep the encoded form
  }
  const safe = CSS.escape(id);
  const el = container.querySelector(`[id="${safe}"], a[name="${safe}"]`);
  if (!el) return false;
  el.scrollIntoView({ behavior: smoothScrollBehavior(), block: "start" });
  return true;
}

export interface MarkdownLinkHandlers {
  /**
   * Relative/local file links (no scheme), e.g. "other.md" or "a.png".
   * Surfaces that own a richer navigator (the skill reader, the markdown
   * preview) pass one; everything else falls back to the app's in-app file
   * viewer, so a file link never navigates the renderer itself.
   */
  onOpenFile?: (href: string, line?: number) => void;
}

/**
 * Delegated click handling shared by every markdown-rendered view (sidebar
 * preview, memory detail dialog, skill/market readers, ESD legal/docs, and the
 * panel-editor container family).  Code-block copy buttons flash the shared
 * checkmark; intra-document anchors scroll in place -- the default navigation
 * would just move the window hash and visibly do nothing.  Returns true when
 * the click was fully handled.
 */
/**
 * Fenced code-block copy: ONE affordance, ONE behaviour across EVERY surface
 * that renders markdown — sidebar/ESD preview, memory detail, skill/market
 * readers, the panel-editor container family, and the chat transcript alike
 * (they all render the same `.code-block-wrapper` markup via renderMarkdown).
 * The button carries the raw code text in `data-code`; feedback is the shared
 * copy-flash checkmark, with a toast on clipboard failure.  Returns true when
 * the click hit a copy button and was fully handled.
 */
export function handleCodeCopyClick(e: MouseEvent): boolean {
  const codeCopyBtn = (e.target as HTMLElement).closest(".code-copy") as HTMLElement | null;
  if (!codeCopyBtn) return false;
  e.preventDefault();
  e.stopPropagation();
  navigator.clipboard
    .writeText(codeCopyBtn.getAttribute("data-code") || "")
    .then(() => flashCopyButton(codeCopyBtn))
    .catch(() => showToast(t("chat.copyFailed"), "", "error", "Chat"));
  return true;
}

export function handleMarkdownContentClick(
  container: HTMLElement,
  e: MouseEvent,
  handlers: MarkdownLinkHandlers
): boolean {
  if (handleCodeCopyClick(e)) return true;
  const a = (e.target as HTMLElement).closest("a");
  if (!a) return false;
  const raw = a.getAttribute("href") || "";
  if (!raw) return false;
  // Reference chips carry the kind and the 1-based line they point at.
  const refType = (a.getAttribute("data-ref-type") || "").toLowerCase();
  const lineAttr = a.getAttribute("data-ref-line");
  const parsedLine = lineAttr ? parseInt(lineAttr, 10) : NaN;
  const refLine = Number.isFinite(parsedLine) && parsedLine > 0 ? parsedLine : undefined;
  if (/^(https?:\/\/|www\.|mailto:)/i.test(raw)) {
    e.preventDefault();
    // Every web link goes through the ONE link funnel, so the user's
    // `default_link_behavior` (system browser vs. in-app view) is honored
    // exactly as it is everywhere else in the app.
    openRoutedLink(raw);
    return true;
  }
  // Anchor part of the link: "#section" (self) or "file.md#section".
  // markdown-it percent-encodes non-ASCII hrefs (CJK file names), so decode
  // the path portion before matching/resolving it.
  const hashIdx = raw.indexOf("#");
  const path = safeDecode(hashIdx < 0 ? raw : raw.slice(0, hashIdx));
  const anchor = hashIdx >= 0 ? raw.slice(hashIdx + 1) : "";
  if (anchor && (!path || /\.(md|markdown|html?)$/i.test(path))) {
    e.preventDefault();
    // Self-anchor (no path, or the anchor target already exists in this
    // view): scroll in place.  Cross-file anchors open the target file --
    // the anchor itself is dropped, the consumer's viewer has no way to
    // pre-scroll before its own render.
    const selfAnchor = !path || container.querySelector(`[id="${CSS.escape(safeDecode(anchor))}"]`);
    if (selfAnchor) {
      scrollToMarkdownAnchor(container, anchor);
    } else {
      (handlers.onOpenFile ?? openInAppFileViewer)(path, refLine);
    }
    return true;
  }
  // Directory chips have nothing to render in a file viewer: reveal them in
  // the OS file manager instead (consistent across every Markdown surface).
  if (path && refType === "dir") {
    e.preventDefault();
    const api = (window as any).electronAPI;
    if (api && typeof api.openFolder === "function") {
      void api.openFolder(resolveWorkspacePath(path));
    }
    return true;
  }
  if (path) {
    e.preventDefault();
    (handlers.onOpenFile ?? openInAppFileViewer)(path, refLine);
    return true;
  }
  return false;
}

/** decodeURIComponent that never throws. */
function safeDecode(s: string): string {
  try {
    return decodeURIComponent(s);
  } catch {
    return s;
  }
}

/**
 * Resolves a possibly workspace-relative destination into a filesystem path.
 * Absolute Windows (`D:/...`), UNC (`\\\\host\\share`) and POSIX (`/...`) paths
 * are already complete and pass through untouched.
 */
function resolveWorkspacePath(path: string): string {
  if (/^[A-Za-z]:[\\/]/.test(path) || path.startsWith("\\\\") || /^\/(?!\/)/.test(path)) {
    return path;
  }
  const ws = (getState().activeWorkspace || "").replace(/[\\/]+$/, "");
  if (!ws) return path;
  return `${ws}/${path.replace(/^\.\//, "").replace(/^\/+/, "")}`;
}

/**
 * Default destination for file links: the app's in-app file viewer (the
 * content sidebar's code/markdown tab), never a window navigation.  Surfaces
 * that own a richer navigator override it through `onOpenFile`.
 */
function openInAppFileViewer(path: string, line?: number): void {
  let target = path;
  // Links may already be scheme-qualified (`file:///D:/x.md`,
  // `local:///D:/x.md`); the viewer wants a filesystem path.
  if (/^(?:file|local):\/\//i.test(target)) {
    target = target.replace(/^(?:file|local):\/\/\/?/i, "");
    try { target = decodeURIComponent(target); } catch { /* keep encoded */ }
    target = target.replace(/^\/([A-Za-z]:)/, "$1");
  }
  const inner = (window as any).__app?.sessionInner;
  if (inner && typeof inner.openFileInEditor === "function") {
    void inner.openFileInEditor(resolveWorkspacePath(target), line);
  }
}

/**
 * Rewrites Windows-style backslash paths inside inline link/image
 * destinations to forward slashes BEFORE tokenization.  markdown-it's
 * destination parser strips backslash escapes, so `![x](D:\dir\pic.png)`
 * would reach the renderer as src="D:dirpic.png" and never resolve.  Only
 * destinations that contain a backslash AND end in a known file extension
 * are rewritten, keeping escape sequences and code examples intact.
 */
export function normalizeMarkdownWinPaths(text: string): string {
  return text.replace(
    /\]\(([^()\n]*\\[^()\n]*)\)/g,
    (m, dest: string) =>
      /\.(?:png|jpe?g|gif|webp|bmp|svg|mp4|webm|ogg|mp3|wav|pdf|md|markdown|txt|html?)\s*$/i.test(dest.trim())
        ? `](${dest.replace(/\\/g, "/")})`
        : m
  );
}


