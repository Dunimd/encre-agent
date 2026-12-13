/**
 * Copyright В© 2025-2026 Wenze Wei. All Rights Reserved.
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
 * Hooks panel - the one place every hook in the app is managed.
 *
 * A hook is a command the agent runs at a lifecycle point (before a tool
 * call, after an edit, at session start, ...).  It receives the event context
 * as JSON on stdin and answers with an exit code plus optionally a JSON
 * decision: ``0`` allow, ``2`` block (stderr is the reason), anything else is
 * a non-blocking failure.
 *
 * Hooks are scoped by **agent mode**, exactly like the run mode itself:
 *
 * - ``general``    -> a flat list shared by every general-mode session
 * - ``automation`` -> a flat list shared by every scheduled/background job
 * - ``workspace``  -> one bucket per workspace, managed the way the model
 *                     page manages providers: the tab lists every configured
 *                     workspace, and the corner arrow opens that workspace's
 *                     own hook list (provider -> models).  A workspace bucket
 *                     applies on top of whatever the project declares in its
 *                     own files, which the detail page mirrors read-only.
 *
 * The internal ``idle`` self-run has no tab: autonomy reuses ``general``.
 * Frames: ``list_mode_hooks`` / ``save_mode_hook`` / ``delete_mode_hook`` for
 * the flat scopes, ``save_workspace_hook`` / ``delete_workspace_hook`` /
 * ``update_workspace_hooks`` for the workspace buckets; the backend
 * hot-reloads the live agent and echoes back ``mode_hooks_list``.
 *
 * Layout and controls are the house CRUD pattern (``model-panels.ts``, the
 * skills panel): section title, mode switch and contextual add action ->
 * ``settingsCard()`` -> ``model-table``, and the row editor is the shared
 * form dialog built from ``modelFormRow`` + the shared dropdown.
 *
 * Like the other panel modules, every export receives the settings panel
 * instance as `this`.
 */
import { t } from "../features/i18n.js";
import { getState } from "../core/state.js";
import { send } from "../core/ws.js";
import type { ModeHookEntry, ModeHookScope, ModeHookWorkspace } from "../core/types.js";
import {
  emptyState,
  modelFormHelpButton,
  modelFormLabel,
  modelFormRow,
  modelTableCell,
  lucideIcon,
  settingsCard,
} from "../ui/primitives.js";
import { iconButton } from "../ui/icon-button.js";
import type { DropdownOption } from "../ui/dropdown.js";
import { Dialog } from "../ui/dialog.js";

/** Event types the backend accepts, in UI order. */
const HOOK_EVENTS: readonly string[] = [
  "pre_tool_exec",
  "post_tool_exec",
  "on_tool_progress",
  "pre_bash",
  "on_session_start",
  "on_session_end",
  "on_turn_start",
  "on_turn_end",
  "pre_model_request",
  "post_model_response",
  "on_permission_request",
  "on_permission_response",
  "on_error",
  "on_backend_error",
  "on_rate_limit",
  "pre_compact",
  "post_compact",
  "pre_sub_agent",
  "post_sub_agent",
  "on_checkpoint",
  "on_file_change",
  "on_goal_progress",
  "on_telemetry",
];

/** Tab order follows the run modes: general -> workspace -> automation. */
const SCOPES: readonly ModeHookScope[] = ["general", "workspace", "automation"];

const HOOK_TYPES: readonly string[] = ["command", "python"];

