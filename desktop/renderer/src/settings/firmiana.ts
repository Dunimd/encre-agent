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
 * Firmiana panel: the home of the personal agent's identity, model roles,
 * briefing, goals, scheduled tasks, watched sources, activity and
 * authorization, alongside the autonomy/memory controls, environment and
 * capability permissions, and the two graph editors (memory and work log).
 * Every personal-agent action goes through the product-layer Firmiana
 * protocol; every evolution control merge-writes through the backend admin
 * endpoint (`/evolution/config`). The work-log editor is a timeline SVG of
 * the memory corpus's supersede lineages fed from `/evolution/tree`, while
 * the memory graph editor opens the unchanged relationship-graph control.
 *
 * Every exported function receives the settings panel instance as `this`
 * and reads its evolution state (`_evolutionConfig`) and shared helpers
 * (dropdown rendering, escaping) from it.
 */
import { getIntlLocale, t } from "../features/i18n.js";
import {
  formatConfiguredDate,
  formatConfiguredTime,
  formatDateMs,
  formatDayKey,
  formatTimestamp,
  localDayKey,
} from "../core/format.js";
import { isDemoMode, demoModelName, demoItemName } from "../features/demo_mode.js";
import {
  authorizeFirmiana,
  goalAction,
  loadFirmianaStatus,
  taskAction,
  updateFirmianaProfile,
  watchAction,
} from "../features/firmiana/firmiana.js";
import { subscribe, getState, showToast } from "../core/state.js";
import { modelProviderDisplayNameImpl } from "../app-model-selector.js";
import type { DropdownOption } from "../ui/dropdown.js";
import type {
  FirmianaActivityItem,
  FirmianaAuthoritySnapshot,
  FirmianaBriefing,
  FirmianaGoal,
  FirmianaProfile,
  FirmianaStatusEvent,
  FirmianaTask,
  FirmianaWatch,
  FirmianaWatchTemplate,
  FirmianaWatchUpdate,
} from "../core/types.js";
import { CoreProvider } from "../features/datacenter/provider.js";
import { TracePage } from "../features/datacenter/trace.js";
import { emptyState, lucideIcon, settingsCard, settingsItemDivider, settingsItemInfo, settingsItemRow, settingsItemControl } from "../ui/primitives.js";
import { mountFirmianaScene } from "./firmiana-scene.js";

function _escHtml(value: unknown): string {
  return String(value ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c] || c
  ));
}

const _SCOPE_DESC_KEYS: Record<string, string> = {
  memory: "firmiana.scopeMemoryDesc",
  evolution: "firmiana.scopeEvolutionDesc",
  proactive: "firmiana.scopeProactiveDesc",
  files: "firmiana.scopeFilesDesc",
  browser: "firmiana.scopeBrowserDesc",
  computer: "firmiana.scopeComputerDesc",
  system: "firmiana.scopeSystemDesc",
};

function _scopeLabel(scope: string): string {
  const key = `firmiana.scope${scope.charAt(0).toUpperCase()}${scope.slice(1)}`;
  return t(key);
}

function _scopeDesc(scope: string, fallback = ""): string {
  const key = _SCOPE_DESC_KEYS[scope];
  return key ? t(key) : fallback;
}

const _GOAL_STATUS_KEYS: Record<string, string> = {
  active: "firmiana.goalStatusActive",
  paused: "firmiana.goalStatusPaused",
  done: "firmiana.goalStatusDone",
  dropped: "firmiana.goalStatusDropped",
};

const _ACTIVITY_KIND_KEYS: Record<string, string> = {
  goal_created: "firmiana.activityGoalCreated",
  goal_updated: "firmiana.activityGoalUpdated",
  goal_progress: "firmiana.activityGoalProgress",
  goal_completed: "firmiana.activityGoalCompleted",
  goal_paused: "firmiana.activityGoalPaused",
  goal_resumed: "firmiana.activityGoalResumed",
  goal_dropped: "firmiana.activityGoalDropped",
  task_created: "firmiana.activityTaskCreated",
  task_completed: "firmiana.activityTaskCompleted",
  task_failed: "firmiana.activityTaskFailed",
  task_paused: "firmiana.activityTaskPaused",
  task_resumed: "firmiana.activityTaskResumed",
  task_cancelled: "firmiana.activityTaskCancelled",
  message_sent: "firmiana.activityMessageSent",
  memory_requested: "firmiana.activityMemoryRequested",
  profile_updated: "firmiana.activityProfileUpdated",
  feedback: "firmiana.activityFeedback",
};

const _BRIEFING_KIND_KEYS: Record<string, string> = {
  goal_overdue: "firmiana.briefingGoalOverdue",
  goal_due_soon: "firmiana.briefingGoalDueSoon",
  goal_next_step: "firmiana.briefingGoalNext",
  task_failed: "firmiana.briefingTaskFailed",
  task_suspended: "firmiana.briefingTaskSuspended",
  watch_update: "firmiana.briefingWatchUpdate",
};

function _activityLabel(kind: string): string {
  const key = _ACTIVITY_KIND_KEYS[kind];
  return key ? t(key) : t("firmiana.activityUnknown");
}

/** Paint the "what needs me now" digest into the workbench todo tab. */
function renderFirmianaBriefing(root: HTMLElement, briefing?: FirmianaBriefing): void {
  const body = root.querySelector<HTMLElement>("#firmiana-briefing-body");
  if (!body) return;
  const items = (briefing?.items || []).slice(0, 6);
  if (!items.length) {
    body.innerHTML = `<div class="firmiana-muted">${_escHtml(t("firmiana.briefingEmpty"))}</div>`;
    return;
  }
  body.innerHTML = `<div class="model-table">${items.map((item) => {
    const kind = String(item.kind || "");
    const label = t(_BRIEFING_KIND_KEYS[kind] || "firmiana.activityUnknown");
    const detail = String(item.detail || "").trim();
    return `<div class="model-table-row">
      <div class="model-table-cell model-cell-provider">
        <div class="model-name-wrap">
          <span class="model-name-text">${_escHtml(item.title)}</span>
          ${detail ? `<span class="settings-item-desc">${_escHtml(detail.slice(0, 240))}</span>` : ""}
        </div>
      </div>
      <span class="model-active-tag">${_escHtml(label)}</span>
    </div>`;
  }).join("")}</div>`;
}

/** Paint Firmiana's scheduled tasks as a settings table. */
function renderFirmianaTasks(root: HTMLElement, tasks?: FirmianaTask[]): void {
  const body = root.querySelector<HTMLElement>("#firmiana-tasks-body");
  if (!body) return;
  const visible = (tasks || []).filter((task) => String(task.state || "").toUpperCase() !== "CANCELLED");
  if (!visible.length) {
    body.innerHTML = `<div class="firmiana-muted">${_escHtml(t("firmiana.tasksEmpty"))}</div>`;
    return;
  }
  const rows = visible.slice(0, 20).map((task) => {
    const failed = String(task.state || "").toUpperCase() === "FAILED";
    const suspended = !!task.suspended;
    const statusLabel = failed
      ? t("firmiana.briefingTaskFailed")
      : suspended
        ? t("firmiana.briefingTaskSuspended")
        : t("firmiana.goalStatusActive");
    const meta = [
      statusLabel,
      String(task.cron || "").trim(),
      String(task.last_result || "").trim().slice(0, 140),
    ].filter(Boolean).join(" · ");
    const actions = `
      ${suspended
        ? `<button type="button" class="btn-icon" data-task-op="resume" data-task-id="${_escHtml(task.id)}" data-tooltip="${_escHtml(t("firmiana.goalResume"))}" aria-label="${_escHtml(t("firmiana.goalResume"))}">${lucideIcon("play")}</button>`
        : `<button type="button" class="btn-icon" data-task-op="pause" data-task-id="${_escHtml(task.id)}" data-tooltip="${_escHtml(t("firmiana.goalPause"))}" aria-label="${_escHtml(t("firmiana.goalPause"))}">${lucideIcon("pause")}</button>`}
      <button type="button" class="btn-icon" data-task-op="cancel" data-task-id="${_escHtml(task.id)}" data-tooltip="${_escHtml(t("firmiana.taskCancel"))}" aria-label="${_escHtml(t("firmiana.taskCancel"))}">${lucideIcon("x")}</button>`;
    return `<div class="model-table-row" data-task-id="${_escHtml(task.id)}">
      <div class="model-table-cell model-cell-name">
        <div class="model-name-wrap"><span class="model-name-text">${_escHtml(task.name)}</span></div>
      </div>
      <div class="model-table-cell model-cell-provider">
        <span class="settings-item-desc">${_escHtml(meta)}</span>
      </div>
      <div class="model-table-cell model-cell-actions">${actions}</div>
    </div>`;
  }).join("");
  body.innerHTML = `<div class="model-table">
    <div class="model-table-header">
      <div class="model-table-cell model-cell-name">${_escHtml(t("firmiana.tasksTitle"))}</div>
      <div class="model-table-cell model-cell-provider">${_escHtml(t("settings.details"))}</div>
      <div class="model-table-cell model-cell-actions">${_escHtml(t("settings.actions"))}</div>
    </div>
    ${rows}
  </div>`;
}

/** Paint Firmiana's content subscriptions as one multi-row table. */
function renderFirmianaWatches(
  root: HTMLElement,
  watches?: FirmianaWatch[],
  updates?: FirmianaWatchUpdate[],
): void {
  const body = root.querySelector<HTMLElement>("#firmiana-watches-body");
  if (!body) return;
  const rows = watches || [];
  if (!rows.length) {
    body.innerHTML = `<div class="firmiana-muted">${_escHtml(t("firmiana.watchesEmpty"))}</div>`;
    return;
  }
  const latest = new Map<string, FirmianaWatchUpdate>();
  for (const update of updates || []) {
    if (!latest.has(update.watcher_id)) latest.set(update.watcher_id, update);
  }
  const rowsHtml = rows.slice(0, 50).map((watch) => {
    const metaParts = [watch.target, watch.template_id || watch.kind];
    const update = latest.get(watch.id);
    if (update) {
      metaParts.push(`${t("firmiana.briefingWatchUpdate")}: ${String(update.summary || "").slice(0, 120)}`);
    } else if (watch.last_error) {
      metaParts.push(String(watch.last_error).slice(0, 140));
    }
    const actions = `
      <button type="button" class="btn-icon" data-watch-op="check" data-watch-id="${_escHtml(watch.id)}" data-tooltip="${_escHtml(t("firmiana.watchCheck"))}" aria-label="${_escHtml(t("firmiana.watchCheck"))}">${lucideIcon("refresh-cw")}</button>
      <button type="button" class="btn-icon" data-watch-op="remove" data-watch-id="${_escHtml(watch.id)}" data-tooltip="${_escHtml(t("firmiana.watchRemove"))}" aria-label="${_escHtml(t("firmiana.watchRemove"))}">${lucideIcon("x")}</button>`;
    return `<div class="model-table-row" data-watch-id="${_escHtml(watch.id)}">
      <div class="model-table-cell model-cell-name">
        <div class="model-name-wrap"><span class="model-name-text">${_escHtml(watch.name || watch.target || watch.id)}</span></div>
      </div>
      <div class="model-table-cell model-cell-provider">
        <span class="settings-item-desc">${_escHtml(metaParts.filter(Boolean).join(" · "))}</span>
      </div>
      <div class="model-table-cell model-cell-actions">${actions}</div>
    </div>`;
  }).join("");
  body.innerHTML = `<div class="model-table">
    <div class="model-table-header">
      <div class="model-table-cell model-cell-name">${_escHtml(t("settings.name"))}</div>
      <div class="model-table-cell model-cell-provider">${_escHtml(t("settings.source"))}</div>
      <div class="model-table-cell model-cell-actions">${_escHtml(t("settings.actions"))}</div>
    </div>
    ${rowsHtml}
  </div>`;
}

