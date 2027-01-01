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
 * Developer, storage and about panels.
 *
 * - Developer panel: demo-mode toggle (session-scoped, gated behind a confirm
 *   dialog), devtools / close-mode shortcuts and the app / server restart
 *   controls with their progress dialog.
 * - Storage / data-management panel: the data-center entry, the export /
 *   import migration actions and the danger-zone session / browser-data
 *   clearing.
 * - About panel: desktop + agent version info, the legal-document and support
 *   link groups (legal keys open in-app ESD child windows, support keys route
 *   through external links), the check-update row and the copyright footer.
 *
 * Every function receives the settings panel instance as `this` and reads its
 * panel containers, version cache and shared helpers from it.
 */
import { getState, setSettings, openRoutedLink } from "../core/state.js";
import { send } from "../core/ws.js";
import { Dialog } from "../ui/dialog.js";
import { t } from "../features/i18n.js";
import { isDemoMode } from "../features/demo_mode.js";
import {
    lucideIcon,
    settingsCard,
    settingsItemDivider,
    settingsItemInfo,
    settingsItemRow,
    settingsItemControl,
    emptyCenter,
    loadingCenter,
    modelTableCell,
    modelFormRow,
    modelFormLabel,
} from "../ui/primitives.js";
import { iconButton } from "../ui/icon-button.js";
import { attachInputExpand } from "../ui/input-expand.js";
import { APP_VERSION, setDevModeEnabled } from "./settings.js";
import { isDataLoading } from "../core/data-load.js";

