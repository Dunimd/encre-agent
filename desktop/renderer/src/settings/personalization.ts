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
 * Settings -> Personalization.
 *
 * Owns appearance only: the light/dark preference, the colour skin (shown as
 * miniature UI preview cards instead of a plain dropdown), and the host
 * interface size. Language and all behavioural preferences stay on General.
 *
 * Theme persistence is shared with the rest of the app through the same
 * `saveTheme` / `saveSkin` methods General used before this panel existed;
 * moving the controls must not create a second persistence path.
 */

import { getState, THEME_SKINS, subscribe } from "../core/state.js";
import { t } from "../features/i18n.js";
import { isDemoMode } from "../features/demo_mode.js";
import type { DropdownOption } from "../ui/dropdown.js";
import { settingsCard, lucideIcon, settingsItemDivider, settingsItemInfo, settingsItemRow, settingsItemControl } from "../ui/primitives.js";

type InterfaceSize = "medium" | "large";

/** Last value chosen in this session. The handshake object exposed through
 *  contextBridge is a read-only proxy, so the renderer keeps its own override
 *  instead of mutating it. */
let sessionInterfaceSize: InterfaceSize | null = null;

/** Read the main-process handshake, falling back to medium in a plain browser. */
export function currentInterfaceSize(): InterfaceSize {
  if (sessionInterfaceSize) return sessionInterfaceSize;
  return window.encreInitialAppearance?.interfaceSize === "large" ? "large" : "medium";
}

/**
 * Preview palette for each skin. The swatches are deliberately concrete:
 * the cards must look like the actual skin in BOTH modes without mounting a
 * second copy of the app. Each entry mirrors themes/<skin>.css: the accent
 * blend (mid tone plus its subtle left/right neighbours) and the page/chassis
 * swatch. The content paper is NOT per skin — it is always pure white in light
 * mode and #0e0e0e in dark mode, matching the global content-area invariant in
 * themes/tokens.css. Keeping this table here (rather than scraping CSS
 * variables from the active skin) lets every card render its own palette
 * regardless of the currently selected skin.
 */
const SKIN_SWATCHES: Record<string, {
  accent: string;
  accentFrom: string;
  accentTo: string;
  page: string;
  darkAccent: string;
  darkAccentFrom: string;
  darkAccentTo: string;
  darkPage: string;
}> = {
  ink: {
    accent: "#4a4a4a", accentFrom: "#444444", accentTo: "#505050",
    page: "#f4f4f4",
    darkAccent: "#c2c2c2", darkAccentFrom: "#bcbcbc", darkAccentTo: "#c8c8c8",
    darkPage: "#121212",
  },
  song: {
    accent: "#4c6a3e", accentFrom: "#4e6b41", accentTo: "#48663a",
    page: "#f2f3ed",
    darkAccent: "#84a47a", darkAccentFrom: "#8aaa80", darkAccentTo: "#7da271",
    darkPage: "#151613",
  },
  indigo: {
    accent: "#3b6478", accentFrom: "#3e6679", accentTo: "#386074",
    page: "#f1f4f6",
    darkAccent: "#7fb1cb", darkAccentFrom: "#87b6ce", darkAccentTo: "#76acc9",
    darkPage: "#131619",
  },
  zhu: {
    accent: "#89564d", accentFrom: "#8a5950", accentTo: "#855249",
    page: "#f5f1ef",
    darkAccent: "#cfa295", darkAccentFrom: "#d2a99d", darkAccentTo: "#cc9b8c",
    darkPage: "#171514",
  },
};

function skinCardHtml(id: string, active: boolean, demoOn: boolean, dark: boolean): string {
  const sw = SKIN_SWATCHES[id] || SKIN_SWATCHES.ink;
  const label = t(`theme.skin_${id}`);
  const accent = dark ? sw.darkAccent : sw.accent;
  const accentFrom = dark ? sw.darkAccentFrom : sw.accentFrom;
  const accentTo = dark ? sw.darkAccentTo : sw.accentTo;
  const page = dark ? sw.darkPage : sw.page;
  const paper = dark ? "#0e0e0e" : "#ffffff";
  return `<button type="button" class="personal-skin-card${active ? " active" : ""}" data-skin-id="${id}"
      aria-pressed="${active}" ${demoOn ? "disabled aria-disabled=\"true\"" : ""}
      style="--ps-accent:${accent};--ps-accent-from:${accentFrom};--ps-accent-to:${accentTo};--ps-page:${page};--ps-paper:${paper}"
      title="${label}">
    <span class="ps-preview" aria-hidden="true">
      <span class="ps-topbar"><i></i><i></i><i></i></span>
      <span class="ps-body">
        <span class="ps-sidebar"><i></i><i></i><i></i></span>
        <span class="ps-paper">
          <span class="ps-line l1"></span>
          <span class="ps-line l2"></span>
          <span class="ps-line l3"></span>
          <span class="ps-button"></span>
        </span>
      </span>
    </span>
    <span class="ps-label">${label}<span class="ps-check">${lucideIcon("check")}</span></span>
  </button>`;
}

