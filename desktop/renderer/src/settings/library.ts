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
 * Knowledge library panel: the space → folder → typed leaf tree with its
 * sidebar, breadcrumbs and drag-to-move, the markdown leaf edit/preview
 * toggle, the rendering of doc / sheet / clip / attachment leaves and the
 * debounced save scheduling that pushes leaf content back to the backend.
 *
 * Every function receives the settings panel instance as `this` and reads
 * its library state fields (`_libSelectedId`, `_libExpanded`, `_libSaveTimer`,
 * `_libMdText`, `_libMdMode`) plus its shared helpers (escaping, form
 * dialogs, panel editor guard) from it.
 */
import { getState, setLibraryContent, openRoutedLink } from "../core/state.js";
import { send } from "../core/ws.js";
import { isDemoMode, demoItemName } from "../features/demo_mode.js";
import { t } from "../features/i18n.js";
import { Dialog } from "../ui/dialog.js";
import { beginHtml5DragVisual, finishDragVisual } from "../ui/drag.js";
import { renderMarkdown } from "../chat/chat.js";
import { handleMarkdownContentClick } from "../chat/chat_markdown.js";
import { iconButton } from "../ui/icon-button.js";
import { modelEmpty, lucideIcon, settingsCard, spinnerHtml } from "../ui/primitives.js";
import { isDataLoading } from "../core/data-load.js";
import { crumbsHtml, bindCrumbs, renderCrumbs, type CrumbLevel } from "../ui/crumbs.js";

/** Lucide icon per library node type. */
export function _libIconImpl(this: any, type: string): string {
    switch (type) {
      case "space": return "book-marked";
      case "folder": return "folder";
      case "doc": return "file-text";
      case "sheet": return "table";
      case "clip": return "globe";
      case "md": return "file-code";
      case "attachment": return "paperclip";
      default: return "file";
    }
  }

/** Display name fallback chain: name → default space → untitled. */
export function _libDisplayNameImpl(this: any, n: import("../core/types.js").LibraryNode): string {
    if (n.name) return isDemoMode() ? demoItemName("Doc", n.id || n.name) : n.name;
    if (n.type === "space") return t("settings.libDefaultSpace");
    return t("settings.libUntitled");
  }

export function _libFormatSizeImpl(this: any, size: number | undefined): string {
    const s = size || 0;
    if (s > 1024 * 1024) return (s / 1024 / 1024).toFixed(1) + " MB";
    if (s > 1024) return (s / 1024).toFixed(1) + " KB";
    return s + " B";
  }

/** Group tree nodes by parent id, each list sorted by order. */
export function _libChildrenMapImpl(this: any, nodes: import("../core/types.js").LibraryNode[]): Map<string, import("../core/types.js").LibraryNode[]> {
    const map = new Map<string, import("../core/types.js").LibraryNode[]>();
    for (const n of nodes) {
      const key = n.parent_id || "";
      if (!map.has(key)) map.set(key, []);
      map.get(key)!.push(n);
    }
    for (const list of map.values()) {
      list.sort((a, b) => a.order - b.order || a.created_at - b.created_at);
    }
    return map;
  }

/** The parent a "new node" action should target, based on the selection. */
export function _libTargetParentIdImpl(this: any): string {
    const st = getState();
    const sel = st.libraryTree.find((n) => n.id === this._libSelectedId);
    if (!sel) return "";
    if (sel.type === "space" || sel.type === "folder") return sel.id;
    return sel.parent_id || "";
  }