export function renderDeveloperImpl(this: any): void {
    const demoOn = isDemoMode();
    this.panels.developer.innerHTML = `
      <div class="settings-section-title">${lucideIcon("code", "lucide section-title-icon")} ${t("settings.devPanelTitle")}</div>
      ${settingsCard()}
        ${settingsItemRow(settingsItemInfo(`${t("settings.demoMode")}`, `${t("settings.demoModeDesc")}`), `
          ${settingsItemControl()}
            <label class="toggle-switch">
              <input type="checkbox" id="demo-mode-toggle" ${demoOn ? "checked" : ""} />
              <span class="toggle-slider"></span>
            </label>
          </div>`)}
        ${settingsItemDivider()}
        ${settingsItemRow(settingsItemInfo(`${t("settings.devDevToolsTitle")}`, `${t("settings.devDevToolsDesc")}`), `
          ${settingsItemControl()}
            <button class="btn-icon" id="dev-open-devtools" data-tooltip="${t("settings.devDevToolsBtn")}">${lucideIcon("terminal")}</button>
          </div>`)}
        ${settingsItemDivider()}
        ${settingsItemRow(settingsItemInfo(`${t("settings.devDiagnosticsTitle")}`, `${t("settings.devDiagnosticsDesc")}`), `
          ${settingsItemControl()}
            <button class="btn-icon" id="dev-run-diagnostics" data-tooltip="${t("settings.devDiagnosticsTitle")}">${lucideIcon("stethoscope")}</button>
          </div>`)}
        ${settingsItemDivider()}
        ${settingsItemRow(settingsItemInfo(`${t("settings.devCloseTitle")}`, `${t("settings.devCloseDesc")}`), `
          ${settingsItemControl()}
            <button class="btn-icon btn-icon--danger" id="dev-close-mode" data-tooltip="${t("settings.devCloseBtn")}">${lucideIcon("x-circle")}</button>
          </div>`)}
      </div>
      <div class="settings-section-title">${lucideIcon("rotate-ccw", "lucide section-title-icon")} ${t("settings.devRestartTitle")}</div>
      ${settingsCard()}
        ${settingsItemRow(settingsItemInfo(`${t("settings.devRestartAppTitle")}`, `${t("settings.devRestartAppDesc")}`), `
          ${settingsItemControl()}
            <button class="btn-icon btn-icon--danger" id="dev-reset-state" data-tooltip="${t("settings.devRestartBtn")}">${lucideIcon("refresh-cw")}</button>
          </div>`)}
        ${settingsItemDivider()}
        ${settingsItemRow(settingsItemInfo(`${t("settings.devRestartServerTitle")}`, `${t("settings.devRestartServerDesc")}`), `
          ${settingsItemControl()}
            <button class="btn-icon btn-icon--danger" id="dev-restart-server" data-tooltip="${t("settings.devRestartBtn")}">${lucideIcon("refresh-cw")}</button>
          </div>`)}
      </div>`;

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: this.panels.developer });
    }

    // Demo mode toggle: persisting the flag is gated behind an explicit
    // confirmation — the forced English + light theme environment (applied by
    // the app-level subscription) only kicks in once the user agrees. Turning
    // it off is immediate; declining rolls the switch back.
    // Demo mode is session-scoped: it lives in memory + sessionStorage only
    // and is never persisted to the backend, so quitting the app (or starting
    // a new one) always comes back with demo mode off and the real language /
    // theme intact. A page reload within the same window re-activates it via
    // the sessionStorage marker (app.ts subscription).
    document.getElementById("demo-mode-toggle")?.addEventListener("change", async (e: Event) => {
      const input = e.target as HTMLInputElement;
      if (!input.checked) {
        setSettings({ ...getState().settings, demo_mode: "false" });
        sessionStorage.removeItem("encre-demo-mode");
        return;
      }
      // Revert the toggle immediately so it never shows "on" while the
      // confirmation dialog is still pending; enabling happens only on OK.
      input.checked = false;
      const ok = await Dialog.confirm(
        t("settings.demoModeConfirmTitle"),
        t("settings.demoModeConfirmBody"),
        { priority: "high", scope: "panel" },
      );
      if (ok) {
        setSettings({ ...getState().settings, demo_mode: "true" });
        sessionStorage.setItem("encre-demo-mode", "1");
        input.checked = true;
      }
    });

    document.getElementById("dev-close-mode")?.addEventListener("click", () => {
      setDevModeEnabled(false);
      this.updateSidebarNav();
      this.switchPanel("general");
    });

    document.getElementById("dev-open-devtools")?.addEventListener("click", () => {
      window.electronAPI?.toggleDevTools();
    });

    document.getElementById("dev-run-diagnostics")?.addEventListener("click", async () => {
      try {
        const api = window.electronAPI;
        if (!api?.getDiagnostics) {
          await Dialog.alert(t("settings.devDiagnosticsTitle"), t("settings.error"));
          return;
        }
        const report = await api.getDiagnostics();
        const lines = [
          `Encre Agent Desktop ${report.versions.desktop} / Agent ${report.versions.agent}`,
          `Data: ${report.dataDir}`,
          ...report.checks.map((c) => `${c.status.toUpperCase()} ${c.id}: ${c.detail}`),
          ...(report.crashCount > 0 ? [`Crash reports: ${report.crashCount} (${report.crashFile})`] : []),
        ];
        await Dialog.alert(t("settings.devDiagnosticsTitle"), lines.join("\n"));
      } catch (err) {
        await Dialog.alert(t("settings.devDiagnosticsTitle"), String(err));
      }
    });

    document.getElementById("dev-reset-state")?.addEventListener("click", async () => {
      const confirmed = await Dialog.confirm(t("settings.devRestartAppTitle"), t("settings.devRestartAppDesc"), { priority: "high", scope: "app" });
      if (!confirmed) return;
      localStorage.clear();
      location.reload();
    });

    document.getElementById("dev-restart-server")?.addEventListener("click", async () => {
      const running = getState().running;
      if (running) {
        const ok = await Dialog.confirm(t("settings.devRestartRunningTitle"), t("settings.devRestartRunningDesc"), { priority: "high", scope: "app" });
        if (!ok) return;
      }
        const confirmed = await Dialog.confirm(t("settings.devRestartTitle"), t("settings.devRestartServerDesc"), { priority: "high", scope: "app" });
      if (!confirmed) return;
        const prog = Dialog.progress(t("settings.devRestartProgressTitle"), "", { cancellable: false, scope: "app" });
      const cleanup = (window as any).electronAPI?.onRestartProgress?.((data: { progress: number }) => {
        const p = data.progress;
        let msg: string;
        if (p <= 20) msg = t("settings.devRestartPhaseKill");
        else if (p <= 50) msg = t("settings.devRestartPhasePort");
        else msg = t("settings.devRestartPhaseStart");
        prog.update(p, msg);
      });
      try {
        const result = await window.electronAPI?.restartService?.();
        if (result?.success) {
          prog.succeed(t("settings.devRestartSucceed"));
        } else {
          prog.fail(t("settings.devRestartFailed") + (result?.error ? ": " + result.error : ""));
        }
      } catch (err) {
        prog.fail(t("settings.devRestartFailed") + ": " + String(err));
      } finally {
        if (cleanup) cleanup();
      }
    });
  }