export function renderPersonalizationImpl(this: any): void {
  ensureThemeSubscription(this);
  const st = getState();
  const currentTheme = st.themePreference;
  const currentSkin = st.themeSkin || "ink";
  const demoOn = isDemoMode();
  const interfaceSize = currentInterfaceSize();
  const dark = document.documentElement.getAttribute("data-theme") === "dark";

  const themeOptions: DropdownOption[] = [
    { id: "system", label: t("theme.system") },
    { id: "light", label: t("theme.light") },
    { id: "dark", label: t("theme.dark") },
  ];
  const sizeOptions: DropdownOption[] = [
    { id: "medium", label: t("personalization.sizeMedium") },
    { id: "large", label: t("personalization.sizeLarge") },
  ];

  const lockDropdown = (html: string): string =>
    demoOn
      ? html
          .replace('class="settings-dropdown-wrap"', 'class="settings-dropdown-wrap is-disabled"')
          .replace(
            'class="settings-dropdown-trigger"',
            'class="settings-dropdown-trigger" disabled aria-disabled="true"',
          )
      : html;

  this.panels.personalization.innerHTML = `
    <div class="settings-section-title">${lucideIcon("palette", "lucide section-title-icon")} ${t("theme.skin")}</div>
    ${settingsCard("", "personal-skin-frame")}
      <div class="personal-skin-grid" role="radiogroup" aria-label="${t("theme.skin")}">
        ${(THEME_SKINS as readonly string[]).map((id) => skinCardHtml(id, id === currentSkin, demoOn, dark)).join("")}
      </div>
    </div>

    <div class="settings-section-title">${lucideIcon("sun-moon", "lucide section-title-icon")} ${t("personalization.appearanceSection")}</div>
    ${settingsCard()}
      ${settingsItemRow(settingsItemInfo(t("settings.theme"), t("settings.themeDesc")), `${settingsItemControl()}
          ${lockDropdown(this.renderDropdown("dd-theme", themeOptions, currentTheme, (v: string) => { if (isDemoMode()) return; this.saveTheme(v); this.renderPersonalization(); }))}
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("personalization.interfaceSize"), t("personalization.interfaceSizeDesc")), `${settingsItemControl()}
          ${this.renderDropdown("dd-interface-size", sizeOptions, interfaceSize, (v: string) => { this.applyInterfaceSize(v); })}
        </div>`)}
    </div>`;

  this.bindDropdown("dd-theme", (v: string) => {
    if (isDemoMode()) return;
    this.saveTheme(v);
    this.renderPersonalization();
  });
  this.bindDropdown("dd-interface-size", (v: string) => {
    this.applyInterfaceSize(v);
  });

  const panel: HTMLElement = this.panels.personalization;
  panel.querySelectorAll<HTMLElement>("[data-skin-id]").forEach((card) => {
    card.addEventListener("click", () => {
      if (isDemoMode()) return;
      const id = card.getAttribute("data-skin-id");
      if (!id || id === (getState().themeSkin || "ink")) return;
      this.saveSkin(id);
      this.renderPersonalization();
    });
  });

  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: panel });
  }
}

/** Re-paint card previews when the concrete light/dark mode changes. The
 *  subscription lives for the page lifetime; re-rendering while the panel is
 *  hidden is harmless and keeps the next open correct. */
let themeSubscribed = false;
function ensureThemeSubscription(settings: any): void {
  if (themeSubscribed) return;
  themeSubscribed = true;
  let lastTheme = document.documentElement.getAttribute("data-theme");
  subscribe(() => {
    const next = document.documentElement.getAttribute("data-theme");
    if (next === lastTheme) return;
    lastTheme = next;
    settings.renderPersonalization();
  });
}

/**
 * Apply + persist the interface size. The main process owns the actual
 * `setZoomFactor` (the renderer cannot zoom its own window reliably across
 * DPI re-pins), and the injected handshake is updated so a re-render shows the
 * new selection without a round-trip.
 */
export function applyInterfaceSizeImpl(this: any, size: string): void {
  const next: InterfaceSize = size === "large" ? "large" : "medium";
  try {
    window.electronAPI?.appearanceInterfaceSize?.(next);
  } catch {
    // Non-Electron host: nothing to scale.
  }
  sessionInterfaceSize = next;
  this.renderPersonalization();
}