export function renderLibraryImpl(this: any): void {
    if (this._panelEditorActive("library")) return;
    const st = getState();
    const tFn = t;
    const nodes = st.libraryTree;

    // Drop a selection whose node no longer exists (deleted elsewhere).
    if (this._libSelectedId && !nodes.some((n) => n.id === this._libSelectedId)) {
      this._libSelectedId = "";
    }
    // First paint: auto-expand every space so the tree is visible at once.
    if (this._libExpanded === null) {
      this._libExpanded = new Set(nodes.filter((n) => n.type === "space").map((n) => n.id));
    }

    const children = this._libChildrenMap(nodes);
    const sel = nodes.find((n) => n.id === this._libSelectedId) || null;
    const newItems = this._libNewItems(tFn);

    const html = `
      <div class="settings-section-title">
        ${lucideIcon("book-marked", "lucide section-title-icon")} ${tFn("settings.library")}
        <div class="settings-dropdown-wrap doc-add-dropdown flex-spacer" id="lib-add-dropdown-wrap">
          <button class="btn-icon" id="lib-add-trigger" type="button" data-tooltip="${tFn("settings.libNew")}">
            ${lucideIcon("plus")}
          </button>
          <div class="settings-dropdown" id="lib-add-dropdown">
            ${newItems.map((it: { action: string; icon: string; label: string }) => `
            <div class="settings-dropdown-item" data-action="${it.action}">
              <i data-lucide="${it.icon}" class="lucide" style="width:14px;height:14px"></i>
              <span>${it.label}</span>
            </div>`).join("")}
          </div>
        </div>
      </div>
      ${settingsCard(" library-shell")}
        <aside class="library-sidebar">
          <div class="library-tree" id="library-tree">${this._renderLibTreeHtml(children, "", 0)}</div>
        </aside>
        <section class="library-content">
          <div class="library-crumb-row">
            <div class="library-crumbs" id="library-crumbs">${this._renderLibCrumbs(sel)}</div>
            <div class="library-crumb-actions" id="library-crumb-actions">${this._renderLibCrumbActions(sel, tFn)}</div>
          </div>
          <div class="library-view" id="library-view">${this._renderLibContent(sel, children)}</div>
        </section>
      </div>`;

    this.panels.library.innerHTML = html;

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: this.panels.library });
    }
    // The crumb buttons are plain markup; the click handlers come from the
    // shared grammar, bound once the bar is in the DOM.
    const crumbBar = document.getElementById("library-crumbs");
    if (crumbBar) _libBindCrumbsImpl.call(this, crumbBar, sel);
    this._bindLibraryInteractions();
  }

/** The "New" dropdown entries, one per library node type. */
export function _libNewItemsImpl(this: any, tFn: any): Array<{ action: string; icon: string; label: string }> {
    return [
      { action: "space", icon: "book-marked", label: tFn("settings.libSpace") },
      { action: "folder", icon: "folder", label: tFn("settings.libFolder") },
      { action: "doc", icon: "file-text", label: tFn("settings.libDoc") },
      { action: "sheet", icon: "table", label: tFn("settings.libSheet") },
      { action: "md", icon: "file-code", label: tFn("settings.libMd") },
      { action: "clip", icon: "globe", label: tFn("settings.libClip") },
      { action: "attachment", icon: "paperclip", label: tFn("settings.libAttachment") },
    ];
  }

export function _renderLibTreeHtmlImpl(this: any, children: Map<string, import("../core/types.js").LibraryNode[]>, parentId: string, depth: number): string {
    const kids = children.get(parentId) || [];
    if (kids.length === 0 && depth === 0) {
      if (isDataLoading("library")) return modelEmpty(spinnerHtml());
      return modelEmpty(lucideIcon("book-marked") + `<span>${t("settings.noDocuments")}</span>`);
    }
    let html = "";
    for (const n of kids) {
      const isBranch = n.type === "space" || n.type === "folder";
      const expanded = this._libExpanded!.has(n.id);
      const loading = n.status === "loading";
      html += `
        <div class="lib-tree-item${this._libSelectedId === n.id ? " selected" : ""}${isBranch ? " branch" : ""}" data-node-id="${n.id}" draggable="true" style="--lib-depth:${depth}">
          <span class="lib-twist" data-action="lib-toggle">${isBranch ? `<i data-lucide="${expanded ? "chevron-down" : "chevron-right"}" class="lucide"></i>` : ""}</span>
          <i data-lucide="${this._libIcon(n.type)}" class="lucide lib-type-icon"></i>
          <span class="lib-tree-name">${this._escapeHtml(this._libDisplayName(n))}</span>
          ${loading ? spinnerHtml() : ""}
        </div>`;
      if (isBranch && expanded) {
        html += this._renderLibTreeHtml(children, n.id, depth + 1);
      }
    }
    return html;
  }

/** Breadcrumb chain from the library root down to the selection.
 *
 * Uses the app's shared crumb grammar (`ui/crumbs.ts`) instead of a local
 * `.lib-crumb` element, so the library bar matches the session bar, the data
 * center and the market page: same `/` separators, same hover/current
 * treatment, same truncation + tooltip. Each node keeps its type glyph
 * through `CrumbLevel.icon`. The handlers are bound after insertion (see
 * `_libBindCrumbs`), which is why the levels are built here and reused. */
