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
 * Gateway adapter dialogs: connector authorisation, QR scan binding,
 * credential field rows and the stage-2 config / unbind surface for every
 * scan-login adapter (WeChat, WeCom, QQ Bot and manual connectors).
 *
 * Every function takes the settings panel as `this` and uses its helpers for
 * escaping, dropdowns, eye toggles and panel repaints.
 */
import { getState, setSettings } from "../core/state.js";
import { send } from "../core/ws.js";
import { isDemoMode, demoItemName } from "../features/demo_mode.js";
import { t } from "../features/i18n.js";
import { Dialog } from "../ui/dialog.js";
import { openConnectorAuth, type ConnectorAuthConfigStage } from "../ui/connector_auth.js";
import type { FieldValidationRule, FieldValidationRules } from "../ui/form_validation.js";
import { connectorPluginPermissions } from "../ui/plugin_permissions.js";
import { platformIconHtml, overlayGlyphSvg } from "../ui/icons.js";
import { modelFormRow, modelFormLabel } from "../ui/primitives.js";
import {
  bindTargetModelSelection,
  parseTargetModelSelection,
  readTargetModelSelection,
  readTargetModelSelectionEnabled,
  renderTargetModelSelection,
  resolveTargetModelSelectionEnabled,
  serializeTargetModelSelection,
} from "./model-selection.js";

type AdapterFieldDef = {
  key: string;
  labelKey: string;
  type: "text" | "password" | "number" | "textarea";
  placeholderKey?: string;
};

/** Per-field format checks passed to the shared form validation layer; each
 *  adapter field validates according to its own key/placeholder semantics. */
function connectorFieldRules(fields: AdapterFieldDef[]): FieldValidationRules {
  const rules: FieldValidationRules = {};
  for (const f of fields) {
    const key = f.key.toLowerCase();
    const ph = (f.placeholderKey || "").toLowerCase();
    const label = (f.labelKey || "").toLowerCase();
    let validate: FieldValidationRule["validate"];
    if (key === "port" || key.endsWith("_port") || ph.includes("port") || f.type === "number") {
      validate = (value) => {
        if (!/^\d+$/.test(value)) return t("common.invalidPort");
        const n = Number(value);
        return n >= 1 && n <= 65535 ? null : t("common.invalidPort");
      };
    } else if (ph.includes("serviceaccount") || key.includes("json")) {
      validate = (value) => {
        try {
          const parsed = JSON.parse(value);
          return parsed && typeof parsed === "object" ? null : t("common.invalidJson");
        } catch {
          return t("common.invalidJson");
        }
      };
    } else if (ph.includes("emailaddress") || key === "address") {
      validate = (value) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value) ? null : t("common.invalidEmail");
    } else if (ph.includes("url") || label.includes("url") || label.includes("homeserver")) {
      validate = (value) => {
        try {
          const u = new URL(value);
          return ["http:", "https:", "ws:", "wss:"].includes(u.protocol) && !!u.hostname
            ? null
            : t("common.invalidUrl");
        } catch {
          return t("common.invalidUrl");
        }
      };
    } else if (ph.includes("host") || key === "server") {
      validate = (value) => /^(?=.{1,253}$)[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*$/.test(value)
        ? null
        : t("common.invalidHost");
    } else if (ph.includes("phone") || key.includes("phone")) {
      validate = (value) => /^\+?[0-9]{6,15}$/.test(value) ? null : t("common.invalidPhone");
    } else if (key === "listen_path" || ph.includes("listenpath")) {
      validate = (value) => /^\/\S*$/.test(value) ? null : t("common.invalidPath");
    }
    if (validate) rules[f.key] = { validate };
  }
  return rules;
}

