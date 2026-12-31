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
 * Plugin login / credential surface.
 *
 * CLI plugins declare `manifest.auth` with one or more login methods:
 * `fields` (credential form saved through `plugin_auth_save`) and `device`
 * (interactive CLI login such as `gh auth login --web`, whose one-time code,
 * verification URL and completion state are streamed by the generic
 * `plugin_auth_login_*` session backend).  The card reuses the connector-auth
 * shell: preview stage first, then the config stage with method tabs and a
 * footer driven by the active method.  Logout uses the shared unbind slot.
 */
import { handleCodeCopyClick } from "../chat/chat_markdown.js";
import { pluginInfo, pluginStates } from "../core/plugin_info.js";
import { safeCreateIcons } from "../core/ui_boundary.js";
import { send } from "../core/ws.js";
import { escapeAttr, escapeHtml } from "../core/text.js";
import type {
  PluginAuthFieldStatus,
  PluginAuthLoginOption,
  PluginAuthLoginSession,
  PluginAuthMethodStatus,
  PluginAuthStatus,
  PluginStateEntry,
} from "../core/types.js";
import { Dialog } from "../ui/dialog.js";
import { bindDropdownImpl, renderDropdownImpl, type DropdownOption } from "../ui/dropdown.js";
import { openConnectorAuth, setConnectorAuthError } from "../ui/connector_auth.js";
import type { ConnectorAuthPermission } from "../ui/connector_auth.js";
import type { FieldValidationRules } from "../ui/form_validation.js";
import { docsLinkHtml } from "../ui/icon-button.js";
import { pluginIconHtml } from "../ui/plugin_assets.js";
import { pluginPermissionItems } from "../ui/plugin_permissions.js";
import { bindModelFormEyeToggles, modelFormLabel, modelFormRow } from "../ui/primitives.js";
import { t } from "./i18n.js";

export interface PluginAuthCardOptions {
  /** Plugin package name (the key used by `plugin_auth_*` frames). */
  name: string;
  /** Display name shown in alerts/confirmation copy. */
  displayName: string;
  /** Ready-to-use icon markup for the card's icon tile. */
  iconHtml: string;
  /** Declared plugin permissions shown on the connector-style preview card
   *  before the user advances to configuration (not-configured state only). */
  permissions?: ConnectorAuthPermission[];
  /** Manifest docs URL for the card's shared docs link. */
  docsUrl?: string;
  /** Optional paint owner supplied by the hosting view (market body). */
  host?: HTMLElement;
}

type PendingAuthKind = "status" | "session";

interface PendingAuthRequest {
  kind: PendingAuthKind;
  resolve: (value: PluginAuthStatus | PluginAuthLoginSession) => void;
  reject: (error: Error) => void;
  timer: number;
}

const AUTH_TIMEOUT_MS = 30_000;
const LOGIN_REQUEST_TIMEOUT_MS = 20_000;
const LOGIN_POLL_MS = 700;
const pendingAuth = new Map<string, PendingAuthRequest[]>();
let authListenerBound = false;

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

function removePendingRequest(name: string, entry: PendingAuthRequest): void {
  const queue = pendingAuth.get(name);
  if (!queue) return;
  const index = queue.indexOf(entry);
  if (index >= 0) queue.splice(index, 1);
  if (queue.length === 0) pendingAuth.delete(name);
}

function bindAuthListener(): void {
  if (authListenerBound) return;
  authListenerBound = true;
  window.addEventListener("encre-plugin-auth", (ev) => {
    const detail = (ev as CustomEvent<{
      type?: string;
      name?: string;
      status?: PluginAuthStatus;
      session?: PluginAuthLoginSession;
      message?: string;
    }>).detail;
    const name = detail?.name || "";
    const queue = name ? pendingAuth.get(name) : undefined;
    const pending = queue?.[0];
    if (!name || !queue || !pending) return;
    removePendingRequest(name, pending);
    window.clearTimeout(pending.timer);
    if (detail.type === "plugin_auth_error") {
      const fallback = pending.kind === "session"
        ? t("pluginAuth.loginFailed")
        : t("pluginAuth.loadFailed");
      pending.reject(new Error(detail.message || fallback));
      return;
    }
    if (pending.kind === "session") {
      pending.resolve(detail.session || ({} as PluginAuthLoginSession));
      return;
    }
    pending.resolve(detail.status || {});
  });
}