export function _libCrumbLevelsImpl(this: any, sel: import("../core/types.js").LibraryNode | null): CrumbLevel[] {
    const st = getState();
    const chain: import("../core/types.js").LibraryNode[] = [];
    let cur = sel;
    while (cur) {
      chain.unshift(cur);
      cur = st.libraryTree.find((n) => n.id === cur!.parent_id) || null;
    }
    const root: CrumbLevel = { label: t("settings.library") };
    if (sel) root.onActivate = () => this._libSelect("");
    const levels: CrumbLevel[] = [root];
    chain.forEach((n, i) => {
      const lvl: CrumbLevel = { label: this._libDisplayName(n), icon: this._libIcon(n.type) };
      // The tail level is "you are here" -- not a navigation target.
      if (i < chain.length - 1) lvl.onActivate = () => this._libSelect(n.id);
      levels.push(lvl);
    });
    return levels;
  }

export function _renderLibCrumbsImpl(this: any, sel: import("../core/types.js").LibraryNode | null): string {
    return crumbsHtml(_libCrumbLevelsImpl.call(this, sel));
  }

/** Wire the crumb buttons after the bar's markup landed in the DOM. */
export function _libBindCrumbsImpl(this: any, el: HTMLElement, sel: import("../core/types.js").LibraryNode | null): void {
    bindCrumbs(el, _libCrumbLevelsImpl.call(this, sel));
  }

export function _renderLibCrumbActionsImpl(this: any, sel: import("../core/types.js").LibraryNode | null, tFn: any): string {
    if (!sel) return "";
    return `
      <button class="btn-icon" data-action="lib-rename" data-tooltip="${tFn("settings.libRename")}">${lucideIcon("pencil")}</button>
      ${iconButton({ attrs: { "data-action": "lib-delete" }, tooltip: tFn("settings.delete") })}`;
  }

