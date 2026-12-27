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
 * Assist panels and the home-board tile editor: the landing list of the four
 * auxiliary surfaces (Terminal / Explorer / Review / Browser), the 3×3 tile
 * manager card (tile rendering, HTML5 drag-and-drop with swap, cross-page
 * moves and pointer-driven nine-grid reshape geometry) and the per-surface
 * editor control binding. Tile layout config persists through
 * `saveSetting("assist_tiles")`.
 *
 * Every function receives the settings panel instance as `this` and reads
 * its working state fields (`_tileCfg`, `_activeTileId`, `_tilePage`) plus
 * its shared helpers (dropdown rendering, escaping, `saveSetting`) from it.
 */
import { getState, showToast, isEnabled } from "../core/state.js";
import { Dialog } from "../ui/dialog.js";
import { beginHtml5DragVisual, finishDragVisual } from "../ui/drag.js";
import { t } from "../features/i18n.js";
import { renderDropdownImpl, bindDropdownImpl, type DropdownOption } from "../ui/dropdown.js";
import {
  parseAssistTiles,
  serializeAssistTiles,
  isBuiltinTileDefaultLabel,
  isBuiltinTileDefaultIcon,
  defaultHomeTiles,
  layoutHomeTiles,
  ASSIST_TILE_ICONS,
  DEFAULT_TILE_IDS,
  type AssistTileCfg,
} from "../session/session_inner.js";
import { pluginSettingPages } from "../features/plugin_contributions.js";
import {
  lucideIcon,
  settingsCard,
  settingsItemDivider,
  settingsItemInfo,
  settingsItemRow,
  settingsItemControl,
} from "../ui/primitives.js";
import { iconButton } from "../ui/icon-button.js";
import { DEFAULT_TERM_WORD_SEPARATORS, Settings, type AssistKind } from "./settings.js";

/**
 * The Assist Panels landing list: one "Data Center" control per auxiliary
 * surface (Terminal / Explorer / Review / Browser), copied from the storage
 * page —title + description on the left, a persistent top-right
 * `btn-icon` arrow on the right that opens the surface's editor card.
 * The section header matches every other panel (usage, general, firmiana—:
 * section title icon + label, and the gear button on the same row (same
 * spot as the model panel's) opens the home-board tile manager.
 */
export function renderAssistPanelImpl(this: any): void {
  // One editor per panel: while a surface card is open the landing list is
  // skipped so the open draft survives panel hops untouched.
  if (this._panelEditorActive("assist")) return;
  const panel = this.panels.assist as HTMLElement;
  if (!panel) return;
  const surfaces: AssistKind[] = ["terminal", "editor", "review", "browser"];
  const rows = surfaces.map((kind) => `        ${settingsItemRow(
    settingsItemInfo(`${t(`settings.${kind}Panel`)}`, `${t(`settings.${kind}PanelDesc`)}`),
    `          ${settingsItemControl()}
            <button class="btn-icon" data-kind="${kind}" data-tooltip="${t(`settings.${kind}Panel`)}">
              ${lucideIcon("arrow-up-right")}
            </button>
          </div>`,
  )}`).join(settingsItemDivider());
  panel.innerHTML = `      <div class="settings-section-title">        ${lucideIcon("layout-dashboard", "lucide section-title-icon")} ${t("sidebar.assist")}
        <button class="btn-icon flex-spacer" id="btn-assist-tiles-manage" data-tooltip="${t("settings.assistTilesManage")}">
          ${lucideIcon("settings")}
        </button>
      </div>
      ${settingsCard()}${rows}</div>`;
  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({
      root: panel
    });
  }
  panel.querySelector("#btn-assist-tiles-manage")?.addEventListener("click", () => this._openAssistTilesEditor());
  panel.querySelectorAll<HTMLButtonElement>(".btn-icon[data-kind]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const kind = btn.dataset.kind as AssistKind;
      if (kind) void this.renderAssistSurface(kind);
    });
  });
}
/**
 * The home-board tile manager, opened as a model-edit-style sub-page card
 * over the Assist Panels list: top-bar back arrow, no footer (every edit
 * persists instantly), a live 3×3 preview board —HTML5 drag to move /
 * swap tiles, hover a corner for the window-style resize cursor and drag
 * to reshape the tile (1×1, 2×1, 1×2 or 2×2), click to select —and below
 * it the selected tile's editor card only (name, icon grid, visibility,
 * delete), plus add / reset actions in the section-title row.
 */
export function _openAssistTilesEditorImpl(this: any): void {
  const panel = this.panels.assist as HTMLElement;
  if (!panel) return;
  this._tileCfg = parseAssistTiles((getState().settings as Record<string, unknown>)["assist_tiles"]);
  this._activeTileId = null;
  const title = t("settings.assistTilesTitle");
  const bodyHtml = this._renderAssistTilesBody();
  const { overlay } = this._showPanelEditor("assist", panel, title, bodyHtml, true, {
    footer: "none"
  });
  this._keepPanelEditorClean(overlay);
  this._bindAssistTilesControls(overlay);
}
/**
 * Row markup of the tile manager card: a live drag-and-drop preview board
 * (always the free 3×3 grid, same packing rules as the real home page) on
 * top, and below it the editor card of the currently selected tile only
 * (click a tile on the board to select it). Rebuilt after every change.
 */
