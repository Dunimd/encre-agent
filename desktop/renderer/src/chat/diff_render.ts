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
 * Git diff rendering for file-mutation tool results.
 *
 * Parses unified diff text into logical lines and renders it as HTML in one
 * of two shapes: the inline single-column view (default) or the split
 * two-column old/new view. Both support optional word-level `<del>`/`<ins>`
 * highlighting, whitespace-only dimming, and a line cap with a truncation
 * notice. Split views pair two independent scroll containers that this module
 * keeps in sync via `setupSplitViewScrollSync`.
 */

import { getFileIcon } from "../features/files.js";
import { t } from "../features/i18n.js";
import { escapeHtml } from "../core/text.js";

// Hard ceiling on rendered rows. Diffs from file_write / file_edit carry the
// whole file, and an unbounded row count turns one tool result (or one review
// file) into tens of thousands of DOM nodes and freezes the renderer while the
// HTML is parsed and laid out. The cap is high enough that ordinary changes are
// shown in full; anything beyond it keeps the head of the diff and appends the
// existing truncation notice (which reports how many lines were hidden).
const MAX_RENDER_LINES = 5000;

// A single source line longer than this is clipped before it becomes a text
// node. Minified bundles / data URIs otherwise create multi-megabyte lines
// whose text measurement alone stalls layout for seconds.
const MAX_LINE_CHARS = 4000;

// Counter for generating unique split-view scroll container IDs
let splitIdCounter = 0;

/** Clip one overlong source line to the render budget (display only). */
function clipLine(line: string): string {
  if (line.length <= MAX_LINE_CHARS) return line;
  return `${line.slice(0, MAX_LINE_CHARS)} … (+${line.length - MAX_LINE_CHARS} chars)`;
}

/** True for git diff meta/header lines that carry no diff body content. */
function isDiffMetaLine(line: string): boolean {
  return (
    line.startsWith("diff --git") ||
    line.startsWith("--- ") ||
    line.startsWith("index ") ||
    line.startsWith("old mode ") ||
    line.startsWith("new mode ") ||
    line.startsWith("new file mode ") ||
    line.startsWith("deleted file mode ") ||
    line.startsWith("similarity index ") ||
    line.startsWith("dissimilarity index ") ||
    line.startsWith("rename from ") ||
    line.startsWith("rename to ") ||
    line.startsWith("copy from ") ||
    line.startsWith("copy to ") ||
    line.startsWith("Binary files ") ||
    line.startsWith("GIT binary patch")
  );
}

/**
 * Decode a git C-quoted path.  Git quotes paths that contain double quotes,
 * control characters or non-ASCII bytes (when `core.quotepath` is on): the
 * surrounding quotes and the backslash escapes (`\"`, `\\`, `\t`, `\NNN`
 * octal UTF-8 bytes) are not part of the file name.  Anything that is not
 * wrapped in quotes is returned unchanged.
 */
export function unquoteGitPath(raw: string): string {
  if (raw.length < 2 || !raw.startsWith('"') || !raw.endsWith('"')) return raw;
  const bytes: number[] = [];
  const encoder = new TextEncoder();
  for (let i = 1; i < raw.length - 1; i++) {
    const ch = raw[i];
    if (ch !== "\\") {
      const code = raw.codePointAt(i)!;
      const text = String.fromCodePoint(code);
      for (const b of encoder.encode(text)) bytes.push(b);
      if (code > 0xffff) i++;
      continue;
    }
    const next = raw[++i];
    if (next === undefined) break;
    switch (next) {
      case "a": bytes.push(7); break;
      case "b": bytes.push(8); break;
      case "f": bytes.push(12); break;
      case "n": bytes.push(10); break;
      case "r": bytes.push(13); break;
      case "t": bytes.push(9); break;
      case "v": bytes.push(11); break;
      case "\\": bytes.push(92); break;
      case '"': bytes.push(34); break;
      default: {
        if (next >= "0" && next <= "7") {
          let oct = next;
          while (oct.length < 3 && i + 1 < raw.length - 1 && raw[i + 1] >= "0" && raw[i + 1] <= "7") {
            oct += raw[++i];
          }
          bytes.push(parseInt(oct, 8) & 0xff);
        } else {
          for (const b of encoder.encode(next)) bytes.push(b);
        }
      }
    }
  }
  return new TextDecoder("utf-8").decode(new Uint8Array(bytes));
}