/** Paint the user's long-running goals into the workbench todo tab. */
function renderFirmianaGoals(root: HTMLElement, goals?: FirmianaGoal[]): void {
  const body = root.querySelector<HTMLElement>("#firmiana-goals-body");
  if (!body) return;
  const visible = (goals || []).filter((goal) => goal.status !== "dropped");
  if (!visible.length) {
    body.innerHTML = `<div class="firmiana-muted">${_escHtml(t("firmiana.goalsEmpty"))}</div>`;
    return;
  }
  const rows = visible.slice(0, 20).map((goal) => {
    const progress = Math.max(0, Math.min(100, Number(goal.progress) || 0));
    const statusLabel = t(_GOAL_STATUS_KEYS[goal.status] || "firmiana.goalStatusActive");
    const meta: string[] = [`${statusLabel} · ${progress}%`];
    if (goal.next_step) meta.push(goal.next_step);
    else if (goal.detail) meta.push(goal.detail);
    if (goal.due_at) {
      let dueText = "";
      try {
        dueText = formatConfiguredDate(Number(goal.due_at) * 1000);
      } catch {
        dueText = "";
      }
      if (dueText) meta.push(t("firmiana.goalDue", { date: dueText }));
    }
    const actions = goal.status === "done"
      ? `<span class="firmiana-goal-done">${_escHtml(statusLabel)}</span>`
      : `
        ${goal.status === "paused"
          ? `<button type="button" class="btn-icon" data-goal-op="resume" data-goal-id="${_escHtml(goal.id)}" data-tooltip="${_escHtml(t("firmiana.goalResume"))}" aria-label="${_escHtml(t("firmiana.goalResume"))}">${lucideIcon("play")}</button>`
          : `<button type="button" class="btn-icon" data-goal-op="pause" data-goal-id="${_escHtml(goal.id)}" data-tooltip="${_escHtml(t("firmiana.goalPause"))}" aria-label="${_escHtml(t("firmiana.goalPause"))}">${lucideIcon("pause")}</button>`}
        <button type="button" class="btn-icon" data-goal-op="complete" data-goal-id="${_escHtml(goal.id)}" data-tooltip="${_escHtml(t("firmiana.goalComplete"))}" aria-label="${_escHtml(t("firmiana.goalComplete"))}">${lucideIcon("check")}</button>`;
    return `<div class="model-table-row" data-goal-id="${_escHtml(goal.id)}" data-goal-status="${_escHtml(goal.status)}">
      <div class="model-table-cell model-cell-name">
        <div class="model-name-wrap"><span class="model-name-text">${_escHtml(goal.title)}</span></div>
      </div>
      <div class="model-table-cell model-cell-provider">
        <span class="settings-item-desc">${_escHtml(meta.filter(Boolean).join(" · "))}</span>
      </div>
      <div class="model-table-cell model-cell-actions">${actions}</div>
    </div>`;
  }).join("");
  body.innerHTML = `<div class="model-table">
    <div class="model-table-header">
      <div class="model-table-cell model-cell-name">${_escHtml(t("firmiana.goalsTitle"))}</div>
      <div class="model-table-cell model-cell-provider">${_escHtml(t("settings.details"))}</div>
      <div class="model-table-cell model-cell-actions">${_escHtml(t("settings.actions"))}</div>
    </div>
    ${rows}
  </div>`;
}

/** Paint the unified Firmiana activity trail into the workbench activity tab. */
function renderFirmianaActivity(root: HTMLElement, activity?: FirmianaActivityItem[]): void {
  const body = root.querySelector<HTMLElement>("#firmiana-activity-body");
  if (!body) return;
  const items = activity || [];
  if (!items.length) {
    body.innerHTML = `<div class="firmiana-muted">${_escHtml(t("firmiana.activityEmpty"))}</div>`;
    return;
  }
  body.innerHTML = `<div class="model-table">${items.map((item) => {
    const kind = String(item.kind || "");
    const label = _activityLabel(kind);
    const title = String(item.title || "").trim();
    const detail = String(item.detail || "").trim();
    const showDetail = detail && !(kind === "message_sent") && detail !== title && detail !== kind;
    let when = "";
    if (item.ts) {
      try {
        when = formatConfiguredTime(Number(item.ts) * 1000);
      } catch {
        when = "";
      }
    }
    return `<div class="model-table-row" data-activity-kind="${_escHtml(kind)}">
      <div class="model-table-cell model-cell-name">
        <div class="model-name-wrap"><span class="model-name-text">${_escHtml(label)}</span></div>
      </div>
      <div class="model-table-cell model-cell-provider">
        <div class="model-name-wrap">
          ${title ? `<span>${_escHtml(title)}</span>` : ""}
          ${showDetail ? `<span class="settings-item-desc">${_escHtml(detail)}</span>` : ""}
        </div>
      </div>
      <div class="model-table-cell model-cell-actions">${_escHtml(when)}</div>
    </div>`;
  }).join("")}</div>`;
}

/** One capability's awareness toggle: an ordinary settings row beside its scope. */
function _envToggleRow(key: string, titleKey: string, descKey: string, checked: boolean): string {
  return settingsItemRow(
    settingsItemInfo(_escHtml(t(titleKey)), _escHtml(t(descKey))),
    `${settingsItemControl()}<label class="toggle-switch">
      <input type="checkbox" data-firmiana-toggle="${_escHtml(key)}" ${checked ? "checked" : ""} />
      <span class="toggle-slider"></span>
    </label></div>`,
  );
}

function _fileExcludeList(raw: unknown): string[] {
  if (Array.isArray(raw)) {
    return raw.map((item) => String(item ?? "").trim()).filter(Boolean);
  }
  return String(raw ?? "").split(/[\r\n,;]+/).map((item) => item.trim()).filter(Boolean);
}

/** Management row opening the excluded-path editor (same row shape as every other setting). */
function _fileExcludeRow(): string {
  return settingsItemRow(
    settingsItemInfo(
      _escHtml(t("settings.evolutionEnvFileExcludeTitle")),
      _escHtml(t("settings.evolutionEnvFileExcludeDesc")),
    ),
    `${settingsItemControl()}<button type="button" class="btn-icon" id="firmiana-env-file-excludes-open" data-tooltip="${_escHtml(t("settings.configure"))}">${lucideIcon("arrow-up-right")}</button></div>`,
  );
}

/** Paint the capability ledger with the same settings-card rows as device permissions. */
function renderFirmianaAuthority(
  root: ParentNode,
  authority?: FirmianaAuthoritySnapshot,
  cfg?: Record<string, any>,
): void {
  const host = root.querySelector<HTMLElement>("#firmiana-authority-body");
  if (!host) return;
  const current = { ...FIRMIANA_CONFIG_DEFAULTS, ...(cfg || {}) };
  const scopes = authority?.scopes ?? [];
  if (!scopes.length) {
    host.innerHTML = `${settingsCard()}<div class="firmiana-muted">${_escHtml(t("firmiana.authorityEmpty"))}</div></div>`;
    return;
  }
  const blocks = scopes.map((item) => {
    const scope = String(item.scope || "");
    const granted = item.granted === true;
    const rows = [settingsItemRow(
      settingsItemInfo(_escHtml(_scopeLabel(scope)), _escHtml(_scopeDesc(scope, item.description))),
      `${settingsItemControl()}<label class="toggle-switch">
        <input type="checkbox" data-firmiana-grant-scope="${_escHtml(scope)}" ${granted ? "checked" : ""} />
        <span class="toggle-slider"></span>
      </label></div>`,
    )];
    // App awareness and file awareness are plain sibling rows in the same card,
    // visually identical to every other permission row.
    if (scope === "computer") {
      rows.push(_envToggleRow("env_app_scan", "settings.evolutionEnvApp", "settings.evolutionEnvAppDesc", current.env_app_scan === true));
    } else if (scope === "files") {
      rows.push(_envToggleRow("env_file_scan", "settings.evolutionEnvFile", "settings.evolutionEnvFileDesc", current.env_file_scan === true));
      rows.push(_fileExcludeRow());
    }
    return rows.join(settingsItemDivider());
  });
  host.innerHTML = `${settingsCard()}${blocks.join(settingsItemDivider())}</div>`;
}

/** Excluded-path editor sub-view inside the grants dialog, using standard form styles. */
function renderFirmianaExcludesEditor(root: ParentNode, cfg?: Record<string, any>): void {
  const host = root.querySelector<HTMLElement>("#firmiana-authority-body");
  if (!host) return;
  const list = _fileExcludeList(cfg?.env_file_exclude_paths);
  host.innerHTML = `<div class="firmiana-excludes-editor">
    ${settingsCard()}
      ${settingsItemRow(
        settingsItemInfo(_escHtml(t("settings.evolutionEnvFileExcludeTitle")), _escHtml(t("settings.evolutionEnvFileExcludeDesc"))),
        `${settingsItemControl("", " settings-item-control--wide")}
          <div class="input-wrapper input-wrapper--dialog">
            <textarea id="firmiana-env-file-excludes" class="setting-rich-text firmiana-excludes-input" rows="6" spellcheck="false">${_escHtml(list.join("\n"))}</textarea>
          </div>
        </div>`,
        "",
        " settings-item-row--stacked",
      )}
    </div>
    <div class="firmiana-excludes-actions">
      <button type="button" class="btn btn-sm" id="firmiana-excludes-back">${_escHtml(t("dialog.cancel"))}</button>
      <button type="button" class="btn btn-sm btn--primary" id="firmiana-excludes-save">${_escHtml(t("dialog.save"))}</button>
    </div>
  </div>`;
}

/** Capability ledger sub-page, mirroring General -> device permissions. */
export function _openFirmianaAuthorityEditorImpl(this: any): void {
  const open = async (): Promise<void> => {
    const status = await loadFirmianaStatus();
    const { overlay } = this._showFormDialog(
      t("firmiana.authorityTitle"),
      `<div id="firmiana-authority-body"></div>`,
      true,
      { back: true, footer: "none" },
    );
    let currentAuthority = status?.authority;
    let view: "scopes" | "excludes" = "scopes";
    const currentCfg = (): Record<string, any> => ({ ...FIRMIANA_CONFIG_DEFAULTS, ...(this._evolutionConfig || {}) });
    const paint = (authority?: FirmianaAuthoritySnapshot): void => {
      if (authority) currentAuthority = authority;
      if (view === "excludes") renderFirmianaExcludesEditor(overlay, currentCfg());
      else renderFirmianaAuthority(overlay, currentAuthority, currentCfg());
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: overlay });
      }
    };
    paint(currentAuthority);
    overlay.addEventListener("click", async (ev: Event) => {
      const target = ev.target as HTMLElement;
      const openExcludes = target.closest<HTMLElement>("#firmiana-env-file-excludes-open");
      if (openExcludes) {
        view = "excludes";
        paint();
        const field = overlay.querySelector("#firmiana-env-file-excludes") as HTMLTextAreaElement | null;
        field?.focus();
        return;
      }
      if (target.closest<HTMLElement>("#firmiana-excludes-back")) {
        view = "scopes";
        paint(currentAuthority);
        return;
      }
      const saveBtn = target.closest<HTMLButtonElement>("#firmiana-excludes-save");
      if (!saveBtn) return;
      const textarea = overlay.querySelector("#firmiana-env-file-excludes") as HTMLTextAreaElement | null;
      if (!textarea) return;
      const paths = _fileExcludeList(textarea.value).filter((item, index, arr) => arr.indexOf(item) === index);
      saveBtn.disabled = true;
      const saved = await this._saveEvolutionConfig("env_file_exclude_paths", JSON.stringify(paths));
      saveBtn.disabled = false;
      if (!saved) {
        showToast(t("settings.firmianaSaveFailed"), "", "error", "Firmiana");
        return;
      }
      view = "scopes";
      if (overlay.isConnected) paint(currentAuthority);
    });
    overlay.addEventListener("change", async (ev: Event) => {
      const target = ev.target as HTMLInputElement;
      const grantInput = target.closest<HTMLInputElement>("input[data-firmiana-grant-scope]");
      if (grantInput) {
        const scope = grantInput.dataset.firmianaGrantScope || "";
        if (!scope) return;
        const granted = grantInput.checked;
        grantInput.disabled = true;
        const result = await authorizeFirmiana(scope, granted, "settings toggle");
        if (!result?.ok) {
          grantInput.checked = !granted;
          grantInput.disabled = false;
          showToast(t("settings.firmianaSaveFailed"), "", "error", "Firmiana");
          return;
        }
        const next = await loadFirmianaStatus();
        if (overlay.isConnected) paint(next?.authority);
        return;
      }
      const envInput = target.closest<HTMLInputElement>("input[data-firmiana-toggle]");
      if (!envInput) return;
      const key = envInput.dataset.firmianaToggle || "";
      if (!key) return;
      envInput.disabled = true;
      const saved = await this._saveEvolutionConfig(key, envInput.checked);
      if (!saved) {
        envInput.checked = this._evolutionConfig[key] === true;
        showToast(t("settings.firmianaSaveFailed"), "", "error", "Firmiana");
      }
      envInput.disabled = false;
      if (overlay.isConnected) paint(currentAuthority);
    });
  };
  void open();
}

/** One day bucket of the backend `belief_flow` projection. */
interface BeliefDay {
  date: string;
  strengthened: number;
  weakened: number;
  recalled: number;
}

type RunTone = "success" | "error" | "info" | "warning" | "neutral";

