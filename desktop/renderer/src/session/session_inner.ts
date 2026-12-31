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
 * Session-inner sidebar.
 *
 * The resizable right-hand sidebar shown inside a session: a draggable tab bar
 * hosting an info/summary panel plus dynamically-opened panels (terminal,
 * code editor, file review, agent, …), each with its own embedded xterm
 * terminal instances. Panel widths use the shared resizable sash system and
 * the unified scoped layout store.
 */

import { getState, subscribe, addAttachments, showToast, openRoutedLink, isEnabled, restoreMessages } from "../core/state.js";
import { isDataLoading } from "../core/data-load.js";
import { scheduleRender } from "../core/render_scheduler.js";
import { guardHtml, safeCreateIcons } from "../core/ui_boundary.js";
import { renderPluginSlot, PLUGIN_SLOTS } from "../plugin_sdk/slots.js";
import { runScheduledRenderNow } from "../core/render_scheduler.js";
import { registerSurface, unregisterSurface } from "../core/scope.js";
import type { ArtifactItem, AttachmentMeta, ReferenceItem, TeamRecord, ToolCallState } from "../core/types.js";
import { fetchDirectoryEntries, getFileIcon, getFolderIcon, attachFilePaths, attachTextContent } from "../features/files.js";
import { formatTimestamp } from "../core/format.js";
import { terminalIconDataUri } from "../ui/icons.js";
import { applyTabTooltip, baseName } from "../ui/tab-tooltip.js";
import { t, onLocaleChange, getIntlLocale } from "../features/i18n.js";
import { EALoader } from "../features/ealoader.js";
import { send } from "../core/ws.js";
import { setRequestedSessionId } from "../core/stream.js";
import { getMonaco, monacoLang, registerEditor, unregisterEditor } from "../features/monaco.js";
import { Dialog } from "../ui/dialog.js";
import {
  beginHtml5DragVisual,
  beginPointerDragVisual,
  bindResizeSash,
  finishDragVisual,
  hideDragOverlay,
  layoutStorageKey,
  moveDragVisual,
  playReflowEntries,
  readLayoutSize,
  readLayoutString,
  setDropIndicator,
  showDragOverlay,
  writeLayoutSize,
  writeLayoutString,
} from "../ui/drag.js";

// Heavy on-demand libraries (xterm, xlsx, mammoth, pptx-to-html) are loaded
// dynamically at first use so they never block startup parsing of bundle.js:
//   - xterm            -> setupTerminalPanel()  (terminal tabs)
//   - mammoth / xlsx / pptx-to-html -> office_viewer.ts (office preview tabs)
import { setupSplitViewScrollSync, expandDiffToFullFile, unquoteGitPath } from "../chat/diff_render.js";
import { buildReviewTreeEl, mountReviewDiff, type ReviewBadge, type ReviewSection, type ReviewTreeEntry } from "./review_view.js";
import { showAnchoredDropdown, showContextMenu, hideContextMenu, renderContextMenuItems, type ContextMenuItemSpec } from "../ui/context-menu.js";
import { pluginMenuSpecs } from "../features/plugin_contributions.js";
import { BrowserView } from "../features/browser.js";
import { getDefaultHomepage } from "../features/browser.js";
import { MarkdownPreviewView } from "../chat/markdown_preview.js";
import { MediaViewer } from "../chat/media-viewer.js";
import { isSubappView, mountSubappView, subappTabIcon } from "../features/subapp.js";
import { animateWidthPanelState, hideAnimated, removeAnimated, showAnimated } from "../ui/animate.js";
import { FloatingDock } from "../ui/floating-dock.js";
import { showSelectionActionBarFor } from "../ui/selection-action-bar.js";
import { refreshDocks } from "../features/pending-dock.js";
import { escapeText } from "../core/text.js";
import { isChatContentVisible } from "../core/scope.js";
import { parseJson, tryParseJson } from "../core/json.js";
import { CONNECTOR_ICON, emptyCenter, emptyState, emptySub, emptyTitle, loadingCenter, lucideIcon, siPanel, statusDot, spinnerHtml, subagentGlyph } from "../ui/primitives.js";
import { collectTeamMembers, renderTeamMemberRecordRows, renderTeamViewImpl, teamHasTaskRecord, teamStatusLabel } from "../chat/chat_team_view.js";
import { mountOfficeViewer } from "./office_viewer.js";

/** True in the Encre Agent Desktop Subwindow (ESD). That window has no session
 *  and no chat, so everything here that is scoped to a session (tab-state
 *  swapping, sidebar visibility) must stay out of its way. */
function inChildWindow(): boolean {
  return document.body.classList.contains("child-mode");
}

/** Definition of a sidebar tab. */
export interface TabDef {
  id: string;            /** unique instance ID: "terminal-1", "browser-1", "editor", "review" */
  type: string;          /** panel type: "terminal" | "editor" | "review" | "browser" | "markdown" */
  label: string;         /** display label shown in the tab bar */
  closable: boolean;
  shellPath?: string;    /** for terminal tabs */
  shellArgs?: string[];  /** for terminal tabs */
  startUrl?: string;     /** for browser tabs */
  favicon?: string;      /** for browser tabs: favicon URL from the page */
  content?: string;      /** for markdown tabs: initial markdown content */
  title?: string;        /** for markdown tabs: preview title */
  filePath?: string;     /** for editor/markdown tabs: file path */
  line?: number;         /** for code tabs: 1-based line to reveal on open */
  mediaType?: string;    /** for media tabs: "image" | "video" (when path has no known ext) */
  state?: string;        /** status light: "running" | "awaiting_approval" | "permission" | "done" | "" */
  defLabel?: boolean;    /** label is the built-in translated default — re-translated on locale change */
}

/** One user-configurable tile of the home board.  The whole board (content,
 *  position, per-tile size, visibility) is edited on the drag-and-drop
 *  preview board in Settings → Assist Panels and persisted as the
 *  `assist_tiles` setting. */
export interface AssistTileCfg {
  id: string;            // "terminal" | "editor" | "review" | "browser" | "custom-*"
  icon: string;          // lucide icon name
  label: string;         // display name
  size: "s" | "w" | "h" | "m"; // size bucket ("s" = 1×1, "w" = 2×1, "h" = 1×2, "m" = 2×2); used when no explicit span is set
  w?: number;            // explicit column span (1..3) — wins over `size` when set
  h?: number;            // explicit row span (1..3) — wins over `size` when set
  page?: number;         // board page the pinned `cell` refers to (0 = first)
  cell?: number;         // explicit top-left cell (0..8) on its page; absent = auto-packed
  hidden?: boolean;      // hidden tiles stay configured but leave the board
  anchor?: boolean;      // page sentinel: reserves a (possibly empty) page in the pager; never occupies a cell
  action?: "url" | "plugin" | "command"; // custom-tile binding: open a URL / a plugin settings page / send a prompt
  target?: string;       // binding payload: the URL, the plugin settings panel id (`plugin-…`), or the prompt text
  defLabel?: boolean;    // label is the built-in translated default — re-resolved from the active locale
  defIcon?: boolean;     // icon is the shipped built-in glyph — re-resolved from the shipped set
}

/** The four built-in launcher ids.  They keep their real panel actions; any
 *  other id is a custom (plugin-shaped) tile that has no panel behind it yet. */
export const DEFAULT_TILE_IDS: readonly string[] = ["terminal", "editor", "review", "browser"];

/** Every shipped translation of the built-in tile names, plus names they used
 *  before (e.g. review's former 「审查」/「審查」).  Saved boards store labels as
 *  plain text, so without this a default tile would freeze the language (or an
 *  old name) it was saved in while the tab bar re-translates.  Any label found
 *  here is treated as "still the built-in default" and re-resolved from the
 *  active locale; only a real user rename is kept verbatim. */
const BUILTIN_TILE_DEFAULT_LABELS: Record<string, readonly string[]> = {
  terminal: ["Terminal", "终端", "終端機", "ターミナル", "터미널", "الطرفية", "טרמינל"],
  editor: [
    "Explorer", "文件资源管理器", "檔案總管", "Explorador", "Gezgin",
    "エクスプローラー", "탐색기", "مستكشف الملفات", "סייר",
  ],
  review: [
    "Review", "审阅", "審閱", "审查", "審查", "Revisión", "Revisão", "İnceleme",
    "レビュー", "검토", "المراجعة", "סקירה",
  ],
  browser: [
    "Browser", "浏览器", "瀏覽器", "Navegador", "Tarayıcı",
    "ブラウザ", "브라우저", "المتصفح", "דפדפן",
  ],
};

/** Whether `label` is a shipped (or retired) built-in default name for tile `id`. */
export function isBuiltinTileDefaultLabel(id: string, label: string): boolean {
  return (BUILTIN_TILE_DEFAULT_LABELS[id] ?? []).includes(label.trim());
}

/** Every shipped (or retired) default glyph of the built-in tiles.  Saved
 *  boards store the icon name verbatim, so without this a restyled built-in
 *  would keep painting the glyph it was saved with.  Any icon found here is
 *  treated as "still the shipped default" and re-resolved from
 *  `defaultHomeTiles()`; only a real user pick is kept verbatim. */
const BUILTIN_TILE_DEFAULT_ICONS: Record<string, readonly string[]> = {
  terminal: ["terminal"],
  editor: ["folder"],
  review: ["git-compare-arrows", "file-diff"],
  browser: ["globe"],
};

/** Whether `icon` is a shipped (or retired) built-in default glyph for tile `id`. */
export function isBuiltinTileDefaultIcon(id: string, icon: string): boolean {
  return (BUILTIN_TILE_DEFAULT_ICONS[id] ?? []).includes(icon.trim());
}

/** Icon palette offered by the tile editor.  Lucide names only — every entry
 *  must exist in the bundled icon set. */
export const ASSIST_TILE_ICONS: readonly string[] = [
  "terminal", "files", "file-diff", "globe", "puzzle", "layout-dashboard",
  "folder", "settings", "cpu", "search", "star", "music", "video", "image",
  "calendar", "clock", "calculator", "book-open", "message-circle", "mail",
  "camera", "gamepad-2",
];

/** The shipped board: four standard launchers in a 2×2 square. */
export function defaultHomeTiles(): AssistTileCfg[] {
  return [
    { id: "terminal", icon: "terminal", label: t("sessionInner.tabTerminal"), size: "s", defLabel: true, defIcon: true },
    { id: "editor", icon: "folder", label: t("sessionInner.tabEditor"), size: "s", defLabel: true, defIcon: true },
    { id: "review", icon: "file-diff", label: t("sessionInner.tabReview"), size: "s", defLabel: true, defIcon: true },
    { id: "browser", icon: "globe", label: t("sessionInner.tabBrowser"), size: "s", defLabel: true, defIcon: true },
  ];
}

/** Persisted `assist_tiles` payload.  Built-in tiles still using their shipped
 *  name or glyph store an empty value so the board always follows the active
 *  locale / shipped icon set (and later restyles) instead of freezing today's
 *  translation or glyph into config. */
export function serializeAssistTiles(cfg: AssistTileCfg[]): string {
  return JSON.stringify(cfg.map((tl) => {
    if (!DEFAULT_TILE_IDS.includes(tl.id)) return tl;
    const out = { ...tl };
    if (tl.defLabel) out.label = "";
    if (tl.defIcon) out.icon = "";
    return out;
  }));
}

/** Parse the user-configured board from the `assist_tiles` setting (a JSON
 *  array).  Any malformed entry is dropped; an empty / broken value falls
 *  back to the defaults — the board must never render blank because of one
 *  bad write. */
export function parseAssistTiles(raw: unknown): AssistTileCfg[] {
  if (typeof raw !== "string" || raw.trim() === "") return defaultHomeTiles();
  const arr: unknown = tryParseJson<unknown>(raw);
  if (!Array.isArray(arr)) return defaultHomeTiles();
  const out: AssistTileCfg[] = [];
  // A real rename wins; a built-in tile still carrying its shipped name (in
  // any locale, or a retired one) is re-resolved from the active locale so a
  // saved board can never disagree with its tab label.
  const defaults = defaultHomeTiles();
  for (const it of arr) {
    if (!it || typeof it !== "object") continue;
    const o = it as Record<string, unknown>;
    const id = typeof o.id === "string" ? o.id.trim() : "";
    if (id === "") continue;
    const builtin = defaults.find((d) => d.id === id);
    const savedLabel = typeof o.label === "string" ? o.label.trim() : "";
    // Built-in tile whose saved name is empty or a shipped/retired default:
    // it was never renamed, so it follows the active locale like its tab.
    const builtinDefault = builtin !== undefined && (
      savedLabel === "" || isBuiltinTileDefaultLabel(id, savedLabel)
    );
    const savedIcon = typeof o.icon === "string" ? o.icon.trim() : "";
    const builtinIconDefault = builtin !== undefined && (
      savedIcon === "" || isBuiltinTileDefaultIcon(id, savedIcon)
    );
    out.push({
      id,
      icon: builtin && builtinIconDefault ? builtin.icon : savedIcon || (builtin ? builtin.icon : "files"),
      label: builtin && builtinDefault ? builtin.label : savedLabel,
      defLabel: builtinDefault || undefined,
      defIcon: builtinIconDefault || undefined,
      size: o.size === "w" || o.size === "h" || o.size === "m" ? o.size : "s",
      w: typeof o.w === "number" && Number.isInteger(o.w) && o.w >= 1 && o.w <= 3 ? o.w : undefined,
      h: typeof o.h === "number" && Number.isInteger(o.h) && o.h >= 1 && o.h <= 3 ? o.h : undefined,
      page: typeof o.page === "number" && Number.isInteger(o.page) && o.page >= 0 ? o.page : undefined,
      cell: typeof o.cell === "number" && Number.isInteger(o.cell) && o.cell >= 0 && o.cell <= 8 ? o.cell : undefined,
      hidden: o.hidden === true,
      anchor: o.anchor === true,
      action: o.action === "url" || o.action === "plugin" || o.action === "command" ? o.action : undefined,
      target: typeof o.target === "string" && o.target.trim() !== "" ? o.target.trim() : undefined,
    });
  }
  return out.length > 0 ? out : defaultHomeTiles();
}

/** Geometric placement of one tile on the home board.  `w` / `h` are the
 *  column / row spans (1..3), `page` the board page the tile sits on. */
export interface PlacedTile {
  tile: AssistTileCfg;
  r: number;
  c: number;
  w: number;
  h: number;
  page: number;
}

/** Lay the visible tiles out onto free 3×3 board pages.
 *
 *  A tile's saved `page` + `cell` wins when that slot is still free (page 0
 *  when a tile stored no page), the rest fill top-left first
 *  page by page (each tile claims its whole shape — any rectangle up to the
 *  full 3×3 page), and whatever does not fit opens the next page.
 *  `includeHidden` (the settings preview board) treats hidden tiles as visible
 *  so the manager can show them greyed out on the slot they will retake when
 *  re-enabled.
 *  Page-anchor sentinels (`anchor: true`) never occupy a grid cell and never
 *  appear in `placed`; they only extend `pages` so an explicitly created
 *  empty page survives layout and persistence. */
export function layoutHomeTiles(tiles: AssistTileCfg[], opts?: { includeHidden?: boolean }): { placed: PlacedTile[]; pages: number } {
  const visible = opts?.includeHidden ? tiles.slice() : tiles.filter((tl) => !tl.hidden);
  const shape = (tl: AssistTileCfg): { w: number; h: number } => {
    // Explicit spans win — every shape from 1×1 up to 3×3 is allowed.  The
    // `size` bucket is consulted only when no explicit span was saved.
    if (tl.w != null && tl.h != null) return { w: Math.min(3, Math.max(1, tl.w)), h: Math.min(3, Math.max(1, tl.h)) };
    return tl.size === "m" ? { w: 2, h: 2 } : tl.size === "w" ? { w: 2, h: 1 } : tl.size === "h" ? { w: 1, h: 2 } : { w: 1, h: 1 };
  };
  const placed: PlacedTile[] = [];
  const grids: boolean[][] = [];
  const gridOf = (pg: number): boolean[] => {
    while (grids.length <= pg) grids.push(new Array<boolean>(9).fill(false));
    return grids[pg];
  };
  const fitsAt = (start: number, w: number, h: number, grid: boolean[]): boolean => {
    if (Math.floor(start / 3) + h > 3 || (start % 3) + w > 3) return false;
    for (let i = 0; i < h; i++) {
      for (let j = 0; j < w; j++) {
        if (grid[start + i * 3 + j]) return false;
      }
    }
    return true;
  };
  const greedy = (w: number, h: number, grid: boolean[]): number => {
    for (let i = 0; i < 9; i++) {
      if (fitsAt(i, w, h, grid)) return i;
    }
    return -1;
  };
  for (const tl of visible) {
    // Page anchors reserve a page in the pager but never occupy a cell.
    if (tl.anchor) continue;
    const sh = shape(tl);
    let at = -1;
    let pg = 0;
    if (tl.cell != null) {
      // Explicit slot on the tile's own page.
      pg = Math.max(0, Math.floor(tl.page ?? 0));
      if (fitsAt(tl.cell, sh.w, sh.h, gridOf(pg))) at = tl.cell;
    }
    if (at === -1) {
      // Auto-pack: first free spot page by page, then a fresh page.
      pg = 0;
      while (pg < grids.length && (at = greedy(sh.w, sh.h, grids[pg])) === -1) pg++;
      if (at === -1) at = greedy(sh.w, sh.h, gridOf(pg));
    }
    if (at === -1) continue; // unreachable: every shape fits an empty 3×3 page
    for (let i = 0; i < sh.h; i++) {
      for (let j = 0; j < sh.w; j++) gridOf(pg)[at + i * 3 + j] = true;
    }
    placed.push({ tile: tl, r: Math.floor(at / 3), c: at % 3, w: sh.w, h: sh.h, page: pg });
  }
  // Total page count: what the tiles occupy, widened by any page anchor
  // (an explicitly created empty page) so it survives restarts.
  const pages = Math.max(
    1,
    ...placed.map((p) => p.page + 1),
    ...visible.filter((tl) => tl.anchor).map((tl) => Math.max(0, Math.floor(tl.page ?? 0)) + 1),
  );
  return { placed, pages };
}

const TABS_STORAGE_KEY = "session-sidebar-tabs";
/** Legacy pre-scope keys migrated once into the unified layout store. */
const LEGACY_SIDEBAR_WIDTH_KEY = "session-sidebar-width";
const LEGACY_REVIEW_TREE_WIDTH_KEY = "review-tree-width";
const LEGACY_GLOBAL_FULLSCREEN_KEY = "encre-layout:inner-sidebar-fullscreen";
type LayoutScope = "global" | "workspace" | "session";
/** Obsolete unscoped floating-dock keys; per-scope keys are canonical now. */
const LEGACY_GLOBAL_FLOAT_CHAT_KEYS = [
  "encre-layout:float-chat-width",
  "encre-layout:float-chat-height",
  "encre-layout:float-chat-side",
  "encre-layout:float-chat-open",
];

function _loadTabs(): TabDef[] {
  try {
    const raw = localStorage.getItem(TABS_STORAGE_KEY);
    if (raw) return parseJson<TabDef[]>(raw, []);
  } catch {}
  return [];
}
function _saveTabs(tabs: TabDef[]): void {
  try { localStorage.setItem(TABS_STORAGE_KEY, JSON.stringify(tabs.map(t => ({id: t.id, type: t.type, label: t.label, closable: t.closable, defLabel: t.defLabel === true})))); } catch {}
}

// ── Settings → panel option helpers (see Settings "Assist" panel) ────────────
function _settingBool(key: string, fallback: boolean): boolean {
  const v = getState().settings[key];
  if (v === undefined || v === null) return fallback;
  return isEnabled(v);
}
function _settingInt(key: string, fallback: number, min: number, max: number): number {
  const v = getState().settings[key];
  const n = typeof v === "number" ? v : parseInt(String(v ?? ""), 10);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, n));
}
function _settingNum(key: string, fallback: number, min: number, max: number): number {
  const v = getState().settings[key];
  const n = typeof v === "number" ? v : parseFloat(String(v ?? ""));
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, n));
}
function _settingStr(key: string, fallback: string): string {
  const v = getState().settings[key];
  return typeof v === "string" && v.trim() !== "" ? v : fallback;
}

/** Terminal font stacks the settings panel can pin the grid to.  Every entry
 *  ends in the generic `monospace`, so an uninstalled family degrades to the
 *  system monospace rather than to the proportional UI font. */
const TERMINAL_FONT_STACKS: Record<string, string> = {
  default: '"Cascadia Code", "JetBrains Mono", "Fira Code", "Cascadia Mono", Consolas, monospace',
  cascadia: '"Cascadia Code", "Cascadia Mono", Consolas, monospace',
  jetbrains: '"JetBrains Mono", "Cascadia Mono", Consolas, monospace',
  firacode: '"Fira Code", "Cascadia Mono", Consolas, monospace',
  sourcecode: '"Source Code Pro", "Cascadia Mono", Consolas, monospace',
  consolas: "Consolas, monospace",
  menlo: "Menlo, Monaco, monospace",
  courier: '"Courier New", monospace',
};
function terminalFontFamily(): string {
  return TERMINAL_FONT_STACKS[_settingStr("terminal_font_family", "default")] || TERMINAL_FONT_STACKS.default;
}
/** xterm's cursor enums are closed sets: a stale or hand-edited config value
 *  would be ignored by the renderer, so each one falls back to the documented
 *  default instead of reaching `term.options`. */
function terminalCursorStyle(): "block" | "underline" | "bar" {
  const v = _settingStr("terminal_cursor_style", "bar");
  return v === "block" || v === "underline" ? v : "bar";
}
function terminalCursorInactiveStyle(): "outline" | "block" | "bar" | "underline" | "none" {
  const v = _settingStr("terminal_cursor_inactive", "outline");
  return v === "outline" || v === "block" || v === "bar" || v === "underline" || v === "none" ? v : "outline";
}

/** The one place Settings → Assist → Editor is turned into Monaco options.
 *  Both view creation and the live re-apply go through it, so no option can
 *  end up read-at-creation-only. */
function editorViewOptions(): Record<string, unknown> {
  return {
    fontSize: _settingInt("editor_font_size", 13, 9, 32),
    wordWrap: _settingBool("editor_word_wrap", false) ? "on" : "off",
    minimap: { enabled: _settingBool("editor_minimap", false) },
    lineNumbers: _settingBool("editor_line_numbers", true) ? "on" : "off",
    tabSize: _settingInt("editor_tab_size", 4, 2, 8),
    detectIndentation: _settingBool("editor_detect_indentation", true),
    renderWhitespace: editorRenderWhitespace(),
    cursorBlink: _settingBool("editor_cursor_blink", true) ? "smooth" : "solid",
    fontLigatures: _settingBool("editor_font_ligatures", false),
    stickyScroll: { enabled: _settingBool("editor_sticky_scroll", true) },
    tabIndent: editorTabIndent(),
    insertSpaces: _settingBool("editor_use_spaces", true),
    wordWrapColumn: _settingInt("editor_word_wrap_column", 80, 20, 200),
    folding: _settingBool("editor_folding", true),
    glyphMargin: _settingBool("editor_glyph_margin", false),
    formatOnPaste: _settingBool("editor_format_on_paste", false),
    // Never auto-popup completion candidates: inline code suggestions are
    // not part of the product.
    quickSuggestions: false,
    rulers: _settingBool("editor_rulers", true) ? [120] : [],
    cursorStyle: editorCursorStyle(),
    cursorBlinking: editorCursorBlinking(),
    // Slim, app-consistent scrollbars: 4px like the global ::-webkit-scrollbar,
    // no overlays/shadows; the thumb colours come from the encre-* theme
    // definitions in monaco.ts.  The overview ruler strip is dropped so the
    // gutter edge matches the rest of the app.
    scrollbar: {
      verticalScrollbarSize: 4,
      horizontalScrollbarSize: 4,
      useShadows: false,
    },
    overviewRulerLanes: 0,
    // These files are frequently Chinese source: a full-width comma or colon
    // is ordinary prose, not an ambiguous character.  With the default on,
    // Monaco frames every one of them, which reads as yellow/red boxes all
    // over the editor.
    unicodeHighlight: {
      ambiguousCharacters: false,
      invisibleCharacters: false,
      nonBasicASCII: false,
    },
  };
}

function editorTabIndent(): "none" | "indent" | "indentOutdent" | "outdent" {
  const v = _settingStr("editor_tab_indent", "indent");
  return v === "none" || v === "indentOutdent" || v === "outdent" ? v : "indent";
}

function editorCursorStyle(): "line" | "underline" | "block" | "line-thin" | "block-outline" | "underline-thin" {
  const v = _settingStr("editor_cursor_style", "line");
  return v === "underline" || v === "block" || v === "line-thin" || v === "block-outline" || v === "underline-thin"
    ? v : "line";
}

function editorCursorBlinking(): "blink" | "smooth" | "phase" | "expand" | "solid" {
  const v = _settingStr("editor_cursor_blinking", "smooth");
  return v === "blink" || v === "phase" || v === "expand" || v === "solid" ? v : "smooth";
}

/** xterm only accepts the two CSS keyword weights; anything else in the
 *  config is a hand-edit and falls back rather than reaching `term.options`. */
function terminalFontWeight(): "normal" | "bold" {
  return _settingStr("terminal_font_weight", "normal") === "bold" ? "bold" : "normal";
}

/** Monaco rejects unknown enum members here, so the stored id is validated
 *  rather than passed through. */
function editorRenderWhitespace(): "none" | "boundary" | "selection" | "all" {
  const v = _settingStr("editor_render_whitespace", "selection");
  return v === "none" || v === "boundary" || v === "all" ? v : "selection";
}

/** Fingerprint of the six Settings-owned review toggles.  The panel compares
 *  it on every settings push so an unrelated write cannot wipe a toggle the
 *  user just flipped in the review action menu. */
function reviewSettingsSig(): string {
  return [
    _settingBool("review_split_view", false),
    _settingBool("review_collapse_unified", false),
    _settingBool("review_wrap", false),
    _settingBool("review_word_diff", false),
    _settingBool("review_hide_whitespace", false),
    _settingBool("review_full_file", true),
  ].join("|");
}

/**
 * Split a porcelain rename/copy source line (`old -> new`) into its two raw
 * path tokens.  Each side keeps git's C-quoting when it has one (a quoted
 * token may itself contain ` -> `), so the separator is located outside the
 * quotes; pass the tokens through `unquoteGitPath` to get real paths.
 */
function splitRenameEntry(rest: string): { old: string; next: string } | null {
  if (rest.startsWith('"')) {
    let i = 1;
    while (i < rest.length) {
      if (rest[i] === "\\") { i += 2; continue; }
      if (rest[i] === '"') break;
      i++;
    }
    const after = rest.slice(i + 1);
    if (!after.startsWith(" -> ")) return null;
    return { old: rest.slice(0, i + 1), next: after.slice(4) };
  }
  const sep = rest.indexOf(" -> ");
  if (sep < 0) return null;
  return { old: rest.slice(0, sep), next: rest.slice(sep + 4) };
}

interface NewTabOption {
  id: string;
  icon: string;
}

const NEW_TAB_OPTIONS: NewTabOption[] = [
  { id: "terminal", icon: "terminal" },
  { id: "editor", icon: "folder" },
  { id: "review", icon: "file-diff" },
  { id: "browser", icon: "globe" },
];

function tabLabel(id: string): string {
  switch (id) {
    case "terminal": return t("sessionInner.tabTerminal");
    case "editor": return t("sessionInner.tabEditor");
    case "review": return t("sessionInner.tabReview");
    case "browser": return t("sessionInner.tabBrowser");
    case "markdown": return t("sessionInner.tabMarkdown");
    case "code": return t("sessionInner.tabCode");
    case "media": return t("sessionInner.tabMedia");
    case "orchestration": return t("sessionInner.tabOrchestration");
    default: return id;
  }
}

/** Every terminal — regardless of the shell behind it (PowerShell, cmd,
 *  WSL, bash) — shares the same Material terminal glyph so tabs, cards
 *  and menus render one consistent icon. */
function termIcon(_shellPath?: string): string {
  return terminalIconDataUri();
}

/** Icon of a built-in launcher as configured on the home board
 *  (`assist_tiles` setting). Tabs and the new-tab menu follow the tile the
 *  user customized, falling back to the shipped glyph when the board never
 *  saved that id. */
function assistTileIcon(id: string, fallback: string): string {
  try {
    const tile = parseAssistTiles(getState().settings.assist_tiles)
      .find((tl) => tl.id === id);
    if (tile && typeof tile.icon === "string" && tile.icon.trim() !== "") return tile.icon;
  } catch { /* malformed setting — shipped glyph */ }
  return fallback;
}

/** Non-file, application-level tab icons (lucide). File-backed tabs
 *  resolve through `getFileIcon()` and are rendered as `<img>` instead. */
function tabIcon(type: string, shellPath?: string): string {
  if (type === "terminal") return termIcon(shellPath);
  if (isSubappView(type)) return subappTabIcon(type);
  switch (type) {
    case "review": return assistTileIcon("review", "file-diff");
    case "browser": return assistTileIcon("browser", "globe");
    case "editor": return assistTileIcon("editor", "folder");
    case "orchestration": return "workflow";
    default: return "square";
  }
}

function getTerminalAllText(term: any): string {
  try {
    const buffer = term.buffer?.active;
    if (!buffer || typeof buffer.length !== "number") return "";
    const lines: string[] = [];
    for (let y = 0; y < buffer.length; y++) {
      const line = buffer.getLine(y);
      if (line && typeof line.translateToString === "function") {
        lines.push(line.translateToString());
      }
    }
    return lines.join("\n");
  } catch { return ""; }
}

/**
 * Manages the session-inner sidebar tabs, panels and embedded terminals.
 */
export class SessionInner {
  private el: HTMLElement;
  private tabBar: HTMLElement;
  private tabList: HTMLElement;
  /** Where the tab list renders: the sidebar's own bar in the main window, the
   *  title-row slot `mountTabList` hands over in the subwindow. */
  private tabStrip: HTMLElement;
  private tabBody: HTMLElement;
  private infoBody!: HTMLElement;
  private tabAddBtn: HTMLButtonElement | null = null;
  private tabFullscreenBtn: HTMLButtonElement | null = null;
  /** Floating conversation layer: shows #main-content as a resizable overlay
   *  over the fullscreen sidebar (bottom-left), reusing the real chat DOM. */
  private floatingDock: FloatingDock | null = null;
  private floatDockBtn: HTMLButtonElement | null = null;
  private tabAddDropdown: HTMLDivElement | null = null;
  private tabAddDocClickHandler: ((e: MouseEvent) => void) | null = null;
  /** True while the inner sidebar occupies the whole content area. */
  private innerSidebarFullscreen = false;
  /** Recomputes the sidebar content's live baseline width when #main-body
   *  resizes (window / app-sidebar changes re-clamp the 50% cap). */
  private _sidebarMetricsObserver: ResizeObserver | null = null;
  private tabs: TabDef[] = [];
  private activeTab: string = "";
  /** Short-lived cache for "size · last modified" strings, keyed by path. */
  private _fileMetaCache = new Map<string, { size: number; mtime: number; at: number } | null>();
  /** Origin → permissions the page asked for, refreshed on a short TTL. */
  private _permCache = new Map<string, { list: Array<{ name: string; granted: boolean }>; at: number }>();
  private _sessionTabs = new Map<string, TabDef[]>();
  private _sessionTerminals = new Map<string, Map<string, Array<{ ptyId: number; term: any; cleanup: () => void; resizeObs: ResizeObserver; applySizing: () => void }>>>();
  private _sessionTermActiveIdx = new Map<string, Map<string, number>>();
  private _sessionBrowsers = new Map<string, Map<string, BrowserView>>();

  private _sessionReviewState = new Map<string, { filter: string; mode: "git" | "artifact"; artifact: ArtifactItem | null; filePending: string | undefined }>();
  /** Key used for storing sidebar tabs: "session:<sid>" or "ws:<path>". */
  private _tabKey = "";
  /** Last session scope observed by the floating dock layout. */
  private _floatingSessionKey = "";
  private _floatViewObserver: MutationObserver | null = null;

  /** Single layout-scope resolver: global chrome, workspace context
   *  (workspace in workspace mode, session otherwise), or strict session. */
  private _scopeKey(level: LayoutScope, sessionIdOverride?: string): string {
    const s = getState();
    if (level === "global") return "";
    if (level === "session") {
      const sid = sessionIdOverride ?? s.sessionId;
      if (sid) return "session:" + sid;
      if (s.activeWorkspace) return "ws:" + s.activeWorkspace;
      return "session:";
    }
    if (s.activeWorkspace) return "ws:" + s.activeWorkspace;
    return "session:" + (sessionIdOverride ?? s.sessionId ?? "");
  }

  /** Build the storage key: session-level in normal mode, workspace-level in ws mode. */
  private _tabStorageKey(): string {
    return this._scopeKey("workspace");
  }

  /** Unified panel-size key for a resizable surface. Every surface goes
   *  through this helper and the shared key builder in ui/drag.ts. */
  private _layoutStorageKey(surface: string, scope: LayoutScope = "workspace", sessionId?: string): string {
    return layoutStorageKey(surface, this._scopeKey(scope, sessionId));
  }

  private _floatChatOpenKey(): string {
    return this._layoutStorageKey("float-chat-open", "session");
  }

  private _readFloatChatOpen(): boolean {
    return readLayoutString(this._floatChatOpenKey(), "0") === "1";
  }

  private _writeFloatChatOpen(open: boolean): void {
    writeLayoutString(this._floatChatOpenKey(), open ? "1" : "0");
  }

  /** React to state changes: swap tab + terminal state on session/workspace
   * switches, and refresh the live info panels when the same session mutates
   * (plan items, artifacts, references, etc.). */
  private _onStateChange(changed?: ReadonlySet<unknown>): void {
    // The subwindow owns no session, so a session/workspace change it happens
    // to hear about must not swap its tab set out from under the open views.
    if (inChildWindow()) return;
    const newKey = this._tabStorageKey();
    if (newKey === this._tabKey) {
      // Workspace mode keeps one ws key across its sessions, so session-scoped
      // floating layout still has to follow the active session id.
      if (this._scopeKey("session") !== this._floatingSessionKey) {
        this.syncFloatingDockForSession();
      }
      // Same session/workspace but state mutated (e.g. plan progress, new
      // artifacts, references). Keep the info panels live without rebuilding
      // the whole tab skeleton.
      if (this.activeTab === "info") {
        // `messages` mutates on every streamed token, but the info panel only
        // derives the tool-call and turn counts from it. Rebuilding six panel
        // strings per token was pure churn (and any real HTML change would
        // swap the DOM and reset its scroll).
        const onlyMessages = !!changed && changed.size === 1 && changed.has("messages");
        if (onlyMessages) {
          const st = getState();
          const last = st.messages[st.messages.length - 1];
          const sig = `${st.messages.length}:${last?.toolCalls?.length ?? 0}`;
          if (sig === this._panelMsgSig) return;
          this._panelMsgSig = sig;
        }
        this.requestRender();
      }
      if (this.tabs.some((tab) => tab.type === "orchestration")) {
        this._refreshTeamPanel();
      }
      return;
    }

    // Save current state to old key. Visibility is not copied here: the
    // persisted `sidebar-visible` value of the outgoing scope was already
    // written by the last open/close/fullscreen transition and programmatic
    // teardown (`cleanupContentArea`) leaves it untouched.
    if (this._tabKey) {
      this._sessionTabs.set(this._tabKey, [...this.tabs]);
      // Deep-copy terminals map so each session gets its own Map instance.
      const termCopy = new Map<string, Array<{ ptyId: number; term: any; cleanup: () => void; resizeObs: ResizeObserver; applySizing: () => void }>>();
      for (const [k, arr] of this.panelTerminals) {
        termCopy.set(k, [...arr]);
      }
      this._sessionTerminals.set(this._tabKey, termCopy);
      this._sessionTermActiveIdx.set(this._tabKey, new Map(this.panelActiveTermIdx));
      const browserCopy = new Map<string, BrowserView>();
      for (const [k, bv] of this.panelBrowsers) {
        browserCopy.set(k, bv);
      }
      this._sessionBrowsers.set(this._tabKey, browserCopy);

      this._sessionReviewState.set(this._tabKey, {
        filter: this._reviewFilter,
        mode: this._reviewMode,
        artifact: this._reviewArtifact,
        filePending: this._reviewFilePending,
      });
    }
    this._tabKey = newKey;
    this.restoreSidebarWidthForScope();

    // Restore terminals for the new key, or create fresh.
    const restoredTerminals = this._sessionTerminals.get(newKey);
    const restoredActiveIdx = this._sessionTermActiveIdx.get(newKey);
    this.panelTerminals = restoredTerminals ?? new Map();
    this.panelActiveTermIdx = restoredActiveIdx ?? new Map();
    const restoredBrowsers = this._sessionBrowsers.get(newKey);
    this.panelBrowsers = restoredBrowsers ?? new Map();

    const savedReview = this._sessionReviewState.get(newKey);
    if (savedReview) {
      this._reviewFilter = savedReview.filter;
      this._reviewMode = savedReview.mode;
      this._reviewArtifact = savedReview.artifact;
      this._reviewFilePending = savedReview.filePending;
    } else {
      const hasWs = !!getState().activeWorkspace;
      this._reviewFilter = hasWs ? "all" : "lastRound";
      this._reviewMode = hasWs ? "git" : "artifact";
      this._reviewArtifact = null;
      this._reviewFilePending = undefined;
    }

    const restored = this._sessionTabs.get(newKey);
    if (restored) {
      this.tabs = restored;
    } else {
      this.tabs = [];
    }
    this.activeTab = this.tabs.length > 0 ? this.tabs[0].id : "";
    // Force panels to re-render so terminal panel reflects restored state.
    this.tabBody.querySelectorAll(".tab-panel").forEach((p) => p.remove());
    // Switching sessions must rebuild the info panel even if its markup
    // coincidentally matches the previous session's cached HTML.
    this._lastInfoHtml = "";
    this._panelMsgSig = "";
    this._teamDetail = null;
    this._teamLeaderOpen = false;
    (window as any).__pendingTeamMemberView = undefined;
    // Re-fetch the new session's Team record: the push listener filters by
    // the CURRENT session id, so without this round trip the Team panel
    // shows the previous session's (or an empty) roster until the tab is
    // reopened.
    this._requestTeamState();
    this.renderTabs();
    refreshDocks();
    // Structural session switch: immediate paint through the scheduler's
    // immediate mode, so there is one paint path and one fault boundary.
    runScheduledRenderNow("right-panel", () => this.render(), 30);
    this.restoreSidebarVisibility();
    this.syncFloatingDockForSession();
  }

  /* tab drag — pointer-driven sorting driven by the shared drag system */
  private dragEl: HTMLElement | null = null;
  private dragIdx: number = -1;
  private dragStartX: number = 0;
  private dragStartY: number = 0;
  private dragSlot: number = -1;
  private _pendingTabSettle: { oldRects: Map<string, DOMRect>; movedId: string } | null = null;
  /** Orange permission-light pulse timers per browser tab id. */
  private _permLightTimers = new Map<string, number>();
  /** Last Team record returned/pushed by the backend, keyed by its session id. */
  private _teamRecord: TeamRecord | null = null;
  private _teamRecordSessionId = "";
  /** Open Team member detail inside the Sub-agents tab (never a conversation
   *  breadcrumb). ``messages === null`` means the transcript is still loading. */
  private _teamDetail: { sessionId: string; name: string; requestId: string; messages: any[] | null; running: boolean } | null = null;
  /** True while the Leader identity profile is open inside the Team tab. */
  private _teamLeaderOpen = false;
  private dragBound = false;
  private wasDragged = false;

  /* width persistence */
  private sidebarWidth = 280;

  /* terminals — each panel can have multiple sub-terminals */
  private panelTerminals = new Map<string, Array<{ ptyId: number; term: any; cleanup: () => void; resizeObs: ResizeObserver; applySizing: () => void }>>();
  private panelActiveTermIdx = new Map<string, number>();
  private panelShellPath = new Map<string, string>();
  private panelShellArgs = new Map<string, string[]>();
  private panelBrowsers = new Map<string, BrowserView>();
  private panelMarkdownPreviews = new Map<string, MarkdownPreviewView>();
  /** Teardowns for the subwindow-only views (legal doc / license / data
   *  center / nebula) — they own listeners, polls and animation frames. */
  private panelSubapps = new Map<string, () => void>();
  private panelCodeEditors = new Map<string, any>();
  /** Tracks which code tabs have unsaved edits (true = dirty). */
  private _dirtyTabs = new Map<string, boolean>();

  /** VSCode-style per-root expansion state for the explorer tree: which
   *  directories each root had expanded, surviving tab close/reopen and
   *  panel rebuilds.  Keyed by root path so workspaces/sessions keep and
   *  restore their own fold state independently. */
  private static _editorExpandState = new Map<string, Set<string>>();
  /** Last rendered info-panel HTML. Lets renderContent() skip DOM rebuilds
   *  when state mutated but the info panel content is unchanged (e.g. every
   *  streaming/status emit while the model answers), so the sidebar does not
   *  visibly flash on every update. */
  private _lastInfoHtml = "";
  /** Coarse message fingerprint for the info panel. `messages` mutates on
   *  every streamed token, but the panel only derives two counts from it, so
   *  a token that changes neither must not rebuild the six panel strings. */
  private _panelMsgSig = "";
  private panelMediaViewers = new Map<string, MediaViewer>();
  private panelOfficeControllers = new Map<string, HTMLElement>();
  private _terminalCounter = 0;
  private _browserCounter = 0;
  private _markdownCounter = 0;
  private _codeCounter = 0;
  private _mediaCounter = 0;
  private _officeCounter = 0;
  private _editorCounter = 0;
  private _availableShells: Array<{ name: string; path: string; args?: string[] }> = [];
  private _shellsLoaded = false;
  /** Current page of the home tile board (pagination kicks in above 9 tiles). */
  private _homePage = 0;
  /** Wheel accumulator for the home board so trackpad micro-scrolls do not
   *  flip one page per event. */
  private _homeWheelAccum = 0;
  /** Last seen `assist_tiles` JSON, used to repaint the board only when the
   *  user actually edits it (Settings → Assist Panels). */
  private _lastTilesRaw: string | null = null;
/**
   * Constructor: resolves DOM nodes, restores width and wires tabs/resize.
   */
  constructor() {
    this.el = document.getElementById("session-inner-sidebar")!;
    this.tabBar = this.el.querySelector(".tab-bar")!;
    this.tabList = document.createElement("div");
    this.tabList.className = "header-tabs";
    this.tabStrip = this.tabBar;
    this.tabBody = this.el.querySelector(".tab-body")!;

    // Start empty — the home page (terminal/editor/review cards) shows.
    this.tabs = [];
    this.activeTab = "";

    // Split width is restored from the active workspace/session layout scope;
    // the hard cap of half the main content area is enforced live by CSS
    // max-width:50% so window resizes re-clamp automatically.
    this.sidebarWidth = 280;
    this.restoreSidebarWidthForScope();
    // Remove the old global fullscreen key; fullscreen belongs to the active
    // session scope only, never to the app defaults / new-task screen.
    try { localStorage.removeItem(LEGACY_GLOBAL_FULLSCREEN_KEY); } catch { /* storage unavailable */ }
    this.innerSidebarFullscreen = this._readStoredFullscreen();
    if (this.innerSidebarFullscreen) this.applyStoredFullscreenShell();
    const mainBody = document.getElementById("main-body");
    if (mainBody && typeof ResizeObserver !== "undefined") {
      this._sidebarMetricsObserver = new ResizeObserver(() => this.syncSidebarBaseWidth());
      this._sidebarMetricsObserver.observe(mainBody);
    }

    subscribe((changed) => this._onStateChange(changed), ["sessionId", "activeWorkspace", "messages", "telemetry", "planItems", "goalModeActive", "artifacts", "references", "branches", "agentState", "reviewCard", "compactEvents", "workflowState"]);
    // Settings → Assist rows save instantly, so the panels that consume them
    // re-read on the same push.  Terminal binds its own; the code editor and
    // the review panel are pushed from here (see the two `_apply*Settings`).
    subscribe(() => {
      this._applyEditorSettings();
      this._applyReviewSettings();
      this._applyHomeTiles();
    }, ["settings"]);
    onLocaleChange(() => {
      this._relabelBuiltinTabs();
      this.syncFullscreenButton();
      this.syncFloatDockButton();
      this.requestRender();
      this._refreshTeamPanel();
    });
    this.renderTabs();
    this.bindAddButton();
    this.bindFullscreenButton();
    this.bindFloatingDock();
    this.bindResize();

    // Auto-open sidebar + browser tab when the model uses the browser tool.
    // A manual user collapse is respected: the webview keeps running while
    // the sidebar is transform-hidden, so the tool works without reopening
    // the panel — only the user restores it by hand.
    window.addEventListener("browser-tool-call", () => {
      if (!this.isUserSidebarCollapsed() && this.isSidebarHidden()) {
        this.openSidebar();
      }
      // Only create a browser tab if none exists yet, so the model
      // operates the same webview across multiple tool calls
      const existingBrowser = this.tabs.find(t => t.type === "browser");
      if (!existingBrowser) {
        this.createTab("browser");
      }
    });

    // Team roster pushes: reply to get_team and live change broadcasts, keyed by
    // the session the frame belongs to. No polling — the backend pushes a new
    // snapshot the moment team.json changes.
    window.addEventListener("encre:team-state", (ev: Event) => {
      const detail = (ev as CustomEvent).detail as { session_id?: string; team?: TeamRecord | null } | undefined;
      if (!detail) return;
      const sid = String(detail.session_id || "");
      if (!sid || sid !== getState().sessionId) return;
      this._teamRecordSessionId = sid;
      this._teamRecord = detail.team || null;
      this._refreshTeamPanel();
    });

    window.addEventListener("info-html-open", ((e: CustomEvent) => {
      const { url } = e.detail;
      if (!url) return;
      // Ensure sidebar is visible
      if (this.isSidebarHidden()) this.openSidebar();
      // Reuse existing browser tab or create one
      const existing = this.tabs.find(t => t.type === "browser");
      if (existing) {
        this.activateTab(existing.id);
        const bv = this.panelBrowsers.get(existing.id);
        if (bv) bv.navigate(url);
      } else {
        this.createTab("browser", { startUrl: url });
      }
    }) as EventListener);

    // Open a media file from a chat media viewer (info tool card) as a
    // sidebar media preview tab — same primitive the file tree uses.
    window.addEventListener("media-open-preview", ((e: CustomEvent) => {
      const { type, src } = e.detail as { type?: string; src?: string };
      if (!src) return;
      const filePath = src.replace(/^local:\/\/\//, "").replace(/^local:\/\//, "").replace(/^file:\/\/\//, "").replace(/^file:\/\//, "");
      if (/^https?:/i.test(filePath)) return;
      if (this.isSidebarHidden()) this.openSidebar();
      const existing = this.tabs.find(t => t.type === "media" && t.filePath === filePath);
      if (existing) {
        this.activateTab(existing.id);
        return;
      }
      const name = filePath.split(/[/\\]/).pop() || filePath;
      this.createTab("media", { title: name, filePath, mediaType: type === "video" ? "video" : "image" });
    }) as EventListener);
  }

  /** Re-renders the active tab's content (reactive to state/locale). */
  /** Coalesced paint through the shared scheduler (one per frame). */
  public requestRender(): void {
    scheduleRender("right-panel", () => this.render(), 30);
  }

  render(): void {
    if (this.tabs.length === 0) {
      this.renderHomePage();
    }
    if (this.activeTab === "info") this.renderContent();
    const agentPanel = this.tabBody.querySelector('.tab-panel[data-panel="agent"]') as HTMLElement | null;
    if (agentPanel) {
      this.renderAgentPanel(agentPanel);
    }
    this._refreshTeamPanel();
  }

  renderForce(): void {
    // When re-opening the sidebar, the .tab-panel elements were removed from
    // DOM by resetToDefaultTabs. Re-render tab state so panels come back.
    if (this.tabs.length === 0) {
      this.renderHomePage();
    } else {
      // Re-bind events and let renderTabs recreate panels.
      this.renderTabs();
    }
    if (this.activeTab === "info") this.renderContent();
    const agentPanel = this.tabBody.querySelector('.tab-panel[data-panel="agent"]') as HTMLElement | null;
    if (agentPanel) {
      this.renderAgentPanel(agentPanel);
    }
    this._refreshTeamPanel();
  }

  private _refreshTeamPanel(): void {
    const open = this._teamDetail;
    if (open && open.running && open.requestId === "" && this._teamDetailNeedsReload(open)) {
      this._requestTeamMemberDetail(open.sessionId, open.name);
      return;
    }
    const panel = this.tabBody.querySelector('.tab-panel[data-panel="orchestration"]') as any;
    panel?._siRefreshOrchestration?.();
  }

  private _teamForCurrentSession(): TeamRecord | null {
    return this._teamRecordSessionId === getState().sessionId ? this._teamRecord : null;
  }

  private _requestTeamState(): void {
    const sid = getState().sessionId;
    if (!sid) return;
    void send({ type: "get_team", session_id: sid });
  }

  private _teamDetailNeedsReload(open: { sessionId: string }): boolean {
    const team = this._teamForCurrentSession();
    if (!team) return false;
    const row = collectTeamMembers(getState().messages, team).find((r) => r.sessionId === open.sessionId);
    return row?.status === "completed" || row?.status === "failed";
  }

  /** Open one Team row inside the Sub-agents tab. The leader row opens its
   *  identity profile; member rows open their persisted transcript. A still-
   *  running member has no persisted transcript yet, so wait for the
   *  completion push instead of issuing a resume that could be mistaken for a
   *  normal session load. */
  private _openTeamMemberDetail(sessionId: string, name: string, status: string, isLeader: boolean): void {
    if (isLeader) {
      this._teamDetail = null;
      this._teamLeaderOpen = true;
      (window as any).__pendingTeamMemberView = undefined;
      this._refreshTeamPanel();
      return;
    }
    this._teamLeaderOpen = false;
    if (status === "running") {
      this._teamDetail = { sessionId, name, requestId: "", messages: null, running: true };
      (window as any).__pendingTeamMemberView = undefined;
      this._refreshTeamPanel();
      return;
    }
    this._requestTeamMemberDetail(sessionId, name);
  }

  /** Open one Team member's transcript inside the Sub-agents tab. */
  private _requestTeamMemberDetail(sessionId: string, name: string): void {
    const requestId = crypto.randomUUID();
    this._teamDetail = { sessionId, name, requestId, messages: null, running: false };
    (window as any).__pendingTeamMemberView = {
      sessionId,
      requestId,
      onReady: (raw: unknown, state: unknown) => {
        const cur = this._teamDetail;
        if (!cur || cur.requestId !== requestId) return;
        cur.messages = Array.isArray(raw) ? raw : [];
        cur.running = String(state || "") === "running";
        this._refreshTeamPanel();
      },
    };
    setRequestedSessionId(sessionId, requestId, false);
    void send({ type: "resume", session_id: sessionId, request_id: requestId });
    this._refreshTeamPanel();
  }

  private _renderTeamMemberDetail(root: HTMLElement): void {
    const d = this._teamDetail;
    if (!d) return;
    root.classList.remove("team-panel-root--roster");
    root.classList.add("team-panel-root--detail");
    const rootLabel = this.esc(t("sessionInner.tabOrchestration"));
    root.innerHTML =
      `<div class="automation-detail active team-detail">` +
        `<div class="automation-detail-bar">` +
          `<div class="automation-detail-breadcrumb">` +
            `<button class="session-crumb session-crumb-root" type="button">${rootLabel}</button>` +
            `<span class="session-crumb-sep">/</span>` +
            `<span class="session-crumb-current">${this.esc(d.name)}</span>` +
          `</div>` +
        `</div>` +
        `<div class="automation-detail-scroll">` +
          `<div class="automation-detail-content chat-view team-detail-content"></div>` +
        `</div>` +
      `</div>`;
    root.querySelector(".session-crumb-root")?.addEventListener("click", () => {
      this._teamDetail = null;
      this._teamLeaderOpen = false;
      (window as any).__pendingTeamMemberView = undefined;
      this._refreshTeamPanel();
    });
    const content = root.querySelector(".team-detail-content") as HTMLElement | null;
    if (!content) return;
    if (d.messages === null) {
      content.innerHTML = `<div class="automation-detail-loader">${spinnerHtml()}</div>`;
      return;
    }
    if (d.messages.length === 0) {
      content.innerHTML = emptyState("message-square", t("automation.noMessages"));
      return;
    }
    (window as any).__renderSubAgentInto?.(content, restoreMessages(d.messages), d.running);
  }

  private _renderTeamLeaderProfile(root: HTMLElement): void {
    root.classList.remove("team-panel-root--roster");
    root.classList.add("team-panel-root--detail");
    const team = this._teamForCurrentSession();
    const rows = collectTeamMembers(getState().messages, team);
    const leader = rows.find((r) => r.isLeader);
    const status = leader?.status || "idle";
    const role = leader?.name || "General";
    const members = team?.members || [];
    const membersCount = String(members.length);
    const teamId = String(team?.id || "—");
    const rootLabel = this.esc(t("sessionInner.tabOrchestration"));
    const title = this.esc(t("chat.orchestrationLeader"));
    const statusDotCls =
      status === "running" ? "status-dot--active"
        : status === "completed" ? "status-dot--done"
          : status === "failed" ? "status-dot--attention" : "";
    const statusHtml = `${statusDot(statusDotCls)}<span>${this.esc(teamStatusLabel(status))}</span>`;
    const timeText = (raw?: string): string => {
      if (!raw) return "—";
      const d = new Date(raw);
      return Number.isNaN(d.getTime()) ? raw : d.toLocaleString();
    };
    const fields: Array<[string, string]> = [
      [t("sessionInner.teamLeaderRole"), this.esc(role)],
      [t("sessionInner.teamLeaderStatus"), statusHtml],
      [t("sessionInner.teamLeaderMembers"), this.esc(membersCount)],
      [t("sessionInner.teamLeaderTeamId"), this.esc(teamId)],
      [t("sessionInner.teamLeaderCreated"), this.esc(timeText(team?.created_at))],
      [t("sessionInner.teamLeaderUpdated"), this.esc(timeText(team?.updated_at))],
      [t("sessionInner.teamLeaderWorkspace"), this.esc(String(team?.workspace || "—"))],
    ];
    const lastTask = String(team?.last_task || "").trim();
    const taskBlock = lastTask
      ? `<div class="team-leader-task">` +
          `<span class="team-leader-label">${this.esc(t("sessionInner.teamLeaderLastTask"))}</span>` +
          `<span class="team-leader-task-text">${this.esc(lastTask)}</span>` +
        `</div>`
      : "";
    const memberRows = renderTeamMemberRecordRows(team);
    const membersSection = memberRows
      ? `<div class="team-members-list team-members-list--profile">${memberRows}</div>`
      : teamHasTaskRecord(team)
        ? `<div class="team-leader-empty-info">${this.esc(t("sessionInner.teamLeaderHandledDirectly"))}</div>`
        : `<div class="team-members-empty team-members-empty--inline">${emptyState("layers", t("sessionInner.teamNoDelegatedWork"))}</div>`;
    root.innerHTML =
      `<div class="automation-detail active team-detail">` +
        `<div class="automation-detail-bar">` +
          `<div class="automation-detail-breadcrumb">` +
            `<button class="session-crumb session-crumb-root" type="button">${rootLabel}</button>` +
            `<span class="session-crumb-sep">/</span>` +
            `<span class="session-crumb-current">${title}</span>` +
          `</div>` +
        `</div>` +
        `<div class="automation-detail-scroll">` +
          `<div class="automation-detail-content chat-view team-detail-content">` +
            `<div class="team-leader-profile">` +
              `<div class="team-leader-profile-head">` +
                `<span class="team-member-icon team-member-icon--${status} team-leader-avatar">${subagentGlyph()}</span>` +
                `<div class="team-leader-profile-title-wrap">` +
                  `<div class="team-leader-profile-title">${title}</div>` +
                `</div>` +
              `</div>` +
              `<div class="team-leader-fields">` +
                fields.map(([label, value]) =>
                  `<div class="team-leader-field">` +
                    `<span class="team-leader-label">${this.esc(label)}</span>` +
                    `<span class="team-leader-value">${value}</span>` +
                  `</div>`,
                ).join("") +
              `</div>` +
              taskBlock +
              `<div class="team-leader-members">` +
                `<div class="team-leader-members-title">${this.esc(t("sessionInner.teamLeaderMembers"))}</div>` +
                membersSection +
              `</div>` +
            `</div>` +
            `</div>` +
          `</div>` +
        `</div>` +
      `</div>`;
    root.querySelector(".session-crumb-root")?.addEventListener("click", () => {
      this._teamLeaderOpen = false;
      this._refreshTeamPanel();
    });
    root.querySelectorAll<HTMLElement>("[data-team-member-record]").forEach((el) => {
      el.onclick = () => {
        const sid = el.dataset.teamMemberRecord || "";
        if (sid) {
          this._openTeamMemberDetail(sid, el.dataset.teamName || "Agent", (el.dataset.teamStatus || "completed"), false);
        }
      };
    });
  }

  private _renderTeamPanel(root: HTMLElement): void {
    if (this._teamLeaderOpen) {
      this._renderTeamLeaderProfile(root);
      return;
    }
    if (this._teamDetail) {
      this._renderTeamMemberDetail(root);
      return;
    }
    renderTeamViewImpl(
      root,
      getState().messages,
      this._teamForCurrentSession(),
      (sessionId, name, status, isLeader) => this._openTeamMemberDetail(sessionId, name, status, isLeader),
    );
  }

  /* ── Tab Management ─────────────────────────────────────────────── */

  /** Serialised tab rendering: concurrent triggers (state subscription,
   *  poller, user actions, createTab) would otherwise interleave panel builds —
   *  double setup for the same panel and late `.active` writes leave the
   *  visible panel out of sync with the tab highlight (the "sometimes stuck
   *  on the wrong container" symptom).  Calls are chained: each
   *  renderTabs() waits for the previous one to finish. */
  private _tabsGate: Promise<void> = Promise.resolve();
  private async renderTabs(): Promise<void> {
    const run = this._tabsGate.then(() => this._doRenderTabs());
    this._tabsGate = run.then(
      () => undefined,
      () => undefined,
    );
    return run;
  }

  private async _doRenderTabs(): Promise<void> {
    this.tabList.innerHTML = this.tabs.map((tab, i) => {
      const activeCls = tab.id === this.activeTab ? " active" : "";
      const isDirty = (tab.type === "code" || tab.type === "office") && !!this._dirtyTabs.get(tab.id);
      let iconHtml: string;
      if (tab.type === "browser" && tab.favicon) {
        iconHtml = `<img class="tab-favicon" src="${this.esc(tab.favicon)}" alt="" onerror="this.style.display='none';this.nextElementSibling.style.display=''"/>${lucideIcon("globe", "lucide lucide-sm", "flex-shrink:0;display:none")}`;
      } else if (tab.type === "terminal") {
        iconHtml = `<img src="${termIcon(tab.shellPath)}" class="icon" style="width:14px;height:14px;flex-shrink:0">`;
      } else if (tab.filePath) {
        iconHtml = `<img src="${getFileIcon(baseName(tab.filePath) || tab.label)}" class="icon" style="width:14px;height:14px;flex-shrink:0">`;
      } else if (tab.type === "orchestration") {
        // Same sub-agent glyph as the chat agent strip.
        iconHtml = `<span class="tab-agent-mark">${subagentGlyph()}</span>`;
      } else {
        iconHtml = `${lucideIcon(tabIcon(tab.type, tab.shellPath), "lucide lucide-xs", "flex-shrink:0")}`;
      }
      const stateMod = tab.state === "running" ? "status-dot--active" : (tab.state === "awaiting_approval" || tab.state === "permission") ? "status-dot--attention" : tab.state === "done" ? "status-dot--done" : "";
      /* mode-chip pattern: NO close element in the DOM.  `closable` arms the
         × pseudo-element over the icon slot; `dirty` swaps the icon for a
         pre-rendered pencil icon in the same slot (CSS gates which one
         shows).  The icon element itself carries the close click. */
      const flagCls = `${tab.closable ? " closable" : ""}${isDirty ? " dirty" : ""}`;
      return `<button class="tab${activeCls}${flagCls}" data-tab="${tab.id}" data-idx="${i}">
        <span class="tab-icon-wrap">${stateMod ? statusDot(`${stateMod} tab-indicator-pos`) : ""}${iconHtml}${lucideIcon("pencil", "lucide tab-dirty-icon")}</span>
        <span class="tab-label">${this.esc(tab.label)}</span>
      </button>`;
    }).join("");

    if (!this.tabStrip.contains(this.tabList)) {
      this.tabStrip.prepend(this.tabList);
    }

    this.bindTabEvents();
    this._settlePendingTabReorder();
    if (this.tabs.length === 0) {
      this.renderHomePage();
    } else {
      const homeEl = this.tabBody.querySelector(".si-home");
      if (homeEl) homeEl.remove();
      await this.renderPanels();
    }
    this.refreshLucide();
    void this.refreshTabTooltips();
  }

  /**
   * Sync a code tab's dirty state without rebuilding the whole tab bar /
   * panels.  The dirty marker is a pre-rendered pencil icon inside the
   * icon slot, so dirty state is just a class on the tab button: the icon
   * replaces the file icon at rest and the × takes over on hover.
   */
  private _refreshTabClose(id: string): void {
    const tabEl = this.tabList.querySelector(`.tab[data-tab="${id}"]`) as HTMLElement | null;
    if (!tabEl) return;
    tabEl.classList.toggle("dirty", !!this._dirtyTabs.get(id));
  }

  private refreshLucide(): void {
    if (typeof (window as any).lucide === "undefined") return;
    // Two roots because the subwindow renders its tab list on the title row:
    // the icons there are no longer inside the sidebar's bar.
    (window as any).lucide.createIcons({ root: this.tabStrip });
    if (this.tabStrip !== this.tabBar) {
      (window as any).lucide.createIcons({ root: this.tabBar });
    }
  }

  /** Render the tab list into `host` instead of the sidebar's own bar. The
   *  Encre Agent Desktop Subwindow calls this to put its strip on the title
   *  row; the tab engine, its data and its styling stay the single one. */
  public mountTabList(host: HTMLElement): void {
    this.tabStrip = host;
    if (!host.contains(this.tabList)) host.appendChild(this.tabList);
    // The add-tab button rides with the strip: keeping it inside the same
    // host as the tab list (rather than the sidebar's `.tab-bar`) puts the
    // "+" at the end of the tab row.
    if (this.tabAddBtn && !host.contains(this.tabAddBtn)) {
      host.appendChild(this.tabAddBtn);
    }
    void this.renderTabs();
  }

  private bindAddButton(): void {
    this.tabAddBtn?.remove();
    this.tabAddDropdown?.remove();
    if (this.tabAddDocClickHandler) {
      document.removeEventListener("click", this.tabAddDocClickHandler);
      this.tabAddDocClickHandler = null;
    }

    const btn = document.createElement("button");
    btn.className = "tab-add-btn";
    btn.dataset.tooltip = t("sessionInner.newTab");
    btn.innerHTML = `${lucideIcon("plus", "lucide lucide-sm")}`;
    // In the subwindow the sidebar's `.tab-bar` is hidden and the tab list is
    // re-hosted on the title row, so the button must ride along with it —
    // appended to `tabStrip` it lands right after the last tab, which is
    // exactly the add-tab slot the browser UI expects.
    (this.tabStrip || this.tabBar).appendChild(btn);
    this.tabAddBtn = btn;

    const dropdown = document.createElement("div");
    dropdown.className = "tab-add-dropdown hidden";
    document.body.appendChild(dropdown);
    this.tabAddDropdown = dropdown;

    const rebuildDropdown = () => {
      const openTypes = new Set(this.tabs.map((tab) => tab.type));
      const available = NEW_TAB_OPTIONS.filter((opt) => {
        if (opt.id === "terminal" || opt.id === "browser") return true;
        return !openTypes.has(opt.id);
      });
      // Custom home-board tiles with a bound action ride along in the same
      // menu: picking one opens its website / plugin page / prompt exactly
      // like clicking the card on the home board.
      const customs = parseAssistTiles(getState().settings.assist_tiles)
        .filter((tl) => !DEFAULT_TILE_IDS.includes(tl.id) && !tl.hidden && !!tl.action && !!tl.target);
      if (available.length === 0 && customs.length === 0) {
        dropdown.innerHTML = `<div class="tab-add-empty">${t("sessionInner.newTabEmpty")}</div>`;
      } else {
        const builtins = available.map((opt) => {
          return `<div class="tab-add-item" data-add="${opt.id}">
            ${lucideIcon(assistTileIcon(opt.id, opt.icon), "lucide lucide-sm")}
            <span>${this.esc(tabLabel(opt.id))}</span>
          </div>`;
        });
        const customItems = customs.map((tl) => {
          return `<div class="tab-add-item" data-add="tile:${this.esc(tl.id)}">
            ${lucideIcon(this.esc(tl.icon), "lucide lucide-sm")}
            <span>${this.esc(tl.label || tl.id)}</span>
          </div>`;
        });
        dropdown.innerHTML = builtins.join("") + customItems.join("");
        dropdown.querySelectorAll(".tab-add-item").forEach((item) => {
          item.addEventListener("click", async (e) => {
            e.stopPropagation();
            const key = (item as HTMLElement).dataset.add!;
            if (key.startsWith("tile:")) {
              const tl = customs.find((x) => x.id === key.slice(5));
              if (tl) {
                if (tl.action === "url" && tl.target) {
                  await this.createTab("browser", { startUrl: tl.target, label: tl.label || tl.id });
                } else if (tl.action === "plugin" && tl.target) {
                  window.dispatchEvent(new CustomEvent("open-settings-panel", { detail: { panel: tl.target } }));
                } else if (tl.action === "command" && tl.target) {
                  this._sendBoundPrompt(tl.target);
                }
              }
            } else if (key === "terminal") {
              await this._showShellSelector(btn);
            } else {
              await this.createTab(key);
            }
            hideAnimated(dropdown);
          });
        });
      }
    };

    const toggle = () => {
      // Show/hide goes through the unified motion helpers: an exit still in
      // flight (closed <120ms ago) has to be cancelled, not raced — the
      // toggle alone would leave `.closing` on and the dropdown invisible.
      const willShow = dropdown.classList.contains("hidden");
      if (willShow) {
        showAnimated(dropdown);
        registerSurface(dropdown, { scope: "ephemeral", onClose: () => hideAnimated(dropdown) });
      } else {
        hideAnimated(dropdown);
        unregisterSurface(dropdown);
      }
      const isHidden = !willShow;
      if (!isHidden) {
        rebuildDropdown();
        showAnchoredDropdown(dropdown, btn);
        if (typeof (window as any).lucide !== "undefined") {
          (window as any).lucide.createIcons({ root: dropdown });
        }
      }
    };

    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      // In the Encre Agent Desktop Subwindow (ESD) the tab strip is a browser
      // surface: `+` must open a new page, not the new-tab type menu (a child
      // window has no terminal/editor/review to offer). `createTab("browser")`
      // with no startUrl resolves the homepage through getDefaultHomepage() —
      // the configured `browser_homepage`, else the default search engine's
      // homepage — exactly as the sidebar's "+" does.
      if (inChildWindow()) {
        void this.createTab("browser");
        return;
      }
      toggle();
    });

    this.tabAddDocClickHandler = (e: MouseEvent) => {
      if (!btn.contains(e.target as Node) && !dropdown.contains(e.target as Node)) {
        hideAnimated(dropdown);
      }
    };
    document.addEventListener("click", this.tabAddDocClickHandler);
  }

  /** Fullscreen toggle beside the new-tab `+`: fills the whole content area
   *  with this sidebar and reuses the shared maximize/minimize icon pair. */
  private bindFullscreenButton(): void {
    this.tabFullscreenBtn?.remove();
    this.tabFullscreenBtn = null;
    if (inChildWindow()) return;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "tab-fullscreen-btn";
    btn.innerHTML =
      `${lucideIcon("maximize-2", "lucide lucide-sm expand-icon")}` +
      `${lucideIcon("minimize-2", "lucide lucide-sm collapse-icon")}`;
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      this.setInnerSidebarFullscreen(!this.innerSidebarFullscreen);
    });
    this.tabBar.appendChild(btn);
    this.tabFullscreenBtn = btn;
    this.syncFullscreenButton();
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: btn });
    }
  }

  private syncFullscreenButton(): void {
    const btn = this.tabFullscreenBtn;
    if (!btn) return;
    const on = this.innerSidebarFullscreen;
    const label = t(on ? "sessionInner.exitFullscreen" : "sessionInner.fullscreen");
    btn.dataset.tooltip = label;
    btn.setAttribute("aria-label", label);
    btn.setAttribute("aria-pressed", String(on));
    const expandIcon = btn.querySelector(".expand-icon") as HTMLElement | null;
    const collapseIcon = btn.querySelector(".collapse-icon") as HTMLElement | null;
    if (expandIcon) expandIcon.style.display = on ? "none" : "";
    if (collapseIcon) collapseIcon.style.display = on ? "" : "none";
  }

  /** Bottom-left floating launcher of the fullscreen sidebar + the reusable
   *  FloatingDock that lifts #main-content into a resizable overlay. The
   *  trigger is an overlay child (excluded from the width-motion children
   *  rules) and only appears once the fullscreen width motion has settled. */
  private bindFloatingDock(): void {
    if (inChildWindow()) return;
    const host = document.getElementById("main-body");
    const content = document.getElementById("main-content");
    if (!host || !content) return;
    for (const legacy of LEGACY_GLOBAL_FLOAT_CHAT_KEYS) {
      try { localStorage.removeItem(legacy); } catch { /* storage unavailable */ }
    }
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "si-float-btn ea-pop hidden";
    btn.innerHTML = `${lucideIcon("message-square", "lucide lucide-sm")}`;
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      if (!this.innerSidebarFullscreen || this.el.classList.contains("is-width-motion")) return;
      const open = this.floatingDock?.toggle();
      if (typeof open === "boolean") this._writeFloatChatOpen(open);
      this.syncFloatDockButton();
    });
    this.el.appendChild(btn);
    this.floatDockBtn = btn;
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: btn });
    }
    this.floatingDock = new FloatingDock({
      host,
      content,
      widthKey: () => this._layoutStorageKey("float-chat-width", "session"),
      heightKey: () => this._layoutStorageKey("float-chat-height", "session"),
      sideKey: () => this._layoutStorageKey("float-chat-side", "session"),
      launcher: btn,
      launcherInset: 12,
      defaultWidth: 420,
      minWidth: 280,
      maxWidth: 720,
      maxWidthRatio: 0.5,
      minHeight: 220,
      // Bottom inset clears the 38px launcher + its 12px bottom margin and a
      // 10px gap, so the floating panel never covers the trigger.
      inset: { start: 12, end: 12, bottom: 60, top: 12 },
      onChange: () => this.syncFloatDockButton(),
    });
    this._floatingSessionKey = this._scopeKey("session");
    this.observeFloatingDockViewState();
    this.syncFloatingDockState({ refreshLayout: true });
  }

  /** Re-sync the floating layer whenever the slot stops or starts showing the
   *  chat view. The shared core/scope predicate is the single authority for
   *  what counts as "chat visible"; one observer owns every view transition
   *  (settings, search, agents, automation, market, child views). */
  private observeFloatingDockViewState(): void {
    if (this._floatViewObserver || typeof MutationObserver === "undefined") return;
    const targets = ["app", "search-view", "agents-view", "automation-view", "market-view", "child-view", "settings-view"]
      .map((id) => document.getElementById(id))
      .filter((el): el is HTMLElement => !!el);
    if (targets.length === 0) return;
    this._floatViewObserver = new MutationObserver(() => this.syncFloatingDockState());
    for (const el of targets) {
      this._floatViewObserver.observe(el, { attributes: true, attributeFilter: ["class"] });
    }
  }

  /** Single reconciliation path for the floating conversation launcher and
   *  overlay: active layout scope, view visibility, fullscreen shell state,
   *  and persisted open flag are applied together. */
  private syncFloatingDockState(opts: { refreshLayout?: boolean } = {}): void {
    const dock = this.floatingDock;
    if (!dock) return;
    const chatVisible = isChatContentVisible();
    document.getElementById("main-body")?.classList.toggle("chat-view-active", chatVisible);
    if (!chatVisible) {
      hideAnimated(this.floatDockBtn);
      dock.reset();
      this.syncFloatDockButton();
      return;
    }
    const sessionScope = this._scopeKey("session");
    if (opts.refreshLayout || sessionScope !== this._floatingSessionKey) {
      this._floatingSessionKey = sessionScope;
      dock.refreshLayout();
    }
    const fullscreenReady = this.innerSidebarFullscreen
      && !this.isSidebarHidden()
      && !this.el.classList.contains("is-width-motion");
    if (!fullscreenReady) {
      hideAnimated(this.floatDockBtn);
      dock.reset();
      this.syncFloatDockButton();
      return;
    }
    showAnimated(this.floatDockBtn);
    if (this._readFloatChatOpen()) {
      if (!dock.isOpen()) dock.open();
    } else if (dock.isActive()) {
      dock.reset();
    }
    this.syncFloatDockButton();
  }

  /** Rebind the floating dock's persisted layout and restored open state to
   *  the active session after a session / workspace switch. */
  private syncFloatingDockForSession(): void {
    this.syncFloatingDockState({ refreshLayout: true });
  }

  private syncFloatDockButton(): void {
    const btn = this.floatDockBtn;
    if (!btn) return;
    const on = this.floatingDock?.isOpen() ?? false;
    const label = t(on ? "sessionInner.closeFloatChat" : "sessionInner.floatChat");
    btn.dataset.tooltip = label;
    btn.setAttribute("aria-label", label);
    btn.setAttribute("aria-pressed", String(on));
  }

  /** Pure state flip used inside a batched sidebar mutation. Fullscreen state
   *  is persisted per session scope so programmatic cleanup preserves it;
   *  only an explicit user exit or sidebar close writes `0`. */
  private applyInnerSidebarFullscreen(on: boolean): void {
    const mainBody = document.getElementById("main-body");
    if (!mainBody) return;
    this.innerSidebarFullscreen = on;
    this._writeStoredFullscreen(on);
    // Entering fullscreen displays the panel: remember the scope as visible so
    // exiting to split mode later keeps it open.
    if (on) this._writeStoredSidebarVisible(true);
    if (!on) hideAnimated(this.floatDockBtn);
    mainBody.classList.toggle("inner-sidebar-fullscreen", on);
    this.syncFullscreenButton();
    this.syncFloatDockButton();
  }

  /** Fullscreen belongs to one concrete session; the default/new-task state
   *  (no session id) never reads or writes it. */
  private _fullscreenStorageKey(): string | null {
    const sid = getState().sessionId;
    if (!sid) return null;
    return this._layoutStorageKey("inner-sidebar-fullscreen", "session", sid);
  }

  private _readStoredFullscreen(): boolean {
    const key = this._fullscreenStorageKey();
    if (!key) return false;
    return readLayoutString(key, "0") === "1";
  }

  private _writeStoredFullscreen(on: boolean): void {
    const key = this._fullscreenStorageKey();
    if (!key) return;
    writeLayoutString(key, on ? "1" : "0");
  }

  /** Reconcile the live fullscreen shell with the active session's stored
   *  state on every session/workspace switch. Never writes the old scope. */
  private syncStoredFullscreenForScope(): void {
    const stored = this._readStoredFullscreen();
    if (stored === this.innerSidebarFullscreen) return;
    if (stored) {
      this.applyStoredFullscreenShell();
      return;
    }
    this.innerSidebarFullscreen = false;
    document.getElementById("main-body")?.classList.remove("inner-sidebar-fullscreen");
    hideAnimated(this.floatDockBtn);
    this.floatingDock?.reset();
    this.syncFullscreenButton();
    this.syncFloatDockButton();
  }

  /** Apply the persisted fullscreen shell instantly (startup / session switch /
   *  return from another view) without replaying the width transition. */
  private applyStoredFullscreenShell(): void {
    const mainBody = document.getElementById("main-body");
    if (!mainBody) return;
    this.el.classList.remove("hidden");
    mainBody.classList.remove("sidebar-hidden");
    this.applyInnerSidebarFullscreen(true);
    const app = document.getElementById("app");
    if (app && !app.classList.contains("sidebar-collapsed")) {
      (window as any).__appSetSidebarCollapsed?.(true);
    }
  }

  /** Target border-box width of the sidebar in its current class state. */
  private sidebarTargetWidth(): number {
    const mainBody = document.getElementById("main-body");
    if (!mainBody) return this.el.getBoundingClientRect().width;
    if (this.el.classList.contains("hidden") || mainBody.classList.contains("sidebar-hidden")) return 0;
    const mainW = mainBody.getBoundingClientRect().width;
    if (mainBody.classList.contains("inner-sidebar-fullscreen")) return mainW;
    return Math.min(this.sidebarWidth, mainW / 2);
  }

  /** Normal split width that #main-content should occupy beside a visible
   *  inner sidebar, independent of the fullscreen class / pin state. */
  private normalMainContentWidth(): number {
    const mainBody = document.getElementById("main-body");
    if (!mainBody) return 0;
    const mainW = mainBody.getBoundingClientRect().width;
    const sidebarW = Math.min(this.sidebarWidth, mainW / 2);
    const rawGap = getComputedStyle(mainBody).getPropertyValue("--main-body-gap");
    const gap = Number.parseFloat(rawGap) || 0;
    return Math.max(0, mainW - sidebarW - gap);
  }

  private pinMainContentWidth(width: number): void {
    const mainContent = document.getElementById("main-content");
    if (!mainContent) return;
    mainContent.style.setProperty("--main-content-pin-w", `${Math.max(0, width)}px`);
    mainContent.classList.add("is-width-pinned");
  }

  private clearMainContentPin(): void {
    const mainContent = document.getElementById("main-content");
    if (!mainContent) return;
    mainContent.classList.remove("is-width-pinned");
    mainContent.style.removeProperty("--main-content-pin-w");
  }

  /** Flip sidebar state classes and drive opacity and content translation from
   *  the sidebar's LIVE measured width each frame via `animateWidthPanelState`.
   *  During the motion, direct children are pinned to the destination content
   *  width (`opts.targetWidth`, minus borders) and right-aligned to the panel's
   *  fixed right edge; only translateX and opacity change per frame so inner
   *  content never reflows and `.tab-bar`'s right-aligned buttons never drift.
   *  `opts.pinContentWidth` keeps #main-content at a stable layout width during
   *  a fullscreen transition so it fades/slides instead of reflowing narrower. */
  private animateSidebarState(
    mutate: () => void,
    opts: { targetWidth: number; pinContentWidth?: number },
  ): void {
    const mainBody = document.getElementById("main-body");
    const mainContent = document.getElementById("main-content");
    if (!mainBody || !mainContent) {
      mutate();
      return;
    }
    const cs = getComputedStyle(this.el);
    const borderLeft = Number.parseFloat(cs.borderLeftWidth) || 0;
    const borderRight = Number.parseFloat(cs.borderRightWidth) || 0;
    const tabBodyRect = this.tabBody.getBoundingClientRect();
    const tabBodyCenter = tabBodyRect.left + tabBodyRect.width / 2;
    const rightInnerEdge = mainBody.getBoundingClientRect().right - borderRight;
    const contentW = opts.targetWidth > 0
      ? Math.max(0, opts.targetWidth - borderLeft - borderRight)
      : tabBodyRect.width;
    // With fixed width + right alignment, untransformed center is
    // `rightInnerEdge - contentW / 2`; pick the initial shift that places the
    // content's center at its current on-screen position, then glide to 0.
    const startShift = tabBodyCenter - (rightInnerEdge - contentW / 2);

    this.el.classList.add("is-width-motion");
    this.el.style.setProperty("--panel-anim-w", `${contentW}px`);
    this.tabBody.style.setProperty("--panel-anim-shift", `${startShift}px`);
    if (opts.pinContentWidth !== undefined) this.pinMainContentWidth(opts.pinContentWidth);

    animateWidthPanelState(this.el, mutate, {
      targetWidth: () => this.sidebarTargetWidth(),
      channels: [
        {
          el: mainContent,
          property: "opacity",
          target: () =>
            mainBody.classList.contains("inner-sidebar-fullscreen")
              && !mainBody.classList.contains("sidebar-hidden")
              ? 0
              : 1,
        },
        {
          el: this.el,
          property: "--panel-content-opacity",
          target: () =>
            this.el.classList.contains("hidden")
              || mainBody.classList.contains("sidebar-hidden")
              ? 0
              : 1,
        },
        {
          el: this.tabBody,
          property: "--panel-anim-shift",
          unit: "px",
          target: () => 0,
        },
      ],
      onSettled: () => {
        this.clearMainContentPin();
        this.el.classList.remove("is-width-motion");
        this.el.style.removeProperty("--panel-anim-w");
        this.tabBody.style.removeProperty("--panel-anim-shift");
        // The floating-conversation launcher enters once the fullscreen width
        // motion has settled (shared enter scene; hidden via hideAnimated).
        if (this.innerSidebarFullscreen) {
          this.syncFloatingDockState({ refreshLayout: true });
        } else {
          hideAnimated(this.floatDockBtn);
        }
      },
    });
  }

  /** Toggle the inner sidebar's fullscreen state through the shared CSS
   *  width transition; opacity is sampled live from the actual width. */
  private setInnerSidebarFullscreen(on: boolean): void {
    if (this.innerSidebarFullscreen === on) return;
    this._writeStoredFullscreen(on);
    // Exiting fullscreen returns to split mode with the panel still displayed.
    if (!on) this._writeStoredSidebarVisible(true);
    const mainBody = document.getElementById("main-body");
    const mainW = mainBody ? mainBody.getBoundingClientRect().width : this.el.getBoundingClientRect().width;
    // Leaving fullscreen with the floating conversation visible first plays
    // its shared exit scene, then runs the fullscreen width motion so nothing
    // snaps out of the overlay mid-frame (queued if an exit is already running).
    if (!on && this.floatingDock?.isActive()) {
      this.floatingDock.close({ onSettled: () => this.setInnerSidebarFullscreen(false) });
      return;
    }
    this.animateSidebarState(
      () => this.applyInnerSidebarFullscreen(on),
      {
        pinContentWidth: this.normalMainContentWidth(),
        targetWidth: on ? mainW : Math.min(this.sidebarWidth, mainW / 2),
      },
    );
  }

  private async _showShellSelector(anchor: HTMLElement): Promise<void> {
    const api = (window as any).electronAPI;
    if (!api) {
      await this.createTab("terminal");
      return;
    }
    if (!this._shellsLoaded) {
      try {
        this._availableShells = await api.terminalListShells();
        this._shellsLoaded = true;
      } catch {
        this._availableShells = [];
      }
    }
    if (this._availableShells.length === 0) {
      await this.createTab("terminal");
      return;
    }
    if (this._availableShells.length === 1) {
      const s = this._availableShells[0];
      await this.createTab("terminal", { shellPath: s.path, shellArgs: s.args });
      return;
    }

    const shellDropdown = document.createElement("div");
    shellDropdown.className = "tab-add-dropdown hidden";
    document.body.appendChild(shellDropdown);

    shellDropdown.innerHTML = this._availableShells.map((s) => {
      return `<div class="tab-add-item" data-path="${this.esc(s.path)}" data-args="${this.esc(JSON.stringify(s.args || []))}" style="flex-direction:column;align-items:flex-start;gap:2px">
        <span>${this.esc(s.name)}</span>
        ${s.path ? `<span style="font-size:10px;color:var(--text-muted);font-family:var(--font-mono,monospace)">${this.esc(s.path)}</span>` : ""}
      </div>`;
    }).join("");
    let dismissed = false;
    function dismissShellDropdown(): void {
      if (dismissed) return;
      dismissed = true;
      document.removeEventListener("click", closeHandler);
      removeAnimated(shellDropdown, undefined, "closing");
    }
    shellDropdown.querySelectorAll(".tab-add-item").forEach((item) => {
      item.addEventListener("click", async () => {
        const el = item as HTMLElement;
        const sp = el.dataset.path || "";
        const sa: string[] = parseJson<string[]>(el.dataset.args || "[]", []);
        dismissShellDropdown();
        await this.createTab("terminal", { shellPath: sp, shellArgs: sa });
      });
    });
    showAnimated(shellDropdown);
    registerSurface(shellDropdown, { scope: "ephemeral", onClose: () => hideAnimated(shellDropdown) });
    showAnchoredDropdown(shellDropdown, anchor);

    const closeHandler = (e: MouseEvent) => {
      if (!shellDropdown.contains(e.target as Node)) {
        dismissShellDropdown();
      }
    };
    setTimeout(() => document.addEventListener("click", closeHandler), 0);
  }

  public getTabs(): TabDef[] {
    return this.tabs.slice();
  }

  public getActiveTab(): string {
    return this.activeTab;
  }

  /**
   * Tear down every dynamic tab/panel/terminal in the sidebar and restore
   * the default "info" tab.  Called from app.ts on session switch and
   * mode switch so terminals and editors from a previous session do not
   * leak into the next.
   */
  public async resetToDefaultTabs(): Promise<void> {
    // Hide panels from the DOM so the sidebar shows the home page.
    // Keep this.tabs intact so re-opening restores everything.
    this.tabBody.querySelectorAll(".tab-panel").forEach((p) => p.remove());
    this.tabBody.innerHTML = "";
    this.activeTab = "";
    await this.renderTabs();
    this.bindAddButton();
  }

  /** The home board: user-configurable tiles (Settings → Assist Panels),
   *  falling back to the four default launchers. */
  private renderHomePage(): void {
    // Remove any leftover panels
    this.tabBody.querySelectorAll(".tab-panel").forEach((p) => p.remove());

    const raw = String((getState().settings as Record<string, unknown>)["assist_tiles"] ?? "");
    this._lastTilesRaw = raw;
    const tiles = parseAssistTiles(raw);

    // Shared packing (identical to the drag-and-drop preview in Settings):
    // every board is the free 3×3 grid, honoring each tile's saved cell
    // before greedy fill; overflow opens the next page.  `pages` includes
    // explicitly created (possibly empty) anchor pages so the pager matches
    // the settings manager.
    const { placed, pages } = layoutHomeTiles(tiles);
    const pageCount = Math.max(1, pages);
    if (this._homePage >= pageCount) this._homePage = pageCount - 1;
    const pageTiles = placed.filter((p) => p.page === this._homePage);

    const tileHtml = (tl: AssistTileCfg, style = "") =>
      `<button class="si-grid-tile${DEFAULT_TILE_IDS.includes(tl.id) ? "" : " si-grid-tile--custom"}"${style ? ` style="${style}"` : ""} data-tab="${this.esc(tl.id)}">
        ${lucideIcon(this.esc(tl.icon), "lucide si-grid-icon")}
        <span class="si-grid-label">${this.esc(tl.label || tl.id)}</span>
      </button>`;
    // Free 3×3 grid with explicit grid areas for every tile.
    const cellsHtml = pageTiles
      .map((p) => tileHtml(p.tile, `grid-area:${p.r + 1} / ${p.c + 1} / span ${p.h} / span ${p.w}`))
      .join("");
    const used = pageTiles.reduce((acc, p) => acc + p.w * p.h, 0);
    const empties = new Array(9 - used).fill(`<div class="si-grid-empty"></div>`).join("");
    // Plugin admission point: the whole home board is overridable through the
    // `PLUGIN_SLOTS.assistBoard` slot; the first-party grid stays the guarded fallback.
    const boardHtml = renderPluginSlot(PLUGIN_SLOTS.assistBoard, { page: this._homePage, pageCount }, () =>
      `<div class="si-grid si-grid--free">${cellsHtml}${empties}</div>`);

    // Pagination dots — pinned to the bottom of the sidebar, one per page.
    const dotsHtml = pageCount > 1
      ? `<div class="si-grid-dots">${Array.from({ length: pageCount }, (_, i) =>
          `<button class="si-grid-dot${i === this._homePage ? " active" : ""}" data-page="${i}" aria-label="${i + 1}"></button>`).join("")}</div>`
      : "";

    this.tabBody.innerHTML = `<div class="si-home">
      <div class="si-grid-wrap">${boardHtml}</div>
      ${dotsHtml}
    </div>`;

    // Built-in launcher tiles open their panel; custom tiles honor their
    // binding — a URL opens in the internal browser tab, a plugin target
    // drills into that plugin's settings page — and unbound ones say so.
    this.tabBody.querySelectorAll(".si-grid-tile").forEach((el) => {
      el.addEventListener("click", () => {
        const type = (el as HTMLElement).dataset.tab!;
        if (DEFAULT_TILE_IDS.includes(type)) {
          if (type === "terminal") {
            this._showShellSelector(this.tabAddBtn || this.el);
          } else {
            void this.createTab(type);
          }
        } else {
          const tile = tiles.find((x) => x.id === type);
          if (tile?.action === "url" && tile.target) {
            void this.createTab("browser", { startUrl: tile.target, label: tile.label || tile.id });
          } else if (tile?.action === "plugin" && tile.target) {
            window.dispatchEvent(new CustomEvent("open-settings-panel", { detail: { panel: tile.target } }));
          } else if (tile?.action === "command" && tile.target) {
            this._sendBoundPrompt(tile.target);
          } else {
            showToast(t("sessionInner.tileNotReady"), "", "info");
          }
        }
      });
    });

    // Dots switch pages on click. The wheel flips pages anywhere over the
    // board — the whole panel scrolls pages freely, the dots stay as a click
    // target and page indicator — with an accumulator so a single trackpad
    // glide does not skip through every page at once.
    this.tabBody.querySelectorAll(".si-grid-dot").forEach((el) => {
      el.addEventListener("click", () => {
        this._homePage = parseInt((el as HTMLElement).dataset.page || "0", 10) || 0;
        this.renderHomePage();
      });
    });
    if (pageCount > 1) {
      const home = this.tabBody.querySelector(".si-home") as HTMLElement | null;
      home?.addEventListener("wheel", (e: WheelEvent) => {
        e.preventDefault();
        this._homeWheelAccum += e.deltaY || e.deltaX;
        if (Math.abs(this._homeWheelAccum) < 50) return;
        const dir = this._homeWheelAccum > 0 ? 1 : -1;
        this._homeWheelAccum = 0;
        const next = this._homePage + dir;
        if (next < 0 || next >= pageCount) return;
        this._homePage = next;
        this.renderHomePage();
      }, { passive: false });
    }
    this._homeWheelAccum = 0;

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: this.tabBody });
    }
  }

  /** Repaint the home board when the user edits the tile configuration in
   *  Settings → Assist Panels.  Only fires while the board is the active
   *  view (no panels open); open panels keep their own render paths. */
  private _applyHomeTiles(): void {
    const raw = String((getState().settings as Record<string, unknown>)["assist_tiles"] ?? "");
    const changed = this._lastTilesRaw !== null && raw !== this._lastTilesRaw;
    this._lastTilesRaw = raw;
    if (changed && this.tabs.length === 0) this.renderHomePage();
  }

  /** Fire a bound prompt action: the text (a plain prompt or a slash
   *  command) is dropped into the composer and submitted through the real
   *  send button, so chips, slash parsing and queueing all behave exactly
   *  like a hand-typed message.  Replaces any unsent draft in the box. */
  private _sendBoundPrompt(text: string): void {
    const input = document.getElementById("prompt-input") as HTMLElement | null;
    const btn = document.getElementById("btn-send") as HTMLButtonElement | null;
    if (!input || !btn) {
      showToast(t("sessionInner.tileNotReady"), "", "info");
      return;
    }
    input.querySelectorAll("br").forEach((br) => br.remove());
    input.textContent = text;
    // One synthetic input event runs the composer's own draft-save, auto-grow,
    // placeholder and send-button bookkeeping (see bindInput in app.ts).
    input.dispatchEvent(new Event("input", { bubbles: true }));
    btn.click();
  }

  public async createTab(type: string, opts?: { shellPath?: string; shellArgs?: string[]; startUrl?: string; content?: string; title?: string; filePath?: string; mediaType?: string; label?: string; line?: number }): Promise<void> {
    this.revealPanel();
    // Subwindow views are one-per-key: re-opening "privacy" from About focuses
    // the document that is already open instead of stacking a second copy.
    if (isSubappView(type)) {
      const open = this.tabs.find((tab) => tab.id === type);
      if (open) {
        if (opts?.label !== undefined) open.label = opts.label;
        this.activeTab = open.id;
        await this.renderTabs();
        return;
      }
    }
    let id: string;
    let label: string;
    if (type === "terminal") {
      this._terminalCounter++;
      id = `terminal-${this._terminalCounter}`;
      const shellName = opts?.shellPath ? opts.shellPath.split(/[/\\]/).pop()?.replace(/\.(exe|cmd|bat)$/i, "") || t("sessionInner.tabTerminal") : t("sessionInner.tabTerminal");
      label = `${shellName} ${this._terminalCounter}`;
    } else if (type === "browser") {
      this._browserCounter++;
      id = `browser-${this._browserCounter}`;
      label = t("sessionInner.tabBrowser");
    } else if (type === "markdown") {
      this._markdownCounter++;
      id = `markdown-${this._markdownCounter}`;
      label = opts?.title || t("sessionInner.tabMarkdown");
    } else if (type === "editor") {
      this._editorCounter = (this._editorCounter || 0) + 1;
      id = `editor-${this._editorCounter}`;
      const fileName = opts?.filePath ? opts.filePath.split(/[/\\]/).pop() || opts.filePath : t("sessionInner.tabEditor");
      label = fileName;
    } else if (type === "code") {
      this._codeCounter++;
      id = `code-${this._codeCounter}`;
      label = opts?.title || t("sessionInner.tabCode");
    } else if (type === "media") {
      this._mediaCounter++;
      id = `media-${this._mediaCounter}`;
      label = opts?.title || t("sessionInner.tabMedia");
    } else if (type === "office") {
      this._officeCounter++;
      id = `office-${this._officeCounter}`;
      label = opts?.title || t("sessionInner.tabOffice");
    } else {
      id = type;
      label = tabLabel(type);
    }
    // Explicit label wins over the per-type default (routed child-view tabs).
    if (opts?.label !== undefined) label = opts.label;
    const tab: TabDef = { id, type, label, closable: true };
    // `defLabel` marks tabs whose label is still the built-in translated
    // default: those re-translate on a locale change. Custom labels, page
    // titles and file names are content-owned and never touched.
    const hasCustom = opts?.label !== undefined || opts?.title !== undefined || opts?.filePath !== undefined;
    tab.defLabel = !hasCustom && (type !== "terminal" || opts?.shellPath === undefined);
    if (opts?.shellPath !== undefined) tab.shellPath = opts.shellPath;
    if (opts?.shellArgs !== undefined) tab.shellArgs = opts.shellArgs;
    if (opts?.startUrl !== undefined) tab.startUrl = opts.startUrl;
    if (opts?.content !== undefined) tab.content = opts.content;
    if (opts?.title !== undefined) tab.title = opts.title;
    if (opts?.filePath !== undefined) tab.filePath = opts.filePath;
    if (opts?.line !== undefined) tab.line = opts.line;
    if (opts?.mediaType !== undefined) tab.mediaType = opts.mediaType;
    this.tabs.push(tab);
    _saveTabs(this.tabs);
    this.activeTab = id;
    await this.renderTabs();
    refreshDocks();
  }

  private async renderPanels(): Promise<void> {
    const existingIds = new Set<string>();
    this.tabBody.querySelectorAll(".tab-panel").forEach((p) => {
      existingIds.add((p as HTMLElement).dataset.panel || "");
    });

    for (const t of this.tabs) {
      if (existingIds.has(t.id)) continue;
      const panel = document.createElement("div");
      panel.className = "tab-panel" + (t.id === this.activeTab ? " active" : "");
      panel.dataset.panel = t.id;
      panel.dataset.type = t.type;

      if (t.type === "terminal") {
        await this.setupTerminalPanel(panel, t.id, t.shellPath, t.shellArgs);
      } else if (t.type === "editor") {
        this.setupEditorPanel(panel);
      } else if (t.type === "review") {
        this.setupReviewPanel(panel);
      } else if (t.type === "orchestration") {
        this.setupOrchestrationPanel(panel);
      } else if (t.type === "browser") {
        this.setupBrowserPanel(panel, t.id, t.startUrl);
      } else if (t.type === "markdown") {
        this.setupMarkdownPanel(panel, t.id, t.content, t.title, t.filePath);
      } else if (t.type === "binary") {
        this.setupBinaryPanel(panel);
      } else if (t.type === "code") {
        await this.setupCodePanel(panel, t.id, t.content || "", t.filePath || "", t.line);
      } else if (t.type === "media") {
        this.setupMediaPanel(panel, t.id, t.filePath || "", t.mediaType);
      } else if (t.type === "office") {
        this.setupOfficePanel(panel, t.id, t.filePath || "");
      } else if (isSubappView(t.type)) {
        this.panelSubapps.set(t.id, mountSubappView(t.type, panel));
      }

      this.tabBody.appendChild(panel);
    }

    this.tabBody.querySelectorAll(".tab-panel").forEach((p) => {
      const pid = (p as HTMLElement).dataset.panel || "";
      const ptype = (p as HTMLElement).dataset.type || "";
      const exists = this.tabs.some((t) => t.id === pid);
      if (!exists) {
        if (ptype === "terminal") {
          const terms = this.panelTerminals.get(pid);
          if (terms) {
            for (const trm of terms) {
              trm.cleanup();
              trm.resizeObs.disconnect();
              trm.term.dispose();
              const api = (window as any).electronAPI;
              if (api) api.terminalKill(trm.ptyId);
            }
            this.panelTerminals.delete(pid);
            this.panelActiveTermIdx.delete(pid);
            this._themeUnsubs.get(pid)?.();
            this._themeUnsubs.delete(pid);
          }
          const dd = document.querySelector(".si-term-shell-dropdown");
          if (dd) dd.remove();
        }
        if (ptype === "browser") {
          const bv = this.panelBrowsers.get(pid);
          if (bv) {
            bv.destroy();
            this.panelBrowsers.delete(pid);
          }
        }
        if (ptype === "markdown") {
          const mp = this.panelMarkdownPreviews.get(pid);
          if (mp) {
            mp.destroy();
            this.panelMarkdownPreviews.delete(pid);
          }
        }
        if (ptype === "code") {
          const editor = this.panelCodeEditors.get(pid);
          if (editor) {
            if (typeof (editor as any)._ctxMenuCleanup === "function") {
              (editor as any)._ctxMenuCleanup();
            }
            unregisterEditor(editor);
            editor.dispose();
            this.panelCodeEditors.delete(pid);
          }
          this._dirtyTabs.delete(pid);
        }
        if (ptype === "media") {
          const mv = this.panelMediaViewers.get(pid);
          if (mv) {
            mv.destroy();
            this.panelMediaViewers.delete(pid);
          }
        }
        if (ptype === "office") {
          const c = this.panelOfficeControllers.get(pid);
          if (c && typeof (c as any)._officeCleanup === "function") (c as any)._officeCleanup();
          this.panelOfficeControllers.delete(pid);
          this._dirtyTabs.delete(pid);
        }
        if (ptype === "editor" && typeof (p as any)._siTreeTimer === "number") {
          clearInterval((p as any)._siTreeTimer);
          (p as any)._siTreeTimer = null;
        }
        const subapp = this.panelSubapps.get(pid);
        if (subapp) {
          subapp();
          this.panelSubapps.delete(pid);
        }
        p.remove();
      } else {
        p.classList.toggle("active", pid === this.activeTab);
      }
    });
  }

  /* ── Terminal ───────────────────────────────────────────────────── */

  private async setupTerminalPanel(panel: HTMLElement, tabId: string, shellPath?: string, shellArgs?: string[]): Promise<void> {
    panel.innerHTML = `<div class="si-terminal-wrap">
      <div class="si-terminal-body"></div>
    </div>`;

    const body = panel.querySelector(".si-terminal-body") as HTMLElement;
    const panelId = tabId;

    if (this.panelTerminals.has(panelId) && (this.panelTerminals.get(panelId)?.length || 0) > 0) {
      const terms = this.panelTerminals.get(panelId)!;
      for (const trm of terms) {
        if (trm.term?.element) {
          body.appendChild(trm.term.element);
        }
      }
      if (terms[0]) {
        try { terms[0].term.focus(); } catch {}
      }
      this._bindTerminalSettings(panelId);
      return;
    }

    if (!this.panelTerminals.has(panelId)) {
      this.panelTerminals.set(panelId, []);
      this.panelActiveTermIdx.set(panelId, 0);
    }

    const api = (window as any).electronAPI;
    if (!api) {
      body.innerHTML = emptyState("terminal", t("sessionInner.termEmpty"));
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: body });
      }
      return;
    }

    let shells: Array<{ name: string; path: string; args?: string[] }>;
    try {
      shells = await api.terminalListShells();
    } catch {
      shells = [];
    }
    if (shells.length === 0) {
      body.innerHTML = emptyState("alert-triangle", t("sessionInner.termNotAvailable"));
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: body });
      }
      return;
    }

    // Shell precedence: an explicit caller choice (the shell picker menu) >
    // the settings panel's default shell > the first detected shell.
    const settingsShell = () => {
      const want = _settingStr("terminal_shell", "auto");
      return want === "auto" ? undefined : shells.find((x) => x.path === want);
    };
    const getShellPath = () => shellPath || settingsShell()?.path || shells[0]?.path || "";
    const getShellArgs = () => shellArgs || settingsShell()?.args || shells[0]?.args || [];
    /** New terminals start in the user home (the spawn default) or in the
     *  workspace root when the settings panel asks for it. */
    const getSpawnCwd = (): string | undefined =>
      _settingStr("terminal_start_dir", "home") === "workspace"
        ? (getState().activeWorkspace || undefined)
        : undefined;

    const sh = getShellPath();
    const args = getShellArgs();
    // Lazy-load the terminal engine (xterm) on first terminal tab open.
    const [{ Terminal }, { FitAddon }, { WebglAddon }] = await Promise.all([
      import("@xterm/xterm"),
      import("@xterm/addon-fit"),
      import("@xterm/addon-webgl"),
    ]);
    let ptyId: number;
    try {
      const result = await api.terminalSpawn(sh || undefined, args.length ? args : undefined, getSpawnCwd());
      if (result.error) {
        body.innerHTML = emptyState("alert-triangle", `${t("sessionInner.termError")}: ${this.esc(result.error)}`);
        if (typeof (window as any).lucide !== "undefined") {
          (window as any).lucide.createIcons({ root: body });
        }
        return;
      }
      ptyId = result.id as number;
    } catch (e: any) {
      body.innerHTML = emptyState("alert-triangle", `${t("sessionInner.termError")}: ${this.esc(e?.message || String(e))}`);
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: body });
      }
      return;
    }

    const term = new Terminal({
      cursorBlink: _settingBool("terminal_cursor_blink", true),
      cursorStyle: terminalCursorStyle(),
      cursorInactiveStyle: terminalCursorInactiveStyle(),
      fontSize: _settingInt("terminal_font_size", 13, 9, 32),
      fontFamily: terminalFontFamily(),
      lineHeight: _settingNum("terminal_line_height", 1.3, 0.8, 2),
      drawBoldTextInBrightColors: _settingBool("terminal_bold_bright", true),
      rightClickSelectsWord: _settingStr("terminal_right_click", "menu") === "word",
      theme: this._terminalTheme(),
      cols: 60,
      rows: 16,
      allowProposedApi: true,
      allowTransparency: false,
      scrollback: _settingInt("terminal_scrollback", 10000, 200, 200000),
      smoothScrollDuration: 120,
    });

    const fitAddon = new FitAddon();
    term.loadAddon(fitAddon);

    try {
      const webglAddon = new WebglAddon();
      term.loadAddon(webglAddon);
    } catch {}

    term.open(body);

    term.attachCustomKeyEventHandler((e) => {
      const mod = e.ctrlKey || e.metaKey;
      if (mod && (e.key === "c" || e.key === "C")) {
        if (term.hasSelection()) {
          e.preventDefault();
          navigator.clipboard.writeText(term.getSelection()).catch(() => {});
          return false;
        }
        return true;
      }
      if (mod && (e.key === "v" || e.key === "V")) {
        e.preventDefault();
        navigator.clipboard.readText().then((text) => term.paste(text)).catch(() => {});
        return false;
      }
      if (e.key === "Insert") {
        if (e.shiftKey) {
          e.preventDefault();
          navigator.clipboard.readText().then((text) => term.paste(text)).catch(() => {});
          return false;
        }
        if (e.ctrlKey && term.hasSelection()) {
          e.preventDefault();
          navigator.clipboard.writeText(term.getSelection()).catch(() => {});
          return false;
        }
      }
      return true;
    });

    /* context menu */
    const ctxMenu = document.createElement("div");
    ctxMenu.className = "context-menu hidden";
    ctxMenu.setAttribute("id", `term-ctx-menu-${tabId}`);
    document.body.appendChild(ctxMenu);
    let ctxTermTarget: any = null;

    // Selection strip for the terminal. xterm paints cells onto a canvas and
    // xterm.css sets `user-select: none`, so a DOM range can never exist here;
    // the selection lives in xterm's own model. A mouseup ending the drag is
    // the trigger, and the rect is derived from the selected cell rows.
    term.element?.addEventListener("mouseup", (e: MouseEvent) => {
      // Left button only: a right-press is the terminal's own context menu, and
      // the strip must not ride along with it.
      if (e.button !== 0) return;
      const sel = term.getSelection();
      if (!sel.trim()) return;
      const el = term.element;
      const screenEl = el?.querySelector(".xterm-screen") as HTMLElement | null;
      if (!screenEl) return;
      const sRect = screenEl.getBoundingClientRect();
      const cellH = sRect.height / Math.max(1, term.rows);
      const p = term.getSelectionPosition() as unknown as {
        startRow?: number;
        endRow?: number;
        start?: { y?: number };
        end?: { y?: number };
      } | undefined;
      const startRow = Number(p?.startRow ?? p?.start?.y ?? 0);
      const endRow = Number(p?.endRow ?? p?.end?.y ?? startRow);
      const top = sRect.top + startRow * cellH;
      const bottom = sRect.top + (endRow + 1) * cellH;
      showSelectionActionBarFor({
        text: sel,
        kind: "code",
        rect: { left: sRect.left, top, right: sRect.right, bottom },
      });
    });

    term.element?.addEventListener("contextmenu", (ev: MouseEvent) => {
      // The setting owns the gesture: "word" leaves it to xterm (which then
      // selects a word under the pointer), "paste" drops straight into the
      // shell, "menu" opens the copy/paste menu below.
      const rightClick = _settingStr("terminal_right_click", "menu");
      if (rightClick === "word") return;
      ev.preventDefault();
      if (rightClick === "paste") {
        navigator.clipboard.readText().then((text) => term.paste(text)).catch(() => {});
        return;
      }
      ctxTermTarget = term;
      renderContextMenuItems(
        [
          {
            action: "copy",
            icon: "copy",
            label: t("sessionInner.termCopy"),
            onClick: () => {
              const sel = ctxTermTarget?.getSelection();
              if (sel) navigator.clipboard.writeText(sel).catch(() => {});
            },
          },
          {
            action: "paste",
            icon: "clipboard",
            label: t("sessionInner.termPaste"),
            onClick: () => {
              navigator.clipboard.readText().then((text) => ctxTermTarget?.paste(text)).catch(() => {});
            },
          },
          { divider: true },
          {
            action: "send",
            icon: "send",
            label: t("sessionInner.termSendToChat"),
            onClick: () => {
              const content = getTerminalAllText(ctxTermTarget);
              if (content) {
                const shellName = sh.split(/[/\\]/).pop()?.replace(/\.(exe|cmd|bat)$/i, "") || "Terminal";
                const att: AttachmentMeta = {
                  name: shellName,
                  path: `terminal:${Date.now()}`,
                  content,
                  mime_type: "text/x-terminal",
                  size: content.split("\n").length,
                  is_binary: false,
                };
                addAttachments([att]);
              }
            },
          },
          ...pluginMenuSpecs("terminal"),
        ],
        { container: ctxMenu },
      );
      showContextMenu(ctxMenu, ev.clientX, ev.clientY, { target: term.element });
    });

    term.onData((data: string) => {
      api.terminalWrite(ptyId, data);
    });

    const dataCleanup = api.onTerminalData((d: { id: number; data: string }) => {
      if (d.id === ptyId) term.write(d.data);
    });
    const exitCleanup = api.onTerminalExit((d: { id: number }) => {
      if (d.id === ptyId) {
        term.write(`\r\n\x1b[33m${t("sessionInner.processExited")}\x1b[0m\r\n`);
      }
    });

    // Keep the PTY size in sync with the rendered grid. xterm v5's
    // `_renderService.dimensions` carries pixel metrics only (no cols/rows),
    // so the resize call below must derive the grid from the fit addon —
    // sending the PTY a wrong (or no) size makes conpty repaint prompts at
    // stale coordinates, which visually overlaps the command output.
    const syncPtySize = () => {
      try {
        const p = fitAddon.proposeDimensions();
        if (p && p.cols > 0 && p.rows > 0) {
          api.terminalResize(ptyId, p.cols, p.rows);
        }
      } catch {}
    };
    term.onResize(({ cols, rows }: { cols: number; rows: number }) => {
      if (cols > 0 && rows > 0) api.terminalResize(ptyId, cols, rows);
    });

    /** Fit the grid to the panel, or pin the column count when the settings
     *  panel asks for a fixed width.  xterm's own `onResize` forwards the new
     *  grid to the PTY, so both branches stay in sync without a second call. */
    const applySizing = () => {
      const mode = _settingStr("terminal_cols_mode", "auto");
      const fixed = mode === "80" || mode === "120" ? parseInt(mode, 10) : 0;
      if (fixed) {
        if (term.cols !== fixed) term.resize(fixed, term.rows);
        return;
      }
      try {
        fitAddon.fit();
        syncPtySize();
      } catch {}
    };

    let resizeTimer: any = null;
    const obs = new ResizeObserver(() => {
      if (resizeTimer) return;
      resizeTimer = setTimeout(() => {
        resizeTimer = null;
        applySizing();
      }, 50);
    });
    obs.observe(body);
    requestAnimationFrame(() => applySizing());

    // xterm 6 has no `bellStyle` option -- the bell is only an event -- so the
    // behaviour lives here and reads its setting at ring time: flipping the
    // switch in the settings panel takes effect on the next bell.
    term.onBell(() => {
      if (_settingStr("terminal_bell", "visual") !== "visual") return;
      body.classList.remove("si-term-bell");
      void body.offsetWidth;
      body.classList.add("si-term-bell");
    });

    term.onSelectionChange(() => {
      if (!_settingBool("terminal_copy_on_select", false)) return;
      const sel = term.getSelection();
      if (sel) navigator.clipboard.writeText(sel).catch(() => {});
    });

    term.focus();

    const cleanup = () => { dataCleanup(); exitCleanup(); ctxMenu.remove(); };
    const tms = this.panelTerminals.get(panelId) || [];
    tms.push({ ptyId, term, cleanup, resizeObs: obs, applySizing });
    this.panelTerminals.set(panelId, tms);

    document.addEventListener("click", (e) => {
      if (!ctxMenu.contains(e.target as Node)) {
        hideAnimated(ctxMenu);
      }
    });

    this._bindTerminalSettings(panelId);

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: panel });
    }
  }

  private killSubTerminal: ((pid: string, idx: number, body: HTMLElement) => void) | undefined;

  /** The terminal palette, derived from the app theme only.  There is no
   *  per-terminal override: a terminal that could be dark while the app is
   *  light (or the reverse) is exactly the mismatch that made the panel look
   *  broken, so the palette follows whatever theme is active right now. */
  private _terminalTheme(): Record<string, string> {
    // Selection follows the active skin's --selection-bg so the terminal
    // highlight matches the app-wide text selection instead of a fixed mint
    // green. xterm takes CSS colours as-is, so the raw token value works.
    const selection = getComputedStyle(document.documentElement)
      .getPropertyValue("--selection-bg").trim() || "rgba(128, 128, 128, 0.25)";
    const isLight = getState().theme === "light";
    return isLight ? {
      background: "#ffffff", foreground: "#1a1a1a", cursor: "#1a1a1a",
      selectionBackground: selection,
      black: "#000000", red: "#cd3131", green: "#00bc00",
      yellow: "#949800", blue: "#0451a5", magenta: "#bc05bc",
      cyan: "#0598bc", white: "#555555",
      brightBlack: "#666666", brightRed: "#cd3131", brightGreen: "#14ce14",
      brightYellow: "#b5ba00", brightBlue: "#0451a5", brightMagenta: "#bc05bc",
      brightCyan: "#0598bc", brightWhite: "#a5a5a5",
    } : {
      background: "#000000", foreground: "#f5f5f7", cursor: "#f5f5f7",
      selectionBackground: selection,
      black: "#000000", red: "#cd3131", green: "#0dbc79",
      yellow: "#e5e510", blue: "#2472c8", magenta: "#bc3fbc",
      cyan: "#11a8cd", white: "#e5e5e5",
      brightBlack: "#666666", brightRed: "#f14c4c", brightGreen: "#23d18b",
      brightYellow: "#f5f543", brightBlue: "#3b8eea", brightMagenta: "#d670d6",
      brightCyan: "#29b8db", brightWhite: "#ffffff",
    };
  }

  // One live-settings subscription per terminal panel.  Each bind replaces the
  // previous one, so rebuilding a panel can't pile up state subscriptions.
  private _themeUnsubs = new Map<string, () => void>();

  /** Push the current terminal settings into every live grid of a panel.
   *  xterm takes all of these at runtime, so a change in the settings panel
   *  lands on the open terminals immediately -- no re-spawn, no lost
   *  scrollback, no half-applied state. */
  private _applyTerminalSettings(panelId: string): void {
    const terms = this.panelTerminals.get(panelId);
    if (!terms || terms.length === 0) return;
    const theme = this._terminalTheme();
    const rightClick = _settingStr("terminal_right_click", "menu");
    for (const tt of terms) {
      const o = tt.term?.options;
      if (!o) continue;
      o.fontSize = _settingInt("terminal_font_size", 13, 9, 32);
      o.fontFamily = terminalFontFamily();
      o.lineHeight = _settingNum("terminal_line_height", 1.3, 0.8, 2);
      o.scrollback = _settingInt("terminal_scrollback", 10000, 200, 200000);
      o.cursorBlink = _settingBool("terminal_cursor_blink", true);
      o.cursorStyle = terminalCursorStyle();
      o.cursorInactiveStyle = terminalCursorInactiveStyle();
      o.drawBoldTextInBrightColors = _settingBool("terminal_bold_bright", true);
      o.rightClickSelectsWord = rightClick === "word";
      o.theme = theme;
      o.cursorWidth = _settingInt("terminal_cursor_width", 1, 1, 2);
      o.fontWeight = terminalFontWeight();
      o.fontWeightBold = terminalFontWeight();
      o.letterSpacing = _settingInt("terminal_letter_spacing", 0, -5, 10);
      o.minimumContrastRatio = _settingNum("terminal_min_contrast", 1, 1, 21);
      o.convertEol = _settingBool("terminal_convert_eol", false);
      o.wordSeparator = _settingStr("terminal_word_separator", "  ()[]{}\",'`");
      // Column mode is a layout decision, not an xterm option: the terminal's
      // own sizing helper re-fits or pins the grid and syncs the PTY.
      tt.applySizing?.();
    }
  }

  private _bindTerminalSettings(panelId: string): void {
    this._themeUnsubs.get(panelId)?.();
    this._themeUnsubs.delete(panelId);
    this._themeUnsubs.set(
      panelId,
      // "themeSkin" is included because the terminal selection colour is
      // resolved from the active skin's --selection-bg; a skin switch must
      // re-push the theme like a mode switch does.
      subscribe(() => this._applyTerminalSettings(panelId), ["theme", "themePreference", "themeSkin", "settings"]),
    );
    // Re-attaching an existing panel can happen long after the settings were
    // last touched -- apply once so the reopened grid is never stale.
    this._applyTerminalSettings(panelId);
  }

  /** Monaco options owned by Settings → Assist → Editor.  Views are created
   *  once and then cached per tab, so nothing pushes these on a later change:
   *  without this the new value would only show up in an editor opened after
   *  it. */
  private _applyEditorSettings(): void {
    if (this.panelCodeEditors.size === 0) return;
    const opts = editorViewOptions();
    this.panelCodeEditors.forEach((view) => {
      view.updateOptions?.(opts);
    });
  }

  /** Content lines a diff may render before the renderer summarises it.  The
   *  "show full diff" switch only decides whether the ceiling is the full-file
   *  budget or the compact one; both numbers come from Settings now. */
  private _reviewMaxLines(): number {
    const full = _settingInt("review_max_lines", 4000, 200, 100000);
    if (this._reviewFullFile) return full;
    return Math.max(100, Math.round(full / 10));
  }

  /** The change set the panel opens on.  Without a workspace there is no diff
   *  to show at all, so the round-based view is the only meaningful default. */
  private _reviewSeedFilter(): void {
    const ws = getState().activeWorkspace;
    if (!ws) {
      this._reviewFilter = "lastRound";
      return;
    }
    const v = _settingStr("review_default_filter", "all");
    this._reviewFilter = ["all", "unstaged", "staged", "lastRound"].includes(v) ? v : "all";
  }

  /** Read the six Settings-owned review toggles into the panel's state.  Used
   *  when the panel mounts, when the reviewed context changes, and on a
   *  settings push -- so the same six values are the only source of truth. */
  private _seedReviewToggles(): boolean {
    const nextSplit = _settingBool("review_split_view", false);
    const nextCollapsed = _settingBool("review_collapse_unified", false);
    const nextWrap = _settingBool("review_wrap", false);
    const nextWordDiff = _settingBool("review_word_diff", false);
    const nextHideWs = _settingBool("review_hide_whitespace", false);
    const nextFullFile = _settingBool("review_full_file", true);
    const changed = nextSplit !== this._reviewSplitView || nextCollapsed !== this._reviewCollapsed
      || nextWrap !== this._reviewWrap || nextWordDiff !== this._reviewWordDiff
      || nextHideWs !== this._reviewHideWs || nextFullFile !== this._reviewFullFile;
    this._reviewSplitView = nextSplit;
    this._reviewCollapsed = nextCollapsed;
    this._reviewWrap = nextWrap;
    this._reviewWordDiff = nextWordDiff;
    this._reviewHideWs = nextHideWs;
    this._reviewFullFile = nextFullFile;
    // Split and word diff are mutually exclusive in the renderer; split wins,
    // matching what the toolbar's own buttons do.
    if (this._reviewSplitView) this._reviewWordDiff = false;
    this._reviewSettingsSig = reviewSettingsSig();
    return changed;
  }

  /** Same push for the review panel's Settings-owned toggles.  The signature
   *  guard keeps an in-panel menu toggle from being clobbered by an unrelated
   *  settings write: only a real change of the stored values re-applies. */
  private _applyReviewSettings(): void {
    const apply = this._reviewApply;
    if (!apply || !this._reviewDiffEl?.isConnected) return;
    if (reviewSettingsSig() === this._reviewSettingsSig) return;
    if (!this._seedReviewToggles()) return;
    apply();
  }

  /* ── Review (Git Diff) ─────────────────────────────────────────── */

  private async setupReviewPanel(panel: HTMLElement): Promise<void> {
    // Seed the panel defaults from the Settings "Assist" panel.
    this._seedReviewToggles();
    this._reviewSeedFilter();
    for (const o of this._reviewObservers) o.disconnect();
    this._reviewObservers = [];
    for (const fn of this._reviewCleanups) fn();
    this._reviewCleanups = [];
    // A sub-page may have been open when this panel was rebuilt; drop the
    // class that hides the toolbar/list/diff so the fresh panel is visible.
    panel.classList.remove("review-subpage-open");
    panel.innerHTML = `<div class="si-review-toolbar">
      <div class="settings-dropdown-wrap si-review-filter-wrap">
        <button class="settings-dropdown-trigger" type="button">
          <span>${this.esc(t(getState().activeWorkspace ? "sessionInner.reviewAllChanges" : "sessionInner.reviewLastRound"))}</span>
          ${lucideIcon("chevron-down", "lucide settings-dropdown-chevron")}
        </button>
        <div class="settings-dropdown"></div>
      </div>
      <div class="settings-dropdown-wrap si-review-branch-wrap">
        <button class="settings-dropdown-trigger input-selector si-review-branch-trigger" type="button" data-tooltip="${this.esc(t("sessionInner.reviewBranch"))}">
          <span class="input-selector-label"><span class="si-review-branch-name"></span></span>
        </button>
        <div class="settings-dropdown si-review-branch-dropdown" style="min-width:160px"></div>
      </div>
      <div class="si-review-toolbar-actions">
        <button class="settings-dropdown-trigger si-review-icon-btn si-review-refresh-btn" type="button" data-tooltip="${this.esc(t("sessionInner.reviewRefresh"))}">
          ${lucideIcon("refresh-cw", "lucide lucide-sm")}
        </button>
        <div class="settings-dropdown-wrap si-review-menu-wrap">
          <button class="settings-dropdown-trigger si-review-icon-btn si-review-menu-trigger" type="button" data-tooltip="${this.esc(t("sessionInner.reviewMenuTitle"))}">
            ${lucideIcon("more-horizontal", "lucide lucide-sm")}
          </button>
          <div class="settings-dropdown si-review-menu-dropdown"></div>
        </div>
      </div>
</div>
<div class="si-empty-center" style="display:none"></div>
<div class="si-review-wrap" style="display:none">
      <div class="si-review-body">
        <div class="si-review-diff"></div>
        <div class="si-review-divider ea-resize-sash"></div>
        <div class="si-review-tree">
          <div class="si-review-commit-box" style="display:none">
            <textarea class="si-review-commit-input" rows="2" placeholder="${this.esc(t("sessionInner.reviewCommitPrompt"))}"></textarea>
            <button class="si-review-commit-btn" type="button" data-tooltip="Ctrl+Enter" disabled>
              ${lucideIcon("circle-check", "lucide lucide-xs")}
              <span>${this.esc(t("sessionInner.reviewCommitBtn"))}</span>
            </button>
          </div>
          <div class="si-review-tree-scroll" data-native-scrollbar></div>
        </div>
      </div>
    </div>
    <div class="si-review-subpage" hidden></div>`;

    // Initialize toolbar icons immediately (before load() completes)
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: panel });
    }

    const diffEl = panel.querySelector(".si-review-diff") as HTMLElement;
    // The scroll container: the tree/commit-box column is `.si-review-tree`
    // (flex column), and `.si-review-tree-scroll` is the single scrolling
    // element that hosts the rendered change list.
    const reviewTreeEl = panel.querySelector(".si-review-tree") as HTMLElement;
    const treeEl = panel.querySelector(".si-review-tree-scroll") as HTMLElement;
    const commitBox = panel.querySelector(".si-review-commit-box") as HTMLElement;
    const commitInput = panel.querySelector(".si-review-commit-input") as HTMLTextAreaElement;
    const commitBtn = panel.querySelector(".si-review-commit-btn") as HTMLButtonElement;
    this._reviewDiffEl = diffEl;
    const toolbar = panel.querySelector(".si-review-toolbar") as HTMLElement;
    const modeWrap = panel.querySelector(".si-review-filter-wrap") as HTMLElement;
    const modeTrigger = modeWrap.querySelector(".settings-dropdown-trigger") as HTMLElement;
    const modeLabel = modeTrigger.querySelector("span") as HTMLElement;
    const modeDropdown = modeWrap.querySelector(".settings-dropdown") as HTMLElement;
    const branchWrap = panel.querySelector(".si-review-branch-wrap") as HTMLElement;
    const branchTrigger = branchWrap.querySelector(".settings-dropdown-trigger") as HTMLButtonElement;
    const branchLabel = branchWrap.querySelector(".si-review-branch-name") as HTMLElement;
    const branchDropdown = branchWrap.querySelector(".settings-dropdown") as HTMLElement;
    const refreshBtn = panel.querySelector(".si-review-refresh-btn") as HTMLButtonElement;
    const toolbarActions = panel.querySelector(".si-review-toolbar-actions") as HTMLElement;
    const menuWrap = panel.querySelector(".si-review-menu-wrap") as HTMLElement;
    const menuTrigger = menuWrap.querySelector(".settings-dropdown-trigger") as HTMLButtonElement;
    const menuDropdown = menuWrap.querySelector(".settings-dropdown") as HTMLElement;
    // The inline commit box (source-control pane header) replaced the old
    // modal commit overlay; `commitInput` / `commitBtn` are wired below.
    const emptyEl = panel.querySelector(".si-empty-center") as HTMLElement;
    const wrapEl = panel.querySelector(".si-review-wrap") as HTMLElement;
    const subpageEl = panel.querySelector(".si-review-subpage") as HTMLElement;

    // ── Review sub-pages (model-config style drill-down) ──────────────────
    // Git forms open a full-panel sub-view with a back header; destructive
    // confirmations use the inline Dialog docked inside the panel. The DOM of
    // toolbar/list/diff stays intact underneath (`review-subpage-open` hides
    // it via CSS), so backing out returns to the exact live review state.
    const dismissReviewSubpage = () => {
      subpageEl.innerHTML = "";
      subpageEl.hidden = true;
      panel.classList.remove("review-subpage-open");
    };
    const closeReviewSubpage = () => dismissReviewSubpage();

    interface ReviewFormField {
      name: string;
      label: string;
      placeholder?: string;
      value?: string;
      required?: boolean;
      multiline?: boolean;
      rows?: number;
      browse?: boolean;
      hint?: (values: Record<string, string>) => string;
    }
    interface ReviewSubpageUi {
      setBusy: (busy: boolean, busyLabel?: string) => void;
      setError: (msg: string) => void;
      render: (html: string) => HTMLElement;
      close: () => void;
    }

    const openReviewSubpage = (title: string): HTMLElement => {
      document.querySelectorAll(".settings-dropdown.open").forEach((dd) => dd.classList.remove("open"));
      panel.classList.add("review-subpage-open");
      subpageEl.hidden = false;
      subpageEl.innerHTML = `
        <div class="si-review-subpage-head">
          <button class="si-review-subpage-back" type="button" data-tooltip="${this.esc(t("common.back"))}">${lucideIcon("arrow-left", "lucide lucide-sm")}</button>
          <span class="si-review-subpage-title">${this.esc(title)}</span>
        </div>
        <div class="si-review-subpage-scroll"></div>`;
      if (typeof (window as any).lucide !== "undefined") (window as any).lucide.createIcons({ root: subpageEl });
      const back = subpageEl.querySelector(".si-review-subpage-back") as HTMLButtonElement;
      back.addEventListener("click", () => closeReviewSubpage());
      return subpageEl.querySelector(".si-review-subpage-scroll") as HTMLElement;
    };

    // Confirmation through the shared inline Dialog docked inside the review
    // panel itself (never discards immediately, never docks over chat).
    const reviewConfirm = (title: string, message: string, primaryLabel: string): Promise<boolean> =>
      Dialog.confirmIn(panel, title, message, { primary: primaryLabel });

    const openReviewForm = (spec: {
      title: string;
      description?: string;
      fields: ReviewFormField[];
      submitLabel: string;
      onSubmit: (values: Record<string, string>, ui: ReviewSubpageUi) => Promise<boolean | string | void>;
    }): void => {
      const scroll = openReviewSubpage(spec.title);
      const backBtn = subpageEl.querySelector(".si-review-subpage-back") as HTMLButtonElement;
      const fieldHtml = (f: ReviewFormField) => {
        const id = `si-rv-f-${f.name}`;
        const req = f.required ? ` <span class="model-form-required">*</span>` : "";
        const control = f.multiline
          ? `<textarea id="${id}" class="model-form-input" rows="${f.rows || 3}" placeholder="${this.esc(f.placeholder || "")}">${this.esc(f.value || "")}</textarea>`
          : `<input id="${id}" class="model-form-input" type="text" placeholder="${this.esc(f.placeholder || "")}" value="${this.esc(f.value || "")}" autocomplete="off" />`;
        return `<div class="model-form-row">
          <label class="model-form-label" for="${id}">${this.esc(f.label)}${req}</label>
          <div class="si-review-field-row">${control}${f.browse ? `<button type="button" class="btn si-review-browse" data-browse="${this.esc(f.name)}">${this.esc(t("settings.chooseFolder"))}</button>` : ""}</div>
          ${f.hint ? `<div class="si-review-form-hint" data-hint="${this.esc(f.name)}"></div>` : ""}
        </div>`;
      };
      scroll.innerHTML = `<div class="si-review-subpage-body">
        <form class="si-review-form" novalidate>
          ${spec.description ? `<p class="si-review-subpage-desc">${this.esc(spec.description)}</p>` : ""}
          ${spec.fields.map(fieldHtml).join("")}
          <div class="si-review-form-error" hidden></div>
          <div class="si-review-form-actions">
            <button type="button" class="btn" data-form-cancel>${this.esc(t("common.cancel"))}</button>
            <button type="submit" class="btn btn--primary">${this.esc(spec.submitLabel)}</button>
          </div>
        </form>
      </div>`;
      const form = scroll.querySelector("form") as HTMLFormElement;
      const errEl = scroll.querySelector(".si-review-form-error") as HTMLElement;
      const submitBtn = form.querySelector('button[type="submit"]') as HTMLButtonElement;
      const controls: Record<string, HTMLInputElement | HTMLTextAreaElement> = {};
      for (const f of spec.fields) {
        controls[f.name] = form.querySelector(`#si-rv-f-${CSS.escape(f.name)}`) as HTMLInputElement | HTMLTextAreaElement;
      }
      const values = (): Record<string, string> => {
        const v: Record<string, string> = {};
        for (const f of spec.fields) v[f.name] = (controls[f.name]?.value || "").trim();
        return v;
      };
      const updateHints = () => {
        const v = values();
        for (const f of spec.fields) {
          if (!f.hint) continue;
          const hintEl = scroll.querySelector(`[data-hint="${CSS.escape(f.name)}"]`) as HTMLElement | null;
          if (!hintEl) continue;
          const text = f.hint(v);
          hintEl.textContent = text;
          hintEl.hidden = !text;
        }
      };
      let busy = false;
      const ui: ReviewSubpageUi = {
        setBusy(next, busyLabel) {
          busy = next;
          backBtn.disabled = next;
          for (const el of Object.values(controls)) el.disabled = next;
          for (const btn of Array.from(scroll.querySelectorAll<HTMLButtonElement>(".si-review-browse, [data-form-cancel]"))) btn.disabled = next;
          submitBtn.disabled = next;
          submitBtn.textContent = next && busyLabel ? busyLabel : spec.submitLabel;
        },
        setError(msg) {
          errEl.textContent = msg;
          errEl.hidden = !msg;
        },
        render(html) {
          scroll.innerHTML = `<div class="si-review-subpage-body">${html}</div>`;
          if (typeof (window as any).lucide !== "undefined") (window as any).lucide.createIcons({ root: scroll });
          backBtn.disabled = false;
          return scroll.firstElementChild as HTMLElement;
        },
        close() { closeReviewSubpage(); },
      };
      for (const f of spec.fields) {
        controls[f.name]?.addEventListener("input", updateHints);
      }
      scroll.querySelectorAll<HTMLButtonElement>(".si-review-browse").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const name = btn.dataset.browse || "";
          const dir = await (window as any).electronAPI?.pickDirectory?.();
          if (!dir || !controls[name]) return;
          controls[name].value = dir;
          controls[name].dispatchEvent(new Event("input", { bubbles: true }));
        });
      });
      form.querySelector("[data-form-cancel]")?.addEventListener("click", () => closeReviewSubpage());
      for (const ta of Array.from(form.querySelectorAll<HTMLTextAreaElement>("textarea.model-form-input"))) {
        ta.addEventListener("keydown", (e) => {
          if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); form.requestSubmit(); }
        });
      }
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (busy) return;
        const v = values();
        for (const f of spec.fields) {
          if (f.required && !v[f.name]) {
            ui.setError(t("common.requiredField", { field: f.label }));
            controls[f.name]?.focus();
            return;
          }
        }
        ui.setError("");
        ui.setBusy(true);
        let result: boolean | string | void;
        try { result = await spec.onSubmit(v, ui); } catch (err) { result = err instanceof Error ? err.message : String(err); }
        if (result === true) { closeReviewSubpage(); return; }
        if (typeof result === "string" && result) ui.setError(result);
        if (subpageEl.contains(form)) ui.setBusy(false);
      });
      updateHints();
      const first = controls[spec.fields[0]?.name];
      setTimeout(() => first?.focus(), 0);
    };

    const api = (window as any).electronAPI;
    const workspace = getState().activeWorkspace;

    interface StatusEntry {
      /** Repo-relative path of the file as it exists now (rename destination). */
      path: string;
      /** HEAD-side path of a rename/copy entry; empty for ordinary entries. */
      oldPath?: string;
      staged: string;
      unstaged: string;
    }

    /** Which source-control sections the tree renders for the current filter:
     *  "both" (all changes), "staged", "unstaged", or "plain" (single list
     *  without sections — the artifact view). */
    type TreeMode = "both" | "staged" | "unstaged" | "plain";

    const badgeLetter = (ch: string): ReviewBadge => {
      switch (ch) {
        case "A": return "A";
        case "D": return "D";
        case "R":
        case "C": return "R";
        case "U":
        case "?": return "U";
        default: return "M";
      }
    };

    let currentReviewPath: string | undefined;
    let cachedBranch = "";
    let cachedEntries: StatusEntry[] | null = null;
    // Branch switcher state: local branches for the inline model-selector-style
    // branch picker, plus a guard against double-firing checkout.
    interface BranchItem { name: string; current: boolean; upstream?: string }
    let cachedBranches: BranchItem[] | null = null;
    let switchingBranch = false;
    // Last change list handed to the tree renderer (section collapse /
    // view-as-tree toggles rebuild the list from this without re-running git).
    let lastTree: { entries: StatusEntry[]; activePath?: string; mode: TreeMode } | null = null;
    let committing = false;

    // One content renderer for the diff pane's "no file selected" states (the
    // "no changes" empty state, the git summary hints, the branch switcher
    // notices): swap content, reset scroll, hydrate the lucide icons.
    const showDiffState = (html: string) => {
      EALoader.destroyMounted(diffEl);
      diffEl.innerHTML = html;
      diffEl.scrollTop = 0;
      diffEl.scrollLeft = 0;
      this.hydrateLucide(diffEl);
    };

    // "Show Git Output" log: every Git command run from this panel records its
    // label, timestamp, and output/error here; the diff pane renders them as a
    // header plus one `.rv-card` per command (shared empty state when empty).
    type GitOutputEntry = { stamp: string; command: string; text: string; isError: boolean };
    const gitOutput: GitOutputEntry[] = [];
    let gitOutputOpen = false;
    const renderGitOutput = () => {
      if (!gitOutputOpen) return;
      if (gitOutput.length === 0) {
        showDiffState(emptyState("terminal", t("sessionInner.reviewGitOutputEmpty")));
        return;
      }
      const entries = gitOutput.map((entry) =>
        `<div class="rv-card si-review-git-output-card${entry.isError ? " is-error" : ""}">`
        + `<div class="rv-card-head si-review-git-output-cmd">`
        + `<span class="si-review-git-output-prompt">$</span>`
        + `<span class="rv-card-name">git ${this.esc(entry.command)}</span>`
        + `<span class="si-review-git-output-stamp">${this.esc(entry.stamp)}</span>`
        + `</div>`
        + `<pre class="si-review-git-output-body">${this.esc(entry.text)}</pre>`
        + `</div>`
      ).join("");
      showDiffState(
        `<div class="si-review-git-output-wrap">`
        + `<div class="si-review-git-output-head">`
        + lucideIcon("terminal", "si-review-git-output-icon")
        + `<span class="si-review-git-output-title">${this.esc(t("sessionInner.reviewShowGitOutput"))}</span>`
        + `<span class="si-review-git-output-count">${gitOutput.length}</span>`
        + `</div>`
        + entries
        + `</div>`,
      );
    };
    const noteGitOutput = (label: string, res: { output?: string; error?: string } | undefined) => {
      const stamp = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
      const isError = !!res?.error;
      const text = isError ? String(res?.error) : ((res?.output || "").trim() || "ok");
      gitOutput.unshift({ stamp, command: label, text, isError });
      if (gitOutput.length > 100) gitOutput.length = 100;
      renderGitOutput();
    };

    // Concise file-count summary: the shared empty-state helpers + review icon.
    const gitCountSummary = (count: number): string =>
      emptyCenter(
        lucideIcon("circle-check", "si-review-summary-icon")
        + emptyTitle(this.esc(t("sessionInner.reviewChangedFiles", { n: String(count) }))),
      );

    // Branch switcher trigger + menu. Reuses the composer model selector's
    // `.input-selector` trigger variant (borderless label) and the shared menu
    // item grammar.
    const updateBranchTrigger = (): void => {
      branchLabel.textContent = cachedBranch || t("sessionInner.reviewBranch");
      branchTrigger.dataset.tooltip = cachedBranch
        ? `${t("sessionInner.reviewBranch")}: ${cachedBranch}`
        : t("sessionInner.reviewBranch");
    };
    const buildBranchDropdown = (): void => {
      const branches = cachedBranches || [];
      if (branches.length === 0) {
        branchDropdown.innerHTML = `<div class="settings-dropdown-item si-review-branch-empty" aria-disabled="true">${this.esc(t("sessionInner.reviewNoBranches"))}</div>`;
      } else {
        branchDropdown.innerHTML = branches.map((b) => {
          const isCurrent = b.name === cachedBranch || b.current;
          return `<div class="settings-dropdown-item si-review-branch-item${isCurrent ? " selected" : ""}" data-branch="${this.esc(b.name)}"${b.upstream ? ` title="${this.esc(b.name + " → " + b.upstream)}"` : ""}>
            <span class="si-review-branch-item-name">${this.esc(b.name)}</span>
            ${isCurrent ? statusDot("status-dot--selected") : ""}
          </div>`;
        }).join("");
      }
    };

    const parseStatus = (output: string): { branch: string; entries: StatusEntry[] } => {
      const lines = output.split("\n").filter((l) => l.trim());
      let branch = "";
      const entries: StatusEntry[] = [];
      for (const rawLine of lines) {
        const line = rawLine.replace(/\r$/, "");
        if (line.startsWith("## ")) {
          let b = line.slice(3).split("...")[0].trim();
          // A freshly initialized repo has no commit yet: git reports the
          // unborn branch as "No commits yet on <branch>". Keep the branch
          // name so the toolbar shows it instead of the whole sentence.
          const unborn = /^No commits yet on (.+)$/i.exec(b);
          if (unborn) b = unborn[1];
          branch = b;
          continue;
        }
        if (line.length < 3) continue;
        const staged = line[0];
        const unstaged = line[1];
        let rest = line.slice(3);
        let oldPath: string | undefined;
        // `git status --porcelain` writes renames and copies as
        // "old -> new" (each side C-quoted when needed).  The request path
        // must be the destination; the old path is only needed to let git
        // pair the two sides when rendering the diff.
        if (staged === "R" || staged === "C" || unstaged === "R" || unstaged === "C") {
          const split = splitRenameEntry(rest);
          if (split) {
            oldPath = unquoteGitPath(split.old);
            rest = split.next;
          }
        }
        const path = unquoteGitPath(rest);
        // Skip directory entries (trailing / from git status)
        if (path && !path.endsWith("/")) entries.push({ path, oldPath, staged, unstaged });
      }
      return { branch, entries };
    };

    // VS Code-style change list: "Staged Changes" (index column) and
    // "Changes" (worktree column, untracked included) sections, each with
    // header actions and per-row stage/unstage/discard buttons; `mode` scopes
    // the sections to the active filter.
    const buildTree = (entries: StatusEntry[], activePath?: string, mode: TreeMode = "both"): HTMLElement => {
      const treeCacheKey = `${mode}|${this._reviewViewAsTree ? 1 : 0}|${this._reviewSecCollapsed.staged ? 1 : 0}${this._reviewSecCollapsed.changes ? 1 : 0}|${activePath || ""}\n` + entries.map((e) => `${e.staged}${e.unstaged}:${e.path}`).join("\n");
      const cachedTree = this._reviewTreeCache.get(treeCacheKey);
      if (cachedTree) return cachedTree;
      if (entries.length === 0) {
        const empty = document.createElement("div");
        empty.innerHTML = this.reviewEmptyMarkup();
        return empty;
      }
      const rows: ReviewTreeEntry[] = [];
      if (mode === "plain") {
        for (const e of entries) {
          const untracked = e.staged === "?" && e.unstaged === "?";
          const staged = e.staged !== " " && e.staged !== "?";
          rows.push({ path: e.path, badge: untracked ? "U" : badgeLetter(staged ? e.staged : e.unstaged) });
        }
      } else {
        for (const e of entries) {
          const staged = e.staged !== " " && e.staged !== "?";
          if (staged && (mode === "both" || mode === "staged")) {
            rows.push({ path: e.path, badge: badgeLetter(e.staged), section: "staged" });
          }
          if (mode === "both" || mode === "unstaged") {
            const untracked = e.staged === "?" && e.unstaged === "?";
            if (untracked) rows.push({ path: e.path, badge: "U", section: "changes" });
            else if (e.unstaged !== " ") rows.push({ path: e.path, badge: badgeLetter(e.unstaged), section: "changes" });
          }
        }
      }
      const el = buildReviewTreeEl(rows, activePath, {
        viewAsTree: this._reviewViewAsTree,
        collapsed: this._reviewSecCollapsed,
      });
      this.cachePutEl(this._reviewTreeCache, treeCacheKey, el);
      return el;
    };

    // Rebuild only the change list (section collapse / view-as-tree toggles).
    const renderTree = () => {
      if (!lastTree) return;
      treeEl.replaceChildren(buildTree(lastTree.entries, lastTree.activePath, lastTree.mode));
      this.hydrateLucide(treeEl);
    };

    const load = async (filePath?: string, forceRefresh = false) => {
      const requestSeq = ++this._reviewRequestSeq;
      gitOutputOpen = false;
      const ws = getState().activeWorkspace;
      // Reset per-panel view toggles when the underlying conversation, workspace
      // or mode changes, so one session's collapse/split state isn't carried into
      // another. Key = workspace + mode + session id.
      const st = getState();
      const ctxKey = `${ws || ""}|${st.workspaceMode || ""}|${st.sessionId || ""}`;
      if (ctxKey !== this._reviewContextKey) {
        this._reviewContextKey = ctxKey;
        // Re-seed from Settings rather than forcing `false`: the stored values
        // are the default this panel opens with, and resetting to `false` here
        // silently discarded the user's choice on the very first load.
        const changed = this._seedReviewToggles();
        if (changed) applyContainerClasses();
      }
      const showEmptyState = (html: string) => {
        if (requestSeq !== this._reviewRequestSeq) return;
        wrapEl.style.display = "none";
        emptyEl.style.display = "flex";
        emptyEl.innerHTML = html;
        // In normal mode (no workspace) the toolbar holds no controls; hide it
        // entirely so its border-bottom divider doesn't render as a stray line.
        toolbar.style.display = ws ? "" : "none";
        toolbar.style.borderBottom = "none";
        if (typeof (window as any).lucide !== "undefined") {
          (window as any).lucide.createIcons({ root: panel });
        }
      };
      // The one empty state for the diff pane (summary view, artifact with no
      // captured content, empty diff).  Hydrate lucide placeholders in the same
      // pass so every empty state looks identical.
      const showDiffEmpty = () => showDiffState(this.reviewEmptyMarkup());

      // Update mode trigger label
      const labelMap: Record<string, string> = {
        all: t("sessionInner.reviewAllChanges"),
        unstaged: t("sessionInner.reviewUnstaged"),
        staged: t("sessionInner.reviewStaged"),
        lastRound: t("sessionInner.reviewLastRound"),
      };
      modeLabel.textContent = labelMap[this._reviewFilter] || t("sessionInner.reviewLastRound");
      branchWrap.style.display = ws && this._reviewFilter !== "lastRound" ? "" : "none";
      // In normal mode (no workspace) the toolbar holds no Git controls; hide
      // the trailing cluster like the branch switcher.
      toolbarActions.style.display = ws ? "" : "none";
      // Sync dropdown selections
      modeDropdown.querySelectorAll(".settings-dropdown-item").forEach((el) => {
        el.classList.toggle("selected", el.getAttribute("data-filter") === this._reviewFilter);
      });

      // "Changes" view: show every artifact recorded in this conversation
      // (any round), so the user can inspect each recorded change's diff
      // regardless of which AI round first produced it.
      if (this._reviewFilter === "lastRound") {
        const arts = getState().artifacts;
        if (arts.length === 0) {
          showEmptyState(this.reviewEmptyInner());
          return;
        }
        // Every recorded change is shown, most recent first.
        const roundArts = [...arts].reverse();
        // An artifact pinned via the summary-panel "eye" button may belong to
        // an older round (or was already committed); always include it so the
        // review shows exactly the change that was clicked.
        if (this._reviewArtifact && !roundArts.some((a) => a.path === this._reviewArtifact!.path)) {
          roundArts.push(this._reviewArtifact);
        }
        if (requestSeq !== this._reviewRequestSeq) return;
        wrapEl.style.display = "flex";
        emptyEl.style.display = "none";
        toolbar.style.display = ws ? "" : "none";
        toolbar.style.borderBottom = ws ? "" : "none";
        const targetPath = filePath || roundArts[0]?.path || "";
        const currentArtifact = roundArts.find((a: ArtifactItem) => a.path === targetPath) || null;
        // Workspace-parity rendering: artifacts flow through the exact same
        // tree + diff pipeline as git changes (buildTree + mountReviewDiff), so
        // both modes look and behave identically. Artifacts without a captured
        // diff fall back to their real on-disk content rendered as a new-file
        // diff instead of a bare info card.
        const artifactEntries: StatusEntry[] = roundArts.map((a: ArtifactItem) => ({
          path: a.path,
          staged: a.tool === "file_write" || a.tool === "write_file" || a.tool === "writeFile" ? "?" : " ",
          unstaged: "M",
        }));
        commitBox.style.display = "none";
        lastTree = { entries: artifactEntries, activePath: targetPath, mode: "plain" };
        treeEl.replaceChildren(buildTree(artifactEntries, targetPath, "plain"));
        if (currentArtifact) {
          diffEl.innerHTML = "";
          EALoader.mountCentered(diffEl);
          const diffText = await this.artifactDiffText(currentArtifact);
          if (requestSeq !== this._reviewRequestSeq) return;
          EALoader.destroyMounted(diffEl);
          if (diffText) this.mountReviewDiff(diffEl, diffText, { fileName: currentArtifact.path });
          else showDiffEmpty();
        } else {
          showDiffEmpty();
        }
        if (typeof (window as any).lucide !== "undefined") {
          // Only the freshly rebuilt tree needs icons created; scanning the
          // whole panel (and a potentially huge diff body) is wasted layout.
          (window as any).lucide.createIcons({ root: treeEl });
        }
        return;
      }

      // (lastRound already handled above — only git filters reach here)

      if (!ws) {
        showEmptyState(emptyState("git-pull-request", t("sessionInner.reviewNoChanges")));
        return;
      }
      if (!api) {
        showEmptyState(emptyState("alert-circle", t("sessionInner.apiNotAvailable")));
        return;
      }

      // Show loading state before potentially slow git operations
      wrapEl.style.display = "flex";
      toolbar.style.borderBottom = "";
      emptyEl.style.display = "none";
      diffEl.innerHTML = "";
      EALoader.mountCentered(diffEl);
      if (!cachedEntries || forceRefresh) {
        treeEl.innerHTML = "";
      }

      // Refresh the local branches for the switcher at the left of the
      // review toolbar.
      if (!cachedBranches || forceRefresh) {
        const br: any = await api.gitBranches(ws);
        if (requestSeq !== this._reviewRequestSeq) return;
        cachedBranches = !br?.error && Array.isArray(br?.branches) ? br.branches : [];
        if (!br?.error && br?.current) cachedBranch = br.current;
      }

      if (!cachedEntries || forceRefresh) {
        const statusRes = await api.gitStatus(ws);
        if (requestSeq !== this._reviewRequestSeq) return;
        if (statusRes.error) {
          showEmptyState(emptyState("alert-triangle", this.esc(statusRes.error)));
          return;
        }
        // Not a Git repository: offer the VS Code-style "Initialize
        // Repository" action instead of only a message.
        if (statusRes.in_repo === false) {
          showEmptyState(this.reviewNoRepoMarkup());
          return;
        }

        const { branch, entries } = parseStatus(statusRes.output);
        if (!branch && entries.length === 0) {
          showEmptyState(this.reviewNoRepoMarkup());
          return;
        }
        if (branch) cachedBranch = branch;
        cachedEntries = entries;
      }
      updateBranchTrigger();
      buildBranchDropdown();
      const entries = cachedEntries || [];

      // Apply filter to entries
      let filteredEntries = entries;
      if (this._reviewFilter === "unstaged") {
        filteredEntries = entries.filter((e: StatusEntry) => e.unstaged !== " ");
      } else if (this._reviewFilter === "staged") {
        filteredEntries = entries.filter((e: StatusEntry) => e.staged !== " " && e.staged !== "?");
      }

      // When the active filter matches no entries, show an empty state
      // instead of closing the panel. Closing it (closeReviewTab) made the
      // panel "kick out" whenever the status cache lagged behind a fresh
      // `git add` (e.g. a newly staged file still read as unstaged), which
      // looked like staged files disappeared for no reason.
      if (filteredEntries.length === 0 && !filePath) {
        showEmptyState(this.reviewEmptyInner());
        return;
      }

      // Inline commit box belongs to the working-tree review.
      commitBox.style.display = "";
      syncCommitBtn();

      const treeMode: TreeMode = this._reviewFilter === "staged"
        ? "staged"
        : this._reviewFilter === "unstaged"
          ? "unstaged"
          : "both";
      lastTree = { entries: filteredEntries, activePath: filePath, mode: treeMode };
      treeEl.replaceChildren(buildTree(filteredEntries, filePath, treeMode));

      if (filePath) {
        currentReviewPath = filePath;
        diffEl.innerHTML = "";
        EALoader.mountCentered(diffEl);
        // The diff follows the active filter (all / unstaged / staged).  A
        // rename or copy must pass its HEAD-side path too: limited to the
        // new path alone git cannot pair the two sides and prints the whole
        // file as a brand-new addition (or nothing at all for a pure rename).
        const oldPath = entries.find((e) => e.path === filePath)?.oldPath;
        const diffRes = await api.gitDiff(ws, this._reviewFilter, filePath, oldPath);
        if (requestSeq !== this._reviewRequestSeq) return;
        if (diffRes.error) {
          showDiffState(emptyState("alert-triangle", this.esc(diffRes.error)));
        } else {
          // "Load full file" (default): merge the on-disk file content into
          // the compact diff so unchanged lines are shown as context too.
          // "Do not load full file": keep the compact hunk-only view.
          let diffOut = diffRes.output;
          if (this._reviewFullFile && diffOut && !/^(Binary files |GIT binary patch)/.test(diffOut)) {
            try {
              // git status/diff report repo-relative paths; readFile needs an
              // absolute one resolved against the workspace root.
              const absPath = /^[a-zA-Z]:[\\/]/.test(filePath) || filePath.startsWith("/")
                ? filePath.replace(/\\/g, "/")
                : `${ws.replace(/[/\\]+$/, "")}/${filePath.replace(/\\/g, "/")}`;
              // Full-file context is a convenience, not a reason to shuttle a
              // multi-megabyte generated/minified file through IPC and layout.
              // Above this budget the compact hunk diff is shown instead.
              const stat = api.statFile ? await api.statFile(absPath) : null;
              if (!stat || stat.size <= 4_000_000) {
                const fr = await api.readFile(absPath);
                if (fr && !fr.is_binary && typeof fr.content === "string" && fr.content) {
                  diffOut = expandDiffToFullFile(diffOut, fr.content, this._reviewMaxLines());
                }
              }
            } catch { /* fall back to compact diff */ }
          }
          EALoader.destroyMounted(diffEl);
          this.mountReviewDiff(diffEl, diffOut);
        }
      } else {
        currentReviewPath = undefined;
        // Summary view: never claim "no changes" while the tree lists files.
        // Just the Git mark + concise file count; no extra hint sentence.
        if (filteredEntries.length > 0) showDiffState(gitCountSummary(filteredEntries.length));
        else showDiffEmpty();
      }

      if (requestSeq !== this._reviewRequestSeq) return;
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: treeEl });
      }
    };

    this._reviewLoad = load;

    /** Re-read status/branches after a mutating git action and re-render. */
    const reloadReview = async (resetSelection = false) => {
      cachedEntries = null;
      cachedBranches = null;
      if (resetSelection) currentReviewPath = undefined;
      await load(resetSelection ? undefined : currentReviewPath, true);
    };

    /** Log a git op and, when it changed the worktree/index, reload the panel. */
    const afterGitOp = (label: string, res: { output?: string; error?: string } | undefined, opts?: { reload?: boolean }) => {
      noteGitOutput(label, res);
      if (res?.error) {
        showToast(String(res.error), "", "error", t("sessionInner.tabReview"));
        return;
      }
      if (opts?.reload !== false) void reloadReview(false);
    };

    // Per-row / per-section actions delegated from the tree: stage, unstage,
    // discard (single file or every change in the section).
    // A staged rename in git's index is TWO entries: deletion of oldPath +
    // addition of path. Unstaging/staging only `path` leaves the oldPath
    // deletion staged as a stray `D` (and the new file untracked). Always
    // pass BOTH sides of a rename to git stage/unstage/discard.
    const entryPaths = (e: StatusEntry): string[] =>
      e.oldPath && e.oldPath !== e.path ? [e.oldPath, e.path] : [e.path];
    const rowPaths = (path: string): string[] => {
      const entry = lastTree?.entries.find((e) => e.path === path) || cachedEntries?.find((e) => e.path === path);
      return entry ? entryPaths(entry) : [path];
    };
    // Section-scoped paths: a section button only affects files that currently
    // belong to that section (discarding "Changes" must never wipe staged
    // files, and vice versa).
    const sectionPaths = (section?: ReviewSection): string[] | undefined => {
      if (!section || !lastTree) return undefined;
      const out = new Set<string>();
      for (const e of lastTree.entries) {
        const staged = e.staged !== " " && e.staged !== "?";
        const untracked = e.staged === "?" && e.unstaged === "?";
        if (section === "staged" && staged) for (const p of entryPaths(e)) out.add(p);
        else if (section === "changes" && (untracked || e.unstaged !== " ")) for (const p of entryPaths(e)) out.add(p);
      }
      return [...out];
    };

    const handleTreeAction = async (act: string, path?: string, section?: ReviewSection): Promise<void> => {
      const ws = getState().activeWorkspace;
      const api = (window as any).electronAPI;
      if (!ws || !api) return;
      if (act === "stage" || act === "unstage" || act === "stage-all" || act === "unstage-all") {
        const all = act.endsWith("-all");
        const paths = all ? sectionPaths(section) : (path ? rowPaths(path) : undefined);
        if (paths && paths.length === 0) return;
        const res = act.startsWith("stage") ? await api.gitStage(ws, paths) : await api.gitUnstage(ws, paths);
        afterGitOp(act, res);
        return;
      }
      if (act === "discard" || act === "discard-all") {
        const all = act === "discard-all";
        const paths = all ? sectionPaths(section) : (path ? rowPaths(path) : undefined);
        // Never pass an empty array to gitDiscard (backend treats [] as "all").
        if (paths && paths.length === 0) return;
        const ok = await reviewConfirm(
          t(all ? "sessionInner.reviewDiscardAllConfirmTitle" : "sessionInner.reviewDiscardConfirmTitle"),
          t(all ? "sessionInner.reviewDiscardAllConfirmMsg" : "sessionInner.reviewDiscardConfirmMsg", { path: path || "" }),
          t("sessionInner.reviewDiscardBtn"),
        );
        if (!ok) return;
        const res = await api.gitDiscard(ws, paths);
        afterGitOp(act, res);
      }
    };

    // One delegated handler for the panel's lifetime. The tree is rebuilt on
    // every git status/diff round, so rebinding listeners per row there both
    // re-walked the whole tree and piled up handlers on detached nodes.
    // Order matters: row action buttons and section headers live inside the
    // same container as file rows, so they are matched before `.rv-tree-file`.
    treeEl.addEventListener("click", (ev) => {
      const target = ev.target as HTMLElement | null;
      if (!target) return;
      const actBtn = target.closest<HTMLElement>(".rv-row-act");
      if (actBtn) {
        ev.stopPropagation();
        void handleTreeAction(actBtn.dataset.act || "", actBtn.dataset.path, actBtn.dataset.section as ReviewSection | undefined);
        return;
      }
      const secHead = target.closest<HTMLElement>(".rv-sec-head");
      if (secHead) {
        const sec = secHead.dataset.sectionToggle as ReviewSection | undefined;
        if (sec) {
          this._reviewSecCollapsed = { ...this._reviewSecCollapsed, [sec]: !this._reviewSecCollapsed[sec] };
          renderTree();
        }
        return;
      }
      const folder = target.closest<HTMLElement>(".rv-tree-folder");
      if (folder) {
        folder.closest<HTMLElement>(".rv-tree-dir")?.classList.toggle("rv-tree-dir--collapsed");
        return;
      }
      const row = target.closest<HTMLElement>(".rv-tree-file");
      const path = row?.dataset.path;
      if (path && this._reviewLoad) void this._reviewLoad(path, false);
    });

    // VS Code-style "Initialize Repository": the button only exists inside the
    // no-repo empty state, which is re-rendered on each load, so delegate on
    // the stable emptyEl container. A fresh `git init` leaves every file
    // untracked; dropping the caches makes the next load list them.
    let initializingRepo = false;
    const initRepo = async (): Promise<void> => {
      if (initializingRepo) return;
      const ws = getState().activeWorkspace;
      const api = (window as any).electronAPI;
      if (!ws || !api?.gitInit) return;
      const btn = emptyEl.querySelector<HTMLButtonElement>(".si-review-init-btn");
      if (btn) {
        btn.disabled = true;
        btn.textContent = t("sessionInner.reviewInitializing");
      }
      initializingRepo = true;
      let res: { output?: string; branch?: string; error?: string } | undefined;
      try {
        res = await api.gitInit(ws);
      } catch (e) {
        res = { error: String(e) };
      } finally {
        initializingRepo = false;
      }
      if (res?.error) {
        showToast(t("sessionInner.reviewInitFailed", { error: String(res.error) }), "", "error", t("sessionInner.tabReview"));
        if (btn) {
          btn.disabled = false;
          btn.textContent = t("sessionInner.reviewInitRepo");
        }
        return;
      }
      this._reviewTreeCache.clear();
      cachedEntries = null;
      cachedBranches = null;
      cachedBranch = res?.branch || "";
      currentReviewPath = undefined;
      await load(undefined, true);
    };
    emptyEl.addEventListener("click", (ev) => {
      const target = ev.target as HTMLElement | null;
      if (target?.closest(".si-review-init-btn")) void initRepo();
    });

    // Collapse the right-side file tree when the panel gets narrow so the
    // diff area can use the full width.
    const reviewBody = panel.querySelector(".si-review-body") as HTMLElement;
    const reviewTree = reviewTreeEl;
    const reviewDivider = panel.querySelector(".si-review-divider") as HTMLElement;
    const measureTree = () => {
      if (!reviewBody) return;
      reviewBody.classList.toggle("tree-collapsed", panel.clientWidth < 340);
    };
    const treeRo = new ResizeObserver(() => measureTree());
    this._reviewObservers.push(treeRo);
    treeRo.observe(panel);
    measureTree();

    // Draggable divider between diff and tree. The tree width is scoped to the
    // active workspace (workspace mode) or session (normal mode).
    if (reviewDivider && reviewTree) {
      const treeWidthKey = this._layoutStorageKey("review-tree-width");
      const restoredTreeWidth = readLayoutSize(
        treeWidthKey,
        240,
        150,
        560,
        LEGACY_REVIEW_TREE_WIDTH_KEY,
      );
      reviewTree.style.flex = `0 0 ${restoredTreeWidth}px`;
      this._reviewCleanups.push(bindResizeSash(reviewDivider, {
        min: 150,
        max: 560,
        getSize: () => reviewTree.offsetWidth,
        setSize: (w) => { reviewTree.style.flex = `0 0 ${w}px`; },
        onCommit: (w) => writeLayoutSize(treeWidthKey, w, LEGACY_REVIEW_TREE_WIDTH_KEY),
      }));
    }

    if (reviewBody) {
      // ── Ordinary wheel / trackpad: 100% native Chromium scrolling ────────
      // Plain vertical wheel is 100% native (no preventDefault on deltaY-dominant
      // events), so `.si-review-tree` and `.si-review-diff` scroll vertically on
      // hover without cross-talk. Horizontal intent (Shift+wheel or a trackpad's
      // deltaX-dominant gesture) is explicitly applied to the hovered card's
      // `.rv-code-scroll` so long lines always scroll sideways deterministically.
      const onHorizWheel = (e: WheelEvent) => {
        const target = e.target as Element | null;
        const codeScroller = target?.closest<HTMLElement>(".rv-code-scroll, .rv-split-side");
        if (!codeScroller) return;
        const wantX = e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY);
        if (!wantX) return;
        const dx = e.deltaX !== 0 ? e.deltaX : e.deltaY;
        if (!dx) return;
        e.preventDefault();
        codeScroller.scrollLeft += dx;
      };
      reviewBody.addEventListener("wheel", onHorizWheel, { passive: false });
      this._reviewCleanups.push(() => reviewBody.removeEventListener("wheel", onHorizWheel));

      // ── Middle-click toggle autoscroll: 2D (X+Y) custom loop ─────────────
      // Native AutoscrollController locks the container hit-tested at press,
      // so we suppress its default action and run one RAF loop that scrolls
      // whichever pane is under the cursor vertically and the hovered card's
      // `.rv-code-scroll` horizontally. Cursor stays the plain system arrow.
      let autoActive = false;
      let autoRaf = 0;
      let anchorX = 0;
      let anchorY = 0;
      let curX = 0;
      let curY = 0;
      let lastTick = 0;
      let remX = 0;
      let remY = 0;

      const targetPaneAt = (x: number, y: number): "tree" | "diff" => {
        if (!reviewTree || reviewBody.classList.contains("tree-collapsed")
          || reviewTree.offsetParent === null) return "diff";
        const tr = reviewTree.getBoundingClientRect();
        return (x >= tr.left && x <= tr.right && y >= tr.top && y <= tr.bottom) ? "tree" : "diff";
      };
      const scrollVertical = (pane: "tree" | "diff", dy: number): void => {
        if (pane === "tree") treeEl.scrollTop += dy;
        else diffEl.scrollTop += dy;
      };
      const scrollHorizontal = (x: number, y: number, dx: number): void => {
        const hit = document.elementFromPoint(x, y);
        const codeScroller = (hit && hit.closest<HTMLElement>(".rv-code-scroll, .rv-split-side"))
          || diffEl.querySelector<HTMLElement>(".rv-code-scroll");
        if (codeScroller) codeScroller.scrollLeft += dx;
      };
      const stopAuto = () => {
        if (!autoActive) return;
        autoActive = false;
        if (autoRaf) cancelAnimationFrame(autoRaf);
        autoRaf = 0;
        document.documentElement.classList.remove("review-autoscroll");
      };
      const tickAuto = (now: number) => {
        if (!autoActive) return;
        if (!panel.isConnected || !reviewBody.isConnected) {
          stopAuto();
          return;
        }
        const dt = Math.min(3, lastTick ? (now - lastTick) / 16.667 : 1);
        lastTick = now;
        const br = reviewBody.getBoundingClientRect();
        const clampedX = Math.max(br.left + 1, Math.min(br.right - 1, curX));
        const clampedY = Math.max(br.top + 1, Math.min(br.bottom - 1, curY));
        const pane = targetPaneAt(clampedX, clampedY);
        const dy = curY - anchorY;
        if (Math.abs(dy) > 5) {
          const mag = Math.min(32, (Math.abs(dy) - 5) * 0.22) * dt;
          remY += (dy > 0 ? 1 : -1) * mag;
          const stepY = Math.trunc(remY);
          remY -= stepY;
          if (stepY) scrollVertical(pane, stepY);
        }
        const dx = curX - anchorX;
        if (pane === "diff" && Math.abs(dx) > 5) {
          const mag = Math.min(32, (Math.abs(dx) - 5) * 0.22) * dt;
          remX += (dx > 0 ? 1 : -1) * mag;
          const stepX = Math.trunc(remX);
          remX -= stepX;
          if (stepX) scrollHorizontal(clampedX, clampedY, stepX);
        }
        autoRaf = requestAnimationFrame(tickAuto);
      };
      const startAuto = (x: number, y: number) => {
        anchorX = x;
        anchorY = y;
        curX = x;
        curY = y;
        remX = 0;
        remY = 0;
        autoActive = true;
        lastTick = 0;
        document.documentElement.classList.add("review-autoscroll");
        autoRaf = requestAnimationFrame(tickAuto);
      };

      const onPointerMove = (e: PointerEvent) => {
        if (autoActive) {
          curX = e.clientX;
          curY = e.clientY;
        }
      };
      const onPointerDown = (e: PointerEvent) => {
        if (e.button === 1) {
          e.preventDefault();
          e.stopPropagation();
          if (!reviewBody.isConnected) { stopAuto(); return; }
          if (autoActive) stopAuto();
          else if (reviewBody.contains(e.target as Node)) startAuto(e.clientX, e.clientY);
        } else if (e.button === 0 && autoActive) {
          stopAuto();
        }
      };
      const onAuxClick = (e: MouseEvent) => {
        if (e.button === 1 && reviewBody.contains(e.target as Node)) {
          e.preventDefault();
          e.stopPropagation();
        }
      };
      const onMouseDownCapture = (e: MouseEvent) => {
        if (e.button === 1 && (autoActive || reviewBody.contains(e.target as Node))) {
          e.preventDefault();
        }
      };
      const onKeyDown = (e: KeyboardEvent) => {
        if (e.key === "Escape" && autoActive) stopAuto();
      };
      const onBlur = () => stopAuto();

      window.addEventListener("pointermove", onPointerMove, { capture: true, passive: true });
      window.addEventListener("pointerdown", onPointerDown, { capture: true });
      window.addEventListener("auxclick", onAuxClick, { capture: true });
      window.addEventListener("mousedown", onMouseDownCapture, { capture: true, passive: false });
      window.addEventListener("keydown", onKeyDown, { capture: true });
      window.addEventListener("blur", onBlur);

      this._reviewCleanups.push(() => {
        stopAuto();
        window.removeEventListener("pointermove", onPointerMove, true);
        window.removeEventListener("pointerdown", onPointerDown, true);
        window.removeEventListener("auxclick", onAuxClick, true);
        window.removeEventListener("mousedown", onMouseDownCapture, true);
        window.removeEventListener("keydown", onKeyDown, true);
        window.removeEventListener("blur", onBlur);
      });
    }

    // Apply CSS-class-driven toggles to the diff container.
    const applyContainerClasses = () => {
      if (!this._reviewDiffEl) return;
      this._reviewDiffEl.classList.toggle("rv-wrap", this._reviewWrap && !this._reviewSplitView);
      this._reviewDiffEl.classList.remove("rv-split");
      this._reviewDiffEl.classList.toggle("rv-collapsed", this._reviewCollapsed);
    };
    applyContainerClasses();

    // Settings → Assist → Review must land on the mounted panel, not only on
    // the next one: expose the re-apply closure the settings push calls.
    this._reviewApply = () => {
      applyContainerClasses();
      if (currentReviewPath) load(currentReviewPath, true);
      else load(undefined, true);
    };

    // Move dropdowns to document.body so they escape the sidebar's stacking
    // context (transform) and overflow:clip. Position with fixed coords.
    const moveToBody = (dd: HTMLElement) => {
      if (dd.parentElement !== document.body) document.body.appendChild(dd);
      // A body-level portal outlives the panel that opened it, so the scope
      // host has to know to dismiss it when the conversation or view changes.
      registerSurface(dd, { scope: "ephemeral", onClose: () => dd.classList.remove("open") });
    };
    moveToBody(menuDropdown);
    moveToBody(branchDropdown);
    // Body-portalled dropdowns do not match the generic `:has(.open)` CSS
    // chevron rule, so mirror their open state onto the wrap.
    const syncOpenState = (dd: HTMLElement, wrap: HTMLElement) => {
      const obs = new MutationObserver(() => wrap.classList.toggle("dd-open", dd.classList.contains("open")));
      this._reviewObservers.push(obs);
      obs.observe(dd, { attributes: true, attributeFilter: ["class"] });
    };
    syncOpenState(menuDropdown, menuWrap);
    syncOpenState(branchDropdown, branchWrap);
    const positionDropdown = (dd: HTMLElement, trigger: HTMLElement) => {
      moveToBody(dd);
      showAnchoredDropdown(dd, trigger);
    };
    // Branch switcher (reuses the composer model-selector `.input-selector`
    // trigger + shared menu item grammar). Selecting a branch checks it out,
    // then every filter (all/unstaged/staged) reloads for that branch.
    branchTrigger.addEventListener("click", (e) => {
      e.stopPropagation();
      const isOpen = branchDropdown.classList.contains("open");
      document.querySelectorAll(".settings-dropdown.open").forEach((dd) => dd.classList.remove("open"));
      if (!isOpen) {
        buildBranchDropdown();
        branchDropdown.classList.add("open");
        positionDropdown(branchDropdown, branchTrigger);
      }
    });
    branchDropdown.addEventListener("click", async (e) => {
      const target = e.target as HTMLElement;
      const item = target.closest<HTMLElement>(".si-review-branch-item");
      if (!item) return;
      e.stopPropagation();
      branchDropdown.classList.remove("open");
      const err = await switchBranchFromMenu(item.dataset.branch || "");
      if (err) showToast(err, "", "error", t("sessionInner.tabReview"));
    });
    // ── Source-control menu ("..."): view toggles + Git actions/submenus ────
    // One menu owns both the diff-view options and the VS Code Git commands;
    // the toolbar keeps only the filter, branch, refresh, and this menu.
    menuTrigger.dataset.tooltip = t("sessionInner.reviewMenuTitle");
    menuTrigger.addEventListener("dblclick", (e) => e.preventDefault());
    refreshBtn.addEventListener("click", () => {
      currentReviewPath = undefined;
      cachedEntries = null;
      cachedBranches = null;
      cachedBranch = "";
      void load(undefined, true);
    });
    interface GitMenuItem {
      id: string;
      label: string;
      arg?: string;
      submenu?: string;
      checked?: boolean;
      disabled?: boolean;
      danger?: boolean;
      divider?: boolean;
    }
    let gitRemotes: Array<{ name: string; url: string }> = [];
    let gitTags: string[] = [];
    let gitStashes: Array<{ index: number; ref: string; message: string }> = [];
    // Real branch/remote state parsed from `git status -b` + remotes; defaults
    // to conservative (unavailable) until confirmed so Push never looks
    // available on an unborn branch or when there is nothing to push.
    const syncState = { hasCommits: false, hasRemote: false, upstream: "", ahead: 0, behind: 0 };
    const applyBranchSyncStatus = (output: string) => {
      const line = (output || "").split("\n").map((l) => l.replace(/\r$/, "")).find((l) => l.startsWith("## ")) || "";
      syncState.hasCommits = !!line && !/no commits yet/i.test(line);
      syncState.upstream = line.split("...")[1]?.split(" ")[0] || "";
      syncState.ahead = Number(/ahead (\d+)/.exec(line)?.[1] || 0);
      syncState.behind = Number(/behind (\d+)/.exec(line)?.[1] || 0);
    };

    const gitItemHtml = (item: GitMenuItem): string => {
      if (item.divider) return `<div class="settings-dropdown-divider"></div>`;
      const cls = `settings-dropdown-item si-git-item${item.checked ? " checked" : ""}${item.disabled ? " disabled" : ""}${item.danger ? " si-git-danger" : ""}`;
      const attrs = [
        `class="${cls}"`,
        `data-git-id="${this.esc(item.id)}"`,
        item.arg !== undefined ? `data-git-arg="${this.esc(item.arg)}"` : "",
        item.submenu ? `data-git-submenu="${this.esc(item.submenu)}"` : "",
        item.disabled ? `aria-disabled="true"` : "",
      ].filter(Boolean).join(" ");
      return `<div ${attrs}>
        <span class="si-git-item-label">${this.esc(item.label)}</span>
        ${item.checked ? lucideIcon("check", "lucide lucide-xs si-git-item-check") : ""}
        ${item.submenu ? lucideIcon("chevron-right", "lucide lucide-xs si-git-item-arrow") : ""}
      </div>`;
    };

    // Root menu — mirrors VS Code's Source Control "..." entries, plus the
    // diff-view toggles in a "View" submenu (single menu for the whole panel).
    const gitRootItems = (): GitMenuItem[] => {
      const { hasCommits, hasRemote, upstream, ahead, behind } = syncState;
      const canPush = hasRemote && hasCommits && (!upstream || ahead > 0);
      const canPull = hasRemote && hasCommits && !!upstream;
      return [
        { id: "view-tree", label: t("sessionInner.reviewViewAsTree"), checked: this._reviewViewAsTree },
        { id: "views", label: t("sessionInner.reviewMenuView"), submenu: "views" },
        { id: "_d1", label: "", divider: true },
        { id: "pull", label: t("sessionInner.reviewActionPull"), disabled: !canPull },
        {
          id: "push",
          label: ahead > 0 ? `${t("sessionInner.reviewActionPush")} (${ahead})` : t("sessionInner.reviewActionPush"),
          disabled: !canPush,
        },
        { id: "fetch", label: t("sessionInner.reviewActionFetch"), disabled: !hasRemote },
        { id: "sync", label: t("sessionInner.reviewActionSync"), disabled: !canPull || (ahead === 0 && behind === 0) },
        { id: "_d2", label: "", divider: true },
        { id: "checkout", label: t("sessionInner.reviewMenuCheckout"), submenu: "checkout" },
        { id: "commit", label: t("sessionInner.reviewMenuCommit"), submenu: "commit" },
        { id: "changes", label: t("sessionInner.reviewMenuChanges"), submenu: "changes" },
        { id: "branch", label: t("sessionInner.reviewMenuBranch"), submenu: "branch" },
        { id: "remote", label: t("sessionInner.reviewMenuRemote"), submenu: "remote" },
        { id: "stash", label: t("sessionInner.reviewMenuStash"), submenu: "stash" },
        { id: "tags", label: t("sessionInner.reviewMenuTags"), submenu: "tags" },
        { id: "_d3", label: "", divider: true },
        { id: "clone", label: t("sessionInner.reviewActionClone") },
        { id: "output", label: t("sessionInner.reviewShowGitOutput") },
      ];
    };

    const currentBranchName = (): string => cachedBranches?.find((b) => b.current)?.name || cachedBranch;

    const branchMenuItems = (): GitMenuItem[] => {
      const cur = currentBranchName();
      const items: GitMenuItem[] = (cachedBranches || []).map((b) => ({
        id: "branch-switch",
        arg: b.name,
        label: b.name === cur ? `${b.name} (${t("sessionInner.reviewBranchCurrent")})` : b.name,
        checked: b.name === cur,
        disabled: b.name === cur,
      }));
      items.push({ id: "_bd", label: "", divider: true });
      items.push({ id: "branch-create", label: t("sessionInner.reviewCreateBranch") });
      return items;
    };

    const gitSubmenuItems = (id: string): GitMenuItem[] => {
      switch (id) {
        case "views":
          return [
            { id: "view-wrap", label: t("sessionInner.reviewAutoWrap"), checked: this._reviewWrap },
            { id: "view-worddiff", label: t("sessionInner.reviewWordDiff"), checked: this._reviewWordDiff },
            { id: "view-hidews", label: t("sessionInner.reviewHideWhitespace"), checked: this._reviewHideWs },
            { id: "view-fullfile", label: t("sessionInner.reviewNotFullFile"), checked: !this._reviewFullFile },
            { id: "_vd", label: "", divider: true },
            { id: "view-collapse", label: t("sessionInner.reviewCollapse"), checked: this._reviewCollapsed },
            { id: "view-split", label: t("sessionInner.reviewSplitView"), checked: this._reviewSplitView },
          ];
        case "checkout":
        case "branch":
          return branchMenuItems();
        case "commit": {
          const entries = cachedEntries || [];
          const stagedCount = entries.filter((e) => e.staged !== " " && e.staged !== "?").length;
          return [
            { id: "commit-all", label: t("sessionInner.reviewMenuCommitAll"), disabled: entries.length === 0 },
            { id: "commit-staged", label: t("sessionInner.reviewMenuCommitStaged"), disabled: stagedCount === 0 },
            { id: "commit-amend", label: t("sessionInner.reviewMenuCommitAmend"), disabled: !syncState.hasCommits },
            { id: "undo-commit", label: t("sessionInner.reviewMenuUndoCommit"), disabled: !syncState.hasCommits },
          ];
        }
        case "changes": {
          const entries = cachedEntries || [];
          const stagedCount = entries.filter((e) => e.staged !== " " && e.staged !== "?").length;
          const unstagedCount = entries.filter((e) => e.unstaged !== " ").length;
          return [
            { id: "stage-all", label: t("sessionInner.reviewStageAll"), disabled: unstagedCount === 0 },
            { id: "unstage-all", label: t("sessionInner.reviewUnstageAll"), disabled: stagedCount === 0 },
            { id: "discard-all", label: t("sessionInner.reviewDiscardAll"), disabled: unstagedCount === 0, danger: true },
          ];
        }
        case "remote": {
          const items: GitMenuItem[] = gitRemotes.map((r) => ({
            id: "remote-info", arg: r.url, label: `${r.name} — ${r.url}`, disabled: true,
          }));
          if (items.length) items.push({ id: "_rd", label: "", divider: true });
          items.push({ id: "remote-add", label: t("sessionInner.reviewRemoteAdd") });
          items.push({ id: "fetch", label: t("sessionInner.reviewActionFetch"), disabled: gitRemotes.length === 0 });
          return items;
        }
        case "stash": {
          const hasChanges = (cachedEntries || []).length > 0;
          const items: GitMenuItem[] = gitStashes.map((s) => ({
            id: "stash-info", arg: s.ref, label: `${s.ref} ${s.message}`, disabled: true,
          }));
          if (items.length) items.push({ id: "_sd", label: "", divider: true });
          items.push({ id: "stash-push", label: t("sessionInner.reviewStashPush"), disabled: !hasChanges });
          items.push({ id: "stash-push-untracked", label: t("sessionInner.reviewStashPushUntracked"), disabled: !hasChanges });
          items.push({ id: "_sd2", label: "", divider: true });
          items.push({ id: "stash-pop", label: t("sessionInner.reviewStashPop"), disabled: gitStashes.length === 0 });
          items.push({ id: "stash-drop", label: t("sessionInner.reviewStashDrop"), disabled: gitStashes.length === 0, danger: true });
          return items;
        }
        case "tags": {
          const items: GitMenuItem[] = gitTags.map((tag) => ({ id: "tag-info", arg: tag, label: tag, disabled: true }));
          if (items.length) items.push({ id: "_td", label: "", divider: true });
          items.push({ id: "tag-create", label: t("sessionInner.reviewTagCreate") });
          return items;
        }
        default:
          return [];
      }
    };

    // ── In-place sub-page navigation (model-selector grammar) ───────────────
    // Submenus replace the dropdown's content inside the same panel and start
    // with a back-arrow header (like the composer model picker's reasoning /
    // permission pages) — never a second floating flyout beside the menu.
    let gitMenuPage: string | null = null;

    const buildGitMenu = () => {
      const rootItems = gitRootItems();
      const headerLabel = gitMenuPage
        ? rootItems.find((i) => i.submenu === gitMenuPage)?.label || ""
        : "";
      const items = gitMenuPage ? gitSubmenuItems(gitMenuPage) : rootItems;
      menuDropdown.innerHTML = gitMenuPage
        ? `<div class="settings-dropdown-item si-git-item si-git-back" data-git-back>
            ${lucideIcon("arrow-left", "lucide lucide-xs si-git-back-icon")}
            <span class="si-git-item-label">${this.esc(headerLabel)}</span>
          </div><div class="settings-dropdown-divider"></div>` + items.map(gitItemHtml).join("")
        : items.map(gitItemHtml).join("");
      this.hydrateLucide(menuDropdown);
    };
    buildGitMenu();

    // Rebuild the current page in place (checkmarks / dynamic lists) and
    // re-anchor because swapping pages changes the menu's height.
    const refreshMenu = () => {
      buildGitMenu();
      if (menuDropdown.classList.contains("open")) positionDropdown(menuDropdown, menuTrigger);
    };

    // Refresh remote / tag / stash / branch data for the dynamic submenus.
    let gitMenuSeq = 0;
    const refreshGitMenuData = async () => {
      const ws = getState().activeWorkspace;
      const api = (window as any).electronAPI;
      if (!ws || !api) return;
      const seq = ++gitMenuSeq;
      try {
        const [br, rm, tg, st, gs] = await Promise.all([
          api.gitBranches ? api.gitBranches(ws) : Promise.resolve(null),
          api.gitRemotes ? api.gitRemotes(ws) : Promise.resolve(null),
          api.gitTags ? api.gitTags(ws) : Promise.resolve(null),
          api.gitStash ? api.gitStash(ws, "list") : Promise.resolve(null),
          api.gitStatus ? api.gitStatus(ws) : Promise.resolve(null),
        ]);
        if (seq !== gitMenuSeq) return;
        if (br && !br.error && Array.isArray(br.branches)) cachedBranches = br.branches;
        if (rm && !rm.error && Array.isArray(rm.remotes)) gitRemotes = rm.remotes;
        syncState.hasRemote = gitRemotes.length > 0;
        if (gs && !gs.error && typeof gs.output === "string") applyBranchSyncStatus(gs.output);
        if (!syncState.upstream) {
          syncState.upstream = cachedBranches?.find((b) => b.current)?.upstream || "";
        }
        if (tg && !tg.error && Array.isArray(tg.tags)) gitTags = tg.tags;
        if (st && !st.error && Array.isArray(st.stashes)) gitStashes = st.stashes;
        refreshMenu();
      } catch { /* dynamic lists simply keep their last snapshot */ }
    };

    // ── Inline commit box ────────────────────────────────────────────────────
    const syncCommitBtn = () => {
      const hasMsg = !!commitInput.value.trim();
      commitBtn.disabled = !hasMsg || committing;
      commitInput.style.height = "auto";
      commitInput.style.height = `${Math.min(160, Math.max(52, commitInput.scrollHeight))}px`;
    };
    syncCommitBtn();

    // Shared commit runner: returns an error message instead of toasting so
    // in-panel form sub-pages can show it inline.
    const performCommit = async (message: string, opts: { stageAll?: boolean; amend?: boolean } = {}): Promise<string | null> => {
      const ws = getState().activeWorkspace;
      const api = (window as any).electronAPI;
      if (!ws || !api || committing) return null;
      committing = true;
      syncCommitBtn();
      try {
        if (opts.stageAll) {
          const st = await api.gitStage(ws);
          noteGitOutput("add -A", st);
          if (st?.error) return String(st.error);
        }
        const res = await api.gitCommit(ws, message, opts.amend);
        noteGitOutput(opts.amend ? "commit --amend" : "commit", res);
        if (res?.error) return String(res.error);
        commitInput.value = "";
        await reloadReview(true);
        return null;
      } finally {
        committing = false;
        syncCommitBtn();
      }
    };

    // Menu-driven commits: use the inline box when it has text; otherwise open
    // the commit message sub-page inside the review panel (no floating dialog).
    const doCommit = async (opts: { stageAll?: boolean; amend?: boolean } = {}): Promise<void> => {
      const ws = getState().activeWorkspace;
      const api = (window as any).electronAPI;
      if (!ws || !api || committing) return;
      const typed = commitInput.value.trim();
      if (!typed) {
        openReviewForm({
          title: t("sessionInner.reviewActionCommit"),
          fields: [{ name: "message", label: t("sessionInner.reviewCommitPrompt"), placeholder: t("sessionInner.reviewCommitNeedsMessage"), required: true, multiline: true, rows: 3 }],
          submitLabel: t("sessionInner.reviewCommitBtn"),
          onSubmit: async (values) => {
            const err = await performCommit(values.message, opts);
            return err ?? true;
          },
        });
        return;
      }
      const err = await performCommit(typed, opts);
      if (err) showToast(err, "", "error", t("sessionInner.tabReview"));
    };

    const commitCommit = async (): Promise<void> => {
      const ws = getState().activeWorkspace;
      const api = (window as any).electronAPI;
      const message = commitInput.value.trim();
      if (!ws || !api || !message || committing) return;
      const entries = cachedEntries || [];
      if (entries.length === 0) {
        showToast(t("sessionInner.reviewNothingToCommit"), "", "info", t("sessionInner.tabReview"));
        return;
      }
      const stagedCount = entries.filter((e) => e.staged !== " " && e.staged !== "?").length;
      if (stagedCount === 0) {
        const ok = await reviewConfirm(
          t("sessionInner.reviewNoStagedTitle"),
          t("sessionInner.reviewNoStagedMsg"),
          t("sessionInner.reviewStageAllCommitBtn"),
        );
        if (!ok) return;
      }
      const err = await performCommit(message, { stageAll: stagedCount === 0 });
      if (err) showToast(err, "", "error", t("sessionInner.tabReview"));
    };

    commitInput.addEventListener("input", syncCommitBtn);
    commitInput.addEventListener("keydown", (e: KeyboardEvent) => {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        void commitCommit();
      }
    });
    commitBtn.addEventListener("click", () => { void commitCommit(); });

    // ── Git menu actions ─────────────────────────────────────────────────────
    const runSimpleGit = async (
      label: string,
      fn: () => Promise<{ output?: string; error?: string } | undefined>,
      opts?: { reload?: boolean; resetSelection?: boolean },
    ): Promise<boolean> => {
      let res: { output?: string; error?: string } | undefined;
      try { res = await fn(); } catch (e) { res = { error: String(e) }; }
      noteGitOutput(label, res);
      if (res?.error) { showToast(String(res.error), "", "error", t("sessionInner.tabReview")); return false; }
      if (opts?.reload !== false) await reloadReview(!!opts?.resetSelection);
      return true;
    };

    const switchBranchFromMenu = async (name: string, create = false): Promise<string | null> => {
      const ws = getState().activeWorkspace;
      const api = (window as any).electronAPI;
      if (!ws || !api || !name || switchingBranch) return null;
      if (!create && name === currentBranchName()) return null;
      switchingBranch = true;
      try {
        const res = await api.gitSwitchBranch(ws, name, create || undefined);
        noteGitOutput(create ? `checkout -b ${name}` : `checkout ${name}`, res);
        if (res?.error) {
          return t("sessionInner.reviewSwitchFailed", { error: String(res.error) });
        }
        cachedEntries = null;
        cachedBranches = null;
        cachedBranch = name;
        currentReviewPath = undefined;
        await load(undefined, true);
        return null;
      } finally {
        switchingBranch = false;
      }
    };

    // Clone directory helpers: clone targets are `<parent>/<repo>` like VS
    // Code's Clone Repository flow, so picking a parent folder never tries to
    // `git clone` into an existing non-empty directory.
    const repoNameFromUrl = (raw: string): string => {
      let u = (raw || "").trim().replace(/[?#].*$/, "").replace(/[\\/]+$/, "");
      const m = u.match(/(?:^|[\\/:])([^\\/:]+)$/);
      let name = m ? m[1] : u;
      name = name.replace(/\.git$/i, "");
      try { name = decodeURIComponent(name); } catch { /* keep raw */ }
      return name || "repository";
    };
    const joinClonePath = (parent: string, name: string): string => {
      const p = (parent || "").trim().replace(/[\\/]+$/, "");
      if (!p) return name;
      const sep = p.includes("\\") && !p.includes("/") ? "\\" : p.includes("/") ? "/" : "\\";
      return p + sep + name;
    };

    // Clone flow built purely on the shared Dialog.promptFields form and
    // Dialog.progress built-in succeed/fail states (no hand-built DOM or
    // custom result boxes). Target is `<parent>/<repo>` like VS Code's clone.
    const openCloneDialog = async (): Promise<void> => {
      const api = (window as any).electronAPI;
      if (!api?.gitClone) return;

      const values = await Dialog.promptFields(
        t("sessionInner.reviewActionClone"),
        [
          {
            label: t("sessionInner.reviewCloneUrlPrompt"),
            placeholder: "https://github.com/example/repo.git",
            required: true,
          },
          {
            label: t("sessionInner.reviewCloneParentLabel"),
            placeholder: t("sessionInner.reviewCloneParentPlaceholder"),
            required: true,
            onBrowse: async () => (api.pickDirectory ? await api.pickDirectory() : null),
          },
        ],
        {
          scope: "app",
          primary: t("sessionInner.reviewActionClone"),
          secondary: t("common.cancel"),
        },
      );
      if (!values) return;

      const url = values[0].trim();
      const dest = joinClonePath(values[1], repoNameFromUrl(url));
      const progress = Dialog.progress(t("sessionInner.reviewActionClone"), t("sessionInner.reviewCloning"), {
        scope: "app",
        indeterminate: true,
        cancellable: false,
      });
      progress.setSubMessage(t("sessionInner.reviewCloneTarget", { path: dest }));
      let res: { output?: string; error?: string } | undefined;
      try { res = await api.gitClone(url, dest); } catch (e) { res = { error: String(e) }; }
      noteGitOutput(`clone ${url}`, res);

      const out = String(res?.output || "").trim();
      if (res?.error) {
        progress.setSubMessage(String(res.error));
        progress.fail(t("sessionInner.reviewActionClone"));
        return;
      }
      progress.setSubMessage(out || t("sessionInner.reviewCloneTarget", { path: dest }));
      progress.succeed(t("sessionInner.reviewCloneDone", { path: dest }));
    };

    const runGitMenuAction = async (id: string, arg?: string): Promise<void> => {
      const ws = getState().activeWorkspace;
      const api = (window as any).electronAPI;
      if (!ws || !api) return;
      switch (id) {
        case "view-tree":
          this._reviewViewAsTree = !this._reviewViewAsTree;
          refreshMenu();
          renderTree();
          return;
        case "view-wrap":
        case "view-worddiff":
        case "view-hidews":
        case "view-fullfile":
        case "view-collapse":
        case "view-split": {
          if (id === "view-wrap") this._reviewWrap = !this._reviewWrap;
          else if (id === "view-worddiff") {
            this._reviewWordDiff = !this._reviewWordDiff;
            if (this._reviewWordDiff) this._reviewSplitView = false;
          } else if (id === "view-hidews") this._reviewHideWs = !this._reviewHideWs;
          else if (id === "view-fullfile") this._reviewFullFile = !this._reviewFullFile;
          else if (id === "view-collapse") this._reviewCollapsed = !this._reviewCollapsed;
          else if (id === "view-split") {
            this._reviewSplitView = !this._reviewSplitView;
            if (this._reviewSplitView) this._reviewWordDiff = false;
          }
          applyContainerClasses();
          refreshMenu();
          await load(currentReviewPath, true);
          return;
        }
        case "output":
          gitOutputOpen = true;
          renderGitOutput();
          return;
        case "pull":
          await runSimpleGit("pull", () => api.gitPull(ws));
          return;
        case "push":
          await runSimpleGit("push", () => api.gitPush(ws), { reload: true });
          return;
        case "fetch":
          await runSimpleGit("fetch", () => api.gitFetch(ws), { reload: false });
          return;
        case "sync": {
          const pulled = await runSimpleGit("pull", () => api.gitPull(ws), { reload: false });
          if (!pulled) return;
          await runSimpleGit("push", () => api.gitPush(ws), { reload: true });
          return;
        }
        case "commit-all":
          await doCommit({ stageAll: true });
          return;
        case "commit-staged":
          await doCommit({});
          return;
        case "commit-amend":
          await doCommit({ amend: true });
          return;
        case "undo-commit":
          await runSimpleGit("reset --soft HEAD~1", () => api.gitUndoCommit(ws), { resetSelection: true });
          return;
        case "stage-all":
        case "unstage-all":
        case "discard-all":
          await handleTreeAction(id, undefined, "changes");
          return;
        case "branch-switch": {
          const err = await switchBranchFromMenu(arg || "");
          if (err) showToast(err, "", "error", t("sessionInner.tabReview"));
          return;
        }
        case "branch-create":
          openReviewForm({
            title: t("sessionInner.reviewCreateBranch"),
            fields: [{ name: "name", label: t("sessionInner.reviewCreateBranchPrompt"), required: true }],
            submitLabel: t("dialog.create"),
            onSubmit: async (values) => {
              const err = await switchBranchFromMenu(values.name, true);
              return err ?? true;
            },
          });
          return;
        case "remote-add":
          openReviewForm({
            title: t("sessionInner.reviewRemoteAdd"),
            fields: [
              { name: "name", label: t("sessionInner.reviewRemoteNamePrompt"), placeholder: "origin", required: true },
              { name: "url", label: t("sessionInner.reviewRemoteUrlPrompt"), placeholder: "https://...", required: true },
            ],
            submitLabel: t("dialog.save"),
            onSubmit: async (values) => {
              const res = await api.gitAddRemote(ws, values.name, values.url);
              noteGitOutput(`remote add ${values.name} ${values.url}`, res);
              if (res?.error) return String(res.error);
              await refreshGitMenuData();
              return true;
            },
          });
          return;
        case "stash-push":
        case "stash-push-untracked": {
          const includeUntracked = id === "stash-push-untracked";
          openReviewForm({
            title: t(includeUntracked ? "sessionInner.reviewStashPushUntracked" : "sessionInner.reviewStashPush"),
            fields: [{ name: "message", label: t("sessionInner.reviewStashMessagePrompt"), placeholder: t("sessionInner.reviewStashMessagePlaceholder"), multiline: true, rows: 2 }],
            submitLabel: t("sessionInner.reviewMenuStash"),
            onSubmit: async (values) => {
              const res = await api.gitStash(ws, "push", { message: values.message, includeUntracked });
              noteGitOutput(includeUntracked ? "stash push -u" : "stash push", res);
              if (res?.error) return String(res.error);
              await reloadReview(false);
              return true;
            },
          });
          return;
        }
        case "stash-pop":
          await runSimpleGit("stash pop", () => api.gitStash(ws, "pop"));
          return;
        case "stash-drop": {
          const ok = await reviewConfirm(
            t("sessionInner.reviewStashDrop"),
            t("sessionInner.reviewStashDropConfirm"),
            t("sessionInner.reviewDiscardBtn"),
          );
          if (!ok) return;
          await runSimpleGit("stash drop", () => api.gitStash(ws, "drop", { index: 0 }), { reload: false });
          await refreshGitMenuData();
          return;
        }
        case "tag-create":
          openReviewForm({
            title: t("sessionInner.reviewTagCreate"),
            fields: [{ name: "name", label: t("sessionInner.reviewTagNamePrompt"), required: true }],
            submitLabel: t("dialog.create"),
            onSubmit: async (values) => {
              const res = await api.gitCreateTag(ws, values.name);
              noteGitOutput(`tag ${values.name}`, res);
              if (res?.error) return String(res.error);
              await refreshGitMenuData();
              return true;
            },
          });
          return;
        case "clone":
          await openCloneDialog();
          return;
        default:
          return;
      }
    };

    // Click delegation: back header / in-place submenu drill-in / actions.
    const onGitMenuClick = (e: MouseEvent) => {
      const target = e.target as HTMLElement;
      const item = target.closest<HTMLElement>(".si-git-item");
      if (!item) return;
      e.stopPropagation();
      if (item.hasAttribute("data-git-back")) {
        gitMenuPage = null;
        refreshMenu();
        return;
      }
      if (item.classList.contains("disabled") || item.getAttribute("aria-disabled") === "true") return;
      const sub = item.dataset.gitSubmenu;
      if (sub) {
        gitMenuPage = sub;
        refreshMenu();
        return;
      }
      const id = item.dataset.gitId || "";
      // View toggles stay open so their checkmarks update in place.
      if (!id.startsWith("view")) {
        menuDropdown.classList.remove("open");
        gitMenuPage = null;
      }
      void runGitMenuAction(id, item.dataset.gitArg);
    };
    menuDropdown.addEventListener("click", onGitMenuClick);

    const onGitDocClick = (e: MouseEvent) => {
      if (!menuDropdown.contains(e.target as Node)) {
        menuDropdown.classList.remove("open");
      }
    };
    document.addEventListener("click", onGitDocClick);
    this._reviewCleanups.push(() => {
      document.removeEventListener("click", onGitDocClick);
    });

    menuTrigger.addEventListener("click", (e) => {
      e.stopPropagation();
      const isOpen = menuDropdown.classList.contains("open");
      document.querySelectorAll(".settings-dropdown.open").forEach((dd) => dd.classList.remove("open"));
      if (!isOpen) {
        gitMenuPage = null;
        buildGitMenu();
        menuDropdown.classList.add("open");
        positionDropdown(menuDropdown, menuTrigger);
        void refreshGitMenuData();
      }
    });

    // Build filter dropdown items (left dropdown — mode/filter selection)
    const buildFilterItems = () => {
      const ws = getState().activeWorkspace;
      const items: Array<{ filter: string; labelKey: string }> = [];
      if (ws) {
        items.push(
          { filter: "all", labelKey: "reviewAllChanges" },
          { filter: "unstaged", labelKey: "reviewUnstaged" },
          { filter: "staged", labelKey: "reviewStaged" },
          { filter: "lastRound", labelKey: "reviewLastRound" },
        );
      } else {
        items.push({ filter: "lastRound", labelKey: "reviewLastRound" });
      }
      // Without a workspace there is no git to review: force the artifact
      // view and hide both dropdowns so the panel just shows all session changes.
      if (!ws && this._reviewFilter !== "lastRound") {
        this._reviewFilter = "lastRound";
        this._reviewMode = "artifact";
      }
      modeWrap.style.display = ws ? "" : "none";
      branchWrap.style.display = ws && this._reviewFilter !== "lastRound" ? "" : "none";
      // In normal mode (no workspace) the toolbar only shows the filter; the
      // refresh button and the "..." menu belong to workspace source control.
      toolbarActions.style.display = ws ? "" : "none";
      modeDropdown.innerHTML = items.map((item) =>
        `<div class="settings-dropdown-item${item.filter === this._reviewFilter ? " selected" : ""}" data-filter="${item.filter}">${this.esc(t("sessionInner." + item.labelKey))}</div>`
      ).join("");
      // Update trigger label to match current filter
      const labelMap: Record<string, string> = {
        all: t("sessionInner.reviewAllChanges"),
        unstaged: t("sessionInner.reviewUnstaged"),
        staged: t("sessionInner.reviewStaged"),
        lastRound: t("sessionInner.reviewLastRound"),
      };
      modeLabel.textContent = labelMap[this._reviewFilter] || t("sessionInner.reviewLastRound");
    };
    buildFilterItems();

    // Filter dropdown — delegation
    modeTrigger.addEventListener("click", (e) => {
      e.stopPropagation();
      const isOpen = modeDropdown.classList.contains("open");
      document.querySelectorAll(".settings-dropdown.open").forEach((dd) => dd.classList.remove("open"));
      if (!isOpen) {
        buildFilterItems();
        modeDropdown.classList.add("open");
      }
    });
    modeDropdown.addEventListener("click", (e) => {
      const target = e.target as HTMLElement;
      const item = target.closest(".settings-dropdown-item") as HTMLElement;
      if (!item) return;
      e.stopPropagation();
      const filter = item.getAttribute("data-filter") || "all";
      if (filter === this._reviewFilter) { modeDropdown.classList.remove("open"); return; }
      this._reviewFilter = filter;
      this._reviewMode = filter === "lastRound" ? "artifact" : "git";
      modeLabel.textContent = item.textContent || "";
      buildFilterItems();
      currentReviewPath = undefined;
      cachedEntries = null;
      cachedBranch = "";
      cachedBranches = null;
      modeDropdown.classList.remove("open");
      load(undefined, true);
    });
    const onFilterDocClick = (e: MouseEvent) => {
      if (!modeWrap.contains(e.target as Node)) {
        modeDropdown.classList.remove("open");
      }
    };
    document.addEventListener("click", onFilterDocClick);
    this._reviewCleanups.push(() => {
      document.removeEventListener("click", onFilterDocClick);
    });

    // Always load the review panel state when opened, even without a pending file
    if (this._reviewFilePending !== undefined) {
      await load(this._reviewFilePending, false);
      this._reviewFilePending = undefined;
    } else {
      // Opening the review tab directly (not via "view changes" with an
      // artifact): default to "all changes" so the workspace's full diff is
      // shown, never a stale "last round".
      if (getState().activeWorkspace) {
        this._reviewFilter = "all";
        this._reviewMode = "git";
        this._reviewArtifact = null;
      }
      await load(undefined, false);
    }
  }

  private setupBrowserPanel(panel: HTMLElement, tabId: string, startUrl?: string): void {
    panel.style.overflow = "hidden";

    const existing = this.panelBrowsers.get(tabId);
    if (existing) {
      panel.appendChild(existing.container);
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: panel });
      }
      return;
    }

    const container = document.createElement("div");
    container.style.cssText = "display:flex;flex-direction:column;flex:1;min-height:0;height:100%;";
    panel.appendChild(container);
    const url = startUrl || getDefaultHomepage();
    let bv: BrowserView;
    try {
      bv = new BrowserView(container, {
        startUrl: url,
      // The compact chrome is sized for a 280px side panel. In the subwindow
      // the page owns the whole window, so it gets the full nav bar.
      compact: !inChildWindow(),
      onTitleChange: (title: string) => {
        const tab = this.tabs.find(t => t.id === tabId);
        if (tab && title) {
          tab.label = title;
          // The page title now owns the label: no longer the translated default.
          tab.defLabel = false;
          this.renderTabLabels();
        }
      },
      onFaviconChange: (faviconUrl: string) => {
        const tab = this.tabs.find(t => t.id === tabId);
        if (tab) {
          tab.favicon = faviconUrl;
          this.renderTabIcons();
        }
      },
      onNewWindow: (newUrl: string) => {
        this.createTab("browser", { startUrl: newUrl });
      },
      onNewBlankTab: () => {
        void this.createTab("browser");
      },
      onDialog: (type, message, _defaultPromptText, respond) => {
        this.setTabState(tabId, "awaiting_approval");
        if (type === "alert") {
          Dialog.alert(message, "", { scope: "session" }).then(() => { respond(null); this.setTabState(tabId, ""); });
        } else if (type === "confirm") {
          Dialog.confirm(message, "", { scope: "session" }).then((ok) => { respond(ok ? "true" : "false"); this.setTabState(tabId, ""); });
        } else if (type === "prompt") {
          Dialog.prompt(message, "", { defaultValue: _defaultPromptText, scope: "session" }).then((val) => { respond(val); this.setTabState(tabId, ""); });
        } else {
          respond(null);
          this.setTabState(tabId, "");
        }
      },
      onPermissionRequest: (_permission, _origin, _request) => {
        // Session-level permission answers resolve instantly (allowlist /
        // origin grants), so the orange light is a pulse, not a permanent
        // stain — clear it shortly after unless a dialog took the tab over.
        this.setTabState(tabId, "permission");
        const prev = this._permLightTimers.get(tabId);
        if (prev) window.clearTimeout(prev);
        this._permLightTimers.set(tabId, window.setTimeout(() => {
          this._permLightTimers.delete(tabId);
          const tab = this.tabs.find(t => t.id === tabId);
          if (tab && tab.state === "permission") this.setTabState(tabId, "");
        }, 3500));
      },
      onBeforeUnload: (respond) => {
        // "Leave without saving?" — same yellow light + same in-app dialog
        // family as the page's own alert/confirm prompts above.
        this.setTabState(tabId, "awaiting_approval");
        Dialog.confirm(t("browserNav.unloadConfirm"), "", { scope: "session" }).then((ok) => {
          respond(ok);
          const tab = this.tabs.find(t => t.id === tabId);
          if (tab && tab.state === "awaiting_approval") this.setTabState(tabId, "");
        });
      },
      });
    } catch (err) {
      // A constructor failure must never propagate out of the tab-restore
      // loop and leave every later tab without a panel — that would show an
      // empty ESD window with just the loader. Contain it: one broken tab
      // must never take the whole subwindow down.
      console.error("[session] BrowserView construction failed", err);
      container.textContent = "";
      const fail = document.createElement("div");
      fail.style.cssText =
        "display:flex;align-items:center;justify-content:center;flex:1;padding:24px;" +
        "color:var(--text-secondary);font-size:12.5px;text-align:center;";
      fail.textContent = t("browserNav.failedToLoad");
      container.appendChild(fail);
      return;
    }
    this.panelBrowsers.set(tabId, bv);
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: panel });
    }
  }

  private setupMarkdownPanel(panel: HTMLElement, tabId: string, content?: string, title?: string, filePath?: string): void {
    panel.style.overflow = "hidden";

    const existing = this.panelMarkdownPreviews.get(tabId);
    if (existing) {
      panel.appendChild(existing.container);
      return;
    }

    const basePath = filePath ? filePath.replace(/[/\\][^/\\]+$/, "") : "";
    const container = document.createElement("div");
    container.style.cssText = "display:flex;flex-direction:column;flex:1;min-height:0;height:100%;";
    panel.appendChild(container);
    const mp = new MarkdownPreviewView(container, title || "", {
      onOpenLink: (href) => this._handleMarkdownLink(href, tabId),
    });
    if (content) mp.setContent(content, basePath || undefined);
    this.panelMarkdownPreviews.set(tabId, mp);
  }

  public async openMarkdownPreview(content: string, title?: string, filePath?: string): Promise<void> {
    const existing = filePath
      ? this.tabs.find(t => t.type === "markdown" && t.filePath === filePath)
      : this.tabs.find(t => t.type === "markdown");
    if (existing) {
      this.activeTab = existing.id;
      existing.content = content;
      if (title) existing.title = title;
      existing.filePath = filePath || existing.filePath;
      const mp = this.panelMarkdownPreviews.get(existing.id);
      const basePath = filePath ? filePath.replace(/[/\\][^/\\]+$/, "") : "";
      if (mp) mp.setContent(content, basePath || undefined);
      this.revealPanel();
      await this.renderTabs();
      return;
    }
    await this.createTab("markdown", { content, title, filePath });
  }

  private _handleMarkdownLink(href: string, tabId: string): void {
    // file:// targets (explicit local file links) open in the in-app viewer
    if (/^file:\/\//i.test(href)) {
      let p = href.replace(/^file:\/\/\/?/i, "");
      try { p = decodeURIComponent(p); } catch { /* keep encoded */ }
      p = p.replace(/^\/([A-Za-z]:)/, "$1"); // /D:/... -> D:/...
      if (p) void this.openFileInEditor(p);
      return;
    }
    if (/^(https?:\/\/|www\.|mailto:)/i.test(href)) {
      openRoutedLink(href);
      return;
    }
    // Resolve relative paths against the markdown file's directory
    const tab = this.tabs.find(t => t.id === tabId);
    const filePath = tab?.filePath;
    if (!filePath) return;
    const basePath = filePath.replace(/[/\\][^/\\]+$/, "");

    let fullPath: string;
    if (/^[a-zA-Z]:[\\/]/.test(href)) {
      // Absolute Windows path -- a full location on its own; joining it onto
      // the document directory would produce garbage like "D:/base/D:/dir".
      fullPath = href.replace(/\\/g, "/");
    } else if (href.startsWith("/")) {
      fullPath = href;
    } else {
      const dir = basePath.replace(/\\/g, "/").replace(/\/?$/, "/");
      const parts = dir.split("/").filter(Boolean);
      for (const seg of href.replace(/\\/g, "/").split("/")) {
        if (seg === "..") { if (parts.length > 1) parts.pop(); }
        else if (seg !== "." && seg) parts.push(seg);
      }
      fullPath = parts.join("/");
    }
    if (/\.md$/i.test(fullPath)) {
      this.openMarkdownPreviewFile(fullPath);
    } else {
      this.openFileInEditor(fullPath);
    }
  }

  /** Reads a markdown file from disk and opens (or focuses) its preview tab. */
  public async openMarkdownPreviewFile(filePath: string): Promise<void> {
    const api = (window as any).electronAPI;
    if (!api) return;
    const result = await api.readFile(filePath);
    if (!result) return;
    const name = filePath.split(/[/\\]/).pop() || "Markdown";
    this.openMarkdownPreview(result.content, name, filePath);
  }

  private renderTabLabels(): void {
    this.tabList.querySelectorAll(".tab").forEach((el) => {
      const id = (el as HTMLElement).dataset.tab;
      if (!id) return;
      const tab = this.tabs.find(t => t.id === id);
      if (!tab) return;
      const labelEl = el.querySelector(".tab-label");
      if (labelEl) labelEl.textContent = tab.label;
    });

    void this.refreshTabTooltips();
  }

  /** Re-translate the labels of tabs still showing a built-in default. Labels
   *  owned by content (page titles, file names, caller-pinned custom labels)
   *  carry no `defLabel` flag and are left untouched. */
  private _relabelBuiltinTabs(): void {
    let touched = false;
    for (const tab of this.tabs) {
      if (!tab.defLabel) continue;
      if (tab.type === "terminal") {
        // Instance label: "<terminal> N" — the counter lives in the tab id.
        const n = tab.id.startsWith("terminal-") ? tab.id.slice("terminal-".length) : "";
        tab.label = n !== "" ? `${t("sessionInner.tabTerminal")} ${n}` : t("sessionInner.tabTerminal");
      } else {
        tab.label = tabLabel(tab.type);
      }
      touched = true;
    }
    if (touched) this.renderTabLabels();
  }

  private renderTabIcons(): void {
    this.tabList.querySelectorAll(".tab").forEach((el) => {
      const id = (el as HTMLElement).dataset.tab;
      if (!id) return;
      const tab = this.tabs.find(t => t.id === id);
      if (!tab || tab.type !== "browser") return;
      const existingImg = el.querySelector(".tab-favicon");
      const existingIcon = el.querySelector(".lucide");
      if (tab.favicon && !existingImg) {
        if (existingIcon) {
          const img = document.createElement("img");
          img.className = "tab-favicon";
          img.src = tab.favicon;
          img.alt = "";
          // Size / spacing / alignment all come from `.tab-favicon` now — the
          // old inline box here hard-coded 14px and a physical margin-right
          // (wrong direction under RTL), and fought the baseline alignment.
          img.onerror = () => { img.style.display = "none"; if (existingIcon) (existingIcon as HTMLElement).style.display = ""; };
          existingIcon.replaceWith(img);
          if (typeof (window as any).lucide !== "undefined") {
            (window as any).lucide.createIcons({ root: el });
          }
        }
      }
    });

    void this.refreshTabTooltips();
  }

  /**
   * Refresh the hover tooltip of every tab.
   *
   * Browser tabs resolve their live title/URL from the BrowserView; file tabs
   * resolve "size · last modified" through the `statFile` bridge (cached for a
   * few seconds so hovering never hammers the main process).
   */
  private async refreshTabTooltips(): Promise<void> {
    await Promise.all(this.tabs.map((tab) => this.refreshTabTooltip(tab)));
  }

  private async refreshTabTooltip(tab: TabDef): Promise<void> {
    const el = this.tabList.querySelector<HTMLElement>(`.tab[data-tab="${tab.id}"]`);
    if (!el) return;
    if (tab.type === "browser") {
      const bv = this.panelBrowsers.get(tab.id);
      const url = (bv?.getUrl() || tab.startUrl || "").trim();
      const title = (bv?.getTitle() || tab.title || tab.label || "").trim();
      applyTabTooltip(el, {
        title: title || url || tab.label,
        icon: tab.favicon,
        location: url,
        isUrl: true,
        permissions: await this.pagePermissions(url),
      }, getIntlLocale());
      return;
    }
    if ((tab.type === "code" || tab.type === "markdown") && tab.filePath) {
      const meta = await this.fileMeta(tab.filePath);
      // The file name, never the tab's generic label — hovering an editor tab
      // and being told it is "Editor" is useless. The path line carries the
      // rest of the location.
      const name = baseName(tab.filePath) || tab.label;
      applyTabTooltip(el, {
        title: name,
        icon: getFileIcon(name),
        location: tab.filePath,
        size: meta?.size,
        mtime: meta?.mtime,
      }, getIntlLocale());
      return;
    }
    applyTabTooltip(el, { title: tab.label, icon: tab.favicon });
  }

  /** Size + mtime for a path; null when it cannot be stat'ed. TTL 5 s. */
  private async fileMeta(filePath: string): Promise<{ size: number; mtime: number } | null> {
    const hit = this._fileMetaCache.get(filePath);
    if (hit !== undefined && Date.now() - hit!.at < 5000) {
      return hit ? { size: hit.size, mtime: hit.mtime } : null;
    }
    let meta: { size: number; mtime: number } | null = null;
    try {
      const st = await window.electronAPI?.statFile(filePath);
      if (st && !st.isDirectory) meta = { size: st.size, mtime: st.mtime };
    } catch {
      meta = null;
    }
    this._fileMetaCache.set(filePath, meta ? { ...meta, at: Date.now() } : null);
    return meta;
  }

  /**
   * Permissions the page actually asked for. The main process records every
   * `setPermissionRequestHandler` call per origin, so this is the real list —
   * camera / microphone / location / … — not a static guess. TTL 5 s.
   */
  private async pagePermissions(url: string): Promise<Array<{ name: string; granted: boolean }>> {
    if (!url || !/^https?:/i.test(url)) return [];
    let origin = "";
    try { origin = new URL(url).origin; } catch { return []; }
    const hit = this._permCache.get(origin);
    if (hit && Date.now() - hit.at < 5000) return hit.list;
    let list: Array<{ name: string; granted: boolean }> = [];
    try {
      const info = await window.electronAPI?.getSiteInfo(url);
      list = info?.permissions || [];
    } catch {
      list = [];
    }
    this._permCache.set(origin, { list, at: Date.now() });
    return list;
  }

  private setupAgentPanel(panel: HTMLElement): void {
    panel.innerHTML = `<div class="session-inner-sidebar-body"><div class="si-agent-root"></div></div>`;
    this.renderAgentPanel(panel);
  }

  private renderAgentPanel(panel: HTMLElement): void {
    const root = panel.querySelector(".si-agent-root") as HTMLElement | null;
    if (!root) return;

    const agentState = getState().agentState;
    if (!agentState) {
      root.innerHTML = emptyState("bot", this.esc(t("sessionInner.agentNoState")));
      if (typeof (window as any).lucide !== "undefined") (window as any).lucide.createIcons({ root });
      return;
    }

    const workingSet = (agentState.working_set || {}) as Record<string, unknown>;
    const tools = this.asStringList(workingSet.tools);
    const artifacts = this.asStringList(workingSet.artifacts);
    const references = this.asStringList(workingSet.references);
    const planItems = this.asStringList(workingSet.plan_items);
    const delegates = Array.isArray(agentState.delegate_history) ? agentState.delegate_history.slice(-6).reverse() : [];
    const stuckEvents = Array.isArray(agentState.stuck_events) ? agentState.stuck_events.slice(-6).reverse() : [];
    const stages = Array.isArray(agentState.task_stage_history) ? agentState.task_stage_history.slice(-8).reverse() : [];

    root.innerHTML = `<div class="si-panels">
      ${siPanel(this.panelHeader("agent-overview", t("sessionInner.agentOverview"), "bot"), `
            <div class="si-agent-stage-row">
              <span class="si-agent-label">${this.esc(t("sessionInner.agentCurrentStage"))}</span>
              <span class="si-agent-stage-badge">${this.esc(agentState.task_stage || t("sessionInner.agentUnknown"))}</span>
            </div>
            <div class="si-agent-kv-grid">
              <div class="si-agent-kv"><span class="si-agent-k">${this.esc(t("sessionInner.agentDelegations"))}</span><span class="si-agent-v">${delegates.length}</span></div>
              <div class="si-agent-kv"><span class="si-agent-k">${this.esc(t("sessionInner.agentStuckEvents"))}</span><span class="si-agent-v">${stuckEvents.length}</span></div>
              <div class="si-agent-kv"><span class="si-agent-k">${this.esc(t("sessionInner.tools"))}</span><span class="si-agent-v">${tools.length}</span></div>
              <div class="si-agent-kv"><span class="si-agent-k">${this.esc(t("sessionInner.agentTaskItems"))}</span><span class="si-agent-v">${planItems.length}</span></div>
            </div>
          `, this.collapsedPanels.has("agent-overview"))}
      ${siPanel(this.panelHeader("agent-working-set", t("sessionInner.agentWorkingSet"), "layers"), `
            ${this.renderAgentListSection(t("sessionInner.agentSectionTools"), tools)}
            ${this.renderAgentListSection(t("sessionInner.agentSectionArtifacts"), artifacts)}
            ${this.renderAgentListSection(t("sessionInner.agentSectionReferences"), references)}
            ${this.renderAgentListSection(t("sessionInner.agentSectionTasks"), planItems)}
          `, this.collapsedPanels.has("agent-working-set"))}
      ${siPanel(this.panelHeader("agent-delegates", t("sessionInner.agentDelegation"), "git-branch", delegates.length > 0 ? String(delegates.length) : undefined), `
            ${this.renderAgentEventList(delegates, t("sessionInner.agentNoDelegation"))}
          `, this.collapsedPanels.has("agent-delegates"))}
      ${siPanel(this.panelHeader("agent-stuck", t("sessionInner.agentRecovery"), "siren", stuckEvents.length > 0 ? String(stuckEvents.length) : undefined), `
            ${this.renderAgentEventList(stuckEvents, t("sessionInner.agentNoRecovery"))}
          `, this.collapsedPanels.has("agent-stuck"))}
      ${siPanel(this.panelHeader("agent-stages", t("sessionInner.agentStageHistory"), "route", stages.length > 0 ? String(stages.length) : undefined), `
            ${this.renderAgentEventList(stages, t("sessionInner.agentNoStages"))}
          `, this.collapsedPanels.has("agent-stages"))}
    </div>`;

    this.bindAgentPanel(panel);
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: panel });
    }
  }

  private bindAgentPanel(panel: HTMLElement): void {
    panel.querySelectorAll(".si-panel-header").forEach((header) => {
      header.addEventListener("click", () => {
        const panelId = (header as HTMLElement).dataset.panel!;
        this.togglePanel(panelId);
        this.renderAgentPanel(panel);
      });
    });
  }

  private renderAgentListSection(label: string, items: string[]): string {
    return `<div class="si-agent-section">
      <div class="si-agent-section-title">${this.esc(label)}</div>
      ${items.length > 0
        ? `<div class="si-agent-chip-list">${items.map((item) => `<span class="si-agent-chip">${this.esc(item)}</span>`).join("")}</div>`
        : `<div class="si-agent-empty-inline">${this.esc(t("sessionInner.agentEmptyInline"))}</div>`}
    </div>`;
  }

  private renderAgentEventList(items: Array<Record<string, unknown>>, emptyText: string): string {
    if (!items.length) {
      return `<div class="si-agent-empty-inline">${this.esc(emptyText)}</div>`;
    }
    return `<div class="si-agent-event-list">${items.map((item) => {
      const entries = Object.entries(item)
        .filter(([, value]) => value !== null && value !== undefined && String(value).trim() !== "")
        .slice(0, 4);
      const title = this.esc(this.getAgentEventTitle(item, entries));
      const meta = entries.slice(1).map(([key, value]) =>
        `<span class="si-agent-event-meta"><span class="si-agent-event-key">${this.esc(key)}</span>${this.esc(this.stringifyAgentValue(value))}</span>`
      ).join("");
      return `<div class="si-agent-event">
        <div class="si-agent-event-title">${title}</div>
        ${meta ? `<div class="si-agent-event-row">${meta}</div>` : ""}
      </div>`;
    }).join("")}</div>`;
  }

  private asStringList(value: unknown): string[] {
    if (!Array.isArray(value)) return [];
    return value
      .map((item) => this.stringifyAgentValue(item))
      .filter((item) => item.length > 0);
  }

  private getAgentEventTitle(
    item: Record<string, unknown>,
    entries: Array<[string, unknown]>,
  ): string {
    const preferredKeys = ["summary", "message", "stage", "agent", "name", "reason", "status", "tool"];
    for (const key of preferredKeys) {
      const text = this.stringifyAgentValue(item[key]);
      if (text) return text;
    }
    if (entries.length > 0) {
      return this.stringifyAgentValue(entries[0][1]);
    }
    return t("sessionInner.agentEvent");
  }

  private stringifyAgentValue(value: unknown): string {
    if (typeof value === "string") return value;
    if (typeof value === "number" || typeof value === "boolean") return String(value);
    if (Array.isArray(value)) return value.map((item) => this.stringifyAgentValue(item)).filter(Boolean).join(", ");
    if (value && typeof value === "object") {
      const pairs = Object.entries(value as Record<string, unknown>)
        .slice(0, 3)
        .map(([key, inner]) => `${key}: ${this.stringifyAgentValue(inner)}`);
      return pairs.join(" | ");
    }
    return "";
  }

  /** Inner content (icon + title) shared by every "no changes" empty state. */
  private reviewEmptyInner(): string {
    return emptyState("check-circle-2", t("sessionInner.reviewNoChanges"));
  }

  /** Empty state for a workspace with no Git repository yet: the message plus
   *  the VS Code-style "Initialize Repository" button (handled by the
   *  delegated click listener in `setupReviewPanel`). */
  private reviewNoRepoMarkup(): string {
    return emptyCenter(
      lucideIcon("folder-git-2")
      + emptyTitle(this.esc(t("sessionInner.reviewNoGit")))
      + emptySub(this.esc(t("sessionInner.reviewNoGitHint")))
      + `<button class="btn btn--primary btn-sm si-review-init-btn" type="button">${this.esc(t("sessionInner.reviewInitRepo"))}</button>`,
    );
  }

  /** Render any lucide placeholders inside `root` (idempotent when none). */
  private hydrateLucide(root: HTMLElement): void {
    if (root.querySelector("[data-lucide]") && typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root });
    }
  }

  /** Full .si-empty-center block for embedding inside the diff/tree area. */
  private reviewEmptyMarkup(): string {
    return this.reviewEmptyInner();
  }

  /** Binary/media notice for a diff that cannot be shown as text, else null. */
  private diffBinaryNotice(output: string): string | null {
    // Check if this is a binary/media file — use same extension sets as editor
    const fnMatch = output.match(/diff --git a\/\S+ b\/(.+?)(?:\n|$)/) || output.match(/^--- (?:[ab]\/)?(.+)$/m);
    const diffFileName = fnMatch ? fnMatch[1] : "";
    const ext = diffFileName.split(".").pop()?.toLowerCase() || "";
    const isBinary = !!ext && (
      SessionInner._mediaExts.has(ext) || SessionInner._binaryExts.has(ext)
    );
    if (isBinary || /Binary files |GIT binary patch/.test(output)) {
      return emptyState("file-x-2", t("sessionInner.binaryFileNotShown"));
    }
    return null;
  }

  /** Mount a diff into the review board (`.si-review-diff`). Binary files
   *  and diffs that yield no line fall back to the shared empty state. */
  private mountReviewDiff(diffEl: HTMLElement, output: string, opts: { fileName?: string } = {}): void {
    const binary = this.diffBinaryNotice(output);
    if (binary) {
      diffEl.innerHTML = binary;
      diffEl.scrollTop = 0;
      diffEl.scrollLeft = 0;
      this.hydrateLucide(diffEl);
      return;
    }
    mountReviewDiff(diffEl, output, {
      fileName: opts.fileName,
      fileNameFallback: t("sessionInner.reviewUnknownFile"),
      maxLines: this._reviewMaxLines(),
      wordDiff: this._reviewWordDiff,
      hideWhitespace: this._reviewHideWs,
      splitView: this._reviewSplitView,
      wrap: this._reviewWrap,
      collapsed: this._reviewCollapsed,
      truncatedNotice: (n: number) => t("sessionInner.reviewTruncated", { n }),
      emptyHtml: this.reviewEmptyMarkup(),
    });
    setupSplitViewScrollSync(diffEl);
    // Empty-state icons are lucide placeholders; hydrate them here so every
    // diff-pane empty state renders the same icon+text block as the panel
    // empty state.
    this.hydrateLucide(diffEl);
  }

  /** Git-style diff text for one artifact — the single source the artifact
   *  review pane renders (through the same parseDiff pipeline as git diffs).
   *  Uses the diff captured by the backend when present; otherwise renders
   *  the real on-disk content as a new-file diff so the pane always shows
   *  actual content instead of an info card. */
  private async artifactDiffText(artifact: ArtifactItem): Promise<string> {
    if (artifact.diff_text && artifact.diff_text.trim()) return artifact.diff_text;
    const api = (window as any).electronAPI;
    if (!api?.readFile) return "";
    try {
      const fr = await api.readFile(artifact.path);
      if (!fr || fr.is_binary || typeof fr.content !== "string" || !fr.content) return "";
      const lines = fr.content.replace(/\r\n/g, "\n").split("\n");
      while (lines.length && lines[lines.length - 1] === "") lines.pop();
      const body = lines.map((l: string) => `+${l}`).join("\n");
      if (!body) return "";
      return [
        `diff --git a/${artifact.path} b/${artifact.path}`,
        "new file mode 100644",
        "--- /dev/null",
        `+++ b/${artifact.path}`,
        `@@ -0,0 +1,${lines.length} @@`,
        body,
      ].join("\n");
    } catch {
      return "";
    }
  }





  private async setupEditorPanel(panel: HTMLElement): Promise<void> {
    const api = (window as any).electronAPI;

    // Pre-warm Monaco in the background as soon as the Explorer opens: the
    // editor AMD bundle (~3MB) otherwise loads cold on the FIRST file click,
    // which makes open look stuck for seconds. While the user browses the
    // tree, this idle load finishes and clicking a file opens instantly.
    // Preheat the Monaco engine in the background while the user browses
    // the tree; failures surface later when a code panel awaits getMonaco.
    void getMonaco().catch(() => {});

    // Always render the tree skeleton. The "no active workspace" empty state
    // is produced by renderTree below (and kept refreshed by the poller), so
    // the tree appears automatically once a workspace becomes active instead
    // of stalling forever until the tab is reopened.
    panel.innerHTML = `<div class="si-editor-wrap" style="display:flex;flex-direction:column;height:100%">
      <span class="si-editor-head-actions">
        <button class="si-editor-head-btn" data-act="new-file" data-tooltip="${this.esc(t("sessionInner.newFile"))}">${lucideIcon("file-plus", "lucide lucide-xs")}</button>
        <button class="si-editor-head-btn" data-act="new-folder" data-tooltip="${this.esc(t("sessionInner.newFolder"))}">${lucideIcon("folder-plus", "lucide lucide-xs")}</button>
        <button class="si-editor-head-btn" data-act="refresh" data-tooltip="${this.esc(t("sessionInner.treeRefresh"))}">${lucideIcon("refresh-cw", "lucide lucide-xs")}</button>
        <button class="si-editor-head-btn" data-act="collapse-all" data-tooltip="${this.esc(t("sessionInner.treeCollapseAll"))}">${lucideIcon("chevrons-down", "lucide lucide-xs")}</button>
      </span>
      <div class="si-editor-tree" style="flex:1;overflow:auto;max-width:none;width:100%">
        <div class="si-editor-tree-body">${loadingCenter()}</div>
      </div>
    </div>`;

    const treeBody = panel.querySelector(".si-editor-tree-body")! as HTMLElement;

    // Ensure the general-mode tree root (session files dir) resolves
    // immediately instead of waiting for the next backend push: request a
    // fresh config snapshot when the current session has none yet.
    const st0 = getState();
    if (!st0.activeWorkspace && !st0.sessionFilesDirs[st0.sessionId]) {
      void send({ type: "get_session_files_dir", session_id: st0.sessionId } as any);
    }

    /* context menu for tree */
    const treeCtxMenu = document.createElement("div");
    treeCtxMenu.className = "context-menu hidden";
    treeCtxMenu.id = "editor-tree-ctx-menu";
    const treeApi = (window as any).electronAPI;
    // Paths handed to the OS clipboard by "Cut".  They are trashed once a
    // paste succeeds, which is exactly what a move is; a plain copy clears
    // the marker so a later paste duplicates instead of moving.
    const cutPaths = new Set<string>();
    /** Drops every cached listing at or below `target`; used after moves,
     *  renames and deletions so a whole stale subtree cannot resurface. */
    const purgeTreeCache = (target: string): void => {
      const lower = target.toLowerCase();
      for (const key of Array.from(dirCache.keys())) {
        const k = key.toLowerCase();
        if (k === lower || k.startsWith(`${lower}/`) || k.startsWith(`${lower}\\`)) {
          dirCache.delete(key);
        }
      }
    };
    document.body.appendChild(treeCtxMenu);

    const showTreeCtx = (ev: MouseEvent, path: string, isDir: boolean, target: HTMLElement | null) => {
      ev.preventDefault();
      // Without an active workspace there is no valid root to act on.
      if (!rootPath) return;
      // Visual affordance: the right-clicked entry becomes the single
      // selected row, so "the file I right-clicked" is always the file the
      // menu actions (delete/new/… ) visibly act on — never a stale click
      // selection from earlier.
      if (target) {
        treeBody.querySelectorAll(".si-tree-entry.selected").forEach((s) => s.classList.remove("selected"));
        target.classList.add("selected");
      }
      const api = treeApi;
      const ext = path.split(".").pop()?.toLowerCase() || "";
      const isMd = !isDir && ext === "md";
      const baseName = path.split(/[/\\]/).pop() || path;
      const sendToChat = () => {
        void attachFilePaths([path]);
      };
      // ── Shared entry actions (VS Code parity) ──────────────────────
      /** Path relative to the tree root, always with "/" separators. */
      const relativePath = (): string => {
        const root = (rootPath || "").replace(/[/\\]+$/, "");
        if (root && path.toLowerCase().startsWith(root.toLowerCase())) {
          return path.slice(root.length).replace(/^[/\\]+/, "").replace(/\\/g, "/");
        }
        return path;
      };
      const copyText = (text: string): void => {
        void navigator.clipboard.writeText(text).catch(() => {});
      };
      const copyEntry = async (cut: boolean): Promise<void> => {
        if (!api?.copyFilesToClipboard) return;
        await api.copyFilesToClipboard([path]);
        if (cut) cutPaths.add(path);
        else cutPaths.delete(path);
      };
      const renameEntry = async (): Promise<void> => {
        if (!api?.renamePath) return;
        // Inline rename in the row itself (VS Code F2) — no dialog.
        inlineCreate = null;
        inlineRename = { path };
        inlineValue = baseName;
        inlineFresh = true;
        forceTreeRender = true;
        lastTreeHtml = "";
        await renderTree();
      };
      const duplicateEntry = async (): Promise<void> => {
        if (!api?.readFile) return;
        const parent = path.replace(/[/\\][^/\\]+$/, "") || rootPath;
        const src = await api.readFile(path);
        if (!src) return;
        // createFile de-duplicates the name, so the copy never clobbers a
        // sibling; the content is written straight after creation.
        const created = await api.createFile(parent, baseName);
        if (created && created.success && created.path) {
          await api.writeFile(created.path, src.content);
          dirCache.delete(parent);
          lastTreeHtml = "";
          await renderTree();
        }
      };
      const revealEntry = (): void => {
        void api?.revealPath?.(path);
      };

      const items: ContextMenuItemSpec[] = [];
      if (isDir) {
        // Folder: create, clipboard, paths, transfer, rename, delete.
        items.push({ action: "new-file", icon: "file-plus", label: t("sessionInner.newFile") });
        items.push({ action: "new-folder", icon: "folder-plus", label: t("sessionInner.newFolder") });
        items.push({ divider: true });
        items.push({ action: "paste", icon: "clipboard", label: t("sessionInner.pasteFile") });
        items.push({ action: "copy", icon: "copy", label: t("sessionInner.copyFile"), onClick: () => void copyEntry(false) });
        items.push({ action: "cut", icon: "scissors", label: t("sessionInner.cutFile"), onClick: () => void copyEntry(true) });
        items.push({ divider: true });
        items.push({ action: "copy-path", icon: "copy", label: t("sessionInner.copyPath"), onClick: () => copyText(path) });
        items.push({ action: "copy-rel-path", icon: "copy", label: t("sessionInner.copyRelativePath"), onClick: () => copyText(relativePath()) });
        items.push({ divider: true });
        items.push({ action: "send-folder", icon: "send", label: t("sessionInner.termSendToChat"), onClick: sendToChat });
        items.push({ divider: true });
        items.push({ action: "rename", icon: "pencil", label: t("sessionInner.rename"), onClick: () => void renameEntry() });
        items.push({ action: "reveal", icon: "folder-open", label: t("sessionInner.revealInExplorer"), onClick: revealEntry });
        items.push({ divider: true });
        items.push({ action: "delete", icon: "trash-2", danger: true, label: t("sessionInner.delete") });
      } else if (!path) {
        // Empty area (no file/folder under the cursor): create + paste into root.
        items.push({ action: "new-file", icon: "file-plus", label: t("sessionInner.newFile") });
        items.push({ action: "new-folder", icon: "folder-plus", label: t("sessionInner.newFolder") });
        items.push({ divider: true });
        items.push({ action: "paste", icon: "clipboard", label: t("sessionInner.pasteFile") });
      } else {
        // File: open, clipboard, paths, transfer, rename/copy, delete.
        items.push({ action: "open", icon: "arrow-up-right", label: t("sessionInner.openFile"), onClick: () => this.openFileInEditor(path) });
        items.push({ divider: true });
        items.push({ action: "copy", icon: "copy", label: t("sessionInner.copyFile"), onClick: () => void copyEntry(false) });
        items.push({ action: "cut", icon: "scissors", label: t("sessionInner.cutFile"), onClick: () => void copyEntry(true) });
        items.push({ divider: true });
        items.push({ action: "copy-path", icon: "copy", label: t("sessionInner.copyPath"), onClick: () => copyText(path) });
        items.push({ action: "copy-rel-path", icon: "copy", label: t("sessionInner.copyRelativePath"), onClick: () => copyText(relativePath()) });
        items.push({ divider: true });
        items.push({ action: "send-file", icon: "send", label: t("sessionInner.termSendToChat"), onClick: sendToChat });
        if (isMd) {
          items.push({
            divider: true,
          });
          items.push({
            action: "preview",
            icon: "eye",
            label: t("sessionInner.preview"),
            onClick: () => {
              void api?.readFile(path).then((result: any) => {
                if (result) this.openMarkdownPreview(result.content, baseName, path);
              });
            },
          });
        }
        items.push({ divider: true });
        items.push({ action: "rename", icon: "pencil", label: t("sessionInner.rename"), onClick: () => void renameEntry() });
        items.push({ action: "duplicate", icon: "copy-plus", label: t("sessionInner.duplicate"), onClick: () => void duplicateEntry() });
        items.push({ action: "reveal", icon: "folder-open", label: t("sessionInner.revealInExplorer"), onClick: revealEntry });
        items.push({ divider: true });
        items.push({ action: "delete", icon: "trash-2", danger: true, label: t("sessionInner.delete") });
      }
      // Plugin-contributed items ("workspace_files" surface), spliced through
      // the one shared helper so plugin rows stay defined in a single place.
      items.push(...pluginMenuSpecs("workspace_files", { path, is_dir: isDir }));
      renderContextMenuItems(items, {
        container: treeCtxMenu,
        onAction: (spec) => void treeCtxAction(spec.action!, path, isDir),
      });
      showContextMenu(treeCtxMenu, ev.clientX, ev.clientY, { target });
    };

    const treeCtxAction = async (action: string, path: string, isDir: boolean): Promise<void> => {
      const api = treeApi;
      if (action === "send-file" || action === "send-folder") {
        if (api) await attachFilePaths([path]);
      } else if (action === "preview" && api) {
        const result = await api.readFile(path);
        if (result) {
          const name = path.split(/[/\\]/).pop() || path;
          this.openMarkdownPreview(result.content, name, path);
        }
      } else if (action === "copy" && api) {
        await api.copyFilesToClipboard([path]);
      } else if (action === "paste" && api) {
        const sources = await api.readFilesFromClipboard();
        if (sources && sources.length > 0) {
          // Same lock rule: paste target is the right-clicked directory, or
          // the parent of the right-clicked file — never a default root.
          const destDir = isDir ? path : (path.replace(/[/\\][^/\\]+$/, "") || rootPath);
          const res = await api.pasteFiles(sources, destDir);
          if (res && res.success) {
            // A paste of previously cut entries is a move: the sources are
            // trashed only after the copy landed, so a failed paste keeps them.
            if (cutPaths.size > 0) {
              for (const src of sources) {
                if (cutPaths.has(src)) {
                  await api.deletePath(src);
                  purgeTreeCache(src);
                  dirCache.delete(src.replace(/[/\\][^/\\]+$/, "") || rootPath);
                }
              }
              cutPaths.clear();
              lastTreeHtml = "";
            }
            // The destination listing is cached; drop it (and anything below)
            // or the pasted entries stay invisible until the poller notices.
            purgeTreeCache(destDir);
            lastTreeHtml = "";
            await renderTree();
          } else if (res && res.error) {
            Dialog.alert(t("dialog.error"), res.error, { scope: "session" });
          }
        }
      } else if ((action === "new-file" || action === "new-folder") && api) {
        // Lock to the right-clicked entry: a directory receives the new item
        // itself, a file delegates to its own parent folder, empty space
        // means the tree root. Never fall back to the left-click selection.
        const parentDir = isDir ? path : (path.replace(/[/\\][^/\\]+$/, "") || rootPath);
        // VS Code-style: no dialog. Expand the target folder and mount an
        // inline input row whose default name is preselected.
        dirCache.delete(parentDir);
        expandedDirs.add(parentDir);
        persistExpandState();
        inlineRename = null;
        inlineCreate = { parent: parentDir, isDir: action === "new-folder" };
        inlineValue = action === "new-file" ? "untitled.txt" : "untitled";
        inlineFresh = true;
        forceTreeRender = true;
        lastTreeHtml = "";
        await renderTree();
      } else if (action === "delete" && api) {
        // Show the path RELATIVE to the tree root in the confirm dialog:
        // long absolute paths are noise and hard to compare at a glance.
        // Folders get their own wording that states the deletion takes all
        // contained files/subfolders — a folder must never look like a
        // plain "file" being asked about.
        let relPath = path;
        if (rootPath) {
          const rootClean = rootPath.replace(/[/\\]+$/, "");
          if (path === rootClean) {
            relPath = path.split(/[/\\]/).pop() || path;
          } else if (path.toLowerCase().startsWith(rootClean.toLowerCase())) {
            relPath = path.slice(rootClean.length).replace(/^[/\\]+/, "").replace(/[\\/]/g, "/");
          }
        }
        const titleKey = isDir ? "sessionInner.confirmDeleteFolderTitle" : "sessionInner.confirmDeleteTitle";
        const msgKey = isDir ? "sessionInner.confirmDeleteFolder" : "sessionInner.confirmDelete";
        if (await Dialog.confirmIn(this.el, t(titleKey), t(msgKey, { name: relPath }))) {
          const res = await api.deletePath(path);
          if (res && res.success) {
            // Invalidate the removed entry's own subtree and its containing
            // directory's cached listing so the removal shows immediately.
            purgeTreeCache(path);
            dirCache.delete(path.replace(/[/\\][^/\\]+$/, "") || rootPath);
            lastTreeHtml = "";
            await renderTree();
          } else if (res && res.error) {
            Dialog.alert(t("dialog.error"), res.error, { scope: "session" });
          }
        }
      }
    };
    document.addEventListener("click", (e) => {
      if (!treeCtxMenu.contains(e.target as Node)) {
        hideAnimated(treeCtxMenu);
      }
    });

    // Right-click on empty tree space (not a file/folder): paste into root.
    treeBody.addEventListener("contextmenu", (ev: MouseEvent) => {
      if ((ev.target as HTMLElement).closest(".si-tree-entry")) return;
      showTreeCtx(ev, "", false, null);
    });

    let rootPath = "";
    let configReqSid = "";
    let configReqAt = 0;
    let configReqCount = 0;
    const expandedDirs = new Set<string>();
    const dirCache = new Map<string, DirEntry[]>();
    let lastTreeHtml = "";
    /* Inline editor state (VS Code-style): creating and renaming happen in
       the row itself, never in a modal dialog.  `inlineValue` mirrors the
       live input so the row's icon updates with the typed extension. */
    let inlineCreate: { parent: string; isDir: boolean } | null = null;
    let inlineRename: { path: string } | null = null;
    let inlineValue = "";
    let inlineFresh = false;
    /* The 2s poller must not rebuild the tree while an inline editor is
       mounted (innerHTML replacement would kill the input mid-typing);
       explicit actions set this to render anyway. */
    let forceTreeRender = false;
    /* Absolute path of the tree row being dragged, or null. */
    let treeDragPath: string | null = null;

    /* Moves the dragged entry into `destDir` (tree drag-and-drop).  The
       path-safety checks (into itself, name collision) live in the main
       process, so their messages are surfaced verbatim. */
    const moveTreeEntry = async (destDir: string): Promise<void> => {
      const src = treeDragPath;
      treeDragPath = null;
      if (!src || src === destDir || !api?.movePath) return;
      const srcParent = src.replace(/[/\\][^/\\]+$/, "");
      if (srcParent === destDir) return;
      const res = await api.movePath(src, destDir);
      if (!res || !res.success) {
        if (res?.error) showToast(res.error, "", "error", t("sessionInner.tabEditor"));
        return;
      }
      purgeTreeCache(src);
      dirCache.delete(srcParent);
      dirCache.delete(destDir);
      lastTreeHtml = "";
      await renderTree();
    };
    /* Write-through snapshot of the expansion set: closing the tab rebuilds
       the panel with an empty instance set, so every fold/unfold must be
       persisted immediately — persisting only on root switch restored stale
       state on reopen. */
    const persistExpandState = () => {
      if (rootPath) SessionInner._editorExpandState.set(rootPath, new Set(expandedDirs));
    };

    const joinPath = (base: string, name: string) => {
      const sep = base.includes("\\") ? "\\" : "/";
      return base.replace(/[/\\]+$/, "") + sep + name;
    };

    /* General-mode root, resolved by the MAIN process (one IPC call, no WS
       frames): <data>/sessions/<id>/files. Memoised per session id so the 2s
       poller does not re-invoke it, and so a session switch immediately
       rebinds to that session's own directory. */
    let sessionRootSid = "";
    let sessionRootDir = "";
    const resolveSessionRoot = async (sid: string): Promise<string> => {
      if (!sid) return "";
      if (sessionRootSid === sid && sessionRootDir) return sessionRootDir;
      let dir = "";
      try {
        dir = (await api?.sessionFilesDir?.(sid)) || "";
      } catch {
        dir = "";
      }
      // Fall back to the backend-pushed value if the IPC is unavailable.
      if (!dir) dir = getState().sessionFilesDirs[sid] || "";
      sessionRootSid = sid;
      sessionRootDir = dir;
      return dir;
    };
    const invalidateSessionRoot = () => { sessionRootSid = ""; sessionRootDir = ""; };

    const fetchDir = async (dirPath: string): Promise<DirEntry[]> => {
      if (dirCache.has(dirPath)) return dirCache.get(dirPath)!;
      const entries = await fetchDirectoryEntries(dirPath);
      dirCache.set(dirPath, entries);
      return entries;
    };

    const renderRecursive = async (dirPath: string, depth: number, out: string[]) => {
      const entries = await fetchDir(dirPath);
      // `fetchDirectoryEntries` already returns folders-first name order —
      // the exact listing the attachment browser consumes from the same layer.
      const sorted = entries;
      // Prefetch expanded children in parallel. The recursive walk still
      // renders in order, but the IPC round-trips no longer serialize: a
      // deeply expanded tree used to take one request-latency per folder.
      const expandedChildren = sorted.filter(
        (e) => e.isDirectory && expandedDirs.has(joinPath(dirPath, e.name)),
      );
      if (expandedChildren.length > 1) {
        await Promise.all(expandedChildren.map((e) => fetchDir(joinPath(dirPath, e.name))));
      }
      const indent = depth * 8;
      /* A row that is currently an inline editor: either the entry being
         created inside this folder, or an entry being renamed in place. */
      const inlineRowHtml = (entryIsDir: boolean, isExpanded = false): string => {
        const name = inlineValue || (entryIsDir ? "untitled" : "untitled.txt");
        const icon = entryIsDir ? getFolderIcon(name, isExpanded) : getFileIcon(name);
        const chevron = entryIsDir
          ? `<span class="si-tree-chevron${isExpanded ? " expanded" : ""}">${lucideIcon("chevron-right", "lucide lucide-xs")}</span>`
          : `<span class="si-tree-chevron" style="visibility:hidden">${lucideIcon("chevron-right", "lucide lucide-xs")}</span>`;
        return `<div class="si-tree-entry si-tree-inline" style="padding-left:${indent}px">
            ${chevron}
            <span class="si-tree-icon"><img src="${icon}" class="icon" style="width:14px;height:14px"></span>
            <input class="si-tree-inline-input" type="text" spellcheck="false" autocomplete="off" value="${this.esc(name)}">
          </div>`;
      };
      /* The inline row goes to its sorted position — folders above files —
         instead of always sitting on top of the folder's children. */
      const inlineName = inlineValue || (inlineCreate?.isDir ? "untitled" : "untitled.txt");
      let inlinePlaced = !inlineCreate || inlineCreate.parent !== dirPath;
      for (const entry of sorted) {
        if (!inlinePlaced) {
          const createIsDir = inlineCreate!.isDir;
          const before = createIsDir === entry.isDirectory
            ? inlineName.localeCompare(entry.name) <= 0
            : createIsDir && !entry.isDirectory;
          if (before) {
            out.push(inlineRowHtml(createIsDir));
            inlinePlaced = true;
          }
        }
        const fullPath = joinPath(dirPath, entry.name);
        if (inlineRename && inlineRename.path === fullPath) {
          const isExp = entry.isDirectory && expandedDirs.has(fullPath);
          out.push(inlineRowHtml(entry.isDirectory, isExp));
          if (isExp) {
            await renderRecursive(fullPath, depth + 1, out);
          }
          continue;
        }
        if (entry.isDirectory) {
          const isExp = expandedDirs.has(fullPath);
          out.push(`<div class="si-tree-entry" draggable="true" data-path="${this.esc(fullPath)}" data-dir="true" style="padding-left:${indent}px">
            <span class="si-tree-chevron${isExp ? " expanded" : ""}">${lucideIcon("chevron-right", "lucide lucide-xs")}</span>
            <span class="si-tree-icon"><img src="${getFolderIcon(entry.name, isExp)}" class="icon" style="width:14px;height:14px"></span>
            <span class="si-tree-name">${this.esc(entry.name)}</span>
          </div>`);
          if (isExp) {
            await renderRecursive(fullPath, depth + 1, out);
          }
        } else {
          out.push(`<div class="si-tree-entry" draggable="true" data-path="${this.esc(fullPath)}" data-file="true" style="padding-left:${indent}px">
            <span class="si-tree-chevron" style="visibility:hidden">${lucideIcon("chevron-right", "lucide lucide-xs")}</span>
            <span class="si-tree-icon"><img src="${getFileIcon(entry.name)}" class="icon" style="width:14px;height:14px"></span>
            <span class="si-tree-name">${this.esc(entry.name)}</span>
          </div>`);
        }
      }
      // Empty folder (or a name sorting last): the inline row still shows.
      if (!inlinePlaced) out.push(inlineRowHtml(inlineCreate!.isDir));
    };

    /* True only when the path exists and is a directory. Used to reject a
       stale workspace binding (the backend service keeps a global workspace
       path, and restored view state can carry an old one) before it is
       allowed to become the tree root. */
    const isDirectory = async (p: string): Promise<boolean> => {
      if (!p) return false;
      try {
        // readDirectory resolves to null for non-directories / missing paths.
        return !!(await api?.readDirectory?.(p));
      } catch {
        return false;
      }
    };

    const renderTree = async () => {
      if ((inlineCreate || inlineRename) && !forceTreeRender) return;
      forceTreeRender = false;
      const st = getState();
      // Root selection, in priority order, each candidate VALIDATED on disk:
      //   1. the bound workspace, but only in workspace mode (a stale workspace
      //      path or a lingering "workspace" flag must not hijack general mode),
      //   2. this session's files directory.
      // Both feed the same tree component; only the root differs. An
      // unvalidated root would win the race and leave general mode blank.
      const sid = st.sessionId;
      const candidates: string[] = [];
      if (st.workspaceMode === "workspace" && st.activeWorkspace) {
        candidates.push(st.activeWorkspace);
      }
      const sessionDir = sid ? await resolveSessionRoot(sid) : "";
      if (sessionDir) candidates.push(sessionDir);
      let root = "";
      for (const cand of candidates) {
        if (await isDirectory(cand)) { root = cand; break; }
      }
      // No candidate validated (e.g. a brand-new session dir is created by the
      // IPC only on first call): fall back to the preferred one so the empty
      // state, retry loop and diagnostics below still run.
      if (!root) root = candidates[0] || "";
      if (!root) {
        // No workspace and no session id yet (fresh boot before any session
        // is bound): show the subtle empty-tree view and, once a session id
        // exists, ask the backend as a secondary source. The main-process
        // IPC above is the primary resolver.
        rootPath = "";
        lastTreeHtml = "";
        if (sid && configReqSid !== sid) {
          configReqSid = sid;
          configReqAt = 0;
          configReqCount = 0;
        }
        if (sid) {
          invalidateSessionRoot();
          if (!configReqSid) configReqSid = sid;
          const now = Date.now();
          if (configReqCount < 30 && now - configReqAt > 3000) {
            configReqAt = now;
            configReqCount++;
            void send({ type: "get_session_files_dir", session_id: sid } as any);
          }
        }
        const currentEmpty = treeBody.querySelector(".si-empty-center");
        if (!currentEmpty || currentEmpty.querySelector(".ea-spinner")) {
          treeBody.innerHTML = emptyState("folder-open", t("sessionInner.filesEmpty"));
          if (typeof (window as any).lucide !== "undefined") {
            (window as any).lucide.createIcons({ root: treeBody });
          }
        }
        return;
      }
      if (root !== rootPath) {
        // Root changed (workspace switch or session switch): persist this
        // root's expansion snapshot (VSCode keeps per-explorer fold state),
        // restore the incoming root's own, then force a full re-render.
        if (rootPath) SessionInner._editorExpandState.set(rootPath, new Set(expandedDirs));
        expandedDirs.clear();
        const saved = SessionInner._editorExpandState.get(root);
        if (saved) {
          for (const p of saved) expandedDirs.add(p);
        }
        lastTreeHtml = "";
      }
      rootPath = root;
      dirCache.clear();
      // Root resolved: reset the get_config retry budget for future
      // post-switch empty-root rounds.
      configReqCount = 0;
      const out: string[] = [];
      await renderRecursive(rootPath, 0, out);
      const html = out.length
        ? out.join("")
        : emptyState("folder-open", t("sessionInner.filesEmpty"));
      if (html === lastTreeHtml) return;
      const prevScroll = treeBody.scrollTop;
      const selEl = treeBody.querySelector(".si-tree-entry.selected") as HTMLElement | null;
      const selPath = selEl ? selEl.dataset.path || "" : "";
      lastTreeHtml = html;
      treeBody.innerHTML = html;

      /* Delegated tree interaction.  Every render replaces the rows, so
         binding handlers per row (2-6 each) re-walked the tree and piled up
         listeners on detached nodes.  One set of listeners on the stable
         container survives every rebuild. */
      if (!treeBody.dataset.treeWired) {
        treeBody.dataset.treeWired = "1";
        const rowOf = (target: EventTarget | null): HTMLElement | null =>
          (target as HTMLElement | null)?.closest<HTMLElement>(".si-tree-entry[data-path]") ?? null;

        treeBody.addEventListener("click", (ev: MouseEvent) => {
          const el = rowOf(ev.target);
          const path = el?.dataset.path;
          if (!el || !path) return;
          treeBody.querySelectorAll(".si-tree-entry.selected").forEach((s) => s.classList.remove("selected"));
          el.classList.add("selected");
          if (el.hasAttribute("data-dir")) {
            void (async () => {
              if (expandedDirs.has(path)) {
                expandedDirs.delete(path);
              } else {
                await fetchDir(path);
                expandedDirs.add(path);
              }
              persistExpandState();
              await renderTree();
            })();
          } else {
            this.openFileInEditor(path);
          }
        });

        treeBody.addEventListener("contextmenu", (ev: MouseEvent) => {
          const el = rowOf(ev.target);
          const path = el?.dataset.path;
          if (!el || !path) return;
          showTreeCtx(ev, path, el.hasAttribute("data-dir"), el);
        });

        /* Drag-and-drop: rows are drag sources; folder rows and the empty tree
           area are drop targets (move the entry there).  Dropping on the chat
           composer attaches the path — see the drop handler in files.ts.
           Visuals come from the shared drag system: one lifted clone plus the
           shared .ea-drop-target plate on the folder / root area. */
        let treeDropRow: HTMLElement | null = null;
        const clearTreeDropMark = (): void => {
          if (treeDropRow) treeDropRow.classList.remove("ea-drop-target");
          treeDropRow = null;
          treeBody.classList.remove("ea-drop-target");
        };
        const markTreeDropRow = (row: HTMLElement | null): void => {
          if (treeDropRow === row) return;
          if (treeDropRow) treeDropRow.classList.remove("ea-drop-target");
          treeDropRow = row;
          if (row) {
            treeBody.classList.remove("ea-drop-target");
            row.classList.add("ea-drop-target");
          }
        };

        treeBody.addEventListener("dragstart", (ev: DragEvent) => {
          const el = rowOf(ev.target);
          const srcPath = el?.dataset.path;
          if (!el || !srcPath || !ev.dataTransfer) return;
          treeDragPath = srcPath;
          clearTreeDropMark();
          ev.dataTransfer.effectAllowed = "copyMove";
          ev.dataTransfer.setData("application/x-encre-path", srcPath);
          ev.dataTransfer.setData("text/plain", srcPath);
          beginHtml5DragVisual(ev, el, {
            kind: "row",
            radius: "var(--radius-sm)",
          });
        });

        treeBody.addEventListener("dragend", () => {
          clearTreeDropMark();
          treeDragPath = null;
        });

        treeBody.addEventListener("dragover", (ev: DragEvent) => {
          if (!treeDragPath) return;
          const el = rowOf(ev.target);
          if (el) {
            if (el.hasAttribute("data-dir") && el.dataset.path !== treeDragPath) {
              ev.preventDefault();
              if (ev.dataTransfer) ev.dataTransfer.dropEffect = "move";
              markTreeDropRow(el);
            } else {
              markTreeDropRow(null);
              treeBody.classList.remove("ea-drop-target");
            }
            return;
          }
          ev.preventDefault();
          if (ev.dataTransfer) ev.dataTransfer.dropEffect = "move";
          markTreeDropRow(null);
          treeBody.classList.add("ea-drop-target");
        });

        treeBody.addEventListener("dragleave", (ev: DragEvent) => {
          const el = rowOf(ev.target);
          const related = ev.relatedTarget as Node | null;
          if (el) {
            if (!related || !el.contains(related)) {
              if (treeDropRow === el) {
                el.classList.remove("ea-drop-target");
                treeDropRow = null;
              }
            }
          } else if (ev.target === treeBody && !treeBody.contains(related)) {
            treeBody.classList.remove("ea-drop-target");
          }
        });

        treeBody.addEventListener("drop", async (ev: DragEvent) => {
          const el = rowOf(ev.target);
          if (el) {
            ev.preventDefault();
            ev.stopPropagation();
            const targetPath = el.dataset.path;
            const validDir = !!targetPath && el.hasAttribute("data-dir") && targetPath !== treeDragPath;
            const settleRect = validDir ? el.getBoundingClientRect() : null;
            clearTreeDropMark();
            finishDragVisual(settleRect);
            if (validDir && targetPath) await moveTreeEntry(targetPath);
            return;
          }
          const dragPath = treeDragPath;
          clearTreeDropMark();
          if (!dragPath || !rootPath) return;
          ev.preventDefault();
          finishDragVisual(null);
          await moveTreeEntry(rootPath);
        });

        // A drag that ends outside the tree (composer, another panel, or the
        // OS) never fires the tree's own leave/drop handlers, so clear every
        // drop decoration on dragend and on bubbling drop as backup.
        const clearDragState = (): void => {
          clearTreeDropMark();
          treeDragPath = null;
        };
        document.addEventListener("dragend", clearDragState);
        document.addEventListener("drop", clearDragState);
      }

      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: treeBody });
      }

      /* Inline editor wiring: Enter commits, Escape cancels, losing focus
         commits (exactly like the VS Code explorer), and a detached input
         (tree rebuilt for another reason) is ignored instead of committing. */
      const inlineInput = treeBody.querySelector<HTMLInputElement>(".si-tree-inline-input");
      if (inlineInput) {
        let settled = false;
        const finish = async (commit: boolean): Promise<void> => {
          if (settled) return;
          settled = true;
          const raw = inlineValue.trim().replace(/（/g, "(").replace(/）/g, ")");
          const creating = inlineCreate;
          const renaming = inlineRename;
          inlineCreate = null;
          inlineRename = null;
          inlineValue = "";
          lastTreeHtml = "";
          if (!commit || !raw) {
            await renderTree();
            return;
          }
          if (creating) {
            const parentDir = creating.parent;
            const res = creating.isDir
              ? await api?.createFolder(parentDir, raw)
              : await api?.createFile(parentDir, raw);
            if (res && res.success) {
              dirCache.delete(parentDir);
              expandedDirs.add(parentDir);
              persistExpandState();
            } else if (res && res.error) {
              Dialog.alert(t("dialog.error"), res.error, { scope: "session" });
            }
          } else if (renaming) {
            const currentName = renaming.path.split(/[/\\]/).pop() || renaming.path;
            if (raw !== currentName) {
              const res = await api?.renamePath(renaming.path, raw);
              if (res && res.success) {
                purgeTreeCache(renaming.path);
                dirCache.delete(renaming.path.replace(/[/\\][^/\\]+$/, "") || rootPath);
              } else if (res && res.error) {
                Dialog.alert(t("dialog.error"), res.error, { scope: "session" });
              }
            }
          }
          await renderTree();
        };
        inlineInput.addEventListener("input", () => { inlineValue = inlineInput.value; });
        inlineInput.addEventListener("click", (ev) => ev.stopPropagation());
        inlineInput.addEventListener("mousedown", (ev) => ev.stopPropagation());
        inlineInput.addEventListener("contextmenu", (ev) => ev.stopPropagation());
        inlineInput.addEventListener("keydown", (ev: KeyboardEvent) => {
          if (ev.key === "Enter") {
            ev.preventDefault();
            ev.stopPropagation();
            void finish(true);
          } else if (ev.key === "Escape") {
            ev.preventDefault();
            ev.stopPropagation();
            void finish(false);
          }
        });
        inlineInput.addEventListener("blur", () => {
          if (!document.contains(inlineInput)) return;
          void finish(true);
        });
        if (inlineFresh) {
          inlineFresh = false;
          inlineInput.focus();
          // Select the stem only, so typing replaces the name but keeps ".ext".
          const value = inlineInput.value;
          const dot = value.lastIndexOf(".");
          inlineInput.setSelectionRange(0, dot > 0 ? dot : value.length);
        }
      }

      if (selPath) {
        const restored = treeBody.querySelector<HTMLElement>(`.si-tree-entry[data-path="${CSS.escape(selPath)}"]`);
        if (restored) restored.classList.add("selected");
      }
      treeBody.scrollTop = prevScroll;
    };

    /* Initial render (empty state or tree depending on active workspace). */
    await renderTree();

    // State-driven refresh: in general mode the tree root (the session files
    // directory) arrives ASYNCHRONOUSLY — from the boot config push, the
    // session_ready reply, or the dedicated get_session_files_dir round trip.
    // Rendering only on mount + a poller left the tree stuck on the empty
    // state whenever that reply landed after the first render, which is
    // exactly what happened in general mode. Drive re-renders off the state
    // itself so a late root always paints.
    const offTreeState = subscribe(() => {
      if (!panel.isConnected) {
        offTreeState();
        return;
      }
      void renderTree();
    }, ["sessionFilesDirs", "sessionId", "activeWorkspace"]);

    // Expose an immediate refresh hook so switching back to this tab can
    // update the tree without waiting for the next poll tick.
    (panel as any)._siRefreshTree = () => { void renderTree(); };

    // Keep the file tree fresh: re-render every 2s while the panel is mounted
    // and visible, so files created/removed on disk appear in real time
    // without manual refresh.  Deliberately not gated on the panel's
    // "active" class — panels rebuilt after a session/mode switch can lose
    // that class and silently stall the poller.
    //
    // NOTE: the poller must NOT be gated on the left shell sidebar's
    // "sidebar-hidden" class.  This tree lives in the CONTENT area, which
    // stays visible when the left sidebar is collapsed; honouring that flag
    // here froze the tree forever for users who hide the sidebar.
    const panelTimer = window.setInterval(() => {
      if (!panel.isConnected) return;
      if (document.hidden) return;
      // A panel parked in a background tab has no laid-out box; its next
      // activation re-renders via _siRefreshTree, so skipping is safe.
      // (getClientRects, not offsetParent: the latter is null for panels
      // inside any position:fixed ancestor even when fully visible.)
      if (panel.getClientRects().length === 0) return;
      // External changes must show up too: the warm dirCache would otherwise
      // hide files created/removed outside this panel forever.  Re-list from
      // disk every tick; tree HTML identical to lastFrame is still skipped
      // by the renderTree diff, so steady state costs only the listing.
      dirCache.clear();
      void renderTree();
    }, 2000);
    (panel as any)._siTreeTimer = panelTimer;

    /* Toolbar (VSCode-explorer style): new file / new folder / refresh /
       collapse-all.  All actions reuse the tree context-menu backend calls;
       they act on the resolved tree root and are no-ops without one. */
    panel.querySelectorAll<HTMLElement>(".si-editor-head-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!rootPath) return;
        const act = btn.dataset.act || "";
        if (act === "new-file" || act === "new-folder") {
          // Anchor to the selected tree entry, VSCode-style: a directory
          // receives the new entry directly, a file's parent directory does,
          // and with no selection at all we fall back to the tree root.
          const sel = treeBody.querySelector(".si-tree-entry.selected") as HTMLElement | null;
          const selPath = sel?.dataset.path || "";
          let target = rootPath;
          if (selPath) {
            target = sel!.dataset.dir ? selPath : (selPath.replace(/[/\\][^/\\]+$/, "") || rootPath);
          }
          await treeCtxAction(act, target, true);
        } else if (act === "refresh") {
          // Force a full re-read: the poller keeps dirCache warm, so a manual
          // refresh must invalidate it to pick up out-of-band disk changes.
          dirCache.clear();
          lastTreeHtml = "";
          await renderTree();
        } else if (act === "collapse-all") {
          expandedDirs.clear();
          persistExpandState();
          await renderTree();
        }
      });
    });

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: panel });
    }
  }

  private static _imgExts = new Set(["png","jpg","jpeg","gif","webp","ico","bmp","svg","avif","tif","tiff","heic","heif"]);
  private static _videoExts = new Set(["mp4","avi","mov","wmv","flv","mkv","webm"]);
  private static _mediaExts = new Set([...SessionInner._imgExts, ...SessionInner._videoExts]);

  private static _officeExts = new Set(["doc","docx","xls","xlsx","ppt","pptx"]);

  private static _binaryExts = new Set([
    "exe","dll","so","dylib","bin","dat","iso","img","dmg",
    "zip","rar","7z","gz","tar","bz2","xz","zst",
    "pdf",
    "mp3","wav","flac","ogg",
    "ttf","otf","woff","woff2","eot",
    "pyc","class","o","obj","lib","a","lo",
  ]);

  private _isBinaryContent(content: string): boolean {
    return /\0/.test(content);
  }

  /** In-flight single-click opens, keyed by path: a double-fire click used
   *  to race two readFile→createTab chains into duplicate code tabs. */
  private _openFileLocks = new Set<string>();

  async openFileInEditor(filePath: string, line?: number): Promise<void> {
    const lockKey = line ? `${filePath}#${line}` : filePath;
    if (this._openFileLocks.has(lockKey)) return;
    this._openFileLocks.add(lockKey);
    try {
      await this._openFileInEditor(filePath, line);
    } finally {
      this._openFileLocks.delete(lockKey);
    }
  }

  /** Reveal a 1-based line in an already-mounted code tab. */
  private revealLineInTab(tabId: string, line: number): void {
    const view = this.panelCodeEditors.get(tabId) as any;
    if (!view || typeof view.revealLineInCenter !== "function") return;
    view.revealLineInCenter(line);
    if (typeof view.setPosition === "function") {
      view.setPosition({ lineNumber: line, column: 1 });
    }
    if (typeof view.focus === "function") view.focus();
  }

  /** Focus an already-open sidebar tab (e.g. a terminal opened from the
   *  execution dock). No-op when the id is unknown. */
  public async focusTab(id: string): Promise<void> {
    if (!this.tabs.some((tb) => tb.id === id)) return;
    this.revealPanel();
    this.activeTab = id;
    await this.renderTabs();
  }

  private async _openFileInEditor(filePath: string, line?: number): Promise<void> {
    const api = (window as any).electronAPI;
    if (!api) return;
    const name = filePath.split(/[/\\]/).pop() || filePath;
    const ext = filePath.split(".").pop()?.toLowerCase() || "";

    if (SessionInner._mediaExts.has(ext)) {
      await this._openMediaPreview(name, filePath);
      return;
    }

    if (SessionInner._officeExts.has(ext)) {
      await this._openOfficePreview(name, filePath);
      return;
    }

    const result = await api.readFile(filePath);
    if (!result) return;

    if (result.is_binary || SessionInner._binaryExts.has(ext) || this._isBinaryContent(result.content)) {
      await this._openBinaryPreview(name, filePath);
      return;
    }

    // Re-use existing code tab for this file, or create a new one
    const existing = this.tabs.find(t => t.type === "code" && t.filePath === filePath);
    if (existing) {
      this.activeTab = existing.id;
      this.revealPanel();
      await this.renderTabs();
      if (line) this.revealLineInTab(existing.id, line);
      return;
    }
    await this.createTab("code", { content: result.content, title: name, filePath, line });
  }

  private async _openBinaryPreview(name: string, filePath: string): Promise<void> {
    const existing = this.tabs.find(t => t.type === "binary" && t.filePath === filePath);
    if (existing) {
      this.activeTab = existing.id;
      await this.renderTabs();
      return;
    }
    const tabId = `binary-${Date.now()}`;
    this.tabs.push({
      id: tabId,
      type: "binary",
      label: name,
      closable: true,
      filePath,
    });
    this.activeTab = tabId;
    await this.renderTabs();
  }

  private async _openMediaPreview(name: string, filePath: string): Promise<void> {
    const existing = this.tabs.find(t => t.type === "media" && t.filePath === filePath);
    if (existing) {
      this.activeTab = existing.id;
      await this.renderTabs();
      return;
    }
    await this.createTab("media", { title: name, filePath });
  }

  private async _openOfficePreview(name: string, filePath: string): Promise<void> {
    const existing = this.tabs.find(t => t.type === "office" && t.filePath === filePath);
    if (existing) {
      this.activeTab = existing.id;
      await this.renderTabs();
      return;
    }
    await this.createTab("office", { title: name, filePath });
  }

  private setupMediaPanel(panel: HTMLElement, tabId: string, filePath: string, mediaType?: string): void {
    panel.style.overflow = "hidden";
    panel.style.background = "var(--bg-primary)";

    const existing = this.panelMediaViewers.get(tabId);
    if (existing) {
      if (!existing.destroyed) {
        if (existing.el.parentElement !== panel) {
          panel.appendChild(existing.el);
        }
        return;
      }
      // A torn-down instance keeps an empty container behind. Reusing it is
      // why a transcript rebuild (theme/skin switch) left the tab as a solid
      // black panel until the app restarted: the image was gone and the blob
      // URL revoked, but the tab still believed it had a live viewer.
      existing.el.remove();
      this.panelMediaViewers.delete(tabId);
    }

    const container = document.createElement("div");
    container.style.cssText = "width:100%;height:100%;display:flex;align-items:center;justify-content:center;background:var(--bg-primary);overflow:hidden;";
    panel.appendChild(container);

    const ext = filePath.split(".").pop()?.toLowerCase() || "";
    const isVideo = mediaType
      ? mediaType === "video"
      : SessionInner._videoExts.has(ext);

    // Persistent: the sidebar tab outlives transcript rebuilds, so
    // stopAllMedia() (run on every chat render, including theme switches)
    // must not destroy this viewer.
    const mv = new MediaViewer(container, { type: isVideo ? "video" : "image", src: filePath, persistent: true });
    this.panelMediaViewers.set(tabId, mv);
  }

  private setupOfficePanel(panel: HTMLElement, tabId: string, filePath: string): void {
    panel.style.overflow = "hidden";
    panel.style.background = "var(--bg-primary)";

    const existing = this.panelOfficeControllers.get(tabId);
    if (existing) {
      if (existing.parentElement !== panel) panel.appendChild(existing);
      return;
    }

    const container = document.createElement("div");
    container.className = "si-office-viewer";
    panel.appendChild(container);
    this.panelOfficeControllers.set(tabId, container);

    const ext = filePath.split(".").pop()?.toLowerCase() || "";
    const name = baseName(filePath) || filePath;
    const api = (window as any).electronAPI;
    if (!api) return;

    // Read the file and mount the viewer in place once. Editor edits are
    // applied straight to the open window (silent in-place save), so nothing
    // ever re-enters this function and no loading state appears after open.
    const setOfficeDirty = (dirty: boolean) => {
      if (!!this._dirtyTabs.get(tabId) === dirty) return;
      this._dirtyTabs.set(tabId, dirty);
      this._refreshTabClose(tabId);
    };
    const mount = () => {
      container.innerHTML = "";
      // Branded loading state while the office file is being read and parsed.
      EALoader.mountCentered(container);
      return api.readFileBase64(filePath).then(async (r: any) => {
        // Any outcome below replaces the loading state outright.
        EALoader.destroyMounted(container);
        if (!r || !r.data) {
          container.innerHTML = emptyState("file-x-2", this.esc(t("sessionInner.binaryFileNotShown")));
          safeCreateIcons(container);
          return;
        }
        const bin = Uint8Array.from(atob(r.data), (c) => c.charCodeAt(0));
        try {
          // Fluent 2 / Office 2026 window: shared title bar, ribbon, find bar
          // and status bar (office/chrome.ts) around one of the three real
          // editors (office/word.ts, office/excel.ts, office/pptx.ts).
          // `filePath` is what lets the editors save in place and reveal the
          // file; `onDirtyChange` mirrors unsaved edits onto the tab dot.
          const handle = await mountOfficeViewer(container, {
            ext,
            buffer: bin.buffer as ArrayBuffer,
            fileName: name,
            filePath,
            onDirtyChange: setOfficeDirty,
          });
          (container as any)._officeCleanup = handle.destroy;
        } catch (e) {
          container.innerHTML = emptyState("alert-triangle", this.esc(String(e)));
          safeCreateIcons(container);
        }
      });
    };
    void mount();
  }

  private setupBinaryPanel(panel: HTMLElement): void {
    panel.innerHTML = emptyState("file-x-2", t("sessionInner.binaryFileNotShown"));
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: panel });
    }
  }

  private async setupCodePanel(panel: HTMLElement, tabId: string, content: string, filePath: string, line?: number): Promise<void> {
    panel.style.overflow = "hidden";
    panel.style.background = "var(--editor-bg)";

    const existing = this.panelCodeEditors.get(tabId);
    if (existing) {
      const container = existing._codeContainer;
      if (container && container.parentElement !== panel) {
        panel.appendChild(container);
      }
      return;
    }

    const container = document.createElement("div");
    container.style.cssText = "width:100%;height:100%;background:var(--editor-bg);";
    panel.appendChild(container);

    const ext = filePath.split(".").pop()?.toLowerCase() || "";
    const isDark = document.documentElement.getAttribute("data-theme") !== "light";

    // Branded loading state for the (first-open) Monaco cold load: without
    // it the panel is a blank rectangle for the entire ~3MB bundle fetch.
    // When Monaco is already warm, mount+resolve+destroy happen inside one
    // microtask run and never paint, so there is no flash.
    EALoader.mountCentered(container);
    let editor: typeof monaco.editor;
    try {
      editor = await getMonaco();
    } catch (err) {
      // Loader network failure / bundle timeout: never leave a blank tab.
      EALoader.destroyMounted(container);
      const msg = err instanceof Error ? err.message : String(err);
      console.error("[monaco] code panel load failed:", msg);
      const fail = document.createElement("div");
      fail.style.cssText =
        "display:flex;align-items:center;justify-content:center;height:100%;padding:24px;text-align:center;color:var(--text-secondary);font-size:13px;user-select:text;";
      fail.textContent = `${t("sessionInner.editorLoadFailed")}: ${msg}`;
      container.appendChild(fail);
      return;
    }
    EALoader.destroyMounted(container);
    const view = editor.create(container, {
      ...editorViewOptions(),
      value: content,
      language: monacoLang(ext),
      theme: isDark ? "encre-dark" : "encre-light",
      readOnly: false,
      automaticLayout: true,
      scrollBeyondLastLine: false,
      renderLineHighlight: "line",
      contextmenu: false,
      bracketPairColorization: { enabled: true },
      padding: { top: 8 },
    });

    // Deep-link: a reference chip carrying `line` opens with that line
    // centred and the caret on it. Only on first mount — later re-renders
    // reuse the live view and must not steal the user's scroll.
    if (line && line > 0) {
      view.revealLineInCenter(line);
      view.setPosition({ lineNumber: line, column: 1 });
    }

    // Selection strip for the code editor. Monaco keeps its own selection
    // model, so there is no DOM range to read here, and `.si-code-container`
    // is dead CSS — this anonymous div is the real host. A mouseup that ends
    // the drag is the only trigger, which is what keeps the strip one-shot.
    container.addEventListener("mouseup", (e: MouseEvent) => {
      // Left button only. Monaco reports the same selection for a right-press,
      // which would make the strip appear together with the editor's own
      // context menu — visibly the same copy action twice.
      if (e.button !== 0) return;
      const selection = view.getSelection();
      const codeModel = view.getModel();
      if (!selection || !codeModel || selection.isEmpty()) return;
      const text = codeModel.getValueInRange(selection);
      if (!text.trim()) return;
      const host = container.getBoundingClientRect();
      const pos = view.getScrolledVisiblePosition(selection.getEndPosition());
      const top = pos ? host.top + pos.top : host.top;
      const height = pos ? pos.height : 16;
      showSelectionActionBarFor({
        text,
        kind: "code",
        rect: { left: host.left, top, right: host.right, bottom: top + height },
      });
    });

    const model = view.getModel();
    if (model && typeof model.onDidChangeContent === "function") {
      // Auto-save is a real write: the buffer goes to its own file a beat after
      // the last keystroke.  The tab guard is what keeps a pending timer from
      // landing on disk after the user closed the tab and chose "don't save".
      let saveTimer = 0;
      const scheduleAutoSave = () => {
        if (!filePath || !_settingBool("editor_auto_save", false)) return;
        window.clearTimeout(saveTimer);
        saveTimer = window.setTimeout(() => {
          if (this.panelCodeEditors.get(tabId) !== view) return;
          const value = model.getValue();
          if (value === content) return;
          void window.electronAPI?.writeFile?.(filePath, value).then((ok) => {
            if (!ok || this.panelCodeEditors.get(tabId) !== view) return;
            content = value;
            if (this._dirtyTabs.get(tabId)) {
              this._dirtyTabs.set(tabId, false);
              this._refreshTabClose(tabId);
            }
          });
        }, 600);
      };
      model.onDidChangeContent(() => {
        const dirty = model.getValue() !== content;
        if (dirty !== !!this._dirtyTabs.get(tabId)) {
          this._dirtyTabs.set(tabId, dirty);
          this._refreshTabClose(tabId);
        }
        scheduleAutoSave();
      });
    }

    (view as any)._codeContainer = container;
    registerEditor(view);
    this.panelCodeEditors.set(tabId, view);

    /* context menu (reuses the app's standard context-menu UI) */
    const ctxMenu = document.createElement("div");
    ctxMenu.className = "context-menu hidden";
    ctxMenu.setAttribute("id", `code-ctx-menu-${tabId}`);
    document.body.appendChild(ctxMenu);
    let ctxEditorTarget: any = null;

    container.addEventListener("contextmenu", (ev: MouseEvent) => {
      ev.preventDefault();
      ctxEditorTarget = view;
      renderContextMenuItems(
        [
          {
            action: "copy",
            icon: "copy",
            label: t("sessionInner.termCopy"),
            onClick: () => {
              const sel = ctxEditorTarget?.getSelection();
              const model = ctxEditorTarget?.getModel();
              const text = sel && model && !sel.isEmpty() ? model.getValueInRange(sel) : "";
              if (text) navigator.clipboard.writeText(text).catch(() => {});
            },
          },
          {
            action: "paste",
            icon: "clipboard",
            label: t("sessionInner.termPaste"),
            onClick: () => {
              navigator.clipboard.readText().then((text) => {
                if (!text || !ctxEditorTarget) return;
                const sel = ctxEditorTarget.getSelection();
                if (sel) {
                  ctxEditorTarget.executeEdits("ctx-paste", [{ range: sel, text, forceMoveMarkers: true }]);
                }
                ctxEditorTarget.focus();
              }).catch(() => {});
            },
          },
          { divider: true },
          {
            action: "send",
            icon: "send",
            label: t("sessionInner.termSendToChat"),
            onClick: () => void this._sendCodeToChat(ctxEditorTarget, filePath),
          },
          ...pluginMenuSpecs("code_editor", { path: filePath }),
        ],
        { container: ctxMenu },
      );
      // No `target` here: the target highlight is a translucent wash that
      // would cover the whole Monaco surface and visibly recolour the editor
      // background while the menu is open. A code pane needs no "which pane
      // did I click" affordance — the menu already opens where the pointer is.
      showContextMenu(ctxMenu, ev.clientX, ev.clientY);
    }, true);

    const outsideClick = (e: MouseEvent) => {
      if (!ctxMenu.contains(e.target as Node)) {
        hideAnimated(ctxMenu);
      }
    };
    document.addEventListener("click", outsideClick);

    (view as any)._ctxMenuCleanup = () => {
      ctxMenu.remove();
      document.removeEventListener("click", outsideClick);
    };
  }

  /** Add the (possibly modified) content of a code editor to the conversation. */
  private async _sendCodeToChat(view: any, filePath: string): Promise<void> {
    const name = filePath.split(/[/\\]/).pop() || filePath;
    const content = view.getValue() || "";
    await attachTextContent(name, content);
  }

  private _reviewLoad: ((filePath?: string, forceRefresh?: boolean) => Promise<void>) | null = null;
  private _reviewMode: "git" | "artifact" = "git";
  private _reviewFilter: string = "all";
  private _reviewArtifact: ArtifactItem | null = null;
  private _reviewRequestSeq = 0;
  private _reviewTreeCache = new Map<string, HTMLElement>();
  // Bounded like the other review caches: evict the oldest entry (Map
  // insertion order) once the cap is hit so one long session cannot pin
  // every tree it ever rendered.
  private cachePutEl(cache: Map<string, HTMLElement>, key: string, value: HTMLElement, max = 60): void {
    if (cache.size >= max) {
      const oldest = cache.keys().next().value;
      if (oldest !== undefined) cache.delete(oldest);
    }
    cache.set(key, value);
  }
  // Review display toggles (set by the action menu).
  private _reviewWrap = false;        // word wrap
  private _reviewFullFile = true;     // false => truncate large diffs
  private _reviewWordDiff = false;     // inline word diff
  private _reviewHideWs = false;       // dim whitespace-only lines
  private _reviewSplitView = false;    // two-column split diff
  private _reviewCollapsed = false;    // collapse all diff bodies
  // VS Code-style source-control layout toggles for the change list.
  private _reviewViewAsTree = false;   // false = flat list, true = nested folders
  private _reviewSecCollapsed: { staged?: boolean; changes?: boolean } = {};
  // Context key last used to render the review panel (workspace/session/mode).
  // Switching context resets per-panel view toggles so one session's collapse
  // /split state doesn't leak into another conversation or mode.
  private _reviewContextKey = "";
  private _reviewDiffEl: HTMLElement | null = null;  // ref for CSS class toggling
  // Live re-apply hook owned by the mounted review panel: it re-reads the two
  // Settings-owned toggles and re-renders when the split flag flips (see
  // `_applyReviewSettings`).  Null while no review panel is mounted.
  private _reviewApply: (() => void) | null = null;
  private _reviewSettingsSig = "";
  // Observers created by setupReviewPanel; disconnected before the next setup
  // so repeatedly rendering the review panel doesn't accumulate live
  // observers on detached panels.
  private _reviewObservers: Array<ResizeObserver | MutationObserver> = [];
  private _reviewCleanups: Array<() => void> = [];

  /** Public entry point called from App when a "View Changes" button is clicked. */
  /** Un-hide the panel so a tab opened from the chat is actually visible.
   *  A hidden panel still accepts tabs -- they just land where nobody can
   *  see them, which read as "clicking the file does nothing". */
  public revealPanel(): void {
    if (!this.isSidebarHidden()) return;
    // Re-render info panel content since it was skipped while hidden
    this.openSidebar({ render: true });
  }

  public showReviewTab(path: string, artifact?: ArtifactItem): void {
    // Ensure sidebar is visible when showing review
    this.revealPanel();
    if (artifact) {
      this._reviewFilter = "lastRound";
      this._reviewMode = "artifact";
      this._reviewArtifact = artifact;
    } else {
      // No artifact: review git changes when a workspace is open, otherwise
      // fall back to the session's artifacts (all changes).
      const hasWs = !!getState().activeWorkspace;
      this._reviewFilter = hasWs ? "all" : "lastRound";
      this._reviewMode = hasWs ? "git" : "artifact";
      this._reviewArtifact = null;
    }
    this.openReviewTab(path);
  }

  /** Open (or focus) the Workflow / Team sidebar tab (empty shell). */
  public openOrchestrationTab(_toolCallId?: string): void {
    this.revealPanel();
    let tab = this.tabs.find((t) => t.type === "orchestration");
    if (!tab) {
      tab = { id: "orchestration", type: "orchestration", label: tabLabel("orchestration"), closable: true, defLabel: true };
      this.tabs.push(tab);
      _saveTabs(this.tabs);
    }
    this.activeTab = tab.id;
    this._teamDetail = null;
    this._teamLeaderOpen = false;
    (window as any).__pendingTeamMemberView = undefined;
    this.requestRender();
    void this.renderTabs();
    this._requestTeamState();
  }

  private setupOrchestrationPanel(panel: HTMLElement): void {
    panel.innerHTML = `<div class="team-panel-root"></div>`;
    const root = panel.querySelector(".team-panel-root") as HTMLElement;
    const refresh = () => this._renderTeamPanel(root);
    (panel as any)._siRefreshOrchestration = refresh;
    refresh();
    this._requestTeamState();
  }

  private closeReviewTab(): void {
    this.closeTab("review");
  }

  private openReviewTab(filePath?: string): void {
    const createNew = !this.tabs.some((t) => t.type === "review");
    if (createNew) {
      this.tabs.push({ id: "review", type: "review", label: tabLabel("review"), closable: true, defLabel: true });
      this._reviewFilePending = filePath;
    }
    this.activeTab = "review";
    this.renderTabs();
    if (!createNew) {
      if (this._reviewLoad) this._reviewLoad(filePath);
    }
  }
  private _reviewFilePending: string | undefined;

  /* ── Tab Events ──────────────────────────────────────────────────── */

  private bindTabEvents(): void {
    // Close affordance for sidebar tabs is the icon-slot × (mode-chip
    // pattern); tooltips below carry data-tab from the
    // parent <button>. Also attach middle-click-to-close on the tab itself.
    const closeTab = (el: HTMLElement) => {
      const tabEl = el.closest(".tab") as HTMLElement;
      if (!tabEl) return;
      const id = tabEl.dataset.tab;
      if (id) this.closeTab(id);
    };
    this.tabList.addEventListener("wheel", (e) => {
      if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
        e.preventDefault();
        this.tabList.scrollLeft += e.deltaY;
      }
    }, { passive: false });
    this.tabList.querySelectorAll(".tab").forEach((tab, idx) => {
      const el = tab as HTMLElement;
      el.dataset.idx = String(idx);

      el.addEventListener("mousedown", (e) => {
        if (e.button === 1) e.preventDefault();
      });
      /* mode-chip pattern: the icon element carries the close click — it is
         the transparent-but-present click target behind the × pseudo-element
         that appears over it on hover.  Non-closable tabs keep plain icon
         behaviour (no handler, clicks fall through to activation). */
      const iconWrap = el.querySelector(".tab-icon-wrap");
      if (iconWrap && el.classList.contains("closable")) {
        iconWrap.addEventListener("click", (e) => {
          e.stopPropagation();
          closeTab(el);
        });
      }
      const onIcon = (e: Event) =>
        el.classList.contains("closable") && !!(e.target as HTMLElement).closest(".tab-icon-wrap");
      el.addEventListener("auxclick", (e) => {
        if ((e as MouseEvent).button === 1) {
          e.preventDefault();
          closeTab(el);
        }
      });

      /* Activate on click (unless dragged; icon click on closable tabs = close) */
      el.addEventListener("click", (e) => {
        if (onIcon(e)) return;
        if (this.wasDragged) { this.wasDragged = false; return; }
        const id = el.dataset.tab!;
        if (id !== this.activeTab) {
          this.activateTab(id);
        } else {
          const activeTab = this.tabs.find((tab) => tab.id === id);
          if (activeTab && activeTab.state === "done") this.setTabState(id, "");
        }
      });

      /* Drag start — only mark the element; the lifted ghost and slot marker
         appear once the pointer actually travels past the threshold. */
      el.addEventListener("mousedown", (e) => {
        if (e.button !== 0) return;
        if (onIcon(e)) return;
        this.wasDragged = false;
        this.dragEl = el;
        this.dragIdx = parseInt(el.dataset.idx ?? "-1");
        this.dragStartX = e.clientX;
        this.dragStartY = e.clientY;
        this.dragSlot = this.dragIdx;
        e.preventDefault();
      });
    });

    if (!this.dragBound) {
      this.dragBound = true;
      document.addEventListener("mousemove", (e) => {
        if (!this.dragEl) return;
        const dx = e.clientX - this.dragStartX;
        const dy = e.clientY - this.dragStartY;
        /* Only consider it a drag if moved more than 5px. */
        if (!this.wasDragged && Math.hypot(dx, dy) > 5) {
          this.wasDragged = true;
          beginPointerDragVisual(this.dragEl, e.clientX, e.clientY, {
            kind: "tab",
            radius: "var(--radius-sm)",
          });
          showDragOverlay();
        }
        if (!this.wasDragged) return;
        moveDragVisual(e.clientX, e.clientY);

        const barRect = this.tabList.getBoundingClientRect();
        /* Edge auto-scroll: nudge the strip when the pointer rests near an
           edge so long tab bars stay reachable during a drag. */
        const edge = 24;
        if (e.clientX < barRect.left + edge) {
          this.tabList.scrollLeft -= Math.min(16, (barRect.left + edge - e.clientX) * 0.4);
        } else if (e.clientX > barRect.right - edge) {
          this.tabList.scrollLeft += Math.min(16, (e.clientX - (barRect.right - edge)) * 0.4);
        }
        const freshBar = this.tabList.getBoundingClientRect();

        /* Slot-based insertion geometry: the slot counts how many non-dragged
           tabs' midpoints the pointer has passed, so every point in the strip
           maps to a real insertion slot with no dead zones. */
        const others = ([...this.tabList.querySelectorAll(".tab")] as HTMLElement[]).filter(
          (t) => t !== this.dragEl,
        );
        const firstRect = others.length ? others[0].getBoundingClientRect() : null;
        const lastRect = others.length ? others[others.length - 1].getBoundingClientRect() : null;
        const ltr = !firstRect || !lastRect || firstRect.left <= lastRect.left;
        let slot = 0;
        for (const t of others) {
          const r = t.getBoundingClientRect();
          const mid = r.left + r.width / 2;
          if (ltr ? e.clientX > mid : e.clientX < mid) slot++;
        }
        if (others.length) {
          if (ltr ? e.clientX >= freshBar.right : e.clientX <= freshBar.left) slot = others.length;
          else if (ltr ? e.clientX <= freshBar.left : e.clientX >= freshBar.right) slot = 0;
        }
        if (slot !== this.dragSlot) {
          this.dragSlot = slot;
          if (!others.length || !firstRect || !lastRect || slot === this.dragIdx) {
            setDropIndicator(null);
          } else {
            let x: number;
            if (slot <= 0) x = ltr ? firstRect.left - 3 : firstRect.right + 3;
            else if (slot >= others.length) x = ltr ? lastRect.right + 3 : lastRect.left - 3;
            else {
              const a = others[slot - 1].getBoundingClientRect();
              const b = others[slot].getBoundingClientRect();
              x = a.right <= b.left ? (a.right + b.left) / 2 : (b.right + a.left) / 2;
            }
            setDropIndicator({
              left: x - 1,
              top: freshBar.top + 8,
              width: 2,
              height: Math.max(10, freshBar.height - 16),
              orientation: "vertical",
            });
          }
        }
      });

      document.addEventListener("mouseup", () => {
        if (!this.dragEl) return;
        const dragged = this.dragEl;
        const from = this.dragIdx;
        const slot = this.dragSlot;
        const moved = this.wasDragged;
        hideDragOverlay();
        setDropIndicator(null);

        if (moved) {
          if (slot >= 0 && slot !== from) {
            const oldRects = new Map<string, DOMRect>();
            this.tabList.querySelectorAll<HTMLElement>(".tab").forEach((tab) => {
              oldRects.set(tab.dataset.tab || "", tab.getBoundingClientRect());
            });
            const tab = this.tabs.splice(from, 1)[0];
            if (tab) {
              this.tabs.splice(slot, 0, tab);
              _saveTabs(this.tabs);
              const pending = { oldRects, movedId: tab.id };
              this._pendingTabSettle = pending;
              void this.renderTabs().catch(() => {
                if (this._pendingTabSettle === pending) {
                  this._pendingTabSettle = null;
                  finishDragVisual(null);
                }
              });
            } else {
              finishDragVisual(dragged.getBoundingClientRect());
            }
          } else {
            finishDragVisual(dragged.getBoundingClientRect());
          }
        }

        this.dragEl = null;
        this.dragIdx = -1;
        this.dragSlot = -1;
      });
    }
  }

  /** FLIP the re-rendered tab strip after a drop and fly the ghost onto the
      moved tab so it visually lands in its new slot. */
  private _settlePendingTabReorder(): void {
    const pending = this._pendingTabSettle;
    if (!pending) return;
    this._pendingTabSettle = null;
    const tabs = Array.from(this.tabList.querySelectorAll<HTMLElement>(".tab"));
    const entries: Array<{ el: HTMLElement; rect: DOMRect }> = [];
    for (const tab of tabs) {
      const old = pending.oldRects.get(tab.dataset.tab || "");
      if (old) entries.push({ el: tab, rect: old });
    }
    const movedEl = tabs.find((tab) => tab.dataset.tab === pending.movedId) ?? null;
    playReflowEntries(entries);
    finishDragVisual(movedEl ? movedEl.getBoundingClientRect() : null);
  }

  public activateTab(id: string): void {
    // Activating a finished tab counts as seeing its result: clear the blue
    // "done" light so it never lingers on the tab the user is looking at.
    const openedTab = this.tabs.find((tab) => tab.id === id);
    if (openedTab && openedTab.state === "done") this.setTabState(id, "");
    this.activeTab = id;
    this.tabList.querySelectorAll(".tab").forEach((t) => {
      t.classList.toggle("active", (t as HTMLElement).dataset.tab === id);
    });
    // Remove the .si-home placeholder when switching to a real tab so it
    // doesn't remain visible underneath the .tab-panel.
    const homeEl = this.tabBody.querySelector(".si-home");
    if (homeEl && id !== "home") homeEl.remove();
    this.tabBody.querySelectorAll(".tab-panel").forEach((p) => {
      p.classList.toggle("active", (p as HTMLElement).dataset.panel === id);
    });
    if (id === "info") this.renderContent();
    if (id === "review" && getState().activeWorkspace && this._reviewFilter !== "all") {
      this._reviewFilter = "all";
      this._reviewMode = "git";
      this._reviewArtifact = null;
      if (this._reviewLoad) this._reviewLoad(undefined);
    }
    // Switching to a panel with a live-refreshing tree (editor) should show
    // the current disk state immediately instead of waiting for the next poll.
    const target = this.tabBody.querySelector(`.tab-panel[data-panel="${id}"]`) as HTMLElement | null;
    if (target && typeof (target as any)._siRefreshTree === "function") {
      (target as any)._siRefreshTree();
    }
  }

  /** Set the status light state for a tab by id. */
  public setTabState(tabId: string, state: "" | "running" | "awaiting_approval" | "permission" | "done"): void {
    const tab = this.tabs.find(t => t.id === tabId);
    if (tab) tab.state = state;
    const btn = this.tabList.querySelector(`.tab[data-tab="${tabId}"]`);
    if (!btn) return;
    const wrap = btn.querySelector(".tab-icon-wrap") as HTMLElement;
    if (!wrap) return;
    let dot = wrap.querySelector("svg.tab-indicator-pos") as SVGElement | null;
    if (state) {
      const mod = state === "running" ? "status-dot--active" : (state === "awaiting_approval" || state === "permission") ? "status-dot--attention" : "status-dot--done";
      if (!dot) {
        wrap.insertAdjacentHTML("afterbegin", statusDot(`${mod} tab-indicator-pos`));
      } else {
        dot.setAttribute("class", `status-dot ${mod} tab-indicator-pos`);
      }
    } else {
      if (dot) dot.remove();
    }
  }

  private async closeTab(id: string): Promise<void> {
    const idx = this.tabs.findIndex((tab) => tab.id === id);
    if (idx < 0) return;
    const tab = this.tabs[idx];

    if (tab.type === "orchestration") {
      this._teamDetail = null;
      this._teamLeaderOpen = false;
      (window as any).__pendingTeamMemberView = undefined;
    }

    // Unsaved code editors and Office documents: ask for confirmation inside the sidebar before closing.
    if ((tab.type === "code" || tab.type === "office") && this._dirtyTabs.get(id)) {
      const name = tab.label || (tab.filePath ? tab.filePath.split(/[/\\]/).pop() || tab.filePath : tab.id);
      const ok = await Dialog.confirmIn(
        this.el,
        t("sessionInner.closeUnsavedTitle"),
        t("sessionInner.closeUnsavedMessage", { name }),
        { primary: t("sessionInner.discardChanges") },
      );
      if (!ok) return;
    }
    if (tab.type === "terminal") {
      const terms = this.panelTerminals.get(id);
      if (terms) {
        for (const t of terms) {
          t.cleanup();
          t.resizeObs.disconnect();
          t.term.dispose();
          const api = (window as any).electronAPI;
          if (api) api.terminalKill(t.ptyId);
        }
        this.panelTerminals.delete(id);
        this.panelActiveTermIdx.delete(id);
      }
      const dd = document.querySelector(`#term-ctx-menu-${id}`);
      if (dd) dd.remove();
    }
    if (tab.type === "browser") {
      const bv = this.panelBrowsers.get(id);
      if (bv) {
        bv.destroy();
        this.panelBrowsers.delete(id);
      }
    }
    if (tab.type === "markdown") {
      const mp = this.panelMarkdownPreviews.get(id);
      if (mp) {
        mp.destroy();
        this.panelMarkdownPreviews.delete(id);
      }
    }
    if (tab.type === "code") {
      const editor = this.panelCodeEditors.get(id);
      if (editor) {
        if (typeof (editor as any)._ctxMenuCleanup === "function") {
          (editor as any)._ctxMenuCleanup();
        }
        unregisterEditor(editor);
        editor.dispose();
        this.panelCodeEditors.delete(id);
      }
      this._dirtyTabs.delete(id);
    }
    if (tab.type === "media") {
      const mv = this.panelMediaViewers.get(id);
      if (mv) {
        mv.destroy();
        this.panelMediaViewers.delete(id);
      }
    }
    if (tab.type === "office") {
      const c = this.panelOfficeControllers.get(id);
      if (c && typeof (c as any)._officeCleanup === "function") (c as any)._officeCleanup();
      this.panelOfficeControllers.delete(id);
      this._dirtyTabs.delete(id);
    }
    const subapp = this.panelSubapps.get(id);
    if (subapp) {
      subapp();
      this.panelSubapps.delete(id);
    }
    this.tabs.splice(idx, 1);
    _saveTabs(this.tabs);
    if (this.tabs.length === 0) {
      // The subwindow exists for its views; with the last one closed there is
      // nothing left to keep it open.
      if (inChildWindow()) {
        void window.electronAPI?.windowClose?.();
        return;
      }
      this.tabs = [];
      this.activeTab = "";
    } else if (this.activeTab === id) {
      // After closing the active tab, activation moves to the tab that took
      // the closed one's index (its right neighbour, unchanged when the tab
      // was last) — browsers activate. Falling back to `tabs[0]` yanked focus
      // to the leftmost tab and threw away the user's reading position.
      this.activeTab = this.tabs[Math.min(idx, this.tabs.length - 1)].id;
    }
    this.renderTabs();
    refreshDocks();
  }

  /* ── Resize ─────────────────────────────────────────────────────── */

  private bindResize(): void {
    const handle = this.el.querySelector(".ea-resize-sash") as HTMLElement;
    if (!handle) return;
    const applyWidth = (w: number): void => {
      this.applySidebarWidth(w);
    };
    bindResizeSash(handle, {
      min: 200,
      max: 800,
      getSize: () => this.sidebarWidth,
      setSize: applyWidth,
      resizingClassTarget: this.el,
      onCommit: (size) => {
        // Fullscreen stretches the panel to the full content width; a stray
        // commit there must not overwrite the split width.
        if (this.innerSidebarFullscreen) return;
        applyWidth(Math.min(800, Math.max(200, size)));
        this.persistSidebarWidth();
      },
    });
  }

  private restoreSidebarWidthForScope(): void {
    const s = getState();
    const scoped = !!(s.sessionId || s.activeWorkspace);
    const legacy = scoped
      ? [this._layoutStorageKey("sidebar-width", "global"), LEGACY_SIDEBAR_WIDTH_KEY]
      : undefined;
    const width = readLayoutSize(
      this._layoutStorageKey("sidebar-width", "workspace"),
      280,
      200,
      800,
      legacy,
    );
    this.applySidebarWidth(width);
  }

  private persistSidebarWidth(): void {
    writeLayoutSize(
      this._layoutStorageKey("sidebar-width", "workspace"),
      this.sidebarWidth,
      [this._layoutStorageKey("sidebar-width", "global"), LEGACY_SIDEBAR_WIDTH_KEY],
    );
  }

  saveWidth(): void {
    // Fullscreen stretches the panel to the whole content area; measuring that
    // would overwrite the user's draggable split width.
    if (this.innerSidebarFullscreen) return;
    this.persistSidebarWidth();
  }

  /** Publish the requested split width and its live clamped baseline in one
   *  place; every resize/open path goes through here. */
  private applySidebarWidth(w: number): void {
    this.sidebarWidth = w;
    this.el.style.setProperty("--sidebar-w", w + "px");
    this.syncSidebarBaseWidth();
  }

  private syncSidebarBaseWidth(): void {
    const mainBody = document.getElementById("main-body");
    const maxW = mainBody ? mainBody.getBoundingClientRect().width / 2 : this.sidebarWidth;
    const base = Math.max(0, Math.min(this.sidebarWidth, maxW));
    this.el.style.setProperty("--sidebar-base-w", `${base}px`);
  }

  restoreWidth(): void {
    this.applySidebarWidth(this.sidebarWidth);
  }

  /** Persisted open/closed flag of the inner sidebar for the active layout
   *  scope (`this._tabKey`: `session:<sid>` in normal mode, `ws:<path>` in
   *  workspace mode — the same scope as `sidebar-width`). Single source of
   *  truth, so a close survives session switches and app restarts. */
  private _writeStoredSidebarVisible(visible: boolean): void {
    if (!this._tabKey) return;
    writeLayoutString(layoutStorageKey("sidebar-visible", this._tabKey), visible ? "1" : "0");
  }

  private _readStoredSidebarVisible(): boolean {
    if (!this._tabKey) return false;
    return readLayoutString(layoutStorageKey("sidebar-visible", this._tabKey), "0") === "1";
  }

  /** Persist the live visibility of `this._tabKey`'s scope. The subwindow's
   *  tab layer is always the whole window; its visibility is not the main
   *  window's sidebar state and must not be remembered as such. */
  private saveSidebarVisibility(): void {
    if (inChildWindow()) return;
    this._writeStoredSidebarVisible(!this.isSidebarHidden());
  }

  /** Single source of truth for the inner sidebar's open state. */
  isSidebarHidden(): boolean {
    return this.el.classList.contains("hidden");
  }

  /** Canonical open path: sidebar markup, main-body reserve class and app
   *  sidebar collapse always change together here. Showing the panel always
   *  records it as the scope's visible state. */
  public openSidebar(opts: { render?: boolean } = {}): void {
    const mainBody = document.getElementById("main-body");
    const mainW = mainBody ? mainBody.getBoundingClientRect().width : this.sidebarWidth;
    this.animateSidebarState(() => {
      this.el.classList.remove("hidden");
      document.getElementById("main-body")?.classList.remove("sidebar-hidden");
    }, { targetWidth: Math.min(this.sidebarWidth, mainW / 2) });
    (window as any).__appSetSidebarCollapsed?.(true);
    if (opts.render) this.renderForce();
    // The mutation above ran synchronously; record the resulting open state.
    this.saveSidebarVisibility();
  }

  /** Canonical close path: leaving fullscreen, saving width/visibility and
   *  hiding always happen in one batched state mutation here. Programmatic
   *  cleanup passes `preserveFullscreen` so the session's fullscreen state
   *  survives settings / in-session teardown; only an explicit user close exits it.
   *
   *  `saveVisibility` means "this close is the user's decision for the scope":
   *  the closed state is persisted AFTER the panel is hidden. Programmatic
   *  teardown (session switch, settings, mode switch) omits it so the stored
   *  visibility of the scope is preserved and the panel comes back the way the
   *  user left it. (Saving before hiding used to record the pre-close `visible`
   *  state, so a closed sidebar reopened on the next visit to the session.) */
  public closeSidebar(opts: { saveWidth?: boolean; saveVisibility?: boolean; restoreAppSidebar?: boolean; preserveFullscreen?: boolean } = {}): void {
    if (opts.preserveFullscreen && this.innerSidebarFullscreen) {
      if (!this.isSidebarHidden() && opts.saveWidth) this.saveWidth();
      return;
    }
    if (this.innerSidebarFullscreen) this._writeStoredFullscreen(false);
    if (this.floatingDock?.isActive()) {
      this.floatingDock.close({ onSettled: () => this.closeSidebar(opts) });
      return;
    }
    if (!this.isSidebarHidden() && opts.saveWidth) this.saveWidth();
    const mainBody = document.getElementById("main-body");
    const leavingFullscreen = this.innerSidebarFullscreen;
    const fullWidth = mainBody ? mainBody.getBoundingClientRect().width : undefined;
    this.animateSidebarState(() => {
      if (this.innerSidebarFullscreen) this.applyInnerSidebarFullscreen(false);
      this.el.classList.add("hidden");
      mainBody?.classList.add("sidebar-hidden");
    }, { targetWidth: 0, pinContentWidth: leavingFullscreen ? fullWidth : undefined });
    if (opts.saveVisibility) this.saveSidebarVisibility();
    if (opts.restoreAppSidebar) (window as any).__appRestoreSidebar?.();
  }

  /**
   * Drop the tab/visibility memory of a session the backend deleted.
   *
   * Called (one task after the session switch) by the app-level
   * leaveRemovedSession() path. Only the lightweight descriptors are purged:
   * the browser and terminal maps hold live webviews/ptys whose teardown
   * belongs to closeTab(), so they are left referenced rather than silently
   * orphaned. A deleted id is never reused, so no stale tab can resurface.
   */
  forgetSession(sid: string): void {
    if (!sid) return;
    const key = "session:" + sid;
    this._sessionTabs.delete(key);
    this._sessionReviewState.delete(key);
    for (const surface of ["float-chat-width", "float-chat-height", "float-chat-side", "float-chat-open", "sidebar-width", "sidebar-visible", "inner-sidebar-fullscreen"]) {
      try { localStorage.removeItem(this._layoutStorageKey(surface, "session", sid)); } catch { /* storage unavailable */ }
    }
  }

  /** Record whether the user manually collapsed the inner sidebar. Persisted
   *  so a browser tool call never auto-reopens the panel against the user's
   *  will — the flag survives restarts and is only cleared by a manual
   *  restore through the session menu button. */
  markUserSidebarCollapsed(collapsed: boolean): void {
    try {
      if (collapsed) localStorage.setItem("session-sidebar-user-collapsed", "1");
      else localStorage.removeItem("session-sidebar-user-collapsed");
    } catch {}
  }

  isUserSidebarCollapsed(): boolean {
    try {
      return localStorage.getItem("session-sidebar-user-collapsed") === "1";
    } catch {
      return false;
    }
  }

  restoreSidebarVisibility(): void {
    if (inChildWindow()) return;
    const mainBody = document.getElementById("main-body");
    if (!mainBody) return;
    this.syncStoredFullscreenForScope();
    if (this.innerSidebarFullscreen) {
      this.restoreWidth();
      this.applyStoredFullscreenShell();
      this.syncFloatingDockState({ refreshLayout: true });
      return;
    }
    const visible = this._readStoredSidebarVisible();
    if (visible) {
      this.restoreWidth();
      this.openSidebar({ render: true });
    } else {
      this.closeSidebar({ restoreAppSidebar: true });
    }
  }

  /* ── Collapsible Panel State ────────────────────────────────────── */
  private collapsedPanels = new Set<string>();

  private togglePanel(panelId: string): void {
    if (this.collapsedPanels.has(panelId)) {
      this.collapsedPanels.delete(panelId);
    } else {
      this.collapsedPanels.add(panelId);
    }
    this.renderContent();
  }

  /* ── Content Rendering ──────────────────────────────────────────── */

  private renderContent(): void {
    if (!this.infoBody) return;
    const st = getState();

    const panels: string[] = [];
    // Each panel is its own boundary: one bad artifact/reference/count must
    // not remove the other panels from the side area.
    const addPanel = (id: string, render: () => string) =>
      panels.push(guardHtml("session-panel", id, render, ""));
    addPanel("progress", () => this.renderProgressPanel(st));
    addPanel("artifacts", () => this.renderArtifactsPanel(st));
    addPanel("references", () => this.renderReferencesPanel(st));
    addPanel("canvas", () => this.renderCanvasPanel(st));

    const html = `<div class="si-panels">${panels.join("")}</div>`;
    // State mutated but the info panel content did not change (typical during
    // streaming / status churn): keep the existing DOM so the sidebar does
    // not flash on every emit.  Real content changes rebuild as usual.
    if (this._lastInfoHtml === html) return;
    this._lastInfoHtml = html;

    // Keep the reader's position: a tool boundary swaps the panel markup
    // several times per turn, and resetting to the top reads as the sidebar
    // jumping on its own.
    const prevScrollTop = this.infoBody.scrollTop;
    this.infoBody.innerHTML = html;
    this.infoBody.scrollTop = prevScrollTop;
    this.bindPanelToggles();
    this.bindReviewLink();
    safeCreateIcons(this.infoBody);
  }

  private bindPanelToggles(): void {
    this.infoBody.querySelectorAll(".si-panel-header").forEach((header) => {
      header.addEventListener("click", () => {
        const panelId = (header as HTMLElement).dataset.panel!;
        this.togglePanel(panelId);
      });
    });
  }

  private bindReviewLink(): void {
    const link = document.getElementById("si-view-all-changes");
    if (link) {
      link.addEventListener("click", (e) => {
        e.preventDefault();
        this.showReviewTab("", undefined);
      });
    }
    this.infoBody.querySelectorAll(".si-diff-review").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        const path = (el as HTMLElement).dataset.path!;
        const st = getState();
        const artifact = st.artifacts.find((a: ArtifactItem) => a.path === path);
        this.showReviewTab(path, artifact);
      });
    });
  }

  private panelHeader(id: string, label: string, icon: string, badge?: string): string {
    const collapsed = this.collapsedPanels.has(id) ? " si-panel-collapsed" : "";
    const chevron = this.collapsedPanels.has(id) ? "chevron-right" : "chevron-down";
    const badgeHTML = badge ? `<span class="si-panel-badge">${this.esc(badge)}</span>` : "";
    return `<div class="si-panel-header${collapsed}" data-panel="${id}">
      ${lucideIcon(icon, "lucide si-panel-header-icon")}
      <span class="si-panel-title">${label}</span>
      ${badgeHTML}
      ${lucideIcon(chevron, "lucide si-panel-chevron")}
    </div>`;
  }

  /* ── Progress Panel (Todo / Task Items) ─────────────────────────── */

  private renderProgressPanel(st: ReturnType<typeof getState>): string {
    const items = st.planItems || [];
    let bodyHTML = "";

    if (items.length === 0) {
      bodyHTML = emptyState("list-checks", t("sessionInner.noProgress"));
    } else {
      bodyHTML = items.map((item) => {
        let iconClass = "si-todo-pending";
        let iconHtml = lucideIcon("circle", "lucide lucide-sm si-todo-icon");
        if (item.status === "done") { iconClass = "si-todo-done"; iconHtml = lucideIcon("check-circle-2", "lucide lucide-sm si-todo-icon"); }
        else if (item.status === "active") { iconClass = ""; iconHtml = spinnerHtml("si-todo-icon"); }
        return `<div class="si-todo-item ${iconClass}">
          ${iconHtml}
          <span class="si-todo-text">${this.esc(item.text)}</span>
        </div>`;
      }).join("");
    }

    return siPanel(this.panelHeader("progress", t("sessionInner.progress"), "list-checks"), bodyHTML, this.collapsedPanels.has("progress"));
  }

  /* ── Artifacts Panel (File Changes) ─────────────────────────────── */

  private renderArtifactsPanel(st: ReturnType<typeof getState>): string {
    const artifacts = st.artifacts;
    let bodyHTML = "";

    if (!artifacts || artifacts.length === 0) {
      bodyHTML = emptyState("file-code-2", t("sessionInner.noArtifacts"));
    } else {
      const countBadge = `${t("sessionInner.changedFiles")} ${artifacts.length}`;
      bodyHTML = `<div class="si-artifacts-header">
        <span>${countBadge}</span>
        <a class="si-artifacts-link" id="si-view-all-changes" href="#">${t("sessionInner.viewAllChanges")} ${lucideIcon("arrow-up-right", "lucide lucide-xs")}</a>
      </div>
      <div class="si-diff-list">${artifacts.map((a) => {
        const extIcon = getFileIcon(a.name);
        return `<div class="si-diff-file" data-path="${this.esc(a.path)}">
          <img src="${extIcon}" class="si-diff-icon icon" style="width:14px;height:14px">
          <span class="si-diff-name">${this.esc(a.name)}</span>
          <span class="si-diff-stats">
            <span class="si-diff-add">+${a.diff_text ? (a.diff_text.match(/^\+/gm) || []).length : (a.size > 0 ? Math.min(a.size, 9999) : 0)}</span>
            <span class="si-diff-remove">-${a.diff_text ? (a.diff_text.match(/^-/gm) || []).length : 0}</span>
          </span>
          <a class="si-diff-review" href="#" data-path="${this.esc(a.path)}">${t("sessionInner.viewAllChanges")} ${lucideIcon("file-search", "lucide lucide-xs")}</a>
        </div>`;
      }).join("")}</div>`;
    }

    return siPanel(this.panelHeader("artifacts", t("sessionInner.artifacts"), "file-code-2"), bodyHTML, this.collapsedPanels.has("artifacts"));
  }

  /* ── References Panel ───────────────────────────────────────────── */

  private renderReferencesPanel(st: ReturnType<typeof getState>): string {
    const refs = st.references || [];
    const filteredRefs = refs.filter((r: ReferenceItem) => {
      const t = r.tool.toLowerCase();
      return t.startsWith("mcp__") || t.startsWith("memory_") || t.startsWith("web_") || t.includes("profile");
    });

    if (filteredRefs.length === 0) {
      const bodyHTML = emptyState("link-2", t("sessionInner.noRefs"));
      return siPanel(this.panelHeader("references", t("sessionInner.references"), "link-2"), bodyHTML, this.collapsedPanels.has("references"));
    }

    // Show most recent references first, limit to 50
    const shown = filteredRefs.slice(-50).reverse();

    // Group references by broad category so each class can be collapsed.
    const groups: { key: string; label: string; icon: string; refs: ReferenceItem[] }[] = [
      { key: "ref-group-web", label: t("sessionInner.referencesWeb") || "Web", icon: "globe", refs: [] },
      { key: "ref-group-memory", label: t("sessionInner.referencesMemory") || "Memory", icon: "brain", refs: [] },
      { key: "ref-group-mcp", label: t("sessionInner.referencesMcp") || "MCP", icon: CONNECTOR_ICON, refs: [] },
    ];
    for (const r of shown) {
      const t = r.tool.toLowerCase();
      if (t.startsWith("mcp__")) {
        groups[2].refs.push(r);
      } else if (t.includes("memory") || t.includes("profile")) {
        groups[1].refs.push(r);
      } else {
        groups[0].refs.push(r);
      }
    }

    const bodyHTML = groups
      .filter((g) => g.refs.length > 0)
      .map((g) => {
        const listHTML = g.refs.map((r: ReferenceItem) => {
          const icon = r.icon || "";
          const toolLabel = r.tool.startsWith("mcp__") ? r.tool.split("__").slice(0, 2).join(":") : r.tool;
          return `<div class="si-ref-item">
            ${icon ? `${lucideIcon(icon, "lucide si-ref-icon")}` : ""}
            <div class="si-ref-content">
              <span class="si-ref-tool">${this.esc(toolLabel)}</span>
              <span class="si-ref-summary">${this.esc(r.summary)}</span>
            </div>
          </div>`;
        }).join("");
        return `<div class="si-ref-group">
          ${this.panelHeader(g.key, g.label, g.icon, String(g.refs.length))}
          <div class="si-panel-body${this.collapsedPanels.has(g.key) ? " hidden" : ""}"><div class="si-panel-inner si-ref-list">${listHTML}</div></div>
        </div>`;
      }).join("");

    return siPanel(this.panelHeader("references", t("sessionInner.references"), "link-2", String(filteredRefs.length)), bodyHTML, this.collapsedPanels.has("references"));
  }

  /* ── Canvas Panel (Context / Tokens / Info) ─────────────────────── */

  private renderCanvasPanel(st: ReturnType<typeof getState>): string {
    const models = st.modelConfigs;
    const active = models[st.activeModelIndex];
    // Prefer the server-reported window: it tracks the ACTIVE model and
    // follows every switch (manual pick or pool fallback) in real time,
    // while modelConfigs[i] is a static snapshot that goes stale the
    // moment the active model changes (128K ↔ 1M bug).
    const contextLimit = st.contextWindow || (active ? (active.context_window || active.max_tokens || 0) : 0);
    const telemetry = st.telemetry;
    const tu = st.tokenUsage;

    // Context usage: use server-sent context_tokens (actual message count),
    // NOT output/usage tokens (which are minuscule vs context window).
    // Falls back to last compact event's new_tokens if not yet available.
    const lastCompact = (st.compactEvents || []).length > 0 ? st.compactEvents[st.compactEvents.length - 1] : null;
    const totalUsed = st.contextTokens || lastCompact?.new_tokens || 0;
    const usagePct = contextLimit > 0 ? ((totalUsed / contextLimit) * 100).toFixed(1) : null;
    const usageWarn = usagePct !== null && parseFloat(usagePct) > 80;
    const usageDanger = usagePct !== null && parseFloat(usagePct) > 95;

    let progressFillClass = "";
    if (usageDanger) progressFillClass = " danger";
    else if (usageWarn) progressFillClass = " warn";

    const rows: string[] = [];

    // Progress bar
    if (usagePct !== null) {
      rows.push(`<div class="si-canvas-progress-wrap">
        <div class="si-canvas-progress-track">
          <div class="si-canvas-progress-fill${progressFillClass}" style="width:${Math.min(parseFloat(usagePct), 100)}%"></div>
        </div>
      </div>`);
    }

    if (contextLimit > 0) {
      rows.push(`<div class="si-canvas-row">
        <span class="si-canvas-label">${t("sessionInner.contextWindow")}</span>
        <span class="si-canvas-value">${this.fmtNum(contextLimit)}</span>
      </div>`);
    }

    rows.push(`<div class="si-canvas-row">
      <span class="si-canvas-label">${t("sessionInner.contextUsed")}</span>
      <span class="si-canvas-value${usageWarn ? " si-canvas-warn" : ""}">${this.fmtNum(totalUsed)}${usagePct !== null ? ` <span class="si-canvas-pct">(${usagePct}%)</span>` : ""}</span>
    </div>`);

    if (tu) {
      rows.push(`<div class="si-canvas-row">
        <span class="si-canvas-label">${t("sessionInner.inputTokens")}</span>
        <span class="si-canvas-value">${this.fmtNum(tu.input_tokens)}</span>
      </div>`);
      rows.push(`<div class="si-canvas-row">
        <span class="si-canvas-label">${t("sessionInner.outputTokens")}</span>
        <span class="si-canvas-value">${this.fmtNum(tu.output_tokens)}</span>
      </div>`);
    }

    // Derive Compactions / Tool Calls from authoritative local state so the
    // canvas panel always shows real numbers, even if backend telemetry is
    // disabled or not yet streamed.
    const compactCount = st.compactEvents.length
      + (telemetry?.compactions ? Math.max(0, telemetry.compactions - st.compactEvents.length) : 0);
    const toolCallCount = st.messages.reduce(
      (sum, m) => sum + m.toolCalls.length, 0,
    );
    const hasCompactOrTools = compactCount > 0 || toolCallCount > 0 || telemetry;
    if (hasCompactOrTools) {
      rows.push(`<div class="si-canvas-divider"></div>`);
      rows.push(`<div class="si-canvas-row">
        <span class="si-canvas-label">${t("sessionInner.compactions")}</span>
        <span class="si-canvas-value">${compactCount}</span>
      </div>`);
      rows.push(`<div class="si-canvas-row">
        <span class="si-canvas-label">${t("sessionInner.toolCalls")}</span>
        <span class="si-canvas-value">${toolCallCount}</span>
      </div>`);
    }

    const turns = st.messages.filter((m) => m.role === "user").length;
    rows.push(`<div class="si-canvas-divider"></div>`);
    rows.push(`<div class="si-canvas-row">
      <span class="si-canvas-label">${t("sessionInner.turns")}</span>
      <span class="si-canvas-value">${turns}</span>
    </div>`);

    const bodyHTML = rows.length > 0
      ? `<div class="si-canvas-grid">${rows.join("")}</div>`
      : emptyState("sliders", t("sessionInner.noData"));

    return siPanel(this.panelHeader("canvas", t("sessionInner.canvas"), "sliders"), bodyHTML, this.collapsedPanels.has("canvas"));
  }

  private fmtNum(n: number): string {
    if (n >= 1000000) return (n / 1000000).toFixed(1) + "M";
    if (n >= 1000) return (n / 1000).toFixed(1) + "k";
    return String(n);
  }

  private esc(s: string): string {
    return escapeText(s);
  }
}