/** A parsed logical diff line (after stripping the +/-/ space prefix). */
export interface DiffLine {
  kind: "add" | "del" | "ctx" | "hunk" | "meta";
  text: string;
  ln: number;    // new-file line number for add/ctx lines
  oldLn: number; // old-file line number for del/ctx lines (split view)
}

/**
 * Measure a string in visual monospace columns. ASCII counts 1 per char,
 * CJK / full-width chars count 2, so `ch`-based width estimates stay
 * accurate for locale text. Used by both the inline and split renderers.
 */
function visualWidth(s: string): number {
  let w = 0;
  for (let i = 0; i < s.length; i++) {
    const code = s.charCodeAt(i);
    // Full-width (East Asian) ranges: CJK, kana, hangul, fullwidth punct/forms.
    const wide =
      (code >= 0x1100 && code <= 0x115f) ||   // Hangul Jamo
      (code >= 0x2e80 && code <= 0xa4cf) ||   // CJK Radicals..Yi
      (code >= 0xac00 && code <= 0xd7a3) ||   // Hangul Syllables
      (code >= 0xf900 && code <= 0xfaff) ||   // CJK Compat Ideographs
      (code >= 0xfe30 && code <= 0xfe4f) ||   // CJK Compat Forms
      (code >= 0xff00 && code <= 0xff60) ||   // Fullwidth Forms (incl. fullwidth ASCII)
      (code >= 0xffe0 && code <= 0xffe6) ||   // Fullwidth Signs
      (code >= 0x3000 && code <= 0x303f) ||   // CJK Symbols/Punct
      (code >= 0x3040 && code <= 0x30ff) ||   // Hiragana/Katakana
      (code >= 0x3400 && code <= 0x4dbf) ||   // CJK Ext A
      (code >= 0x4e00 && code <= 0x9fff);     // CJK Unified
    w += wide ? 2 : 1;
  }
  return w;
}

/**
 * Expand a compact unified diff into a whole-file diff using the current
 * file content: unchanged lines between/around hunks are restored as
 * context so every line of the file is shown (adds/dels stay highlighted).
 * Returns synthesized unified-diff text consumable by `parseDiff`.
 */
export function expandDiffToFullFile(
  diffText: string,
  fileContent: string,
  maxRows = MAX_RENDER_LINES,
): string {
  // Parse only as many diff rows as the caller will render: a giant git diff
  // used to be fully materialized (objects for every line) just to be cut at
  // the budget below.
  const { fileName, lines, truncated } = parseDiff(diffText, maxRows);
  const fileLines = fileContent.replace(/\r\n/g, "\n").replace(/\n+$/, "").split("\n");
  const rows: Array<{ t: "ctx" | "add" | "del"; text: string }> = [];
  let expected = 1;
  let capped = truncated > 0;
  for (const dl of lines) {
    if (rows.length >= maxRows) { capped = true; break; }
    if (dl.kind === "del") { rows.push({ t: "del", text: dl.text }); continue; }
    if (dl.kind !== "add" && dl.kind !== "ctx") continue;
    const L = dl.ln;
    while (expected < L && expected <= fileLines.length) {
      if (rows.length >= maxRows) { capped = true; break; }
      rows.push({ t: "ctx", text: fileLines[expected - 1] });
      expected++;
    }
    if (capped) break;
    rows.push({ t: dl.kind, text: dl.text });
    expected = Math.max(expected, L + 1);
  }
  if (capped) {
    // Stop at the budget instead of materializing a whole 100k-line file and
    // letting the renderer throw most of it away afterwards.
    const hidden = Math.max(0, fileLines.length - (expected - 1));
    rows.push({ t: "ctx", text: `… (${hidden} more lines hidden)` });
  } else {
    for (; expected <= fileLines.length; expected++) {
      rows.push({ t: "ctx", text: fileLines[expected - 1] });
    }
  }
  if (rows.length === 0) return diffText;
  const body = rows
    .map((r) => (r.t === "ctx" ? " " : r.t === "add" ? "+" : "-") + r.text)
    .join("\n");
  return `--- a/${fileName}\n+++ b/${fileName}\n@@ -1,${fileLines.length} +1,${fileLines.length} @@\n${body}`;
}