const _RUN_KINDS: Record<string, { icon: string; labelKey: string }> = {
  conversation: { icon: "message-square", labelKey: "settings.evolutionKindConversation" },
  memory_groom: { icon: "sprout", labelKey: "settings.evolutionKindMemoryGroom" },
  self_directed: { icon: "compass", labelKey: "settings.evolutionKindSelfDirected" },
  commitment: { icon: "flag", labelKey: "settings.evolutionKindCommitment" },
  speak: { icon: "message-circle", labelKey: "settings.evolutionKindSpeak" },
  wake: { icon: "sparkles", labelKey: "settings.evolutionKindWake" },
  task: { icon: "calendar-plus", labelKey: "settings.evolutionKindTask" },
  verify: { icon: "badge-check", labelKey: "settings.evolutionKindVerify" },
};

const _RUN_STATUS: Record<string, { tone: RunTone; labelKey: string }> = {
  ok: { tone: "success", labelKey: "settings.evolutionStatusOk" },
  completed: { tone: "success", labelKey: "settings.evolutionStatusCompleted" },
  scheduled: { tone: "info", labelKey: "settings.evolutionStatusScheduled" },
  verified: { tone: "success", labelKey: "settings.evolutionStatusVerified" },
  missing: { tone: "error", labelKey: "settings.evolutionStatusMissing" },
  failed: { tone: "error", labelKey: "settings.evolutionStatusFailed" },
  error: { tone: "error", labelKey: "settings.evolutionStatusFailed" },
  running: { tone: "info", labelKey: "settings.evolutionStatusRunning" },
  pending: { tone: "info", labelKey: "settings.evolutionStatusPending" },
  cancelled: { tone: "neutral", labelKey: "settings.evolutionStatusCancelled" },
};

const _ORIGIN_KEYS: Record<string, string> = {
  autonomy: "settings.evolutionOriginAutonomy",
  insight_distill: "settings.evolutionOriginInsight",
  insight_curate: "settings.evolutionOriginInsight",
  consolidation: "settings.evolutionOriginInsight",
  explicit_suggestion: "settings.evolutionOriginGuided",
  env_scan: "settings.evolutionOriginEnv",
  session_observation: "settings.evolutionOriginSession",
  agent_tool: "settings.evolutionOriginAgent",
  deep_learning: "settings.evolutionOriginDeep",
  commitment_wake: "settings.evolutionOriginCommitment",
};

function _localDayKey(date: Date): string {
  return localDayKey(date.getTime());
}

function _shortDate(date: string): string {
  return formatDayKey(date);
}

function _dayNumber(date: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
  return match ? match[3] : date;
}

function _dayLabel(key: string, todayKey: string): string {
  if (!key) return "—";
  if (key === todayKey) return t("settings.evolutionDayToday");
  if (key === localDayKey(Date.now() - 86_400_000)) return t("settings.evolutionDayYesterday");
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(key);
  if (!match) return key;
  try {
    const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
    const weekday = new Intl.DateTimeFormat(getIntlLocale(), { weekday: "short", timeZone: "UTC" }).format(date);
    return `${formatDayKey(key)} ${weekday}`;
  } catch {
    return formatDayKey(key);
  }
}

function _normalizeRunStatus(raw: unknown): string {
  const value = String(raw ?? "").trim();
  if (!value) return "";
  const tail = value.includes(".") ? value.slice(value.lastIndexOf(".") + 1) : value;
  return tail.toLowerCase();
}

function _runKindMeta(kind: unknown): { icon: string; label: string } {
  const key = String(kind ?? "").trim().toLowerCase();
  const meta = _RUN_KINDS[key];
  if (meta) return { icon: meta.icon, label: t(meta.labelKey) };
  const readable = key.replace(/[_-]+/g, " ").trim();
  return { icon: "activity", label: readable || t("settings.evolutionKindDefault") };
}

function _runStatusMeta(status: unknown): { tone: RunTone; label: string; icon: string } | null {
  const key = _normalizeRunStatus(status);
  if (!key) return null;
  const meta = _RUN_STATUS[key];
  if (meta) {
    const icon = meta.tone === "success"
      ? "check"
      : meta.tone === "error"
        ? "x"
        : meta.tone === "info"
          ? "clock"
          : meta.tone === "warning"
            ? "clock"
            : "minus-circle";
    return { tone: meta.tone, label: t(meta.labelKey), icon };
  }
  const readable = key.replace(/[_-]+/g, " ").trim();
  return { tone: "neutral", label: readable.charAt(0).toUpperCase() + readable.slice(1), icon: "minus-circle" };
}

function _originLabel(origin: string): string {
  const key = _ORIGIN_KEYS[origin];
  if (key) return t(key);
  return origin ? origin.replace(/[_-]+/g, " ") : "—";
}

function _deficitChip(text: string): string {
  const patterns: Array<[RegExp, string]> = [
    [/^buffer\s+(\d+)\s*>=\s*(\d+)$/i, "settings.evolutionDeficitBuffer"],
    [/^duplicate pairs\s+(\d+)$/i, "settings.evolutionDeficitDuplicates"],
    [/^stale unconfirmed\s+(\d+)$/i, "settings.evolutionDeficitStale"],
    [/^orphan nodes\s+(\d+)$/i, "settings.evolutionDeficitOrphans"],
    [/^arbitration pending\s+(\d+)\s*>=\s*(\d+)$/i, "settings.evolutionDeficitArbitration"],
  ];
  for (const [pattern, key] of patterns) {
    const match = pattern.exec(text.trim());
    if (!match) continue;
    if (match[2] !== undefined) return t(key, { n: match[1], max: match[2] });
    return t(key, { n: match[1] });
  }
  return text;
}

function _runReasonText(kind: string, reason: unknown): string {
  const raw = String(reason ?? "").trim();
  if (!raw) return "";
  if (kind === "memory_groom") {
    return raw
      .split(";")
      .map((part) => part.trim())
      .filter(Boolean)
      .map((part) => _deficitChip(part))
      .join(" · ");
  }
  const commitment = /^commitment due:\s*(.+)$/i.exec(raw);
  if (commitment) {
    return t("settings.evolutionCommitmentDue", { id: commitment[1] });
  }
  return raw;
}

/** Human-readable outcome counters stored on a work-log run (maintenance +
 * arbitration results), so a grooming row shows what actually changed. */
function _runRecordText(run: Record<string, any>): string {
  const parts: string[] = [];
  const push = (source: unknown, key: string, labelKey: string): void => {
    if (!source || typeof source !== "object") return;
    const value = Number((source as Record<string, unknown>)[key] || 0);
    if (value > 0) parts.push(t(labelKey, { n: String(value) }));
  };
  const maintenance = run?.maintenance;
  push(maintenance, "promoted", "settings.evolutionRecordPromoted");
  push(maintenance, "merges_queued", "settings.evolutionRecordMerges");
  push(maintenance, "archived", "settings.evolutionRecordArchived");
  push(maintenance, "evicted", "settings.evolutionRecordEvicted");
  push(maintenance, "queued", "settings.evolutionRecordQueued");
  push(maintenance, "applied", "settings.evolutionRecordApplied");
  const arbitration = run?.arbitration;
  push(arbitration, "done", "settings.evolutionRecordArbitrated");
  push(arbitration, "dropped", "settings.evolutionRecordDropped");
  push(arbitration, "remaining", "settings.evolutionRecordPending");
  const turns = Number(run?.turns || 0);
  if (turns > 0) parts.push(t("settings.evolutionRecordTurns", { n: String(turns) }));
  return parts.join(" · ");
}

/**
 * Draw the growth card from the backend `belief_flow` projection.
 *
 * Two real series, nothing synthetic: a confirmation-rate ring and the
 * confidence-history deltas (beliefs confirmed versus corrected).  The plot is
 * a responsive CSS column grid (one column per day) instead of a fixed-width
 * SVG, so the chart always fills the card and its bars never stretch or clip.
 * Styling lives in `270-firmiana.css` so the card inherits the active skin.
 */
function _beliefCard(flow: unknown): string {
  const source = (flow || {}) as { buckets?: unknown };
  const days: BeliefDay[] = Array.isArray(source.buckets)
    ? source.buckets.map((bucket: any) => ({
      date: String(bucket?.date || ""),
      strengthened: Number(bucket?.strengthened) || 0,
      weakened: Number(bucket?.weakened) || 0,
      recalled: Number(bucket?.recalled) || 0,
    }))
    : [];
  const strengthened = days.reduce((sum, day) => sum + day.strengthened, 0);
  const weakened = days.reduce((sum, day) => sum + day.weakened, 0);
  const recalled = days.reduce((sum, day) => sum + day.recalled, 0);
  if (days.length === 0 || strengthened + weakened + recalled === 0) {
    return `<section class="evo-growth">
      <div class="evo-section-head"><h3 class="evo-section-title">${_escHtml(t("settings.evolutionGrowthTitle"))}</h3></div>
      ${emptyState("sprout", t("settings.evolutionGrowthEmpty"))}
    </section>`;
  }
  const outcomes = strengthened + weakened;
  const ratio = outcomes > 0 ? strengthened / outcomes : 0;
  const rate = outcomes > 0 ? `${Math.round(ratio * 100)}%` : "—";
  const circumference = 2 * Math.PI * 32;
  const dash = ratio * circumference;
  const peak = Math.max(1, ...days.map((day) => Math.max(day.strengthened, day.weakened)));
  const lastIndex = days.length - 1;
  const columns = days.map((day, index) => {
    const up = day.strengthened > 0 ? Math.max(5, (day.strengthened / peak) * 50) : 0;
    const down = day.weakened > 0 ? Math.max(5, (day.weakened / peak) * 50) : 0;
    const tip = `${_shortDate(day.date)} · ${t("settings.evolutionEvidenceConfirmed")} ${day.strengthened} · ${t("settings.evolutionEvidenceContradicted")} ${day.weakened} · ${t("settings.evolutionEvidenceRetrieved")} ${day.recalled}`;
    return {
      belief: `<div class="evo-col evo-col--belief" title="${_escHtml(tip)}">
        ${up > 0 ? `<span class="evo-bar is-up" style="height:${up.toFixed(1)}%"></span>` : ""}
        ${down > 0 ? `<span class="evo-bar is-down" style="height:${down.toFixed(1)}%"></span>` : ""}
      </div>`,
      label: `<span class="evo-day-label${index === lastIndex ? " is-today" : ""}">${_escHtml(_dayNumber(day.date))}</span>`,
    };
  });
  const metric = (labelKey: string, value: string, tone: string, dot: string): string => `
    <div class="evo-metric">
      <span class="evo-metric-label"><i class="evo-stat-dot ${dot}"></i>${_escHtml(t(labelKey))}</span>
      <b class="evo-metric-value${tone ? ` ${tone}` : ""}">${_escHtml(value)}</b>
    </div>`;
  const ring = `<div class="evo-ring" title="${_escHtml(`${t("settings.evolutionEvidenceRate")} ${rate}`)}">
    <svg viewBox="0 0 80 80" aria-hidden="true">
      <circle class="evo-ring-track" cx="40" cy="40" r="32"></circle>
      <circle class="evo-ring-fill" cx="40" cy="40" r="32" style="stroke-dasharray:${dash.toFixed(2)} ${(circumference - dash).toFixed(2)}"></circle>
    </svg>
    <div class="evo-ring-center">
      <b class="evo-ring-value">${_escHtml(rate)}</b>
      <span class="evo-ring-label">${_escHtml(t("settings.evolutionEvidenceRate"))}</span>
    </div>
  </div>`;
  return `<section class="evo-growth">
    <div class="evo-section-head">
      <h3 class="evo-section-title">${_escHtml(t("settings.evolutionGrowthTitle"))}</h3>
      <span class="evo-section-count">${_escHtml(t("settings.evolutionGrowthWindow", { n: String(days.length) }))}</span>
      <span class="evo-section-range">${_escHtml(_shortDate(days[0].date))} — ${_escHtml(_shortDate(days[lastIndex].date))}</span>
    </div>
    <div class="evo-growth-body">
      ${ring}
      <div class="evo-growth-main">
        <div class="evo-metrics">
          ${metric("settings.evolutionEvidenceConfirmed", String(strengthened), "is-up", "is-up")}
          ${metric("settings.evolutionEvidenceContradicted", String(weakened), weakened > 0 ? "is-down" : "", "is-down")}
          ${metric("settings.evolutionEvidenceRetrieved", String(recalled), "", "is-recall")}
        </div>
        <div class="evo-chart">
          <div class="evo-chart-head">
            <span class="evo-chart-title">${_escHtml(t("settings.evolutionGrowthBelief"))}</span>
            <span class="evo-legend">
              <span><i class="evo-swatch is-up"></i>${_escHtml(t("settings.evolutionGrowthBeliefConfirm"))}</span>
              <span><i class="evo-swatch is-down"></i>${_escHtml(t("settings.evolutionGrowthBeliefCorrect"))}</span>
            </span>
          </div>
          <div class="evo-plot-cols evo-plot-cols--belief" style="--evo-days:${days.length}">${columns.map((column) => column.belief).join("")}</div>
          <div class="evo-plot-label-grid" style="--evo-days:${days.length}">${columns.map((column) => column.label).join("")}</div>
        </div>
      </div>
    </div>
  </section>`;
}

