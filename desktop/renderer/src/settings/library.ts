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
 * Knowledge library settings panel: a full-bleed file browser over the
 * library tree.  The top bar owns the recent / my files / favorites tabs
 * (plus the recycle bin while open) on the left and the search / filter /
 * sort / view / upload / new / more controls on the right.  Opening a leaf
 * (or a folder in My files) swaps the tab bar for the pinned crumb band, the
 * same pattern the plugin page uses; the body renders either a list/grid
 * table or the selected leaf's viewer.
 * Favorites, recycle-bin state and timestamps are persisted by the backend
 * manifest and flow through the `library_*` WebSocket protocol.
 */

import { getState, setLibraryContent, openRoutedLink, showToast } from "../core/state.js";
import { send } from "../core/ws.js";
import { Dialog } from "../ui/dialog.js";
import { t } from "../features/i18n.js";
import { formatBytes, formatConfiguredDate } from "../core/format.js";
import { escapeHtml } from "../core/text.js";
import { renderMarkdown } from "../chat/chat.js";
import { handleMarkdownContentClick } from "../chat/chat_markdown.js";
import {
  emptyCenter,
  emptyTitle,
  lucideIcon,
  spinnerHtml,
} from "../ui/primitives.js";
import { renderCrumbs, type CrumbLevel } from "../ui/crumbs.js";
import type { LibraryNode } from "../core/types.js";

type LibraryTab = "recent" | "mine" | "favorites" | "trash";
type LibraryView = "list" | "grid";
type LibrarySort = "default" | "newest" | "oldest" | "nameAsc" | "nameDesc";

const LEAF_TYPES = new Set(["doc", "sheet", "clip", "md", "attachment"]);
const BRANCH_TYPES = new Set(["space", "folder"]);
const NEW_ITEMS = [
  { kind: "space", icon: "library-big", label: "libSpace" },
  { kind: "folder", icon: "folder", label: "libFolder" },
  { kind: "doc", icon: "file-text", label: "libDoc" },
  { kind: "sheet", icon: "table", label: "libSheet" },
  { kind: "md", icon: "file-code", label: "libMd" },
  { kind: "clip", icon: "globe", label: "libClip" },
  { kind: "attachment", icon: "paperclip", label: "libAttachment" },
] as const;

const state = {
  tab: "recent" as LibraryTab,
  view: "list" as LibraryView,
  filter: "all",
  sort: "default" as LibrarySort,
  query: "",
  folderId: "",
  selectedId: "",
  requestedId: "",
  mdMode: "preview" as "preview" | "edit",
  saveTimer: null as ReturnType<typeof setTimeout> | null,
  saving: "",
};

function isTrashed(n: LibraryNode): boolean {
  return (n.deleted_at || 0) > 0;
}

function activeNodes(nodes: LibraryNode[]): LibraryNode[] {
  return nodes.filter((n) => !isTrashed(n));
}

function nodeName(n: LibraryNode): string {
  return n.name || (n.type === "space" ? t("settings.libDefaultSpace") : t("settings.libUntitled"));
}

function nodeIcon(type: string): string {
  switch (type) {
    case "space": return "library-big";
    case "folder": return "folder";
    case "doc": return "file-text";
    case "sheet": return "table";
    case "clip": return "globe";
    case "md": return "file-code";
    case "attachment": return "paperclip";
    default: return "file";
  }
}

function formatDate(ts: number | undefined): string {
  if (!ts || !Number.isFinite(ts)) return t("settings.libraryModifiedUnknown");
  return formatConfiguredDate(ts * 1000);
}

function resolvePath(nodes: LibraryNode[], id: string): LibraryNode[] {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const path: LibraryNode[] = [];
  const seen = new Set<string>();
  let cur = byId.get(id);
  while (cur && !seen.has(cur.id)) {
    seen.add(cur.id);
    path.unshift(cur);
    cur = cur.parent_id ? byId.get(cur.parent_id) : undefined;
  }
  return path;
}

function targetParentId(): string {
  return state.tab === "mine" ? state.folderId : "";
}

function resetToTab(tab: LibraryTab): void {
  state.tab = tab;
  state.selectedId = "";
  state.requestedId = "";
  state.query = "";
  if (tab !== "mine") state.folderId = "";
}

function sortLabel(): string {
  switch (state.sort) {
    case "newest": return t("settings.librarySortNewest");
    case "oldest": return t("settings.librarySortOldest");
    case "nameAsc": return t("settings.librarySortNameAsc");
    case "nameDesc": return t("settings.librarySortNameDesc");
    default: return t("settings.librarySortDefault");
  }
}

function matchesFilter(n: LibraryNode): boolean {
  if (state.filter === "all") return true;
  if (state.filter === "folder") return BRANCH_TYPES.has(n.type);
  return n.type === state.filter;
}

function sortNodes(list: LibraryNode[], branchesFirst = false): LibraryNode[] {
  return [...list].sort((a, b) => {
    if (branchesFirst) {
      const ab = BRANCH_TYPES.has(a.type) ? 0 : 1;
      const bb = BRANCH_TYPES.has(b.type) ? 0 : 1;
      if (ab !== bb) return ab - bb;
    }
    if (state.sort === "newest") return (b.created_at || 0) - (a.created_at || 0);
    if (state.sort === "oldest") return (a.created_at || 0) - (b.created_at || 0);
    if (state.sort === "nameAsc") return nodeName(a).localeCompare(nodeName(b));
    if (state.sort === "nameDesc") return nodeName(b).localeCompare(nodeName(a));
    if (state.tab === "trash") return (b.deleted_at || 0) - (a.deleted_at || 0);
    // My files: backend sibling order (`order`, then `created_at`).
    // Recent: newest first, since `order` is only local to each parent.
    if (branchesFirst) {
      if ((a.order ?? 0) !== (b.order ?? 0)) return (a.order ?? 0) - (b.order ?? 0);
      return (a.created_at || 0) - (b.created_at || 0);
    }
    return (b.created_at || 0) - (a.created_at || 0);
  });
}