/** Right pane body for the selected node (or the empty state). */
export function _renderLibContentImpl(this: any, sel: import("../core/types.js").LibraryNode | null, children: Map<string, import("../core/types.js").LibraryNode[]>): string {
    if (!sel) {
      if (isDataLoading("library")) return modelEmpty(spinnerHtml());
      return modelEmpty(lucideIcon("book-marked") + `<span>${t("settings.libEmpty")}</span>`);
    }
    if (sel.type === "space" || sel.type === "folder") {
      const kids = children.get(sel.id) || [];
      if (kids.length === 0) {
        return modelEmpty(lucideIcon(this._libIcon(sel.type)) + `<span>${t("settings.libSpaceEmpty")}</span>`);
      }
      const rows = kids.map((n) => `
        <div class="lib-pane-item" data-node-id="${n.id}">
          <i data-lucide="${this._libIcon(n.type)}" class="lucide lib-type-icon"></i>
          <span class="lib-tree-name">${this._escapeHtml(this._libDisplayName(n))}</span>
          ${n.status === "loading" ? spinnerHtml() : `<span class="skill-desc-text">${this._libFormatSize(n.size)}</span>`}
        </div>`).join("");
      return `<div class="lib-pane-list">${rows}</div>`;
    }

    // Leaf: content is only rendered once loaded (library_content arrives async).
    const st = getState();
    const loaded = st.libraryContent && st.libraryContent.id === sel.id ? st.libraryContent.content : null;
    if (sel.status === "loading" || loaded === null) {
      return modelEmpty(spinnerHtml());
    }
    const content = loaded;

    if (sel.type === "doc") {
      return `
        <div class="lib-editor-head">
          <div class="lib-doc-toolbar">
            <button class="btn-icon" data-cmd="bold" data-tooltip="${t("settings.fmtBold")}">${lucideIcon("bold")}</button>
            <button class="btn-icon" data-cmd="italic" data-tooltip="${t("settings.fmtItalic")}">${lucideIcon("italic")}</button>
            <button class="btn-icon" data-cmd="underline" data-tooltip="${t("settings.fmtUnderline")}">${lucideIcon("underline")}</button>
            <button class="btn-icon" data-cmd="formatBlock:&lt;h1&gt;" data-tooltip="${t("settings.fmtH1")}">${lucideIcon("heading-1")}</button>
            <button class="btn-icon" data-cmd="formatBlock:&lt;h2&gt;" data-tooltip="${t("settings.fmtH2")}">${lucideIcon("heading-2")}</button>
            <button class="btn-icon" data-cmd="insertUnorderedList" data-tooltip="${t("settings.fmtUl")}">${lucideIcon("list")}</button>
            <button class="btn-icon" data-cmd="insertOrderedList" data-tooltip="${t("settings.fmtOl")}">${lucideIcon("list-ordered")}</button>
            <button class="btn-icon" data-cmd="formatBlock:&lt;blockquote&gt;" data-tooltip="${t("settings.fmtQuote")}">${lucideIcon("quote")}</button>
            <button class="btn-icon" data-cmd="formatBlock:&lt;pre&gt;" data-tooltip="${t("settings.fmtCode")}">${lucideIcon("code")}</button>
            <button class="btn-icon" data-cmd="removeFormat" data-tooltip="${t("settings.fmtClear")}">${lucideIcon("eraser")}</button>
          </div>
          <span class="lib-save-state" id="lib-save-state"></span>
        </div>
        <div class="lib-doc-body" id="lib-doc-body" contenteditable="true">${content}</div>`;
    }

    if (sel.type === "md") {
      const previewActive = this._libMdMode === "preview";
      const body = previewActive
        ? `<div class="msg-text md-reader-content">${renderMarkdown(content)}</div>`
        : `<textarea class="lib-md-editor" id="lib-md-editor" spellcheck="false">${this._escapeHtml(content)}</textarea>`;
      return `
        <div class="lib-editor-head">
          <div class="lib-md-toggle">
            <button class="btn-icon${previewActive ? " active" : ""}" data-md-mode="preview" data-tooltip="${t("settings.libPreview")}">${lucideIcon("eye")}</button>
            <button class="btn-icon${previewActive ? "" : " active"}" data-md-mode="edit" data-tooltip="${t("settings.libEdit")}">${lucideIcon("pencil")}</button>
          </div>
          <span class="lib-save-state" id="lib-save-state"></span>
        </div>
        <div class="lib-md-wrap" id="lib-md-wrap">${body}</div>`;
    }

    if (sel.type === "sheet") {
      let rows: string[][] = [];
      try {
        rows = (JSON.parse(content).rows || []) as string[][];
      } catch {
        rows = [["", "", ""]];
      }
      const body = rows.map((row) => `
        <tr>${row.map((cell) => `<td contenteditable="plaintext-only">${this._escapeHtml(cell)}</td>`).join("")}</tr>`).join("");
      return `
        <div class="lib-editor-head">
          <div class="lib-sheet-actions">
            <button class="btn-add-model-top" data-action="lib-add-row">${lucideIcon("plus", "lucide", "width:14px;height:14px")}<span>${t("settings.libAddRow")}</span></button>
            <button class="btn-add-model-top" data-action="lib-add-col">${lucideIcon("plus", "lucide", "width:14px;height:14px")}<span>${t("settings.libAddCol")}</span></button>
          </div>
          <span class="lib-save-state" id="lib-save-state"></span>
        </div>
        <div class="lib-sheet-wrap"><table class="lib-sheet-grid" id="lib-sheet-grid"><tbody>${body}</tbody></table></div>`;
    }

    if (sel.type === "clip") {
      const src = sel.original_url || "";
      return `
        <div class="lib-source-row">
          ${lucideIcon("globe", "lucide", "width:14px;height:14px")}
          <span class="lib-source-link" data-url="${this._escapeHtml(src)}">${this._escapeHtml(src)}</span>
        </div>
        <div class="msg-text md-reader-content">${renderMarkdown(content)}</div>`;
    }

    // attachment
    return `
      <div class="lib-source-row">
        ${lucideIcon("paperclip", "lucide", "width:14px;height:14px")}
        <span class="skill-desc-text">${this._escapeHtml(sel.original_path || "")} · ${this._libFormatSize(sel.size)}</span>
      </div>
      ${content ? `<pre class="lib-att-preview">${this._escapeHtml(content)}</pre>` : modelEmpty(`<span>${t("settings.libBinaryFile")}</span>`)}`;
  }

/** Re-render only the right pane (crumbs + content) for the selection. */
export function _renderLibPaneImpl(this: any): void {
    const st = getState();
    const sel = st.libraryTree.find((n) => n.id === this._libSelectedId) || null;
    const crumbs = document.getElementById("library-crumbs");
    if (crumbs) {
      renderCrumbs(crumbs, _libCrumbLevelsImpl.call(this, sel));
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: crumbs });
      }
    }
    const actions = document.getElementById("library-crumb-actions");
    if (actions) {
      actions.innerHTML = this._renderLibCrumbActions(sel, t);
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: actions });
      }
    }
    const view = document.getElementById("library-view");
    if (view) {
      view.innerHTML = this._renderLibContent(sel, this._libChildrenMap(st.libraryTree));
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: view });
      }
      this._libMdText = st.libraryContent && st.libraryContent.id === this._libSelectedId ? st.libraryContent.content : "";
      this._libMdMode = "preview";
    }
  }