type FirmianaConfigValue = string | number | boolean | string[];

interface FirmianaField {
  key: string;
  titleKey: string;
  descKey: string;
  kind: "bool" | "select" | "time";
  options: ValueOptions;
  /** Optional second key rendered beside the primary select (quiet hours). */
  pairKey?: string;
  /** Select only: persisted value -> option id shown in the picker.  Models
   *  persist a model id while their options are keyed by registry index. */
  toOptionId?: (value: string) => string;
  /** Select only: picked option id -> persisted value (inverse of above). */
  fromOptionId?: (optionId: string) => string;
}

const FIRMIANA_CONFIG_DEFAULTS: Record<string, FirmianaConfigValue> = {
  env_app_scan: false,
  env_file_scan: false,
  env_file_exclude_paths: [],
  autonomy_enabled: true,
  autonomy_daily_budget: 6,
  autonomy_quiet_start: 0,
  autonomy_quiet_end: 7,
  autonomy_idle_after: 1800,
  autonomy_max_turns: 8,
  autonomy_tick: 600,
  decision_model: "",
  execution_model: "",
  consolidation_interval_hours: 6,
  autonomy_tool_mode: "readonly",
  autonomy_tool_budget: 24,
};

const firmianaDropdownId = (key: string): string => `evo-cfg-${key.replace(/_/g, "-")}`;
/** Base option tables per dropdown (never the per-value synthesized variant). */
const firmianaDropdownOptions = new Map<string, DropdownOption[]>();
/** Formatter for values outside a dropdown's table, kept beside its base options. */
const firmianaDropdownLabelFor = new Map<string, ((value: string) => string) | undefined>();
const firmianaDropdownKeys = new Map<string, string>();
/** Per-dropdown persisted-value <-> option-id translation (model picker only). */
const firmianaDropdownMaps = new Map<string, Pick<FirmianaField, "toOptionId" | "fromOptionId"> | undefined>();

/** An option table that also knows how to label a value it does not list. */
type ValueOptions = DropdownOption[] & { labelFor?: (value: string) => string };

/** Tag a fixed option table with the formatter for out-of-table values. */
function withLabelFor(options: DropdownOption[], labelFor: (value: string) => string): ValueOptions {
  return Object.assign(options, { labelFor });
}

/**
 * Append the stored value when the option table does not list it (a config
 * edited by hand, an older default).  The synthesized row keeps the field's
 * unit -- a bare ``1200`` next to "30 min" entries reads like a different kind
 * of number.
 */
function withCurrentOption(
  options: DropdownOption[],
  value: string,
  labelFor?: (value: string) => string,
): DropdownOption[] {
  if (!value || options.some((option) => option.id === value)) return options;
  return [...options, { id: value, label: labelFor ? labelFor(value) : value }];
}

/** The model id an entry stores (role models are persisted by id). */
const firmianaModelId = (model: any): string => String(model?.model_id ?? model?.name ?? "");

/**
 * Option id of one model row: the flat registry index, exactly the contract the
 * automation "execution model" picker uses.  A model *id* is not unique — two
 * providers may expose the same id (and therefore the same display name) — so
 * an id-keyed option makes the two rows indistinguishable and the selection
 * jumps to the wrong one.  The index is unique by construction and maps back to
 * a model id through {@link firmianaModelIdAt}.
 */
function firmianaModelOptionId(modelId: string): string {
  const models = getState().modelConfigs || [];
  const index = models.findIndex((model: any) => model.enabled !== false && firmianaModelId(model) === modelId);
  return index >= 0 ? String(index) : "";
}

/** The model id behind an option id produced by {@link firmianaModelOptionId}. */
function firmianaModelIdAt(optionId: string): string {
  const models = getState().modelConfigs || [];
  const model = models[Number(optionId)];
  return model ? firmianaModelId(model) : "";
}

/**
 * Commit one evolution dropdown selection.  The picked option id is translated
 * back into the value the config stores — the identity for every field except
 * the model picker, which keys rows by registry index — then merge-written.
 * Shared by the first render and the reload pass that replaces the wrappers.
 *
 * The write is authoritative, not optimistic: the backend clamps every field
 * and refuses unknown keys, so a rejected save restores the previous value on
 * screen instead of leaving the panel showing something the engine never got.
 */
async function commitEvolutionSelection(
  ctx: any,
  id: string,
  optionId: string,
  key: string,
  panel: HTMLElement,
): Promise<void> {
  const map = firmianaDropdownMaps.get(id);
  const value = map?.fromOptionId ? map.fromOptionId(optionId) : optionId;
  ctx._evolutionConfig[key] = value;
  const saved = await ctx._saveEvolutionConfig(key, value);
  if (saved) return;
  notifyEvolutionSaveFailed();
  syncEvolutionDropdown(ctx, id, key, panel, String(ctx._evolutionConfig[key] ?? ""));
}

/** Report a rejected evolution write (the value was rolled back). */
function notifyEvolutionSaveFailed(): void {
  showToast(t("settings.firmianaSaveFailed"), "", "error", "Settings");
}

/** Re-render one evolution dropdown from the current state (rollback path). */
function syncEvolutionDropdown(ctx: any, id: string, key: string, panel: HTMLElement, value: string): void {
  const options = firmianaDropdownOptions.get(id);
  const wrap = panel.querySelector(`#${id}-wrap`);
  if (!options || !wrap) return;
  const map = firmianaDropdownMaps.get(id);
  const optionId = map?.toOptionId ? map.toOptionId(value) : value;
  const current = withCurrentOption(options, optionId, firmianaDropdownLabelFor.get(id));
  wrap.outerHTML = ctx.renderDropdown(id, current, optionId, () => {});
  ctx.bindDropdown(id, (picked: string) => {
    void commitEvolutionSelection(ctx, id, picked, key, panel);
  });
}

function updateFirmianaStatusLight(panel: HTMLElement, status: FirmianaStatusEvent["status"]): void {
  const light = panel.querySelector<HTMLElement>("#firmiana-status-light");
  if (!light) return;
  const engine = (status?.engine || {}) as Record<string, any>;
  const proactive = (engine.proactive || {}) as Record<string, any>;
  const governor = status?.governor;
  const enabled = proactive.enabled !== false;
  const running = governor?.running === true;
  const liveLoops = Number(governor?.live_loops || 0);
  const inFlight = proactive.in_flight === true;
  const state = !enabled ? "paused" : running && (liveLoops > 0 || inFlight) ? "online" : "waiting";
  light.dataset.state = state;
  const label = state === "online"
    ? inFlight ? t("settings.firmianaLightRunning") : t("settings.firmianaLightOnline")
    : state === "waiting"
      ? t("settings.firmianaLightWaiting")
      : t("settings.firmianaLightPaused");
  light.title = state === "online"
    ? label
    : state === "waiting"
      ? t("settings.firmianaLightWaitingDesc")
      : t("settings.firmianaLightPausedDesc");
  light.setAttribute("aria-label", label);
}

function updateFirmianaAutonomySummary(panel: HTMLElement, cfg: Record<string, any>): void {
  const budget = panel.querySelector<HTMLElement>("#firmiana-stat-autonomy");
  if (!budget) return;
  const spent = Number(budget.dataset.spent || 0);
  const cap = Number(cfg.autonomy_daily_budget ?? 6);
  const capLabel = cap > 0 ? String(cap) : t("settings.firmianaUnitPaused");
  budget.innerHTML = `${spent}<small> / ${capLabel}</small>`;
}