function visibleNodes(nodes: LibraryNode[]): LibraryNode[] {
  const q = state.query.trim().toLowerCase();
  const active = activeNodes(nodes);
  let list: LibraryNode[] = [];
  if (state.tab === "trash") {
    const deletedIds = new Set(nodes.filter(isTrashed).map((n) => n.id));
    list = nodes.filter((n) => isTrashed(n) && !(n.parent_id && deletedIds.has(n.parent_id)));
  } else if (state.tab === "favorites") {
    list = active.filter((n) => LEAF_TYPES.has(n.type) && !!n.favorite && (n.status || "ready") === "ready");
  } else if (state.tab === "mine") {
    list = active.filter((n) => (n.parent_id || "") === state.folderId);
  } else {
    list = active.filter((n) => LEAF_TYPES.has(n.type) && (n.status || "ready") === "ready");
  }
  list = list.filter((n) => matchesFilter(n));
  if (q) list = list.filter((n) => nodeName(n).toLowerCase().includes(q));
  return sortNodes(list, state.tab === "mine");
}

function totalBytes(nodes: LibraryNode[]): number {
  return activeNodes(nodes).reduce((sum, n) => sum + (typeof n.size === "number" && n.size > 0 ? n.size : 0), 0);
}

function searchBoxHtml(): string {
  const value = escapeHtml(state.query);
  return `
    <div class="market-search library-search">
      ${lucideIcon("search")}
      <input type="text" id="lib-search" class="market-search-input" value="${value}"
        placeholder="${escapeHtml(t("settings.librarySearch"))}" autocomplete="off" spellcheck="false">
    </div>`;
}

function iconHtml(type: string, cls = "library-type-icon"): string {
  return lucideIcon(nodeIcon(type), `lucide ${cls} library-type-${type}`);
}

function rowMenuHtml(n: LibraryNode, trashed = false): string {
  if (trashed) {
    return `
      <div class="settings-dropdown-wrap library-row-menu">
        <button type="button" class="btn-icon library-row-menu-btn" data-lib-action="row-menu" data-id="${escapeHtml(n.id)}" title="${escapeHtml(t("settings.libraryMore"))}">
          <i data-lucide="ellipsis" class="lucide"></i>
        </button>
        <div class="settings-dropdown library-row-dropdown">
          <button type="button" class="settings-dropdown-item" data-lib-action="restore" data-id="${escapeHtml(n.id)}">
            <span class="settings-dropdown-item-glyph">${lucideIcon("rotate-ccw")}</span>
            <span class="settings-dropdown-item-label">${escapeHtml(t("settings.libraryRestore"))}</span>
          </button>
          <div class="settings-dropdown-divider"></div>
          <button type="button" class="settings-dropdown-item library-danger-item" data-lib-action="purge" data-id="${escapeHtml(n.id)}">
            <span class="settings-dropdown-item-glyph">${lucideIcon("trash-2")}</span>
            <span class="settings-dropdown-item-label">${escapeHtml(t("settings.libraryPurge"))}</span>
          </button>
        </div>
      </div>`;
  }
  return `
    <div class="settings-dropdown-wrap library-row-menu">
      <button type="button" class="btn-icon library-row-menu-btn" data-lib-action="row-menu" data-id="${escapeHtml(n.id)}" title="${escapeHtml(t("settings.libraryMore"))}">
        <i data-lucide="ellipsis" class="lucide"></i>
      </button>
      <div class="settings-dropdown library-row-dropdown">
        <button type="button" class="settings-dropdown-item" data-lib-action="open" data-id="${escapeHtml(n.id)}">
          <span class="settings-dropdown-item-glyph">${lucideIcon("external-link")}</span>
          <span class="settings-dropdown-item-label">${escapeHtml(t("settings.libraryOpen"))}</span>
        </button>
        <button type="button" class="settings-dropdown-item" data-lib-action="favorite" data-id="${escapeHtml(n.id)}">
          <span class="settings-dropdown-item-glyph">${lucideIcon(n.favorite ? "star-off" : "star")}</span>
          <span class="settings-dropdown-item-label">${escapeHtml(t(n.favorite ? "settings.libraryUnfavorite" : "settings.libraryFavorite"))}</span>
        </button>
        <button type="button" class="settings-dropdown-item" data-lib-action="rename" data-id="${escapeHtml(n.id)}">
          <span class="settings-dropdown-item-glyph">${lucideIcon("pencil")}</span>
          <span class="settings-dropdown-item-label">${escapeHtml(t("settings.libRename"))}</span>
        </button>
        <div class="settings-dropdown-divider"></div>
        <button type="button" class="settings-dropdown-item library-danger-item" data-lib-action="delete" data-id="${escapeHtml(n.id)}">
          <span class="settings-dropdown-item-glyph">${lucideIcon("trash-2")}</span>
          <span class="settings-dropdown-item-label">${escapeHtml(t("settings.deleteDoc"))}</span>
        </button>
      </div>
    </div>`;
}