function enqueueAuthRequest<T extends PluginAuthStatus | PluginAuthLoginSession>(
  name: string,
  kind: PendingAuthKind,
  timeoutMs: number,
  dispatch: () => void,
): Promise<T> {
  bindAuthListener();
  return new Promise<T>((resolve, reject) => {
    const entry: PendingAuthRequest = {
      kind,
      resolve: resolve as PendingAuthRequest["resolve"],
      reject,
      timer: 0,
    };
    entry.timer = window.setTimeout(() => {
      removePendingRequest(name, entry);
      reject(new Error(kind === "session" ? t("pluginAuth.loginFailed") : t("pluginAuth.loadTimeout")));
    }, timeoutMs);
    const queue = pendingAuth.get(name);
    if (queue) queue.push(entry);
    else pendingAuth.set(name, [entry]);
    dispatch();
  });
}

function requestPluginAuth(
  action: "get" | "save" | "clear",
  name: string,
  payload: { refresh?: boolean; values?: Record<string, string>; method_id?: string } = {},
): Promise<PluginAuthStatus> {
  return enqueueAuthRequest<PluginAuthStatus>(name, "status", AUTH_TIMEOUT_MS, () => {
    if (action === "get") {
      send({ type: "plugin_auth_get", name, refresh: payload.refresh === true });
    } else if (action === "save") {
      send({
        type: "plugin_auth_save",
        name,
        values: payload.values || {},
        ...(payload.method_id ? { method_id: payload.method_id } : {}),
      });
    } else {
      send({ type: "plugin_auth_clear", name });
    }
  });
}

function requestLogin(
  action: "start" | "poll",
  name: string,
  payload: { method_id?: string; options?: Record<string, string>; session_id?: string },
): Promise<PluginAuthLoginSession> {
  return enqueueAuthRequest<PluginAuthLoginSession>(name, "session", LOGIN_REQUEST_TIMEOUT_MS, () => {
    if (action === "start") {
      send({
        type: "plugin_auth_login_start",
        name,
        method_id: payload.method_id || "",
        options: payload.options || {},
      });
    } else {
      send({ type: "plugin_auth_login_poll", name, session_id: payload.session_id || "" });
    }
  });
}

function cancelLoginSession(name: string, sessionId: string): void {
  if (!sessionId) return;
  send({ type: "plugin_auth_login_cancel", name, session_id: sessionId });
}