export function renderFirmianaPanelImpl(this: any): void {
    const panel = this.panels.firmiana as HTMLElement;
    const cfg = { ...FIRMIANA_CONFIG_DEFAULTS, ...this._evolutionConfig } as Record<string, any>;
    // Same contract as the automation "execution model" picker: the option id
    // is the flat registry index (unique), the label is the model name and the
    // provider rides along as the hint.  Keying options by model *id* made two
    // providers exposing the same id collapse into one row and the selection
    // land on the wrong model; the persisted value stays a model id.
    const models = getState().modelConfigs || [];
    const modelOptions: DropdownOption[] = models
      .map((model: any, index: number) => ({ model, index }))
      .filter(({ model }) => model.enabled !== false)
      .map(({ model, index }) => ({
        id: String(index),
        label: isDemoMode() ? demoModelName(model.model_id) : String(model.name || model.model_id || ""),
        hint: modelProviderDisplayNameImpl.call(null, index),
      }));
    const defaultModelId = modelOptions.length ? firmianaModelIdAt(modelOptions[0].id) : "";
    const modelMap = { toOptionId: firmianaModelOptionId, fromOptionId: firmianaModelIdAt };
    for (const key of ["decision_model", "execution_model"] as const) {
      const stored = String(cfg[key] ?? "");
      if (defaultModelId && (!stored || !firmianaModelOptionId(stored))) {
        cfg[key] = defaultModelId;
      }
    }
    const unit = (key: string, value: number): string => t(key, { n: String(value) });
    const numbered = (values: number[], unitKey: string): ValueOptions =>
      withLabelFor(
        values.map((value) => ({ id: String(value), label: unit(unitKey, value) })),
        (value) => unit(unitKey, Number(value)),
      );
    /** Seconds rendered in the largest unit that still reads naturally. */
    const formatSeconds = (total: number): string => {
      if (!Number.isFinite(total) || total <= 0) return String(total);
      if (total >= 3600) return unit("settings.firmianaUnitHours", Math.round((total / 3600) * 10) / 10);
      if (total >= 60) return unit("settings.firmianaUnitMinutes", Math.round((total / 60) * 10) / 10);
      return unit("settings.firmianaUnitSeconds", total);
    };
    const duration = (entries: Array<[number, string]>): ValueOptions => {
      const byValue = new Map(entries.map(([value, label]) => [String(value), label]));
      return withLabelFor(
        entries.map(([value, label]) => ({ id: String(value), label })),
        (value) => byValue.get(value) ?? formatSeconds(Number(value)),
      );
    };
    // A zero budget is the "pause autonomy" setting, not "0 runs": the
    // governor's rolling budget refuses every run once the cap reaches zero.
    const budgetOptions: ValueOptions = numbered([1, 3, 6, 12, 24], "settings.firmianaUnitRuns");
    budgetOptions.unshift({ id: "0", label: t("settings.firmianaUnitPaused") });

    const boolField = (key: string, titleKey: string, descKey: string): FirmianaField => ({
      key, titleKey, descKey, kind: "bool", options: [],
    });
    const selectField = (
      key: string, titleKey: string, descKey: string, options: ValueOptions, pairKey?: string,
      map?: Pick<FirmianaField, "toOptionId" | "fromOptionId">,
    ): FirmianaField => ({ key, titleKey, descKey, kind: "select", options, pairKey, ...map });

    // The model picker sits at the very top of the settings body: which model
    // handles decisions and which one executes work are the first choices.
    const modelGroup: { titleKey: string; icon: string; fields: FirmianaField[] } = {
      titleKey: "settings.firmianaGroupModels",
      icon: "cpu",
      fields: [
        selectField("decision_model", "settings.firmianaDecisionModel", "settings.firmianaDecisionModelDesc",
          modelOptions, undefined, modelMap),
        selectField("execution_model", "settings.firmianaExecutionModel", "settings.firmianaExecutionModelDesc",
          modelOptions, undefined, modelMap),
      ],
    };
    const groups: Array<{ titleKey: string; icon: string; fields: FirmianaField[] }> = [
      {
        titleKey: "settings.firmianaGroupAutonomy",
        icon: "zap",
        fields: [
          boolField("autonomy_enabled", "settings.firmianaAutonomyEnabled", "settings.firmianaAutonomyEnabledDesc"),
          selectField("autonomy_daily_budget", "settings.firmianaAutonomyBudget", "settings.firmianaAutonomyBudgetDesc",
            budgetOptions),
          { key: "autonomy_quiet_start", pairKey: "autonomy_quiet_end", titleKey: "settings.firmianaQuietRange", descKey: "settings.firmianaQuietRangeDesc", kind: "time", options: [] as ValueOptions },
          selectField("autonomy_tool_mode", "settings.firmianaAutonomyTools", "settings.firmianaAutonomyToolsDesc", [
            { id: "readonly", label: t("settings.firmianaToolReadonly") },
            { id: "write", label: t("settings.firmianaToolWrite") },
          ]),
          selectField("autonomy_idle_after", "settings.firmianaIdleAfter", "settings.firmianaIdleAfterDesc",
            duration([
              [1800, unit("settings.firmianaUnitMinutes", 30)],
              [3600, unit("settings.firmianaUnitHours", 1)],
              [7200, unit("settings.firmianaUnitHours", 2)],
              [21600, unit("settings.firmianaUnitHours", 6)],
            ])),
          selectField("autonomy_max_turns", "settings.firmianaMaxTurns", "settings.firmianaMaxTurnsDesc",
            numbered([4, 8, 16, 32], "settings.firmianaUnitTurns")),
          selectField("autonomy_tick", "settings.firmianaTick", "settings.firmianaTickDesc",
            duration([
              [60, unit("settings.firmianaUnitMinutes", 1)],
              [300, unit("settings.firmianaUnitMinutes", 5)],
              [600, unit("settings.firmianaUnitMinutes", 10)],
              [1800, unit("settings.firmianaUnitMinutes", 30)],
              [3600, unit("settings.firmianaUnitHours", 1)],
            ])),
          selectField("consolidation_interval_hours", "settings.firmianaConsolidationInterval", "settings.firmianaConsolidationIntervalDesc",
            numbered([1, 3, 6, 12, 24], "settings.firmianaUnitHours")),
          selectField("autonomy_tool_budget", "settings.firmianaAutonomyToolBudget", "settings.firmianaAutonomyToolBudgetDesc",
            numbered([0, 12, 24, 48, 100], "settings.firmianaUnitCalls")),
        ],
      },
    ];

    const renderSelect = (key: string, options: ValueOptions, map?: Pick<FirmianaField, "toOptionId" | "fromOptionId">): string => {
      const id = firmianaDropdownId(key);
      const stored = String(cfg[key] ?? "");
      // Option ids are not always the persisted value (the model picker keys
      // rows by registry index so duplicate model ids stay distinct); the
      // mapping is registered with the dropdown so the reload path and the
      // change handler apply the same translation.
      const value = map?.toOptionId ? map.toOptionId(stored) : stored;
      const current = withCurrentOption(options, value, options.labelFor);
      firmianaDropdownOptions.set(id, options);
      firmianaDropdownLabelFor.set(id, options.labelFor);
      firmianaDropdownKeys.set(id, key);
      firmianaDropdownMaps.set(id, map);
      return this.renderDropdown(id, current, value, () => {});
    };

    // One binding for every evolution dropdown: the picked option id is
    // translated back to the persisted value first (identity for every field
    // except the model picker), then merge-written.
    const bindEvolutionSelect = (id: string, key: string): void => {
      this.bindDropdown(id, (optionId: string) => {
        void commitEvolutionSelection(this, id, optionId, key, panel);
      });
    };

    const renderTimePicker = (key: string): string => {
      const hour = Math.max(0, Math.min(23, Math.round(Number(cfg[key]) || 0)));
      const value = `${String(hour).padStart(2, "0")}:00`;
      const cells = Array.from({ length: 24 }, (_, i) => {
        const h = String(i).padStart(2, "0");
        return `<div class="settings-dropdown-item time-picker-cell${i === hour ? " selected" : ""}" data-hour="${i}">${h}</div>`;
      }).join("");
      return `<div class="settings-dropdown-wrap auto-trigger-time firmiana-time-picker" data-time-key="${_escHtml(key)}">
        <button class="settings-dropdown-trigger auto-time-trigger" type="button" data-value="${value}">
          <span class="auto-time-value">${value}</span>${lucideIcon("chevron-down", "lucide settings-dropdown-chevron")}
        </button>
        <div class="settings-dropdown time-picker-dropdown">
          <div class="time-picker-grid"><div class="time-picker-col">${cells}</div></div>
        </div>
      </div>`;
    };

    const renderField = (field: FirmianaField): string => {
      const info = settingsItemInfo(t(field.titleKey), t(field.descKey));
      if (field.kind === "bool") {
        const checked = cfg[field.key] !== false;
        return settingsItemRow(info, `${settingsItemControl()}
          <label class="toggle-switch">
            <input type="checkbox" data-firmiana-toggle="${field.key}" ${checked ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
        </div>`);
      }
      if (field.kind === "time") {
        return settingsItemRow(info, `${settingsItemControl()}
          <div class="firmiana-time-pickers">${renderTimePicker(field.key)}<span class="firmiana-range-separator">—</span>${field.pairKey ? renderTimePicker(field.pairKey) : ""}</div>
        </div>`);
      }
      const pair = field.pairKey
        ? `<span class="firmiana-range-separator">–</span>${renderSelect(field.pairKey, field.options)}`
        : "";
      return settingsItemRow(info, `${settingsItemControl()}
        <div class="firmiana-time-range">${renderSelect(field.key, field.options, field)}${pair}</div>
      </div>`);
    };

    const managementRow = (id: string, titleKey: string, descKey: string): string =>
      settingsItemRow(
        settingsItemInfo(t(titleKey), t(descKey)),
        `${settingsItemControl()}<button type="button" class="btn-icon" id="${id}" data-tooltip="${t(titleKey)}">${lucideIcon("arrow-up-right")}</button></div>`,
      );

    const groupHtml = (group: { titleKey: string; icon: string; fields: FirmianaField[] }): string => `
      <div class="settings-section-title">
        ${lucideIcon(group.icon, "lucide section-title-icon")}
        ${t(group.titleKey)}
      </div>
      ${settingsCard()}${group.fields.map(renderField).join(settingsItemDivider())}</div>`;

    panel.innerHTML = `
      <section class="firmiana-settings-scene" aria-hidden="true"></section>
      <section class="firmiana-id-card" aria-label="Firmiana">
        <div class="firmiana-id-main">
          <div class="firmiana-id-avatar" aria-hidden="true">
            <svg viewBox="4.4 6.4 23.2 19.2" fill="none" aria-hidden="true"><circle cx="11" cy="16" r="3.4" fill="currentColor"/><circle cx="21" cy="16" r="3.4" fill="currentColor"/></svg>
          </div>
          <div class="firmiana-id-heading">
            <div class="firmiana-id-name-row">
              <h1 class="firmiana-id-name">Firmiana</h1>
              <span class="firmiana-id-state">
                <span class="firmiana-status-light" id="firmiana-status-light" data-state="waiting" role="status" aria-label="${t("settings.firmianaLightWaiting")}" title="${t("settings.firmianaLightWaiting")}"></span>
              </span>
            </div>
          </div>
          <button type="button" class="btn-icon" id="firmiana-open-workbench"
            data-tooltip="${t("settings.firmianaOpenWorkbench")}" aria-label="${t("settings.firmianaOpenWorkbench")}">${lucideIcon("arrow-up-right")}</button>
        </div>
        <div class="firmiana-id-stats">
          <div class="firmiana-id-stat"><span>${t("firmiana.statLongTerm")}</span><b id="firmiana-stat-long-term">—</b></div>
          <div class="firmiana-id-stat"><span>${t("firmiana.statBuffer")}</span><b id="firmiana-stat-buffer">—</b></div>
          <div class="firmiana-id-stat"><span>${t("firmiana.statPending")}</span><b id="firmiana-stat-pending">—</b></div>
          <div class="firmiana-id-stat"><span>${t("settings.firmianaStatAutonomy")}</span><b id="firmiana-stat-autonomy">—</b></div>
        </div>
      </section>
      ${settingsCard()}
        ${settingsItemRow(
          settingsItemInfo(t("firmiana.profileStyleLabel"), t("firmiana.profileStyleDesc")),
          `${settingsItemControl()}<div id="firmiana-profile-style-slot" class="firmiana-profile-select-slot"></div></div>`,
        )}
        ${settingsItemDivider()}
        ${settingsItemRow(
          settingsItemInfo(t("firmiana.profileProactivityLabel"), t("firmiana.profileProactivityDesc")),
          `${settingsItemControl()}<div id="firmiana-profile-proactivity-slot" class="firmiana-profile-select-slot"></div></div>`,
        )}
      </div>
      ${groupHtml(modelGroup)}
      ${groups.map((group) => groupHtml(group)).join("")}
      <div class="settings-section-title">
        ${lucideIcon("shield", "lucide section-title-icon")}
        ${t("firmiana.authorityTitle")}
      </div>
      ${settingsCard()}
        ${settingsItemRow(
          settingsItemInfo(t("firmiana.authorityTitle"), t("firmiana.authorityRowDesc")),
          `${settingsItemControl()}<button type="button" class="btn-icon" id="firmiana-authority-open" data-tooltip="${t("settings.configure")}">${lucideIcon("arrow-up-right")}</button></div>`,
        )}
      </div>
      <div class="settings-section-title">
        ${lucideIcon("history", "lucide section-title-icon")}
        ${t("settings.firmianaGroupData")}
      </div>
      ${settingsCard()}
        ${managementRow("firmiana-work-log-open", "settings.evolutionGraph", "settings.evolutionGraphDesc")}
        ${settingsItemDivider()}
        ${managementRow("evo-graph-open", "settings.memoryGraph", "settings.memoryGraphDesc")}
      </div>`;

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: panel });
    }
    mountFirmianaScene(panel.querySelector<HTMLElement>(".firmiana-settings-scene"));
    updateFirmianaAutonomySummary(panel, cfg);

    panel.querySelector("#firmiana-open-workbench")?.addEventListener("click", () => {
      window.dispatchEvent(new CustomEvent("open-firmiana-overlay"));
    });
    const handleFirmianaToggle = async (input: HTMLInputElement): Promise<void> => {
      const key = input.dataset.firmianaToggle || "";
      // Hold the switch until the write lands: two overlapping writes on one
      // key would race, and the loser would silently win on the backend.
      input.disabled = true;
      const saved = await this._saveEvolutionConfig(key, input.checked);
      input.disabled = false;
      if (!saved) {
        // ``_saveEvolutionConfig`` restored the stored value; mirror it.
        input.checked = this._evolutionConfig[key] !== false;
        notifyEvolutionSaveFailed();
      }
      updateFirmianaAutonomySummary(panel, this._evolutionConfig);
    };
    panel.querySelector("#firmiana-authority-open")?.addEventListener("click", () => {
      _openFirmianaAuthorityEditorImpl.call(this);
    });
    panel.querySelectorAll<HTMLElement>(".firmiana-time-picker").forEach((wrap) => {
      const key = wrap.dataset.timeKey || "";
      if (!key) return;
      const trigger = wrap.querySelector<HTMLButtonElement>(".settings-dropdown-trigger");
      const dropdown = wrap.querySelector<HTMLElement>(".settings-dropdown");
      trigger?.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const open = dropdown?.classList.contains("open");
        panel.querySelectorAll(".settings-dropdown.open").forEach((dd) => dd.classList.remove("open"));
        if (!open) dropdown?.classList.add("open");
      });
      wrap.querySelectorAll<HTMLElement>("[data-hour]").forEach((cell) => {
        cell.addEventListener("click", (ev) => {
          ev.stopPropagation();
          const hour = Number(cell.dataset.hour || 0);
          const value = `${String(hour).padStart(2, "0")}:00`;
          if (trigger) {
            trigger.dataset.value = value;
            const label = trigger.querySelector(".auto-time-value");
            if (label) label.textContent = value;
          }
          wrap.querySelectorAll(".time-picker-cell").forEach((c) => c.classList.toggle("selected", c === cell));
          dropdown?.classList.remove("open");
          void (async () => {
            const saved = await this._saveEvolutionConfig(key, String(hour));
            if (!saved) showToast(t("settings.firmianaSaveFailed"), "", "error", "Firmiana");
            updateFirmianaAutonomySummary(panel, this._evolutionConfig);
          })();
        });
      });
    });
    panel.addEventListener("click", (ev) => {
      const target = ev.target as HTMLElement;
      if (target.closest(".firmiana-time-picker")) return;
      panel.querySelectorAll(".firmiana-time-picker .settings-dropdown.open").forEach((dd) => dd.classList.remove("open"));
    });
    panel.querySelector("#evo-graph-open")?.addEventListener("click", () => this._openMemoryEditor());
    panel.querySelector("#firmiana-work-log-open")?.addEventListener("click", () => _openEvolutionEditorImpl.call(this));

    panel.querySelectorAll<HTMLInputElement>("[data-firmiana-toggle]").forEach((input) => {
      if (input.closest("#firmiana-authority-body")) return;
      input.addEventListener("change", () => void handleFirmianaToggle(input));
    });

    for (const group of [modelGroup, ...groups]) {
      for (const field of group.fields) {
        if (field.kind !== "select") continue;
        bindEvolutionSelect(firmianaDropdownId(field.key), field.key);
      }
    }

    let disposed = false;
    let profileControlsBound = false;
    const bindProfileSelect = (
      slotId: string,
      dropdownId: string,
      options: ValueOptions,
      current: string,
      patchKey: "style" | "proactivity",
    ): void => {
      const slot = panel.querySelector<HTMLElement>(`#${slotId}`);
      if (!slot) return;
      slot.innerHTML = this.renderDropdown(dropdownId, options, current, () => {});
      this.bindDropdown(dropdownId, (optionId: string) => {
        void (async () => {
          const result = await updateFirmianaProfile({ [patchKey]: optionId });
          if (!result?.ok) {
            showToast(t("firmiana.profileSaveFailed"), "", "error", "Firmiana");
            profileControlsBound = false;
            const status = await loadFirmianaStatus();
            if (status) applyPersonal(status);
          }
        })();
      });
    };
    const bindProfileControls = (profile?: FirmianaProfile): void => {
      if (profileControlsBound || !profile) return;
      const styleLabels: Record<string, string> = {
        balanced: t("firmiana.styleBalanced"),
        concise: t("firmiana.styleConcise"),
        warm: t("firmiana.styleWarm"),
        direct: t("firmiana.styleDirect"),
      };
      const styleOptions: ValueOptions = withLabelFor(
        Object.keys(styleLabels).map((id) => ({ id, label: styleLabels[id] })),
        (value) => styleLabels[value] || value,
      );
      const proactivityLabels: Record<string, string> = {
        quiet: t("firmiana.proactivityQuiet"),
        balanced: t("firmiana.proactivityBalanced"),
        active: t("firmiana.proactivityActive"),
      };
      const proactivityOptions: ValueOptions = withLabelFor(
        Object.keys(proactivityLabels).map((id) => ({ id, label: proactivityLabels[id] })),
        (value) => proactivityLabels[value] || value,
      );
      bindProfileSelect(
        "firmiana-profile-style-slot",
        "firmiana-profile-style",
        styleOptions,
        profile.style || "balanced",
        "style",
      );
      bindProfileSelect(
        "firmiana-profile-proactivity-slot",
        "firmiana-profile-proactivity",
        proactivityOptions,
        profile.proactivity || "balanced",
        "proactivity",
      );
      profileControlsBound = true;
    };
    const applyPersonal = (status: FirmianaStatusEvent["status"]): void => {
      if (!status) return;
      const profile: FirmianaProfile = status.profile || {
        name: "Firmiana",
        style: "balanced",
        proactivity: "balanced",
      };
      const name = String(profile.name || "Firmiana");
      const heading = panel.querySelector<HTMLElement>(".firmiana-id-name");
      if (heading) heading.textContent = name;
      const avatar = panel.querySelector<HTMLElement>(".firmiana-id-card");
      if (avatar) avatar.setAttribute("aria-label", name);
      bindProfileControls(profile);
    };
    const refreshStatus = async (): Promise<void> => {
      if (disposed) return;
      const status = await loadFirmianaStatus();
      if (disposed || !status) return;
      const engine = (status.engine || {}) as Record<string, any>;
      const unreadable = engine.memory_unreadable === true;
      const memoryHint = unreadable ? t("settings.firmianaStatUnreadable") : "";
      const setNumber = (id: string, value: unknown, hint?: string): void => {
        const node = panel.querySelector<HTMLElement>(`#${id}`);
        if (!node) return;
        const numeric = Number(value);
        const known = value !== null && value !== undefined && Number.isFinite(numeric);
        node.textContent = known ? String(numeric) : "—";
        if (hint) node.setAttribute("title", hint);
        else node.removeAttribute("title");
      };
      setNumber("firmiana-stat-long-term", unreadable ? null : engine.long_term, memoryHint);
      setNumber("firmiana-stat-buffer", unreadable ? null : engine.buffer, memoryHint);
      setNumber("firmiana-stat-pending", engine.arbitration_pending ?? status.pending_tasks?.length);
      const budget = panel.querySelector<HTMLElement>("#firmiana-stat-autonomy");
      if (budget) {
        budget.dataset.spent = String(Number(status.governor?.autonomy_runs_today) || 0);
        updateFirmianaAutonomySummary(panel, this._evolutionConfig);
      }
      renderFirmianaAuthority(panel, status.authority, { ...FIRMIANA_CONFIG_DEFAULTS, ...(this._evolutionConfig || {}) });
      applyPersonal(status);
      updateFirmianaStatusLight(panel, status);
    };
    void refreshStatus();
    const statusTimer = window.setInterval(() => void refreshStatus(), 10_000);
    const observer = new MutationObserver(() => {
      if (panel.classList.contains("active")) {
        void refreshStatus();
      } else {
        disposed = true;
        window.clearInterval(statusTimer);
        observer.disconnect();
      }
    });
    observer.observe(panel, { attributes: true, attributeFilter: ["class"] });

    void this._loadEvolutionConfig(panel);
  }