function listHtml(list: LibraryNode[]): string {
  if (!list.length) {
    const message = state.tab === "trash"
      ? t("settings.libraryEmptyTrash")
      : state.tab === "favorites"
        ? t("settings.libraryEmptyFavorites")
        : state.query.trim()
          ? t("settings.libraryEmptySearch")
          : state.tab === "mine"
            ? t("settings.libraryEmptyFolder")
            : t("settings.noDocuments");
    return emptyCenter(lucideIcon("library-big") + emptyTitle(message));
  }
  const trashedView = state.tab === "trash";
  const rows = list.map((n) => {
    const loading = n.status === "loading";
    const trashed = isTrashed(n);
    return `
      <div class="model-table-row library-row" data-lib-action="${trashed ? "noop" : "node"}" data-id="${escapeHtml(n.id)}" data-type="${escapeHtml(n.type)}">
        <div class="model-table-cell library-cell-title">
          <span class="library-row-icon">${iconHtml(n.type)}</span>
          <span class="library-row-name" title="${escapeHtml(nodeName(n))}">${escapeHtml(nodeName(n))}</span>
          ${n.favorite && !trashed ? lucideIcon("star", "lucide library-row-star") : ""}
          ${loading ? `<span class="library-row-status">${escapeHtml(t("settings.libraryLoading"))}</span>` : ""}
        </div>
        <div class="model-table-cell library-cell-date">${escapeHtml(formatDate(n.created_at))}</div>
        <div class="model-table-cell library-cell-date">${escapeHtml(formatDate(n.updated_at || n.created_at))}</div>
        <div class="model-table-cell library-cell-actions">${rowMenuHtml(n, trashedView || trashed)}</div>
      </div>`;
  }).join("");
  return `
    <div class="settings-card library-table-card">
      <div class="model-table library-table">
        <div class="model-table-header library-table-header">
          <div class="library-cell-title">${escapeHtml(t("settings.libraryColTitle"))}</div>
          <div class="library-cell-date">${escapeHtml(t("settings.libraryColCreated"))}</div>
          <div class="library-cell-date">${escapeHtml(t("settings.libraryColModified"))}</div>
          <div class="library-cell-actions"></div>
        </div>
        ${rows}
      </div>
    </div>`;
}

function gridHtml(list: LibraryNode[]): string {
  if (!list.length) return listHtml(list);
  const cards = list.map((n) => {
    const branch = BRANCH_TYPES.has(n.type);
    const trashed = isTrashed(n);
    const meta = n.status === "loading"
      ? t("settings.libraryLoading")
      : branch
        ? t("settings.libFolder")
        : formatDate(n.updated_at || n.created_at);
    return `
      <div class="library-grid-card" data-lib-action="${trashed ? "noop" : "node"}" data-id="${escapeHtml(n.id)}" data-type="${escapeHtml(n.type)}">
        <div class="library-grid-top">
          <div class="library-grid-icon">${iconHtml(n.type, "library-grid-glyph")}</div>
          ${rowMenuHtml(n, trashed)}
        </div>
        <div class="library-grid-name" title="${escapeHtml(nodeName(n))}">
          ${escapeHtml(nodeName(n))}
          ${n.favorite && !trashed ? lucideIcon("star", "lucide library-row-star") : ""}
        </div>
        <div class="library-grid-meta">${escapeHtml(meta)}</div>
      </div>`;
  }).join("");
  return `<div class="library-grid">${cards}</div>`;
}

function parseSheet(content: string): string[][] {
  try {
    const parsed = JSON.parse(content || "");
    if (parsed && Array.isArray(parsed.rows)) {
      return parsed.rows.map((row: unknown) =>
        Array.isArray(row) ? row.map((cell) => String(cell ?? "")) : [""]
      );
    }
  } catch {
    /* malformed body: fall back to the backend's default 3x3 grid */
  }
  return [["", "", ""], ["", "", ""], ["", "", ""]];
}

function serializeSheet(grid: Element): string {
  const rows = Array.from(grid.querySelectorAll("tr")).map((tr) =>
    Array.from(tr.querySelectorAll("td")).map((td) => td.textContent || "")
  );
  return JSON.stringify({ rows });
}

