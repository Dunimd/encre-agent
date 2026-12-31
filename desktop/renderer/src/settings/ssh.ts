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
 * SSH settings panel: a provider-style landing list of saved connections,
 * a per-connection editor dialog, and the global defaults dialog behind the
 * top-right settings action. Every control reuses the shared settings/model
 * form primitives so the panel matches the rest of Settings.
 */
// @ts-nocheck
import { getState, setSettings, showToast } from "../core/state.js";
import { send } from "../core/ws.js";
import { t } from "../features/i18n.js";
import { Dialog } from "../ui/dialog.js";
import { createFetchPicker } from "../ui/fetch-picker.js";
import { iconButton } from "../ui/icon-button.js";
import {
  emptyCenter,
  emptyTitle,
  settingsCard,
  modelTableCell,
  lucideIcon,
  modelFormRow,
  modelFormLabel,
  modelFormHelpButton,
} from "../ui/primitives.js";

type SshProfile = Record<string, any>;

function parseSshHosts(raw: unknown): Record<string, SshProfile> {
  let value: any = raw;
  if (typeof value === "string") {
    if (!value.trim()) return {};
    try {
      value = JSON.parse(value);
    } catch {
      return {};
    }
  }
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  return value as Record<string, SshProfile>;
}

function persistSshConfig(this: any, config: Record<string, unknown>): void {
  setSettings({ ...getState().settings, ...config });
  send({ type: "configure", config });
}

function sshFormRow(
  this: any,
  forId: string,
  labelKey: string,
  controlHtml: string,
  opts: { hintKey?: string; required?: boolean } = {},
): string {
  const label = `${modelFormLabel(forId, "", opts.hintKey ? " model-form-label--inline" : "")}${opts.required ? '<span class="model-form-required">*</span>' : ""}${this.esc(t(labelKey))}${opts.hintKey ? modelFormHelpButton(this.esc(t(opts.hintKey))) : ""}</label>`;
  return modelFormRow(`${label}${controlHtml}`);
}