export function _renderAssistTilesBodyImpl(this: any): string {
  const cfg = this._tileCfg ?? [];
  const activeIdx = this._activeTileId ? cfg.findIndex((tl: any) => tl.id === this._activeTileId) : -1;
  // Selected tile's editor card —nothing else, per the interaction design:
  // click a card on the board, then edit just that card below.
  let listHtml: string;
  if (activeIdx >= 0) {
    const tl = cfg[activeIdx];
    const iconCells = ASSIST_TILE_ICONS.map((ic: string) => `<button type="button" class="assist-icon-cell${ic === tl.icon ? " assist-icon-cell--on" : ""}" data-icon="${ic}">
        <i data-lucide="${ic}" class="lucide"></i>
      </button>`).join("");
    // Custom tiles can bind a launch action: open a URL in the internal
    // browser, drill into a plugin-contributed settings page, or fire a
    // bound prompt / slash command into the conversation.  The target row
    // appears only for the chosen binding kind.
    const custom = !DEFAULT_TILE_IDS.includes(tl.id);
    const actionOptions: DropdownOption[] = [
      { id: "none", label: t("settings.assistTileActionNone") },
      { id: "url", label: t("settings.assistTileActionUrl") },
      { id: "plugin", label: t("settings.assistTileActionPlugin") },
      { id: "command", label: t("settings.assistTileActionCommand") },
    ];
    const pluginPages = pluginSettingPages();
    const pluginDd = pluginPages.length > 0 ? renderDropdownImpl("assist-tile-plugin-dd", pluginPages.map((p: any) => ({
      id: p.panelId, label: p.title
    })), tl.target && pluginPages.some((p: any) => p.panelId === tl.target) ? tl.target : "", () => {
    }) : `<div class="assist-tile-hint">${t("settings.assistTilePluginNone")}</div>`;
    const targetRow = tl.action === "url"
      ? `        ${settingsItemDivider()}
        ${settingsItemRow(
          settingsItemInfo(`${t("settings.assistTileTargetLabel")}`),
          `${settingsItemControl()}
            <input type="text" class="settings-text-input assist-tile-url" data-tile-action="target-url" value="${this.esc(tl.target || "")}" placeholder="https://" spellcheck="false" />
          </div>`,
        )}`
      : tl.action === "plugin"
      ? `        ${settingsItemDivider()}
        ${settingsItemRow(
          settingsItemInfo(`${t("settings.assistTileTargetLabel")}`),
          `${settingsItemControl()}
            ${pluginDd}
          </div>`,
        )}`
      : tl.action === "command"
      ? `        ${settingsItemDivider()}
        ${settingsItemRow(
          settingsItemInfo(`${t("settings.assistTileTargetLabel")}`),
          `${settingsItemControl("", " settings-item-control--wide")}
            <div class="input-wrapper input-wrapper--dialog">
              <textarea class="setting-rich-text assist-tile-prompt" data-tile-action="target-command" placeholder="${this.esc(t("settings.assistTileTargetCommandHint"))}">${this.esc(tl.target || "")}</textarea>
            </div>
          </div>`,
          "",
          " assist-tile-cmd-row",
        )}`
      : "";
    const actionRow = custom
      ? `        ${settingsItemDivider()}
        ${settingsItemRow(
          settingsItemInfo(`${t("settings.assistTileActionLabel")}`),
          `${settingsItemControl()}
            ${renderDropdownImpl("assist-tile-action-dd", actionOptions, tl.action || "none", () => {})}
          </div>`,
        )}${targetRow}`
      : "";
    listHtml = `      ${settingsCard(` data-idx="${activeIdx}"`, " assist-tile-editor")}
        <div class="assist-tile-editor-head">
          <span class="assist-tile-preview"><i data-lucide="${this.esc(tl.icon)}" class="lucide"></i></span>
          <span class="assist-tile-editor-name">${this.esc(tl.label || tl.id)}</span>
          ${DEFAULT_TILE_IDS.includes(tl.id) ? "" : iconButton({
            extraClass: "assist-tile-editor-delete",
            attrs: {
              "data-tile-action": "delete",
            },
            tooltip: t("settings.assistTileDelete"),
          })}
        </div>
        ${settingsItemRow(settingsItemInfo(`${t("settings.assistTileNameLabel")}`), `${settingsItemControl()}
          <input type="text" class="settings-text-input assist-tile-label" data-tile-action="label" value="${this.esc(tl.label || tl.id)}" placeholder="${this.esc(tl.id)}" spellcheck="false" />
        </div>`)}
        ${settingsItemDivider()}
        ${settingsItemRow(settingsItemInfo(`${t("settings.assistTileIconLabel")}`), `${settingsItemControl()}
          <div class="assist-icon-grid">${iconCells}</div>
        </div>`)}
        ${actionRow}
        ${settingsItemDivider()}
        ${settingsItemRow(settingsItemInfo(`${t("settings.assistTileVisibleLabel")}`), `          ${settingsItemControl()}
            <label class="toggle-switch">
              <input type="checkbox" data-tile-action="visible" ${tl.hidden ? "" : "checked"} />
              <span class="toggle-slider"></span>
            </label>
          </div>`)}
      </div>`;
  }
  else {
    listHtml = `<div class="assist-tile-hint">${t("settings.assistTilesSelectHint")}</div>`;
  } // Preview board —3×3 per page, paginated exactly like the home screen.
  // Hidden tiles stay on their slot, greyed out (they only vanish from the
  // real home board) so they can be re-enabled from here.
  const { placed, pages } = layoutHomeTiles(cfg, {
    includeHidden: true
  });
  const pageCount = Math.max(1, pages);
  this._tilePage = Math.min(Math.max(0, this._tilePage), pageCount - 1);
  const pSel = placed.filter((p: any) => p.page === this._tilePage);
  const mainCell = (p: {
    r: number;
    c: number;
  }) => p.r * 3 + p.c;
  const occupied = new Set<number>(pSel.flatMap((p: any) => this._spanCells(p.r, p.c, p.w, p.h)));
  const tileBtn = (p: (typeof pSel)[number]) => {
    const idx = cfg.indexOf(p.tile);
    const active = cfg[idx]?.id === this._activeTileId ? " assist-tile--active" : "";
    const hiddenCls = p.tile.hidden ? " assist-tile--hidden" : "";
    return `      <button type="button" class="si-grid-tile assist-tile${active}${hiddenCls}" draggable="true" data-idx="${idx}" data-cell="${mainCell(p)}" data-w="${p.w}" data-h="${p.h}"
        style="grid-area:${p.r + 1} / ${p.c + 1} / span ${p.h} / span ${p.w}">
        <i data-lucide="${this.esc(p.tile.icon)}" class="lucide si-grid-icon"></i>
        <span class="si-grid-label">${this.esc(p.tile.label || p.tile.id)}</span>
      </button>`;
  };
  const tilesHtml = pSel.map((p: any) => tileBtn(p)).join("")
    + [0, 1, 2, 3, 4, 5, 6, 7, 8]
      .filter((i) => !occupied.has(i))
      .map((i) => `<div class="si-grid-empty assist-drop" data-cell="${i}" style="grid-area:${Math.floor(i / 3) + 1} / ${(i % 3) + 1}"></div>`)
      .join("");
  // Page dots —click to switch, wheel to flip, and the trailing plus is a
  // drop target that moves the dragged tile onto a brand-new page.
  const dotsHtml = `<div class="assist-page-dots" id="assist-page-dots">${Array.from({
    length: pageCount
  }, (_, i) => `<button type="button" class="assist-page-dot${i === this._tilePage ? " assist-page-dot--on" : ""}" data-page="${i}"></button>`).join("")}
    <button type="button" class="assist-page-dot assist-page-dot--new" data-page="${pageCount}" data-tooltip="${t("settings.assistPageNew")}">${lucideIcon("plus")}</button>
  </div>`;
  return `      <div class="settings-section-title">
        ${lucideIcon("layout-dashboard", "lucide section-title-icon")} ${t("settings.assistTilesTitle")}
        <button class="btn-icon flex-spacer" id="assist-tiles-add" data-tooltip="${t("settings.assistTileAdd")}">${lucideIcon("plus")}</button>
        <button class="btn-icon" id="assist-tiles-reset" data-tooltip="${t("settings.assistTileReset")}">${lucideIcon("rotate-ccw")}</button>
      </div>
      <div class="model-manage-desc">${t("settings.assistTilesDesc")}</div>
      <div class="assist-board-wrap">
        <div class="si-grid si-grid--free assist-board" id="assist-board">${tilesHtml}</div>
        ${dotsHtml}
      </div>
      ${listHtml}`;
}
/**
 * Wire the tile manager: header actions, the drag-and-drop preview board
 * (HTML5 drag to move / swap, hover-corner + drag to resize with a live
 * preview, click to select) and the selected tile's editor card. Called
 * again after every structural rebuild.
 */