function escapeHtml(value: unknown): string {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function scopeLabel(scope: string): string {
  return t(`settings.hooksScope_${scope}`) || scope;
}

/** One-line explanation of an event, shown next to it in the dropdown. */
function eventHint(event: string): string {
  const key = `settings.hooksEventHint_${event}`;
  const text = t(key);
  return text === key ? "" : text;
}

/** Per-panel-instance UI state, kept out of the settings class itself. */
interface HooksViewState {
  /** Active tab. Work mode lists every configured workspace in one table. */
  scope: ModeHookScope;
}
const _views = new WeakMap<object, HooksViewState>();

function view(host: any): HooksViewState {
  let v = _views.get(host);
  if (!v) {
    v = { scope: "general" };
    _views.set(host, v);
  }
  return v;
}

function entriesFor(scope: string): ModeHookEntry[] {
  const all = getState().modeHooks || {};
  const list = all[scope];
  return Array.isArray(list) ? list : [];
}

function workspaces(): ModeHookWorkspace[] {
  const list = getState().modeHooksWorkspaces;
  return Array.isArray(list) ? list : [];
}

function workspaceRow(path: string): ModeHookWorkspace | undefined {
  return workspaces().find((w) => w.path === path);
}

function hookLabel(h: ModeHookEntry): string {
  return h.name?.trim() || h.command;
}

export function renderHooksPanelImpl(this: any): void {
  const panel = this.panels.hooks as HTMLElement;
  // An editor of ours is open over the panel: rebuilding the panel would
  // throw away the draft that editor owns.
  if (panel.querySelector(":scope > .panel-editor")) return;

  const v = view(this);
  const scope = v.scope;

  const tabs = SCOPES.map(
    (s) => `<button class="seg-item${scope === s ? " active" : ""}" data-hook-scope="${s}">${escapeHtml(scopeLabel(s))}</button>`,
  ).join("");
  const addButton = scope === "workspace"
    ? `<button type="button" class="btn-icon" id="btn-add-hook-workspace" disabled
        data-tooltip="${escapeHtml(t("settings.hooksAddDisabledHint"))}">
        ${lucideIcon("plus")}
      </button>`
    : `<button type="button" class="btn-icon" id="btn-add-hook" data-hook-add-scope="${scope}"
        data-tooltip="${escapeHtml(t("settings.hooksAdd"))}">
        ${lucideIcon("plus")}
      </button>`;
  const tabStrip = `
    <div class="settings-hooks-actions">
      ${addButton}
      <div class="seg" role="tablist">${tabs}</div>
    </div>`;

  const html = scope === "workspace" ? renderWorkspaceList(tabStrip) : renderScopeTable(scope, tabStrip);

  panel.innerHTML = html;
  bindPanel(panel, this, v);
  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: panel });
  }
}

/** The panel heading and the scope switcher share one row: the title on the
 * left, the segmented tabs and their contextual add action pinned right. */
function panelHeader(tabStrip: string): string {
  return `
    <div class="settings-section-title">
      ${lucideIcon("webhook", "lucide section-title-icon")}
      ${escapeHtml(t("settings.hooksTitle"))}
      ${tabStrip}
    </div>`;
}

/** General / automation: one flat table of hooks. */
function renderScopeTable(scope: ModeHookScope, tabStrip: string): string {
  const hooks = entriesFor(scope);
  const content = hooks.length === 0
    ? emptyState("webhook", t("settings.hooksEmpty"))
    : settingsCard() + renderHookTable(hooks) + "</div>";
  return `
    ${panelHeader(tabStrip)}
    ${content}`;
}

/** Work mode, level 1: every configured workspace, one row each.
 *
 * The "add hook" button is shown for parity with the other two tabs but
 * disabled: hooks belong to a workspace, so you open one (в†? and add them
 * there instead of at the top level.
 */
function renderWorkspaceList(tabStrip: string): string {
  const rows = workspaces();
  const content = rows.length === 0
    ? emptyState("folder-tree", t("settings.hooksNoWorkspaces"))
    : settingsCard() + renderWorkspaceTable(rows) + "</div>";
  return `
    ${panelHeader(tabStrip)}
    ${content}`;
}

function renderWorkspaceTable(rows: ModeHookWorkspace[]): string {
  let rowsHtml = "";
  for (const w of rows) {
    const on = w.enabled !== false;
    const total = (w.hooks || []).length;
    const available = on ? (w.hooks || []).filter((h) => h.enabled !== false).length : 0;
    rowsHtml += `
      <div class="model-table-row${on ? "" : " model-table-row--off"}" data-hook-ws-row="${escapeHtml(w.path)}">
        <div class="model-cell-name">
          <div class="model-name-wrap">
            <span class="model-name-text" data-tooltip="${escapeHtml(w.path)}">${escapeHtml(w.name || w.path)}</span>
          </div>
        </div>
        ${modelTableCell("provider")}
          <span class="model-count${on ? "" : " model-count--off"}"><span class="model-count-avail">${available}</span><span class="model-count-sep">/</span><span class="model-count-total">${total}</span></span>
        </div>
        ${modelTableCell("actions")}
          <label class="toggle-switch toggle-sm provider-master-switch" data-tooltip="${escapeHtml(on ? t("settings.enabled") : t("settings.disabled"))}">
            <input type="checkbox" class="hook-ws-toggle" data-hook-ws-toggle="${escapeHtml(w.path)}" ${on ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
          <button class="btn-icon" data-hook-ws-open="${escapeHtml(w.path)}" data-tooltip="${escapeHtml(t("settings.open"))}">
            ${lucideIcon("arrow-up-right")}
          </button>
          ${iconButton({ attrs: { "data-hook-ws-delete": w.path }, tooltip: t("settings.delete") })}
        </div>
      </div>`;
  }

  return `
    <div class="model-table">
      <div class="model-table-header">
        ${modelTableCell("name")}${escapeHtml(t("settings.hooksName"))}</div>
        ${modelTableCell("provider")}${escapeHtml(t("settings.hooksHookCount"))}</div>
        ${modelTableCell("actions")}${escapeHtml(t("settings.actions"))}</div>
      </div>
      ${rowsHtml}
    </div>`;
}