function detailHtml(node: LibraryNode): string {
  const st = getState();
  const loaded = st.libraryContent && st.libraryContent.id === node.id;
  const content = loaded ? st.libraryContent!.content : "";
  const pending = node.status === "loading";
  const loading = pending || !loaded;
  const title = nodeName(node);
  const saveState = state.saving === node.id
    ? t("settings.libSaving")
    : t("settings.libSaved");
  const actions: string[] = [];
  if (node.type === "md") {
    actions.push(`
      <button type="button" class="library-detail-toggle" data-lib-action="md-toggle">
        ${lucideIcon(state.mdMode === "preview" ? "pencil" : "eye", "lucide")}
        <span>${escapeHtml(t(state.mdMode === "preview" ? "settings.libEdit" : "settings.libPreview"))}</span>
      </button>`);
  }
  if (node.type === "sheet") {
    actions.push(`
      <button type="button" class="library-detail-toggle" data-lib-action="sheet-add-row">${escapeHtml(t("settings.libAddRow"))}</button>
      <button type="button" class="library-detail-toggle" data-lib-action="sheet-add-col">${escapeHtml(t("settings.libAddCol"))}</button>`);
  }
  const header = `
    <div class="library-detail-head">
      <span class="library-detail-icon">${iconHtml(node.type)}</span>
      <span class="library-detail-title" title="${escapeHtml(title)}">${escapeHtml(title)}</span>
      <span class="library-save-state" id="lib-save-state">${escapeHtml(saveState)}</span>
      ${actions.length ? `<div class="library-detail-actions">${actions.join("")}</div>` : ""}
    </div>`;
  let body = "";
  if (loading) {
    body = emptyCenter(spinnerHtml() + emptyTitle(t("settings.libraryLoading")));
  } else if (node.type === "md") {
    body = state.mdMode === "edit"
      ? `<textarea id="lib-md-editor" class="library-md-editor" spellcheck="false">${escapeHtml(content)}</textarea>`
      : `<div class="md-reader-content library-md-preview" data-lib-markdown>${renderMarkdown(content || "")}</div>`;
  } else if (node.type === "doc") {
    const tools = [
      ["bold", "bold", "fmtBold"], ["italic", "italic", "fmtItalic"],
      ["underline", "underline", "fmtUnderline"], ["formatBlock", "h1", "fmtH1"],
      ["formatBlock", "h2", "fmtH2"], ["insertUnorderedList", "ul", "fmtUl"],
      ["insertOrderedList", "ol", "fmtOl"], ["formatBlock", "quote", "fmtQuote"],
      ["formatBlock", "pre", "fmtCode"], ["removeFormat", "", "fmtClear"],
    ];
    body = `
      <div class="library-doc-toolbar">
        ${tools.map(([cmd, arg, key]) => `
          <button type="button" class="btn-icon library-fmt-btn" data-lib-action="exec" data-cmd="${cmd}" data-arg="${arg}" title="${escapeHtml(t("settings." + key))}">
            ${lucideIcon(key === "fmtH1" ? "heading-1" : key === "fmtH2" ? "heading-2" : key === "fmtUl" ? "list" : key === "fmtOl" ? "list-ordered" : key === "fmtQuote" ? "quote" : key === "fmtCode" ? "code" : key === "fmtClear" ? "remove-formatting" : key === "fmtBold" ? "bold" : key === "fmtItalic" ? "italic" : key === "fmtUnderline" ? "underline" : "type", "lucide")}
          </button>`).join("")}
      </div>
      <div class="lib-doc-body library-doc-body" id="lib-doc-body" contenteditable="true" spellcheck="false">${content}</div>`;
  } else if (node.type === "sheet") {
    const rows = parseSheet(content);
    const cols = Math.max(1, ...rows.map((r) => r.length));
    body = `
      <div class="library-sheet-wrap">
        <table class="lib-sheet-grid library-sheet-grid" id="lib-sheet-grid">
          <tbody>
            ${rows.map((row) => `<tr>${Array.from({ length: cols }, (_, i) => `<td contenteditable="plaintext-only">${escapeHtml(row[i] || "")}</td>`).join("")}</tr>`).join("")}
          </tbody>
        </table>
      </div>`;
  } else if (node.type === "clip") {
    const link = node.original_url
      ? `<div class="library-source-row">${lucideIcon("link", "lucide")}<a class="library-source-link" href="${escapeHtml(node.original_url)}" data-lib-action="open-url" data-url="${escapeHtml(node.original_url)}">${escapeHtml(node.original_url)}</a></div>`
      : "";
    body = `${link}<div class="md-reader-content library-md-preview" data-lib-markdown>${renderMarkdown(content || "")}</div>`;
  } else if (node.type === "attachment") {
    const meta = [node.original_path, typeof node.size === "number" ? formatBytes(node.size) : "", node.file_type || ""]
      .filter(Boolean).join(" · ");
    body = `
      ${meta ? `<div class="library-attachment-meta">${escapeHtml(meta)}</div>` : ""}
      <pre class="lib-att-preview library-att-preview">${escapeHtml(content || t("settings.libBinaryFile"))}</pre>`;
  } else {
    body = `<div class="md-reader-content library-md-preview">${renderMarkdown(content || "")}</div>`;
  }
  return `<div class="library-detail" data-id="${escapeHtml(node.id)}" data-type="${escapeHtml(node.type)}">${header}${body}</div>`;
}

function bodyHtml(): string {
  const st = getState();
  const nodes: LibraryNode[] = st.libraryTree || [];
  if (state.selectedId) {
    const node = nodes.find((n) => n.id === state.selectedId);
    if (node && LEAF_TYPES.has(node.type) && !isTrashed(node)) return detailHtml(node);
    state.selectedId = "";
  }
  const list = visibleNodes(nodes);
  return state.view === "grid" ? gridHtml(list) : listHtml(list);
}

function bindCrumbsIfAny(panel: HTMLElement): void {
  const el = panel.querySelector("#lib-crumbs");
  if (!el) return;
  const host = (panel as any)._libHost;
  const nodes: LibraryNode[] = getState().libraryTree || [];
  const selected = state.selectedId ? nodes.find((n) => n.id === state.selectedId) : undefined;
  const rerender = () => renderLibraryImpl.call(host);
  const levels: CrumbLevel[] = [];

  if (selected && LEAF_TYPES.has(selected.type) && !isTrashed(selected)) {
    if (state.tab === "mine") {
      levels.push({
        label: t("settings.libraryAllFiles"),
        icon: "library-big",
        onActivate: () => { state.selectedId = ""; state.folderId = ""; rerender(); },
      });
      for (const n of resolvePath(nodes, selected.parent_id)) {
        levels.push({
          label: nodeName(n),
          icon: n.type === "folder" ? "folder" : "library-big",
          onActivate: () => { state.tab = "mine"; state.selectedId = ""; state.folderId = n.id; rerender(); },
        });
      }
    } else {
      const rootLabel = state.tab === "favorites"
        ? t("settings.libraryTabsFavorites")
        : t("settings.libraryTabsRecent");
      const rootIcon = state.tab === "favorites" ? "star" : "library-big";
      levels.push({
        label: rootLabel,
        icon: rootIcon,
        onActivate: () => { state.selectedId = ""; rerender(); },
      });
    }
    levels.push({ label: nodeName(selected), icon: nodeIcon(selected.type) });
  } else if (state.tab === "mine") {
    const path = resolvePath(nodes, state.folderId);
    if (path.length) {
      levels.push({
        label: t("settings.libraryAllFiles"),
        icon: "library-big",
        onActivate: () => { state.folderId = ""; rerender(); },
      });
    } else {
      levels.push({ label: t("settings.libraryAllFiles"), icon: "library-big" });
    }
    path.forEach((n, idx) => {
      const tail = idx === path.length - 1;
      levels.push(tail
        ? { label: nodeName(n), icon: n.type === "folder" ? "folder" : "library-big" }
        : {
            label: nodeName(n),
            icon: n.type === "folder" ? "folder" : "library-big",
            onActivate: () => { state.folderId = n.id; rerender(); },
          });
    });
  }
  renderCrumbs(el as HTMLElement, levels);
}

