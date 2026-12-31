/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
 * The Encre Agent project belongs to the Dunimd Team.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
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
 * Review panel two-pane view layer: Diff cards and changed-file directory.
 * Rebuilt from scratch on imperative DOM nodes (`createElement` + `textContent`)
 * so diff text can never be mis-parsed as HTML.
 *
 * Layout contract (`styles/180-editor-review.css`):
 * - `.si-review-diff` is the ONE vertical scroll container (`overflow-y: auto`,
 *   `overflow-x: hidden`, uniform 10px padding). Cards (`.rv-card`) are fixed
 *   `width: 100%` shells with `overflow: clip`, so card frames never shift and
 *   never overflow horizontally.
 * - Line numbers and code are NOT coupled via `position: sticky`. In standard
 *   (non-wrap) mode each card body has a fixed `.rv-gutter` column beside a
 *   horizontally scrolling `.rv-code-scroll` column; both are built from the
 *   SAME row array and every gutter cell and code line is a fixed 20px box.
 *   Vertical scrolling moves the whole card in `.si-review-diff`, so numbers
 *   and code can never drift apart, while horizontal scrolling touches only
 *   `.rv-code-scroll` (zero `wheel` handlers, 100% native scrolling).
 * - Wrap mode uses plain flex rows (`.rv-wrow`) with static number cells since
 *   wrapped text never scrolls horizontally. Split mode uses paired columns.
 */

import { getFileIcon, getFolderIcon } from "../features/files.js";
import { t } from "../features/i18n.js";
import { parseDiff, type DiffLine } from "../chat/diff_render.js";

export type ReviewBadge = "U" | "S" | "M" | "A" | "D" | "R";

export type ReviewSection = "staged" | "changes";

export type ReviewRowAction = "stage" | "unstage" | "discard";

export interface ReviewTreeEntry {
  path: string;
  badge: ReviewBadge;
  /** Source-control section ("staged" / "changes"). Omitted by the artifact
   *  ("changes in this conversation") view, which has no sections. */
  section?: ReviewSection;
  /** Explicit row actions; defaults derive from the section (staged →
   *  unstage/discard, changes → stage/discard). */
  actions?: ReviewRowAction[];
}

export interface ReviewTreeOptions {
  /** VS Code "View as Tree": nest files under collapsible folders. */
  viewAsTree?: boolean;
  /** Section keys currently collapsed (staged / changes). */
  collapsed?: Partial<Record<ReviewSection, boolean>>;
}

export interface ReviewDiffOptions {
  fileNameFallback?: string;
  fileName?: string;
  maxLines?: number;
  wordDiff?: boolean;
  hideWhitespace?: boolean;
  splitView?: boolean;
  wrap?: boolean;
  collapsed?: boolean;
  truncatedNotice?: (hidden: number) => string;
  emptyHtml?: string;
}