export function renderStorageImpl(this: any): void {
    this.panels.storage.innerHTML = `
      <div class="settings-section-title">${lucideIcon("hard-drive", "lucide section-title-icon")} ${t("settings.storage")}</div>
      ${settingsCard()}
        ${settingsItemRow(settingsItemInfo(`${t("settings.dataCenter")}`, `${t("settings.dataCenterDesc")}`), `
          ${settingsItemControl()}
            <button class="btn-icon" id="storage-open-data-center" data-tooltip="${t("settings.dataCenter")}">${lucideIcon("arrow-up-right")}</button>
          </div>`)}
      </div>

      <div class="settings-section-title">${lucideIcon("package", "lucide section-title-icon")} ${t("settings.storageMigration")}</div>
      ${settingsCard()}
        ${settingsItemRow(settingsItemInfo(`${t("settings.storageExportData")}`, `${t("settings.storageExportDataDesc")}`), `
          ${settingsItemControl()}
            <button class="btn-icon" id="storage-export-data" data-tooltip="${t("settings.storageExportData")}">${lucideIcon("arrow-up-right")}</button>
          </div>`)}
        ${settingsItemDivider()}
        ${settingsItemRow(settingsItemInfo(`${t("settings.storageImportData")}`, `${t("settings.storageImportDataDesc")}`), `
          ${settingsItemControl()}
            <button class="btn-icon" id="storage-import-data" data-tooltip="${t("settings.storageImportData")}">${lucideIcon("arrow-down-right")}</button>
          </div>`)}
      </div>

      <div class="settings-section-title">${lucideIcon("alert-triangle", "lucide section-title-icon")} ${t("settings.storageDangerZone")}</div>
      ${settingsCard()}
        ${settingsItemRow(settingsItemInfo(`${t("settings.storageSessions")}`, `${t("settings.storageSessionsDesc")}`), `
          ${settingsItemControl()}
            ${iconButton({ attrs: { id: "storage-clear-sessions" }, tooltip: t("settings.storageClearSessions") })}
          </div>`)}
      </div>`;

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: this.panels.storage });
    }

    // Data center: opens the Encre Agent Desktop Subwindow (ESD) page that
    // shows and manages the whole data tree (data directory + log viewer).
    document.getElementById("storage-open-data-center")?.addEventListener("click", async () => {
      await window.electronAPI?.openChildWindow("data-center", t("settings.dataCenter") || "Data Center");
    });

    // Clear sessions
    document.getElementById("storage-clear-sessions")?.addEventListener("click", async () => {
      const ok = await Dialog.confirm(t("common.confirmClearSessionsTitle"), t("common.confirmClearSessions"), { priority: "high", scope: "app" });
      if (ok) {
        send({ type: "clear_all_sessions" });
      }
    });

    // Export all data
    document.getElementById("storage-export-data")?.addEventListener("click", async () => {
      const ok = await Dialog.confirm(t("settings.storageExportTitle"), t("settings.storageExportConfirm"), { priority: "high", scope: "app" });
      if (ok) {
        send({ type: "export_data" } as any);
      }
    });

    // Import all data
    document.getElementById("storage-import-data")?.addEventListener("click", async () => {
      const api = window.electronAPI;
      if (!api?.pickFiles) return;
      const paths = await api.pickFiles();
      if (!paths || paths.length === 0) return;
      const mode = await this._chooseImportMode();
      if (!mode) return;
      send({ type: "import_data", zip_path: paths[0], mode } as any);
    });

    // Clear browser data
    document.getElementById("storage-clear-browser")?.addEventListener("click", async () => {
      const ok = await Dialog.confirm(t("settings.confirmClearBrowserDataTitle"), t("settings.confirmClearBrowserData"), { priority: "high", scope: "app" });
      if (ok) {
        window.electronAPI?.browserClearData?.();
      }
    });

  }