/** Select a tree node: highlight + refresh pane, load leaf content. */
export function _libSelectImpl(this: any, nodeId: string): void {
    this._libSelectedId = nodeId;
    document.querySelectorAll("#library-tree .lib-tree-item").forEach((el) => {
      el.classList.toggle("selected", el.getAttribute("data-node-id") === nodeId);
    });
    const st = getState();
    const node = st.libraryTree.find((n) => n.id === nodeId) || null;
    if (node && node.type !== "space" && node.type !== "folder") {
      // Invalidate cached content so the pane shows loading until fresh data.
      setLibraryContent(null);
      this._renderLibPane();
      send({ type: "library_get_content", id: nodeId } as any);
      return;
    }
    this._renderLibPane();
  }

/** Debounced save of leaf content back to the backend. */
export function _libScheduleSaveImpl(this: any, nodeId: string, content: string): void {
    if (this._libSaveTimer) clearTimeout(this._libSaveTimer);
    const stateEl = document.getElementById("lib-save-state");
    if (stateEl) stateEl.textContent = t("settings.libSaving");
    this._libSaveTimer = setTimeout(() => {
      this._libSaveTimer = null;
      send({ type: "library_save_content", id: nodeId, content } as any);
      const el = document.getElementById("lib-save-state");
      if (el) el.textContent = t("settings.libSaved");
    }, 900);
  }

/** Collect the current sheet grid from the DOM as a row matrix. */
export function _libCollectSheetImpl(this: any): string[][] {
    const grid = document.getElementById("lib-sheet-grid");
    if (!grid) return [];
    const rows: string[][] = [];
    grid.querySelectorAll("tr").forEach((tr) => {
      const row: string[] = [];
      tr.querySelectorAll("td").forEach((td) => row.push((td as HTMLElement).textContent || ""));
      rows.push(row);
    });
    return rows;
  }

/**
 * Bind the library panel's delegated events.
 *
 * All listeners attach to the persistent containers (#library-tree,
 * #library-crumbs, #library-crumb-actions, #library-view), so partial
 * refreshes that only swap innerHTML never need re-binding.
 */
