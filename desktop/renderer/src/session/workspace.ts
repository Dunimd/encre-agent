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
 * Workspace sidebar & mode management.
 *
 * The Workspace mode reuses the normal session sidebar (#session-section) and
 * only toggles the backend session context: entering Workspace mode opens a
 * workspace (and lists its sessions via `list_sessions`, channel "workspace"),
 * exiting restores the normal session list. This module owns the mode state
 * transitions and the external entry points (tray, mode switch, keyboard
 * shortcuts). Also exposes `syncFirstNavActive` for sidebar nav state.
 */

import { getState, setActiveWorkspace, setWorkspaceMode, subscribe, removeArchivedSessionById, markSessionDeleted, clearMessages, setSessionId, setSessionState, getChannelSessions, setSessionsList } from "../core/state.js";
import { send } from "../core/ws.js";
import { setRequestedSessionId } from "../core/stream.js";
import { t, LOCALES } from "../features/i18n.js";
import { Dialog } from "../ui/dialog.js";
import { emptyState, emptyCenter, emptyTitle, emptySubSpan, loadingCenter, lucideIcon, modelEmpty, settingsCard, modelFormRow, modelFormLabel, modelTableCell, modelFormHelpButton } from "../ui/primitives.js";
import { isDataLoading } from "../core/data-load.js";
import { iconButton } from "../ui/icon-button.js";
import { renderDropdownImpl, bindDropdownImpl, type DropdownOption } from "../ui/dropdown.js";
import { permissionPickerHtml, bindPermissionPicker } from "../ui/permission_picker.js";
import { attachInputExpand } from "../ui/input-expand.js";
import { showContextMenu, hideContextMenu, renderContextMenuItems } from "../ui/context-menu.js";
import { pluginMenuSpecs } from "../features/plugin_contributions.js";
import { hideAnimated, showAnimated } from "../ui/animate.js";
import { scheduleRender } from "../core/render_scheduler.js";
import { runRenderPhase } from "../core/render_scheduler.js";
import { createPanelEditorGuard, type PanelEditorGuard } from "../ui/panel_editor.js";
import { activeContentRoot, registerSurface, unregisterSurface } from "../core/scope.js";
import { workspaceIconHtml } from "../chat/session-projection.js";
import { bindTargetModelSelection, readTargetModelSelection, readTargetModelSelectionEnabled, renderTargetModelSelection, resolveTargetModelSelectionEnabled } from "../settings/model-selection.js";
import type { WorkspaceEntry, WorkspaceConfig, SessionEntryData } from "../core/types.js";
import { TransitionGate } from "../core/transition_gate.js";

/**
 * Manages Workspace mode transitions (enter / exit / force-exit).
 */
export class Workspace {
  private isInWorkspaceMode = false;
  private _exiting = false;
  private _gate = new TransitionGate();
  private get _transitioning(): boolean {
    return this._gate.busy;
  }
  private pendingWorkspacePath = "";

  /** Public read-only access to the workspace mode flag. */
  public get isInWorkspaceModePublic(): boolean {
    return this.isInWorkspaceMode;
  }

  /** Callback fired after entering/exiting Workspace mode so the app can refresh the content area. */
  public onModeChange: (() => void) | null = null;

  constructor() {
    this.syncFirstNavActive();
    // The sidebar workspace section keeps only its header + ">" nav button;
    // the actual workspace list lives in the WorkspaceManager popup.
    // Reconcile the internal mode flag with the shared state: some entry
    // points (e.g. WorkspaceManager "new workspace" -> openFolder) send
    // open_workspace directly, and the shared workspaceMode is only flipped
    // to "workspace" when the backend's workspace_opened confirmation arrives.
    // Without this reconciliation the internal flag would stay false, which
    // broke exit() and toggleWorkspaceMode() afterwards.
    subscribe(() => {
      if (this._transitioning || this._exiting) return;
      const mode = getState().workspaceMode;
      if (mode === "workspace" && !this.isInWorkspaceMode) {
        this.isInWorkspaceMode = true;
      } else if (mode !== "workspace" && this.isInWorkspaceMode) {
        this.isInWorkspaceMode = false;
      }
    }, ["workspaceMode"]);
  }

  private esc(s: string): string {
    const el = document.createElement("span");
    el.textContent = s;
    return el.innerHTML;
  }

  /** Toggle between normal and Workspace mode. */
  private async toggleWorkspaceMode(): Promise<void> {
    if (this._transitioning) return;
    if (this.isInWorkspaceMode) {
      await this.exitWorkspaceMode();
    } else {
      await this.enterWorkspaceMode();
    }
  }

  /** Enter Workspace mode (no-op if already in it or mid-transition). */
  async enter(): Promise<void> {
    if (this._transitioning) return;
    if (!this.isInWorkspaceMode) {
      await this.enterWorkspaceMode();
    } else if (getState().workspaceMode !== "workspace") {
      // Reconcile a desync: the internal flag says we are in workspace mode
      // but the shared state was reset to normal (e.g. a late config/close
      // snapshot). Without this the tab click would silently no-op and leave
      // the user stuck in normal mode. Re-assert the mode so the seg and the
      // content agree again.
      setWorkspaceMode("workspace");
      this.onModeChange?.();
    }
  }

  /** Opens a workspace from an external entry point, such as the tray. */
  public async open(path: string): Promise<void> {
    if (!path || this._transitioning) return;
    if (document.getElementById("app")?.classList.contains("settings-mode")) {
      const leave = (window as any).__appLeaveSettings as ((action: () => void) => void) | undefined;
      if (leave) {
        leave(() => { void this.open(path); });
        return;
      }
    }
    if (!this.isInWorkspaceMode) {
      this.pendingWorkspacePath = path;
      await this.enterWorkspaceMode();
      return;
    }
    this.activate(path);
  }

  /** Public exit — used by the header mode switch to leave workspace mode. */
  async exit(): Promise<void> {
    if (this.isInWorkspaceMode && !this._transitioning) {
      await this.exitWorkspaceMode();
    }
  }

  /**
   * Force-exit workspace mode without any visual transitions.
   */
  public forceExit(): void {
    if (!this.isInWorkspaceMode) return;
    this._exiting = true;
    this.isInWorkspaceMode = false;

    const oldWs = getState().activeWorkspace;
    setActiveWorkspace("");
    setWorkspaceMode("normal");
    if (oldWs) {
      const requestId = crypto.randomUUID();
      setRequestedSessionId("", requestId);
      send({ type: "close_workspace", path: oldWs, request_id: requestId });
    } else {
      // No active workspace to close, so no backend state change happens and
      // the existing snapshot is still current — no refill needed.
    }
    this.syncFirstNavActive();
    setTimeout(() => { this._exiting = false; }, 100);
  }

  private async enterWorkspaceMode(): Promise<void> {
    if (this.isInWorkspaceMode || this._transitioning) return;
    await this._gate.run(async () => {
    this.isInWorkspaceMode = true;
    this._exiting = false;

    // Set workspace mode BEFORE sending requests so the sessions_list
    // handler's channel check (workspaceMode === "workspace") passes when the
    // response arrives.
    setWorkspaceMode("workspace");

    // Drop the outgoing (normal) session right away. onModeChange() clears
    // the DOM but then calls chat.render(), which is RAF-throttled and could
    // fire before this function finishes — re-reading the normal session's
    // messages from state and leaving them on screen until workspace_opened
    // lands. Force an immediate render here so the welcome screen shows
    // straight away. Clearing just the messages (but not the sessionId)
    // keeps the draft / channel tracking intact.
    clearMessages();
    (window as any).__chatForceRender?.();

    const workspaces = getState().workspaces;
    const activeWs = getState().activeWorkspace;
    const pendingWorkspacePath = this.pendingWorkspacePath;
    this.pendingWorkspacePath = "";
    if (pendingWorkspacePath) {
      setActiveWorkspace(pendingWorkspacePath);
      const requestId = crypto.randomUUID();
      setRequestedSessionId("", requestId);
      send({ type: "open_workspace", path: pendingWorkspacePath, request_id: requestId });
    } else if ((window as any).__pendingTrayResume) {
      // Do nothing — onSwitchSession already handles opening the correct workspace.
      // Avoid overwriting _requestedSessionRequestId set by that handler.
    } else if (!activeWs && workspaces.length > 0 && workspaces[0].path) {
      setActiveWorkspace(workspaces[0].path);
      const requestId = crypto.randomUUID();
      setRequestedSessionId("", requestId);
      send({ type: "open_workspace", path: workspaces[0].path, request_id: requestId });
    } else {
      // Already have an active workspace (or empty): no backend state change
      // happens on this path (no open_workspace is sent, so the backend does
      // not push a new snapshot), and the existing snapshot is still current
      // — it was pushed when this workspace was opened and kept fresh by
      // per-mutation broadcasts. Seed the sidebar below and render.
    }

    // Seed the sidebar with the cached Workspace sessions immediately, so the
    // list never keeps showing the previous (normal) scope's rows while the
    // async open_workspace round-trip is in flight.  The seed must be the
    // FULL workspace list (every workspace, recency-mixed) — the backend's
    // authoritative snapshot is never filtered by the active workspace, and
    // seeding a single-workspace subset made the other workspaces' rows pop
    // in later "inserted into position" instead of everything showing at
    // once.  The authoritative response replaces this in one step; identical
    // content is deduped by the list signature, so no second render.
    setSessionsList(getChannelSessions("workspace"), "workspace");

    this.syncFirstNavActive();
    this.onModeChange?.();
    });
  }

  private async exitWorkspaceMode(): Promise<void> {
    if (this._transitioning) return;
    await this._gate.run(async () => {
    this._exiting = true;
    this.isInWorkspaceMode = false;

    const oldWs = getState().activeWorkspace;
    setActiveWorkspace("");
    if (oldWs) {
      const requestId = crypto.randomUUID();
      setRequestedSessionId("", requestId);
      send({ type: "close_workspace", path: oldWs, request_id: requestId });
    }
    // No close sent and no backend state change: the existing snapshot is
    // still current (pushed at boot / on the last workspace transition and
    // kept fresh by per-mutation broadcasts), so there is nothing to refill.
    // Seed the cached normal sessions right away instead of
    // keeping the workspace's rows until the close_workspace round-trip lands.
    setSessionsList(getChannelSessions("normal"), "normal");
    this.syncFirstNavActive();
    // Symmetric to enterWorkspaceMode(): drop the outgoing workspace session's
    // messages so its conversation cannot linger while normal mode is re-entered.
    clearMessages();
    (window as any).__chatForceRender?.();
    setWorkspaceMode("normal");
    this.onModeChange?.();
    setTimeout(() => { this._exiting = false; }, 100);
    });
  }

  private syncFirstNavActive(): void {
    syncFirstNavActive();
  }

  /** Switch the active workspace (used when already in Workspace mode). */
  private activate(path: string): void {
    if (this._exiting || this._transitioning || !this.isInWorkspaceMode) return;
    if (document.getElementById("app")?.classList.contains("settings-mode")) {
      const leave = (window as any).__appLeaveSettings as ((action: () => void) => void) | undefined;
      if (leave) {
        leave(() => this.activate(path));
        return;
      }
    }
    setActiveWorkspace(path);
    // NO sessions-list seed here: the backend's workspace snapshot spans EVERY
    // workspace (it is never filtered by the active one), so switching
    // workspaces must not touch the list at all. Seeding would swap the
    // whole list for a single-workspace subset, invalidating every row and
    // replaying the sidebar fade-in — which looked like a full refresh.
    // The workspace_opened round-trip only changes the session CONTEXT
    // (messages), not the history rows.
    const requestId = crypto.randomUUID();
    setRequestedSessionId("", requestId);
    send({ type: "open_workspace", path, request_id: requestId });
  }

  /** Opens a folder picker and requests the backend to open it as a workspace. */
  async openFolder(): Promise<void> {
    const folderPath = await window.electronAPI?.pickDirectory();
    if (!folderPath) return;
    const sendOpen = () => {
      const requestId = crypto.randomUUID();
      setRequestedSessionId("", requestId);
      send({ type: "open_workspace", path: folderPath, request_id: requestId });
    };
    if (document.getElementById("app")?.classList.contains("settings-mode")) {
      const leave = (window as any).__appLeaveSettings as ((action: () => void) => void) | undefined;
      if (leave) {
        leave(sendOpen);
        return;
      }
    }
    sendOpen();
  }
}

/**
 * Marks the first visible sidebar nav item as active.
 */
export function syncFirstNavActive(): void {
  const nav = document.getElementById("sidebar-main-nav");
  if (!nav) return;
  nav.querySelectorAll(".nav-item").forEach((el) => el.classList.remove("active"));
  const first = nav.querySelector<HTMLElement>(".nav-item:not(.hidden)");
  first?.classList.add("active");
}

/** Deterministic hue from the workspace name (mirrors the backend generator). */
export function nameHue(name: string): number {
  let h = 0;
  for (let i = 0; i < name.length; i++) {
    h = (((h * 31) + name.charCodeAt(i)) | 0) >>> 0;
  }
  return h % 360;
}

/**
 * Workspace management overlay.
 *
 * A toast-overlay dialog listing all registered workspaces (real data from
 * `state.workspaces`). The header carries the "New workspace" and "Archive"
 * actions; each list item opens a right-click context menu with Settings /
 * Delete. Settings and Archive render as internal sub-views with a back
 * button, mirroring the notification panel's drill-down navigation.
 */
/** Unsaved form state captured from the settings DOM before a re-render. */
interface SettingsFormState {
  name: string;
  modelToggle: boolean;
  models: string[];
  systemPrompt: string;
  permissionMode: string;
  sandboxPosture: string;
  language: string;
  /** Icon picked in this dialog but not uploaded yet (saved with the form). */
  pendingIcon: string;
}

export class WorkspaceManager {
  private workspace: Workspace;
  private overlay: HTMLElement | null = null;
  private contextMenu: HTMLElement | null = null;
  private view: "list" | "settings" | "archive" = "list";
  private editingPath = "";
  private unsub: (() => void) | null = null;
  private wsConfigPending = new Set<string>();

  /** The workspace-settings dialog opened from the Settings panel. While it is
   *  up, background state updates repaint its body instead of the panel behind
   *  it — the same updates the dialog body needs to stay current. */
  private settingsDialog: {
    overlay: HTMLElement;
    container: HTMLElement;
    close: () => void;
    path: string;
  } | null = null;
  /** The archived-conversations dialog opened from the Settings panel — the
   *  same editor container as the workspace settings, with a back arrow and
   *  no footer. Kept in sync while it is up. */
  private archiveDialog: {
    overlay: HTMLElement;
    container: HTMLElement;
    close: () => void;
  } | null = null;
  /** Signature of the state slices the settings view renders; used to skip
   *  needless re-renders that would wipe the user's unsaved edits. */
  private settingsSig = "";
  /** Exit guard for the floating manager's in-page settings sub-view (the
   *  Settings panel hosts its own editor through `_showFormDialog`). Kept
   *  across async re-renders so preserved edits still read as dirty. */
  private settingsGuard: PanelEditorGuard | null = null;

  /** Per-instance suffix for dropdown DOM ids. The chat-view manager and the
   *  Settings-panel manager can both be mounted, and the shared dropdown
   *  binder resolves ids document-wide — a fixed id would make one instance's
   *  picker unbindable. */
  private readonly uid = Math.random().toString(36).slice(2, 8);
  private dropdownId(kind: "perm" | "sbx" | "lang"): string {
    return `wsmgr-${this.uid}-${kind}`;
  }

  /** True when mounted inside the Settings workspace panel instead of the
   *  floating dialog. Same rendering, different mount/teardown rules. */
  private inline = false;

  /** The Settings panel container this manager was opened into (inline mode). */
  private host: HTMLElement | null = null;

  /** The Settings view owning that panel — it carries `_showFormDialog`, so a
   *  workspace's settings open in the same big editor container the provider /
   *  model editors use, instead of being swapped into the panel inline. */
  private settingsHost: any = null;

  /** Dismiss any open context menu on any document click. */
  private onDocClick = (): void => {
    this.hideContextMenu();
  };

  /** The workspace this manager manages — a second (inline) manager is built
   *  from the app's existing one, which owns the real Workspace instance. */
  get innerWorkspace(): Workspace {
    return this.workspace;
  }

  /** True when the manager is on screen: modal = not hidden, inline = the
   *  panel it lives in is still laid out. */
  private isVisible(): boolean {
    if (!this.overlay) return false;
    return this.inline
      ? this.overlay.offsetParent !== null
      : !this.overlay.classList.contains("hidden");
  }

  /** Re-render only when on screen (shared by the state subscription and the
   *  async-config refresh). */
  private renderIfVisible(): void {
    if (!this.isVisible()) return;
    if (this.view === "settings" && this.computeSettingsSig() === this.settingsSig) return;
    if (this.inline) {
      if (this.settingsDialog) {
        this.repaintSettingsDialog();
        return;
      }
      if (this.archiveDialog) {
        this.repaintArchiveDialog();
        return;
      }
      this.renderBody();
      return;
    }
    scheduleRender("workspace-manager", () => {
      runRenderPhase("workspace-manager", "body", () => this.renderBody());
    }, 60);
  }

  /** Refresh the overlay whenever workspace state changes so the list
   *  stays in sync with the backend in real time. */
  constructor(workspace: Workspace) {
    this.workspace = workspace;
    this.contextMenu = document.getElementById("workspace-mgr-context-menu");
    document.addEventListener("click", this.onDocClick);
    this.unsub = subscribe(() => this.renderIfVisible(), [
      "workspaces",
      "activeWorkspace",
      "workspaceConfigs",
      "usageStats",
      "archivedSessions",
    ]);
  }

  /** Open as the floating dialog (the entry-point button). */
  open(): void {
    this.inline = false;
    this.host = null;
    this.settingsHost = null;
    this.settingsGuard = null;
    this.view = "list";
    this.editingPath = "";
    if (!this.overlay) this.buildShell();
    showAnimated(this.overlay);
    this.renderBody();
    window.addEventListener("keydown", this.onKeyDown);
  }

  /** Open inline inside a Settings panel page (same rendering, no popup).
   *  `settingsHost` is the Settings view: when given, drilling into a workspace
   *  opens the provider/model editor dialog instead of an inline sub-page. */
  openInto(host: HTMLElement, settingsHost?: any): void {
    this.inline = true;
    this.host = host;
    this.settingsHost = settingsHost ?? null;
    this.settingsGuard = null;
    this.view = "list";
    this.editingPath = "";
    if (!this.overlay) this.buildShell(host);
    this.renderBody();
  }

  /** Tear down an inline instance (called when Settings itself unmounts). */
  detach(): void {
    this.hideContextMenu();
    this.settingsGuard = null;
    this.unsub?.();
    this.unsub = null;
    document.removeEventListener("click", this.onDocClick);
    this.overlay?.remove();
    this.overlay = null;
    this.host = null;
    this.settingsHost = null;
  }

  close(): void {
    if (this.inline) {
      // The panel is owned by the Settings screen; leaving it just hides the
      // DOM, nothing to animate or unregister.
      this.hideContextMenu();
      return;
    }
    this.hideContextMenu();
    window.removeEventListener("keydown", this.onKeyDown);
    if (this.overlay) unregisterSurface(this.overlay);
    hideAnimated(this.overlay);
  }

  /** Re-render the open overlay (used when async config responses arrive). */
  refresh(): void {
    this.renderIfVisible();
  }

  private onKeyDown = (e: KeyboardEvent): void => {
    if (e.key === "Escape") this.close();
  };

  /** Build the manager UI. With no parent it mounts as the floating dialog
   *  (backdrop, surface registration, Escape-to-close); with a parent it
   *  mounts inline inside that container — identical contents, no popup. */
  private buildShell(parent?: HTMLElement): void {
    const overlay = document.createElement("div");
    const inline = !!parent;
    overlay.className = inline ? "workspace-mgr-page" : "toast-overlay";
    if (!parent) overlay.id = "workspace-mgr-overlay";
    // Inside a Settings panel the header is only the drill-down bar: the list
    // view renders its own model-style section title / add button, so the
    // toolbar actions live there instead of duplicating them here.
    const header = parent
      ? `<div class="workspace-mgr-header">
          <button class="btn-icon btn-sm" id="wsmgr-back" title="${t("workspace.back")}">${lucideIcon("arrow-left")}</button>
          ${lucideIcon("monitor", "lucide section-title-icon workspace-mgr-glyph")}
          <span class="workspace-mgr-title" id="wsmgr-title"></span>
        </div>`
      : `<div class="workspace-mgr-header">
          <button class="btn-icon btn-sm" id="wsmgr-back" title="${t("workspace.back")}">${lucideIcon("arrow-left")}</button>
          <span class="workspace-mgr-title" id="wsmgr-title"></span>
          <div class="workspace-mgr-actions">
            <button class="btn-icon btn-sm" id="wsmgr-archive" title="${t("workspace.archive")}">${lucideIcon("archive")}</button>
            <button class="btn-icon btn-sm" id="wsmgr-new" title="${t("workspace.newWorkspace")}">${lucideIcon("plus")}</button>
          </div>
        </div>`;
    const content = `
      ${header}
      <div class="workspace-mgr-body" id="wsmgr-body"></div>
      <div class="dialog-footer workspace-mgr-footer" id="wsmgr-footer" style="display:none"></div>`;
    // Settings hosts the manager directly: no backdrop and no elevated dialog
    // sheet around a page that already uses the settings title/table grammar.
    overlay.innerHTML = inline
      ? content
      : `<div class="toast-dialog workspace-mgr-dialog">${content}</div>`;
    this.overlay = overlay;
    if (parent) {
      // Inline mount inside a Settings panel: the panel owns the DOM, so no
      // backdrop, no surface registration and no Escape-to-close — leaving
      // the panel simply stops laying the manager out.
      this.inline = true;
      this.host = parent;
      parent.appendChild(overlay);
    } else {
      // Mount into the active content area (chat/settings, automation or market)
      // so the dimmed backdrop covers the region the manager belongs to. It is
      // WORKSPACE-wide — it manages every conversation, not the open one — so
      // it declares itself to the scope host as an APP surface: switching
      // conversations must not shelf it or leave it repainted over somebody
      // else's chat.
      this.inline = false;
      this.host = null;
      const mount = activeContentRoot();
      mount.appendChild(overlay);
      registerSurface(overlay, {
        scope: "app",
        parent: mount,
        onClose: () => this.close(),
      });
      overlay.addEventListener("click", (e) => {
        if (e.target === overlay) this.close();
      });
    }
    overlay.querySelector("#wsmgr-back")?.addEventListener("click", (e) => {
      e.stopPropagation();
      this.handleBack();
    });
    overlay.querySelector("#wsmgr-new")?.addEventListener("click", (e) => {
      e.stopPropagation();
      this.handleNewWorkspace();
    });
    overlay.querySelector("#wsmgr-archive")?.addEventListener("click", (e) => {
      e.stopPropagation();
      // Render purely from state: the archived list is filled by the boot
      // pull and re-pushed by the backend after every archive/unarchive/
      // delete mutation, and the state subscription re-renders this view —
      // entering the tab must never fire a per-entry refill request.
      this.openArchiveDialog();
    });
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: overlay });
    }
  }

  private handleBack(): void {
    if (this.view === "list") {
      // Inside a panel there is nothing to go back to — stay on the list.
      if (!this.inline) this.close();
    } else if (this.view === "settings" && this.settingsGuard) {
      void this.settingsGuard.requestClose();
    } else {
      this.settingsGuard = null;
      this.view = "list";
      this.editingPath = "";
      this.renderBody();
    }
  }

  private renderBody(): void {
    if (!this.overlay) return;
    const body = this.overlay.querySelector<HTMLElement>("#wsmgr-body");
    const titleEl = this.overlay.querySelector<HTMLElement>("#wsmgr-title");
    if (!body || !titleEl) return;
    // In the Settings panel the LIST is a full page that carries its own
    // section title and action buttons (the model-provider grammar), so the
    // dialog header is hidden there.  Drill-down views keep the back bar.
    const pageMode = this.inline && this.view === "list";
    const headerEl = this.overlay.querySelector<HTMLElement>(".workspace-mgr-header");
    if (headerEl) headerEl.style.display = pageMode ? "none" : "";
    body.classList.toggle("workspace-mgr-body--page", pageMode);
    // New-workspace / archive actions only belong to the floating dialog's
    // header. Inline settings lists render their own title-row actions.
    const showActions = this.view === "list" && !this.inline;
    const dialogHeader = this.overlay.querySelector<HTMLElement>(".workspace-mgr-header");
    const archiveBtn = dialogHeader?.querySelector<HTMLElement>("#wsmgr-archive") ?? null;
    const newBtn = dialogHeader?.querySelector<HTMLElement>("#wsmgr-new") ?? null;
    if (archiveBtn) archiveBtn.style.display = showActions ? "" : "none";
    if (newBtn) newBtn.style.display = showActions ? "" : "none";
    // Inside a panel the back arrow only makes sense on a sub-page: on the
    // workspace list there is nothing to go back to, so the header reads as a
    // plain section title instead of a dialog's toolbar.
    const backBtn = this.overlay.querySelector<HTMLElement>("#wsmgr-back");
    if (backBtn) backBtn.style.display = this.inline && this.view === "list" ? "none" : "";
    // The section-title monitor glyph belongs to the workspace LIST only; the
    // settings/archive sub-pages carry the back arrow instead.
    const glyph = this.overlay.querySelector<HTMLElement>(".workspace-mgr-glyph");
    if (glyph) glyph.style.display = this.inline && this.view === "list" ? "" : "none";
    const footer = this.overlay.querySelector<HTMLElement>("#wsmgr-footer");
    if (footer) footer.style.display = this.view === "settings" ? "" : "none";
    if (this.view === "settings") {
      const registered = getState().workspaces.find((w) => w.path === this.editingPath);
      const ws = registered || (this.editingPath ? this.workspaceDraft(this.editingPath) : null);
      if (!ws) {
        this.settingsGuard = null;
        this.view = "list";
        this.editingPath = "";
        this.renderBody();
        return;
      }
      titleEl.textContent = registered ? t("workspace.settingsTitle") : t("workspace.newWorkspace");
      // Preserve the user's unsaved edits (name, icon, prompt, pickers, model
      // selection) across async re-renders, so a late workspace_config
      // response or any background state update cannot reset the form.
       const prior = this.captureSettingsFormState(body, ws);
       body.innerHTML = this.renderSettings(ws, prior);
       this.bindSettings(body, ws);
       this.wireRichText(body);
       this.renderSettingsFooter(body, ws);
       this.settingsSig = this.computeSettingsSig();
    } else if (this.view === "archive") {
      titleEl.textContent = t("workspace.archive");
      body.innerHTML = this.renderArchive();
      this.bindArchive(body);
    } else {
      titleEl.textContent = t("workspace.manageTitle");
      body.innerHTML = this.renderList();
      this.bindList(body);
    }
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: body });
    }
  }

  private renderList(): string {
    const workspaces = getState().workspaces;
    const loading = isDataLoading("workspaces", workspaces.length > 0);
    if (this.inline) {
      // Settings panel: the model-provider page, one for one — section title
      // with the trailing add/archive actions, then the shared
      // `.model-table`.
      const table = `<div class="model-table">
            <div class="model-table-header">
              ${modelTableCell("name")}${this.esc(t("workspace.workspaceName"))}</div>
              ${modelTableCell("provider")}${this.esc(t("workspace.sessionCount"))}</div>
              ${modelTableCell("actions")}${this.esc(t("settings.actions"))}</div>
            </div>
            ${workspaces.map((w) => this.renderWorkspaceRow(w)).join("")}
          </div>`;
      const content = loading
        ? loadingCenter()
        : workspaces.length === 0
          ? emptyState("folder-open", t("workspace.noWorkspaces"))
          : settingsCard() + table + "</div>";
      return `<div class="settings-section-title">
          ${lucideIcon("monitor", "lucide section-title-icon")}
          ${this.esc(t("sidebar.workspaces"))}
          <button type="button" class="btn-icon flex-spacer" id="wsmgr-new" data-tooltip="${this.esc(t("workspace.newWorkspace"))}">
            ${lucideIcon("plus")}
          </button>
          <button type="button" class="btn-icon" id="wsmgr-archive" data-tooltip="${this.esc(t("workspace.archive"))}">
            ${lucideIcon("archive")}
          </button>
        </div>
        ${content}`;
    }
    if (loading) {
      return loadingCenter();
    }
    if (workspaces.length === 0) {
      return emptyCenter(lucideIcon("folder-open") + emptyTitle(t("workspace.noWorkspaces")) + emptySubSpan(t("workspace.empty")));
    }
    return `<div class="workspace-mgr-list">${workspaces.map((w) => this.renderListItem(w)).join("")}</div>`;
  }

  /** One workspace as a `.model-table-row` (settings panel variant of
   *  `renderListItem`).  Keeps `data-path` so the list bindings below work
   *  unchanged: click drills in, right-click opens the context menu. */
  private renderWorkspaceRow(w: WorkspaceEntry): string {
    return `<div class="model-table-row" data-path="${this.esc(w.path)}">
        <div class="model-cell-name">
          <div class="model-name-wrap">
            <span class="model-name-text" data-tooltip="${this.esc(w.path)}">${this.esc(w.name)}</span>
          </div>
        </div>
        ${modelTableCell("provider")}
          <span class="model-count"><span class="model-count-avail">${w.session_count ?? 0}</span></span>
        </div>
        ${modelTableCell("actions")}
          <button class="btn-icon" data-wsmgr-open="${this.esc(w.path)}" data-tooltip="${this.esc(t("settings.open"))}">
            ${lucideIcon("arrow-up-right")}
          </button>
          ${iconButton({ attrs: { "data-wsmgr-delete": w.path }, tooltip: t("workspace.delete") })}
        </div>
      </div>`;
  }

  private renderListItem(w: WorkspaceEntry): string {
    const active = w.path === getState().activeWorkspace;
    const initial = (w.name.trim()[0] || "?").toUpperCase();
    const iconInner = w.icon_data
      ? `<img class="workspace-mgr-icon-img" src="${w.icon_data}" alt="" draggable="false">`
      : `<span class="workspace-mgr-icon-letter">${this.esc(initial)}</span>`;
    const bgAttr = w.icon_data ? "" : ` style="background:hsl(${nameHue(w.name)}, 62%, 46%)"`;
    return `<div class="workspace-mgr-item${active ? " active" : ""}" data-path="${this.esc(w.path)}">
      <div class="workspace-mgr-item-icon"${bgAttr}>${iconInner}</div>
      <span class="workspace-mgr-item-name">${this.esc(w.name)}</span>
      <span class="workspace-mgr-item-count">${t("workspace.sessions", { count: w.session_count ?? 0 })}</span>
    </div>`;
  }

  private bindList(container: HTMLElement): void {
    // Floating dialog rows have no action column, so a row click still drills
    // into the settings view there. The Settings-panel table rows only open
    // from their own action button, exactly like the provider list.
    container.querySelectorAll<HTMLElement>(".workspace-mgr-item").forEach((item) => {
      const path = item.dataset.path || "";
      item.addEventListener("click", (e) => {
        e.stopPropagation();
        if (!path) return;
        this.settingsGuard = null;
        this.view = "settings";
        this.editingPath = path;
        this.renderBody();
      });
      item.addEventListener("contextmenu", (e) => {
        e.preventDefault();
        e.stopPropagation();
        this.showItemMenu(path, e.clientX, e.clientY, item);
      });
    });
    container.querySelectorAll<HTMLElement>(".model-table-row[data-path]").forEach((item) => {
      item.addEventListener("contextmenu", (e) => {
        e.preventDefault();
        e.stopPropagation();
        this.showItemMenu(item.dataset.path || "", e.clientX, e.clientY, item);
      });
    });
    // The action-column arrow is the only way into a workspace's settings from
    // the table, mirroring the provider list.
    container.querySelectorAll<HTMLButtonElement>("[data-wsmgr-open]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const path = btn.dataset.wsmgrOpen || "";
        if (!path) return;
        if (this.inline && typeof this.settingsHost?._showFormDialog === "function") {
          this.openSettingsDialog(path);
          return;
        }
        this.settingsGuard = null;
        this.view = "settings";
        this.editingPath = path;
        this.renderBody();
      });
    });
    container.querySelectorAll<HTMLButtonElement>("[data-wsmgr-delete]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const path = btn.dataset.wsmgrDelete || "";
        if (path) void this.handleDelete(path);
      });
    });
    // Page-mode actions (Settings panel list): archive + new workspace live in
    // the rendered page, so they are rebound with every repaint.
    container.querySelector("#wsmgr-archive")?.addEventListener("click", (e) => {
      e.stopPropagation();
      this.openArchiveDialog();
    });
    container.querySelector("#wsmgr-new")?.addEventListener("click", (e) => {
      e.stopPropagation();
      this.handleNewWorkspace();
    });
  }

  private showItemMenu(path: string, x: number, y: number, target?: HTMLElement | null): void {
    if (!this.contextMenu) return;
    // Delete lives in the actions column alone — the context menu only carries
    // plugin contributions, so the same action is never offered twice.
    const pluginItems = pluginMenuSpecs("workspace_manager", { path });
    if (pluginItems.length === 0) return;
    renderContextMenuItems(pluginItems, { container: this.contextMenu });
    showContextMenu(this.contextMenu, x, y, { target });
  }

  private hideContextMenu(): void {
    hideAnimated(this.contextMenu);
  }

  private renderSettings(w: WorkspaceEntry, prior?: SettingsFormState | null): string {
    const initial = (w.name.trim()[0] || "?").toUpperCase();
    // Pull the per-workspace config (target models, prompt, defaults) once;
    // the workspace_config response re-renders this view with the saved values.
    const cached = getState().workspaceConfigs[w.path];
    if (!cached && !this.wsConfigPending.has(w.path)) {
      this.wsConfigPending.add(w.path);
      send({ type: "get_workspace_config", path: w.path });
    }
    const savedSelected = Array.isArray(cached?.models) ? (cached.models as string[]) : [];
    // The enable toggle is persisted separately from the picked model ids so
    // that switching it on (even before any model is picked) survives the
    // round-trip re-render instead of snapping back to off.
    const savedEnabled = resolveTargetModelSelectionEnabled(cached?.models_enabled, savedSelected);
    // Prefer the user's in-progress edits over the saved values when the view
    // is being re-rendered underneath them.
    const selected = prior ? prior.models : savedSelected;
    const modelSelEnabled = prior ? prior.modelToggle : savedEnabled;
    const rawLanguage = String(cached?.language || "");
    const savedPrompt = prior ? prior.systemPrompt : (cached?.system_prompt || "");
    // The picker normalises an unknown stored mode to "inherit".
    const savedPermission = prior ? prior.permissionMode : String(cached?.permission_mode || "inherit");
    const savedSandbox = prior ? prior.sandboxPosture : String(cached?.sandbox_posture || "inherit");
    const savedLanguage = prior ? prior.language : ((LOCALES as readonly string[]).includes(rawLanguage) ? rawLanguage : "inherit");
    // An icon picked in this dialog is staged on the preview node and only
    // uploaded with Save, so Cancel leaves the stored icon untouched.
    const pendingIcon = prior ? prior.pendingIcon : "";
    const iconData = pendingIcon || (w.icon_data || "");
    const iconInner = iconData
      ? `<img class="workspace-mgr-icon-img" src="${this.esc(iconData)}" alt="" draggable="false">`
      : `<span class="workspace-mgr-icon-letter">${this.esc(initial)}</span>`;
    const bgAttr = iconData ? "" : ` style="background:hsl(${nameHue(w.name)}, 62%, 46%)"`;
    const languageOptions: DropdownOption[] = [
      { id: "inherit", label: t("workspace.inheritGlobal") },
      ...LOCALES.map((code) => ({ id: code, label: t(`language.${code}`) })),
    ];
    // Field idiom of every settings editor in the app (see the network-proxy
    // and provider editors): one `.model-form-row` per field, a label on top
    // with the `?` hint parked inline, and the control filling the row.
    const row = (
      forId: string,
      labelKey: string,
      controlHtml: string,
      opts: { hintKey?: string; required?: boolean } = {},
    ): string => modelFormRow(
      `${modelFormLabel(forId, "", opts.hintKey ? " model-form-label--inline" : "")}`
      + `${opts.required ? '<span class="model-form-required">*</span>' : ""}`
      + `${this.esc(t(labelKey))}`
      + `${opts.hintKey ? modelFormHelpButton(this.esc(t(opts.hintKey))) : ""}</label>`
      + controlHtml,
    );
    return `<div class="workspace-mgr-settings">
      <div class="workspace-mgr-icon-row">
        <div class="workspace-mgr-icon-wrap">
          <div class="workspace-mgr-icon" id="wsmgr-icon-preview" data-pending-icon="${this.esc(pendingIcon)}"${bgAttr}>${iconInner}</div>
          <button class="workspace-mgr-icon-upload" id="wsmgr-icon-upload" title="${t("workspace.uploadIcon")}">${lucideIcon("image-plus")}</button>
        </div>
      </div>
      ${row(
        "wsmgr-name-input",
        "workspace.workspaceName",
        `<input type="text" class="model-form-input" id="wsmgr-name-input" value="${this.esc(prior ? prior.name : w.name)}" />`,
        { required: true },
      )}
      ${row(
        "wsmgr-path-input",
        "workspace.path",
        `<input class="model-form-input" id="wsmgr-path-input" readonly value="${this.esc(w.path)}" />`,
      )}
      <div class="model-form-row">
        ${modelFormLabel("")}${this.esc(t("workspace.defaultPermission"))}</label>
        <div class="model-form-dropdown-row">
          ${permissionPickerHtml(this.dropdownId("perm"), savedPermission)}
        </div>
      </div>
      <div class="model-form-row">
        ${modelFormLabel("")}${this.esc(t("workspace.defaultSandboxPosture"))}</label>
        <div class="model-form-dropdown-row">
          ${permissionPickerHtml(this.dropdownId("sbx"), savedSandbox)}
        </div>
      </div>
      ${row(
        this.dropdownId("lang"),
        "workspace.languageOverride",
        `<div class="model-form-dropdown-row">${renderDropdownImpl(this.dropdownId("lang"), languageOptions, savedLanguage, () => {})}</div>`,
        { hintKey: "workspace.languageOverrideHint" },
      )}
      ${row(
        "wsmgr-system-prompt",
        "workspace.systemPrompt",
        `<div class="input-wrapper input-wrapper--dialog">
          <textarea class="setting-rich-text" id="wsmgr-system-prompt" spellcheck="false" placeholder="${this.esc(t("workspace.systemPromptPlaceholder"))}">${this.esc(savedPrompt)}</textarea>
        </div>`,
      )}
      ${renderTargetModelSelection({
        id: w.id,
        models: getState().modelConfigs || [],
        selected,
        checked: modelSelEnabled,
        disabled: getState().settings.model_pool_enabled === false,
        t,
        titleKey: "workspace.modelSelectionTitle",
        hintKey: "workspace.modelSelectionHint",
      })}
    </div>`;
  }

  /** Model dropdown value for a workspace: "inherit" unless the stored
   *  identity still resolves to one of the configured models. */


  /**
   * Snapshot the user's live, unsaved settings-form values from the DOM.
   * Returns null when the settings form is not currently on screen (first
   * render after navigating in), so the fresh render can use saved values.
   */
  private captureSettingsFormState(body: HTMLElement, w: WorkspaceEntry): SettingsFormState | null {
    const nameInput = body.querySelector<HTMLInputElement>("#wsmgr-name-input");
    if (!nameInput) return null;
    // Both pickers keep the chosen entry as `.selected` on the option list,
    // which is what makes the value readable from the DOM across re-renders.
    const picked = (dropdownId: string): string =>
      body.querySelector<HTMLElement>(`#${dropdownId}-dropdown .settings-dropdown-item.selected`)
        ?.getAttribute("data-value") || "inherit";
    // The permission picker keeps its choice on the trigger, because its option
    // list is only built while the menu is open.
    const pickerValue = (dropdownId: string): string =>
      body.querySelector<HTMLElement>(`#${dropdownId}-trigger`)?.getAttribute("data-value") || "inherit";
    return {
      name: nameInput.value,
      modelToggle: readTargetModelSelectionEnabled(body, w.id),
      models: readTargetModelSelection(body, w.id),
      systemPrompt: body.querySelector<HTMLTextAreaElement>("#wsmgr-system-prompt")?.value || "",
      permissionMode: pickerValue(this.dropdownId("perm")),
      sandboxPosture: pickerValue(this.dropdownId("sbx")),
      language: picked(this.dropdownId("lang")),
      pendingIcon: body.querySelector<HTMLElement>("#wsmgr-icon-preview")?.dataset.pendingIcon || "",
    };
  }

  /**
   * Signature of the state slices the settings view depends on. When it is
   * unchanged, a state update is irrelevant to the open form and the view is
   * left untouched (preserving focus and unsaved edits).
   */
  private computeSettingsSig(): string {
    const st = getState();
    const ws = st.workspaces.find((x) => x.path === this.editingPath);
    const models = (st.modelConfigs || [])
      .map((m) => `${m.model_id}:${m.enabled === false ? 0 : 1}`)
      .join(",");
    return JSON.stringify([
      ws ? ws.name : "",
      ws ? (ws.icon_data || "").length : 0,
      st.workspaceConfigs[this.editingPath] ?? null,
      models,
    ]);
  }

  private bindSettings(container: HTMLElement, w: WorkspaceEntry): void {
    // Rename-while-editing: Enter in the name field is an implicit save.
    const nameInput = container.querySelector("#wsmgr-name-input") as HTMLInputElement | null;
    nameInput?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        void this.saveWorkspaceSettings(container, w);
      }
    });

    container.querySelector("#wsmgr-icon-upload")?.addEventListener("click", (e) => {
      e.stopPropagation();
      if (!this.editingPath) return;
      const input = document.createElement("input");
      input.type = "file";
      input.accept = "image/*";
      input.addEventListener("change", () => {
        const file = input.files?.[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = () => {
          if (typeof reader.result !== "string" || !reader.result.startsWith("data:image/")) return;
          // Staged only — the icon is uploaded by Save, so Cancel keeps the
          // stored icon exactly as it was.
          const preview = container.querySelector<HTMLElement>("#wsmgr-icon-preview");
          if (!preview) return;
          preview.dataset.pendingIcon = reader.result;
          preview.style.background = "";
          preview.innerHTML = `<img class="workspace-mgr-icon-img" src="${reader.result}" alt="" draggable="false">`;
        };
        reader.readAsDataURL(file);
      });
      input.click();
    });

    // The two pickers keep their own state (the option list of the permission
    // picker is built on open), so Save reads their current values back.
    bindPermissionPicker(container, this.dropdownId("perm"), "", {
      extra: [{ id: "inherit", labelKey: "workspace.inheritGlobal", icon: "globe" }],
    });
    bindPermissionPicker(container, this.dropdownId("sbx"), "", {
      kind: "sandbox",
      extra: [{ id: "inherit", labelKey: "workspace.inheritGlobal", icon: "globe" }],
    });
    bindDropdownImpl(this.dropdownId("lang"), () => {});

    // Target-model selection: wire up the widget, but do NOT persist on
    // change — the Save button collects the final toggle + selection state.
    bindTargetModelSelection(container, w.id, () => {});
  }

  /** Drill into a workspace from the Settings panel: open its settings inside
   *  the same big editor container the provider / model editors use
   *  (`_showFormDialog`), with the panel's own Cancel / Save footer. */
  private openSettingsDialog(path: string): void {
    const host = this.settingsHost;
    const ws = this.workspaceDraft(path);
    const isNew = this.isDraftWorkspace(path);
    if (typeof host?._showFormDialog !== "function") {
      // No dialog host available — fall back to the inline sub-page.
      this.settingsGuard = null;
      this.view = "settings";
      this.editingPath = path;
      this.renderBody();
      return;
    }
    this.editingPath = path;
    let openedOverlay: HTMLElement | null = null;
    const dialog = host._showFormDialog(
      isNew ? t("workspace.newWorkspace") : `${t("workspace.settingsTitle")} : ${ws.name || ws.path}`,
      `<div id="wsmgr-main-view">${this.renderSettings(ws, null)}</div>`,
      true,
      {
        onClose: () => {
          if (this.settingsDialog && this.settingsDialog.overlay === openedOverlay) {
            this.settingsDialog = null;
          }
        },
      },
    ) as {
      overlay: HTMLElement;
      close: () => void;
      rebaseline: () => void;
      requestClose: () => Promise<boolean>;
    };
    const overlay = dialog.overlay;
    openedOverlay = overlay;
    const close = dialog.close;
    const container = overlay.querySelector("#wsmgr-main-view") as HTMLElement;
    this.bindSettings(container, ws);
    // Pickers normalize their initial value while binding (e.g. an unknown
    // stored mode falls back to the picker default): re-snapshot after wiring
    // so opening an untouched form does not read as dirty.
    dialog.rebaseline();
    this.settingsDialog = { overlay, container, close, path };
    const footer = overlay.querySelector<HTMLElement>(".dialog-footer");
    if (footer) {
      footer.style.display = "flex";
      footer.innerHTML = `
        <button class="btn" id="wsmgr-settings-cancel">${this.esc(t("common.cancel"))}</button>
        <button class="btn btn--primary" id="wsmgr-settings-save">${this.esc(t("common.save"))}</button>`;
      footer.querySelector("#wsmgr-settings-cancel")?.addEventListener("click", (e: Event) => {
        e.stopPropagation();
        void dialog.requestClose();
      });
      footer.querySelector("#wsmgr-settings-save")?.addEventListener("click", (e: Event) => {
        e.stopPropagation();
        void this.saveWorkspaceSettings(container, ws).then((ok) => {
          if (ok) this.closeSettingsDialog();
        });
      });
    }
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: overlay });
    }
  }

  /** Re-apply the dialog rich-text wiring after an innerHTML repaint.
   *
   *  The expand toggle and the auto-grow listener live on the DOM nodes, so a
   *  re-render drops them and the prompt box would degrade to a bare textarea.
   *  Mirrors exactly what the panel/modal dialog entry does on first insert. */
  private wireRichText(root: HTMLElement): void {
    attachInputExpand(root);
    root.querySelectorAll<HTMLTextAreaElement>("textarea.setting-rich-text").forEach((ta) => {
      let raf = 0;
      const autoResize = () => {
        if (raf) return;
        raf = requestAnimationFrame(() => {
          raf = 0;
          ta.style.height = "auto";
          ta.style.height = Math.min(ta.scrollHeight, 300) + "px";
        });
      };
      ta.addEventListener("input", autoResize);
      autoResize();
    });
  }

  /** Repaint the open settings dialog from the latest state (a workspace_config
   *  response or any other background update). */
  private repaintSettingsDialog(): void {
    const dialog = this.settingsDialog;
    if (!dialog) return;
    const ws = getState().workspaces.find((x) => x.path === dialog.path);
    if (!ws) {
      // A brand-new draft keeps the form exactly as typed until it is saved;
      // only a registered workspace that disappeared dismisses the dialog.
      if (this.isDraftWorkspace(dialog.path)) return;
      this.closeSettingsDialog();
      return;
    }
    const prior = this.captureSettingsFormState(dialog.container, ws);
    dialog.container.innerHTML = this.renderSettings(ws, prior);
    this.bindSettings(dialog.container, ws);
    this.wireRichText(dialog.container);
    this.settingsSig = this.computeSettingsSig();
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: dialog.container });
    }
  }

  /** Close the panel settings dialog and refresh the list behind it. */
  private closeSettingsDialog(): void {
    const dialog = this.settingsDialog;
    this.settingsDialog = null;
    dialog?.close();
    this.backToWorkspaceList();
  }

  /** Archived conversations open in the SAME settings editor container as the
   *  workspace / provider editors (title bar with arrow, no footer), never as
   *  another full-screen page. */
  private openArchiveDialog(): void {
    const host = this.settingsHost;
    if (!this.inline || typeof host?._showFormDialog !== "function") {
      // No dialog host available — fall back to the inline page.
      this.view = "archive";
      this.renderBody();
      return;
    }
    this.archiveDialog = null;
    const dialog = host._showFormDialog(
      t("workspace.archive"),
      `<div id="wsmgr-archive-view">${this.renderArchive()}</div>`,
      true,
      { footer: "none", subPage: true },
    ) as { overlay: HTMLElement; close: () => void };
    const container = dialog.overlay.querySelector("#wsmgr-archive-view") as HTMLElement;
    this.bindArchive(container);
    this.archiveDialog = { overlay: dialog.overlay, container, close: dialog.close };
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: dialog.overlay });
    }
  }

  /** Repaint the open archive dialog from the latest state (restore / delete
   *  pushes land here instead of repainting the panel behind it). */
  private repaintArchiveDialog(): void {
    const dialog = this.archiveDialog;
    if (!dialog) return;
    if (!dialog.container.isConnected) {
      // Closed through the editor's back arrow — drop the stale handle.
      this.archiveDialog = null;
      return;
    }
    dialog.container.innerHTML = this.renderArchive();
    this.bindArchive(dialog.container);
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: dialog.container });
    }
  }

  /** Fixed footer for the settings view (mirrors the model-edit dialog). */
  private renderSettingsFooter(container: HTMLElement, w: WorkspaceEntry): void {
    const footer = this.overlay?.querySelector<HTMLElement>("#wsmgr-footer");
    if (!footer) return;
    if (!this.settingsGuard) {
      const titleEl = this.overlay?.querySelector<HTMLElement>("#wsmgr-title");
      this.settingsGuard = createPanelEditorGuard(container, {
        title: titleEl?.textContent || t("workspace.settingsTitle"),
        onClose: () => this.backToWorkspaceList(),
      });
    }
    const guard = this.settingsGuard;
    footer.style.display = "flex";
    footer.innerHTML = `
      <button class="btn" id="wsmgr-settings-cancel">${this.esc(t("common.cancel"))}</button>
      <button class="btn btn--primary" id="wsmgr-settings-save">${this.esc(t("common.save"))}</button>`;
    footer.querySelector("#wsmgr-settings-cancel")?.addEventListener("click", (e) => {
      e.stopPropagation();
      void guard.requestClose();
    });
    footer.querySelector("#wsmgr-settings-save")?.addEventListener("click", (e) => {
      e.stopPropagation();
      void this.saveWorkspaceSettings(container, w).then((ok) => {
        if (ok) this.backToWorkspaceList();
      });
    });
  }

  /** Persist the staged settings, then return to the workspace home list.
   *  Returns false (and keeps the dialog open) when the form is invalid. */
  private async saveWorkspaceSettings(container: HTMLElement, w: WorkspaceEntry): Promise<boolean> {
    if (!this.editingPath) return false;
    const isNew = this.isDraftWorkspace(this.editingPath);
    const nameInput = container.querySelector<HTMLInputElement>("#wsmgr-name-input");
    const newName = nameInput?.value.trim() || "";
    if (!newName) {
      void Dialog.alert(t("workspace.nameRequiredTitle"), t("workspace.nameRequired"));
      return false;
    }
    // The preview only carries a value when a new icon was picked; uploading
    // is deferred until after the save so Cancel stays a true no-op.
    const pendingIcon = container.querySelector<HTMLElement>("#wsmgr-icon-preview")?.dataset.pendingIcon || "";
    const on = readTargetModelSelectionEnabled(container, w.id);
    // An enabled pool with nothing selected is a valid explicit empty pool:
    // it saves as enabled + [] and the workspace refuses runs until a model
    // is added.  Never silently turn the pool off or clear its switch here.
    const selected = readTargetModelSelection(container, w.id);
    const systemPrompt = container.querySelector<HTMLTextAreaElement>("#wsmgr-system-prompt")?.value.trim() || "";
    // The pickers' current choices live on their own DOM (option list for the
    // plain dropdown, the trigger for the permission picker).
    const permission = container.querySelector<HTMLElement>(`#${this.dropdownId("perm")}-trigger`)
      ?.getAttribute("data-value") || "inherit";
    const sandbox = container.querySelector<HTMLElement>(`#${this.dropdownId("sbx")}-trigger`)
      ?.getAttribute("data-value") || "inherit";
    const language = container.querySelector<HTMLElement>(`#${this.dropdownId("lang")}-dropdown .settings-dropdown-item.selected`)
      ?.getAttribute("data-value") || "inherit";
    // A null value deletes the key on the backend, which is exactly the
    // "inherit from the global config" behaviour the pickers promise.
    send({
      type: "save_workspace_config",
      path: this.editingPath,
      // Only used when this save registers a brand-new workspace.
      name: newName,
      config: {
        models: selected,
        models_enabled: on,
        system_prompt: systemPrompt || null,
        permission_mode: permission === "inherit" ? null : permission,
        sandbox_posture: sandbox === "inherit" ? null : sandbox,
        language: language === "inherit" ? null : language,
      },
    });
    // Renaming a registered workspace stays its own message; a brand-new one
    // is created with the requested name by the save above. Both follow the
    // save so the record exists when the rename / icon upload arrives.
    if (!isNew && newName !== w.name) {
      send({ type: "rename_workspace", path: this.editingPath, name: newName });
    }
    if (pendingIcon) {
      send({ type: "upload_workspace_icon", path: this.editingPath, icon_data: pendingIcon });
    }
    return true;
  }

  /** Navigate back from a sub-view (settings/archive/details) to the list. */
  private backToWorkspaceList(): void {
    this.settingsGuard = null;
    this.view = "list";
    this.editingPath = "";
    this.renderBody();
  }

  /**
   * Archive manager view.
   *
   * Lists every archived conversation (not workspaces) using the exact same
   * row UI as the sidebar session list ("All tasks" rows): the same
   * `ws-tree-session-item` / `session-item-top` / `session-preview` markup
   * and styles. Each row carries two trailing actions — restore (from archive)
   * and delete (identical to deleting a normal conversation) — plus a
   * right-click context menu offering the same two actions.
   */
  private renderArchive(): string {
    const archived = getState().archivedSessions;
    if (isDataLoading("archivedSessions", archived.length > 0)) {
      return loadingCenter();
    }
    if (archived.length === 0) {
      return emptyState("archive", t("workspace.archiveEmpty"));
    }
    return `<div class="workspace-mgr-list">${archived.map((s) => this.renderArchiveItem(s)).join("")}</div>`;
  }

  private renderArchiveItem(s: SessionEntryData): string {
    const preview = s.preview || t("general.emptySessionName");
    const displayName = s.name || preview;
    // Archived conversations are workspace sessions — always show the owning
    // workspace icon (forced, like the sidebar history rows).
    const wsPath = (s.metadata as any)?.workspace_path || (s.metadata as any)?.workspace || "";
    const wsIcon = workspaceIconHtml(wsPath, getState().workspaces, true);
    return `<div class="ws-tree-session-item" data-sid="${this.esc(s.session_id)}">
      <div class="session-item-top">
        ${wsIcon}
        <span class="session-preview">${this.esc(displayName)}</span>
        <span class="archive-item-actions">
          <button class="btn-icon btn-sm archive-action-restore" title="${t("workspace.unarchive")}">${lucideIcon("archive-restore")}</button>
          <button class="btn-icon btn-sm archive-action-delete" title="${t("workspace.delete")}">${lucideIcon("trash-2")}</button>
        </span>
      </div>
    </div>`;
  }

  private bindArchive(container: HTMLElement): void {
    container.querySelectorAll(".ws-tree-session-item").forEach((el) => {
      const item = el as HTMLElement;
      const sid = item.dataset.sid || "";
      if (!sid) return;
      item.querySelector(".archive-action-restore")?.addEventListener("click", (e) => {
        e.stopPropagation();
        void this.handleUnarchive(sid);
      });
      item.querySelector(".archive-action-delete")?.addEventListener("click", (e) => {
        e.stopPropagation();
        void this.handleArchiveDelete(sid);
      });
      item.addEventListener("contextmenu", (e) => {
        e.preventDefault();
        e.stopPropagation();
        this.showArchiveMenu(sid, e.clientX, e.clientY, item);
      });
    });
  }

  /** Context menu for an archived conversation: restore + delete. */
  private showArchiveMenu(sid: string, x: number, y: number, target?: HTMLElement | null): void {
    if (!this.contextMenu) return;
    renderContextMenuItems(
      [
        {
          id: "wsmgr-ctx-unarchive",
          icon: "archive-restore",
          label: t("workspace.unarchive"),
          onClick: () => void this.handleUnarchive(sid),
        },
        ...pluginMenuSpecs("archived_sessions", { sid }),
        { divider: true },
        {
          id: "wsmgr-ctx-delete-archived",
          icon: "trash-2",
          danger: true,
          label: t("workspace.delete"),
          onClick: () => void this.handleArchiveDelete(sid),
        },
      ],
      { container: this.contextMenu },
    );
    showContextMenu(this.contextMenu, x, y, { target });
  }

  /** Restore an archived conversation back into the workspace history —
   *  with the same confirmation UX as archiving/deleting. */
  private async handleUnarchive(sid: string): Promise<void> {
    const s = getState().archivedSessions.find((x) => x.session_id === sid);
    const name = s?.name || s?.preview || sid.slice(0, 8);
    if (!(await Dialog.confirm(t("workspace.confirmUnarchiveTitle"), t("workspace.confirmUnarchive", { name })))) return;
    // Optimistically drop the row from the archive view; the backend
    // broadcast re-inserts the session into the workspace history list.
    removeArchivedSessionById(sid);
    send({ type: "unarchive_session", session_id: sid });
  }

  /** Delete an archived conversation — identical to deleting a normal one:
   *  same confirmation copy, same delete_session message, optimistic removal. */
  private async handleArchiveDelete(sid: string): Promise<void> {
    const s = getState().archivedSessions.find((x) => x.session_id === sid);
    const name = s?.name || s?.preview || sid.slice(0, 8);
    if (!(await Dialog.confirm(t("session.confirmDeleteTitle"), t("session.confirmDelete", { name })))) return;
    // Optimistically drop the row from the archive view and every sidebar cache.
    removeArchivedSessionById(sid);
    markSessionDeleted(sid);
    // If the deleted session is the one currently being viewed, leave it
    // properly (teardown + fold the right panel) before clearing state.
    if (getState().sessionId === sid) {
      (window as any).__appLeaveRemovedSession?.(sid);
      clearMessages();
      setSessionId("");
      setSessionState("idle", "");
    }
    send({ type: "delete_session", session_id: sid });
  }

  private async handleDelete(path: string): Promise<void> {
    const ws = getState().workspaces.find((w) => w.path === path);
    const name = ws?.name || path;
    const ok = await Dialog.confirm(t("workspace.confirmDeleteOneTitle"), t("workspace.confirmDeleteOne", { name }));
    if (!ok) return;
    send({ type: "remove_workspace", path });
    // Backend replies workspace_removed; the state subscription refreshes the list.
  }

  /** Editor record for a folder: the registered workspace, or a draft built
   *  from the picked folder before anything has been persisted. */
  private workspaceDraft(path: string): WorkspaceEntry {
    const existing = getState().workspaces.find((w) => w.path === path);
    if (existing) return existing;
    const name = path.split(/[\\/]/).filter(Boolean).pop() || path;
    return { id: "", path, name, opened_at: Date.now() / 1000 };
  }

  /** A folder picked for creation that has no persisted record yet. */
  private isDraftWorkspace(path: string): boolean {
    return !getState().workspaces.some((w) => w.path === path);
  }

  /** Pick a folder, then open its editor. The workspace record is only written
   *  by the backend when that editor is saved, so cancelling (or closing the
   *  dialog) never registers a workspace. */
  private handleNewWorkspace(): void {
    void (async () => {
      const path = await window.electronAPI?.pickDirectory();
      if (!path) return;
      this.editingPath = path;
      if (this.inline) {
        this.openSettingsDialog(path);
        return;
      }
      this.settingsGuard = null;
      this.view = "settings";
      this.renderBody();
    })();
  }

  private esc(s: string): string {
    const el = document.createElement("span");
    el.textContent = s;
    return el.innerHTML;
  }
}