function renderHookTable(hooks: ModeHookEntry[]): string {
  let rowsHtml = "";
  for (const h of hooks) {
    const on = h.enabled !== false;
    rowsHtml += `
      <div class="model-table-row${on ? "" : " model-table-row--off"}" data-hook-id="${escapeHtml(h.id)}">
        <div class="model-cell-name">
          <div class="model-name-wrap">
            <span class="model-name-text">${escapeHtml(hookLabel(h))}</span>
          </div>
        </div>
        ${modelTableCell("provider")}
          <span class="skill-desc-text" data-tooltip="${escapeHtml(h.command)}">${escapeHtml(h.event_type)}</span>
        </div>
        ${modelTableCell("actions")}
          <label class="toggle-switch toggle-sm hook-row-switch" data-tooltip="${escapeHtml(on ? t("settings.enabled") : t("settings.disabled"))}">
            <input type="checkbox" class="hook-enabled-toggle" data-hook-toggle="${escapeHtml(h.id)}" ${on ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
          <button class="btn-icon" data-hook-edit="${escapeHtml(h.id)}" data-tooltip="${escapeHtml(t("settings.edit"))}">
            ${lucideIcon("pencil")}
          </button>
          ${iconButton({ attrs: { "data-hook-delete": h.id }, tooltip: t("settings.delete") })}
        </div>
      </div>`;
  }

  return `
    <div class="model-table">
      <div class="model-table-header">
        ${modelTableCell("name")}${escapeHtml(t("settings.hooksName"))}</div>
        ${modelTableCell("provider")}${escapeHtml(t("settings.hooksEvent"))}</div>
        ${modelTableCell("actions")}${escapeHtml(t("settings.actions"))}</div>
      </div>
      ${rowsHtml}
    </div>`;
}

function bindPanel(panel: HTMLElement, host: any, v: HooksViewState): void {
  panel.querySelectorAll<HTMLElement>("[data-hook-scope]").forEach((btn) => {
    btn.addEventListener("click", () => {
      v.scope = (btn.dataset.hookScope || "general") as ModeHookScope;
      renderHooksPanelImpl.call(host);
    });
  });

  // в”Ђв”Ђ Work mode: the workspace list в”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђ
  panel.querySelectorAll<HTMLElement>("[data-hook-ws-open]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const row = workspaceRow(String(btn.dataset.hookWsOpen || ""));
      if (row) openWorkspaceHooksDialog(host, row);
    });
  });

  panel.querySelectorAll<HTMLInputElement>("[data-hook-ws-toggle]").forEach((input) => {
    input.addEventListener("change", () => {
      send({
        type: "update_workspace_hooks",
        workspace: String(input.dataset.hookWsToggle || ""),
        enabled: input.checked,
      });
    });
  });

  panel.querySelectorAll<HTMLElement>("[data-hook-ws-delete]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const path = String(btn.dataset.hookWsDelete || "");
      const name = workspaceRow(path)?.name || path;
      if (!(await Dialog.confirm(t("common.confirmDeleteTitle"), t("common.confirmDelete", { name })))) {
        return;
      }
      send({ type: "update_workspace_hooks", workspace: path, remove: true });
    });
  });

  // в”Ђв”Ђ Hooks of the active list (flat scope) в”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђв”Ђ
  // Capture the rendered scope so an async dialog/save never follows the
  // shared view state after the user switches tabs.
  const scope = v.scope;
  const hooks = entriesFor(scope);

  const addButton = panel.querySelector<HTMLButtonElement>("#btn-add-hook");
  addButton?.addEventListener("click", () => {
    const addScope = (addButton.dataset.hookAddScope || scope) as ModeHookScope;
    openHookDialog(host, addScope, undefined);
  });

  panel.querySelectorAll<HTMLElement>("[data-hook-edit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.hookEdit;
      const entry = hooks.find((e) => e.id === id);
      if (entry) openHookDialog(host, scope, entry);
    });
  });

  panel.querySelectorAll<HTMLElement>("[data-hook-delete]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = String(btn.dataset.hookDelete || "");
      const entry = hooks.find((e) => e.id === id);
      const name = entry ? hookLabel(entry) : id;
      if (!(await Dialog.confirm(t("common.confirmDeleteTitle"), t("common.confirmDelete", { name })))) {
        return;
      }
      send({ type: "delete_mode_hook", scope, hook_id: id });
    });
  });

  panel.querySelectorAll<HTMLInputElement>("[data-hook-toggle]").forEach((input) => {
    input.addEventListener("change", () => {
      const id = input.dataset.hookToggle;
      const entry = hooks.find((e) => e.id === id);
      if (!entry) return;
      send({
        type: "save_mode_hook",
        scope,
        hook: { ...entry, enabled: input.checked },
      });
    });
  });
}