/** Parse raw unified-diff text into logical lines + file metadata. */
export function parseDiff(diffText: string, maxLines = MAX_RENDER_LINES): {
  fileName: string;
  lines: DiffLine[];
  /** Source lines dropped by the *maxLines* budget (0 when fully parsed). */
  truncated: number;
  /** Rename/copy source and destination recorded in the git metadata. */
  renamed: { from: string; to: string } | null;
} {
  const lines = diffText.split("\n");
  let fileName = "";
  const out: DiffLine[] = [];
  let truncated = 0;
  let newLn = 0;
  let oldLn = 0;
  let renameFrom = "";
  let renameTo = "";
  // Diffs from the native `compute_diff` carry no `diff --git` / `@@` headers
  // at all — every line is already prefixed content. Starting in a hunk for
  // that shape is what keeps the leading unchanged lines from being dropped;
  // for real `git diff` text the first header opens the hunk instead.
  const headerless = !/^(?:diff --git |@@ |--- )/m.test(diffText);
  let inHunk = headerless;
  for (let i = 0; i < lines.length; i++) {
    if (out.length >= maxLines) {
      // The caller's render budget is already spent: stop allocating DiffLine
      // objects (and clipping text) for the rest of a multi-MB diff.
      truncated = lines.length - i;
      break;
    }
    // Clip pathological lines before any prefix/width/DOM work so one giant
    // minified line cannot stall the renderer.
    const line = clipLine(lines[i].replace(/\t/g, "    "));
    // Trailing "" is the artifact of the final newline, not a content line.
    const isTrailingBlank = i === lines.length - 1 && line === "";
    if (headerless) {
      if (isTrailingBlank) continue;
      if (line.startsWith("+")) {
        newLn++;
        out.push({ kind: "add", text: line.slice(1), ln: newLn, oldLn: 0 });
      } else if (line.startsWith("-")) {
        oldLn++;
        out.push({ kind: "del", text: line.slice(1), ln: 0, oldLn });
      } else {
        newLn++;
        oldLn++;
        const text = line.startsWith(" ") ? line.slice(1) : line;
        out.push({ kind: "ctx", text, ln: newLn, oldLn });
      }
      continue;
    }
    if (line.startsWith("+++ ")) {
      if (!line.startsWith("+++ /dev/null")) {
        const m = line.match(/^\+\+\+ (?:[ab]\/)?(.+)$/);
        if (m) fileName = m[1];
      }
    } else if (line.startsWith("--- ")) {
      if (!fileName) {
        const m = line.match(/^--- (?:[ab]\/)?(.+)$/);
        if (m && m[1] !== "/dev/null") fileName = m[1];
      }
    } else if (isDiffMetaLine(line)) {
      if (line.startsWith("rename from ")) renameFrom = unquoteGitPath(line.slice(12));
      else if (line.startsWith("rename to ")) renameTo = unquoteGitPath(line.slice(10));
      else if (line.startsWith("copy from ")) renameFrom = unquoteGitPath(line.slice(10));
      else if (line.startsWith("copy to ")) renameTo = unquoteGitPath(line.slice(8));
      continue;
    } else if (line.startsWith("@@")) {
      inHunk = true;
      // Capture both old (-) and new (+) start line numbers.
      const m = line.match(/@@\s+-(\d+)(?:,\d+)?\s+\+(\d+)(?:,\d+)?/);
      newLn = m ? parseInt(m[2], 10) - 1 : 0;
      oldLn = m ? parseInt(m[1], 10) - 1 : 0;
      // Hunk headers are now skipped during rendering — we still parse
      // to correctly track line numbers but do not push a hunk line object.
    } else if (line.startsWith("+")) {
      inHunk = true;
      newLn++;
      out.push({ kind: "add", text: line.slice(1), ln: newLn, oldLn: 0 });
    } else if (line.startsWith("-")) {
      inHunk = true;
      oldLn++;
      out.push({ kind: "del", text: line.slice(1), ln: 0, oldLn });
    } else if (inHunk) {
      newLn++;
      oldLn++;
      const text = line.startsWith(" ") ? line.slice(1) : line;
      out.push({ kind: "ctx", text, ln: newLn, oldLn });
    }
  }
  return { fileName, lines: out, truncated, renamed: renameFrom || renameTo ? { from: renameFrom, to: renameTo } : null };
}

