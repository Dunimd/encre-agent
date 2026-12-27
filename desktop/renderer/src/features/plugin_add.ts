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
 * The ONE add-plugin editor, shared by the market, the Plugins settings panel
 * and the Sub-Agent / Skills / Connector settings panels.
 *
 * Every path funnels into the standard-plugin install pipeline: a manual
 * configuration is converted by the backend into a standard EA Python plugin
 * package (`plugin_install_agent` / `plugin_install_connector`), a plain ZIP goes
 * through `plugin_install`, and a plugin package (.whl / .zip) installs
 * directly through the same door.
 *
 * Callers may fix the plugin type (`opts.type`): the type dropdown is then
 * hidden and only the install-method dropdown stays, with the method options
 * and default derived from that type:
 *   agent / mcp → manual (default), plugin package, ZIP
 *   skill       → plugin package (default), ZIP
 *   tool / core → plugin package only (no manual, no ZIP)
 */

import { t } from "./i18n.js";
import { isDemoMode, demoModelName } from "./demo_mode.js";
import { send } from "../core/ws.js";
import { getState, showToast } from "../core/state.js";
import { permissionModeGroup } from "../core/permission_mode.js";
import { permissionPickerHtml, bindPermissionPicker } from "../ui/permission_picker.js";
import { modelProviderDisplayNameImpl } from "../app-model-selector.js";
import { dropHintHtml, lucideIcon, modelFormRow, modelFormLabel } from "../ui/primitives.js";
import { safeCreateIcons } from "../core/ui_boundary.js";
import { renderDropdownImpl, bindDropdownImpl, type DropdownOption } from "../ui/dropdown.js";
import { activeContentRoot, registerSurface, unregisterSurface } from "../core/scope.js";
import { removeAnimated } from "../ui/animate.js";
import { mountPanelEditor } from "../ui/panel_editor.js";
import { iconButton } from "../ui/icon-button.js";

export type PluginAddType = "agent" | "mcp" | "skill" | "tool" | "core";
export type PluginAddMethod = "manual" | "zip" | "plugin";

export interface PluginAddEditorOptions {
  /** Fixed plugin type; when set the type dropdown is hidden. */
  type?: PluginAddType;
  /** Settings panel that owns the editor (shelved on panel hops, restored on
   *  return).  Omit for a standalone ephemeral editor. */
  panelKey?: string;
  /** Called once the editor node has been removed from the DOM. */
  onClosed?: () => void;
}

/** The one open editor, so a second open request is a no-op instead of a
 *  duplicate overlay. */
let _active: { editor: HTMLElement; close: () => void } | null = null;

/** Close the open add-plugin editor, if any. */
export function closePluginAddEditor(): void {
  _active?.close();
}

const MANUAL_TYPES: readonly PluginAddType[] = ["agent", "mcp"];
const PLUGIN_ONLY_TYPES: readonly PluginAddType[] = ["tool", "core"];

function methodOptionsFor(type: PluginAddType, all: DropdownOption[]): DropdownOption[] {
  if (MANUAL_TYPES.includes(type)) return all;
  if (PLUGIN_ONLY_TYPES.includes(type)) return all.filter((o) => o.id === "plugin");
  return all.filter((o) => o.id === "plugin" || o.id === "zip");
}

function defaultMethodFor(type: PluginAddType): PluginAddMethod {
  return MANUAL_TYPES.includes(type) ? "manual" : "plugin";
}

function editorTitle(type?: PluginAddType): string {
  if (type === "agent") return t("settings.addSubAgent");
  if (type === "mcp") return t("settings.addMcpServer");
  if (type === "skill") return t("settings.addSkill");
  return t("market.addPlugin");
}