export function renderAboutImpl(this: any): void {
    const tFn = t;

    const legalLinks: Array<{ icon: string; label: string; key: string }> = [
      { icon: "file-text", label: tFn("settings.aboutLicense"), key: "license" },
      { icon: "shield", label: tFn("settings.aboutPrivacy"), key: "privacy" },
      { icon: "scroll", label: tFn("settings.aboutTerms"), key: "terms" },
      { icon: "file-signature", label: tFn("settings.aboutAgreement"), key: "agreement" },
      { icon: "book-open-check", label: tFn("settings.aboutContentRules"), key: "content-rules" },
      { icon: "heart", label: tFn("settings.aboutThanks"), key: "thanks" },
      { icon: "database", label: tFn("settings.aboutDataRules"), key: "data-rules" },
      { icon: "shield", label: tFn("settings.aboutMinors"), key: "minors" },
    ];

    const supportLinks: Array<{ icon: string; label: string; key: string }> = [
      { icon: "book-open", label: tFn("settings.aboutDocs"), key: "docs" },
      { icon: "bug", label: tFn("settings.aboutReportBug"), key: "report-bug" },
      { icon: "users", label: tFn("settings.aboutCommunity"), key: "community" },
      { icon: "mail", label: tFn("settings.aboutContact"), key: "contact" },
    ];

    const legalHtml = legalLinks.map((l: { icon: string; label: string; key: string }) => `
      <button class="about-link-row" type="button" data-link="${l.key}" data-label="${this.esc(l.label)}">
        <span class="about-link-icon"><i data-lucide="${l.icon}"></i></span>
        <span class="about-link-label">${l.label}</span>
        <span class="about-link-chevron"><i data-lucide="chevron-right"></i></span>
      </button>
    `).join(settingsItemDivider());

    const supportHtml = supportLinks.map((l: { icon: string; label: string; key: string }) => `
      <button class="about-link-row" type="button" data-link="${l.key}" data-label="${this.esc(l.label)}">
        <span class="about-link-icon"><i data-lucide="${l.icon}"></i></span>
        <span class="about-link-label">${l.label}</span>
        <span class="about-link-chevron"><i data-lucide="chevron-right"></i></span>
      </button>
    `).join(settingsItemDivider());

    const dv = this._versions?.desktop || APP_VERSION;
    const av = this._versions?.agent || APP_VERSION;

    this.panels.about.innerHTML = `
      <div class="about-banner">
        <div class="about-banner-title"></div>
      </div>

      <div class="about-info-card">
        <div class="about-info-row" data-key="version" data-version="agent">
          <span class="about-info-label">Encre Agent</span>
          <span class="about-info-value">v${av}</span>
        </div>
        ${settingsItemDivider()}
        <div class="about-info-row" data-key="version" data-version="desktop">
          <span class="about-info-label">Encre Agent Desktop</span>
          <span class="about-info-value">v${dv}</span>
        </div>

      </div>

      <div class="about-links-card">
        <div class="about-links-group-title">${tFn("settings.aboutLegalTitle")}</div>
        ${legalHtml}
        ${settingsItemDivider()}
        <div class="about-links-group-title">${tFn("settings.aboutSupportTitle")}</div>
        ${supportHtml}
        ${settingsItemDivider()}
        <button class="about-link-row" type="button" data-action="check-update">
          <span class="about-link-icon"><i data-lucide="refresh-cw"></i></span>
          <span class="about-link-label">${tFn("settings.aboutCheckUpdate")}</span>
          <span class="about-link-chevron"><i data-lucide="chevron-right"></i></span>
        </button>
      </div>

      <div class="about-copyright">${tFn("settings.copyright")}</div>`;

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: this.panels.about });
    }

    // Wire link row clicks.
    // Legal / policy rows are not web URLs: each key is an in-app ESD child
    // window view (see LEGAL_DOC_VIEWS in app.ts). A bare key is not a
    // parseable URL, so these rows must route through the ESD child window
    // rather than openRoutedLink.
    const legalDocViews: ReadonlySet<string> = new Set([
      "license", "privacy", "terms", "agreement",
      "content-rules", "thanks", "data-rules", "minors",
    ]);
    (this.panels.about as HTMLElement).querySelectorAll<HTMLButtonElement>(".about-link-row[data-link]").forEach((btn: HTMLButtonElement) => {
      btn.addEventListener("click", () => {
        const link = btn.getAttribute("data-link");
        if (link) {
          const label = btn.getAttribute("data-label") || link;
          if (legalDocViews.has(link)) {
            void window.electronAPI?.openChildWindow(link, label);
            return;
          }
          const urlMap: Record<string, string> = {
            "docs": "https://github.com/mf2023/Encre#readme",
            "report-bug": "https://github.com/mf2023/Encre/issues/new",
            "community": "https://github.com/mf2023/Encre/discussions",
            "contact": "mailto:dunimd@outlook.com",
          };
          openRoutedLink(urlMap[link] || link, label);
        }
      });
    });
  }


