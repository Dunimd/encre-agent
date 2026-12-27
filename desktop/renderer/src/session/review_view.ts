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
 * Review panel body ("底板") — file tree, diff board and their shared row
 * model. Built from scratch on imperative DOM nodes (`createElement` +
 * `textContent`) instead of HTML strings, so a diff line can never be
 * mis-parsed as markup and every node is created with an explicit role.
 *
 * Layout contract (see `180-editor-review.css`, `.si-review-body` section):
 * - `.si-review-diff` is the ONE scroll container of the diff board; it
 *   scrolls both axes. Nothing inside it scrolls on its own except the two
 *   split-view sides (which sync through `setupSplitViewScrollSync`).
 * - Every file is one `.rv-file` block: `.rv-file` is `max-content` wide
 *   with `min-width: 100%` so each `.rv-row` (min-width: 100%) paints its
 *   add/del tint up to the widest line. `.rv-file-head` and `.rv-ln` are
 *   sticky against the pane's left edge (container query width), so the
 *   file bar and the line-number gutter never leave the viewport while
 *   horizontally scrolling.
 */

import { getFileIcon, getFolderIcon } from "../features/files.js";
import { t } from "../features/i18n.js";
import { parseDiff, type DiffLine } from "../chat/diff_render.js";

/** Single-letter status badge shown at the right edge of a tree row. */
export type ReviewBadge = "U" | "S" | "M";

export interface ReviewTreeEntry {
  /** Repo-relative path (rename destination for renames). */
  path: string;
  badge: ReviewBadge;
}

export interface ReviewDiffOptions {
  /** Name shown in the file bar when the diff text carries no file header. */
  fileNameFallback?: string;
  /** Explicit file name that overrides the one parsed from the diff text. */
  fileName?: string;
  maxLines?: number;
  wordDiff?: boolean;
  hideWhitespace?: boolean;
  splitView?: boolean;
  wrap?: boolean;
  collapsed?: boolean;
  truncatedNotice?: (hidden: number) => string;
  /** Empty-state markup used when the diff yields no renderable line. */
  emptyHtml?: string;
}

let splitGroupSeq = 0;

function make<K extends keyof HTMLElementTagNameMap>(tag: K, cls?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  return node;
}

function iconImg(src: string, cls: string): HTMLImageElement {
  const img = document.createElement("img");
  img.src = src;
  img.className = cls;
  img.alt = "";
  img.width = 14;
  img.height = 14;
  return img;
}

/* ── File tree ─────────────────────────────────────────────────────── */

/**
 * Build the review file tree (`rv-tree-*`). Rows carry `data-path` so the
 * panel's single delegated click handler can load a file; no listener is
 * bound here.
 */
export function buildReviewTreeEl(entries: ReviewTreeEntry[], activePath?: string): HTMLElement {
  const root = make("div", "rv-tree-root");
  if (entries.length === 0) return root;
  const groups = new Map<string, ReviewTreeEntry[]>();
  for (const e of entries) {
    const dir = e.path.includes("/") ? e.path.split("/")[0] : "(root)";
    const list = groups.get(dir);
    if (list) list.push(e);
    else groups.set(dir, [e]);
  }
  for (const [dir, items] of groups) {
    const group = make("div", "rv-tree-group");
    const folder = make("div", "rv-tree-folder");
    folder.append(iconImg(getFolderIcon(dir, true), "rv-tree-folder-icon"), make("span"));
    (folder.lastElementChild as HTMLElement).textContent = dir;
    group.append(folder);
    for (const item of items) {
      const row = make("div", "rv-tree-file" + (item.path === activePath ? " rv-tree-file--active" : ""));
      row.dataset.path = item.path;
      row.append(iconImg(getFileIcon(item.path), "rv-tree-file-icon"));
      const name = make("span", "rv-tree-name");
      name.textContent = item.path.split("/").pop() || item.path;
      row.append(name);
      const badge = make("span", "rv-tree-badge rv-badge--" + BADGE_TONE[item.badge]);
      badge.textContent = item.badge;
      row.append(badge);
      group.append(row);
    }
    root.append(group);
  }
  return root;
}