/** Split a line into word tokens (runs of non-space + whitespace kept). */
/** True when a line's content is all whitespace. */
function isWhitespaceOnly(text: string): boolean {
  return text.trim() === "";
}

export interface DiffRenderOptions {
  fileNameFallback?: string;
  /** Explicit file name shown in the diff header, overriding whatever
   *  parseDiff extracts from the diff text (use when the diff carries no
   *  parseable file header, e.g. artifact diffs). */
  fileName?: string;
  /** Truncate after this many content lines (default MAX_RENDER_LINES). */
  maxLines?: number;
  /** Inline word-level <del>/<ins> highlighting. */
  wordDiff?: boolean;
  /** Dim lines whose change is whitespace-only. */
  hideWhitespace?: boolean;
  /** Split (two-column) view: old on the left, new on the right. */
  splitView?: boolean;
  /** Optional formatter for the truncated-line notice. */
  truncatedNotice?: (hidden: number) => string;
}

/**
 * Render a unified diff as HTML.
 *
 * Accepts either an options object or a plain string; a plain string is
 * treated as the `fileNameFallback` option.
 *
 * @returns A `<div class="diff-container">…</div>` string, or `""` for empty
 *   input so callers can render their own empty state.
 */
export function renderDiffHtml(
  diffText: string,
  optsOrFallback?: DiffRenderOptions | string,
): string {
  if (!diffText.trim()) return "";

  const opts: DiffRenderOptions = typeof optsOrFallback === "string"
    ? { fileNameFallback: optsOrFallback }
    : (optsOrFallback ?? {});

  const maxLines = opts.maxLines ?? MAX_RENDER_LINES;
  const { fileName, lines, truncated: parseTruncated, renamed } = parseDiff(diffText, maxLines);
  const fileLabel = opts.fileName || fileName || opts.fileNameFallback || "";
  // A rename/copy carries no hunks of its own when the content is unchanged,
  // so its notice row is rendered even when `lines` is empty.
  const renameRow = renamed
    ? `<div class="diff-row diff-row-rename"><span class="diff-ln">&nbsp;</span><span class="diff-content">${escapeHtml(renamed.from)} → ${escapeHtml(renamed.to)}</span></div>`
    : "";

  // One pass for both counts and the longest content line (in visual columns).
  // The width stretches add/del rows to the widest line so the red/green
  // highlight covers the whole row, even when the changed line is short. CJK /
  // full-width chars occupy 2 monospace columns, so measuring in visual columns
  // keeps the highlight aligned with the text.
  let adds = 0;
  let dels = 0;
  let maxTextLen = 0;
  for (const l of lines) {
    if (l.kind === "add") adds++;
    else if (l.kind === "del") dels++;
    if (l.kind === "add" || l.kind === "del" || l.kind === "ctx") {
      const w = visualWidth(l.text);
      if (w > maxTextLen) maxTextLen = w;
    }
  }

  // Split view: two-column (old | new) layout.
  if (opts.splitView) {
    return renderSplitView(fileLabel, lines, adds, dels, opts, maxTextLen, parseTruncated, renameRow);
  }

  // Inline view (default)
  let contentCount = 0;
  // Lines already dropped by the parse budget count as hidden too, so the
  // truncation notice stays honest when the parse (not the render) stopped.
  let truncated = parseTruncated;
  const bodyRows: string[] = renameRow ? [renameRow] : [];
  // Track the previous rendered line numbers on both sides so hunk gaps
  // (e.g. jumping from line 64 to line 213) get a visible separator row
  // instead of silently continuing.
  let prevNew = 0;
  let prevOld = 0;
  const gapRow = (n: number) =>
    `<div class="diff-row diff-row-gap"><span class="diff-ln">&nbsp;</span><span class="diff-content">${escapeHtml(t("sessionInner.reviewSkippedLines", { n }))}</span></div>`;
  // Hoisted: the inline style is identical on every row, so build it once
  // instead of 5000 times.
  const minW = contentWidthStyle(maxTextLen);
  for (const dl of lines) {
    if (dl.kind === "hunk") continue; // skip hunk headers
    if (dl.kind === "add" || dl.kind === "del" || dl.kind === "ctx") {
      if (contentCount >= maxLines) {
        truncated++;
        continue;
      }
      contentCount++;
    }
    // Hunk-gap separator: when this line starts a new segment, show how
    // many lines were skipped in between (prefer the new-side numbers).
    const gap =
      dl.ln > 0 && prevNew > 0 && dl.ln > prevNew + 1
        ? dl.ln - prevNew - 1
        : dl.oldLn > 0 && prevOld > 0 && dl.oldLn > prevOld + 1
          ? dl.oldLn - prevOld - 1
          : 0;
    if (gap > 0) bodyRows.push(gapRow(gap));
    bodyRows.push(renderRow(dl, opts, minW));
    if (dl.ln > 0) prevNew = dl.ln;
    if (dl.oldLn > 0) prevOld = dl.oldLn;
  }
  if (truncated > 0) {
    const notice = opts.truncatedNotice
      ? opts.truncatedNotice(truncated)
      : t("sessionInner.reviewTruncated", { n: truncated });
    bodyRows.push(`<div class="diff-row diff-row-truncated"><span class="diff-ln">&nbsp;</span><span class="diff-content">${escapeHtml(notice)}</span></div>`);
  }

  return `<div class="diff-container">
      <div class="diff-header">
        <span class="diff-file-icon"><img src="${getFileIcon(fileLabel)}" class="icon" style="width:14px;height:14px"></span>
        <span class="diff-file-name">${escapeHtml(fileLabel)}</span>
        <span class="diff-stats"><span class="diff-add-stat">+${adds}</span><span class="diff-del-stat">-${dels}</span></span>
      </div>
      <div class="diff-body">${bodyRows.join("")}</div>
    </div>`;
}