export function _bindAssistTilesControlsImpl(this: any, overlay: HTMLElement): void {
  const persist = () => {
    if (this._tileCfg) this.saveSetting("assist_tiles", serializeAssistTiles(this._tileCfg));
  };
  const repaint = () => {
    // Rebuild the whole editor body (the section title included, so the
    // add / reset buttons stay wired through one path).
    const editorBody = overlay.querySelector(".dialog-body") as HTMLElement | null;
    if (editorBody) editorBody.innerHTML = this._renderAssistTilesBody();
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({
        root: overlay
      });
    }
    this._bindAssistTilesControls(overlay);
    this._keepPanelEditorClean(overlay);
  };
  // Header actions
  overlay.querySelector("#assist-tiles-add")?.addEventListener("click", () => {
    if (!this._tileCfg) return;
    const tile: AssistTileCfg = {
      id: `custom-${Date.now().toString(36)}`,
      icon: "files",
      label: t("settings.assistTileNewName"),
      size: "s",
    };
    this._tileCfg.push(tile);
    this._activeTileId = tile.id;
    persist();
    // Jump the preview to the page the new tile landed on (auto-packing may
    // open a later page when the current ones are full).
    const { placed } = layoutHomeTiles(this._tileCfg, {
      includeHidden: true
    });
    const at = placed.find((p: any) => p.tile === tile);
    if (at) this._tilePage = at.page;
    repaint();
  });
  overlay.querySelector("#assist-tiles-reset")?.addEventListener("click", async () => {
    // "Reset to defaults" destroys the whole layout (custom tiles included), so ask
    // before acting. It belongs to this settings panel, so the confirmation is
    // docked in the content area above the panel editor instead of covering
    // the whole app. Nothing is restored until the user confirms.
    const ok = await Dialog.confirm(
      t("settings.assistTileResetConfirmTitle"),
      t("settings.assistTileResetConfirmDesc"),
      { priority: "high" },
    );
    if (!ok) return;
    this._tileCfg = defaultHomeTiles();
    this._activeTileId = null;
    this._tilePage = 0;
    persist();
    repaint();
  });
  // ---- Preview board ----
  // Index (within _tileCfg) of the tile currently dragged —shared by the
  // board and the page-dot strip below it (dropping on a dot moves the
  // tile to that page).
  let dragIdx = -1;
  const board = overlay.querySelector("#assist-board") as HTMLElement | null;
  if (board) {
    board.querySelectorAll<HTMLElement>(".assist-tile").forEach((el) => {
      const idx = parseInt(el.dataset.idx || "-1", 10);
      // Click a tile to select it for editing (its row appears below);
      // clicking the active tile again deselects it and collapses the form.
      el.addEventListener("click", () => {
        const id = this._tileCfg?.[idx]?.id ?? null;
        const next = id === this._activeTileId ? null : id;
        if (next !== this._activeTileId) {
          this._activeTileId = next;
          repaint();
        }
      });
      // HTML5 drag to move / swap — shared floating ghost + drop plate.
      el.addEventListener("dragstart", (e: DragEvent) => {
        dragIdx = idx;
        if (e.dataTransfer) {
          e.dataTransfer.setData("text/plain", String(dragIdx));
          e.dataTransfer.effectAllowed = "move";
        }
        beginHtml5DragVisual(e, el, { kind: "tile" });
      });
      el.addEventListener("dragend", () => {
        this._clearBoardHover(board);
        overlay.querySelectorAll(".assist-page-dot.ea-drop-target").forEach((dot: Element) => dot.classList.remove("ea-drop-target"));
        dragIdx = -1;
      });
      // Window-style resize without visible handles: hovering near a tile
      // corner switches the cursor to the diagonal resize arrow, hovering
      // along an edge switches to the straight arrow, and dragging from
      // there reshapes the tile live —corners resize both axes (opposite
      // corner anchored), edges resize a single axis (1×3, 3×1, 2×1, ...),
      // always grid-locked.  The grabbed side follows the pointer while the
      // opposite side stays anchored; the tile itself is the only preview
      // (no dashed ghost outlines).
      type ResizeHandle = "tl" | "tr" | "bl" | "br" | "n" | "s" | "e" | "w";
      const handleAt = (ev: PointerEvent): ResizeHandle | null => {
        const rect = el.getBoundingClientRect();
        const x = ev.clientX - rect.left;
        const y = ev.clientY - rect.top;
        const z = Math.min(20, Math.max(12, rect.width * 0.22));
        const left = x <= z;
        const right = x >= rect.width - z;
        const top = y <= z;
        const bottom = y >= rect.height - z;
        // Corners win over edges so the diagonal gesture stays stable.
        if (left && top) return "tl";
        if (right && top) return "tr";
        if (left && bottom) return "bl";
        if (right && bottom) return "br";
        // Edge strips: single-axis resize along each side.
        if (top) return "n";
        if (bottom) return "s";
        if (left) return "w";
        if (right) return "e";
        return null;
      };
      const RESIZE_CURSORS: Record<ResizeHandle, string> = {
        tl: "nwse-resize",
        br: "nwse-resize",
        tr: "nesw-resize",
        bl: "nesw-resize",
        n: "ns-resize",
        s: "ns-resize",
        e: "ew-resize",
        w: "ew-resize",
      };
      let resizing = false;
      el.addEventListener("pointermove", (ev: PointerEvent) => {
        if (resizing || dragIdx >= 0) return;
        const handle = handleAt(ev);
        el.style.cursor = handle ? RESIZE_CURSORS[handle] : "";
      });
      el.addEventListener("pointerleave", () => {
        if (!resizing) el.style.cursor = "";
      });
      el.addEventListener("pointerdown", (ev: PointerEvent) => {
        const handle = handleAt(ev);
        if (!handle || dragIdx >= 0) return;
        const cell0 = parseInt(el.dataset.cell || "-1", 10);
        if (cell0 < 0) return;
        ev.preventDefault();
        ev.stopPropagation();
        el.draggable = false;
        // keep the resize drag from starting a tile move
        resizing = true;
        el.classList.add("ea-resizing");
        const origArea = el.style.gridArea;
        const r0 = Math.floor(cell0 / 3);
        const c0 = cell0 % 3;
        const w0 = parseInt(el.dataset.w || "1", 10) || 1;
        const h0 = parseInt(el.dataset.h || "1", 10) || 1;
        // Anchor = the tile side opposite the grabbed one; the block
        // grows / shrinks between the pointer and this fixed side.  Edge
        // handles anchor the two sides they do not move.
        const grabsTop = handle === "tl" || handle === "tr" || handle === "n";
        const grabsLeft = handle === "tl" || handle === "bl" || handle === "w";
        const ar = grabsTop ? r0 + h0 - 1 : r0;
        const ac = grabsLeft ? c0 + w0 - 1 : c0;
        let target: {
          r: number;
          c: number;
          w: number;
          h: number;
        } | null = null;
        const move = (me: PointerEvent) => {
          // Clamp the pointer into the board so dragging past the edge
          // extends the block to its maximum instead of cancelling.
          const rect = board!.getBoundingClientRect();
          const pc = Math.min(2, Math.max(0, Math.floor(((me.clientX - rect.left) / rect.width) * 3)));
          const pr = Math.min(2, Math.max(0, Math.floor(((me.clientY - rect.top) / rect.height) * 3)));
          const shape = this._resizeShape(handle, r0, c0, w0, h0, ar, ac, pr, pc);
          if (shape && this._tileFits(idx, shape.r, shape.c, shape.w, shape.h)) {
            target = shape;
            el.style.gridArea = `${shape.r + 1} / ${shape.c + 1} / span ${shape.h} / span ${shape.w}`;
          }
          else {
            target = null;
            el.style.gridArea = origArea;
          }
        };
        const finish = () => {
          window.removeEventListener("pointermove", move);
          window.removeEventListener("pointerup", finish);
          window.removeEventListener("pointercancel", finish);
          resizing = false;
          el.draggable = true;
          el.style.cursor = "";
          el.classList.remove("ea-resizing");
          if (target && this._applyResizeShape(idx, target)) {
            persist();
            repaint();
          }
          else {
            el.style.gridArea = origArea;
          }
        };
        window.addEventListener("pointermove", move);
        window.addEventListener("pointerup", finish);
        window.addEventListener("pointercancel", finish);
      });
    });
    board.addEventListener("dragover", (e: DragEvent) => {
      if (dragIdx < 0) return;
      e.preventDefault();
      if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
      this._highlightBoardCell(board, e);
    });
    board.addEventListener("dragleave", (e: DragEvent) => {
      if ((e.target as HTMLElement) === board) this._clearBoardHover(board);
    });
    board.addEventListener("drop", (e: DragEvent) => {
      e.preventDefault();
      this._clearBoardHover(board);
      if (dragIdx < 0) return;
      const cell = this._boardCellAt(board, e.clientX, e.clientY);
      if (cell < 0) {
        dragIdx = -1;
        finishDragVisual(null);
        return;
      }
      const cellEl = board.querySelector<HTMLElement>(`[data-cell="${cell}"]`);
      const settleRect = cellEl ? cellEl.getBoundingClientRect() : null;
      const applied = this._applyBoardDrop(dragIdx, cell);
      dragIdx = -1;
      finishDragVisual(settleRect);
      if (applied) {
        // The drop only mutates the working copy (and persists it); the
        // manager board itself must be rebuilt here, or the tile keeps its
        // old grid-area and visually snaps back to where it came from.
        repaint();
      }
      else {
        showToast(t("settings.assistBoardNoFit"), "", "info");
      }
    });
  } // ---- Page dots (multi-page boards) ----
  const dots = overlay.querySelector("#assist-page-dots") as HTMLElement | null;
  if (dots) {
    const existingDots = Array.from(dots.querySelectorAll<HTMLButtonElement>(".assist-page-dot:not(.assist-page-dot--new)"));
    const dropOnDot = (dot: HTMLElement) => {
      if (dragIdx < 0) return;
      const page = parseInt(dot.dataset.page || "0", 10);
      const settleRect = dot.getBoundingClientRect();
      const applied = this._applyBoardPageMove(dragIdx, page);
      dragIdx = -1;
      finishDragVisual(settleRect);
      if (!applied) showToast(t("settings.assistBoardNoFit"), "", "info");
      repaint();
    };
    for (const dot of existingDots) {
      dot.addEventListener("click", () => {
        this._tilePage = parseInt(dot.dataset.page || "0", 10);
        repaint();
      });
      dot.addEventListener("dragover", (e: DragEvent) => {
        if (dragIdx < 0) return;
        e.preventDefault();
        if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
        dot.classList.add("ea-drop-target");
      });
      dot.addEventListener("dragleave", () => dot.classList.remove("ea-drop-target"));
      dot.addEventListener("drop", (e: DragEvent) => {
        e.preventDefault();
        dot.classList.remove("ea-drop-target");
        dropOnDot(dot);
      });
    } // The trailing plus: dropping a tile onto it moves that tile to a
    // brand-new page; clicking immediately creates one —empty or not, the
    // page is persisted as a real page anchor so it survives restarts.
    const newDot = dots.querySelector<HTMLElement>(".assist-page-dot--new");
    if (newDot) {
      newDot.addEventListener("click", () => {
        if (!this._tileCfg) return;
        const page = parseInt(newDot.dataset.page || "0", 10);
        const anchor: AssistTileCfg = {
          id: `page-${Date.now().toString(36)}`,
          icon: "layout-dashboard",
          label: "",
          size: "s",
          page,
          anchor: true,
        };
        this._tileCfg.push(anchor);
        this._tilePage = page;
        persist();
        repaint();
      });
      newDot.addEventListener("dragover", (e: DragEvent) => {
        if (dragIdx < 0) return;
        e.preventDefault();
        if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
        newDot.classList.add("ea-drop-target");
      });
      newDot.addEventListener("dragleave", () => newDot.classList.remove("ea-drop-target"));
      newDot.addEventListener("drop", (e: DragEvent) => {
        e.preventDefault();
        newDot.classList.remove("ea-drop-target");
        // Reuse a trailing empty page instead of stacking another one: the
        // plus means "onto a fresh page", and an existing empty one counts.
        if (dragIdx >= 0 && this._tileCfg) {
          const { placed, pages } = layoutHomeTiles(this._tileCfg, {
            includeHidden: true
          });
          const last = Math.max(0, pages - 1);
          if (placed.every((p: any) => p.page !== last)) newDot.dataset.page = String(last);
        }
        dropOnDot(newDot);
      });
    } // Wheel over the dot strip flips pages —the same rule as the home
    // board's pager.
    dots.addEventListener("wheel", (e: WheelEvent) => {
      e.preventDefault();
      const last = Math.max(0, existingDots.length - 1);
      const next = Math.min(last, Math.max(0, this._tilePage + (e.deltaY > 0 ? 1 : -1)));
      if (next !== this._tilePage) {
        this._tilePage = next;
        repaint();
      }
    }, {
      passive: false
    });
  } // ---- Selected tile's editor card ----
  overlay.querySelectorAll<HTMLElement>(".assist-tile-editor").forEach((card) => {
    const idx = parseInt(card.dataset.idx || "-1", 10);
    if (idx < 0 || !this._tileCfg || idx >= this._tileCfg.length) return;
    // Name: persist per keystroke and mirror the text onto the board tile
    // and the card head without a repaint (a repaint would drop focus).
    card.querySelector<HTMLInputElement>('[data-tile-action="label"]')?.addEventListener("input", () => {
      if (!this._tileCfg || !this._tileCfg[idx]) return;
      const value = card.querySelector<HTMLInputElement>('[data-tile-action="label"]')!.value;
      const tile = this._tileCfg[idx];
      tile.label = value;
      // A built-in tile left empty or typed back to its shipped name is
      // "default" again, so it keeps following the active locale.
      if (DEFAULT_TILE_IDS.includes(tile.id)) {
        tile.defLabel = value.trim() === "" || isBuiltinTileDefaultLabel(tile.id, value);
      }
      persist();
      const shown = tile.defLabel ? defaultHomeTiles().find((d) => d.id === tile.id)?.label ?? value : value || tile.id;
      if (board) {
        const tileLabel = board.querySelector<HTMLElement>(`.assist-tile[data-idx="${idx}"] .si-grid-label`);
        if (tileLabel) tileLabel.textContent = shown;
      }
      const head = card.querySelector<HTMLElement>(".assist-tile-editor-name");
      if (head) head.textContent = shown;
    });
    // Icon: click-to-pick grid.
    card.querySelectorAll<HTMLElement>(".assist-icon-cell").forEach((cell) => {
      cell.addEventListener("click", () => {
        if (!this._tileCfg || !this._tileCfg[idx]) return;
        const tile = this._tileCfg[idx];
        const picked = cell.dataset.icon || tile.icon;
        tile.icon = picked;
        // A built-in tile back on its shipped glyph is "default" again, so
        // it keeps following the shipped icon set like its label follows locale.
        if (DEFAULT_TILE_IDS.includes(tile.id)) {
          tile.defIcon = isBuiltinTileDefaultIcon(tile.id, picked);
        }
        persist();
        repaint();
      });
    });
    // Visibility on the home board.
    card.querySelector<HTMLInputElement>('[data-tile-action="visible"]')?.addEventListener("change", () => {
      if (!this._tileCfg || !this._tileCfg[idx]) return;
      this._tileCfg[idx].hidden = !card.querySelector<HTMLInputElement>('[data-tile-action="visible"]')!.checked;
      persist();
      repaint();
    });
    // Launch binding (custom tiles only): the action kind swaps the target
    // row below it; the target itself is saved on change.
    bindDropdownImpl("assist-tile-action-dd", (val: string) => {
      if (!this._tileCfg || !this._tileCfg[idx]) return;
      if (this._tileCfg[idx].id !== this._activeTileId) return;
      this._tileCfg[idx].action = val === "url" || val === "plugin" || val === "command" ? val : undefined;
      this._tileCfg[idx].target = undefined;
      persist();
      repaint();
    });
    card.querySelector<HTMLInputElement>('[data-tile-action="target-url"]')?.addEventListener("change", () => {
      if (!this._tileCfg || !this._tileCfg[idx]) return;
      const v = card.querySelector<HTMLInputElement>('[data-tile-action="target-url"]')!.value.trim();
      this._tileCfg[idx].target = v !== "" ? v : undefined;
      persist();
    });
    card.querySelector<HTMLTextAreaElement>('[data-tile-action="target-command"]')?.addEventListener("change", () => {
      if (!this._tileCfg || !this._tileCfg[idx]) return;
      const v = card.querySelector<HTMLTextAreaElement>('[data-tile-action="target-command"]')!.value.trim();
      this._tileCfg[idx].target = v !== "" ? v : undefined;
      persist();
    });
    bindDropdownImpl("assist-tile-plugin-dd", (val: string) => {
      if (!this._tileCfg || !this._tileCfg[idx]) return;
      if (this._tileCfg[idx].id !== this._activeTileId) return;
      this._tileCfg[idx].action = "plugin";
      this._tileCfg[idx].target = val || undefined;
      persist();
    });
    // Delete (custom tiles only).
    card.querySelector<HTMLButtonElement>('[data-tile-action="delete"]')?.addEventListener("click", () => {
      if (!this._tileCfg) return;
      if (this._tileCfg[idx]?.id === this._activeTileId) this._activeTileId = null;
      this._tileCfg.splice(idx, 1);
      persist();
      repaint();
    });
  });
}
/**
 * Cell index (0..8) under the pointer on the preview board, or -1.
 */