export function _bindLibraryInteractionsImpl(this: any): void {
    const tree = document.getElementById("library-tree");
    if (!tree) return;

    // New-node dropdown (direct bind: these elements are recreated per render).
    const trigger = document.getElementById("lib-add-trigger");
    const dropdown = document.getElementById("lib-add-dropdown");
    trigger?.addEventListener("click", (e) => {
      e.stopPropagation();
      dropdown?.classList.toggle("open");
    });
    dropdown?.addEventListener("click", (e) => {
      const item = (e.target as HTMLElement).closest(".settings-dropdown-item") as HTMLElement | null;
      if (!item) return;
      dropdown.classList.remove("open");
      this._libHandleNew(item.getAttribute("data-action") || "");
    });

    // Tree: select / toggle / drag-move (all delegated on the container).
    tree.addEventListener("click", (e) => {
      const item = (e.target as HTMLElement).closest(".lib-tree-item") as HTMLElement | null;
      if (!item) return;
      const id = item.getAttribute("data-node-id") || "";
      const twist = (e.target as HTMLElement).closest('[data-action="lib-toggle"]');
      if (twist) {
        if (this._libExpanded!.has(id)) this._libExpanded!.delete(id);
        else this._libExpanded!.add(id);
        this.refreshLibraryTree();
        return;
      }
      this._libSelect(id);
    });
    let libDropTarget: HTMLElement | null = null;
    const clearLibDropTarget = () => {
      libDropTarget?.classList.remove("ea-drop-target");
      libDropTarget = null;
    };
    const markLibDropTarget = (el: HTMLElement) => {
      if (libDropTarget === el) return;
      clearLibDropTarget();
      el.classList.add("ea-drop-target");
      libDropTarget = el;
    };
    tree.addEventListener("dragstart", (e) => {
      const item = (e.target as HTMLElement).closest(".lib-tree-item") as HTMLElement | null;
      if (!item) return;
      clearLibDropTarget();
      const dt = (e as DragEvent).dataTransfer;
      if (dt) {
        dt.setData("text/plain", `lib-node:${item.getAttribute("data-node-id") || ""}`);
        dt.effectAllowed = "move";
      }
      beginHtml5DragVisual(e as DragEvent, item, {
        kind: "row",
        radius: "var(--radius-sm)",
      });
    });
    tree.addEventListener("dragover", (e) => {
      const item = (e.target as HTMLElement).closest(".lib-tree-item") as HTMLElement | null;
      if (!item) {
        clearLibDropTarget();
        return;
      }
      const st = getState();
      const node = st.libraryTree.find((n) => n.id === item.getAttribute("data-node-id"));
      if (!node || (node.type !== "space" && node.type !== "folder")) {
        clearLibDropTarget();
        return;
      }
      e.preventDefault();
      const dt = (e as DragEvent).dataTransfer;
      if (dt) dt.dropEffect = "move";
      markLibDropTarget(item);
    });
    tree.addEventListener("dragleave", (e) => {
      const item = (e.target as HTMLElement).closest(".lib-tree-item");
      if (!item) return;
      const related = (e as DragEvent).relatedTarget as Node | null;
      if (!related || !item.contains(related)) {
        if (libDropTarget === item) clearLibDropTarget();
        else item.classList.remove("ea-drop-target");
      }
    });
    tree.addEventListener("drop", (e) => {
      const item = (e.target as HTMLElement).closest(".lib-tree-item") as HTMLElement | null;
      if (!item) return;
      e.preventDefault();
      clearLibDropTarget();
      const raw = (e as DragEvent).dataTransfer?.getData("text/plain") || "";
      if (!raw.startsWith("lib-node:")) {
        finishDragVisual(null);
        return;
      }
      const draggedId = raw.slice("lib-node:".length);
      const targetId = item.getAttribute("data-node-id") || "";
      const settleRect = item.getBoundingClientRect();
      finishDragVisual(settleRect);
      if (draggedId === targetId) return;
      send({ type: "library_move_node", id: draggedId, parent_id: targetId, index: 9999 } as any);
    });
    tree.addEventListener("dragend", clearLibDropTarget);

    // Rename / delete for the current selection.
    document.getElementById("library-crumb-actions")?.addEventListener("click", (e) => {
      const btn = (e.target as HTMLElement).closest("[data-action]") as HTMLElement | null;
      if (!btn) return;
      const action = btn.getAttribute("data-action");
      const st = getState();
      const sel = st.libraryTree.find((n) => n.id === this._libSelectedId);
      if (!sel) return;
      if (action === "lib-rename") {
        this._showDocNameDialog(this._libDisplayName(sel), (name: string) => {
          send({ type: "library_rename_node", id: sel.id, name } as any);
        }, t);
      } else if (action === "lib-delete") {
        Dialog.confirm(t("settings.deleteDoc"), t("settings.libConfirmDelete", { name: this._libDisplayName(sel) }), { scope: "panel" }).then((ok) => {
          if (ok) send({ type: "library_delete_node", id: sel.id } as any);
        });
      }
    });

    // Pane interactions: navigation, editors, toolbar, sheet ops.
    const view = document.getElementById("library-view");
    if (!view) return;
    view.addEventListener("mousedown", (e) => {
      // Keep the text selection alive when clicking a format button.
      if ((e.target as HTMLElement).closest("[data-cmd]")) e.preventDefault();
    });
    view.addEventListener("click", (e) => {
      const el = e.target as HTMLElement;
      // Markdown preview (md/clip leaves): shared delegate owns the code-copy
      // button and every anchor inside the rendered body.
      const mdContent = el.closest(".md-reader-content") as HTMLElement | null;
      if (mdContent) {
        if (handleMarkdownContentClick(mdContent, e, {})) return;
      }
      const cmdBtn = el.closest("[data-cmd]") as HTMLElement | null;
      if (cmdBtn) {
        const raw = cmdBtn.getAttribute("data-cmd") || "";
        const sep = raw.indexOf(":");
        const cmd = sep === -1 ? raw : raw.slice(0, sep);
        const val = sep === -1 ? undefined : raw.slice(sep + 1).replace("&lt;", "<").replace("&gt;", ">");
        document.execCommand(cmd, false, val);
        const body = document.getElementById("lib-doc-body");
        if (body && this._libSelectedId) this._libScheduleSave(this._libSelectedId, body.innerHTML);
        return;
      }
      const mdBtn = el.closest("[data-md-mode]") as HTMLElement | null;
      if (mdBtn) {
        const editor = document.getElementById("lib-md-editor") as HTMLTextAreaElement | null;
        if (editor) this._libMdText = editor.value;
        this._libMdMode = (mdBtn.getAttribute("data-md-mode") as "preview" | "edit") || "preview";
        this._renderLibPane();
        return;
      }
      const paneItem = el.closest(".lib-pane-item") as HTMLElement | null;
      if (paneItem) {
        this._libSelect(paneItem.getAttribute("data-node-id") || "");
        return;
      }
      const sourceLink = el.closest(".lib-source-link") as HTMLElement | null;
      if (sourceLink) {
        openRoutedLink(sourceLink.getAttribute("data-url") || "");
        return;
      }
      const actionBtn = el.closest("[data-action]") as HTMLElement | null;
      if (actionBtn && actionBtn.getAttribute("data-action") === "lib-add-row") {
        const grid = document.getElementById("lib-sheet-grid");
        if (grid) {
          const cols = grid.querySelector("tr")?.querySelectorAll("td").length || 3;
          const tr = document.createElement("tr");
          for (let i = 0; i < cols; i++) {
            const td = document.createElement("td");
            td.setAttribute("contenteditable", "plaintext-only");
            tr.appendChild(td);
          }
          grid.querySelector("tbody")?.appendChild(tr);
          if (this._libSelectedId) this._libScheduleSave(this._libSelectedId, JSON.stringify({ rows: this._libCollectSheet() }));
        }
      } else if (actionBtn && actionBtn.getAttribute("data-action") === "lib-add-col") {
        const grid = document.getElementById("lib-sheet-grid");
        if (grid) {
          grid.querySelectorAll("tr").forEach((tr) => {
            const td = document.createElement("td");
            td.setAttribute("contenteditable", "plaintext-only");
            tr.appendChild(td);
          });
          if (this._libSelectedId) this._libScheduleSave(this._libSelectedId, JSON.stringify({ rows: this._libCollectSheet() }));
        }
      }
    });
    view.addEventListener("input", (e) => {
      const el = e.target as HTMLElement;
      if (!this._libSelectedId) return;
      if (el.id === "lib-doc-body") {
        this._libScheduleSave(this._libSelectedId, el.innerHTML);
      } else if (el.id === "lib-md-editor") {
        this._libMdText = (el as HTMLTextAreaElement).value;
        this._libScheduleSave(this._libSelectedId, this._libMdText);
      } else if (el.closest(".lib-sheet-grid")) {
        this._libScheduleSave(this._libSelectedId, JSON.stringify({ rows: this._libCollectSheet() }));
      }
    });
  }