/** Fetch the shared evolution config and reconcile every registered row. */
export async function _loadEvolutionConfigImpl(this: any, panel: HTMLElement): Promise<void> {
    try {
      const res = await window.electronAPI?.adminFetch("/evolution/config");
      if (!res?.ok || !res.body) return;
      const cfg = JSON.parse(res.body);
      if (!cfg || typeof cfg !== "object") return;
      this._evolutionConfig = { ...this._evolutionConfig, ...cfg };
      const enabledModels = (getState().modelConfigs || []).filter((model: any) => model.enabled !== false);
      const fallbackModel = firmianaModelId(enabledModels[0]);
      // Validity is "an enabled model with this id exists", not "this id is a
      // unique option" — the picker keys rows by registry index instead.
      for (const key of ["decision_model", "execution_model"] as const) {
        const currentModel = String(this._evolutionConfig[key] ?? "");
        if (fallbackModel && (!currentModel || !firmianaModelOptionId(currentModel))) {
          (this._evolutionConfig as Record<string, unknown>)[key] = fallbackModel;
          cfg[key] = fallbackModel;
          void this._saveEvolutionConfig(key, fallbackModel);
        }
      }
      for (const input of panel.querySelectorAll<HTMLInputElement>("[data-firmiana-toggle]")) {
        const key = input.dataset.firmianaToggle || "";
        if (key in cfg) input.checked = cfg[key] !== false;
      }
      for (const [id, options] of firmianaDropdownOptions) {
        const key = firmianaDropdownKeys.get(id) || "";
        const wrap = panel.querySelector(`#${id}-wrap`);
        if (!wrap) continue;
        const map = firmianaDropdownMaps.get(id);
        const stored = String(cfg[key] ?? "");
        const value = map?.toOptionId ? map.toOptionId(stored) : stored;
        // The map holds the base table, so re-running this pass never stacks
        // synthesized rows.
        const current = withCurrentOption(options, value, firmianaDropdownLabelFor.get(id));
        wrap.outerHTML = this.renderDropdown(id, current, value, () => {});
      }
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: panel });
      }
      // Re-bind after replacing the dropdown wrappers with fresh markup.
      for (const [id] of firmianaDropdownOptions) {
        const key = firmianaDropdownKeys.get(id) || "";
        this.bindDropdown(id, (optionId: string) => {
          void commitEvolutionSelection(this, id, optionId, key, panel);
        });
      }
      updateFirmianaAutonomySummary(panel, this._evolutionConfig);
    } catch {
      // Keep the rendered defaults; the next panel visit retries the load.
    }
    // Prefetch the evolution tree so opening the graph card paints instantly.
    try {
      const res = await window.electronAPI?.adminFetch("/evolution/tree");
      if (res?.ok && res.body) {
        const data = JSON.parse(res.body);
        if (data && typeof data === "object") this._evolutionTreeCache = data;
      }
    } catch {
      /* the graph card fetches on open when the prefetch failed */
    }
  }

/** Merge-write one evolution key through the admin endpoint.
 *
 * Resolves ``true`` when the backend stored the value.  The endpoint clamps
 * every field (an out-of-range value answers 400, an unavailable store 503)
 * and ignores keys it does not know, so the caller must not treat the click as
 * the save: on ``false`` the previous value is restored on screen and the user
 * is told, instead of the panel drifting away from the engine until the next
 * reload.
 */
export async function _saveEvolutionConfigImpl(this: any, key: string, value: unknown): Promise<boolean> {
    const previous = this._evolutionConfig?.[key];
    if (this._evolutionConfig) this._evolutionConfig[key] = value;
    const qs = `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`;
    try {
      const res = await window.electronAPI?.adminFetch(`/evolution/config?${qs}`);
      if (!res?.ok) {
        if (this._evolutionConfig) this._evolutionConfig[key] = previous;
        return false;
      }
      // The response echoes the stored config: adopt the clamped value so the
      // panel shows what the engine actually reads.
      try {
        const stored = JSON.parse(res.body || "{}");
        if (stored && typeof stored === "object" && key in stored && this._evolutionConfig) {
          this._evolutionConfig[key] = stored[key];
        }
      } catch {
        /* a body-less reply still means the write landed */
      }
      return true;
    } catch {
      if (this._evolutionConfig) this._evolutionConfig[key] = previous;
      return false;
    }
  }

/** The unified Firmiana workbench dialog: pending reminders, goals, scheduled
 * tasks, content subscriptions and activity live in tabs beside the existing
 * growth overview, run timeline and per-run session trace. Fed by the
 * product-layer status protocol + `/evolution/tree`; opened from the Firmiana
 * panel's Work log row. */