export function _boardCellAtImpl(this: any, board: HTMLElement, x: number, y: number): number {
  const rect = board.getBoundingClientRect();
  const col = Math.floor(((x - rect.left) / rect.width) * 3);
  const row = Math.floor(((y - rect.top) / rect.height) * 3);
  if (col < 0 || col > 2 || row < 0 || row > 2) return -1;
  return row * 3 + col;
}
/**
 * Highlight whichever cell (tile main cell or empty slot) sits under the
 * dragged tile.
 */
export function _highlightBoardCellImpl(this: any, board: HTMLElement, e: DragEvent): void {
  this._clearBoardHover(board);
  const cell = this._boardCellAt(board, e.clientX, e.clientY);
  if (cell < 0) return;
  board.querySelector<HTMLElement>(`[data-cell="${cell}"]`)?.classList.add("ea-drop-target");
}
/**
 * Clear the drop-hover highlight from every cell of the preview board.
 */
export function _clearBoardHoverImpl(this: any, board: HTMLElement): void {
  board.querySelectorAll(".ea-drop-target").forEach((el: Element) => el.classList.remove("ea-drop-target"));
}
/**
 * Pin every placed tile (hidden ones included —the manager lays them out
 * greyed out) to the page and main cell it currently occupies, so a later
 * layout run can never reshuffle tiles the user did not touch. Call it
 * BEFORE mutating the dragged / resized tile, so the pin records where
 * everything else already sits —later pages included, so a freed earlier
 * page no longer pulls overflow tiles back.
 */