export function renderSshImpl(this: any): void {
  const s = getState().settings;
  const savedHosts = parseSshHosts(s.ssh_hosts);
  const localHosts = parseSshHosts(s.ssh_local_hosts);
  const aliases = Array.from(new Set([...Object.keys(savedHosts), ...Object.keys(localHosts)])).sort((a, b) => a.localeCompare(b));
  const defaultUser = typeof s.ssh_default_user === "string" && s.ssh_default_user ? s.ssh_default_user : "root";
  const defaultPort = Number(s.ssh_default_port) > 0 ? Math.floor(Number(s.ssh_default_port)) : 22;

  const rowsHtml = aliases.map((alias) => {
    const isSaved = Object.prototype.hasOwnProperty.call(savedHosts, alias);
    const p = (isSaved ? savedHosts[alias] : localHosts[alias]) || {};
    const host = typeof p.host === "string" && p.host ? p.host : alias;
    const port = Number(p.port) > 0 ? Math.floor(Number(p.port)) : defaultPort;
    const user = typeof p.user === "string" && p.user ? p.user : defaultUser;
    const endpoint = `${user}@${host}:${port}`;
    return `
      <div class="model-table-row">
        <div class="model-cell-name">
          <div class="model-name-wrap">
            <span class="model-name-text">${this.esc(alias)}</span>
          </div>
        </div>
        ${modelTableCell("provider")}
          <span class="model-name-text">${this.esc(endpoint)}</span>
        </div>
        ${modelTableCell("actions")}
          <button class="btn-icon" data-action="edit" data-ssh-alias="${this.esc(alias)}" data-tooltip="${this.esc(t("settings.open"))}">
            ${lucideIcon("arrow-up-right")}
          </button>
          ${iconButton({ attrs: { "data-action": "delete", "data-ssh-alias": alias }, tooltip: t("settings.sshDelete") })}
        </div>
      </div>`;
  }).join("");

  const contentHtml = aliases.length === 0
    ? emptyCenter(lucideIcon("terminal", "lucide", "width:32px;height:32px") + emptyTitle(t("settings.sshEmpty")))
    : settingsCard() + `
        <div class="model-table">
          <div class="model-table-header">
            ${modelTableCell("name")}${this.esc(t("settings.sshConnection"))}</div>
            ${modelTableCell("provider")}${this.esc(t("settings.sshEndpoint"))}</div>
            ${modelTableCell("actions")}${this.esc(t("settings.actions"))}</div>
          </div>
          ${rowsHtml}
        </div>
      </div>`;

  this.panels.ssh.innerHTML = `
    <div class="settings-section-title">
      ${lucideIcon("terminal", "lucide section-title-icon")}
      ${this.esc(t("settings.sshTitle"))}
      <button type="button" class="btn-icon flex-spacer" id="btn-add-ssh-connection" data-tooltip="${this.esc(t("settings.sshAddConnection"))}">
        ${lucideIcon("plus")}
      </button>
      <button type="button" class="btn-icon" id="btn-ssh-global-settings" data-tooltip="${this.esc(t("settings.sshGlobalSettings"))}">
        ${lucideIcon("settings")}
      </button>
    </div>
    ${contentHtml}`;

  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: this.panels.ssh });
  }

  const panel = this.panels.ssh as HTMLElement;
  panel.onclick = (ev: MouseEvent) => {
    const target = (ev.target as HTMLElement).closest("[data-action],#btn-add-ssh-connection,#btn-ssh-global-settings") as HTMLElement | null;
    if (!target) return;
    if (target.id === "btn-add-ssh-connection") {
      showSshEditorImpl.call(this, null);
      return;
    }
    if (target.id === "btn-ssh-global-settings") {
      showSshGlobalSettingsImpl.call(this);
      return;
    }
    const action = target.getAttribute("data-action");
    const alias = target.getAttribute("data-ssh-alias");
    if (action === "delete" && alias) {
      const saved = parseSshHosts(getState().settings.ssh_hosts);
      const local = parseSshHosts(getState().settings.ssh_local_hosts);
      const isSaved = Object.prototype.hasOwnProperty.call(saved, alias);
      const isLocal = Object.prototype.hasOwnProperty.call(local, alias);
      const confirmKey = !isSaved && isLocal ? "settings.sshDeleteLocalConfirm" : "settings.sshDeleteConfirm";
      Dialog.confirm(
        t("settings.sshDeleteTitle"),
        t(confirmKey).replace("{name}", alias),
        { scope: "panel" },
      ).then((ok: boolean) => {
        if (!ok) return;
        if (isSaved) {
          const next = { ...saved };
          delete next[alias];
          persistSshConfig.call(this, { ssh_hosts: next });
          this.renderSsh();
          return;
        }
        if (isLocal) {
          const nextLocal = { ...local };
          delete nextLocal[alias];
          setSettings({ ...getState().settings, ssh_local_hosts: nextLocal });
          send({ type: "delete_ssh_host", alias });
          this.renderSsh();
        }
      });
      return;
    }
    if (action === "edit" && alias) {
      showSshEditorImpl.call(this, alias);
      return;
    }
  };
}