/** Open the shared add-plugin editor on the active content root. */
export function openPluginAddEditor(opts: PluginAddEditorOptions = {}): void {
  if (_active) {
    const samePanel = !!opts.panelKey && _active.editor.dataset.panel === opts.panelKey;
    const visible = !_active.editor.classList.contains("panel-editor-off");
    if (_active.editor.isConnected && samePanel && visible) return;
    _active.close();
  }
  const host = activeContentRoot();
  if (!host) return;

  const envRowHtml = (): string => `
      <div class="mcp-env-row">
        <input type="text" class="model-form-input mcp-env-key" placeholder="${t("settings.mcpEnvKey")}" />
        <input type="text" class="model-form-input mcp-env-value" placeholder="${t("settings.mcpEnvValue")}" />
        ${iconButton({ extraClass: "mcp-env-remove", tooltip: t("settings.remove") })}
      </div>`;

  const typeOptions: DropdownOption[] = [
    { id: "agent", label: t("market.addTypeAgent") },
    { id: "mcp", label: t("market.addTypeMcp") },
    { id: "skill", label: t("market.addTypeSkill") },
    { id: "tool", label: t("market.addTypeTool") },
    { id: "core", label: t("market.addTypeCore") },
  ];
  const methodOptionsFull: DropdownOption[] = [
    { id: "manual", label: t("market.addMethodManual") },
    { id: "plugin", label: t("market.addMethodPlugin") },
    { id: "zip", label: t("market.addMethodZip") },
  ];
  const transportOptions: DropdownOption[] = [
    { id: "stdio", label: t("settings.transportTagStdio") },
    { id: "http", label: t("settings.transportTagHttp") },
  ];

  const allModels = getState().modelConfigs || [];
  const enabledModels = allModels.filter((m) => m.enabled !== false);
  const modelOptions: DropdownOption[] = enabledModels.map((m) => ({
    id: String(allModels.indexOf(m)),
    label: isDemoMode() ? demoModelName(m.model_id) : m.name,
    hint: modelProviderDisplayNameImpl.call(null, allModels.indexOf(m)),
  }));
  let agentModelIndex = (() => {
    const idx = getState().activeModelIndex;
    if (allModels[idx] && allModels[idx].enabled !== false) return idx;
    const first = allModels.findIndex((m) => m.enabled !== false);
    return first >= 0 ? first : idx;
  })();
  let agentPerm = permissionModeGroup("auto");

  const fixedType = opts.type;
  let addType: PluginAddType = fixedType ?? "agent";
  let method: PluginAddMethod = defaultMethodFor(addType);
  let transport: "stdio" | "http" = "stdio";
  let file: File | null = null;

  const typeColumnHtml = fixedType ? "" : `
            <div class="auto-model-perm-col">
              ${modelFormLabel("")}${t("market.addTypeLabel")}</label>
              <div class="model-form-dropdown-row">
                ${renderDropdownImpl("market-add-type-dd", typeOptions, addType, () => {})}
              </div>
            </div>`;

  let editor: HTMLElement;
  const closeEditor = (): void => {
    if (_active?.editor === editor) _active = null;
    unregisterSurface(editor);
    removeAnimated(editor, () => opts.onClosed?.(), "closing");
  };

  const handle = mountPanelEditor(host, {
    title: editorTitle(fixedType),
    chrome: {},
    bodyStyle: "",
    footerButtonsHtml: `
              <button type="button" class="btn" data-add-cancel>${t("common.cancel")}</button>
              <button type="button" class="btn btn--primary" data-add-ok>${t("common.confirm")}</button>`,
    cancelSelector: "[data-add-cancel]",
    onClose: () => closeEditor(),
    bodyHtml: `
      <div class="model-form-row auto-model-perm-row">${typeColumnHtml}
            <div class="auto-model-perm-col">
              ${modelFormLabel("")}${t("market.addMethodLabel")}</label>
              <div class="model-form-dropdown-row" data-add="method-dd-slot">
                ${renderDropdownImpl("market-add-method-dd", methodOptionsFor(addType, methodOptionsFull), method, () => {})}
              </div>
            </div>
          </div>
          <div class="market-add-form hidden" data-add-body="agent">
            ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.subAgentName")}</label><input type="text" class="model-form-input" data-add="agent-name" placeholder="${t("settings.subAgentNamePlaceholder")}" />`)}
            ${modelFormRow(`${modelFormLabel("")}${t("settings.description")}</label><input type="text" class="model-form-input" data-add="agent-desc" placeholder="${t("settings.subAgentDescPlaceholder")}" />`)}
            <div class="model-form-row auto-model-perm-row">
              <div class="auto-model-perm-col">
                ${modelFormLabel("")}${t("automation.modelLabel")}</label>
                <div class="model-form-dropdown-row">
                  ${renderDropdownImpl("market-add-agent-model-dd", modelOptions, String(agentModelIndex), () => {})}
                </div>
              </div>
              <div class="auto-model-perm-col">
                ${modelFormLabel("")}${t("input.permissionMode")}</label>
                <div class="model-form-dropdown-row">
                  ${permissionPickerHtml("market-add-agent-perm", agentPerm)}
                </div>
              </div>
            </div>
            ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.systemPrompt")}</label><div class="input-wrapper input-wrapper--dialog"><textarea class="setting-rich-text" data-add="agent-prompt" placeholder="${t("settings.subAgentSystemPromptPlaceholder")}"></textarea></div>`)}
          </div>
          <div class="market-add-form hidden" data-add-body="mcp">
            ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.serverName")}</label><input type="text" class="model-form-input" data-add="mcp-name" placeholder="${t("settings.mcpNamePlaceholder")}" />`)}
            ${modelFormRow(`${modelFormLabel("")}${t("settings.mcpTransport")}</label><div class="model-form-dropdown-row">
                ${renderDropdownImpl("market-add-mcp-transport", transportOptions, "stdio", () => {})}
              </div>`)}
            <div class="mcp-transport-fields" data-add="mcp-stdio">
              ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.mcpCommand")}</label><input type="text" class="model-form-input" data-add="mcp-command" placeholder="${t("settings.mcpCommandPlaceholder")}" />`)}
              ${modelFormRow(`${modelFormLabel("")}${t("settings.mcpArgs")}</label><input type="text" class="model-form-input" data-add="mcp-args" placeholder="${t("settings.mcpArgsPlaceholder")}" />`)}
            </div>
            <div class="mcp-transport-fields" data-add="mcp-http" style="display:none">
              ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.mcpUrl")}</label><input type="text" class="model-form-input" data-add="mcp-url" placeholder="${t("settings.mcpUrlPlaceholder")}" />`)}
            </div>
            <div class="model-form-row" style="flex-direction:column;align-items:stretch">
              <div class="mcp-env-label-row">
                ${modelFormLabel("")}${t("settings.mcpEnvVars")}</label>
                <button type="button" class="btn-icon" data-add="mcp-add-env" data-tooltip="${t("settings.mcpAddEnv")}">
                  ${lucideIcon("plus")}
                </button>
              </div>
              <div data-add="mcp-env-list"></div>
            </div>
          </div>
          <div class="market-add-form hidden" data-add-body="zip">
            <div class="market-add-dropzone" data-add-pick>
              ${dropHintHtml({
                variant: "plugin",
                title: t("market.addZipHint"),
                titleClass: "market-add-drop-hint",
                subClass: "market-add-drop-file",
              })}
              <input type="file" accept=".zip" class="market-add-file-input" style="display:none" />
            </div>
          </div>`,
  });
  editor = handle.editor;
  editor.dataset.marketAdd = "1";
  if (fixedType) editor.dataset.pluginAddType = fixedType;
  _active = { editor, close: closeEditor };

  // Scope the editor to its owner view: a settings panel surface when
  // `panelKey` is given (shelved on panel hops, restored on return), else an
  // ephemeral surface closed by every view switch.
  const panelKey = opts.panelKey || "";
  if (panelKey) editor.dataset.panel = panelKey;
  registerSurface(editor, {
    scope: panelKey ? "panel" : "ephemeral",
    panelKey: panelKey || undefined,
    mode: panelKey ? "self" : undefined,
    onHide: panelKey ? () => editor.classList.add("panel-editor-off") : undefined,
    onShow: panelKey ? () => editor.classList.remove("panel-editor-off") : undefined,
    onClose: () => closeEditor(),
  });

  const body = editor.querySelector(".dialog-body") as HTMLElement;
  const okBtn = editor.querySelector("[data-add-ok]") as HTMLButtonElement;

  const rebuildMethodDd = (reset: boolean): void => {
    const slot = editor.querySelector("[data-add=\"method-dd-slot\"]") as HTMLElement | null;
    if (!slot) return;
    const choices = methodOptionsFor(addType, methodOptionsFull);
    if (reset || !choices.some((o) => o.id === method)) method = defaultMethodFor(addType);
    slot.innerHTML = renderDropdownImpl("market-add-method-dd", choices, method, () => {});
    bindDropdownImpl("market-add-method-dd", (val) => {
      method = val as PluginAddMethod;
      refreshBody();
    });
    // Re-rendering the slot replaces the hydrated chevron with a fresh
    // `<i data-lucide="chevron-down">`; hydrate it again so the standard
    // dropdown keeps its arrow like every other dropdown.
    safeCreateIcons(slot);
  };
  const refreshBody = (): void => {
    const manualView = (addType === "agent" || addType === "mcp") && method === "manual";
    const next = manualView ? addType : "zip";
    body.querySelectorAll<HTMLElement>("[data-add-body]").forEach((el) => {
      el.classList.toggle("hidden", el.dataset.addBody !== next);
    });
    const hint = body.querySelector(".market-add-drop-hint") as HTMLElement | null;
    if (hint) hint.textContent = method === "plugin" ? t("market.addPluginHint") : t("market.addZipHint");
    const picker = body.querySelector(".market-add-file-input") as HTMLInputElement | null;
    if (picker) picker.accept = method === "plugin" ? ".whl,.zip" : ".zip";
    okBtn.textContent = manualView ? t("common.confirm") : t("market.install");
  };
  rebuildMethodDd(false);
  refreshBody();

  handle.registerDirtyProbe(() => JSON.stringify({
    type: addType,
    method,
    transport,
    file: file ? `${file.name}:${file.size}` : "",
  }));

  const submit = (): void => {
    const toastErr = (msg: string): void => showToast(t("market.brand"), msg, "error");
    const manualView = (addType === "agent" || addType === "mcp") && method === "manual";
    if (!manualView) {
      if (!file) { toastErr(t("market.addNeedFile")); return; }
      const reader = new FileReader();
      reader.onload = () => {
        const data = String(reader.result || "");
        const b64 = data.includes(",") ? data.slice(data.indexOf(",") + 1) : data;
        send({ type: "plugin_install", data_b64: b64, filename: file!.name });
        showToast(t("market.brand"), t("market.install"));
      };
      reader.readAsDataURL(file);
      closeEditor();
      return;
    }
    if (addType === "mcp") {
      const name = (body.querySelector("[data-add=\"mcp-name\"]") as HTMLInputElement)?.value?.trim() || "";
      if (!name) { toastErr(t("settings.mcpNameRequired")); return; }
      const server: Record<string, unknown> = { type: transport };
      if (transport === "http") {
        const url = (body.querySelector("[data-add=\"mcp-url\"]") as HTMLInputElement)?.value?.trim() || "";
        if (!url) { toastErr(t("settings.mcpUrlRequired")); return; }
        server.url = url;
        server.timeout = 60;
      } else {
        const command = (body.querySelector("[data-add=\"mcp-command\"]") as HTMLInputElement)?.value?.trim() || "";
        if (!command) { toastErr(t("settings.mcpCommandRequired")); return; }
        server.command = command;
        const argsRaw = (body.querySelector("[data-add=\"mcp-args\"]") as HTMLInputElement)?.value?.trim() || "";
        server.args = argsRaw ? argsRaw.split(/\s+/) : [];
      }
      // A row without a key is dropped (unnamed variables cannot be
      // addressed); an empty VALUE is kept — an unset variable is meaningful.
      const env: Record<string, string> = {};
      body.querySelectorAll<HTMLElement>("[data-add=\"mcp-env-list\"] .mcp-env-row").forEach((row) => {
        const k = (row.querySelector(".mcp-env-key") as HTMLInputElement)?.value?.trim();
        const v = (row.querySelector(".mcp-env-value") as HTMLInputElement)?.value || "";
        if (k) env[k] = v;
      });
      if (Object.keys(env).length > 0) server.env = env;
      send({ type: "plugin_install_connector", connector_kind: "mcp", name, config: server });
      showToast(t("market.brand"), t("market.install"));
      closeEditor();
      return;
    }
    const name = (body.querySelector("[data-add=\"agent-name\"]") as HTMLInputElement)?.value?.trim() || "";
    const description = (body.querySelector("[data-add=\"agent-desc\"]") as HTMLInputElement)?.value?.trim() || "";
    const prompt = (body.querySelector("[data-add=\"agent-prompt\"]") as HTMLTextAreaElement)?.value || "";
    if (!name) { toastErr(t("settings.subAgentNameRequired")); return; }
    if (!prompt.trim()) { toastErr(t("settings.subAgentPromptRequired")); return; }
    send({
      type: "plugin_install_agent",
      agent: {
        name, description, system_prompt: prompt.trim(),
        model_index: agentModelIndex, permission_mode: agentPerm,
      },
    });
    showToast(t("market.brand"), t("market.install"));
    closeEditor();
  };

  editor.addEventListener("click", (e) => {
    if ((e.target as HTMLElement).closest("[data-add-ok]")) submit();
  });
  if (!fixedType) {
    bindDropdownImpl("market-add-type-dd", (val) => {
      addType = (val === "mcp" || val === "skill" || val === "tool" || val === "core") ? val : "agent";
      // Switching the type resets the method to that type's default and
      // rebuilds the option set (manual / plugin / zip availability differs).
      rebuildMethodDd(true);
      refreshBody();
    });
  }

  bindDropdownImpl("market-add-mcp-transport", (val) => {
    transport = (val === "http" ? "http" : "stdio");
    const stdioEl = body.querySelector("[data-add=\"mcp-stdio\"]") as HTMLElement | null;
    const httpEl = body.querySelector("[data-add=\"mcp-http\"]") as HTMLElement | null;
    if (stdioEl) stdioEl.style.display = transport === "http" ? "none" : "";
    if (httpEl) httpEl.style.display = transport === "http" ? "" : "none";
  });
  const envList = body.querySelector("[data-add=\"mcp-env-list\"]") as HTMLElement;
  body.querySelector("[data-add=\"mcp-add-env\"]")?.addEventListener("click", () => {
    const row = document.createElement("div");
    row.innerHTML = envRowHtml();
    const el = row.firstElementChild as HTMLElement;
    envList.appendChild(el);
    el.querySelector<HTMLInputElement>(".mcp-env-key")?.focus();
    safeCreateIcons(el);
  });
  envList.addEventListener("click", (e) => {
    const btn = (e.target as HTMLElement).closest(".mcp-env-remove");
    if (btn) (btn.closest(".mcp-env-row") as HTMLElement | null)?.remove();
  });

  const dropzone = body.querySelector(".market-add-dropzone") as HTMLElement;
  const fileInput = body.querySelector(".market-add-file-input") as HTMLInputElement;
  const dropFile = body.querySelector(".market-add-drop-file") as HTMLElement;
  dropzone.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => {
    const picked = fileInput.files?.[0] || null;
    file = picked;
    dropFile.textContent = picked?.name || "";
  });
  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
    dropzone.classList.add("ea-drop-target");
  });
  dropzone.addEventListener("dragleave", (e) => {
    if (!dropzone.contains((e as DragEvent).relatedTarget as Node | null)) {
      dropzone.classList.remove("ea-drop-target");
    }
  });
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("ea-drop-target");
    const dropped = e.dataTransfer?.files?.[0] || null;
    if (dropped) {
      file = dropped;
      dropFile.textContent = dropped.name;
    }
  });

  bindDropdownImpl("market-add-agent-model-dd", (val) => {
    const idx = parseInt(val);
    if (!Number.isNaN(idx)) agentModelIndex = idx;
  });
  bindPermissionPicker(body, "market-add-agent-perm", agentPerm, {
    onChange: (value) => { agentPerm = permissionModeGroup(value); },
  });
}