export function _pinTileCellsImpl(this: any): void {
  const cfg = this._tileCfg;
  if (!cfg) return;
  const { placed } = layoutHomeTiles(cfg, {
    includeHidden: true
  });
  for (const p of placed) {
    p.tile.page = p.page;
    p.tile.cell = p.r * 3 + p.c;
  }
}
/**
 * Move a tile to another preview page (`targetPage` may be one past the
 * last page = brand-new page). The tile lands on the first free spot of
 * the target page; returns false (data untouched) when that page has no
 * room for its shape. Dropping on the tile's own page is a silent no-op.
 */
export function _applyBoardPageMoveImpl(this: any, srcIdx: number, targetPage: number): boolean {
  const cfg = this._tileCfg;
  if (!cfg || srcIdx < 0 || srcIdx >= cfg.length) return false;
  if (!Number.isInteger(targetPage) || targetPage < 0) return false;
  const src = cfg[srcIdx];
  const { placed } = layoutHomeTiles(cfg, {
    includeHidden: true
  });
  const srcPlaced = placed.find((p: any) => p.tile === src);
  if (!srcPlaced || srcPlaced.page === targetPage) return true;
  // Anchor pages carry no placed tile, so the reach check must count them
  // too —otherwise dragging onto a trailing anchor page reads as a skip.
  const maxPage = Math.max(
    placed.reduce((m: number, p: any) => Math.max(m, p.page), 0),
    ...cfg.filter((t: any) => t.anchor).map((t: any) => Math.max(0, Math.floor(t.page ?? 0))),
  );
  if (targetPage > maxPage + 1) return false;
  // no empty-page skipping
  const occupied = new Set<number>(
    placed.filter((p: any) => p.page === targetPage).flatMap((p: any) => this._spanCells(p.r, p.c, p.w, p.h)),
  );
  let at = -1;
  for (let i = 0; i < 9 && at === -1; i++) {
    const r = Math.floor(i / 3);
    const c = i % 3;
    if (r + srcPlaced.h > 3 || c + srcPlaced.w > 3) continue;
    if (this._spanCells(r, c, srcPlaced.w, srcPlaced.h).every((ix: number) => !occupied.has(ix)))
      at = i;
  }
  if (at === -1) return false;
  // Pin everyone at their current page + cell BEFORE the move (same
  // reasoning as _applyBoardDrop: a config that never stored explicit
  // cells can have its array order differ from the visual layout).
  this._pinTileCells();
  src.page = targetPage;
  src.cell = at;
  this.saveSetting("assist_tiles", serializeAssistTiles(cfg));
  this._tilePage = targetPage;
  return true;
}
/**
 * Drop a dragged tile onto cell `cell` of the preview page currently
 * shown. Returns false (data untouched) when the move cannot fit.
 * Landing on another tile swaps their main cells —only when both
 * tiles keep their own shape inside the grid and clear of every other
 * tile; landing on an empty cell claims it with the tile's own shape.
 */