/**
 * Git workflow panel (global config, not per-workspace).
 *
 * Three settings drive the agent's git guidance (loop/phases/prompt.py):
 * - Branch prefix: prepended when the agent creates a new branch. Must end
 *   with "/" -- auto-appended on save when missing.
 * - Force push: whether the agent may run git push --force.
 * - Commit message instruction: how the AI should phrase commit messages.
 * Values persist to the ui overlay store via the global `configure` message
 * (same saveSetting path the General panel uses).
 */
export function renderGitImpl(this: any): void {
    const st = getState();
    const cfg = (st.settings || {}) as Record<string, unknown>;
    const prefix = typeof cfg.branch_prefix === "string" && cfg.branch_prefix !== "" ? cfg.branch_prefix : "ea/";
    const force = cfg.force_push === true || cfg.force_push === "true";
    const commit = typeof cfg.commit_message_instruction === "string" ? cfg.commit_message_instruction : "";

    this.panels.git.innerHTML = `
      <div class="settings-section-title">${lucideIcon("git-branch", "lucide section-title-icon")} ${t("settings.gitSettingsTitle")}</div>
      ${settingsCard()}
        ${settingsItemRow(settingsItemInfo(t("settings.gitPrefixTitle"), t("settings.gitPrefixDesc")), `
          ${settingsItemControl()}
            <input type="text" class="model-form-input" id="git-prefix-input" spellcheck="false"
                   value="${this.esc(prefix)}" style="min-width:220px" />
          </div>`)}
        ${settingsItemDivider()}
        ${settingsItemRow(settingsItemInfo(t("settings.gitForcePushTitle"), t("settings.gitForcePushDesc")), `
          ${settingsItemControl()}
            <label class="toggle-switch">
              <input type="checkbox" id="git-force-toggle" ${force ? "checked" : ""} />
              <span class="toggle-slider"></span>
            </label>
          </div>`)}
        ${settingsItemDivider()}
        ${settingsItemRow(settingsItemInfo(t("settings.gitCommitInstructionTitle"), t("settings.gitCommitInstructionDesc")), `
          ${settingsItemControl("", " settings-item-control--wide")}
            <div class="input-wrapper input-wrapper--dialog">
              <textarea class="setting-rich-text" id="git-commit-input" spellcheck="false"
                        rows="4" placeholder="${this.esc(t("settings.gitCommitInstructionPlaceholder"))}">${this.esc(commit)}</textarea>
            </div>
          </div>`, "", " settings-item-row--stacked")}
      </div>`;

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: this.panels.git });
    }

    // Wire the rich-text expand/collapse toggle (top-right, hover-revealed)
    // into the commit-instruction textarea.  This control is injected by
    // `attachInputExpand`, which the form-dialog path calls for free — but the
    // Git panel is an inline page, so we own the call here.  Idempotent, so
    // re-rendering the panel never duplicates the toggle.
    attachInputExpand(this.panels.git);

    const prefixEl = this.panels.git.querySelector("#git-prefix-input") as HTMLInputElement | null;
    const forceEl = this.panels.git.querySelector("#git-force-toggle") as HTMLInputElement | null;
    const commitEl = this.panels.git.querySelector("#git-commit-input") as HTMLTextAreaElement | null;

    // Branch prefix: persist on every keystroke; normalize the trailing "/"
    // on blur so typing isn't fought by an auto-appended slash mid-edit.
    prefixEl?.addEventListener("input", () => {
      this.saveSetting("branch_prefix", prefixEl.value.trim());
    });
    prefixEl?.addEventListener("blur", () => {
      let v = prefixEl.value.trim();
      if (v && !v.endsWith("/")) v = `${v}/`;
      if (prefixEl.value !== v) prefixEl.value = v;
      this.saveSetting("branch_prefix", v);
    });
    forceEl?.addEventListener("change", () => {
      this.saveSetting("force_push", forceEl.checked ? "true" : "false");
    });
    // Commit instruction: save-as-you-type (rich-text textarea).
    commitEl?.addEventListener("input", () => {
      this.saveSetting("commit_message_instruction", commitEl.value);
    });
}