export function _openEvolutionEditorImpl(this: any): void {
    const esc = (v: unknown): string => this.esc(String(v ?? ""));
    const bodyHtml = `<div class="firmiana-workbench">
      <nav class="firmiana-wb-sidebar" role="tablist" aria-orientation="vertical" aria-label="${esc(t("settings.evolutionGraph"))}">
        <button type="button" class="firmiana-wb-nav active" role="tab" aria-selected="true" data-wb-tab="todo">${lucideIcon("list-todo", "lucide")}<span>${esc(t("firmiana.workbenchTodo"))}</span></button>
        <button type="button" class="firmiana-wb-nav" role="tab" aria-selected="false" data-wb-tab="watch">${lucideIcon("rss", "lucide")}<span>${esc(t("firmiana.watchesTitle"))}</span></button>
        <button type="button" class="firmiana-wb-nav" role="tab" aria-selected="false" data-wb-tab="activity">${lucideIcon("activity", "lucide")}<span>${esc(t("firmiana.activityTitle"))}</span></button>
        <button type="button" class="firmiana-wb-nav" role="tab" aria-selected="false" data-wb-tab="log">${lucideIcon("history", "lucide")}<span>${esc(t("settings.evolutionGraph"))}</span></button>
      </nav>
      <div class="firmiana-wb-main">
        <div id="firmiana-wb-todo" class="firmiana-wb-pane">
          <div class="settings-section-title">${lucideIcon("bell", "lucide section-title-icon")}<span>${esc(t("firmiana.briefingTitle"))}</span></div>
          ${settingsCard()}<div id="firmiana-briefing-body" class="firmiana-goals-body"><div class="firmiana-muted">${esc(t("firmiana.briefingEmpty"))}</div></div></div>
          <div class="settings-section-title">${lucideIcon("target", "lucide section-title-icon")}<span>${esc(t("firmiana.goalsTitle"))}</span></div>
          ${settingsCard()}
            <div class="firmiana-goal-add">
              <input type="text" id="firmiana-goal-input" class="settings-text-input firmiana-goal-input" maxlength="160" placeholder="${esc(t("firmiana.goalAddPlaceholder"))}" autocomplete="off" />
              <button type="button" class="btn-add-model-top" id="firmiana-goal-add">${lucideIcon("plus")}<span>${esc(t("firmiana.goalAdd"))}</span></button>
            </div>
            <div id="firmiana-goals-body" class="firmiana-goals-body"><div class="firmiana-muted">${esc(t("firmiana.goalsEmpty"))}</div></div>
          </div>
          <div class="settings-section-title">${lucideIcon("calendar-clock", "lucide section-title-icon")}<span>${esc(t("firmiana.tasksTitle"))}</span></div>
          ${settingsCard()}<div id="firmiana-tasks-body" class="firmiana-goals-body"><div class="firmiana-muted">${esc(t("firmiana.tasksEmpty"))}</div></div></div>
        </div>
        <div id="firmiana-wb-watch" class="firmiana-wb-pane" hidden>
          <div class="firmiana-wb-head">
            <div class="settings-section-title">${lucideIcon("rss", "lucide section-title-icon")}<span>${esc(t("firmiana.watchesTitle"))}</span></div>
            <button type="button" class="btn-add-model-top" id="firmiana-watch-add-toggle">${lucideIcon("plus")}<span>${esc(t("firmiana.watchAdd"))}</span></button>
          </div>
          <div class="settings-card" id="firmiana-watch-form" hidden>
            ${settingsItemRow(
              settingsItemInfo(esc(t("firmiana.watchTemplateLabel")), esc(t("firmiana.watchTemplateDesc"))),
              `${settingsItemControl()}<div id="firmiana-watch-template-slot" class="firmiana-profile-select-slot"></div></div>`,
            )}
            ${settingsItemDivider()}
            ${settingsItemRow(
              settingsItemInfo(esc(t("firmiana.watchTargetLabel")), esc(t("firmiana.watchTargetDesc"))),
              `${settingsItemControl()}<div class="firmiana-inline-add">
                <input type="text" id="firmiana-watch-target" class="settings-text-input firmiana-goal-input" autocomplete="off" spellcheck="false" placeholder="${esc(t("firmiana.watchTargetPlaceholder", { label: "owner/repo / URL" }))}" />
                <button type="button" class="btn-add-model-top" id="firmiana-watch-add">${lucideIcon("plus")}<span>${esc(t("firmiana.watchAdd"))}</span></button>
              </div></div>`,
            )}
          </div>
          ${settingsCard()}<div id="firmiana-watches-body" class="firmiana-goals-body"><div class="firmiana-muted">${esc(t("firmiana.watchesEmpty"))}</div></div></div>
        </div>
        <div id="firmiana-wb-activity" class="firmiana-wb-pane" hidden>
          <div class="settings-section-title">${lucideIcon("activity", "lucide section-title-icon")}<span>${esc(t("firmiana.activityTitle"))}</span></div>
          ${settingsCard()}<div id="firmiana-activity-body" class="firmiana-goals-body"><div class="firmiana-muted">${esc(t("firmiana.activityEmpty"))}</div></div></div>
        </div>
        <div id="firmiana-wb-log" class="firmiana-wb-pane" hidden>
          <div id="evo-root" class="evo-root">
            <div id="evo-growth-host"></div>
            <div id="evo-graph-view"><div id="evo-run-timeline" class="evo-timeline"></div></div>
            <div id="evo-trace-view" hidden></div>
            <div id="evo-session-view" hidden></div>
          </div>
        </div>
      </div>
    </div>`;
    const { overlay } = this._showFormDialog(t("settings.evolutionGraph"), bodyHtml, true, {
      footer: "none",
      onClose: () => destroyTrace(),
    });
    const body = overlay.querySelector(".toast-dialog > .dialog-body") as HTMLElement | null;
    const rootEl = overlay.querySelector("#evo-root") as HTMLElement;
    const graphView = overlay.querySelector("#evo-graph-view") as HTMLElement;
    const traceView = overlay.querySelector("#evo-trace-view") as HTMLElement;
    const sessionView = overlay.querySelector("#evo-session-view") as HTMLElement;
    const growthHost = overlay.querySelector("#evo-growth-host") as HTMLElement | null;
    const titleEl = overlay.querySelector(".panel-editor-title-text") as HTMLElement | null;
    const traceProvider = new CoreProvider();
    let tracePage: TracePage | null = null;
    let viewMode: "graph" | "trace" | "session" = "graph";

    function destroyTrace(): void {
      tracePage?.destroy();
      tracePage = null;
    }

    const setTitle = (text: string): void => { if (titleEl) titleEl.textContent = text; };
    const scrollTop = (): void => { if (body) body.scrollTop = 0; };
    const showGraphView = (): void => {
      destroyTrace();
      rootEl.classList.remove("evo-root--session");
      traceView.hidden = true;
      traceView.innerHTML = "";
      sessionView.hidden = true;
      sessionView.innerHTML = "";
      if (growthHost) growthHost.hidden = false;
      graphView.hidden = false;
      setTitle(t("settings.evolutionGraph"));
      viewMode = "graph";
      scrollTop();
    };
    const showTraceView = (node: Record<string, any>): void => {
      destroyTrace();
      rootEl.classList.remove("evo-root--session");
      graphView.hidden = true;
      if (growthHost) growthHost.hidden = true;
      sessionView.hidden = true;
      sessionView.innerHTML = "";
      traceView.hidden = false;
      this._renderEvolutionTrace(traceView, node);
      setTitle(`${t("settings.evolutionTrace")} : ${String(node.title ?? "")}`);
      viewMode = "trace";
      scrollTop();
    };
    overlay.addEventListener("click", (e: MouseEvent) => {
      if (viewMode === "graph") return;
      if ((e.target as HTMLElement).closest(".panel-editor-back")) {
        e.stopPropagation();
        e.preventDefault();
        showGraphView();
      }
    }, true);

    const fmtTime = (ts: unknown): string => {
      const n = Number(ts);
      if (!Number.isFinite(n) || n <= 0) return "—";
      try {
        return formatTimestamp(n * 1000) || formatDateMs(n * 1000) || "—";
      } catch {
        return "—";
      }
    };
    const fmtClock = (ts: unknown): string => {
      const n = Number(ts);
      if (!Number.isFinite(n) || n <= 0) return "";
      try {
        return formatConfiguredTime(n * 1000);
      } catch {
        return "";
      }
    };
    const openSession = (sid: string): void => {
      destroyTrace();
      graphView.hidden = true;
      if (growthHost) growthHost.hidden = true;
      traceView.hidden = true;
      traceView.innerHTML = "";
      sessionView.hidden = false;
      sessionView.innerHTML = "";
      rootEl.classList.add("evo-root--session");
      setTitle(sid);
      viewMode = "session";
      scrollTop();
      tracePage = new TracePage(sessionView, {
        provider: traceProvider,
        sid,
        categoryId: "runtime",
        moduleId: "sessions",
        embedded: true,
        hideCrumbs: true,
        onBack: showGraphView,
        onRoot: showGraphView,
        onTitle: (name: string) => {
          if (viewMode === "session") setTitle(name);
        },
      });
    };

    let timelineNodes = new Map<string, Record<string, any>>();
    const renderTimeline = (payload: Record<string, any>): void => {
      const timeline = overlay.querySelector("#evo-run-timeline") as HTMLElement | null;
      if (!timeline) return;
      if (growthHost) growthHost.innerHTML = _beliefCard(payload?.growth);
      const runs = Array.isArray(payload?.runs) ? payload.runs : [];
      const nodes = Array.isArray(payload?.nodes) ? payload.nodes : [];
      timelineNodes = new Map(nodes.map((n: any) => [String(n.id), n]));
      const runSessions = new Set(runs.map((r: any) => String(r?.session_id || "")).filter(Boolean));
      const byRun = new Map<string, any[]>();
      for (const node of nodes) {
        const runId = String(node?.origin_run || "");
        if (runId && runSessions.has(runId)) {
          const list = byRun.get(runId) || [];
          list.push(node);
          byRun.set(runId, list);
        }
      }
      const todayKey = localDayKey();
      const parts: string[] = [];
      if (!runs.length) {
        parts.push(emptyState("history", t("settings.evolutionRunsEmpty")));
      } else {
        const groups: Array<{ key: string; items: any[] }> = [];
        const groupMap = new Map<string, { key: string; items: any[] }>();
        for (const run of runs) {
          const at = Number(run?.at);
          const key = Number.isFinite(at) && at > 0 ? _localDayKey(new Date(at * 1000)) : "";
          let group = groupMap.get(key);
          if (!group) {
            group = { key, items: [] };
            groupMap.set(key, group);
            groups.push(group);
          }
          group.items.push(run);
        }
        for (const group of groups) {
          const rows = group.items.map((run: any) => {
            const sid = String(run?.session_id || "");
            const linked = sid ? (byRun.get(sid) || []) : [];
            const hasSession = !!sid && run?.has_session !== false;
            const kindKey = String(run?.kind || "").trim().toLowerCase();
            const kindMeta = _runKindMeta(kindKey);
            const statusMeta = _runStatusMeta(run?.status);
            const at = Number(run?.at);
            const clock = Number.isFinite(at) && at > 0 ? fmtClock(at) : "";
            const fullTime = fmtTime(at);
            const tone = statusMeta?.tone || "neutral";
            const icon = lucideIcon(statusMeta ? statusMeta.icon : kindMeta.icon);
            const metaText = [clock, statusMeta?.label || ""].filter(Boolean).join(" · ");
            const recordText = _runRecordText(run);
            const reasonText = _runReasonText(kindKey, run?.reason);
            const linksHtml = linked.length
              ? `<div class="evo-row-links"><span class="evo-row-links-label">${esc(t("settings.evolutionRunMemories"))}</span>${linked.map((node, index) =>
                  `${index > 0 ? `<span class="evo-row-sep">、</span>` : ""}<button type="button" class="evo-text-link" data-node-id="${esc(node.id)}">${esc(String(node.title || node.id))}</button>`,
                ).join("")}</div>`
              : "";
            return `<article class="evo-row${hasSession ? " evo-row--link" : ""}" data-tone="${tone}"${hasSession ? ` data-run-session="${esc(sid)}" title="${esc(t("settings.evolutionRunSession"))}"` : ""}>
              <span class="evo-row-icon" data-tone="${tone}">${icon}</span>
              <div class="evo-row-content">
                <div class="evo-row-title" title="${esc(fullTime)}">${esc(kindMeta.label)}</div>
                ${metaText ? `<div class="evo-row-meta">${esc(metaText)}</div>` : ""}
                ${recordText ? `<div class="evo-row-record">${esc(recordText)}</div>` : ""}
                ${reasonText ? `<div class="evo-row-preview">${esc(reasonText)}</div>` : ""}
                ${linksHtml}
              </div>
            </article>`;
          }).join("");
          parts.push(`<div class="evo-date-group">
            <div class="evo-date-title">${esc(_dayLabel(group.key, todayKey))}</div>
            <div class="evo-row-list">${rows}</div>
          </div>`);
        }
      }
      timeline.innerHTML = parts.join("");
      timeline.querySelectorAll<HTMLElement>("[data-node-id]").forEach((row) => {
        row.addEventListener("click", (ev) => {
          ev.stopPropagation();
          const node = timelineNodes.get(row.dataset.nodeId || "");
          if (node) showTraceView(node);
        });
      });
      timeline.querySelectorAll<HTMLElement>(".evo-row[data-run-session]").forEach((row) => {
        const sid = row.dataset.runSession || "";
        if (!sid) return;
        row.addEventListener("click", (ev) => {
          if ((ev.target as HTMLElement).closest("[data-node-id]")) return;
          void openSession(sid);
        });
      });
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: overlay });
      }
    };

    const paint = (payload: any): void => { renderTimeline(payload || {}); };
    paint(this._evolutionTreeCache || { nodes: [], edges: [] });
    let lastLoad = 0;
    const refresh = async (): Promise<void> => {
      lastLoad = Date.now();
      try {
        const res = await window.electronAPI?.adminFetch("/evolution/tree");
        if (!res?.ok || !res.body) return;
        const data = JSON.parse(res.body);
        this._evolutionTreeCache = data;
        paint(data);
      } catch {
        /* keep the painted graph on a failed refresh */
      }
    };
    void refresh();
    const unsub = subscribe((changed) => {
      if (!overlay.isConnected) {
        unsub();
        return;
      }
      if (changed.has("evolutionEvents") && Date.now() - lastLoad > 4000) void refresh();
    }, ["evolutionEvents"]);

    // ---- Workbench tabs: todo / subscriptions / activity / work log --------
    const applyWorkbenchStatus = (status: NonNullable<FirmianaStatusEvent["status"]>): void => {
      renderFirmianaBriefing(overlay, status.briefing);
      renderFirmianaGoals(overlay, status.goals);
      renderFirmianaTasks(overlay, status.tasks);
      renderFirmianaWatches(overlay, status.watches, status.watch_updates);
      renderFirmianaActivity(overlay, status.activity);
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: overlay });
      }
    };
    const refreshWorkbench = async (): Promise<void> => {
      const status = await loadFirmianaStatus();
      if (status && overlay.isConnected) applyWorkbenchStatus(status);
    };

    const addGoal = async (): Promise<void> => {
      const input = (overlay.querySelector("#firmiana-goal-input") as HTMLInputElement | null);
      const button = (overlay.querySelector("#firmiana-goal-add") as HTMLButtonElement | null);
      if (!input || !button) return;
      const title = input.value.trim();
      if (!title) {
        showToast(t("firmiana.goalAddRequired"), "", "info", "Firmiana");
        input.focus();
        return;
      }
      button.disabled = true;
      const result = await goalAction("create", { title });
      button.disabled = false;
      if (!result?.ok) {
        showToast(t("firmiana.goalAddFailed"), "", "error", "Firmiana");
        return;
      }
      input.value = "";
      renderFirmianaGoals(overlay, result.goals || []);
      void refreshWorkbench();
    };
    overlay.querySelector("#firmiana-goal-add")?.addEventListener("click", () => void addGoal());
    (overlay.querySelector("#firmiana-goal-input") as HTMLInputElement | null)?.addEventListener("keydown", (ev: KeyboardEvent) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        void addGoal();
      }
    });
    overlay.querySelector("#firmiana-goals-body")?.addEventListener("click", async (ev: MouseEvent) => {
      const button = (ev.target as HTMLElement).closest<HTMLButtonElement>("[data-goal-op]");
      if (!button) return;
      const op = button.dataset.goalOp || "";
      const goalId = button.dataset.goalId || "";
      if (!op || !goalId) return;
      button.disabled = true;
      const result = await goalAction(op, { goal_id: goalId });
      if (!result?.ok) {
        button.disabled = false;
        showToast(t("firmiana.goalUpdateFailed"), "", "error", "Firmiana");
        return;
      }
      renderFirmianaGoals(overlay, result.goals || []);
      void refreshWorkbench();
    });
    overlay.querySelector("#firmiana-tasks-body")?.addEventListener("click", async (ev: MouseEvent) => {
      const button = (ev.target as HTMLElement).closest<HTMLButtonElement>("[data-task-op]");
      if (!button) return;
      const op = (button.dataset.taskOp || "") as "pause" | "resume" | "cancel";
      const jobId = button.dataset.taskId || "";
      if (!op || !jobId) return;
      button.disabled = true;
      const result = await taskAction(op, jobId);
      if (!result?.ok) {
        button.disabled = false;
        showToast(t("firmiana.taskUpdateFailed"), "", "error", "Firmiana");
        return;
      }
      renderFirmianaTasks(overlay, result.tasks || []);
      void refreshWorkbench();
    });

    let watchTemplates: FirmianaWatchTemplate[] = [];
    let selectedWatchTemplateId = "";
    const currentWatchTemplate = (): FirmianaWatchTemplate | undefined =>
      watchTemplates.find((row) => row.id === selectedWatchTemplateId);
    const syncWatchTargetInput = (): void => {
      const input = (overlay.querySelector("#firmiana-watch-target") as HTMLInputElement | null);
      if (!input) return;
      const template = currentWatchTemplate();
      const fixedTarget = String(template?.target || "").trim();
      input.disabled = Boolean(fixedTarget);
      input.value = fixedTarget;
      input.placeholder = fixedTarget
        ? ""
        : t("firmiana.watchTargetPlaceholder", {
            label: String(template?.target_label || "URL"),
          });
    };
    const loadWatchTemplates = async (): Promise<void> => {
      const slot = (overlay.querySelector("#firmiana-watch-template-slot") as HTMLElement | null);
      if (!slot) return;
      const result = await watchAction("templates");
      watchTemplates = result?.templates || [];
      if (!watchTemplates.length) {
        slot.innerHTML = `<div class="firmiana-muted">${esc(t("firmiana.watchNoTemplates"))}</div>`;
        return;
      }
      const labels = new Map(
        watchTemplates.map((template) => [template.id, String(template.label || template.id)]),
      );
      const options: ValueOptions = withLabelFor(
        watchTemplates.map((template) => ({
          id: template.id,
          label: String(template.label || template.id),
          hint: String(template.category || ""),
        })),
        (value) => labels.get(value) || value,
      );
      if (!watchTemplates.some((template) => template.id === selectedWatchTemplateId)) {
        selectedWatchTemplateId = watchTemplates[0].id;
      }
      slot.innerHTML = this.renderDropdown(
        "firmiana-watch-template-dd",
        options,
        selectedWatchTemplateId,
        () => {},
      );
      this.bindDropdown("firmiana-watch-template-dd", (templateId: string) => {
        selectedWatchTemplateId = templateId;
        syncWatchTargetInput();
      });
      syncWatchTargetInput();
    };
    const addWatchFromSelection = async (): Promise<void> => {
      const targetInput = (overlay.querySelector("#firmiana-watch-target") as HTMLInputElement | null);
      const button = (overlay.querySelector("#firmiana-watch-add") as HTMLButtonElement | null);
      if (!button) return;
      const templateId = selectedWatchTemplateId;
      const template = currentWatchTemplate();
      if (!templateId || !template) {
        showToast(t("firmiana.watchNoTemplates"), "", "info", "Firmiana");
        return;
      }
      const target = targetInput && !targetInput.disabled ? targetInput.value.trim() : "";
      if (!template.target && !target) {
        showToast(t("firmiana.watchAddRequired"), "", "info", "Firmiana");
        targetInput?.focus();
        return;
      }
      button.disabled = true;
      const result = await watchAction("add", { template_id: templateId, target });
      button.disabled = false;
      if (!result?.ok) {
        showToast(String(result?.error || t("firmiana.watchAddFailed")), "", "error", "Firmiana");
        return;
      }
      renderFirmianaWatches(overlay, result.watchers || [], result.updates || []);
      if (targetInput && !targetInput.disabled) targetInput.value = "";
      void refreshWorkbench();
    };
    const watchForm = (overlay.querySelector("#firmiana-watch-form") as HTMLElement | null);
    overlay.querySelector("#firmiana-watch-add-toggle")?.addEventListener("click", () => {
      if (!watchForm) return;
      watchForm.hidden = !watchForm.hidden;
      if (!watchForm.hidden) {
        if (!watchTemplates.length) void loadWatchTemplates();
        (overlay.querySelector("#firmiana-watch-target") as HTMLInputElement | null)?.focus();
      }
    });
    overlay.querySelector("#firmiana-watch-add")?.addEventListener("click", () => void addWatchFromSelection());
    overlay.querySelector("#firmiana-watches-body")?.addEventListener("click", async (ev: MouseEvent) => {
      const button = (ev.target as HTMLElement).closest<HTMLButtonElement>("[data-watch-op]");
      if (!button) return;
      const op = (button.dataset.watchOp || "") as "check" | "remove";
      const watcherId = button.dataset.watchId || "";
      if (!op || !watcherId) return;
      button.disabled = true;
      const result = await watchAction(op, { watcher_id: watcherId });
      if (!result?.ok) {
        button.disabled = false;
        showToast(t("firmiana.watchUpdateFailed"), "", "error", "Firmiana");
        return;
      }
      renderFirmianaWatches(overlay, result.watchers || [], result.updates || []);
      void refreshWorkbench();
    });

    const panes: Record<string, HTMLElement | null> = {
      todo: overlay.querySelector("#firmiana-wb-todo"),
      watch: overlay.querySelector("#firmiana-wb-watch"),
      activity: overlay.querySelector("#firmiana-wb-activity"),
      log: overlay.querySelector("#firmiana-wb-log"),
    };
    const showTab = (tab: string): void => {
      if (tab !== "log" && viewMode !== "graph") showGraphView();
      for (const btn of (overlay.querySelectorAll("[data-wb-tab]") as NodeListOf<HTMLButtonElement>)) {
        const on = (btn.dataset.wbTab || "") === tab;
        btn.classList.toggle("active", on);
        btn.setAttribute("aria-selected", on ? "true" : "false");
      }
      for (const [key, pane] of Object.entries(panes)) {
        if (pane) pane.hidden = key !== tab;
      }
      setTitle(t("settings.evolutionGraph"));
      if (tab === "watch" && watchForm && !watchForm.hidden && !watchTemplates.length) void loadWatchTemplates();
      if (tab !== "log") void refreshWorkbench();
      scrollTop();
    };
    overlay.querySelectorAll("[data-wb-tab]").forEach((btn: HTMLButtonElement) => {
      btn.addEventListener("click", () => showTab(btn.dataset.wbTab || "todo"));
    });
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: overlay });
    }
    void refreshWorkbench();
  }