export function _applyBoardDropImpl(this: any, srcIdx: number, cell: number): boolean {
  const cfg = this._tileCfg;
  if (!cfg || srcIdx < 0 || srcIdx >= cfg.length) return true;
  const src = cfg[srcIdx];
  const pg = Math.max(0, this._tilePage);
  const { placed } = layoutHomeTiles(cfg, {
    includeHidden: true
  });
  const onPg = placed.filter((p: any) => p.page === pg);
  const srcPlaced = onPg.find((p: any) => p.tile === src);
  const covered = onPg.find((p: any) => this._spanCells(p.r, p.c, p.w, p.h).includes(cell));
  const occupied = new Set<number>(
    onPg.filter((p: any) => p.tile !== src).flatMap((p: any) => this._spanCells(p.r, p.c, p.w, p.h)),
  );
  if (!covered || covered.tile === src) {
    // Landing on an empty cell (or on itself).
    const w = srcPlaced?.w ?? 1;
    const h = srcPlaced?.h ?? 1;
    const r = Math.floor(cell / 3);
    const c = cell % 3;
    if (r + h > 3 || c + w > 3) return false;
    if (!this._spanCells(r, c, w, h).every((ix: number) => !occupied.has(ix))) return false;
    // Pin everyone else at their current spot FIRST: when a config never
    // stored explicit cells the array order can differ from the visual
    // layout, and pinning after the move would reshuffle them.
    this._pinTileCells();
    src.page = pg;
    src.cell = cell;
    this.saveSetting("assist_tiles", serializeAssistTiles(cfg));
    return true;
  } // Landing on another tile: swap main cells, validating both sides —an
  // illegal swap would write a pin that cannot be honored and reshuffle
  // untouched tiles on the next layout run.
  const dst = covered.tile;
  const srcCell = src.cell ?? (srcPlaced ? srcPlaced.r * 3 + srcPlaced.c : undefined);
  const dstCell = dst.cell ?? covered.r * 3 + covered.c;
  if (srcCell == null || dstCell == null) return false;
  const others = new Set<number>(
    onPg.filter((p: any) => p.tile !== src && p.tile !== dst).flatMap((p: any) => this._spanCells(p.r, p.c, p.w, p.h)),
  );
  const srcAtDst = {
    r: Math.floor(dstCell / 3), c: dstCell % 3, w: srcPlaced?.w ?? 1, h: srcPlaced?.h ?? 1
  };
  const dstAtSrc = {
    r: Math.floor(srcCell / 3), c: srcCell % 3, w: covered.w, h: covered.h
  };
  if (srcAtDst.r + srcAtDst.h > 3 || srcAtDst.c + srcAtDst.w > 3) return false;
  if (dstAtSrc.r + dstAtSrc.h > 3 || dstAtSrc.c + dstAtSrc.w > 3) return false;
  const aCells = this._spanCells(srcAtDst.r, srcAtDst.c, srcAtDst.w, srcAtDst.h);
  const bCells = this._spanCells(dstAtSrc.r, dstAtSrc.c, dstAtSrc.w, dstAtSrc.h);
  if (aCells.some((ix: number) => others.has(ix) || bCells.includes(ix))) return false;
  if (bCells.some((ix: number) => others.has(ix))) return false;
  this._pinTileCells();
  src.page = pg;
  dst.page = pg;
  src.cell = dstCell;
  dst.cell = srcCell;
  this.saveSetting("assist_tiles", serializeAssistTiles(cfg));
  return true;
}
/**
 * Shape (top-left cell + spans) of the block when the grabbed tile side
 * follows the pointer cell (pr, pc). Corner handles resize both axes with
 * the opposite corner anchored at (ar, ac); edge handles ("n"/"s"/"e"/"w")
 * resize a single axis and keep the other dimension at its original
 * (r0, c0, w0, h0) block. Spans clamp to 1..3 (the board edge).
 */