/** Worktrees panel · per-workspace git worktree management.
 *
 *  Pick a workspace (dropdown in the table header) then list / add / remove its
 *  git worktrees.  The sub-agent git-worktree isolation toggle lives behind the
 *  section-title gear (same spot as the model panel's pool-settings gear).
 *  Every control
 *  here is the same primitive the other settings panels use: the shared
 *  dropdown for the workspace picker, the `model-table` list with `iconButton`
 *  row actions, `emptyCenter` for the empty / loading / error states,
 *  title-row `btn-icon` for "Add", `_showFormDialog` for the create form and
 *  the isolation dialog, and
 *  `Dialog.confirm` / `Dialog.alert` for confirmation and errors.  Operations
 *  hit the Python admin `/git/worktree/*` routes through the Electron
 *  `gitWorktree*` IPC bridge, so the repo is resolved from the workspace path
 *  on the backend.
 */
export function renderWorktreesImpl(this: any): void {
    const panel = this.panels.worktrees as HTMLElement | undefined;
    if (!panel) return;
    try {
    const workspaces = (Array.isArray(getState().workspaces) ? getState().workspaces : []) as Array<{ path: string; name: string }>;
    const active = (getState().activeWorkspace || "") as string;
    // Resolve the picker to a real path.  The dropdown visually falls back to
    // its first option when the current id is unknown, so `selected` must do
    // the same -- otherwise, when `activeWorkspace` is not set yet, the panel
    // would sit on the loading state forever and "Add" would silently no-op.
    const known = (p: string): boolean => !!p && workspaces.some((w) => w.path === p);
    const selected = known(this._wtWorkspace)
      ? this._wtWorkspace
      : (known(active) ? active : (workspaces[0]?.path || ""));
    const currentName = workspaces.find((w) => w.path === selected)?.name || selected;

    // Workspace picker rows follow the shared hint-bearing dropdown shape
    // (model name + provider): workspace name on the left, its concrete
    // directory as the dimmed trailing hint on the right. Names are not unique
    // by design, so the path is what tells two same-named workspaces apart.
    const wsOptions = workspaces.map((w) => ({
      id: w.path,
      label: w.name || w.path,
      hint: w.name && w.name !== w.path ? w.path : "",
    }));

    panel.innerHTML = `
      <div class="settings-section-title">
        ${lucideIcon("git-fork", "lucide section-title-icon")} ${t("settings.worktreesTitle")}
        <div class="worktrees-header-actions">
          ${this.renderDropdown("wt-workspace", wsOptions, selected, () => {}, "input-selector")}
          <button type="button" class="btn-icon" id="wt-add-btn" data-tooltip="${t("settings.worktreesAdd")}">
            ${lucideIcon("plus")}
          </button>
          <button type="button" class="btn-icon" id="wt-isolation-settings" data-tooltip="${t("settings.worktreesIsolationTitle")}">
            ${lucideIcon("settings")}
          </button>
        </div>
      </div>
      <div id="wt-list" class="settings-list-host">${loadingCenter()}</div>`;

    // The workspace picker is the dropdown's unified `.input-selector` variant
    // (rendered above through `renderDropdown(..., "input-selector")`), the
    // same variant the composer's model switcher uses — no post-render patching.

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: panel });
    }

    // The sub-agent git-worktree isolation toggle lives behind the section-title
    // gear (same spot as the model panel's pool-settings gear), not inline, to
    // keep the worktree table the focus of the panel.
    panel.querySelector("#wt-isolation-settings")?.addEventListener("click", () => {
      const on = (getState().settings?.worktree_isolation === true
        || getState().settings?.worktree_isolation === "true");
      const body = settingsCard(' style="margin-bottom:var(--space-3)"')
        + settingsItemRow(
          settingsItemInfo(t("settings.worktreesIsolationTitle"), t("settings.worktreesIsolationDesc")),
          `${settingsItemControl()}
            <label class="toggle-switch">
              <input type="checkbox" id="wt-isolation-toggle"${on ? " checked" : ""}>
              <span class="toggle-slider"></span>
            </label>
          </div>`,
        )
        + `</div>`;
      const { overlay } = this._showFormDialog(t("settings.worktreesIsolationTitle"), body, false, {
        footer: "none",
      });
      const toggle = overlay.querySelector("#wt-isolation-toggle") as HTMLInputElement | null;
      toggle?.addEventListener("change", (e: Event) => {
        this.saveSetting("worktree_isolation", (e.target as HTMLInputElement).checked ? "true" : "false");
      });
    });

    this.bindDropdown("wt-workspace", (val: string) => {
      this._wtWorkspace = val;
      this.renderWorktrees();
    });

    const listEl = panel.querySelector("#wt-list") as HTMLElement | null;

    const renderRows = (wts: WorktreeEntry[]): void => {
      if (!listEl) return;
      if (!wts.length) {
        listEl.innerHTML = emptyCenter(lucideIcon("git-fork") + `<span>${t("settings.worktreesEmpty")}</span>`);
        return;
      }
      const rows = wts.map((wt) => {
        const shortHead = (wt.head || "").slice(0, 7);
        const label = wt.branch
          || (wt.detached ? (shortHead ? `detached @ ${shortHead}` : "detached") : (wt.bare ? "bare" : (shortHead || "—")));
        return `
          <div class="model-table-row">
            <div class="model-cell-name">
              <div class="model-name-wrap">
                <span class="model-name-text" data-tooltip="${this.esc(wt.path)}">${this.esc(label)}</span>
              </div>
            </div>
            ${modelTableCell("provider")}
              <span class="skill-desc-text" data-tooltip="${this.esc(wt.path)}">${this.esc(wt.path)}</span>
            </div>
            ${modelTableCell("actions")}
              ${iconButton({ attrs: { "data-wt-remove": wt.path }, tooltip: t("settings.worktreesRemove") })}
            </div>
          </div>`;
      }).join("");
      listEl.innerHTML = settingsCard() + `
        <div class="model-table">
          <div class="model-table-header">
            ${modelTableCell("name")}${t("settings.name")}</div>
            ${modelTableCell("provider")}${t("settings.worktreesPathLabel")}</div>
            ${modelTableCell("actions")}${t("settings.actions")}</div>
          </div>
          ${rows}
        </div>` + "</div>";
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: listEl });
      }
      listEl.querySelectorAll<HTMLButtonElement>("[data-wt-remove]").forEach((btn) => {
        btn.addEventListener("click", async (e) => {
          e.stopPropagation();
          const wtPath = btn.getAttribute("data-wt-remove") || "";
          const ok = await Dialog.confirm(
            t("settings.worktreesRemove"),
            `${t("settings.worktreesRemoveConfirm")}\n${wtPath}`,
            { scope: "panel" },
          );
          if (!ok) return;
          btn.disabled = true;
          try {
            const res = await (window as any).electronAPI?.gitWorktreeRemove(selected, wtPath);
            if (res?.error) { Dialog.alert(t("settings.error"), res.error); return; }
            this._wtCache = null;
            this.renderWorktrees();
          } finally {
            btn.disabled = false;
          }
        });
      });
    };

    const loadList = async (): Promise<void> => {
      if (!listEl) return;
      if (!selected) {
        listEl.innerHTML = isDataLoading("workspaces", workspaces.length > 0)
          ? loadingCenter()
          : emptyCenter(lucideIcon("git-fork") + `<span>${t("settings.worktreesEmpty")}</span>`);
        return;
      }
      // Re-entering the panel (or a settings repaint) must not re-run the
      // query and flash the spinner: render the last result for this
      // workspace straight away.  The cache is dropped after add/remove.
      const cached = this._wtCache as { workspace: string; worktrees: WorktreeEntry[] } | undefined;
      if (cached && cached.workspace === selected) {
        renderRows(cached.worktrees);
        return;
      }
      listEl.innerHTML = loadingCenter();
      try {
        const res = await (window as any).electronAPI?.gitWorktreeList(selected);
        if (res?.error) {
          listEl.innerHTML = emptyCenter(lucideIcon("triangle-alert") + `<span>${this.esc(res.error)}</span>`);
          return;
        }
        const wts = (res?.worktrees || []) as WorktreeEntry[];
        this._wtCache = { workspace: selected, worktrees: wts };
        renderRows(wts);
      } catch (e) {
        listEl.innerHTML = emptyCenter(lucideIcon("triangle-alert") + `<span>${this.esc((e as Error).message)}</span>`);
      }
    };

    // Add-worktree: the shared form dialog (create it at a path, optionally
    // checking out a new branch there; an empty branch yields a detached
    // worktree at that path).
    panel.querySelector("#wt-add-btn")?.addEventListener("click", () => {
      if (!selected) return;
      const bodyHtml = `
        ${modelFormRow(`${modelFormLabel("wt-new-workspace")}${t("settings.worktreesWorkspaceTitle")}</label>
          <input type="text" id="wt-new-workspace" class="model-form-input" value="${this.esc(currentName)}" disabled />
        `)}
        ${modelFormRow(`${modelFormLabel("wt-new-path")}<span class="model-form-required">*</span>${t("settings.worktreesPathLabel")}</label>
          <input type="text" id="wt-new-path" class="model-form-input" spellcheck="false" placeholder="path/to/worktree" autocomplete="off" />
        `)}
        ${modelFormRow(`${modelFormLabel("wt-new-branch")}${t("settings.worktreesBranchLabel")}</label>
          <input type="text" id="wt-new-branch" class="model-form-input" spellcheck="false" placeholder="feature/my-branch" autocomplete="off" />
        `)}`;
      const { overlay, close } = this._showFormDialog(t("settings.worktreesAdd"), bodyHtml, false);
      const okBtn = overlay.querySelector("#dialog-form-ok") as HTMLButtonElement | null;
      if (okBtn) okBtn.textContent = t("settings.worktreesAdd");
      requestAnimationFrame(() => (overlay.querySelector("#wt-new-path") as HTMLInputElement | null)?.focus());
      okBtn?.addEventListener("click", async () => {
        const wtPath = (overlay.querySelector("#wt-new-path") as HTMLInputElement | null)?.value.trim() || "";
        const branch = (overlay.querySelector("#wt-new-branch") as HTMLInputElement | null)?.value.trim() || "";
        if (!wtPath) { Dialog.alert(t("settings.error"), t("settings.worktreesPathLabel")); return; }
        try {
          const res = await (window as any).electronAPI?.gitWorktreeAdd(selected, wtPath, branch || undefined);
          if (res?.error) { Dialog.alert(t("settings.error"), res.error); return; }
          this._wtCache = null;
          close();
          this.renderWorktrees();
        } catch (e) {
          Dialog.alert(t("settings.error"), (e as Error).message);
        }
      });
    });

    void loadList();
    } catch (e) {
      // Never let a Worktrees render error abort the whole settings init.
      panel.innerHTML = emptyCenter(lucideIcon("triangle-alert") + `<span>${this.esc((e as Error).message)}</span>`);
    }
}