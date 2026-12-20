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

// @ts-nocheck
import { getState } from "../core/state.js";
import { t } from "../features/i18n.js";
import {
  settingsCard,
  lucideIcon,
  settingsItemDivider,
  settingsItemInfo,
  settingsItemRow,
  settingsItemControl,
} from "../ui/primitives.js";

/** Operating-system identity exposed by the Electron preload handshake. */
export interface LocalAccountSystemInfo {
  username: string;
  hostname: string;
  platform: string;
}

/** Resolved view of the on-device account consumed by the settings page and
 *  the `encre-menu` quick card. Keeping the resolution in one place means
 *  both surfaces always show the same name, badge and avatar. */
export interface LocalAccountView {
  /** Editable override stored in settings; empty means "use system name". */
  customName: string;
  /** System username; also the placeholder for the display-name input. */
  systemUsername: string;
  /** Machine hostname shown as secondary context. */
  hostname: string;
  platform: string;
  /** Effective display name (override -> system username -> localized fallback). */
  displayName: string;
  /** "本地账户" / "Local account" label. */
  badge: string;
  /** "本机用户 · <hostname>" secondary line. */
  subline: string;
  /** One or two-character avatar initials. */
  initials: string;
  /** Deterministic avatar hue derived from the stable local identity. */
  hue: number;
}

const ACCOUNT_HUES = [214, 258, 172, 328, 14, 197];

function hashString(input: string): number {
  let hash = 0;
  for (let i = 0; i < input.length; i++) {
    hash = (hash * 31 + input.charCodeAt(i)) >>> 0;
  }
  return hash;
}

function readSystemInfo(): LocalAccountSystemInfo {
  const raw = (window as any).encreLocalAccountInfo;
  return {
    username: typeof raw?.username === "string" ? raw.username.trim() : "",
    hostname: typeof raw?.hostname === "string" ? raw.hostname.trim() : "",
    platform: typeof raw?.platform === "string" ? raw.platform : "",
  };
}

export function localAccountSystemInfo(): LocalAccountSystemInfo {
  return readSystemInfo();
}

export function accountAvatarHue(seed: string): number {
  return ACCOUNT_HUES[hashString(seed || "local") % ACCOUNT_HUES.length];
}

export function accountInitials(name: string): string {
  const trimmed = (name || "").trim();
  if (!trimmed) return "?";
  const words = trimmed.split(/\s+/).filter(Boolean);
  if (words.length >= 2) {
    const first = Array.from(words[0])[0] || "";
    const last = Array.from(words[words.length - 1])[0] || "";
    if (first && last && /^[\x00-\x7F]+$/.test(words[0] + words[words.length - 1])) {
      return (first + last).toUpperCase();
    }
  }
  return (Array.from(trimmed)[0] || "?").toUpperCase();
}

export function resolveLocalAccount(settings?: Record<string, any>): LocalAccountView {
  const s = settings || {};
  const info = readSystemInfo();
  const customName = typeof s.account_display_name === "string" ? s.account_display_name.trim() : "";
  const fallbackName = t("settings.accountDefaultName");
  const displayName = customName || info.username || fallbackName;
  const badge = t("settings.accountLocalBadge");
  const subParts = [t("settings.accountLocalUser")];
  if (info.hostname) subParts.push(info.hostname);
  return {
    customName,
    systemUsername: info.username,
    hostname: info.hostname,
    platform: info.platform,
    displayName,
    badge,
    subline: subParts.join(" · "),
    initials: accountInitials(displayName),
    hue: accountAvatarHue(info.username || info.hostname || "local"),
  };
}

/** Render the Account settings panel (nav item sits above General).
 *  Every row is built from the shared settings primitives so the panel
 *  inherits the same card, row, divider, input and badge language as the
 *  rest of Settings. */
export function renderAccountImpl(this: any): void {
  if (this._panelEditorActive("account")) return;
  const s = getState().settings || {};
  const account = resolveLocalAccount(s);
  const esc = (value: string): string => this.esc(value);
  const unavailable = t("settings.accountUnavailable");
  const username = account.systemUsername || unavailable;
  const hostname = account.hostname || unavailable;

  this.panels.account.innerHTML = `
    <div class="settings-section-title">${lucideIcon("user-round", "lucide section-title-icon")} ${t("settings.accountTitle")}</div>
    ${settingsCard()}
      <div class="settings-item-row">
        <span class="encre-account-avatar encre-account-avatar--lg" style="--account-hue:${account.hue}" aria-hidden="true">${esc(account.initials)}</span>
        <div class="settings-item-info">
          <div class="settings-item-title account-identity-name" title="${esc(account.displayName)}">${esc(account.displayName)}</div>
          <div class="settings-item-desc account-identity-sub" title="${esc(account.subline)}">${esc(account.subline)}</div>
        </div>
        <div class="settings-item-control">
          <span class="account-badge">${esc(account.badge)}</span>
        </div>
      </div>
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.accountDisplayName"), t("settings.accountDisplayNameDesc")), `${settingsItemControl()}
          <input type="text" id="account-display-name" class="settings-text-input account-name-input" value="${esc(account.customName)}" placeholder="${esc(account.systemUsername || t("settings.accountDefaultName"))}" maxlength="32" autocomplete="off" spellcheck="false" />
        </div>`)}
    </div>

    <div class="settings-section-title">${lucideIcon("monitor", "lucide section-title-icon")} ${t("settings.accountDeviceTitle")}</div>
    ${settingsCard()}
      ${settingsItemRow(settingsItemInfo(t("settings.accountSystemUsername"), t("settings.accountSystemUsernameDesc")), `${settingsItemControl()}
          <span class="account-info-value" title="${esc(username)}">${esc(username)}</span>
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.accountDeviceName"), t("settings.accountDeviceNameDesc")), `${settingsItemControl()}
          <span class="account-info-value" title="${esc(hostname)}">${esc(hostname)}</span>
        </div>`)}
    </div>

    <div class="settings-section-title">${lucideIcon("cloud", "lucide section-title-icon")} ${t("settings.accountConnectionTitle")}</div>
    ${settingsCard()}
      ${settingsItemRow(settingsItemInfo(t("settings.accountType"), t("settings.accountTypeDesc")), `${settingsItemControl()}
          <span class="account-badge">${esc(account.badge)}</span>
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.accountRemoteService"), t("settings.accountRemoteServiceDesc")), `${settingsItemControl()}
          <span class="account-badge account-badge--muted">${esc(t("settings.accountRemoteUnbound"))}</span>
        </div>`)}
    </div>

    <div class="account-settings-footnote">${esc(t("settings.accountLocalDataNote"))}</div>
  `;

  const nameInput = this.panels.account.querySelector("#account-display-name") as HTMLInputElement | null;
  const commitName = (): void => {
    if (!nameInput) return;
    const next = nameInput.value.trim();
    const previousRaw = getState().settings?.account_display_name;
    const previous = typeof previousRaw === "string" ? previousRaw : "";
    if (next === previous) return;
    this.saveSetting("account_display_name", next);
    this.renderAccount();
  };
  nameInput?.addEventListener("change", commitName);
  nameInput?.addEventListener("keydown", (e: KeyboardEvent) => {
    if (e.key === "Enter") {
      e.preventDefault();
      nameInput.blur();
    }
  });

  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: this.panels.account });
  }
}