export function _resizeShapeImpl(
  this: any,
  handle: "tl" | "tr" | "bl" | "br" | "n" | "s" | "e" | "w",
  r0: number, c0: number, w0: number, h0: number, ar: number, ac: number, pr: number, pc: number,
): {
  r: number;
  c: number;
  w: number;
  h: number;
} {
  // Spans may reach the board edge (3) in either dimension —the anchor
  // fixes the opposite side, the pointer drags the grabbed one.  Overlap
  // is rejected by the live fit check, not by an arbitrary size cap.
  const grabsTop = handle === "tl" || handle === "tr" || handle === "n";
  const grabsLeft = handle === "tl" || handle === "bl" || handle === "w";
  const movesW = handle !== "n" && handle !== "s";
  const movesH = handle !== "e" && handle !== "w";
  let w = w0;
  let h = h0;
  if (movesW) {
    const wMax = grabsLeft ? ac + 1 : 3 - ac;
    const rawW = grabsLeft ? ac - pc + 1 : pc - ac + 1;
    w = Math.min(wMax, Math.max(1, rawW));
  }
  if (movesH) {
    const hMax = grabsTop ? ar + 1 : 3 - ar;
    const rawH = grabsTop ? ar - pr + 1 : pr - ar + 1;
    h = Math.min(hMax, Math.max(1, rawH));
  }
  return {
    r: movesH ? (grabsTop ? ar - h + 1 : ar) : r0,
    c: movesW ? (grabsLeft ? ac - w + 1 : ac) : c0,
    w,
    h,
  };
}
/**
 * Grid cells (page-0 indices) covered by a block with its top-left at
 * (r, c) and spans (w, h).
 */
export function _spanCellsImpl(this: any, r: number, c: number, w: number, h: number): number[] {
  const out: number[] = [];
  for (let i = 0; i < h; i++) {
    for (let j = 0; j < w; j++)
      out.push((r + i) * 3 + (c + j));
  }
  return out;
}
/**
 * Whether a block with its top-left at (r, c) and spans (w, h) can host
 * tile `idx`: inside the 3×3 grid, with no other tile of the preview page
 * currently shown overlapping the block.
 */
export function _tileFitsImpl(this: any, idx: number, r: number, c: number, w: number, h: number): boolean {
  const cfg = this._tileCfg;
  if (!cfg || idx < 0 || idx >= cfg.length) return false;
  if (r < 0 || c < 0 || r + h > 3 || c + w > 3) return false;
  const tl = cfg[idx];
  const pg = Math.max(0, this._tilePage);
  const { placed } = layoutHomeTiles(cfg, {
    includeHidden: true
  });
  const occupied = new Set<number>(
    placed.filter((x: any) => x.tile !== tl && x.page === pg).flatMap((x: any) => this._spanCells(x.r, x.c, x.w, x.h)),
  );
  return this._spanCells(r, c, w, h).every((ix: number) => !occupied.has(ix));
}
/**
 * Commit a handle-drag resize (corner or edge): the tile takes the
 * dragged shape. The size code derives from the spans (2×1 →"w",
 * 1×2 →"h", 2×2 →"m", else "s"). Returns false (data untouched) when
 * the shape cannot fit.
 */
export function _applyResizeShapeImpl(this: any, idx: number, shape: {
  r: number;
  c: number;
  w: number;
  h: number;
}): boolean {
  const cfg = this._tileCfg;
  if (!cfg || idx < 0 || idx >= cfg.length) return false;
  if (!this._tileFits(idx, shape.r, shape.c, shape.w, shape.h)) return false;
  // Pin everyone else at their current spot before reshaping this tile
  // (same reasoning as in _applyBoardDrop).  The exact spans are stored
  // explicitly —any rectangle up to 3×3 is a legal shape; the coarse
  // `size` bucket is only refreshed when the shape still matches one.
  this._pinTileCells();
  cfg[idx].page = Math.max(0, this._tilePage);
  cfg[idx].w = shape.w;
  cfg[idx].h = shape.h;
  cfg[idx].size =
    shape.w === 2 && shape.h === 2 ? "m"
    : shape.w === 2 ? "w"
    : shape.h === 2 ? "h"
    : shape.w === 1 && shape.h === 1 ? "s"
    : cfg[idx].size;
  cfg[idx].cell = shape.r * 3 + shape.c;
  return true;
}
/**
 * Markup for one boolean toggle row: title + description on the left, an
 * on/off switch on the right. `value` falls back to `def` when undefined.
 */
export function _assistToggleRowImpl(
  this: any, id: string, titleKey: string, descKey: string, value: unknown, def: boolean,
): string {
  const on = value === undefined ? def : isEnabled(value);
  return `        ${settingsItemRow(settingsItemInfo(`${t(titleKey)}`, `${t(descKey)}`), `          ${settingsItemControl()}
            <label class="toggle-switch">
              <input type="checkbox" id="${id}" ${on ? "checked" : ""} />
              <span class="toggle-slider"></span>
            </label>
          </div>`)}`;
}
/**
 * Markup for one numeric row: title + description on the left, a bounded
 * number input (min / max / step) on the right. `step` defaults to `1`.
 */
export function _assistNumberRowImpl(
  this: any, id: string, titleKey: string, descKey: string, value: number, min: number, max: number, step = 1,
): string {
  return `        ${settingsItemRow(settingsItemInfo(`${t(titleKey)}`, `${t(descKey)}`), `          ${settingsItemControl()}
            <input type="number" id="${id}" class="settings-text-input" min="${min}" max="${max}" step="${step}" value="${value}" />
          </div>`)}`;
}
/**
 * A "pick one" row for the assist cards. `renderDropdown` only returns
 * markup -- the callback is wired by `bindDropdown` once the node is in the
 * document -- so the caller collects `(id, key)` pairs and binds them after
 * the card mounts.
 */
export function _assistDropdownRowImpl(
  this: any, id: string, titleKey: string, descKey: string, options: DropdownOption[], current: string,
): string {
  return `        ${settingsItemRow(settingsItemInfo(`${t(titleKey)}`, `${t(descKey)}`), `          ${settingsItemControl()}
            ${this.renderDropdown(id, options, current, () => {})}
          </div>`)}`;
}
/**
 * A free-text row. Commits on every keystroke (the caller wires `input`),
 * because these cards are instant-save -- there is no Save to press.
 */