export function showAdapterConfigDialogImpl(this: any, defId: string): void {
  const adapterInfo = (getState().gatewayStatus?.adapters ?? []).find(a => a.name === defId);
  const configured = !!adapterInfo?.connected
    || Object.keys(getState().settings as unknown as Record<string, string>)
      .some(k => k.startsWith(`adapter_${defId}_`)
        && !!(getState().settings as unknown as Record<string, string>)[k]);
  const uiGate = ((adapterInfo?.ui ?? {}) as {
    name?: string;
    docs?: string;
    qr?: boolean;
    fields?: { key: string; labelKey: string; type: "text" | "password" | "number" | "textarea"; placeholderKey?: string }[];
  });
  const connectorName = isDemoMode() ? demoItemName("Connector", defId) : (uiGate.name || defId);

  // `authHandle` is assigned AFTER the call returns; the QR scan stage only
  // mounts on the go-to-configuration click (post-assignment), so the closure reads a
  // ready close handle.  Configured QR adapters show a readonly surface, no
  // scan �?they never touch `authHandle`.
  let authHandle: ReturnType<typeof openConnectorAuth> | undefined;

  authHandle = openConnectorAuth({
    connectorName,
    connectorIconHtml: platformIconHtml(defId, 34),
    docsUrl: uiGate.qr ? "" : (uiGate.docs || ""),
    // The permission list belongs to the ENTRY preview only: configured
    // connectors go straight to editing, so no rows are needed there.  The
    // rows come from the IM connector plugin's manifest permissions through
    // the shared plugin vocabulary (default registration permission omitted).
    permissions: configured
      ? []
      : connectorPluginPermissions("im", defId).map((p) => ({
          icon: p.icon,
          labelKey: p.labelKey,
          label: p.labelKey ? undefined : p.id,
        })),
    host: this._editorHost() ?? undefined,
    startAtConfig: configured,
    config: this._adapterConfigStage(defId, () => authHandle?.close),
    onCancel: () => { this._cleanupQrStage(); },
  });
}

/** Shared QR-scan area markup (first-config auth surface + re-edit dialog).
 *  Reuses the global `#dlg-weixin-qr-*` ids �?only one connector surface is
 *  open at a time, so the scan-result handler in events_bind stays valid. */
export function qrAreaHtmlImpl(this: any, defId: string): string {
  // The brand mark is embedded INTO the QR server-side (PIL punch inside the
  // quiet zone), so there is no floating DOM logo overlay here.
  void defId;
  return `<div id="dlg-weixin-qr-area" class="connector-qr-area">
      <div class="connector-qr-frame">
        <div class="connector-qr-viewport">
          <img id="dlg-weixin-qr-img" class="connector-qr-img" draggable="false" alt="" />
          <div id="dlg-weixin-qr-success" class="connector-qr-overlay connector-qr-overlay--success">
            <div class="connector-qr-overlay-icon">
              ${overlayGlyphSvg("check")}
            </div>
          </div>
          <div id="dlg-weixin-qr-refresh" class="connector-qr-overlay connector-qr-overlay--refresh">
            <div class="connector-qr-overlay-icon">
              ${overlayGlyphSvg("refresh")}
            </div>
          </div>
        </div>
      </div>
      <div id="dlg-weixin-qr-status" class="connector-qr-status">${t("settings.wechatScanning")}</div>
      <div id="dlg-weixin-qr-countdown" class="connector-qr-countdown"></div>
    </div>`;
}

/** Shared credential-field rows (first-config auth surface + re-edit
 *  dialog).  Inputs carry BOTH `id="dlg-<id>-<key>"` (dialog save path) and
 *  `data-connector-key="<key>"` (auth-surface save collection). */