function refreshIcons(root: HTMLElement): void {
  const lucide = (window as any).lucide;
  if (lucide?.createIcons) lucide.createIcons({ root });
}

function scheduleSave(id: string, content: string): void {
  if (state.saveTimer) clearTimeout(state.saveTimer);
  state.saving = id;
  const indicator = document.getElementById("lib-save-state");
  if (indicator) indicator.textContent = t("settings.libSaving");
  state.saveTimer = setTimeout(() => {
    state.saveTimer = null;
    state.saving = "";
    send({ type: "library_save_content", id, content } as any);
    setLibraryContent({ id, content });
    const el = document.getElementById("lib-save-state");
    if (el) el.textContent = t("settings.libSaved");
  }, 900);
}

function readEditorContent(node: LibraryNode): string | null {
  if (node.type === "md") {
    const ta = document.getElementById("lib-md-editor") as HTMLTextAreaElement | null;
    return ta ? ta.value : null;
  }
  if (node.type === "doc") {
    const ed = document.getElementById("lib-doc-body");
    return ed ? ed.innerHTML : null;
  }
  if (node.type === "sheet") {
    const grid = document.getElementById("lib-sheet-grid");
    return grid ? serializeSheet(grid) : null;
  }
  return null;
}

function pickFile(accept: string): Promise<File | null> {
  return new Promise((resolve) => {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = accept;
    input.style.display = "none";
    document.body.appendChild(input);
    input.addEventListener("change", () => {
      const file = input.files?.[0] || null;
      input.remove();
      resolve(file);
    });
    input.addEventListener("cancel", () => { input.remove(); resolve(null); });
    input.click();
  });
}

function filePathOf(file: File): string {
  return (window as any).webUtils?.getPathForFile?.(file) || (file as any).path || "";
}

async function promptName(defaultName: string): Promise<string | null> {
  const value = await Dialog.prompt(t("settings.docName"), "", {
    defaultValue: defaultName,
    placeholder: t("settings.docNamePlaceholder"),
    scope: "panel",
  });
  if (value == null) return null;
  return value.trim() || defaultName;
}

async function uploadFiles(): Promise<void> {
  const file = await pickFile(".md,.markdown,.txt,.pdf,.docx,.doc,.xls,.xlsx,.csv,.png,.jpg,.jpeg,.gif,.webp,.json");
  if (!file) return;
  const path = filePathOf(file);
  if (!path) {
    showToast(t("settings.documentError"), "", "error");
    return;
  }
  const name = await promptName(file.name);
  if (!name) return;
  send({ type: "library_add_file", parent_id: targetParentId(), name, file_path: path } as any);
}

async function handleNew(kind: string): Promise<void> {
  if (kind === "md" || kind === "attachment") {
    const file = await pickFile(kind === "md" ? ".md,.markdown" : "*/*");
    if (!file) return;
    const path = filePathOf(file);
    if (!path) return;
    const name = await promptName(file.name);
    if (!name) return;
    send({ type: "library_add_file", parent_id: targetParentId(), name, file_path: path } as any);
    return;
  }
  if (kind === "clip") {
    const values = await Dialog.promptFields(t("settings.addDocFromUrl"), [
      { label: t("settings.docName"), placeholder: t("settings.docNamePlaceholder"), required: true },
      { label: "URL", placeholder: t("settings.docUrlPlaceholder"), required: true },
    ], { scope: "panel" });
    if (!values) return;
    const name = values[0].trim();
    const url = values[1].trim();
    if (!name || !url) return;
    send({ type: "library_add_clip", parent_id: targetParentId(), name, url } as any);
    return;
  }
  const defaultName = kind === "space" ? t("settings.libSpace")
    : kind === "folder" ? t("settings.libFolder")
    : kind === "doc" ? t("settings.libDoc") : t("settings.libSheet");
  const name = await promptName(defaultName);
  if (!name) return;
  send({
    type: "library_create_node",
    parent_id: kind === "space" ? "" : targetParentId(),
    node_type: kind,
    name,
  } as any);
}

function openLeaf(panel: HTMLElement, id: string): void {
  const nodes: LibraryNode[] = getState().libraryTree || [];
  const node = nodes.find((n) => n.id === id);
  if (!node || isTrashed(node)) return;
  if (state.saveTimer) {
    clearTimeout(state.saveTimer);
    state.saveTimer = null;
  }
  if (BRANCH_TYPES.has(node.type)) {
    state.tab = "mine";
    state.folderId = node.id;
    state.selectedId = "";
    state.requestedId = "";
    state.query = "";
    renderLibraryImpl.call((panel as any)._libHost);
    return;
  }
  state.selectedId = id;
  state.requestedId = "";
  renderLibraryImpl.call((panel as any)._libHost);
}

async function renameNode(id: string): Promise<void> {
  const nodes: LibraryNode[] = getState().libraryTree || [];
  const node = nodes.find((n) => n.id === id);
  if (!node) return;
  const name = await promptName(nodeName(node));
  if (!name) return;
  send({ type: "library_rename_node", id, name } as any);
}

async function deleteNode(id: string): Promise<void> {
  const nodes: LibraryNode[] = getState().libraryTree || [];
  const node = nodes.find((n) => n.id === id);
  if (!node) return;
  const ok = await Dialog.confirm(
    t("settings.deleteDoc"),
    t("settings.libConfirmDelete", { name: nodeName(node) }),
    { scope: "panel" },
  );
  if (!ok) return;
  if (state.selectedId === id) {
    state.selectedId = "";
    state.requestedId = "";
  }
  send({ type: "library_delete_node", id } as any);
}

async function purgeNode(id: string): Promise<void> {
  const nodes: LibraryNode[] = getState().libraryTree || [];
  const node = nodes.find((n) => n.id === id);
  if (!node) return;
  const ok = await Dialog.confirm(
    t("settings.libraryPurge"),
    t("settings.libraryConfirmPurge", { name: nodeName(node) }),
    { scope: "panel" },
  );
  if (!ok) return;
  send({ type: "library_purge_node", id } as any);
}