/** Work mode -> one workspace, edited exactly like a provider.
 *
 * Provider -> models maps to workspace -> hooks: the main page lists the
 * workspace's hooks as rows (event chip, label, detail, remove, enable), and
 * a row's detail button swaps the same dialog to that hook's form -- the
 * in-dialog sub-page the provider editor uses for a model.  Editing is
 * write-through, so leaving the sub-page never loses a keystroke, and the
 * single Save at the bottom of the main page applies the whole list.  The
 * project's own hook file is mirrored read-only underneath.
 */
function openWorkspaceHooksDialog(host: any, w: ModeHookWorkspace): void {
  const esc = (value: unknown): string => escapeHtml(value ?? "");
  const eventOptions: DropdownOption[] = HOOK_EVENTS.map((ev) => ({
    id: ev,
    label: ev,
    hint: eventHint(ev),
  }));
  const typeOptions: DropdownOption[] = HOOK_TYPES.map((ty) => ({
    id: ty,
    label: t(`settings.hooksType_${ty}`),
    hint: t(`settings.hooksTypeHint_${ty}`),
  }));

  const newHook = (): ModeHookEntry => ({
    id: "",
    event_type: HOOK_EVENTS[0],
    matcher: "",
    hook_type: HOOK_TYPES[0],
    command: "",
    timeout_ms: 5000,
    enabled: true,
    name: "",
  });

  /** Row visuals only -- the data lives on the row element (like a model). */
  const rowHtml = (hook: ModeHookEntry): string => `
      <div class="prov-model-row" data-hook-row data-hook-id="${esc(hook.id)}">
        <div class="prov-model-main">
          <span class="prov-model-drag" draggable="true" data-tooltip="${esc(t("settings.hooksReorder"))}">${lucideIcon("grip-vertical")}</span>
          <span class="hook-row-event" data-tooltip="${esc(eventHint(hook.event_type))}">${esc(hook.event_type)}</span>
          <span class="hook-row-name-text">${esc(hook.name)}</span>
          <button type="button" class="btn-icon hook-row-detail" data-tooltip="${esc(t("settings.hooksDetail"))}">
            ${lucideIcon("settings-2")}
          </button>
          ${iconButton({ extraClass: "hook-row-remove", tooltip: t("settings.remove") })}
          <label class="prov-model-enable" data-tooltip="${esc(t("settings.enabled"))}">
            <span class="toggle-switch toggle-sm">
              <input type="checkbox" class="hook-row-enabled" ${hook.enabled !== false ? "checked" : ""} />
              <span class="toggle-slider"></span>
            </span>
          </label>
        </div>
      </div>`;

  const seed: ModeHookEntry[] = (w.hooks || []).map((h) => ({ ...h }));
  const initialRows = seed.map(rowHtml).join("") || rowHtml(newHook());
  // The project's own files are only mentioned here: one compact line, and
  // nothing at all when they contribute no hooks. A whole read-only table
  // crammed under the editable list made one dialog carry two unrelated jobs.
  const projectCount = (w.project_hooks || []).length;
  const projectNote = projectCount
    ? `<div class="model-manage-desc" style="margin-top:10px">${esc(
        t("settings.hooksProjectFileNote", {
          file: w.hook_file || ".encre/hooks.yaml",
          count: String(projectCount),
        }),
      )}</div>`
    : "";

  const bodyHtml = `
      <div id="hook-main-view">
        <div class="model-form-row" style="flex-direction:column;align-items:stretch">
          <div class="prov-sec-row">
            <span class="prov-sec-label"><span class="model-form-required">*</span>${t("settings.hooksTitle")}</span>
            <div class="prov-sec-actions">
              <button type="button" class="btn-icon" id="hook-add-row" data-tooltip="${esc(t("settings.hooksAdd"))}">
                ${lucideIcon("plus")}
              </button>
            </div>
          </div>
          <div id="hook-row-list">${initialRows}</div>
          ${projectNote}
        </div>
      </div>
      <div id="hook-detail-view" style="display:none"></div>`;

  const { overlay, close } = host._showFormDialog(
    `${t("settings.hooksWorkspaceTitle")} : ${w.name || w.path}`,
    bodyHtml,
    true,
  );

  const mainView = overlay.querySelector("#hook-main-view") as HTMLElement;
  const detailView = overlay.querySelector("#hook-detail-view") as HTMLElement;
  const list = overlay.querySelector("#hook-row-list") as HTMLElement;
  const titleEl =
    (overlay.querySelector(".panel-editor-title-text") as HTMLElement | null) ||
    (overlay.querySelector(".toast-title") as HTMLElement | null);
  const panelBack = overlay.querySelector(".panel-editor-back") as HTMLElement | null;
  const footerEl = overlay.querySelector(".dialog-footer") as HTMLElement | null;
  const mainTitle = titleEl?.textContent || "";
  let inDetail = false;
  let curRow: HTMLElement | null = null;

  /** One row's hook state, carried on the row (same idea as `_detail`). */
  const rowHook = (row: Element): ModeHookEntry => {
    if (!(row as any)._hook) (row as any)._hook = newHook();
    return (row as any)._hook as ModeHookEntry;
  };
  const rows = (): HTMLElement[] => Array.from(list.querySelectorAll<HTMLElement>("[data-hook-row]"));

  const bindRow = (row: HTMLElement): void => {
    const hook = rowHook(row);
    row.querySelector<HTMLInputElement>(".hook-row-enabled")?.addEventListener("change", (e) => {
      hook.enabled = (e.target as HTMLInputElement).checked;
    });
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: row });
    }
  };

  rows().forEach((row, i) => {
    (row as any)._hook = seed[i] ?? newHook();
    bindRow(row);
  });

  /** Reflect the row's state back into its compact display. */
  const syncRow = (row: HTMLElement): void => {
    const hook = rowHook(row);
    const chip = row.querySelector<HTMLElement>(".hook-row-event");
    if (chip) {
      chip.textContent = hook.event_type;
      chip.dataset.tooltip = eventHint(hook.event_type);
    }
    const nameEl = row.querySelector<HTMLElement>(".hook-row-name-text");
    if (nameEl) nameEl.textContent = hook.name;
    const on = row.querySelector<HTMLInputElement>(".hook-row-enabled");
    if (on) on.checked = hook.enabled !== false;
  };

  // -- Per-hook sub-page (same container, swapped view) -------------------
  const openDetail = (row: HTMLElement): void => {
    const hook = rowHook(row);
    detailView.innerHTML = `
        ${modelFormRow(`<label class="model-form-label model-form-label--inline" for="hook-d-name">
            <span class="model-form-required">*</span>${t("settings.hooksName")}
            ${modelFormHelpButton(t("settings.hooksNameDesc"))}
          </label>
          <input type="text" id="hook-d-name" class="model-form-input" autocomplete="off" spellcheck="false"
            placeholder="${esc(t("settings.hooksNamePlaceholder"))}" value="${esc(hook.name)}" />
        `)}
        ${modelFormRow(`${modelFormLabel("hook-d-event")}<span class="model-form-required">*</span>${t("settings.hooksEvent")}</label>
          <div class="model-form-dropdown-row">
            ${host.renderDropdown("hook-d-event", eventOptions, hook.event_type, () => {})}
          </div>
        `)}
        ${modelFormRow(`${modelFormLabel("hook-d-type")}<span class="model-form-required">*</span>${t("settings.hooksType")}</label>
          <div class="model-form-dropdown-row">
            ${host.renderDropdown("hook-d-type", typeOptions, hook.hook_type, () => {})}
          </div>
        `)}
        ${modelFormRow(`<label class="model-form-label model-form-label--inline" for="hook-d-command">
            <span class="model-form-required">*</span>${t("settings.hooksCommand")}
            ${modelFormHelpButton(t("settings.hooksCommandDesc"))}
          </label>
          <div class="input-wrapper input-wrapper--dialog">
            <textarea id="hook-d-command" class="setting-rich-text setting-rich-text--md"
              spellcheck="false" placeholder="${esc(t("settings.hooksCommandPlaceholder"))}">${esc(hook.command)}</textarea>
          </div>
        `)}
        ${modelFormRow(`<label class="model-form-label model-form-label--inline" for="hook-d-matcher">
            ${t("settings.hooksMatcher")}
            ${modelFormHelpButton(t("settings.hooksMatcherDesc"))}
          </label>
          <input type="text" id="hook-d-matcher" class="model-form-input" autocomplete="off" spellcheck="false"
            placeholder="${esc(t("settings.hooksMatcherPlaceholder"))}" value="${esc(hook.matcher)}" />
        `)}
        ${modelFormRow(`<label class="model-form-label model-form-label--inline" for="hook-d-timeout">
            ${t("settings.hooksTimeout")}
            ${modelFormHelpButton(t("settings.hooksTimeoutDesc"))}
          </label>
          <input type="number" id="hook-d-timeout" class="model-form-input" min="100" step="100"
            placeholder="5000" value="${Number(hook.timeout_ms) > 0 ? Number(hook.timeout_ms) : 5000}" />
        `)}`;
    // Write-through: every control edits the row's own state, so nothing can
    // be lost on the way back and the back arrow needs no commit step.
    host.bindDropdown("hook-d-event", (v: string) => {
      hook.event_type = v;
    });
    host.bindDropdown("hook-d-type", (v: string) => {
      hook.hook_type = v;
    });
    const bindInput = (
      id: string,
      apply: (el: HTMLInputElement | HTMLTextAreaElement) => void,
    ): void => {
      detailView.querySelector(`#${id}`)?.addEventListener("input", (e) => {
        apply(e.target as HTMLInputElement | HTMLTextAreaElement);
      });
    };
    bindInput("hook-d-command", (el) => {
      hook.command = (el as HTMLTextAreaElement).value;
    });
    bindInput("hook-d-matcher", (el) => {
      hook.matcher = el.value;
    });
    bindInput("hook-d-timeout", (el) => {
      hook.timeout_ms = Number(el.value) || hook.timeout_ms;
    });
    bindInput("hook-d-name", (el) => {
      hook.name = el.value;
    });
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: detailView });
    }
    detailView.querySelector<HTMLInputElement>("#hook-d-name")?.focus();
    mainView.style.display = "none";
    detailView.style.display = "";
    if (titleEl) titleEl.textContent = `${t("settings.hooksTitle")} : ${hook.name || hook.event_type}`;
    if (panelBack) panelBack.style.display = "";
    // Save applies the whole list, so it lives on the main page only.
    if (footerEl) footerEl.style.display = "none";
    curRow = row;
    inDetail = true;
  };

  const goBack = (): void => {
    detailView.innerHTML = "";
    detailView.style.display = "none";
    mainView.style.display = "";
    if (titleEl) titleEl.textContent = mainTitle;
    if (panelBack) panelBack.style.display = "none";
    if (footerEl) footerEl.style.display = "";
    if (curRow) syncRow(curRow);
    curRow = null;
    inDetail = false;
  };

  overlay.addEventListener(
    "click",
    (e: Event) => {
      if (!inDetail) return;
      if ((e.target as HTMLElement).closest(".panel-editor-back")) {
        e.stopPropagation();
        e.preventDefault();
        goBack();
      }
    },
    true,
  );

  // -- Row actions -------------------------------------------------------
  overlay.querySelector("#hook-add-row")?.addEventListener("click", () => {
    const tmp = document.createElement("div");
    tmp.innerHTML = rowHtml(newHook());
    const row = tmp.firstElementChild as HTMLElement | null;
    if (!row) return;
    (row as any)._hook = newHook();
    list.appendChild(row);
    bindRow(row);
    // A brand-new row has no name yet, and the name is the first field of its
    // form: open the sub-page straight away instead of leaving a blank row.
    openDetail(row);
  });

  const removed: string[] = [];
  list.addEventListener("click", (e: Event) => {
    const target = e.target as HTMLElement;
    const detail = target.closest(".hook-row-detail");
    if (detail) {
      const row = detail.closest("[data-hook-row]") as HTMLElement | null;
      if (row) openDetail(row);
      return;
    }
    const del = target.closest(".hook-row-remove");
    if (del) {
      const row = del.closest("[data-hook-row]") as HTMLElement | null;
      if (!row) return;
      const id = rowHook(row).id;
      if (id) removed.push(id);
      row.remove();
    }
  });

  // -- Drag-to-reorder (same HTML5 pattern as the model rows) ------------
  let dragIdx: number | null = null;
  list.addEventListener("dragstart", (e) => {
    const handle = (e.target as HTMLElement).closest(".prov-model-drag");
    if (!handle) return;
    dragIdx = rows().indexOf(handle.closest("[data-hook-row]") as HTMLElement);
    const dt = (e as DragEvent).dataTransfer;
    if (!dt) return;
    dt.setData("text/plain", String(dragIdx));
    dt.effectAllowed = "move";
  });
  list.addEventListener("dragover", (e) => {
    if (dragIdx === null) return;
    e.preventDefault();
    const dt = (e as DragEvent).dataTransfer;
    if (dt) dt.dropEffect = "move";
    const all = rows();
    const target = all.findIndex((r) => {
      const b = r.getBoundingClientRect();
      return e.clientY >= b.top && e.clientY < b.bottom;
    });
    all.forEach((r) => r.classList.remove("drop-target"));
    if (target >= 0 && target !== dragIdx) all[target].classList.add("drop-target");
  });
  list.addEventListener("drop", (e) => {
    if (dragIdx === null) return;
    e.preventDefault();
    const all = rows();
    let target = all.findIndex((r) => {
      const b = r.getBoundingClientRect();
      return e.clientY >= b.top && e.clientY < b.bottom;
    });
    if (target < 0) target = all.length - 1;
    const from = dragIdx;
    dragIdx = null;
    all.forEach((r) => r.classList.remove("drop-target"));
    if (target === from) return;
    const srcRow = all[from];
    if (from < target) all[target].after(srcRow);
    else all[target].before(srcRow);
  });
  list.addEventListener("dragend", () => {
    dragIdx = null;
    rows().forEach((r) => r.classList.remove("drop-target"));
  });

  // -- Save the whole list ----------------------------------------------
  const okBtn = overlay.querySelector("#dialog-form-ok") as HTMLButtonElement | null;
  if (okBtn) okBtn.textContent = t("common.save");
  okBtn?.addEventListener("click", () => {
    if (inDetail) return;
    const hooks: ModeHookEntry[] = [];
    for (const row of rows()) {
      const hook = rowHook(row);
      if (!hook.name.trim()) {
        // The name is what identifies a hook everywhere: list row, dialog
        // title, log line. Refuse to save one without it and jump straight
        // to the first field of the offending hook.
        row.classList.add("hook-row-invalid");
        openDetail(row);
        Dialog.alert(t("settings.error"), t("settings.hooksNameRequired"));
        return;
      }
      if (!hook.command.trim()) {
        // Flag the offending row instead of failing silently: nothing is sent
        // until every row has a command.
        row.classList.add("hook-row-invalid");
        openDetail(row);
        Dialog.alert(t("settings.error"), t("settings.hooksCommandRequired"));
        return;
      }
      if (hook.hook_type === "command" && hook.command.includes("\n")) {
        // A command hook is executed directly (no shell), so it can only be
        // one executable line. Multi-line source is Python, not a command.
        row.classList.add("hook-row-invalid");
        openDetail(row);
        Dialog.alert(t("settings.error"), t("settings.hooksCommandMultiLine"));
        return;
      }
      row.classList.remove("hook-row-invalid");
      hooks.push({ ...hook, name: hook.name.trim(), command: hook.command.trim() });
    }
    for (const hookId of removed) {
      send({ type: "delete_workspace_hook", workspace: w.path, hook_id: hookId });
    }
    for (const hook of hooks) {
      send({ type: "save_workspace_hook", workspace: w.path, hook });
    }
    close();
  });
}