export function adapterFieldRowsHtmlImpl(
  this: any,
  defId: string,
  fields: AdapterFieldDef[],
): string {
  const s = getState().settings;
  let bodyHtml = "";
  for (const f of fields) {
    const val = (s[`adapter_${defId}_${f.key}` as keyof typeof s] as string) ?? "";
    const ph = f.placeholderKey ? t("settings." + f.placeholderKey) : "";
    const phAttr = ph ? ` placeholder="${this.esc(ph)}"` : "";
    const dataKey = ` data-connector-key="${f.key}"`;
    if (f.type === "textarea") {
      bodyHtml += `
            ${modelFormRow(`${modelFormLabel(`dlg-${defId}-${f.key}`)}<span class="model-form-required">*</span>${t("settings." + f.labelKey)}</label><div class="input-wrapper input-wrapper--dialog"><textarea id="dlg-${defId}-${f.key}"${dataKey} class="setting-rich-text" spellcheck="false" required${phAttr}>${this.esc(val)}</textarea></div>`)}
            `;
    } else if (f.type === "password") {
      bodyHtml += `
            ${modelFormRow(`${modelFormLabel(`dlg-${defId}-${f.key}`)}<span class="model-form-required">*</span>${t("settings." + f.labelKey)}</label>
                <div class="model-form-input-wrap">
                    <input type="password" id="dlg-${defId}-${f.key}"${dataKey} class="model-form-input model-form-input--reveal" value="${this.esc(val)}" spellcheck="false" autocomplete="off" required${phAttr} />
                    <button class="model-form-eye-btn" type="button" data-eye-target="dlg-${defId}-${f.key}" title="${t("settings.revealSecret")}"><i data-lucide="eye"></i></button>
                </div>
            `)}
            `;
    } else {
      bodyHtml += `
            ${modelFormRow(`${modelFormLabel(`dlg-${defId}-${f.key}`)}<span class="model-form-required">*</span>${t("settings." + f.labelKey)}</label>
                <input type="${f.type}" id="dlg-${defId}-${f.key}"${dataKey} class="model-form-input" value="${this.esc(val)}" spellcheck="false" required${phAttr} />
            `)}
            `;
    }
  }
  return bodyHtml;
}

/** Start a QR scan stage inside `root` (auth-surface slot or a dialog body):
 *  flags the scan-result handler to accept events, fetches the QR, binds the
 *  refresh overlay, and registers the close callback so the handler can
 *  dismiss the surface once the phone confirms. */
export function bindQrScanStageImpl(this: any, defId: string, root: HTMLElement, close: () => void): void {
  (this as any)._wechatDialogOpen = true;
  (this as any)._qrAdapterId = defId;
  (this as any)._qrResultReceived = false;
  (this as any)._closeWeixinDialog = close;
  send({ type: "wechat_scan", adapter_id: defId });
  const refreshEl = root.querySelector("#dlg-weixin-qr-refresh") as HTMLElement;
  if (refreshEl) {
    refreshEl.addEventListener("click", () => {
      refreshEl.style.display = "none";
      (this as any)._qrResultReceived = false;
      const statusEl = document.getElementById("dlg-weixin-qr-status");
      if (statusEl) { statusEl.textContent = t("settings.wechatScanning"); statusEl.style.display = "block"; }
      const img = document.getElementById("dlg-weixin-qr-img") as HTMLImageElement | null;
      if (img) { img.style.display = "none"; img.src = ""; }
      send({ type: "wechat_scan", adapter_id: defId });
    });
  }
}

/** Reset QR-scan state after the surface closes (countdown timer + flags). */
export function cleanupQrStageImpl(this: any): void {
  (this as any)._wechatDialogOpen = false;
  (this as any)._qrResultReceived = false;
  (this as any)._qrAdapterId = null;
  (this as any)._closeWeixinDialog = null;
  if ((this as any)._qrCountdown) { clearInterval((this as any)._qrCountdown); (this as any)._qrCountdown = null; }
}

/** Build the stage-2 config surface for a connector (shared by first-config
 *  and edit: BOTH run on the unified auth shell).  `getClose` supplies the
 *  surface's programmatic close handle for the QR scan stage (assigned by
 *  the time the go-to-configuration action mounts it). */