/** Render one node's evolution trace: the vertical stepper of production
 * (with the autonomy origin run when machine-initiated) -> arbitration
 * (admission signals + confidence moves) -> consolidation (version +
 * confidence + lineage) -> referencing (access counters). Read-only
 * projection of the node's own fields. */
export function _renderEvolutionTraceImpl(this: any, panel: HTMLElement, node: Record<string, any>): void {
    const esc = (v: unknown): string => this.esc(String(v ?? ""));
    const fmtTime = (ts: unknown): string => {
      const n = Number(ts);
      if (!Number.isFinite(n) || n <= 0) return "—";
      try {
        return formatTimestamp(n * 1000) || formatDateMs(n * 1000) || "—";
      } catch {
        return "—";
      }
    };
    if (!node.title && !node.preview) {
      panel.innerHTML = emptyState("sprout", t("settings.evolutionTraceEmpty"));
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: panel });
      }
      return;
    }
    const kv = (label: string, value: string): string =>
      `<dt>${esc(label)}</dt><dd>${value}</dd>`;
    const step = (icon: string, titleKey: string, body: string): string =>
      `<li class="evo-trace-step">
        <span class="evo-trace-marker">${lucideIcon(icon)}</span>
        <div class="evo-trace-content">
          <h4 class="evo-trace-step-title">${esc(t(titleKey))}</h4>
          ${body}
        </div>
      </li>`;
    const reasons = Array.isArray(node.reasons) ? node.reasons.filter((r: unknown) => String(r).trim()) : [];
    const history = Array.isArray(node.history) ? node.history : [];
    const origin = String(node.origin || "");
    const isAutonomy = origin === "autonomy";
    const isInsight = origin.startsWith("insight");
    const isGuided = origin === "explicit_suggestion";
    const confidence = `${Math.round(Number(node.confidence || 0) * 100)}%`;
    const version = `v${node.version ?? 1}`;

    const produceRows = [
      kv(t("settings.evolutionTraceCreated"), esc(fmtTime(node.created_at))),
      isAutonomy || isInsight || isGuided
        ? kv(t("settings.evolutionTraceOriginRun"), esc(_originLabel(origin)))
        : "",
      isAutonomy && node.origin_plan ? kv(t("settings.evolutionTracePlan"), esc(String(node.origin_plan))) : "",
      isAutonomy && node.origin_run ? kv(t("settings.evolutionTraceSession"), esc(String(node.origin_run))) : "",
      !isAutonomy && !isInsight && !isGuided && node.session_id
        ? kv(t("settings.evolutionTraceSession"), esc(String(node.session_id).slice(0, 24)))
        : "",
    ].filter(Boolean).join("");
    const arbitrateBody = `
      ${reasons.length
        ? `<div>${reasons.map((r: unknown) => `<span class="evo-chip">${esc(r)}</span>`).join("")}</div>`
        : `<dl class="evo-kv">${kv(t("settings.evolutionTraceSignals"), "—")}</dl>`}
      ${history.length
        ? `<div class="evo-history">${history.map((h: Record<string, any>) =>
            `<div class="evo-history-row"><span>${esc(String(h?.reason || ""))}</span><span class="evo-history-arrow">→ ${Math.round(Number(h?.confidence || 0) * 100)}%</span></div>`,
          ).join("")}</div>`
        : ""}`;
    const consolidateBody = `<dl class="evo-kv">
      ${kv(t("settings.evolutionTraceVersion"), esc(`${version} · ${confidence}`))}
      ${Number(node.merged || 0) > 0 ? kv(t("settings.evolutionTraceMerged"), esc(String(node.merged))) : ""}
    </dl>`;
    const referencedBody = `<dl class="evo-kv">
      ${kv(t("settings.evolutionTraceCount"), esc(String(node.access_count ?? 0)))}
      ${kv(t("settings.evolutionEvidenceConfirmed"), esc(String(node.confirmations ?? 0)))}
      ${kv(t("settings.evolutionEvidenceContradicted"), esc(String(node.contradictions ?? 0)))}
      ${kv(t("settings.evolutionEvidenceRetrieved"), esc(String(node.retrieval_hits ?? 0)))}
      ${kv(t("settings.evolutionTraceLastAccess"), esc(fmtTime(node.last_access)))}
    </dl>`;

    panel.innerHTML = `<div class="evo-trace">
      <header class="evo-trace-head">
        <h3 class="evo-trace-title">${esc(String(node.title || "—"))}</h3>
        ${node.preview && node.preview !== node.title ? `<p class="evo-trace-preview">${esc(String(node.preview))}</p>` : ""}
        <div class="evo-trace-badges">
          ${origin ? `<span class="evo-badge is-accent">${esc(_originLabel(origin))}</span>` : ""}
          <span class="evo-badge">${esc(t("settings.evolutionTraceVersion"))} ${esc(version)}</span>
          <span class="evo-badge">${esc(confidence)}</span>
          ${node.superseded ? `<span class="evo-badge">${esc(t("settings.evolutionTraceSuperseded"))}</span>` : ""}
        </div>
      </header>
      <ol class="evo-trace-steps">
        ${step("sprout", "settings.evolutionTraceProduce", `<dl class="evo-kv">${produceRows}</dl>`)}
        ${step("scale", "settings.evolutionTraceArbitrate", arbitrateBody)}
        ${step("layers", "settings.evolutionTraceConsolidate", consolidateBody)}
        ${step("footprints", "settings.evolutionTraceReferenced", referencedBody)}
      </ol>
    </div>`;
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: panel });
    }
}