export function _assistTextRowImpl(this: any, id: string, titleKey: string, descKey: string, value: string): string {
  return `        ${settingsItemRow(settingsItemInfo(`${t(titleKey)}`, `${t(descKey)}`), `          ${settingsItemControl("", " settings-path-control")}
            <input type="text" id="${id}" class="settings-text-input" value="${this.esc(value)}" spellcheck="false" />
          </div>`)}`;
}
/**
 * A read-only path row with a folder picker. The value is a filesystem
 * path a user picks rather than types, so the field is never editable and
 * only the button can write it. The box renders a "none" placeholder until
 * a folder has been picked (the caller resolves the effective OS default
 * into it asynchronously —see the browser download-dir binding).
 */
export function _assistPathRowImpl(this: any, id: string, titleKey: string, descKey: string, value: string): string {
  const empty = value === "default" || value === "";
  return `        ${settingsItemRow(settingsItemInfo(`${t(titleKey)}`, `${t(descKey)}`), `          ${settingsItemControl("", " settings-path-control")}
            <div class="settings-path-value" id="${id}" data-empty="${empty ? "1" : "0"}"${empty ? "" : ` title="${this.esc(value)}"`}>
              <span class="settings-path-text">${this.esc(empty ? t("settings.optNone") : value)}</span>
            </div>
            <button class="btn-icon" id="${id}-pick" data-tooltip="${t("settings.chooseFolder")}">${lucideIcon("folder-open")}</button>
          </div>`)}`;
}
/**
 * Wires the terminal / editor / review rows inside an assist editor card.
 * Each control writes one `EncreConfig` field through the shared
 * {@link saveSetting} path, so they persist alongside every other UI
 * setting and are picked up by the session panels on their next open.
 */
export function _bindAssistPanelControlsImpl(this: any, root: HTMLElement): void {
  const toggles: Array<[
    string,
    string
  ]> = [
    ["terminal-cursor-blink", "terminal_cursor_blink"],
    ["terminal-bold-bright", "terminal_bold_bright"],
    ["terminal-copy-on-select", "terminal_copy_on_select"],
    ["terminal-convert-eol", "terminal_convert_eol"],
    ["editor-word-wrap", "editor_word_wrap"],
    ["editor-minimap", "editor_minimap"],
    ["editor-line-numbers", "editor_line_numbers"],
    ["editor-detect-indentation", "editor_detect_indentation"],
    ["editor-cursor-blink", "editor_cursor_blink"],
    ["editor-font-ligatures", "editor_font_ligatures"],
    ["editor-sticky-scroll", "editor_sticky_scroll"],
    ["editor-auto-save", "editor_auto_save"],
    ["editor-use-spaces", "editor_use_spaces"],
    ["editor-folding", "editor_folding"],
    ["editor-glyph-margin", "editor_glyph_margin"],
    ["editor-format-on-paste", "editor_format_on_paste"],
    ["editor-rulers", "editor_rulers"],
    ["review-split-view", "review_split_view"],
    ["review-collapse-unified", "review_collapse_unified"],
    ["review-word-diff", "review_word_diff"],
    ["review-hide-whitespace", "review_hide_whitespace"],
    ["review-wrap", "review_wrap"],
    ["review-full-file", "review_full_file"],
    ["browser-record-history", "browser_record_history"],
    ["browser-do-not-track", "browser_do_not_track"],
    ["browser-deny-permissions", "browser_deny_site_permissions"],
    ["browser-block-third-party-cookies", "browser_block_third_party_cookies"],
    ["browser-block-popups", "browser_block_popups"],
    ["browser-fresh-session", "browser_fresh_session"],
    ["browser-force-light", "browser_force_light_page"],
    ["browser-autosave-credentials", "browser_autosave_credentials"],
  ];
  for (const [id, key] of toggles) {
    root.querySelector<HTMLElement>(`#${id}`)?.addEventListener("change", (e: Event) => {
      this.saveSetting(key, (e.target as HTMLInputElement).checked ? "true" : "false");
    });
  } // `float` rows (line height) keep their decimals; the rest are integers.
  const numbers: Array<[
    string,
    string,
    number,
    number,
    boolean?
  ]> = [
    ["terminal-font-size", "terminal_font_size", 9, 32],
    ["terminal-line-height", "terminal_line_height", 0.8, 2, true],
    ["terminal-scrollback", "terminal_scrollback", 1000, 200000],
    ["terminal-letter-spacing", "terminal_letter_spacing", -5, 10],
    ["terminal-min-contrast", "terminal_min_contrast", 1, 21, true],
    ["editor-font-size", "editor_font_size", 9, 32],
    ["editor-wrap-column", "editor_word_wrap_column", 20, 200],
    ["review-max-lines", "review_max_lines", 200, 100000, true],
  ];
  for (const [id, key, min, max, isFloat] of numbers) {
    const el = root.querySelector<HTMLInputElement>(`#${id}`);
    if (!el) continue;
    const commit = () => {
      const parsed = isFloat ? parseFloat(el.value) : parseInt(el.value, 10);
      if (!Number.isFinite(parsed)) {
        el.value = String(
          isFloat ? _assistFloat(getState().settings[key], min) : _assistNum(getState().settings[key], min),
        );
        return;
      }
      const clamped = Math.min(max, Math.max(min, parsed));
      if (clamped !== parsed) el.value = String(clamped);
      this.saveSetting(key, String(clamped));
    };
    el.addEventListener("change", commit);
    // `change` alone waits for blur, which a +/- spinner never triggers.
    el.addEventListener("input", commit);
  } // Free-text rows commit per keystroke; an empty box falls back to the
  // documented default rather than persisting a meaningless "".
  const texts: Array<[
    string,
    string,
    string
  ]> = [
    ["terminal-word-separator", "terminal_word_separator", DEFAULT_TERM_WORD_SEPARATORS],
  ];
  for (const [id, key, fallback] of texts) {
    const el = root.querySelector<HTMLInputElement>(`#${id}`);
    if (!el) continue;
    el.addEventListener("input", () => {
      const v = el.value;
      this.saveSetting(key, v === "" ? fallback : v);
    });
  }
}
/**
 * Coerce a settings value that arrives both as a number and as a string
 * (the WS `configure` path is stringly typed) into an integer knob.
 */
export function _assistNum(value: unknown, fallback: number): number {
  const n = typeof value === "number" ? value : parseInt(String(value ?? ""), 10);
  return Number.isFinite(n) ? n : fallback;
}
/**
 * Same coercion for the fractional knobs (line height), where an integer
 * parse would silently flatten 1.3 to 1.
 */
export function _assistFloat(value: unknown, fallback: number): number {
  const n = typeof value === "number" ? value : parseFloat(String(value ?? ""));
  return Number.isFinite(n) ? n : fallback;
}