const BADGE_TONE: Record<ReviewBadge, string> = {
  U: "untracked",
  S: "staged",
  M: "unstaged",
};

/* ── Diff board ────────────────────────────────────────────────────── */

/** Build one diff row (`rv-row`): sticky line-number gutter + code cell. */
function rowEl(kind: DiffLine["kind"], text: string, ln: number, opts: ReviewDiffOptions): HTMLElement {
  const wsOnly = opts.hideWhitespace && text.trim() === "";
  const row = make("div", `rv-row rv-row-${kind}${wsOnly ? " rv-row-ws" : ""}`);
  const num = make("span", "rv-ln");
  num.textContent = ln > 0 ? String(ln) : "";
  const code = make("span", "rv-code");
  if (opts.wordDiff) {
    // Whole-line emphasis, same contract as the chat diff renderer.
    const mark = document.createElement(kind === "add" ? "ins" : "del");
    mark.textContent = text || " ";
    code.appendChild(mark);
  } else {
    code.textContent = text || " ";
  }
  row.append(num, code);
  return row;
}

function noticeRowEl(cls: string, text: string): HTMLElement {
  const row = make("div", `rv-row ${cls}`);
  row.append(make("span", "rv-ln"), make("span", "rv-code"));
  (row.lastElementChild as HTMLElement).textContent = text;
  return row;
}

/** File bar (`rv-file-head`): icon + path + +/- counters. */
function fileHeadEl(label: string, adds: number, dels: number): HTMLElement {
  const head = make("div", "rv-file-head");
  const icon = make("span", "rv-file-icon");
  icon.appendChild(iconImg(getFileIcon(label), "rv-file-icon-img"));
  const name = make("span", "rv-file-name");
  name.textContent = label;
  name.title = label;
  const stats = make("span", "rv-file-stats");
  const add = make("span", "rv-stat-add");
  add.textContent = `+${adds}`;
  const del = make("span", "rv-stat-del");
  del.textContent = `-${dels}`;
  stats.append(add, del);
  head.append(icon, name, stats);
  return head;
}

/**
 * Render `diffText` into `host` as the review diff board.
 *
 * `host` must be the `.si-review-diff` scroll pane. Returns `false` when the
 * text yields nothing to render (caller decides on an empty state); when
 * `opts.emptyHtml` is set the host already shows it in that case.
 */
export function mountReviewDiff(host: HTMLElement, diffText: string, opts: ReviewDiffOptions = {}): boolean {
  host.classList.toggle("rv-wrap", !!opts.wrap && !opts.splitView);
  host.classList.toggle("rv-split", !!opts.splitView);
  host.classList.toggle("rv-collapsed", !!opts.collapsed);

  const parsed = parseDiff(diffText, opts.maxLines);
  const label = opts.fileName || parsed.fileName || opts.fileNameFallback || "";
  const lines = parsed.lines.filter((l) => l.kind !== "hunk" && l.kind !== "meta");

  // The pane is a persistent element whose scroll offsets survive content
  // swaps. A new diff (another file, another toggle state) must always open
  // at its top-left corner — otherwise it inherits the previous file's
  // horizontal/vertical offset and the sticky gutter/bar appear to clip the
  // leading characters of every line.
  const resetScroll = () => {
    host.scrollTop = 0;
    host.scrollLeft = 0;
  };

  let adds = 0;
  let dels = 0;
  for (const l of lines) {
    if (l.kind === "add") adds++;
    else if (l.kind === "del") dels++;
  }

  if (lines.length === 0 && !parsed.renamed) {
    if (opts.emptyHtml) host.innerHTML = opts.emptyHtml;
    else host.replaceChildren();
    resetScroll();
    return false;
  }

  const file = make("div", "rv-file");
  file.append(fileHeadEl(label, adds, dels));

  // Rename/copy notice has no side; it spans the block above either body.
  if (parsed.renamed) {
    file.append(noticeRowEl("rv-row-rename", `${parsed.renamed.from} → ${parsed.renamed.to}`));
  }

  const noticeText = parsed.truncated > 0
    ? (opts.truncatedNotice ? opts.truncatedNotice(parsed.truncated) : t("diff.truncated", { count: parsed.truncated }))
    : "";

  if (opts.splitView) {
    buildSplitColumns(file, lines, opts, noticeText);
  } else {
    buildInlineBody(file, lines, opts, noticeText);
  }

  host.replaceChildren(file);
  resetScroll();
  return true;
}