async function emptyTrash(): Promise<void> {
  const ok = await Dialog.confirm(
    t("settings.libraryEmptyTrashAction"),
    t("settings.libraryConfirmEmptyTrash"),
    { scope: "panel" },
  );
  if (!ok) return;
  send({ type: "library_empty_trash" } as any);
}

function bindPanel(panel: HTMLElement, host: any): void {
  (panel as any)._libHost = host;
  panel.onclick = (ev) => {
    const target = ev.target as HTMLElement;
    const actionEl = target.closest<HTMLElement>("[data-lib-action]");
    const action = actionEl?.getAttribute("data-lib-action");
    const id = actionEl?.getAttribute("data-id") || "";
    const nodes: LibraryNode[] = getState().libraryTree || [];

    if (action === "tab") {
      resetToTab(actionEl!.getAttribute("data-tab") as LibraryTab);
      renderLibraryImpl.call(host);
      return;
    }
    if (action === "trash") {
      resetToTab("trash");
      renderLibraryImpl.call(host);
      return;
    }
    if (action === "upload") {
      void uploadFiles();
      return;
    }
    if (action === "new") {
      document.querySelectorAll(".settings-dropdown.open").forEach((d) => d.classList.remove("open"));
      void handleNew(actionEl!.getAttribute("data-kind") || "");
      return;
    }
    if (action === "filter") {
      state.filter = actionEl!.getAttribute("data-filter") || "all";
      document.querySelectorAll(".settings-dropdown.open").forEach((d) => d.classList.remove("open"));
      renderLibraryImpl.call(host);
      return;
    }
    if (action === "sort") {
      state.sort = (actionEl!.getAttribute("data-sort") || "default") as LibrarySort;
      document.querySelectorAll(".settings-dropdown.open").forEach((d) => d.classList.remove("open"));
      renderLibraryImpl.call(host);
      return;
    }
    if (action === "view") {
      state.view = (actionEl!.getAttribute("data-view") || "list") as LibraryView;
      renderLibraryImpl.call(host);
      return;
    }
    if (action === "md-toggle") {
      const node = nodes.find((n) => n.id === state.selectedId);
      if (node) {
        const content = readEditorContent(node);
        const st = getState();
        if (content != null && st.libraryContent?.id === node.id) setLibraryContent({ id: node.id, content });
        state.mdMode = state.mdMode === "preview" ? "edit" : "preview";
        renderLibraryImpl.call(host);
      }
      return;
    }
    if (action === "sheet-add-row" || action === "sheet-add-col") {
      const grid = document.getElementById("lib-sheet-grid");
      if (grid) {
        if (action === "sheet-add-row") {
          const first = grid.querySelector("tr");
          const cols = first ? first.querySelectorAll("td").length : 3;
          const tr = document.createElement("tr");
          for (let i = 0; i < cols; i++) {
            const td = document.createElement("td");
            td.setAttribute("contenteditable", "plaintext-only");
            tr.appendChild(td);
          }
          grid.querySelector("tbody")?.appendChild(tr);
        } else {
          grid.querySelectorAll("tr").forEach((tr) => {
            const td = document.createElement("td");
            td.setAttribute("contenteditable", "plaintext-only");
            tr.appendChild(td);
          });
        }
        const node = nodes.find((n) => n.id === state.selectedId);
        if (node) {
          const content = readEditorContent(node);
          if (content != null) scheduleSave(node.id, content);
        }
      }
      return;
    }
    if (action === "exec") {
      ev.preventDefault();
      const cmd = actionEl!.getAttribute("data-cmd") || "";
      const arg = actionEl!.getAttribute("data-arg") || "";
      document.execCommand(cmd, false, arg);
      const node = nodes.find((n) => n.id === state.selectedId);
      if (node) {
        const content = readEditorContent(node);
        if (content != null) scheduleSave(node.id, content);
      }
      return;
    }
    if (action === "open") {
      document.querySelectorAll(".settings-dropdown.open").forEach((d) => d.classList.remove("open"));
      openLeaf(panel, id);
      return;
    }
    if (action === "favorite") {
      document.querySelectorAll(".settings-dropdown.open").forEach((d) => d.classList.remove("open"));
      const node = nodes.find((n) => n.id === id);
      if (!node) return;
      send({ type: "library_set_favorite", id, favorite: !node.favorite } as any);
      return;
    }
    if (action === "rename") {
      document.querySelectorAll(".settings-dropdown.open").forEach((d) => d.classList.remove("open"));
      void renameNode(id);
      return;
    }
    if (action === "delete") {
      document.querySelectorAll(".settings-dropdown.open").forEach((d) => d.classList.remove("open"));
      void deleteNode(id);
      return;
    }
    if (action === "restore") {
      document.querySelectorAll(".settings-dropdown.open").forEach((d) => d.classList.remove("open"));
      send({ type: "library_restore_node", id } as any);
      return;
    }
    if (action === "purge") {
      document.querySelectorAll(".settings-dropdown.open").forEach((d) => d.classList.remove("open"));
      void purgeNode(id);
      return;
    }
    if (action === "empty-trash") {
      void emptyTrash();
      return;
    }
    if (action === "open-url") {
      ev.preventDefault();
      const url = actionEl!.getAttribute("data-url") || "";
      void openRoutedLink(url, url);
      return;
    }
    if (action === "row-menu") {
      const wrap = actionEl!.closest<HTMLElement>(".library-row-menu");
      const menu = wrap?.querySelector<HTMLElement>(".library-row-dropdown");
      if (!wrap || !menu) return;
      const wasOpen = menu.classList.contains("open");
      document.querySelectorAll(".settings-dropdown.open").forEach((d) => d.classList.remove("open"));
      if (wasOpen) return;
      const rect = actionEl!.getBoundingClientRect();
      menu.style.position = "fixed";
      menu.style.left = `${Math.max(8, rect.right - 190)}px`;
      menu.style.top = `${rect.bottom + 4}px`;
      menu.classList.add("open");
      ev.stopPropagation();
      return;
    }
    if (action === "node") {
      if (target.closest(".library-row-menu") || target.closest(".library-row-dropdown")) return;
      if (target.closest("[data-lib-action='open-url']")) return;
      openLeaf(panel, id);
      return;
    }
    if (action === "noop") {
      const wrap = target.closest(".settings-dropdown-wrap");
      if (!wrap) document.querySelectorAll(".library-page .settings-dropdown.open").forEach((d) => d.classList.remove("open"));
      return;
    }
    if (target.closest("[data-lib-markdown]")) {
      const md = target.closest("[data-lib-markdown]") as HTMLElement;
      handleMarkdownContentClick(md, ev as MouseEvent, {});
      return;
    }
    const wrap = target.closest(".settings-dropdown-wrap");
    if (!wrap) document.querySelectorAll(".library-page .settings-dropdown.open").forEach((d) => d.classList.remove("open"));
  };

  panel.oninput = (ev) => {
    const target = ev.target as HTMLElement;
    if (target.id === "lib-search") {
      state.query = (target as HTMLInputElement).value;
      const body = document.getElementById("library-body");
      if (body) {
        body.innerHTML = bodyHtml();
        refreshIcons(body);
      }
      return;
    }
    const nodes: LibraryNode[] = getState().libraryTree || [];
    const node = nodes.find((n) => n.id === state.selectedId);
    if (!node) return;
    if (target.id === "lib-md-editor" || target.closest("#lib-doc-body") || target.closest("#lib-sheet-grid")) {
      const content = readEditorContent(node);
      if (content != null) scheduleSave(node.id, content);
    }
  };

  panel.onkeydown = (ev) => {
    if (ev.key === "Escape") {
      document.querySelectorAll(".library-page .settings-dropdown.open").forEach((d) => d.classList.remove("open"));
    }
  };
}