/** Dispatch a "New" dropdown action for the target parent. */
export function _libHandleNewImpl(this: any, action: string): void {
    if (!action) return;
    const parentId = this._libTargetParentId();
    if (action === "space") {
      this._showDocNameDialog("", (name: string) => {
        send({ type: "library_create_node", parent_id: "", node_type: "space", name } as any);
      }, t);
      return;
    }
    if (action === "folder" || action === "doc" || action === "sheet") {
      this._showDocNameDialog("", (name: string) => {
        send({ type: "library_create_node", parent_id: parentId, node_type: action, name } as any);
      }, t);
      return;
    }
    if (action === "md" || action === "attachment") {
      const input = document.createElement("input");
      input.type = "file";
      if (action === "md") {
        input.accept = ".md,.markdown,.txt";
      }
      input.addEventListener("change", () => {
        const file = input.files?.[0];
        if (!file) return;
        const path = (window as any).webUtils?.getPathForFile?.(file) || (file as any).path || "";
        if (!path) return;
        this._showDocNameDialog(file.name, (name: string) => {
          send({ type: "library_add_file", parent_id: parentId, name, file_path: path } as any);
        }, t);
      });
      input.click();
      return;
    }
    if (action === "clip") {
      this._showDocUrlDialog(parentId);
    }
  }

/** Public: the backend pushed a new library tree. Refresh sidebar + crumbs
 * only — the content editor must never be rebuilt while the user types. */