/**
 * Stretch every diff row to the widest content line so the add/del highlight
 * covers the whole row — all the way to where the horizontal scrollbar can
 * reach, not just up to each line's own text.
 *
 * Exposes the widest line's visual width (in monospace `ch` columns) as a CSS
 * custom property on the row. `.diff-content` then uses it as its `min-width`,
 * so short rows are stretched to the same right edge as the longest row.
 * CJK / full-width chars count 2 columns (see `visualWidth`).
 */
function contentWidthStyle(maxTextLen: number): string {
  if (maxTextLen <= 0) return "";
  // Cap the stretch width. Whole-file diffs can contain pathological outlier
  // lines (minified bundles, data URIs); letting every row inherit that width
  // produces multi-megapixel rows whose backgrounds fail to paint at all
  // (highlights silently disappear). Sane code lines stay far below this.
  const w = Math.min(maxTextLen, 800);
  return ` style="--diff-minw:${w}ch"`;
}

/** Render one logical diff line as an HTML row (inline view). */
function renderRow(dl: DiffLine, opts: DiffRenderOptions, minW = ""): string {
  if (dl.kind === "hunk") return ""; // skipped
  const wsOnly = opts.hideWhitespace && isWhitespaceOnly(dl.text);
  const wsClass = wsOnly ? " diff-row-ws-only" : "";
  if (dl.kind === "add") {
    const content = opts.wordDiff
      ? `<ins>${escapeHtml(dl.text)}</ins>`
      : (escapeHtml(dl.text) || " ");
    return `<div class="diff-row diff-row-add${wsClass}"><span class="diff-ln">${dl.ln}</span><span class="diff-content"${minW}>${content}</span></div>`;
  }
  if (dl.kind === "del") {
    const content = opts.wordDiff
      ? `<del>${escapeHtml(dl.text)}</del>`
      : (escapeHtml(dl.text) || " ");
    return `<div class="diff-row diff-row-del${wsClass}"><span class="diff-ln">&nbsp;</span><span class="diff-content"${minW}>${content}</span></div>`;
  }
  // context
  return `<div class="diff-row${wsClass}"><span class="diff-ln">${dl.ln}</span><span class="diff-content"${minW}>${escapeHtml(dl.text) || " "}</span></div>`;
}