/** Inline single-column body: one row per parsed line, hunk gaps included. */
function buildInlineBody(file: HTMLElement, lines: DiffLine[], opts: ReviewDiffOptions, noticeText: string): void {
  const body = make("div", "rv-file-body");
  let prevNew = 0;
  let prevOld = 0;
  for (const dl of lines) {
    const gap = dl.kind === "add" || dl.kind === "ctx"
      ? (dl.ln > 0 && prevNew > 0 && dl.ln > prevNew + 1 ? dl.ln - prevNew - 1 : 0)
      : (dl.oldLn > 0 && prevOld > 0 && dl.oldLn > prevOld + 1 ? dl.oldLn - prevOld - 1 : 0);
    if (gap > 0) {
      body.append(noticeRowEl("rv-row-gap", t("sessionInner.reviewSkippedLines", { n: gap })));
    }
    body.append(rowEl(dl.kind, dl.text, dl.kind === "del" ? 0 : dl.ln, opts));
    if (dl.ln > 0) prevNew = dl.ln;
    if (dl.oldLn > 0) prevOld = dl.oldLn;
  }
  if (noticeText) body.append(noticeRowEl("rv-row-truncated", noticeText));
  file.append(body);
}

/**
 * Split two-column body: old on the left, new on the right. Each side is a
 * `.diff-split-scroll-side` so the shared `setupSplitViewScrollSync` keeps
 * both sides aligned.
 */
function buildSplitColumns(file: HTMLElement, lines: DiffLine[], opts: ReviewDiffOptions, noticeText: string): void {
  const wrap = make("div", "rv-split-wrap");
  const group = `rv-${++splitGroupSeq}`;
  const left = make("div", "rv-split-side diff-split-scroll-side");
  left.dataset.side = "left";
  left.dataset.splitGroup = group;
  const right = make("div", "rv-split-side diff-split-scroll-side");
  right.dataset.side = "right";
  right.dataset.splitGroup = group;

  let delQueue: DiffLine[] = [];
  let addQueue: DiffLine[] = [];
  const blank = () => rowEl("ctx", " ", 0, { ...opts, wordDiff: false, hideWhitespace: false });
  const flush = () => {
    const n = Math.max(delQueue.length, addQueue.length);
    for (let i = 0; i < n; i++) {
      const d = delQueue[i];
      const a = addQueue[i];
      left.append(d ? rowEl("del", d.text, d.oldLn, opts) : blank());
      right.append(a ? rowEl("add", a.text, a.ln, opts) : blank());
    }
    delQueue = [];
    addQueue = [];
  };

  for (const dl of lines) {
    if (dl.kind === "del") delQueue.push(dl);
    else if (dl.kind === "add") addQueue.push(dl);
    else {
      flush();
      left.append(rowEl("ctx", dl.text, dl.oldLn, opts));
      right.append(rowEl("ctx", dl.text, dl.ln, opts));
    }
  }
  flush();
  if (noticeText) {
    const tr = noticeRowEl("rv-row-truncated", noticeText);
    left.append(tr);
    right.append(tr.cloneNode(true) as HTMLElement);
  }
  wrap.append(left, right);
  file.append(wrap);
}