function localized(key: string | undefined, fallback: string): string {
  if (!key) return fallback;
  const value = t(key);
  return value && value !== key ? value : fallback;
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function openPluginAuthLoadError(options: PluginAuthCardOptions, err: unknown): void {
  const { displayName, iconHtml, permissions = [], docsUrl, host } = options;
  openConnectorAuth({
    connectorName: displayName,
    connectorIconHtml: iconHtml,
    docsUrl,
    host,
    configured: false,
    permissions,
    // Failure reuses the default preview surface: same icon pair, title,
    // permissions and single footer CTA (relabeled Retry) plus the shared
    // inline alert — no bespoke error layout and no duplicate Cancel button.
    previewError: errorMessage(err, t("pluginAuth.loadFailed")),
    ctaLabel: t("pluginAuth.retry"),
    onContinue: () => { void openPluginAuthCard(options); },
  });
}

function collectPanelValues(scope: ParentNode): Record<string, string> {
  const values: Record<string, string> = {};
  scope.querySelectorAll<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>(
    "input[data-connector-key], textarea[data-connector-key], select[data-connector-key]",
  ).forEach((el) => {
    values[el.dataset.connectorKey!] = el.value;
  });
  return values;
}

function fieldHtml(
  pluginName: string,
  methodId: string,
  field: PluginAuthFieldStatus,
  index: number,
  rules: FieldValidationRules,
): string {
  const safePlugin = pluginName.replace(/[^a-zA-Z0-9_-]/g, "-");
  const safeMethod = methodId.replace(/[^a-zA-Z0-9_-]/g, "-");
  const id = `plugin-auth-${safePlugin}-${safeMethod}-${index}`;
  // Only an Encre-stored value can be kept on blank save; an external CLI login
  // (authenticated without has_value) cannot be read back, so ask the user to
  // log in again and overwrite it on save.
  const secretSaved = field.secret && field.has_value;
  const required = !!field.required && !secretSaved;
  rules[field.key] = { required };
  const placeholder = secretSaved
    ? t("pluginAuth.secretSignedIn")
    : localized(field.placeholder_key, field.placeholder || "");
  const phAttr = placeholder ? ` placeholder="${escapeAttr(placeholder)}"` : "";
  const reqAttr = required ? " required" : "";
  const dataKey = ` data-connector-key="${escapeAttr(field.key)}"`;
  const labelText = escapeHtml(localized(field.label_key, field.label || field.key));
  const requiredMark = required ? `<span class="model-form-required">*</span>` : "";
  let control = "";
  if (field.type === "textarea") {
    const value = field.secret ? "" : (field.value || "");
    control = `<div class="input-wrapper input-wrapper--dialog"><textarea id="${id}"${dataKey} class="setting-rich-text" spellcheck="false" autocomplete="off"${reqAttr}${phAttr}>${escapeHtml(value)}</textarea></div>`;
  } else if (field.secret || field.type === "password") {
    control = `
      <div class="model-form-input-wrap">
        <input type="password" id="${id}"${dataKey} class="model-form-input model-form-input--reveal" value="" spellcheck="false" autocomplete="off"${reqAttr}${phAttr} />
        <button class="model-form-eye-btn" type="button" data-eye-target="${id}" title="${escapeAttr(t("settings.revealSecret"))}"><i data-lucide="eye"></i></button>
      </div>`;
  } else {
    const type = field.type === "number" ? "number" : "text";
    const value = field.value || "";
    control = `<input type="${type}" id="${id}"${dataKey} class="model-form-input" value="${escapeAttr(value)}" spellcheck="false" autocomplete="off"${reqAttr}${phAttr} />`;
  }
  return modelFormRow(`${modelFormLabel(id)}${labelText}${requiredMark}</label>${control}`);
}

function controlId(pluginName: string, methodId: string, suffix: string): string {
  const safePlugin = pluginName.replace(/[^a-zA-Z0-9_-]/g, "-");
  const safeMethod = methodId.replace(/[^a-zA-Z0-9_-]/g, "-");
  return `plugin-auth-${safePlugin}-${safeMethod}-${suffix}`;
}

function optionHtml(
  pluginName: string,
  methodId: string,
  option: PluginAuthLoginOption,
  index: number,
  rules: FieldValidationRules,
): string {
  const id = controlId(pluginName, methodId, `option-${index}`);
  rules[option.key] = { required: !!option.required };
  const labelText = escapeHtml(localized(option.label_key, option.label || option.key));
  const requiredMark = option.required ? `<span class="model-form-required">*</span>` : "";
  const dataKey = ` data-connector-key="${escapeAttr(option.key)}"`;
  const value = option.value ?? option.default ?? "";
  const placeholder = localized(option.placeholder_key, option.placeholder || "");
  const phAttr = placeholder ? ` placeholder="${escapeAttr(placeholder)}"` : "";
  const reqAttr = option.required ? " required" : "";
  let control = "";
  if (option.type === "select") {
    const choices: DropdownOption[] = (option.choices || []).map((choice) => ({
      id: choice.value,
      label: localized(choice.label_key, choice.label || choice.value),
    }));
    const current = choices.some((choice) => choice.id === value)
      ? value
      : (choices[0]?.id ?? "");
    const dropdownId = `${id}-select`;
    control = `
      <div class="model-form-dropdown-row">${renderDropdownImpl(dropdownId, choices, current, () => {})}</div>
      <input type="hidden" id="${id}"${dataKey} value="${escapeAttr(current)}" />`;
  } else if (option.type === "password") {
    control = `
      <div class="model-form-input-wrap">
        <input type="password" id="${id}"${dataKey} class="model-form-input model-form-input--reveal" value="" spellcheck="false" autocomplete="off"${reqAttr}${phAttr} />
        <button class="model-form-eye-btn" type="button" data-eye-target="${id}" title="${escapeAttr(t("settings.revealSecret"))}"><i data-lucide="eye"></i></button>
      </div>`;
  } else {
    control = `<input type="text" id="${id}"${dataKey} class="model-form-input" value="${escapeAttr(value)}" spellcheck="false" autocomplete="off"${reqAttr}${phAttr} />`;
  }
  return modelFormRow(`${modelFormLabel(id)}${labelText}${requiredMark}</label>${control}`);
}

function methodLabel(method: PluginAuthMethodStatus): string {
  return localized(method.label_key, method.label || method.id);
}

/**
 * Open the shared credential card for a plugin's declared `auth` block.
 * Fetches fresh masked status first so fields and login state are current;
 * delegated connector/MCP auth routes to its own configuration surface.
 */
export async function openPluginAuthCard(options: PluginAuthCardOptions): Promise<void> {
  const { name, displayName, iconHtml, permissions = [], docsUrl, host } = options;
  let status: PluginAuthStatus;
  try {
    status = await requestPluginAuth("get", name);
  } catch (err) {
    openPluginAuthLoadError(options, err);
    return;
  }
  if (!status || status.declared === false) return;
  if (status.delegated) {
    const connectorName = status.connector?.name || "";
    if (status.kind === "mcp" && connectorName) {
      (window as any).__encreOpenMcpServer?.(connectorName);
    } else {
      await Dialog.alert(t("pluginAuth.sectionTitle"), t("pluginAuth.delegatedHint"));
    }
    return;
  }
  const fallbackFields = status.fields || [];
  const methods: PluginAuthMethodStatus[] = status.methods && status.methods.length > 0
    ? status.methods
    : (fallbackFields.length > 0 ? [{ id: "fields", kind: "fields", fields: fallbackFields }] : []);
  if (methods.length === 0 && !status.configured) {
    await Dialog.alert(t("pluginAuth.sectionTitle"), t("pluginAuth.noFields"));
    return;
  }
  const configured = !!status.configured || !!status.authenticated;
  const rules: FieldValidationRules = {};
  let activeMethod: PluginAuthMethodStatus = methods[0] ?? { id: "fields", kind: "fields", fields: [] };
  let slotRoot: HTMLElement | null = null;
  let activeSessionId = "";
  let deviceViewHtml = "";
  let disposed = false;

  const tabsHtml = methods.length > 1
    ? `<div class="model-form-row plugin-auth-tabs" data-auth-tabs-row><div class="seg" role="tablist" data-auth-tabs>${methods.map((method, index) => `
        <button type="button" role="tab" class="seg-item${index === 0 ? " active" : ""}" data-method-id="${escapeAttr(method.id)}" aria-selected="${index === 0 ? "true" : "false"}">${escapeHtml(methodLabel(method))}</button>`).join("")}</div></div>`
    : "";
  const html = `<div class="plugin-auth-config" data-auth-config>${tabsHtml}<div data-auth-body></div></div>`;

  function saveButton(root?: HTMLElement | null): HTMLButtonElement | null {
    const scope = root || slotRoot;
    return scope?.closest<HTMLElement>(".connector-auth-card")?.querySelector<HTMLButtonElement>(".connector-auth-save") ?? null;
  }

  function labelForActiveMethod(): string {
    return activeMethod.kind === "device" ? t("pluginAuth.startBrowserLogin") : t("connector.save");
  }

  function setFormDisabled(root: HTMLElement, disabled: boolean): void {
    const panel = root.querySelector<HTMLElement>("[data-auth-body]") || root;
    panel.querySelectorAll<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement | HTMLButtonElement>(
      "input, select, textarea, .settings-dropdown-trigger",
    ).forEach((el) => {
      el.disabled = disabled;
    });
    panel.querySelectorAll<HTMLElement>(".settings-dropdown-wrap").forEach((el) => {
      el.classList.toggle("is-disabled", disabled);
    });
    root.querySelectorAll<HTMLButtonElement>(".seg-item[data-method-id]").forEach((el) => {
      el.disabled = disabled;
    });
  }

  function restoreDeviceForm(root: HTMLElement): void {
    deviceViewHtml = "";
    setFormDisabled(root, false);
    root.classList.remove("plugin-auth-slot--device");
    const config = root.querySelector<HTMLElement>("[data-auth-config]");
    config?.classList.remove("is-device");
    const tabsRow = root.querySelector<HTMLElement>("[data-auth-tabs-row]");
    if (tabsRow) tabsRow.hidden = false;
    renderActivePanel();
    const btn = saveButton(root);
    if (btn) btn.textContent = labelForActiveMethod();
  }

  function renderDevicePanel(root: HTMLElement, session: PluginAuthLoginSession): void {
    if (session.state === "success") {
      deviceViewHtml = "";
      return;
    }
    const config = root.querySelector<HTMLElement>("[data-auth-config]");
    const panel = root.querySelector<HTMLElement>("[data-auth-body]");
    const tabsRow = root.querySelector<HTMLElement>("[data-auth-tabs-row]");
    if (!config || !panel) return;
    config.classList.add("is-device");
    root.classList.add("plugin-auth-slot--device");
    if (tabsRow) tabsRow.hidden = true;
    let markup = "";
    if (!session.code && !session.url) {
      markup = `<div class="plugin-auth-device-status">${escapeHtml(t("pluginAuth.startingLogin"))}</div>`;
    } else {
      const copyHtml = session.code
        ? `<button class="btn-icon btn-icon--msg code-copy" type="button" data-tooltip="${escapeAttr(t("pluginAuth.copyCode"))}" data-code="${escapeAttr(session.code)}"><i data-lucide="copy" class="lucide lucide-sm"></i></button>`
        : "";
      const codeHtml = session.code
        ? `<div class="plugin-auth-device-code-row">
            <code class="plugin-auth-device-code">${escapeHtml(session.code)}</code>
            ${copyHtml}
          </div>`
        : "";
      const urlHtml = session.url
        ? `<a class="docs-link" href="${escapeAttr(session.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(t("pluginAuth.openBrowserPage"))}</a>`
        : `<div class="plugin-auth-device-status">${escapeHtml(t("pluginAuth.waitingForBrowser"))}</div>`;
      markup = `${codeHtml}${urlHtml}`;
    }
    if (markup === deviceViewHtml) return;
    deviceViewHtml = markup;
    panel.innerHTML = `<div class="plugin-auth-device">${markup}</div>`;
    safeCreateIcons(panel);
  }

  function renderActivePanel(): void {
    if (!slotRoot) return;
    const panel = slotRoot.querySelector<HTMLElement>("[data-auth-body]");
    if (!panel) return;
    const method = activeMethod;
    for (const key of Object.keys(rules)) delete rules[key];
    let bodyHtml = "";
    if (method.kind === "device") {
      bodyHtml = (method.options || [])
        .map((option, index) => optionHtml(name, method.id, option, index, rules))
        .join("");
    } else {
      bodyHtml = (method.fields || [])
        .map((field, index) => fieldHtml(name, method.id, field, index, rules))
        .join("");
    }
    panel.innerHTML = bodyHtml;
    const docsHtml = docsLinkHtml(docsUrl || "");
    if (docsHtml) {
      const firstLabel = panel.querySelector<HTMLElement>(".model-form-label");
      if (firstLabel && !firstLabel.querySelector(".docs-link")) {
        firstLabel.insertAdjacentHTML("beforeend", docsHtml);
      }
    }
    bindModelFormEyeToggles(panel);
    if (method.kind === "device") {
      (method.options || []).forEach((option, index) => {
        if (option.type !== "select") return;
        const id = controlId(name, method.id, `option-${index}`);
        bindDropdownImpl(`${id}-select`, (val) => {
          const hidden = panel.querySelector<HTMLInputElement>(`#${id}`);
          if (!hidden) return;
          hidden.value = val;
          hidden.dispatchEvent(new Event("change", { bubbles: true }));
        }, panel);
      });
    }
    safeCreateIcons(panel);
    slotRoot.querySelectorAll<HTMLButtonElement>(".seg-item[data-method-id]").forEach((btn) => {
      const active = btn.dataset.methodId === method.id;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });
    const btn = saveButton(slotRoot);
    if (btn && !activeSessionId) btn.textContent = labelForActiveMethod();
  }

  async function runDeviceLogin(
    method: PluginAuthMethodStatus,
    optionValues: Record<string, string>,
    root: HTMLElement,
  ): Promise<boolean> {
    const btn = saveButton(root);
    if (btn) btn.textContent = t("pluginAuth.startingLogin");
    setFormDisabled(root, true);
    let session: PluginAuthLoginSession;
    try {
      session = await requestLogin("start", name, { method_id: method.id, options: optionValues });
    } catch (err) {
      restoreDeviceForm(root);
      throw err;
    }
    if (disposed) {
      cancelLoginSession(name, session.session_id);
      restoreDeviceForm(root);
      return false;
    }
    activeSessionId = session.session_id;
    renderDevicePanel(root, session);
    if (btn) btn.textContent = t("pluginAuth.waitingForBrowser");
    while (!disposed) {
      if (session.state === "success") {
        activeSessionId = "";
        return true;
      }
      if (session.state === "failed" || session.state === "cancelled") {
        activeSessionId = "";
        restoreDeviceForm(root);
        throw new Error(session.error || t("pluginAuth.loginFailed"));
      }
      renderDevicePanel(root, session);
      await delay(LOGIN_POLL_MS);
      if (disposed || !activeSessionId) break;
      try {
        session = await requestLogin("poll", name, { session_id: activeSessionId });
      } catch (err) {
        if (disposed) break;
        const sessionId = activeSessionId;
        activeSessionId = "";
        cancelLoginSession(name, sessionId);
        restoreDeviceForm(root);
        throw err;
      }
    }
    if (activeSessionId) {
      cancelLoginSession(name, activeSessionId);
      activeSessionId = "";
    }
    restoreDeviceForm(root);
    return false;
  }

  openConnectorAuth({
    connectorName: displayName,
    connectorIconHtml: iconHtml,
    docsUrl,
    host,
    configured,
    permissions,
    // Always land on the connector-style preview stage first ("connect <plugin>"
    // + permissions + "Go to configure"), even when a credential already exists.
    startAtConfig: false,
    onCancel: () => {
      disposed = true;
      if (activeSessionId) {
        const sessionId = activeSessionId;
        activeSessionId = "";
        cancelLoginSession(name, sessionId);
      }
    },
    config: {
      html,
      fieldRules: rules,
      showSave: methods.length > 0,
      saveLabel: labelForActiveMethod(),
      onMount: (root) => {
        slotRoot = root;
        const tabs = root.querySelector<HTMLElement>("[data-auth-tabs]");
        tabs?.addEventListener("click", (ev) => {
          const target = (ev.target as HTMLElement | null)?.closest<HTMLButtonElement>(".seg-item[data-method-id]");
          if (!target || activeSessionId || target.disabled) return;
          const method = methods.find((item) => item.id === target.dataset.methodId);
          if (!method) return;
          activeMethod = method;
          const card = root.closest<HTMLElement>(".connector-auth-card");
          setConnectorAuthError(card?.querySelector<HTMLElement>(".connector-auth-error"), "");
          renderActivePanel();
        });
        root.addEventListener("click", (ev) => {
          handleCodeCopyClick(ev);
        });
        renderActivePanel();
      },
      onSave: async (_values, root) => {
        const method = activeMethod;
        const panel = root.querySelector<HTMLElement>("[data-auth-body]") || root;
        const values = collectPanelValues(panel);
        if (method.kind === "fields") {
          await requestPluginAuth("save", name, { values, method_id: method.id });
          return true;
        }
        return runDeviceLogin(method, values, root);
      },
      ...(configured ? {
        unbindLabel: t("pluginAuth.logout"),
        onUnbind: (done: () => void) => {
          void Dialog.confirm(
            t("pluginAuth.logoutTitle"),
            t("pluginAuth.logoutConfirm", { name: displayName }),
            { primary: t("pluginAuth.logout") },
          ).then(async (confirmed) => {
            if (!confirmed) return;
            try {
              await requestPluginAuth("clear", name);
              done();
            } catch (err) {
              await Dialog.alert(t("pluginAuth.logoutTitle"), errorMessage(err, t("connector.saveFailed")));
            }
          });
        },
      } : {}),
    },
  });
}

function pluginPermissions(entry: PluginStateEntry | undefined): ConnectorAuthPermission[] {
  if (!entry) return [];
  return pluginPermissionItems({
    permissions: entry.permissions,
    resources: entry.resources,
    uiPermissions: entry.ui_permissions,
  }).map((item) => ({
    icon: item.icon,
    labelKey: item.labelKey,
    label: item.labelKey ? undefined : item.id,
  }));
}

let autoAuthRequiredBound = false;

/** Opens the shared login card when a model-triggered CLI gate reports that
 *  authentication is missing. The same card is used by the market detail
 *  action, so there is no second configuration surface. */
function bindAutoAuthRequired(): void {
  if (autoAuthRequiredBound) return;
  autoAuthRequiredBound = true;
  window.addEventListener("encre-plugin-auth-required", (ev) => {
    const detail = (ev as CustomEvent<{ name?: string }>).detail;
    const name = (detail?.name || "").trim();
    if (!name) return;
    // A card is already visible (or being opened by another trigger).
    if (document.querySelector(".connector-auth-card")) return;
    const entry = (pluginStates() || []).find((item) => item.name === name);
    const info = pluginInfo(name);
    const icon = entry?.icon || info?.icon || "";
    void openPluginAuthCard({
      name,
      displayName: entry?.display_name || info?.display_name || name,
      iconHtml: pluginIconHtml(icon, name, { emojiClass: "market-emoji" }),
      permissions: pluginPermissions(entry),
      docsUrl: (entry?.docs || info?.docs || "").trim(),
    });
  });
}

bindAutoAuthRequired();