export function adapterConfigStageImpl(this: any, defId: string, getClose?: () => (() => void) | undefined): ConnectorAuthConfigStage {
  const ui = ((getState().gatewayStatus?.adapters ?? []).find(a => a.name === defId)?.ui ?? {}) as {
    name?: string; desc?: string; qr?: boolean;
    fields?: AdapterFieldDef[];
  };
  const isQr = ui.qr === true;
  const s = getState().settings;
  const tFn = t;
  const qrConnected = isQr
    && ((getState().gatewayStatus?.adapters ?? []).find(a => a.name === defId)?.connected ?? false)
    && (defId === "weixin" || defId === "wecom"
      || !!(s[`adapter_${defId}_app_id` as keyof typeof s] as string));

  const modelSectionHtml = (): string => {
    if (isQr && !qrConnected) return "";
    const models = getState().modelConfigs || [];
    const selected = parseTargetModelSelection(s[`adapter_${defId}_models` as keyof typeof s] as string);
    const poolEnabled = resolveTargetModelSelectionEnabled(
      s[`adapter_${defId}_models_enabled` as keyof typeof s],
      selected,
    );
    return renderTargetModelSelection({
      id: defId,
      models,
      selected,
      checked: poolEnabled,
      t: tFn,
      disabled: s.model_pool_enabled === false,
    });
  };
  const bindModelSelection = (root: HTMLElement): void => { if (!isQr || qrConnected) bindTargetModelSelection(root, defId); };
  // Shared commit for the credential/model-pool stage: writes submitted field
  // values plus the model-pool selection (and the enable switch when present).
  const saveAdapterStage = (values: Record<string, string>, root?: HTMLElement): void => {
    const current = { ...getState().settings };
    const config: Record<string, any> = {};
    for (const [k, v] of Object.entries(values)) {
      (current as any)[`adapter_${defId}_${k}`] = v;
      config[`adapter_${defId}_${k}`] = v;
    }
    if (root) {
      const enableInput = root.querySelector(`#adapter-enable-${defId}`) as HTMLInputElement | null;
      if (enableInput) {
        config[`adapter_${defId}_enabled`] = enableInput.checked;
        (current as any)[`adapter_${defId}_enabled`] = enableInput.checked;
      }
      const selectedModels = readTargetModelSelection(root, defId);
      const modelsJson = serializeTargetModelSelection(selectedModels);
      const poolEnabled = readTargetModelSelectionEnabled(root, defId);
      (current as any)[`adapter_${defId}_models`] = modelsJson;
      config[`adapter_${defId}_models`] = modelsJson;
      (current as any)[`adapter_${defId}_models_enabled`] = poolEnabled;
      config[`adapter_${defId}_models_enabled`] = poolEnabled;
    }
    setSettings(current as any);
    send({ type: "configure", config });
    this.renderGateway();
  };

  if (isQr) {
    if (qrConnected) {
      const appIdRaw = (s[`adapter_${defId}_app_id` as keyof typeof s] as string) ?? "";
      const appId = defId === "weixin"
        ? ((s["adapter_weixin_account_id" as keyof typeof s] as string) ?? "")
        : defId === "wecom"
          ? ((s["adapter_wecom_bot_id" as keyof typeof s] as string) ?? "")
          : appIdRaw;
      const secretKey = defId === "weixin" ? "token" : defId === "wecom" ? "secret" : "client_secret";
      const secret = (s[`adapter_${defId}_${secretKey}` as keyof typeof s] as string) ?? "";
      const apiUrl = defId === "weixin"
        ? ((s["adapter_weixin_base_url" as keyof typeof s] as string) ?? "")
        : "";
      const secretLabel = defId === "weixin"
        ? tFn("settings.fieldToken")
        : defId === "wecom" ? tFn("settings.fieldSecret") : tFn("settings.fieldClientSecret");
      const appIdLabel = defId === "wecom" ? tFn("settings.fieldWecomBotId") : tFn("settings.fieldAppId");
      const apiUrlRow = defId === "weixin" ? `
        ${modelFormRow(`${modelFormLabel("")}${tFn("settings.fieldWeixinApiUrl")}</label>
          <input type="text" class="model-form-input" value="${this.esc(apiUrl)}" readonly style="user-select:none;-webkit-user-select:none" />
        `, ` style="user-select:none;-webkit-user-select:none"`)}
        ` : "";
      // Read-only credential rows (QR bind already filled them); the model
      // selection lives on config page 2.  Page 1 advances with Next, page 2
      // commits with Save; Unbind is a separate destructive action on the far
      // left of page 1, never the primary button at Save/Next's position.
      const credentialsHtml = `
        ${modelFormRow(`${modelFormLabel("")}${appIdLabel}</label>
          <input type="text" class="model-form-input" value="${this.esc(appId)}" readonly style="user-select:none;-webkit-user-select:none" />
        `, ` style="user-select:none;-webkit-user-select:none"`)}
        ${modelFormRow(`${modelFormLabel("")}${secretLabel}</label>
          <div class="model-form-input-wrap" style="width:100%">
            <input type="password" id="dlg-weixin-token-input" class="model-form-input model-form-input--reveal" value="${this.esc(secret)}" readonly style="user-select:none;-webkit-user-select:none" />
            <button class="model-form-eye-btn" id="dlg-weixin-eye-btn" type="button" data-eye-target="dlg-weixin-token-input" title="${tFn("settings.revealSecret")}">
              <i data-lucide="eye"></i>
            </button>
          </div>
        `, ` style="user-select:none;-webkit-user-select:none"`)}${apiUrlRow}`;
      const modelHtml = modelSectionHtml();
      return {
        html: credentialsHtml,
        ...(modelHtml ? { secondPage: { html: modelHtml } } : {}),
        showSave: !!modelHtml,
        onMount: (root) => { this._bindEyeToggles(root); bindModelSelection(root); },
        unbindLabel: tFn("settings.wechatUnbind"),
        onUnbind: (done: () => void) => {
          const platformName = tFn(`settings.adapterName${defId.charAt(0).toUpperCase() + defId.slice(1)}`);
          Dialog.confirm(tFn("settings.wechatUnbind"), tFn("settings.wechatUnbindConfirm").replace("{name}", platformName)).then((confirmed) => {
            if (!confirmed) return;
            const unbindKeys = this._adapterUnbindKeys(defId);
            send({ type: "configure", config: unbindKeys });
            setSettings({ ...getState().settings, ...unbindKeys } as any);
            this.renderGateway();
            done();
          });
        },
        onSave: (values, root) => saveAdapterStage(values, root),
      };
    }
    // Not connected: QR scan stage, Cancel only (Save appears once bound).
    return {
      html: this._qrAreaHtml(defId),
      showSave: false,
      onMount: (root) => { this._bindQrScanStage(defId, root, getClose?.() ?? (() => {})); },
    };
  }

  // Manual connector: credential rows + model selection, Cancel + Save.
  // Configured manual connectors additionally offer a danger Unbind action (clears
  // every adapter_<id>_* key �?the same reset the QR unbind does, generic).
  const manualConfigured = !!((getState().gatewayStatus?.adapters ?? []).find(a => a.name === defId)?.connected)
    || Object.keys(getState().settings as Record<string, unknown>)
      .some(k => k.startsWith(`adapter_${defId}_`) && !!(getState().settings as Record<string, unknown>)[k]);
  const manualModelHtml = modelSectionHtml();
  return {
    html: this._adapterFieldRowsHtml(defId, ui.fields ?? []),
    ...(manualModelHtml ? { secondPage: { html: manualModelHtml } } : {}),
    fieldRules: connectorFieldRules(ui.fields ?? []),
    showSave: true,
    onMount: (root) => { this._bindEyeToggles(root); bindModelSelection(root); },
    ...(manualConfigured ? {
      unbindLabel: tFn("settings.wechatUnbind"),
      onUnbind: (done: () => void) => {
        const platformName = tFn(`settings.adapterName${defId.charAt(0).toUpperCase() + defId.slice(1)}`);
        Dialog.confirm(tFn("settings.wechatUnbind"), tFn("settings.wechatUnbindConfirm").replace("{name}", platformName)).then((confirmed) => {
          if (!confirmed) return;
          const cur = getState().settings as Record<string, unknown>;
          const clear: Record<string, any> = {};
          for (const k of Object.keys(cur)) {
            if (k.startsWith(`adapter_${defId}_`)) clear[k] = "";
          }
          clear[`adapter_${defId}_enabled`] = false;
          clear[`adapter_${defId}_models_enabled`] = false;
          send({ type: "configure", config: clear });
          setSettings({ ...getState().settings, ...clear } as any);
          this.renderGateway();
          done();
        });
      },
    } : {}),
    onSave: (values, root) => saveAdapterStage(values, root),
  };
}

/** Reset keys for a QR adapter's unbind action (per-platform). */
export function adapterUnbindKeysImpl(this: any, defId: string): Record<string, any> {
  if (defId === "weixin") {
    return {
      adapter_weixin_enabled: false,
      adapter_weixin_token: "",
      adapter_weixin_account_id: "",
      adapter_weixin_base_url: "",
    };
  }
  if (defId === "wecom") {
    return {
      adapter_wecom_enabled: false, adapter_wecom_bot_id: "",
      adapter_wecom_secret: "",
    };
  }
  return {
    adapter_qqbot_enabled: false, adapter_qqbot_app_id: "",
    adapter_qqbot_client_secret: "",
  };
}