/** Row editor вЂ?the shared create/edit form of every settings table. */
function openHookDialog(host: any, scope: ModeHookScope, entry?: ModeHookEntry): void {
  const isEdit = !!entry;
  const esc = (value: unknown): string => escapeHtml(value ?? "");

  const eventOptions: DropdownOption[] = HOOK_EVENTS.map((ev) => ({
    id: ev,
    label: ev,
    hint: eventHint(ev),
  }));
  const typeOptions: DropdownOption[] = HOOK_TYPES.map((ty) => ({
    id: ty,
    label: t(`settings.hooksType_${ty}`),
    hint: t(`settings.hooksTypeHint_${ty}`),
  }));

  const help = (hintKey: string): string => modelFormHelpButton(t(hintKey));
  const row = (
    forId: string,
    labelKey: string,
    controlHtml: string,
    opts: { hintKey?: string; required?: boolean } = {},
  ): string =>
    modelFormRow(
      `${modelFormLabel(forId, "", opts.hintKey ? " model-form-label--inline" : "")}${opts.required ? '<span class="model-form-required">*</span>' : ""}${t(labelKey)}${opts.hintKey ? help(opts.hintKey) : ""}</label>${controlHtml}`,
    );
  const dropdownRow = (
    id: string,
    labelKey: string,
    options: DropdownOption[],
    current: string,
    hintKey?: string,
  ): string =>
    row(
      id,
      labelKey,
      `<div class="model-form-dropdown-row">${host.renderDropdown(id, options, current, () => {})}</div>`,
      { hintKey },
    );

  const bodyHtml = `
    ${row(
      "hook-name",
      "settings.hooksName",
      `<input type="text" id="hook-name" class="model-form-input" value="${esc(entry?.name)}" placeholder="${esc(t("settings.hooksNamePlaceholder"))}" autocomplete="off" spellcheck="false" />`,
      { required: true, hintKey: "settings.hooksNameDesc" },
    )}
    ${dropdownRow("hook-event", "settings.hooksEvent", eventOptions, entry?.event_type || HOOK_EVENTS[0], "settings.hooksEventDesc")}
    ${dropdownRow("hook-type", "settings.hooksType", typeOptions, entry?.hook_type || HOOK_TYPES[0], "settings.hooksTypeDesc")}
    ${row(
      "hook-matcher",
      "settings.hooksMatcher",
      `<input type="text" id="hook-matcher" class="model-form-input" value="${esc(entry?.matcher)}" placeholder="${esc(t("settings.hooksMatcherPlaceholder"))}" autocomplete="off" spellcheck="false" />`,
      { hintKey: "settings.hooksMatcherDesc" },
    )}
    ${row(
      "hook-command",
      "settings.hooksCommand",
      `<div class="input-wrapper input-wrapper--dialog">
        <textarea id="hook-command" class="setting-rich-text setting-rich-text--md" spellcheck="false" placeholder="${esc(t("settings.hooksCommandPlaceholder"))}">${esc(entry?.command)}</textarea>
      </div>`,
      { required: true, hintKey: "settings.hooksCommandDesc" },
    )}
    ${row(
      "hook-timeout",
      "settings.hooksTimeout",
      `<input type="number" id="hook-timeout" class="model-form-input" min="100" step="100" value="${Number(entry?.timeout_ms) > 0 ? Number(entry?.timeout_ms) : 5000}" placeholder="5000" />`,
      { hintKey: "settings.hooksTimeoutDesc" },
    )}`;

  const title = isEdit ? `${t("settings.hooksEdit")} В· ${hookLabel(entry!)}` : scopeLabel(scope);
  const { overlay, close } = host._showFormDialog(title, bodyHtml, true);

  let eventType = entry?.event_type || HOOK_EVENTS[0];
  let hookType = entry?.hook_type || HOOK_TYPES[0];
  host.bindDropdown("hook-event", (val: string) => {
    eventType = val || eventType;
  });
  host.bindDropdown("hook-type", (val: string) => {
    hookType = val || hookType;
  });

  const read = (id: string): string =>
    ((overlay.querySelector(`#${id}`) as HTMLInputElement | null)?.value ?? "").trim();

  (overlay.querySelector("#hook-name") as HTMLInputElement | null)?.focus();

  const okBtn = overlay.querySelector("#dialog-form-ok") as HTMLButtonElement | null;
  if (okBtn) okBtn.textContent = isEdit ? t("common.save") : t("settings.hooksAdd");
  okBtn?.addEventListener("click", () => {
    const name = read("hook-name");
    if (!name) {
      Dialog.alert(t("settings.error"), t("settings.hooksNameRequired"));
      return;
    }
    const command = read("hook-command");
    if (!command) {
      Dialog.alert(t("settings.error"), t("settings.hooksCommandRequired"));
      return;
    }
    if (hookType === "command" && command.includes("\n")) {
      Dialog.alert(t("settings.error"), t("settings.hooksCommandMultiLine"));
      return;
    }
    const hook: ModeHookEntry = {
      id: entry?.id || "",
      event_type: eventType,
      matcher: read("hook-matcher"),
      hook_type: hookType,
      command: command,
      timeout_ms: Number(read("hook-timeout")) || 5000,
      // Editing never silently re-enables a disabled hook.
      enabled: entry ? entry.enabled !== false : true,
      name: name,
    };
    send({ type: "save_mode_hook", scope, hook: hook });
    close();
  });
}

/** Fetch the current mode-scoped hooks from the backend. */
export function requestModeHooksImpl(this: any): void {
  send({ type: "list_mode_hooks" });
  void this;
}