export function renderLibraryImpl(this: any): void {
  const panel: HTMLElement | null = this?.panels?.library || document.getElementById("panel-library");
  if (!panel) return;
  const nodes: LibraryNode[] = getState().libraryTree || [];
  if (state.selectedId) {
    const sel = nodes.find((n) => n.id === state.selectedId);
    if (!sel || !LEAF_TYPES.has(sel.type) || isTrashed(sel)) {
      state.selectedId = "";
      state.requestedId = "";
    } else if (sel.status === "loading") {
      state.requestedId = "";
    } else {
      const st = getState();
      const loaded = st.libraryContent && st.libraryContent.id === sel.id;
      if (loaded) {
        state.requestedId = "";
      } else if (state.requestedId !== sel.id) {
        state.requestedId = sel.id;
        send({ type: "library_get_content", id: sel.id } as any);
      }
    }
  }
  if (state.tab === "mine" && state.folderId) {
    const folder = nodes.find((n) => n.id === state.folderId);
    if (!folder || !BRANCH_TYPES.has(folder.type) || isTrashed(folder)) state.folderId = "";
  }
  const used = formatBytes(totalBytes(nodes));
  const tabs: { id: LibraryTab; label: string }[] = [
    { id: "recent", label: t("settings.libraryTabsRecent") },
    { id: "mine", label: t("settings.libraryTabsMine") },
    { id: "favorites", label: t("settings.libraryTabsFavorites") },
  ];
  if (state.tab === "trash") tabs.push({ id: "trash", label: t("settings.libraryTrash") });

  const newItems = NEW_ITEMS.map((item) => `
    <button type="button" class="settings-dropdown-item" data-lib-action="new" data-kind="${item.kind}">
      <span class="settings-dropdown-item-glyph">${lucideIcon(item.icon)}</span>
      <span class="settings-dropdown-item-label">${escapeHtml(t("settings." + item.label))}</span>
    </button>`).join("");

  const filterItems = [
    ["all", t("settings.libraryFilterAll")],
    ["doc", t("settings.libDoc")],
    ["sheet", t("settings.libSheet")],
    ["md", t("settings.libMd")],
    ["clip", t("settings.libClip")],
    ["attachment", t("settings.libAttachment")],
    ["folder", t("settings.libraryFilterFolder")],
  ].map(([id, label]) => `
    <button type="button" class="settings-dropdown-item${state.filter === id ? " selected" : ""}" data-lib-action="filter" data-filter="${id}">
      <span class="settings-dropdown-item-label">${escapeHtml(label)}</span>
      ${state.filter === id ? lucideIcon("check", "lucide") : ""}
    </button>`).join("");

  const sortItems: [LibrarySort, string][] = [
    ["default", t("settings.librarySortDefault")],
    ["newest", t("settings.librarySortNewest")],
    ["oldest", t("settings.librarySortOldest")],
    ["nameAsc", t("settings.librarySortNameAsc")],
    ["nameDesc", t("settings.librarySortNameDesc")],
  ];
  const sortMenu = sortItems.map(([id, label]) => `
    <button type="button" class="settings-dropdown-item${state.sort === id ? " selected" : ""}" data-lib-action="sort" data-sort="${id}">
      <span class="settings-dropdown-item-label">${escapeHtml(label)}</span>
      ${state.sort === id ? lucideIcon("check", "lucide") : ""}
    </button>`).join("");

  const tabsHtml = tabs.map((tab) => `
    <button type="button" class="library-tab${state.tab === tab.id ? " active" : ""}" data-lib-action="tab" data-tab="${tab.id}">
      ${escapeHtml(tab.label)}
    </button>`).join("");

  const emptyTrashBtn = state.tab === "trash"
    ? `<button type="button" class="btn-add-model-top library-tool-btn library-trash-empty" data-lib-action="empty-trash">
        ${lucideIcon("trash-2", "lucide")}<span>${escapeHtml(t("settings.libraryEmptyTrashAction"))}</span>
      </button>`
    : "";

  const isDetail = !!state.selectedId;
  const showFolderCrumb = !isDetail && state.tab === "mine" && !!state.folderId;
  const crumbBar = isDetail || showFolderCrumb
    ? `<div class="library-page-bar"><div class="library-crumb-slot" id="lib-crumbs"></div></div>`
    : "";
  const topbar = isDetail ? "" : `
    <div class="library-topbar">
      <div class="library-tabs">
        ${tabsHtml}
      </div>
      <div class="library-topbar-actions">
        ${searchBoxHtml()}
        <div class="settings-dropdown-wrap library-filter-wrap">
          <button type="button" class="btn-icon${state.filter !== "all" ? " active" : ""}" data-lib-toggle-dropdown="lib-filter-menu" data-tooltip="${escapeHtml(t("settings.libraryFilter"))}" aria-label="${escapeHtml(t("settings.libraryFilter"))}">
            ${lucideIcon("filter")}
          </button>
          <div class="settings-dropdown library-filter-menu" id="lib-filter-menu">${filterItems}</div>
        </div>
        <div class="settings-dropdown-wrap library-sort-wrap">
          <button type="button" class="library-tool-select" data-lib-toggle-dropdown="lib-sort-menu" title="${escapeHtml(t("settings.librarySort"))}">
            ${lucideIcon("arrow-up-down", "lucide")}
            <span class="library-tool-select-label">${escapeHtml(sortLabel())}</span>
            ${lucideIcon("chevron-down", "lucide library-chevron")}
          </button>
          <div class="settings-dropdown library-sort-menu" id="lib-sort-menu">${sortMenu}</div>
        </div>
        <div class="seg library-view-seg" role="tablist" aria-label="${escapeHtml(t("settings.libraryView"))}">
          <button type="button" class="seg-item${state.view === "list" ? " active" : ""}" role="tab" aria-selected="${state.view === "list"}" data-lib-action="view" data-view="list" title="${escapeHtml(t("settings.libraryListView"))}">
            ${lucideIcon("list", "lucide seg-icon")}
          </button>
          <button type="button" class="seg-item${state.view === "grid" ? " active" : ""}" role="tab" aria-selected="${state.view === "grid"}" data-lib-action="view" data-view="grid" title="${escapeHtml(t("settings.libraryGridView"))}">
            ${lucideIcon("layout-grid", "lucide seg-icon")}
          </button>
        </div>
        ${emptyTrashBtn}
        <button type="button" class="btn-icon" data-lib-action="upload" data-tooltip="${escapeHtml(t("settings.libraryUpload"))}" aria-label="${escapeHtml(t("settings.libraryUpload"))}">
          ${lucideIcon("upload")}
        </button>
        <div class="settings-dropdown-wrap library-new-wrap">
          <button type="button" class="btn-icon" data-lib-toggle-dropdown="lib-new-menu" data-tooltip="${escapeHtml(t("settings.libNew"))}" aria-label="${escapeHtml(t("settings.libNew"))}">
            ${lucideIcon("plus")}
          </button>
          <div class="settings-dropdown library-new-menu" id="lib-new-menu">${newItems}</div>
        </div>
        <div class="settings-dropdown-wrap library-more-wrap">
          <button type="button" class="btn-icon" id="lib-more-trigger" data-lib-toggle-dropdown="lib-more-menu" data-tooltip="${escapeHtml(t("settings.libraryMore"))}" aria-label="${escapeHtml(t("settings.libraryMore"))}">
            ${lucideIcon("ellipsis")}
          </button>
          <div class="settings-dropdown library-more-menu" id="lib-more-menu">
            <div class="settings-dropdown-item library-storage-row">
              <span class="settings-dropdown-item-glyph">${lucideIcon("hard-drive")}</span>
              <span class="settings-dropdown-item-label">${escapeHtml(t("settings.libraryStorage"))}</span>
              <span class="settings-dropdown-item-hint">${escapeHtml(t("settings.libraryUsed", { size: used }))}</span>
            </div>
            <div class="settings-dropdown-divider"></div>
            <button type="button" class="settings-dropdown-item" data-lib-action="trash">
              <span class="settings-dropdown-item-glyph">${lucideIcon("trash-2")}</span>
              <span class="settings-dropdown-item-label">${escapeHtml(t("settings.libraryTrash"))}</span>
              <span class="settings-dropdown-item-hint">${escapeHtml(t("settings.libraryViewTrash"))}</span>
            </button>
          </div>
        </div>
      </div>
    </div>`;

  const page = document.createElement("div");
  page.className = "library-page";
  page.innerHTML = `${topbar}${crumbBar}<div class="library-body" id="library-body">${bodyHtml()}</div>`;

  panel.innerHTML = "";
  panel.appendChild(page);
  refreshIcons(panel);
  bindCrumbsIfAny(panel);
  bindPanel(panel, this);

  // Dropdown toggles inside the toolbar.
  panel.querySelectorAll<HTMLElement>("[data-lib-toggle-dropdown]").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const id = btn.getAttribute("data-lib-toggle-dropdown") || "";
      const menu = document.getElementById(id);
      if (!menu) return;
      const wasOpen = menu.classList.contains("open");
      document.querySelectorAll(".library-page .settings-dropdown.open").forEach((d) => d.classList.remove("open"));
      if (wasOpen) return;
      menu.classList.add("open");
      const wrap = btn.closest(".settings-dropdown-wrap");
      if (wrap) {
        menu.style.position = "";
        menu.style.left = "";
        menu.style.top = "";
      }
    });
  });
}