function el<K extends keyof HTMLElementTagNameMap>(tag: K, cls?: string, text?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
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

/** Lucide placeholder (`<i data-lucide="...">`) hydrated later by the host
 *  panel's single `lucide.createIcons({ root })` pass. */
function lucidePlaceholder(name: string, cls = "lucide lucide-xs"): HTMLElement {
  const i = document.createElement("i");
  i.setAttribute("data-lucide", name);
  i.className = cls;
  return i;
}

/* ── Source-control changes pane (VS Code "Source Control" layout) ─── */

const BADGE_TONE: Record<ReviewBadge, string> = {
  U: "untracked",
  S: "staged",
  M: "unstaged",
  A: "staged",
  D: "danger",
  R: "staged",
};

const ROW_ACTION_ICON: Record<ReviewRowAction, string> = {
  stage: "plus",
  unstage: "minus",
  discard: "rotate-ccw",
};

const ROW_ACTION_LABEL: Record<ReviewRowAction, string> = {
  stage: "sessionInner.reviewStageFile",
  unstage: "sessionInner.reviewUnstageFile",
  discard: "sessionInner.reviewDiscardFile",
};

const SECTION_ORDER: ReviewSection[] = ["staged", "changes"];

const SECTION_TITLE_KEY: Record<ReviewSection, string> = {
  staged: "sessionInner.reviewStagedChanges",
  changes: "sessionInner.reviewChangesSection",
};

interface SectionActionDef {
  act: "stage-all" | "unstage-all" | "discard-all";
  icon: string;
  labelKey: string;
}

const SECTION_ACTIONS: Record<ReviewSection, SectionActionDef[]> = {
  staged: [
    { act: "unstage-all", icon: "minus", labelKey: "sessionInner.reviewUnstageAll" },
    { act: "discard-all", icon: "rotate-ccw", labelKey: "sessionInner.reviewDiscardAll" },
  ],
  changes: [
    { act: "stage-all", icon: "plus", labelKey: "sessionInner.reviewStageAll" },
    { act: "discard-all", icon: "rotate-ccw", labelKey: "sessionInner.reviewDiscardAll" },
  ],
};

function rowActionBtn(act: ReviewRowAction, path: string, section: ReviewSection | undefined): HTMLButtonElement {
  const btn = el("button", "rv-row-act") as HTMLButtonElement;
  btn.type = "button";
  btn.dataset.act = act;
  btn.dataset.path = path;
  if (section) btn.dataset.section = section;
  btn.dataset.tooltip = t(ROW_ACTION_LABEL[act]);
  btn.appendChild(lucidePlaceholder(ROW_ACTION_ICON[act]));
  return btn;
}

/** One file row: icon + basename + dim parent dir + status letter + hover
 *  actions. Still carries `.rv-tree-file` and `data-path` — the host panel's
 *  delegated click handler opens the diff (or runs a `.rv-row-act` action). */
function fileRow(item: ReviewTreeEntry, activePath?: string): HTMLElement {
  const active = item.path === activePath;
  const acts: ReviewRowAction[] = item.actions
    ?? (item.section === "staged" ? ["unstage", "discard"] : item.section === "changes" ? ["stage", "discard"] : []);
  const row = el("div", "rv-tree-file" + (active ? " rv-tree-file--active" : "") + (acts.length ? " rv-tree-file--acts" : ""));
  row.dataset.path = item.path;
  if (item.section) row.dataset.section = item.section;
  row.dataset.tooltip = item.path;
  const slash = item.path.lastIndexOf("/");
  const name = slash >= 0 ? item.path.slice(slash + 1) : item.path;
  const dir = slash >= 0 ? item.path.slice(0, slash) : "";
  row.append(iconImg(getFileIcon(item.path), "rv-tree-file-icon"), el("span", "rv-tree-name", name));
  if (dir) row.append(el("span", "rv-tree-path", dir));
  const tail = el("span", "rv-tree-tail");
  tail.appendChild(el("span", `rv-tree-badge rv-badge--${BADGE_TONE[item.badge]}`, item.badge));
  if (acts.length) {
    const box = el("span", "rv-tree-acts");
    for (const act of acts) box.appendChild(rowActionBtn(act, item.path, item.section));
    tail.appendChild(box);
  }
  row.appendChild(tail);
  return row;
}

function buildFlatList(entries: ReviewTreeEntry[], activePath?: string): HTMLElement {
  const list = el("div", "rv-tree-nodes");
  for (const item of entries.slice().sort((a, b) => a.path.localeCompare(b.path))) {
    list.appendChild(fileRow(item, activePath));
  }
  return list;
}

interface DirNode {
  dirs: Map<string, DirNode>;
  files: ReviewTreeEntry[];
}

function countTreeFiles(node: DirNode): number {
  let n = node.files.length;
  for (const child of node.dirs.values()) n += countTreeFiles(child);
  return n;
}

/** Nested-folder view (VS Code "View as Tree"): every folder row toggles its
 *  child `.rv-tree-nodes` via `.rv-tree-dir--collapsed`. */
function buildTreeView(entries: ReviewTreeEntry[], activePath?: string): HTMLElement {
  const root: DirNode = { dirs: new Map(), files: [] };
  for (const item of entries) {
    const parts = item.path.split("/");
    let node = root;
    for (let i = 0; i < parts.length - 1; i++) {
      let child = node.dirs.get(parts[i]);
      if (!child) {
        child = { dirs: new Map(), files: [] };
        node.dirs.set(parts[i], child);
      }
      node = child;
    }
    node.files.push(item);
  }
  const renderNode = (node: DirNode, depth: number, prefix: string): HTMLElement => {
    const frag = el("div", "rv-tree-nodes");
    for (const name of [...node.dirs.keys()].sort((a, b) => a.localeCompare(b))) {
      const child = node.dirs.get(name)!;
      const rel = prefix ? `${prefix}/${name}` : name;
      const wrap = el("div", "rv-tree-dir");
      wrap.dataset.dir = rel;
      const folder = el("div", "rv-tree-folder");
      folder.dataset.dir = rel;
      folder.style.paddingInlineStart = `${6 + depth * 8}px`;
      folder.append(
        lucidePlaceholder("chevron-down", "lucide lucide-xs rv-tree-folder-chevron"),
        iconImg(getFolderIcon(rel, true), "rv-tree-folder-icon"),
        el("span", "rv-tree-folder-name", name),
        el("span", "rv-tree-folder-count", String(countTreeFiles(child))),
      );
      wrap.append(folder, renderNode(child, depth + 1, rel));
      frag.appendChild(wrap);
    }
    for (const item of node.files.slice().sort((a, b) => a.path.localeCompare(b.path))) {
      const row = fileRow(item, activePath);
      row.style.paddingInlineStart = `${16 + depth * 8}px`;
      frag.appendChild(row);
    }
    return frag;
  };
  return renderNode(root, 0, "");
}

function buildSection(
  section: ReviewSection,
  entries: ReviewTreeEntry[],
  activePath: string | undefined,
  options: ReviewTreeOptions,
): HTMLElement {
  const sec = el("div", "rv-sec" + (options.collapsed?.[section] ? " rv-sec--collapsed" : ""));
  sec.dataset.section = section;
  const head = el("div", "rv-sec-head");
  head.dataset.sectionToggle = section;
  head.append(
    lucidePlaceholder("chevron-down", "lucide lucide-xs rv-sec-chevron"),
    el("span", "rv-sec-title", t(SECTION_TITLE_KEY[section])),
    el("span", "rv-sec-count", String(entries.length)),
  );
  const acts = el("span", "rv-sec-acts");
  for (const def of SECTION_ACTIONS[section]) {
    const btn = el("button", "rv-row-act rv-sec-act") as HTMLButtonElement;
    btn.type = "button";
    btn.dataset.act = def.act;
    btn.dataset.section = section;
    btn.dataset.tooltip = t(def.labelKey);
    btn.appendChild(lucidePlaceholder(def.icon));
    acts.appendChild(btn);
  }
  head.appendChild(acts);
  sec.appendChild(head);
  const body = options.viewAsTree ? buildTreeView(entries, activePath) : buildFlatList(entries, activePath);
  body.classList.add("rv-sec-body");
  sec.appendChild(body);
  return sec;
}

/**
 * Build the changed-file pane (`rv-tree-*`).
 * - Entries carrying `section` render the VS Code Source Control layout:
 *   collapsible "Staged Changes" and "Changes" sections with header actions
 *   (stage all / unstage all / discard all) and per-row hover actions.
 * - Entries without `section` (artifact view) render one plain list.
 * - `options.viewAsTree` switches between the flat list and nested folders.
 * File rows carry `data-path` and `rv-tree-file` (active: `rv-tree-file--active`);
 * every click is handled by the host panel's single delegated listener.
 */
export function buildReviewTreeEl(
  entries: ReviewTreeEntry[],
  activePath?: string,
  options: ReviewTreeOptions = {},
): HTMLElement {
  const root = el("div", "rv-tree-root");
  const hasSections = entries.some((e) => e.section);
  if (!hasSections) {
    root.appendChild(options.viewAsTree ? buildTreeView(entries, activePath) : buildFlatList(entries, activePath));
    return root;
  }
  for (const section of SECTION_ORDER) {
    const items = entries.filter((e) => e.section === section);
    if (!items.length) continue;
    root.appendChild(buildSection(section, items, activePath, options));
  }
  return root;
}

/* ── Diff pane ─────────────────────────────────────────────────────── */

interface InlineRow {
  kind: "ctx" | "add" | "del" | "note";
  text: string;
  ln: number;
  tone?: "add" | "del";
  notice?: boolean;
  /** Token segments `[text, changed]` for word-level diff; absent on plain lines. */
  segs?: Array<[string, boolean]>;
}

function toneClass(row: { kind: string; tone?: string }): string {
  if (row.kind === "add" || row.tone === "add") return " rv-tone-add";
  if (row.kind === "del" || row.tone === "del") return " rv-tone-del";
  return "";
}

function fillCode(target: HTMLElement, kind: string, text: string, opts: ReviewDiffOptions, segs?: Array<[string, boolean]>): void {
  const value = text || " ";
  if (!opts.wordDiff || (kind !== "del" && kind !== "add")) {
    target.textContent = value;
    return;
  }
  const parts = segs ?? [[value, true]];
  for (const [part, changed] of parts) {
    if (!part) continue;
    if (!changed) target.appendChild(document.createTextNode(part));
    else {
      const mark = document.createElement(kind === "del" ? "del" : "ins");
      mark.textContent = part;
      target.appendChild(mark);
    }
  }
  if (!target.childNodes.length) target.textContent = value;
}

/** Compare two paired deleted/added lines and isolate only the changed token spans. */
function pairWordSegments(a: string, b: string): { delSegs: Array<[string, boolean]>; addSegs: Array<[string, boolean]> } {
  const ta = a.match(/\s+|[\p{L}\p{N}_]+|[^\s\p{L}\p{N}_]/gu) ?? [];
  const tb = b.match(/\s+|[\p{L}\p{N}_]+|[^\s\p{L}\p{N}_]/gu) ?? [];
  let prefix = 0;
  while (prefix < ta.length && prefix < tb.length && ta[prefix] === tb[prefix]) prefix++;
  let suffix = 0;
  while (suffix < ta.length - prefix && suffix < tb.length - prefix && ta[ta.length - 1 - suffix] === tb[tb.length - 1 - suffix]) suffix++;
  const segs = (tokens: string[]): Array<[string, boolean]> => {
    const out: Array<[string, boolean]> = [];
    const before = tokens.slice(0, prefix).join("");
    const mid = tokens.slice(prefix, tokens.length - suffix).join("");
    const after = suffix > 0 ? tokens.slice(tokens.length - suffix).join("") : "";
    if (before) out.push([before, false]);
    if (mid) out.push([mid, true]);
    if (after) out.push([after, false]);
    return out;
  };
  return { delSegs: segs(ta), addSegs: segs(tb) };
}

function cardHead(label: string, adds: number, dels: number): HTMLElement {
  const head = el("div", "rv-card-head");
  const iconBox = el("span", "rv-card-icon");
  iconBox.appendChild(iconImg(getFileIcon(label), "rv-card-icon-img"));
  const name = el("span", "rv-card-name", label);
  name.title = label;
  const stats = el("span", "rv-card-stats");
  stats.append(el("span", "rv-stat-add", `+${adds}`), el("span", "rv-stat-del", `-${dels}`));
  head.append(iconBox, name, stats);
  return head;
}

function buildInlineRows(lines: DiffLine[], noticeText: string, wordDiff = false): InlineRow[] {
  const out: InlineRow[] = [];
  let prevNew = 0;
  let prevOld = 0;
  for (const dl of lines) {
    const gap = dl.kind === "add" || dl.kind === "ctx"
      ? (dl.ln > 0 && prevNew > 0 && dl.ln > prevNew + 1 ? dl.ln - prevNew - 1 : 0)
      : (dl.oldLn > 0 && prevOld > 0 && dl.oldLn > prevOld + 1 ? dl.oldLn - prevOld - 1 : 0);
    if (gap > 0) {
      out.push({ kind: "note", text: t("sessionInner.reviewSkippedLines", { n: gap }), ln: 0, notice: true });
    }
    out.push({
      kind: dl.kind === "add" ? "add" : dl.kind === "del" ? "del" : "ctx",
      text: dl.text,
      ln: dl.kind === "del" ? 0 : dl.ln,
    });
    if (dl.ln > 0) prevNew = dl.ln;
    if (dl.oldLn > 0) prevOld = dl.oldLn;
  }
  if (wordDiff) {
    let i = 0;
    while (i < out.length) {
      if (out[i].kind !== "del") { i++; continue; }
      let dEnd = i;
      while (dEnd < out.length && out[dEnd].kind === "del") dEnd++;
      let aEnd = dEnd;
      while (aEnd < out.length && out[aEnd].kind === "add") aEnd++;
      const dCount = dEnd - i;
      const aCount = aEnd - dEnd;
      for (let k = 0; k < Math.max(dCount, aCount); k++) {
        const dRow = k < dCount ? out[i + k] : undefined;
        const aRow = k < aCount ? out[dEnd + k] : undefined;
        if (dRow && aRow) {
          const { delSegs, addSegs } = pairWordSegments(dRow.text, aRow.text);
          dRow.segs = delSegs;
          aRow.segs = addSegs;
        } else if (dRow) dRow.segs = [[dRow.text, true]];
        else if (aRow) aRow.segs = [[aRow.text, true]];
      }
      i = aEnd;
    }
  }
  if (noticeText) out.push({ kind: "note", text: noticeText, ln: 0, notice: true });
  return out;
}

/** Standard body: fixed number gutter beside one horizontally scrolling code column. */
function buildStandardBody(card: HTMLElement, rows: InlineRow[], opts: ReviewDiffOptions): void {
  const body = el("div", "rv-card-body rv-inline");
  const gutter = el("div", "rv-gutter");
  const scroll = el("div", "rv-code-scroll");
  const inner = el("div", "rv-code-inner");

  for (const r of rows) {
    const g = el("div", `rv-gnum${toneClass(r)}${r.notice ? " rv-gnum-note" : ""}`, r.ln > 0 ? String(r.ln) : "");
    const line = el("div", `rv-cline rv-code${toneClass(r)}${r.notice ? " rv-cline-note" : ""}`);
    if (r.notice) {
      line.textContent = r.text;
    } else {
      const clean = opts.hideWhitespace && r.text.trim() === "" ? "" : r.text;
      fillCode(line, r.kind, clean, opts, r.segs);
      if (opts.hideWhitespace && r.text.trim() === "") line.classList.add("rv-ws-dim");
    }
    gutter.appendChild(g);
    inner.appendChild(line);
  }
  scroll.appendChild(inner);
  body.append(gutter, scroll);
  card.appendChild(body);
}

/** Wrap body: ordinary flex rows (no horizontal scrolling, so static numbers align). */
function buildWrapBody(card: HTMLElement, rows: InlineRow[], opts: ReviewDiffOptions): void {
  const body = el("div", "rv-card-body rv-wrap-body");
  for (const r of rows) {
    const row = el("div", `rv-wrow${toneClass(r)}`);
    const num = el("span", "rv-wln", r.ln > 0 ? String(r.ln) : "");
    const code = el("span", `rv-wcode rv-code${r.notice ? " rv-wcode-note" : ""}`);
    if (r.notice) code.textContent = r.text;
    else fillCode(code, r.kind, opts.hideWhitespace && r.text.trim() === "" ? "" : r.text, opts, r.segs);
    row.append(num, code);
    body.appendChild(row);
  }
  card.appendChild(body);
}

function buildSplitRow(kind: string, text: string, ln: number, opts: ReviewDiffOptions, notice = false): HTMLElement {
  const row = el("div", `rv-srow${toneClass({ kind })}${notice ? " rv-srow-note" : ""}`);
  const num = el("span", "rv-sln", ln > 0 ? String(ln) : "");
  const code = el("span", "rv-scode rv-code");
  if (notice) code.textContent = text;
  else fillCode(code, kind, text || " ", { ...opts, wordDiff: false });
  row.append(num, code);
  return row;
}

/** Two-column diff body; paired columns keep identical row sequences for sync. */
function buildSplitBody(card: HTMLElement, lines: DiffLine[], opts: ReviewDiffOptions, noticeText: string): void {
  const wrap = el("div", "rv-split");
  const group = `rv-${Date.now().toString(36)}-${Math.floor(Math.random() * 1e6).toString(36)}`;
  const makeSide = (side: "left" | "right"): HTMLElement => {
    const s = el("div", "rv-split-side diff-split-scroll-side");
    s.dataset.side = side;
    s.dataset.splitGroup = group;
    return s;
  };
  const left = makeSide("left");
  const right = makeSide("right");

  let dels: DiffLine[] = [];
  let adds: DiffLine[] = [];
  const flush = () => {
    const n = Math.max(dels.length, adds.length);
    for (let i = 0; i < n; i++) {
      const d = dels[i];
      const a = adds[i];
      left.appendChild(d ? buildSplitRow("del", d.text, d.oldLn, opts) : buildSplitRow("ctx", "", 0, opts));
      right.appendChild(a ? buildSplitRow("add", a.text, a.ln, opts) : buildSplitRow("ctx", "", 0, opts));
    }
    dels = [];
    adds = [];
  };

  for (const dl of lines) {
    if (dl.kind === "del") dels.push(dl);
    else if (dl.kind === "add") adds.push(dl);
    else {
      flush();
      left.appendChild(buildSplitRow("ctx", dl.text, dl.oldLn, opts));
      right.appendChild(buildSplitRow("ctx", dl.text, dl.ln, opts));
    }
  }
  flush();
  if (noticeText) {
    left.appendChild(buildSplitRow("note", noticeText, 0, opts, true));
    right.appendChild(buildSplitRow("note", noticeText, 0, opts, true));
  }
  wrap.append(left, right);
  card.appendChild(wrap);
}

/**
 * Render `diffText` into `host` (`.si-review-diff`). Returns `false` when
 * nothing renderable was produced (host receives `opts.emptyHtml` if given).
 */
export function mountReviewDiff(host: HTMLElement, diffText: string, opts: ReviewDiffOptions = {}): boolean {
  const wrapMode = !!opts.wrap && !opts.splitView;
  host.classList.toggle("rv-wrap", wrapMode);
  host.classList.toggle("rv-collapsed", !!opts.collapsed);

  const parsed = parseDiff(diffText, opts.maxLines);
  const label = opts.fileName || parsed.fileName || opts.fileNameFallback || "";
  const lines = parsed.lines.filter((l) => l.kind !== "hunk" && l.kind !== "meta");
  const noticeText = parsed.truncated > 0
    ? (opts.truncatedNotice ? opts.truncatedNotice(parsed.truncated) : t("diff.truncated", { count: parsed.truncated }))
    : "";

  host.scrollTop = 0;
  host.scrollLeft = 0;

  if (lines.length === 0 && !parsed.renamed) {
    if (opts.emptyHtml) host.innerHTML = opts.emptyHtml;
    else host.replaceChildren();
    return false;
  }

  let adds = 0;
  let dels = 0;
  for (const l of lines) {
    if (l.kind === "add") adds++;
    else if (l.kind === "del") dels++;
  }

  const card = el("div", "rv-card");
  card.appendChild(cardHead(label, adds, dels));
  if (parsed.renamed) {
    card.appendChild(el("div", "rv-rename", `${parsed.renamed.from} → ${parsed.renamed.to}`));
  }

  if (opts.splitView) {
    buildSplitBody(card, lines, opts, noticeText);
  } else {
    const rows = buildInlineRows(lines, noticeText, opts.wordDiff);
    if (wrapMode) buildWrapBody(card, rows, opts);
    else buildStandardBody(card, rows, opts);
  }

  host.replaceChildren(card);
  // Reset inner horizontal offsets to left origin as well.
  host.querySelectorAll<HTMLElement>(".rv-code-scroll, .rv-split-side").forEach((s) => {
    s.scrollLeft = 0;
    s.scrollTop = 0;
  });
  return true;
}