/**
 * Split (two-column) view: old file on the left, new file on the right.
 * Each side has its own scroll container; scrolling one syncs the other.
 * Hunk headers are skipped entirely. No +/- prefix characters.
 */
function renderSplitView(
  fileLabel: string,
  lines: DiffLine[],
  adds: number,
  dels: number,
  opts: DiffRenderOptions,
  maxTextLen = 0,
  parseTruncated = 0,
  renameRow = "",
): string {
  const maxLines = opts.maxLines ?? MAX_RENDER_LINES;
  let contentCount = 0;
  let truncated = parseTruncated;

  // Each side stretches its rows to that side's own widest line, so the
  // highlight always fills the row up to the scrollbar's reach on that side
  // without padding the other side with blank space.
  let leftMax = 0;
  let rightMax = 0;
  for (const dl of lines) {
    const w = visualWidth(dl.text);
    if (dl.kind === "ctx") {
      if (w > leftMax) leftMax = w;
      if (w > rightMax) rightMax = w;
    } else if (dl.kind === "del") {
      if (w > leftMax) leftMax = w;
    } else if (dl.kind === "add") {
      if (w > rightMax) rightMax = w;
    }
  }
  const leftMinW = contentWidthStyle(leftMax);
  const rightMinW = contentWidthStyle(rightMax);

  // Buffer pending dels/adds so they pair up top-to-bottom.
  let delQueue: DiffLine[] = [];
  let addQueue: DiffLine[] = [];

  // Build left (old) and right (new) side arrays
  const leftRows: string[] = [];
  const rightRows: string[] = [];

  function addRow(isDel: boolean, oldLn: number, newLn: number, text: string): void {
    if (contentCount >= maxLines) { truncated++; return; }
    contentCount++;
    const cls = isDel ? "diff-row-del" : "diff-row-add";
    const side = isDel ? "left" : "right";
    const lineNum = isDel ? oldLn : newLn;
    if (side === "left") {
      leftRows.push(`<div class="diff-row ${cls}"><span class="diff-ln">${lineNum || "&nbsp;"}</span><span class="diff-content"${leftMinW}>${escapeHtml(text) || " "}</span></div>`);
      rightRows.push(`<div class="diff-row diff-row-empty"><span class="diff-ln">&nbsp;</span><span class="diff-content"${rightMinW}>&nbsp;</span></div>`);
    } else {
      leftRows.push(`<div class="diff-row diff-row-empty"><span class="diff-ln">&nbsp;</span><span class="diff-content"${leftMinW}>&nbsp;</span></div>`);
      rightRows.push(`<div class="diff-row ${cls}"><span class="diff-ln">${lineNum || "&nbsp;"}</span><span class="diff-content"${rightMinW}>${escapeHtml(text) || " "}</span></div>`);
    }
  }

  function flushQueues(): void {
    const n = Math.max(delQueue.length, addQueue.length);
    for (let i = 0; i < n; i++) {
      const d = delQueue[i];
      const a = addQueue[i];
      if (d) {
        leftRows.push(`<div class="diff-row diff-row-del"><span class="diff-ln">${d.oldLn || "&nbsp;"}</span><span class="diff-content"${leftMinW}>${escapeHtml(d.text) || " "}</span></div>`);
      } else {
        leftRows.push(`<div class="diff-row diff-row-empty"><span class="diff-ln">&nbsp;</span><span class="diff-content"${leftMinW}>&nbsp;</span></div>`);
      }
      if (a) {
        rightRows.push(`<div class="diff-row diff-row-add"><span class="diff-ln">${a.ln || "&nbsp;"}</span><span class="diff-content"${rightMinW}>${escapeHtml(a.text) || " "}</span></div>`);
      } else {
        rightRows.push(`<div class="diff-row diff-row-empty"><span class="diff-ln">&nbsp;</span><span class="diff-content"${rightMinW}>&nbsp;</span></div>`);
      }
    }
    delQueue = [];
    addQueue = [];
  }

  for (const dl of lines) {
    if (dl.kind === "hunk") {
      flushQueues();
      continue; // skip hunk headers entirely
    }
    if (contentCount >= maxLines) {
      if (dl.kind !== "ctx") { truncated++; }
      continue;
    }
    if (dl.kind === "del") {
      delQueue.push(dl);
    } else if (dl.kind === "add") {
      addQueue.push(dl);
    } else {
      // ctx: flush pending changes, then render a paired context row.
      flushQueues();
      contentCount++;
      const leftCtxRow = `<div class="diff-row"><span class="diff-ln">${dl.oldLn}</span><span class="diff-content"${leftMinW}>${escapeHtml(dl.text) || " "}</span></div>`;
      const rightCtxRow = `<div class="diff-row"><span class="diff-ln">${dl.ln}</span><span class="diff-content"${rightMinW}>${escapeHtml(dl.text) || " "}</span></div>`;
      leftRows.push(leftCtxRow);
      rightRows.push(rightCtxRow);
    }
  }
  flushQueues();
  if (renameRow) leftRows.unshift(renameRow);

  if (truncated > 0) {
    const notice = opts.truncatedNotice
      ? opts.truncatedNotice(truncated)
      : t("diff.truncated", { count: truncated });
    const tr = `<div class="diff-row diff-row-truncated"><span class="diff-ln">&nbsp;</span><span class="diff-content">${escapeHtml(notice)}</span></div>`;
    leftRows.push(tr);
    rightRows.push(tr);
  }

  const splitId = `spsc-${++splitIdCounter}`;

  const iconHtml = `<img src="${getFileIcon(fileLabel)}" class="icon" style="width:14px;height:14px">`;

  return `<div class="diff-container diff-split" data-split-id="${splitId}">
      <div class="diff-header">
        <span class="diff-file-icon">${iconHtml}</span>
        <span class="diff-file-name">${escapeHtml(fileLabel)}</span>
        <span class="diff-stats"><span class="diff-add-stat">+${adds}</span><span class="diff-del-stat">-${dels}</span></span>
      </div>
      <div class="diff-split-scroll-wrap">
        <div class="diff-split-scroll-side" data-side="left" data-split-group="${splitId}">
          ${leftRows.join("")}
        </div>
        <div class="diff-split-scroll-side" data-side="right" data-split-group="${splitId}">
          ${rightRows.join("")}
        </div>
      </div>
    </div>`;
}