export function refreshLibraryTreeImpl(this: any): void {
    if (!this.panels.library || !document.getElementById("library-tree")) {
      this.renderLibrary();
      return;
    }
    const st = getState();
    if (this._libSelectedId && !st.libraryTree.some((n) => n.id === this._libSelectedId)) {
      this._libSelectedId = "";
    }
    const children = this._libChildrenMap(st.libraryTree);
    const treeEl = document.getElementById("library-tree");
    if (treeEl) {
      treeEl.innerHTML = this._renderLibTreeHtml(children, "", 0);
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: treeEl });
      }
    }
    // Selection highlight after the tree re-render.
    document.querySelectorAll("#library-tree .lib-tree-item").forEach((el) => {
      el.classList.toggle("selected", el.getAttribute("data-node-id") === this._libSelectedId);
    });
    const sel = st.libraryTree.find((n) => n.id === this._libSelectedId) || null;
    const crumbs = document.getElementById("library-crumbs");
    if (crumbs) {
      renderCrumbs(crumbs, _libCrumbLevelsImpl.call(this, sel));
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: crumbs });
      }
    }
    const actions = document.getElementById("library-crumb-actions");
    if (actions) {
      actions.innerHTML = this._renderLibCrumbActions(sel, t);
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: actions });
      }
    }
    // With no selection the right pane mirrors the empty/loading tree state;
    // repaint it when the tree snapshot lands so the spinner never lingers.
    if (!sel) {
      const view = document.getElementById("library-view");
      if (view) {
        view.innerHTML = this._renderLibContent(sel, children);
        if (typeof (window as any).lucide !== "undefined") {
          (window as any).lucide.createIcons({ root: view });
        }
      }
    }
    // A pending leaf that just turned ready may need its pane spinner cleared.
    if (sel && sel.type !== "space" && sel.type !== "folder") {
      const view = document.getElementById("library-view");
      if (view && view.querySelector(".ea-spinner") && sel.status === "ready") {
        send({ type: "library_get_content", id: sel.id } as any);
      }
    }
  }

/** Public: the requested leaf content arrived. Fill the pane if still wanted. */
export function refreshLibraryContentImpl(this: any): void {
    const st = getState();
    if (!st.libraryContent || st.libraryContent.id !== this._libSelectedId) return;
    const view = document.getElementById("library-view");
    if (!view) return;
    this._renderLibPane();
  }

export function _showDocNameDialogImpl(this: any, defaultName: string, onConfirm: (name: string) => void, tFn: any): void {
    // Routed through the shared form entry so this dialog inherits the panel
    // embedding (isolated draft + unsaved-changes guard) and the standard
    // Cancel / Confirm footer, instead of hand-rolling its own overlay.
    const bodyHtml = `
      <div class="input-wrapper input-wrapper--dialog">
        <input id="dialog-doc-name" value="${this._escapeHtml(defaultName)}" placeholder="${tFn("settings.docNamePlaceholder")}" style="width:100%;border:none;outline:none;background:transparent;color:var(--text-primary);font-family:inherit;font-size:13px">
      </div>`;
    const { overlay, close } = this._showFormDialog(tFn("settings.docName"), bodyHtml, false);

    const input = overlay.querySelector("#dialog-doc-name") as HTMLInputElement;
    input?.focus();
    input?.select();

    // Cancel is already wired by the shared shell.
    overlay.querySelector("#dialog-form-ok")?.addEventListener("click", () => {
      onConfirm(input?.value?.trim() || defaultName);
      close();
    });
  }

export function _showDocUrlDialogImpl(this: any, parentId: string): void {
    const bodyHtml = `
      <input class="toast-input" id="dialog-doc-name-input" placeholder="${t("settings.docNamePlaceholder")}">
      <input class="toast-input" id="dialog-doc-url-input" placeholder="${t("settings.docUrlPlaceholder")}" style="margin-top:8px">`;
    const { overlay, close } = this._showFormDialog(t("settings.addDocFromUrl"), bodyHtml, false);

    const nameInput = overlay.querySelector("#dialog-doc-name-input") as HTMLInputElement;
    const urlInput = overlay.querySelector("#dialog-doc-url-input") as HTMLInputElement;
    urlInput?.focus();

    overlay.querySelector("#dialog-form-ok")?.addEventListener("click", () => {
      const name = nameInput?.value?.trim() || "";
      const url = urlInput?.value?.trim() || "";
      if (!url) return;
      send({ type: "library_add_clip", parent_id: parentId, name, url } as any);
      close();
    });
  }