export function showSshEditorImpl(this: any, alias: string | null): void {
  const isEdit = typeof alias === "string" && alias.length > 0;
  const hosts = parseSshHosts(getState().settings.ssh_hosts);
  const localHosts = parseSshHosts(getState().settings.ssh_local_hosts);
  const isSavedEdit = isEdit && Object.prototype.hasOwnProperty.call(hosts, alias as string);
  const isLocalImport = isEdit && !isSavedEdit && Object.prototype.hasOwnProperty.call(localHosts, alias as string);
  const existing = isSavedEdit ? (hosts[alias as string] || {}) : (isLocalImport ? (localHosts[alias as string] || {}) : {});
  const s = getState().settings;
  const defaultUser = typeof s.ssh_default_user === "string" && s.ssh_default_user ? s.ssh_default_user : "root";
  const defaultPort = Number(s.ssh_default_port) > 0 ? Math.floor(Number(s.ssh_default_port)) : 22;
  const title = isEdit ? `SSH : ${this.esc(alias)}` : "SSH";

  const scanAliases = Object.keys(localHosts).sort((a, b) => a.localeCompare(b));
  const modeOptions = [
    { id: "custom", label: t("settings.sshModeCustom") },
    { id: "scan", label: t("settings.sshModeScan") },
  ];
  const strategyOptions = [
    { id: "merge", label: t("settings.sshScanMerge") },
    { id: "replace", label: t("settings.sshScanReplace") },
  ];
  const modeHtml = isEdit ? "" : sshFormRow.call(
    this,
    "dd-ssh-add-mode",
    "settings.sshAddMode",
    `<div class="model-form-dropdown-row">${this.renderDropdown("dd-ssh-add-mode", modeOptions, "custom", () => {})}</div>`,
  );

  const bodyHtml = `
    ${modeHtml}
    <div id="ssh-custom-fields">
      ${sshFormRow.call(this, "ssh-alias", "settings.sshAlias", `<input type="text" id="ssh-alias" class="model-form-input" placeholder="prod-web" value="${this.esc(isEdit ? alias : "")}" autocomplete="off" spellcheck="false" />`, { required: true })}
      ${sshFormRow.call(this, "ssh-host", "settings.sshHost", `<input type="text" id="ssh-host" class="model-form-input" placeholder="192.168.1.10" value="${this.esc(existing.host ?? "")}" autocomplete="off" spellcheck="false" />`, { required: true })}
      ${sshFormRow.call(this, "ssh-port", "settings.sshPort", `<input type="number" id="ssh-port" class="model-form-input" placeholder="${defaultPort}" value="${this.esc(String(existing.port ?? defaultPort))}" min="1" max="65535" step="1" />`)}
      ${sshFormRow.call(this, "ssh-user", "settings.sshUser", `<input type="text" id="ssh-user" class="model-form-input" placeholder="${this.esc(defaultUser)}" value="${this.esc(existing.user ?? "")}" autocomplete="off" spellcheck="false" />`)}
      ${sshFormRow.call(this, "ssh-key-file", "settings.sshKeyFile", `<input type="text" id="ssh-key-file" class="model-form-input" placeholder="~/.ssh/id_ed25519" value="${this.esc(existing.key_file ?? "")}" autocomplete="off" spellcheck="false" />`)}
      ${sshFormRow.call(this, "ssh-password", "settings.sshPassword", `<div class="model-form-input-wrap">
          <input type="password" id="ssh-password" class="model-form-input model-form-input--reveal" placeholder="${this.esc(t("settings.sshPasswordPlaceholder"))}" value="${this.esc(existing.password ?? "")}" autocomplete="off" spellcheck="false" />
          <button class="model-form-eye-btn" type="button" data-eye-target="ssh-password" title="${this.esc(t("settings.revealSecret"))}"><i data-lucide="eye"></i></button>
        </div>`)}
      ${sshFormRow.call(this, "ssh-known-hosts-path", "settings.sshKnownHostsPath", `<input type="text" id="ssh-known-hosts-path" class="model-form-input" placeholder="~/.ssh/known_hosts" value="${this.esc(existing.known_hosts_path ?? "")}" autocomplete="off" spellcheck="false" />`, { hintKey: "settings.sshPathDesc" })}
    </div>
    ${isEdit ? "" : `<div id="ssh-scan-fields" style="display:none">
      ${sshFormRow.call(this, "ssh-scan-source", "settings.sshScanSource", `<div class="ssh-scan-picker" id="ssh-scan-picker"></div>`, { hintKey: "settings.sshScanDesc" })}
      ${sshFormRow.call(this, "dd-ssh-scan-strategy", "settings.sshScanStrategy", `<div class="model-form-dropdown-row">${this.renderDropdown("dd-ssh-scan-strategy", strategyOptions, "merge", () => {})}</div>`, { hintKey: "settings.sshScanStrategyDesc" })}
    </div>`}
  `;

  const { overlay, close } = this._showFormDialog(title, bodyHtml, true);
  const okBtn = overlay.querySelector<HTMLButtonElement>("#dialog-form-ok");
  if (okBtn) okBtn.textContent = t("common.save");
  this._bindEyeToggles(overlay);

  const scanPicker = !isEdit ? createFetchPicker({
    items: scanAliases.map((name) => {
      const p = localHosts[name] || {};
      const host = typeof p.host === "string" && p.host ? p.host : name;
      const port = Number(p.port) > 0 ? Math.floor(Number(p.port)) : defaultPort;
      const user = typeof p.user === "string" && p.user ? p.user : defaultUser;
      return { id: name, detail: `${user}@${host}:${port}` };
    }),
    emptyText: t("settings.sshScanNone"),
    alreadyAddedText: t("settings.fetchModelsAlreadyAdded"),
    showSearch: false,
  }) : null;
  const scanMount = overlay.querySelector<HTMLElement>("#ssh-scan-picker");
  if (scanPicker && scanMount) {
    if (scanPicker.titleSearch) scanMount.appendChild(scanPicker.titleSearch);
    scanMount.appendChild(scanPicker.contentEl);
  }

  let addMode = "custom";
  let scanStrategy = "merge";
  if (!isEdit) {
    this.bindDropdown("dd-ssh-add-mode", (v: string) => {
      addMode = v === "scan" ? "scan" : "custom";
      const custom = overlay.querySelector<HTMLElement>("#ssh-custom-fields");
      const scan = overlay.querySelector<HTMLElement>("#ssh-scan-fields");
      if (custom) custom.style.display = addMode === "scan" ? "none" : "";
      if (scan) scan.style.display = addMode === "scan" ? "" : "none";
      if (okBtn) okBtn.textContent = addMode === "scan" ? t("settings.sshScanImport") : t("common.save");
    });
    this.bindDropdown("dd-ssh-scan-strategy", (v: string) => {
      scanStrategy = v === "replace" ? "replace" : "merge";
    });
  }

  const readText = (id: string): string =>
    (overlay.querySelector<HTMLInputElement>(`#${id}`)?.value ?? "").trim();

  okBtn?.addEventListener("click", () => {
    const current = parseSshHosts(getState().settings.ssh_hosts);
    if (!isEdit && addMode === "scan") {
      const scanned = parseSshHosts(getState().settings.ssh_local_hosts);
      if (Object.keys(scanned).length === 0) {
        showToast(t("settings.sshScanNone"), "", "error", "SSH");
        return;
      }
      const selectedNames = scanPicker ? scanPicker.getSelected() : [];
      if (selectedNames.length === 0) {
        showToast(t("settings.sshScanSelectNone"), "", "error", "SSH");
        return;
      }
      const imported: Record<string, SshProfile> = {};
      for (const name of selectedNames) {
        const p = scanned[name] || {};
        const profile: SshProfile = {};
        const scanHost = typeof p.host === "string" && p.host ? p.host : name;
        if (scanHost) profile.host = scanHost;
        const scanPort = Number(p.port);
        if (Number.isFinite(scanPort) && scanPort > 0) profile.port = Math.floor(scanPort);
        if (typeof p.user === "string" && p.user) profile.user = p.user;
        if (typeof p.key_file === "string" && p.key_file) profile.key_file = p.key_file;
        if (typeof p.known_hosts_path === "string" && p.known_hosts_path) profile.known_hosts_path = p.known_hosts_path;
        imported[name] = profile;
      }
      if (Object.keys(imported).length === 0) {
        showToast(t("settings.sshScanNone"), "", "error", "SSH");
        return;
      }
      const next = scanStrategy === "replace" ? imported : { ...current, ...imported };
      persistSshConfig.call(this, { ssh_hosts: next });
      close();
      this.renderSsh();
      return;
    }
    const nextAlias = readText("ssh-alias");
    const host = readText("ssh-host");
    const port = Math.floor(Number(readText("ssh-port") || defaultPort));
    if (!nextAlias || !host) {
      showToast(t("settings.sshRequired"), "", "error", "SSH");
      return;
    }
    if (!(port >= 1 && port <= 65535)) {
      showToast(t("settings.sshInvalidPort"), "", "error", "SSH");
      return;
    }
    const oldAlias = isSavedEdit ? (alias as string) : "";
    if (nextAlias !== oldAlias && Object.prototype.hasOwnProperty.call(current, nextAlias)) {
      showToast(t("settings.sshAliasDuplicate"), "", "error", "SSH");
      return;
    }
    const profile: SshProfile = {};
    if (host) profile.host = host;
    profile.port = port;
    const user = readText("ssh-user");
    if (user) profile.user = user;
    const keyFile = readText("ssh-key-file");
    if (keyFile) profile.key_file = keyFile;
    const password = overlay.querySelector<HTMLInputElement>("#ssh-password")?.value ?? "";
    if (password) profile.password = password;
    const knownHosts = readText("ssh-known-hosts-path");
    if (knownHosts) profile.known_hosts_path = knownHosts;

    const next: Record<string, SshProfile> = {};
    let replaced = false;
    for (const key of Object.keys(current)) {
      if (oldAlias && key === oldAlias) {
        next[nextAlias] = profile;
        replaced = true;
      } else {
        next[key] = current[key];
      }
    }
    if (!replaced) next[nextAlias] = profile;
    const oldLocalAlias = oldAlias && nextAlias !== oldAlias
      && Object.prototype.hasOwnProperty.call(localHosts, oldAlias)
      ? oldAlias
      : "";
    persistSshConfig.call(this, { ssh_hosts: next });
    if (oldLocalAlias) {
      // Keep one logical connection: the old local alias must not reappear as
      // a duplicate row after the Encre profile is renamed.
      const nextLocal = { ...parseSshHosts(getState().settings.ssh_local_hosts) };
      delete nextLocal[oldLocalAlias];
      setSettings({ ...getState().settings, ssh_local_hosts: nextLocal });
      send({ type: "delete_ssh_host", alias: oldLocalAlias });
    }
    close();
    this.renderSsh();
  });
}