/**
 * Set up synchronized scrolling for split-view diff containers.
 * Call this after inserting split-view HTML into the DOM.
 * Both sides scroll in sync vertically.
 */
export function setupSplitViewScrollSync(container: HTMLElement): void {
  const pairs = new Map<string, { left?: HTMLElement; right?: HTMLElement }>();
  container.querySelectorAll<HTMLElement>(".diff-split-scroll-side").forEach((el) => {
    const group = el.getAttribute("data-split-group");
    if (!group) return;
    if (!pairs.has(group)) pairs.set(group, {});
    const pair = pairs.get(group)!;
    const side = el.getAttribute("data-side");
    if (side === "left") pair.left = el;
    else if (side === "right") pair.right = el;
  });

  // Scroll fires far more often than the display refreshes. Coalesce each
  // side into one write per animation frame (passive: this handler never
  // calls preventDefault) instead of forcing a layout per scroll event.
  function bindSync(src: HTMLElement, target: HTMLElement): void {
    let pending = false;
    src.addEventListener("scroll", () => {
      if (pending) return;
      pending = true;
      requestAnimationFrame(() => {
        pending = false;
        if (target.scrollTop !== src.scrollTop) target.scrollTop = src.scrollTop;
        if (target.scrollLeft !== src.scrollLeft) target.scrollLeft = src.scrollLeft;
      });
    }, { passive: true });
  }

  for (const pair of pairs.values()) {
    if (pair.left && pair.right) {
      bindSync(pair.left, pair.right);
      bindSync(pair.right, pair.left);
    }
  }
}