export function showSshGlobalSettingsImpl(this: any): void {
  const s = getState().settings;
  const str = (key: string, fallback: string): string => (typeof s[key] === "string" ? s[key] : fallback);
  const num = (key: string, fallback: number): number => {
    const n = Number(s[key] ?? fallback);
    return Number.isFinite(n) && n > 0 ? Math.floor(n) : fallback;
  };
  const defaultUser = str("ssh_default_user", "root");
  const defaultPort = num("ssh_default_port", 22);
  const connectTimeout = num("ssh_connect_timeout", 15);
  const commandTimeout = num("ssh_command_timeout", 60);
  const transferTimeout = num("ssh_transfer_timeout", 120);
  const policyRaw = str("ssh_host_key_policy", "accept-new");
  const policy = ["strict", "accept-new", "off"].includes(policyRaw) ? policyRaw : "accept-new";
  const knownHosts = str("ssh_known_hosts_path", "");
  const defaultKey = str("ssh_default_key_path", "");
  const policyOptions = [
    { id: "accept-new", label: t("settings.sshHostKeyAcceptNew") },
    { id: "strict", label: t("settings.sshHostKeyStrict") },
    { id: "off", label: t("settings.sshHostKeyOff") },
  ];

  const row = (
    forId: string,
    labelKey: string,
    controlHtml: string,
    opts: { hintKey?: string } = {},
  ): string => sshFormRow.call(this, forId, labelKey, controlHtml, opts);

  const bodyHtml = `
    ${row("ssh-default-user", "settings.sshDefaultUser", `<input type="text" id="ssh-default-user" class="model-form-input" value="${this.esc(defaultUser)}" autocomplete="off" spellcheck="false" />`)}
    ${row("ssh-default-port", "settings.sshDefaultPort", `<input type="number" id="ssh-default-port" class="model-form-input" value="${defaultPort}" min="1" max="65535" step="1" />`)}
    ${row("ssh-connect-timeout", "settings.sshConnectTimeout", `<input type="number" id="ssh-connect-timeout" class="model-form-input" value="${connectTimeout}" min="1" max="3600" step="1" />`, { hintKey: "settings.sshTimeoutDesc" })}
    ${row("ssh-command-timeout", "settings.sshCommandTimeout", `<input type="number" id="ssh-command-timeout" class="model-form-input" value="${commandTimeout}" min="1" max="86400" step="1" />`, { hintKey: "settings.sshTimeoutDesc" })}
    ${row("ssh-transfer-timeout", "settings.sshTransferTimeout", `<input type="number" id="ssh-transfer-timeout" class="model-form-input" value="${transferTimeout}" min="1" max="86400" step="1" />`, { hintKey: "settings.sshTimeoutDesc" })}
    ${row("dd-ssh-host-key-policy", "settings.sshHostKeyPolicy", `<div class="model-form-dropdown-row">${this.renderDropdown("dd-ssh-host-key-policy", policyOptions, policy, () => {})}</div>`, { hintKey: "settings.sshHostKeyPolicyDesc" })}
    ${row("ssh-known-hosts-path", "settings.sshKnownHostsPath", `<input type="text" id="ssh-known-hosts-path" class="model-form-input" placeholder="~/.ssh/known_hosts" value="${this.esc(knownHosts)}" autocomplete="off" spellcheck="false" />`, { hintKey: "settings.sshPathDesc" })}
    ${row("ssh-default-key-path", "settings.sshDefaultKeyPath", `<input type="text" id="ssh-default-key-path" class="model-form-input" placeholder="~/.ssh/id_ed25519" value="${this.esc(defaultKey)}" autocomplete="off" spellcheck="false" />`, { hintKey: "settings.sshPathDesc" })}
  `;

  const { overlay, close } = this._showFormDialog(t("settings.sshGlobalSettings"), bodyHtml, true);
  const okBtn = overlay.querySelector<HTMLButtonElement>("#dialog-form-ok");
  if (okBtn) okBtn.textContent = t("common.save");
  let draftPolicy = policy;
  this.bindDropdown("dd-ssh-host-key-policy", (v: string) => { draftPolicy = v; });

  const readText = (id: string): string =>
    (overlay.querySelector<HTMLInputElement>(`#${id}`)?.value ?? "").trim();
  const readInt = (id: string, fallback: number, max: number): number => {
    const n = Math.floor(Number(readText(id) || fallback));
    return n >= 1 ? Math.min(max, n) : fallback;
  };

  okBtn?.addEventListener("click", () => {
    const config = {
      ssh_default_user: readText("ssh-default-user") || "root",
      ssh_default_port: readInt("ssh-default-port", 22, 65535),
      ssh_connect_timeout: readInt("ssh-connect-timeout", 15, 3600),
      ssh_command_timeout: readInt("ssh-command-timeout", 60, 86400),
      ssh_transfer_timeout: readInt("ssh-transfer-timeout", 120, 86400),
      ssh_host_key_policy: draftPolicy,
      ssh_known_hosts_path: readText("ssh-known-hosts-path"),
      ssh_default_key_path: readText("ssh-default-key-path"),
      ssh_hosts: parseSshHosts(getState().settings.ssh_hosts),
    };
    persistSshConfig.call(this, config);
    close();
    this.renderSsh();
  });
}
